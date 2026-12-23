# CMake incremental rebuild

A clean Ninja build succeeds, but deleting generated/value.h makes the next build fail instead of regenerating it. Repair the CMake build graph so all generator outputs are accounted for. Keep the generator, generated/stamp and generated/value.h paths, and demo executable contract. An unchanged subsequent build must be a no-op: do not solve this by regenerating on every build. The grader configures with CMake and Ninja, builds, deletes only the header, rebuilds and runs the program (42). It also checks that the next unchanged build does not invoke the generator again.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
