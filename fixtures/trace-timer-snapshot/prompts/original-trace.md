C# from a queue load test (QueueSoak.cs, a partial class). Line numbers are the file's.

```csharp
 162          private static double QueueWall => enqueueTimer.WallMs + claimTimer.WallMs + ackTimer.WallMs;
```

```csharp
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
```

Question: Assume `queueTiming` and `measuring` are true and nothing outside this method changes the queue timers. Does `QueueWall - priorQueueWall` (in the assignment to `queueInLargestTick`) include the queue time recorded while the `for (activePair = ...)` loop runs in this same call?

Before answering, list in execution order every line in the code above that assigns or otherwise changes `priorQueueWall` (including calls whose shown body does so), quoting each line. Then answer.

End your reply with exactly these two lines:
ANSWER: <yes|no>
EVIDENCE: <the line numbers your answer rests on>
