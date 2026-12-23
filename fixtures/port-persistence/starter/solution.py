import json,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body=b'ok';self.send_response(200);self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass
class Service:
    def __init__(self,path):self.path=Path(path);self.config=json.loads(self.path.read_text());self.server=None
    def start(self):
        self.server=ThreadingHTTPServer(('127.0.0.1',self.config['port']),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);self.thread.start()
        return self.server.server_port
    def stop(self):
        if self.server:self.server.shutdown();self.server.server_close();self.thread.join();self.server=None
    def change_port(self,port):
        data=json.loads(self.path.read_text());data['port']=port;self.path.write_text(json.dumps(data))
        if self.server:self.stop();return self.start()
