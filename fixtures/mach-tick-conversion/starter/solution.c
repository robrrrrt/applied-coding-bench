#include <stdint.h>
uint64_t ticks_to_ns(uint64_t ticks, uint32_t numer, uint32_t denom) {
    return ticks * numer / denom;
}
