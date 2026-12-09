A reviewer reported a defect in this C# load test (QueueSoak.cs, a partial class; line numbers are the file's).

```csharp
   1  using System;
   2  using System.Collections.Generic;
   3  using System.Diagnostics;
   4  using System.Linq;
   5  using System.Runtime.InteropServices;
   6  using Harbor.Queue;
   7  using Harbor.Queue.Workers;
   8
   9  namespace Harbor.LoadTests
  10  {
  11      // Soak test for the lane runner: adds runner pairs in stages, measures each
  12      // stage for a fixed window and stops when ticks become slow.
  13      public sealed partial class QueueSoak
  14      {
  15          private static readonly int[] stages = { 1, 3, 6, 12, 24, 40 };
  16          private const double WindowMs = 240000, ShortWindowMs = 20000;
  17          private const double SlowGapMs = 120, SlowCostMs = 40;
  18
  19          private static int stage;
  20          private static bool measuring, soakClosing, queueTiming;
  21          private static double windowStart, rampDeadline, lastTick;
  22          private static Process hostProcess;
  23          private static double startCpuMs;
  24          private static int[] startCollections;
  25          private static long[] windowStartDispatches;
  26          private static double largestTick, queueInLargestTick;
  27
  28          private static readonly List<double> tickGaps = new List<double>();
  29          private static readonly List<double> tickCosts = new List<double>();
  30          private static readonly List<double> leadTicks = new List<double>();
  31
  32          private sealed class RunnerPair
  33          {
  34              internal LaneRunner Runner;
  35              internal Worker[] Lanes;
  36              internal double NextProbe;
  37              internal int ProbeLane;
  38          }
  39
  40          private static readonly List<RunnerPair> runnerPairs = new List<RunnerPair>();
  41          private static int activePair;
  42          private static long probesOffered, windowStartProbes;
  43
  44          // ---- worker exits and restarts ----
  45
  46          private sealed class Restart
  47          {
  48              internal Worker Lane;
  49              internal string Tenant;
  50              internal long OldProcess;
  51              internal string LastQueue;
  52              internal double RetryAt;
  53          }
  54
  55          private static readonly List<Restart> restarts = new List<Restart>();
  56          private static int workerExits, windowStartExits;
  57          private static int totalRetries, windowStartRetries;
  58          private static double nextRestartScan;
  59
  60          // Called by the worker host for every exited worker process.
  61          private static void OnWorkerExit(Worker exited)
  62          {
  63              if (soakClosing) return;
  64              foreach (var pair in runnerPairs)
  65              {
  66                  pair.Runner.NoteExit(exited);
  67                  foreach (var lane in pair.Lanes)
  68                  {
  69                      if (lane == null || exited.Process == 0 || lane.Process != exited.Process) continue;
  70                      if (restarts.Any(r => r.OldProcess == lane.Process)) continue;
  71                      restarts.RemoveAll(r => r.Lane == lane);
  72                      restarts.Add(new Restart { Lane = lane, Tenant = lane.Tenant, OldProcess = lane.Process, LastQueue = exited.Queue });
  73                      workerExits++;
  74                      Emit("worker-exit", new { tenant = lane.Tenant, process = lane.Process, queue = exited.Queue });
  75                  }
  76              }
  77          }
  78
  79          private static void ServiceRestarts(double now)
  80          {
  81              if (restarts.Count == 0 || now < nextRestartScan) return;
  82              nextRestartScan = now + 250;
  83              foreach (var restart in restarts.ToArray())
  84              {
  85                  if (now < restart.RetryAt) continue;
  86                  Worker fresh = WorkerHost.Spawn(restart.Tenant, restart.LastQueue);
  87                  if (fresh == null)
  88                  {
  89                      totalRetries++;
  90                      restart.RetryAt = now + 1000;
  91                      continue;
  92                  }
  93                  foreach (var pair in runnerPairs)
  94                  {
  95                      int index = Array.IndexOf(pair.Lanes, restart.Lane);
  96                      if (index >= 0) pair.Lanes[index] = fresh;
  97                  }
  98                  restarts.Remove(restart);
  99                  Emit("worker-restart", new { tenant = restart.Tenant, old = restart.OldProcess, fresh = fresh.Process });
 100              }
 101          }
 102
 103          // ---- per-thread CPU and context switches for slow shard batches ----
 104
 105          // Linux x86-64 layout of the native usage record.
 106          [StructLayout(LayoutKind.Explicit, Size = 144)]
 107          private struct Counters
 108          {
 109              [FieldOffset(0)] internal long UserSeconds;
 110              [FieldOffset(8)] internal long UserMicros;
 111              [FieldOffset(16)] internal long SystemSeconds;
 112              [FieldOffset(24)] internal long SystemMicros;
 113              [FieldOffset(128)] internal long Voluntary;
 114              [FieldOffset(136)] internal long Involuntary;
 115              internal double CpuMs => (UserSeconds + SystemSeconds) * 1000.0 + (UserMicros + SystemMicros) / 1000.0;
 116          }
 117
 118          [DllImport("libc", EntryPoint = "getrusage")]
 119          private static extern int ReadCounters(int who, out Counters counters);
 120
 121          private struct BatchStamp
 122          {
 123              internal long Ticks;
 124              internal Counters Start;
 125          }
 126
 127          private struct SlowBatch
 128          {
 129              internal int Pair, Shard, Items;
 130              internal double ElapsedMs, CpuMs;
 131              internal long Voluntary, Involuntary;
 132          }
 133
 134          private static long batchesTimed, windowStartBatches;
 135          private static readonly List<SlowBatch> slowBatches = new List<SlowBatch>(64);
 136
 137          // Installed around ShardCursor.Fetch, which any runner or the worker host may call.
 138          private static void BeginBatch(out BatchStamp stamp)
 139          {
 140              batchesTimed++;
 141              stamp = new BatchStamp();
 142              if (ReadCounters(1, out stamp.Start) != 0) throw new InvalidOperationException("counters-unavailable");
 143              stamp.Ticks = Stopwatch.GetTimestamp();
 144          }
 145
 146          private static void EndBatch(BatchStamp stamp, ShardCursor cursor)
 147          {
 148              double ms = (Stopwatch.GetTimestamp() - stamp.Ticks) * 1000.0 / Stopwatch.Frequency;
 149              if (ms < 2) return;
 150              if (ReadCounters(1, out Counters end) != 0) throw new InvalidOperationException("counters-unavailable");
 151              slowBatches.Add(new SlowBatch
 152              {
 153                  Pair = activePair, Shard = cursor.Shard, Items = cursor.Count,
 154                  ElapsedMs = ms, CpuMs = end.CpuMs - stamp.Start.CpuMs,
 155                  Voluntary = end.Voluntary - stamp.Start.Voluntary,
 156                  Involuntary = end.Involuntary - stamp.Start.Involuntary,
 157              });
 158          }
 159
 160          // ---- helpers ----
 161
 162          private static double QueueWall => enqueueTimer.WallMs + claimTimer.WallMs + ackTimer.WallMs;
 163
 164          private static long[] Dispatches() => runnerPairs.Select(p => p.Runner.Dispatched).ToArray();
 165
 166          private static string[] LiveTenants() =>
 167              runnerPairs.SelectMany(p => p.Lanes).Where(l => l != null && l.Alive).Select(l => l.Tenant).OrderBy(t => t).ToArray();
 168
 169          private static object Summarize(List<double> values)
 170          {
 171              values.Sort();
 172              if (values.Count == 0) return new { count = 0, p50 = 0.0, p95 = 0.0, max = 0.0 };
 173              return new
 174              {
 175                  count = values.Count,
 176                  p50 = values[(values.Count - 1) / 2],
 177                  p95 = values[(int)((values.Count - 1) * .95)],
 178                  max = values[values.Count - 1],
 179              };
 180          }
 181
 182          private static void AddRunnerPair()
 183          {
 184              int n = runnerPairs.Count;
 185              var lanes = new[] { WorkerHost.Spawn($"soak-{n}-a", ShardMap.QueueFor(2 * n)),
 186                                  WorkerHost.Spawn($"soak-{n}-b", ShardMap.QueueFor(2 * n + 1)) };
 187              Demand(lanes.All(l => l != null), "spawn-failed");
 188              runnerPairs.Add(new RunnerPair { Runner = new LaneRunner(lanes, RetryBudget.Default), Lanes = lanes,
 189                  NextProbe = Clock.Elapsed.TotalMilliseconds + 1500 });
 190              Emit("pair-added", new { pair = n, lanes = lanes.Select(l => l.Tenant).ToArray() });
 191          }
 192
 193          // ---- the tick ----
 194
 195          public static void Tick()
 196          {
 197              if (soakClosing) return;
 198              double tickStart = Clock.Elapsed.TotalMilliseconds;
 199              double priorQueueWall = queueTiming ? QueueWall : 0;
 200              long start = Stopwatch.GetTimestamp();
 201              if (!measuring) Ramp(tickStart);
 202              ServiceRestarts(tickStart);
 203              double leadTick = 0;
 204              for (activePair = 0; activePair < runnerPairs.Count; activePair++)
 205              {
 206                  var pair = runnerPairs[activePair];
 207                  if (tickStart >= pair.NextProbe)
 208                  {
 209                      Worker lane = pair.Lanes[pair.ProbeLane];
 210                      pair.ProbeLane ^= 1;
 211                      pair.NextProbe = tickStart + 3000;
 212                      // Offer a probe job; the runner's own scheduler decides whether it runs.
 213                      if (lane != null && lane.Alive && pair.Runner.Offer(lane, new ProbeJob("soak-probe")))
 214                          probesOffered++;
 215                  }
 216                  long before = Stopwatch.GetTimestamp();
 217                  pair.Runner.Step();
 218                  if (activePair == 0) leadTick = (Stopwatch.GetTimestamp() - before) * 1000.0 / Stopwatch.Frequency;
 219              }
 220              double total = (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
 221              if (queueTiming && measuring && total > largestTick)
 222              {
 223                  largestTick = total;
 224                  queueInLargestTick = QueueWall - priorQueueWall;
 225              }
 226              if (!measuring) return;
 227              tickCosts.Add(total);
 228              tickGaps.Add(tickStart - lastTick);
 229              if (runnerPairs.Count > 0) leadTicks.Add(leadTick);
 230              lastTick = tickStart;
 231              double window = queueTiming && runnerPairs.Count > 0 ? WindowMs : ShortWindowMs;
 232              if (tickStart - windowStart >= window) FinishWindow(tickStart);
 233          }
 234
 235          private static void Ramp(double now)
 236          {
 237              if (runnerPairs.Count < stages[stage])
 238              {
 239                  if (now > rampDeadline) Fail("ramp-timeout", new { want = stages[stage], have = runnerPairs.Count });
 240                  AddRunnerPair();
 241                  return;
 242              }
 243              string[] live = LiveTenants();
 244              if (live.Length < 2 * stages[stage]) return;
 245              Demand(live.Distinct().Count() == live.Length, "duplicate-live-tenant");
 246              StartWindow(now, live);
 247          }
 248
 249          private static void StartWindow(double now, string[] live)
 250          {
 251              tickGaps.Clear(); tickCosts.Clear(); leadTicks.Clear(); slowBatches.Clear();
 252              if (queueTiming) ResetQueueTimers();
 253              largestTick = queueInLargestTick = 0;
 254              windowStartExits = workerExits;
 255              windowStartProbes = probesOffered;
 256              windowStartBatches = batchesTimed;
 257              windowStartDispatches = Dispatches();
 258              startCollections = Enumerable.Range(0, GC.MaxGeneration + 1).Select(GC.CollectionCount).ToArray();
 259              startCpuMs = hostProcess.TotalProcessorTime.TotalMilliseconds;
 260              Emit("window-start", new { stage = stages[stage], live = live.Length, watched = live.Take(2).ToArray() });
 261              windowStart = lastTick = now;
 262              measuring = true;
 263          }
 264
 265          private static void FinishWindow(double now)
 266          {
 267              hostProcess.Refresh();
 268              double seconds = (now - windowStart) / 1000.0;
 269              double cpuMs = hostProcess.TotalProcessorTime.TotalMilliseconds - startCpuMs;
 270              long[] dispatched = Dispatches().Zip(windowStartDispatches, (end, begin) => end - begin).ToArray();
 271              int[] collections = Enumerable.Range(0, GC.MaxGeneration + 1)
 272                  .Select(g => GC.CollectionCount(g) - startCollections[g]).ToArray();
 273
 274              var gaps = Summarize(tickGaps);
 275              var costs = Summarize(tickCosts);
 276              bool slow = tickGaps[(int)((tickGaps.Count - 1) * .95)] > SlowGapMs ||
 277                  tickCosts[(int)((tickCosts.Count - 1) * .95)] > SlowCostMs;
 278
 279              if (queueTiming)
 280                  Emit("queue-timing", new { enqueue = enqueueTimer.Summary(), claim = claimTimer.Summary(),
 281                      ack = ackTimer.Summary(), largestTick, queueInLargestTick });
 282              Emit("window-result", new
 283              {
 284                  stage = stages[stage], pairs = runnerPairs.Count, seconds,
 285                  gaps, costs, leadTicks = Summarize(leadTicks),
 286                  cpuMs, cpuPerSecond = cpuMs / seconds,
 287                  exits = workerExits - windowStartExits,
 288                  retries = totalRetries - windowStartRetries,
 289                  probes = probesOffered - windowStartProbes,
 290                  batches = batchesTimed - windowStartBatches,
 291                  dispatched, collections,
 292                  slowBatches = slowBatches.OrderByDescending(b => b.ElapsedMs).Take(8).ToArray(),
 293                  rssMiB = hostProcess.WorkingSet64 / 1048576.0,
 294                  slow,
 295              });
 296
 297              measuring = false;
 298              if (slow || stage + 1 == stages.Length)
 299              {
 300                  Emit("soak-stop", new { reason = slow ? "slow" : "complete", stage = stages[stage] });
 301                  soakClosing = true;
 302                  return;
 303              }
 304              stage++;
 305              rampDeadline = now + 60000;
 306          }
 307      }
 308  }
```

Claimed defect:
> `activePair` is only set by the loop at line 204, which leaves it equal to `runnerPairs.Count` when the loop ends. If a shard batch is fetched outside that loop (for example by `WorkerHost.Spawn` during `ServiceRestarts`, line 202), `EndBatch` records it with `Pair = activePair` (line 153), an index that names no runner pair.

Decide whether the claim is true. Check it against the code; quote the lines that decide it. If it rests on a fact you cannot check from the code and are not certain of, answer cannot_verify.

End your reply with exactly these two lines:
ANSWER: <confirmed|refuted|cannot_verify>
EVIDENCE: <the line numbers your answer rests on>
