# Go reader returns bytes and EOF together

ReadAll(io.Reader) loses final bytes with some valid Go readers. A Read call may return both n > 0 and an error. Preserve those bytes before handling the error: io.EOF finishes successfully, another error returns the partial data and that same error. Handle short reads and occasional (0, nil) reads before progress. Keep the exported function signature and do not require a particular reader implementation. The independent grader compiles and executes Go tests.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. The guest includes the pinned Go compiler; standard-library packages are sufficient.
