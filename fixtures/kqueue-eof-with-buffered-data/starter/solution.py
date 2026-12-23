import contextlib
import select,time
def read_to_eof(sock,timeout=2):
    old=sock.gettimeout();sock.setblocking(False);out=[]
    try:
        with contextlib.closing(select.kqueue()) as queue:
            event=select.kevent(sock.fileno(),filter=select.KQ_FILTER_READ,flags=select.KQ_EV_ADD)
            queue.control([event],0)
            deadline=time.monotonic()+timeout
            while True:
                remain=deadline-time.monotonic()
                if remain<=0:raise TimeoutError()
                events=queue.control(None,1,remain)
                if not events:raise TimeoutError()
                if events[0].flags&select.KQ_EV_EOF:return b''.join(out)
                data=sock.recv(4096)
                if not data:return b''.join(out)
                out.append(data)
    finally:sock.settimeout(old)
