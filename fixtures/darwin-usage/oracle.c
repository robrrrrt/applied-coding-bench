#include <stddef.h>
#include <stdint.h>
#include <sys/resource.h>

size_t usage_size(void) { return sizeof(struct rusage_info_v2); }
size_t footprint_offset(void) { return offsetof(struct rusage_info_v2, ri_phys_footprint); }
size_t read_offset(void) { return offsetof(struct rusage_info_v2, ri_diskio_bytesread); }
size_t pageins_offset(void) { return offsetof(struct rusage_info_v2, ri_pageins); }

int fill_usage(int pid, int flavor, void *out) {
    if (pid != 12345 || flavor != RUSAGE_INFO_V2) return -1;
    struct rusage_info_v2 *r = out;
    *r = (struct rusage_info_v2){
        .ri_pageins = 35, .ri_wired_size = 77, .ri_resident_size = 211,
        .ri_phys_footprint = UINT64_C(0x100001234),
        .ri_proc_start_abstime = 16, .ri_child_elapsed_abstime = 12,
        .ri_diskio_bytesread = UINT64_C(0x200004321), .ri_diskio_byteswritten = 19
    };
    return 0;
}
