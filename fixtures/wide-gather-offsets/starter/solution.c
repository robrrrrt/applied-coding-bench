#include <stdint.h>
uint64_t gather_offset(uint32_t row, uint32_t stride, uint32_t column) {
    uint32_t base = row * stride;
    return base + column;
}
