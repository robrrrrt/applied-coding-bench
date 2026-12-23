import os
def consume_expirations(fd,read=os.read):
    try:
        data=read(fd,8)
        return 1 if data else 0
    except BlockingIOError:return 0
