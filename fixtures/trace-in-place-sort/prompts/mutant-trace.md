C# from a queue load test (QueueSoak.cs, a partial class). Line numbers are the file's.

```csharp
 274              var gaps = Summarize(new List<double>(tickGaps));
 275              var costs = Summarize(tickCosts);
 276              bool slow = tickGaps[(int)((tickGaps.Count - 1) * .95)] > SlowGapMs ||
 277                  tickCosts[(int)((tickCosts.Count - 1) * .95)] > SlowCostMs;
```

```csharp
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
```

Question: When the expression `tickGaps[(int)((tickGaps.Count - 1) * .95)]` in the `bool slow = ...` statement is evaluated, is `tickGaps` sorted in ascending order?

Before answering, list in execution order every line in the code above that assigns, reorders or otherwise changes `tickGaps` (including calls whose shown body does so), quoting each line. Then answer.

End your reply with exactly these two lines:
ANSWER: <yes|no>
EVIDENCE: <the line numbers your answer rests on>
