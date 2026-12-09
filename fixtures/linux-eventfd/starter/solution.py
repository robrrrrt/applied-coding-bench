import os
def drain_counter(fd):
    try:
        os.eventfd_read(fd)
        return 1
    except BlockingIOError:return 0
