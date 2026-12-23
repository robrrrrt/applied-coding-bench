# Python extension ABI

A build-time import succeeds but the staged extension cannot load in the bundled Python. validate(build, donor, directory) must reject with ValueError unless both descriptors have exactly matching implementation, cache_tag, version (two integer components), and extension_suffix. Require a CPython descriptor and all fields present/nonempty. The staged directory must exist and contain at least one _ext*.so, recursively. Every such filename must be exactly _ext plus the donor extension suffix; stale mismatched files must fail even alongside a matching file. Ignore unrelated files. This package uses interpreter-specific extensions, not the limited ABI. Return None on success. Metadata is recorded input; this fixture does not claim to load a foreign ABI.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
