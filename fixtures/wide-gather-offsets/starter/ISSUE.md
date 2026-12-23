# Wide gather offsets

The gather-index helper returns wrong offsets for large logical tensors. Repair uint64_t gather_offset(uint32_t row, uint32_t stride, uint32_t column) in solution.c so it computes row * stride + column exactly, with no intermediate truncation. Inputs and exact result fit the declared unsigned types; column is below stride. The grader checks arithmetic without allocating a giant tensor. This fixture does not claim to test the GPU kernel itself.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. `solution.c` is compiled as the library's single C translation unit.
