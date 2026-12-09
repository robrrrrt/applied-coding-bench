#define _GNU_SOURCE
#include <stddef.h>
#include <sys/resource.h>

size_t usage_size(void) { return sizeof(struct rusage); }
size_t voluntary_offset(void) { return offsetof(struct rusage, ru_nvcsw); }
size_t involuntary_offset(void) { return offsetof(struct rusage, ru_nivcsw); }
int thread_selector(void) { return RUSAGE_THREAD; }
int child_selector(void) { return RUSAGE_CHILDREN; }

int fill_usage(int who, struct rusage *out) {
    *out = (struct rusage){0};
    if (who == RUSAGE_THREAD) {
        out->ru_nvcsw = 4294967317L;
        out->ru_nivcsw = 43;
    } else if (who == RUSAGE_CHILDREN) {
        out->ru_nvcsw = 19;
        out->ru_nivcsw = 4294967339L;
    } else return -1;
    return 0;
}
