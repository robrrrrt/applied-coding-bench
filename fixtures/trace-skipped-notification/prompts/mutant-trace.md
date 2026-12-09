C# from a queue load test (QueueSoak.cs, a partial class). Line numbers are the file's.

```csharp
  61          private static void OnWorkerExit(Worker exited)
  62          {
  63              if (soakClosing) return;
  64              foreach (var pair in runnerPairs)
  65              {
  66                  foreach (var lane in pair.Lanes)
  67                  {
  68                      if (lane == null || exited.Process == 0 || lane.Process != exited.Process) continue;
  69                      if (restarts.Any(r => r.OldProcess == lane.Process)) continue;
  70                      pair.Runner.NoteExit(exited);
  71                      restarts.RemoveAll(r => r.Lane == lane);
  72                      restarts.Add(new Restart { Lane = lane, Tenant = lane.Tenant, OldProcess = lane.Process, LastQueue = exited.Queue });
  73                      workerExits++;
  74                      Emit("worker-exit", new { tenant = lane.Tenant, process = lane.Process, queue = exited.Queue });
  75                  }
  76              }
  77          }
```

Question: A runner's worker exits, and `restarts` already holds a Restart whose `OldProcess` equals that worker's `Process`. During this `OnWorkerExit` call, is `pair.Runner.NoteExit(exited)` called for the pair that owns the worker?

Before answering, list in execution order every line in the code above that decides whether `NoteExit` runs (including calls whose shown body does so), quoting each line. Then answer.

End your reply with exactly these two lines:
ANSWER: <yes|no>
EVIDENCE: <the line numbers your answer rests on>
