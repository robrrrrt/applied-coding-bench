using BenchFixture;

var counters = UsageReader.Thread();
Console.WriteLine($"voluntary={counters.Voluntary} involuntary={counters.Involuntary}");
