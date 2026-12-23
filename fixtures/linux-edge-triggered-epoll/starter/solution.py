import select
class EdgeReader:
    def __init__(self,sock):
        self.sock=sock;self.old=sock.gettimeout();sock.setblocking(False)
        self.poller=select.epoll();self.poller.register(sock.fileno(),select.EPOLLIN|select.EPOLLET)
    def read_ready(self,timeout):
        if not self.poller.poll(timeout):return b''
        return self.sock.recv(4096)
    def close(self):self.poller.close();self.sock.settimeout(self.old)
