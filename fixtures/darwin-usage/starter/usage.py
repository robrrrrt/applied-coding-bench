"""Read Darwin process usage via libproc."""

import ctypes
import os


class Usage(ctypes.Structure):
    _fields_ = [("uuid", ctypes.c_ubyte * 16)] + [
        (name, ctypes.c_uint64) for name in (
            "user system idle irq pageins wired resident read_bytes start exit "
            "child_user child_system child_idle child_irq child_pageins child_elapsed "
            "footprint written_bytes"
        ).split()
    ]


def snapshot(pid=None, query=None):
    if query is None:
        query = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True).proc_pid_rusage
        query.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        query.restype = ctypes.c_int
    usage = Usage()
    if query(os.getpid() if pid is None else pid, 2, ctypes.byref(usage)) != 0:
        raise OSError(ctypes.get_errno(), "proc_pid_rusage failed")
    return {key: getattr(usage, key) for key in ("footprint", "read_bytes", "pageins")}
