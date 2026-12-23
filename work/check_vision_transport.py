"""Exercise loopback ownership with synthetic images and no GPU or API calls."""
from pathlib import Path
import socket
import subprocess
import sys
import threading
import http.client
import psutil
from unittest.mock import patch

from PIL import Image
from child_env import child_env
from local_vision import Viewer


SERVER="""
from http.server import BaseHTTPRequestHandler,HTTPServer
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"status":"ok"}')
    def do_POST(self):
        data=self.rfile.read(int(self.headers['Content-Length']))
        assert b'data:image/jpeg' in data
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"choices":[{"message":{"content":"synthetic"}}]}')
with HTTPServer(('127.0.0.1',0),Handler) as server:
    print(server.server_port,flush=True)
    server.serve_forever()
"""

def refused(fn,listener):
    try:fn()
    except RuntimeError as exc:assert 'Cannot verify' in str(exc)
    else:raise AssertionError('Accepted a socket owned by another process')
    peer,_=listener.accept()
    with peer:
        peer.settimeout(2)
        assert peer.recv(1)==b'', 'Sent data before verifying socket ownership'


viewer=Viewer(threading.Event())
# The Windows venv launcher delegates to a different PID. Launch Python directly.
proc=subprocess.Popen([sys._base_executable,'-c',SERVER],stdout=subprocess.PIPE,env=child_env(),
                      creationflags=subprocess.CREATE_NO_WINDOW)
try:
    viewer.proc=proc
    viewer.port=int(proc.stdout.readline())
    actual=viewer.port
    snapshots=[]
    requests=[]
    connections=psutil.net_connections
    request=http.client.HTTPConnection.request
    def snapshot(**kwargs):
        snapshots.append(1)
        return [] if len(snapshots)==1 else connections(**kwargs)
    def send(conn,*args,**kwargs):
        requests.append(len(snapshots))
        return request(conn,*args,**kwargs)
    def existing_child(*args,**kwargs):
        viewer.port=actual
        return proc
    with patch.object(Path,'is_file',return_value=True), \
         patch('local_vision.probe_devices',return_value='Vulkan0: NVIDIA GeForce RTX 5060'), \
         patch.object(subprocess,'Popen',side_effect=existing_child), \
         patch.object(psutil,'net_connections',side_effect=snapshot), \
         patch.object(http.client.HTTPConnection,'request',send):
        viewer.start()
        assert requests==[2]
    assert viewer.call('/health')=={'status':'ok'}
    image=Image.new('RGB',(32,32),'navy')
    snapshots.clear();requests.clear()
    with patch.object(psutil,'net_connections',side_effect=snapshot), \
         patch.object(http.client.HTTPConnection,'request',send):
        assert viewer.describe(image)=='synthetic'
        assert requests==[2]
    with patch.object(psutil,'net_connections',return_value=[]), \
         patch.object(http.client.HTTPConnection,'request') as sent, \
         patch.object(viewer.stop,'wait',return_value=True) as cancel:
        try:viewer.describe(image)
        except RuntimeError as exc:assert 'Cannot verify' in str(exc)
        else:raise AssertionError('Missing TCP ownership should cancel')
        cancel.assert_called_once()
        sent.assert_not_called()
    # Simulate a new listener after a successful health check.
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen()
        listener.settimeout(2)
        viewer.port=listener.getsockname()[1]
        refused(lambda:viewer.describe(image),listener)
    # Occupy the selected startup port while the expected child is still alive.
    with socket.socket() as listener:
        def start_child(command,**kwargs):
            listener.bind(('127.0.0.1',int(command[command.index('--port')+1])))
            listener.listen()
            listener.settimeout(2)
            return proc
        with patch.object(Path,'is_file',return_value=True), \
             patch('local_vision.probe_devices',return_value='Vulkan0: NVIDIA GeForce RTX 5060'), \
             patch.object(subprocess,'Popen',side_effect=start_child):
            refused(viewer.start,listener)
finally:
    viewer.stop.set()
    viewer.close()
    proc.stdout.close()
print('PASS: child health and inference accepted, unrelated sockets received zero bytes')
