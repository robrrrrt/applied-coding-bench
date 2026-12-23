using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;
using BenchFixture;

static class Grade
{
    [DllImport("oracle")] static extern nuint usage_size();
    [DllImport("oracle")] static extern nuint voluntary_offset();
    [DllImport("oracle")] static extern nuint involuntary_offset();
    [DllImport("oracle")] static extern int thread_selector();
    [DllImport("oracle")] static extern int child_selector();
    [DllImport("oracle")] static extern int fill_usage(int who, out RUsage usage);

    // null means the check could not run. It never counts as a pass.
    static readonly Dictionary<string, bool?> Checks = new();
    static readonly Dictionary<string, object> Details = new();

    static void Record(string name, bool? passed, string? reason = null)
    {
        Checks[name] = passed;
        Details[name] = new { status = passed is true ? "pass" : passed is false ? "fail" : "not_run", reason };
    }

    static void Check(string name, Func<bool> test)
    {
        try { Record(name, test()); }
        catch (Exception error) { Record(name, false, $"{error.GetType().Name}: {error.Message}"); }
    }

    static void Injected(string scope, Func<UsageReader.Query?, (long, long)> read,
                         int expectedSelector, (long, long) expectedRecord, bool safeSize)
    {
        int? observedSelector = null;
        int Query(int who, out RUsage usage) {
            observedSelector = who;
            // Selector observation is safe even when the native buffer layout is not.
            usage = default;
            return safeSize ? fill_usage(who, out usage) : 0;
        }
        try {
            var record = read(Query);
            Record(scope + "_record", safeSize ? record == expectedRecord : null,
                   safeSize ? null : "Native record injection requires a matching struct size.");
        } catch (Exception error) {
            Record(scope + "_record", null,
                   $"No record returned: {error.GetType().Name}: {error.Message}");
        }
        Record(scope + "_selector", observedSelector.HasValue ? observedSelector == expectedSelector : null,
               observedSelector.HasValue ? $"Observed {observedSelector}; expected {expectedSelector}."
                                         : "The method did not invoke the injected query.");
    }

    public static int Main(string[] args)
    {
        Check("starter_smoke", () => args.Length == 1 && int.Parse(args[0]) == 0);
        Check("size", () => (nuint)Marshal.SizeOf<RUsage>() == usage_size());
        Check("voluntary_offset", () => (nuint)Marshal.OffsetOf<RUsage>("Voluntary") == voluntary_offset());
        Check("involuntary_offset", () => (nuint)Marshal.OffsetOf<RUsage>("Involuntary") == involuntary_offset());
        bool safeSize = Checks["size"] is true;
        Injected("thread", UsageReader.Thread, thread_selector(), (4294967317L, 43L), safeSize);
        Injected("child", UsageReader.Children, child_selector(), (19L, 4294967339L), safeSize);
        if (safeSize) {
            Check("live_thread", () => {
                var worker = Task.Run(() => UsageReader.Thread()).GetAwaiter().GetResult();
                return worker.Voluntary >= 0 && worker.Involuntary >= 0;
            });
            Check("live_children", () => {
                using var child = Process.Start("/bin/true")!;
                child.WaitForExit();
                var reaped = UsageReader.Children();
                return reaped.Voluntary >= 0 && reaped.Involuntary >= 0;
            });
        } else {
            Record("live_thread", null, "Native call requires a matching struct size.");
            Record("live_children", null, "Native call requires a matching struct size.");
        }
        bool passed = Checks.Values.All(value => value is true);
        Console.WriteLine(JsonSerializer.Serialize(new { grader_version = "linux-usage/2", checks = Checks,
                                                        details = Details, passed }));
        return passed ? 0 : 1;
    }
}
