using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using Harbor.Queue;
using Harbor.Queue.Workers;

namespace Harbor.LoadTests
{
    // Soak test for the lane runner: adds runner pairs in stages, measures each
    // stage for a fixed window and stops when ticks become slow.
    public sealed partial class QueueSoak
    {
        private static readonly int[] stages = { 1, 3, 6, 12, 24, 40 };
        private const double WindowMs = 240000, ShortWindowMs = 20000;
        private const double SlowGapMs = 120, SlowCostMs = 40;

        private static int stage;
        private static bool measuring, soakClosing, queueTiming;
        private static double windowStart, rampDeadline, lastTick;
        private static Process hostProcess;
        private static double startCpuMs;
        private static int[] startCollections;
        private static long[] windowStartDispatches;
        private static double largestTick, queueInLargestTick;

        private static readonly List<double> tickGaps = new List<double>();
        private static readonly List<double> tickCosts = new List<double>();
        private static readonly List<double> leadTicks = new List<double>();

        private sealed class RunnerPair
        {
            internal LaneRunner Runner;
            internal Worker[] Lanes;
            internal double NextProbe;
            internal int ProbeLane;
        }

        private static readonly List<RunnerPair> runnerPairs = new List<RunnerPair>();
        private static int activePair;
        private static long probesOffered, windowStartProbes;

        // ---- worker exits and restarts ----

        private sealed class Restart
        {
            internal Worker Lane;
            internal string Tenant;
            internal long OldProcess;
            internal string LastQueue;
            internal double RetryAt;
        }

        private static readonly List<Restart> restarts = new List<Restart>();
        private static int workerExits, windowStartExits;
        private static int totalRetries, windowStartRetries;
        private static double nextRestartScan;

        // Called by the worker host for every exited worker process.
        private static void OnWorkerExit(Worker exited)
        {
            if (soakClosing) return;
            foreach (var pair in runnerPairs)
            {
                pair.Runner.NoteExit(exited);
                foreach (var lane in pair.Lanes)
                {
                    if (lane == null || exited.Process == 0 || lane.Process != exited.Process) continue;
                    if (restarts.Any(r => r.OldProcess == lane.Process)) continue;
                    restarts.RemoveAll(r => r.Lane == lane);
                    restarts.Add(new Restart { Lane = lane, Tenant = lane.Tenant, OldProcess = lane.Process, LastQueue = exited.Queue });
                    workerExits++;
                    Emit("worker-exit", new { tenant = lane.Tenant, process = lane.Process, queue = exited.Queue });
                }
            }
        }

        private static void ServiceRestarts(double now)
        {
            if (restarts.Count == 0 || now < nextRestartScan) return;
            nextRestartScan = now + 250;
            foreach (var restart in restarts.ToArray())
            {
                if (now < restart.RetryAt) continue;
                Worker fresh = WorkerHost.Spawn(restart.Tenant, restart.LastQueue);
                if (fresh == null)
                {
                    totalRetries++;
                    restart.RetryAt = now + 1000;
                    continue;
                }
                foreach (var pair in runnerPairs)
                {
                    int index = Array.IndexOf(pair.Lanes, restart.Lane);
                    if (index >= 0) pair.Lanes[index] = fresh;
                }
                restarts.Remove(restart);
                Emit("worker-restart", new { tenant = restart.Tenant, old = restart.OldProcess, fresh = fresh.Process });
            }
        }

        // ---- per-thread CPU and context switches for slow shard batches ----

        // Linux x86-64 layout of the native usage record.
        [StructLayout(LayoutKind.Explicit, Size = 144)]
        private struct Counters
        {
            [FieldOffset(0)] internal long UserSeconds;
            [FieldOffset(8)] internal long UserMicros;
            [FieldOffset(16)] internal long SystemSeconds;
            [FieldOffset(24)] internal long SystemMicros;
            [FieldOffset(128)] internal long Voluntary;
            [FieldOffset(136)] internal long Involuntary;
            internal double CpuMs => (UserSeconds + SystemSeconds) * 1000.0 + (UserMicros + SystemMicros) / 1000.0;
        }

        [DllImport("libc", EntryPoint = "getrusage")]
        private static extern int ReadCounters(int who, out Counters counters);

        private struct BatchStamp
        {
            internal long Ticks;
            internal Counters Start;
        }

        private struct SlowBatch
        {
            internal int Pair, Shard, Items;
            internal double ElapsedMs, CpuMs;
            internal long Voluntary, Involuntary;
        }

        private static long batchesTimed, windowStartBatches;
        private static readonly List<SlowBatch> slowBatches = new List<SlowBatch>(64);

        // Installed around ShardCursor.Fetch, which any runner or the worker host may call.
        private static void BeginBatch(out BatchStamp stamp)
        {
            batchesTimed++;
            stamp = new BatchStamp();
            if (ReadCounters(1, out stamp.Start) != 0) throw new InvalidOperationException("counters-unavailable");
            stamp.Ticks = Stopwatch.GetTimestamp();
        }

        private static void EndBatch(BatchStamp stamp, ShardCursor cursor)
        {
            double ms = (Stopwatch.GetTimestamp() - stamp.Ticks) * 1000.0 / Stopwatch.Frequency;
            if (ms < 2) return;
            if (ReadCounters(1, out Counters end) != 0) throw new InvalidOperationException("counters-unavailable");
            slowBatches.Add(new SlowBatch
            {
                Pair = activePair, Shard = cursor.Shard, Items = cursor.Count,
                ElapsedMs = ms, CpuMs = end.CpuMs - stamp.Start.CpuMs,
                Voluntary = end.Voluntary - stamp.Start.Voluntary,
                Involuntary = end.Involuntary - stamp.Start.Involuntary,
            });
        }

        // ---- helpers ----

        private static double QueueWall => enqueueTimer.WallMs + claimTimer.WallMs + ackTimer.WallMs;

        private static long[] Dispatches() => runnerPairs.Select(p => p.Runner.Dispatched).ToArray();

        private static string[] LiveTenants() =>
            runnerPairs.SelectMany(p => p.Lanes).Where(l => l != null && l.Alive).Select(l => l.Tenant).OrderBy(t => t).ToArray();

        private static object Summarize(List<double> values)
        {
            values.Sort();
            if (values.Count == 0) return new { count = 0, p50 = 0.0, p95 = 0.0, max = 0.0 };
            return new
            {
                count = values.Count,
                p50 = values[(values.Count - 1) / 2],
                p95 = values[(int)((values.Count - 1) * .95)],
                max = values[values.Count - 1],
            };
        }

        private static void AddRunnerPair()
        {
            int n = runnerPairs.Count;
            var lanes = new[] { WorkerHost.Spawn($"soak-{n}-a", ShardMap.QueueFor(2 * n)),
                                WorkerHost.Spawn($"soak-{n}-b", ShardMap.QueueFor(2 * n + 1)) };
            Demand(lanes.All(l => l != null), "spawn-failed");
            runnerPairs.Add(new RunnerPair { Runner = new LaneRunner(lanes, RetryBudget.Default), Lanes = lanes,
                NextProbe = Clock.Elapsed.TotalMilliseconds + 1500 });
            Emit("pair-added", new { pair = n, lanes = lanes.Select(l => l.Tenant).ToArray() });
        }

        // ---- the tick ----

        public static void Tick()
        {
            if (soakClosing) return;
            double tickStart = Clock.Elapsed.TotalMilliseconds;
            double priorQueueWall = queueTiming ? QueueWall : 0;
            long start = Stopwatch.GetTimestamp();
            if (!measuring) Ramp(tickStart);
            ServiceRestarts(tickStart);
            double leadTick = 0;
            for (activePair = 0; activePair < runnerPairs.Count; activePair++)
            {
                var pair = runnerPairs[activePair];
                if (tickStart >= pair.NextProbe)
                {
                    Worker lane = pair.Lanes[pair.ProbeLane];
                    pair.ProbeLane ^= 1;
                    pair.NextProbe = tickStart + 3000;
                    // Offer a probe job; the runner's own scheduler decides whether it runs.
                    if (lane != null && lane.Alive && pair.Runner.Offer(lane, new ProbeJob("soak-probe")))
                        probesOffered++;
                }
                long before = Stopwatch.GetTimestamp();
                pair.Runner.Step();
                if (activePair == 0) leadTick = (Stopwatch.GetTimestamp() - before) * 1000.0 / Stopwatch.Frequency;
            }
            double total = (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
            if (queueTiming && measuring && total > largestTick)
            {
                largestTick = total;
                queueInLargestTick = QueueWall - priorQueueWall;
            }
            if (!measuring) return;
            tickCosts.Add(total);
            tickGaps.Add(tickStart - lastTick);
            if (runnerPairs.Count > 0) leadTicks.Add(leadTick);
            lastTick = tickStart;
            double window = queueTiming && runnerPairs.Count > 0 ? WindowMs : ShortWindowMs;
            if (tickStart - windowStart >= window) FinishWindow(tickStart);
        }

        private static void Ramp(double now)
        {
            if (runnerPairs.Count < stages[stage])
            {
                if (now > rampDeadline) Fail("ramp-timeout", new { want = stages[stage], have = runnerPairs.Count });
                AddRunnerPair();
                return;
            }
            string[] live = LiveTenants();
            if (live.Length < 2 * stages[stage]) return;
            Demand(live.Distinct().Count() == live.Length, "duplicate-live-tenant");
            StartWindow(now, live);
        }

        private static void StartWindow(double now, string[] live)
        {
            tickGaps.Clear(); tickCosts.Clear(); leadTicks.Clear(); slowBatches.Clear();
            if (queueTiming) ResetQueueTimers();
            largestTick = queueInLargestTick = 0;
            windowStartExits = workerExits;
            windowStartProbes = probesOffered;
            windowStartBatches = batchesTimed;
            windowStartDispatches = Dispatches();
            startCollections = Enumerable.Range(0, GC.MaxGeneration + 1).Select(GC.CollectionCount).ToArray();
            startCpuMs = hostProcess.TotalProcessorTime.TotalMilliseconds;
            Emit("window-start", new { stage = stages[stage], live = live.Length, watched = live.Take(2).ToArray() });
            windowStart = lastTick = now;
            measuring = true;
        }

        private static void FinishWindow(double now)
        {
            hostProcess.Refresh();
            double seconds = (now - windowStart) / 1000.0;
            double cpuMs = hostProcess.TotalProcessorTime.TotalMilliseconds - startCpuMs;
            long[] dispatched = Dispatches().Zip(windowStartDispatches, (end, begin) => end - begin).ToArray();
            int[] collections = Enumerable.Range(0, GC.MaxGeneration + 1)
                .Select(g => GC.CollectionCount(g) - startCollections[g]).ToArray();

            var gaps = Summarize(tickGaps);
            var costs = Summarize(tickCosts);
            bool slow = tickGaps[(int)((tickGaps.Count - 1) * .95)] > SlowGapMs ||
                tickCosts[(int)((tickCosts.Count - 1) * .95)] > SlowCostMs;

            if (queueTiming)
                Emit("queue-timing", new { enqueue = enqueueTimer.Summary(), claim = claimTimer.Summary(),
                    ack = ackTimer.Summary(), largestTick, queueInLargestTick });
            Emit("window-result", new
            {
                stage = stages[stage], pairs = runnerPairs.Count, seconds,
                gaps, costs, leadTicks = Summarize(leadTicks),
                cpuMs, cpuPerSecond = cpuMs / seconds,
                exits = workerExits - windowStartExits,
                retries = totalRetries - windowStartRetries,
                probes = probesOffered - windowStartProbes,
                batches = batchesTimed - windowStartBatches,
                dispatched, collections,
                slowBatches = slowBatches.OrderByDescending(b => b.ElapsedMs).Take(8).ToArray(),
                rssMiB = hostProcess.WorkingSet64 / 1048576.0,
                slow,
            });

            measuring = false;
            if (slow || stage + 1 == stages.Length)
            {
                Emit("soak-stop", new { reason = slow ? "slow" : "complete", stage = stages[stage] });
                soakClosing = true;
                return;
            }
            stage++;
            rampDeadline = now + 60000;
        }
    }
}
