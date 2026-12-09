# Relocated executable and dylib

build(destination) in solution.py compiles the supplied C executable and dylib into destination/bin/demo and destination/lib/libanswer.dylib. The bundle must keep working after the whole directory is relocated and the original directory is removed, regardless of working directory or spaces in its path. Keep library lookup inside the relocated bundle; do not copy to system library directories or rely on DYLD environment variables. The executable prints 42. Repair the build/link settings; the grader uses the installed macOS compiler and dyld.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
