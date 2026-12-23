# Mach tick conversion

ticks_to_ns(ticks, numer, denom) converts Mach-style clock ticks using a supplied timebase. Return floor(ticks * numer / denom) as uint64_t. Numerator and denominator are positive 32-bit integers; the exact result fits uint64_t, but the intermediate product may not. Preserve precision without floating point. This injected-timebase fixture is portable C arithmetic, not a claim that every Mac uses a non-unit timebase.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. `solution.c` is compiled as the library's single C translation unit.
