# Linux cgroup accounting

effective_limits(leaf, mount, host_cpus, host_memory) reads a cgroup v2 directory tree supplied on disk. Walk from leaf up to and including mount. Each optional cpu.max has quota period or max period; memory.max has a nonnegative integer or max. The effective CPU quota is the minimum finite quota/period among ancestors and host_cpus; keep fractional CPUs. Memory is the minimum finite ancestor byte limit and host_memory. Missing files impose no extra limit. Reject a leaf outside mount with ValueError. Inputs are valid kernel-format records. This reads a virtual filesystem fixture and does not change host cgroups.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
