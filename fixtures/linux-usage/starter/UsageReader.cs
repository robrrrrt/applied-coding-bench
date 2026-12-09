using System.Runtime.InteropServices;

namespace BenchFixture;

[StructLayout(LayoutKind.Sequential)]
public struct RUsage
{
    public long UserSeconds, UserMicros, SystemSeconds, SystemMicros;
    public long MaxRss, IxRss, IdRss, IsRss, MinorFaults, MajorFaults, Swaps;
    public long InBlock, OutBlock, MsgSent, MsgReceived, Signals;
    public long Involuntary, Voluntary;
}

public static class UsageReader
{
    public delegate int Query(int who, out RUsage usage);

    [DllImport("libc", EntryPoint = "getrusage", SetLastError = true)]
    private static extern int GetRUsage(int who, out RUsage usage);

    public static (long Voluntary, long Involuntary) Thread(Query? query = null)
        => Read(-1, query ?? GetRUsage);

    public static (long Voluntary, long Involuntary) Children(Query? query = null)
        => Read(-1, query ?? GetRUsage);

    private static (long, long) Read(int who, Query query)
    {
        if (query(who, out var usage) != 0)
            throw new InvalidOperationException($"getrusage failed for selector {who}");
        return (usage.Voluntary, usage.Involuntary);
    }
}
