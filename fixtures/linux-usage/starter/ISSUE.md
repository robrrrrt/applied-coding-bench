# Thread and child reports are inconsistent

A worker thread's context-switch report appears to follow completed child
processes. Voluntary and involuntary switches are also inconsistent with native
measurements. Repair the ARM64 Linux libc binding and preserve the
`UsageReader.Thread` and `UsageReader.Children` reports. The reports return
the voluntary count first. Run `dotnet run --project Usage.csproj` for a smoke test.
