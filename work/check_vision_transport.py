"""Exercise loopback ownership with synthetic images and no GPU or API calls."""
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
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


# Abrupt exit skips all Python cleanup. A synthetic loopback server must still
# disappear when Windows closes its parent's last job handle.
parent_code="""
import os,sys,subprocess
from local_vision import guard_server
from child_env import child_env
p=subprocess.Popen([sys._base_executable,'-c',sys.argv[1]],env=child_env(),
                   stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW|4)
try:
    job=guard_server(p)
    print(p.pid,int(p.stdout.readline()),flush=True)
    sys.stdin.readline()
    os._exit(0)
finally:p.kill()
"""
with subprocess.Popen([sys.executable,'-c',parent_code,SERVER],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                      env=child_env(),creationflags=subprocess.CREATE_NO_WINDOW) as parent:
    pid,port=map(int,parent.stdout.readline().split())
    child=psutil.Process(pid)
    try:
        with socket.create_connection(('127.0.0.1',port),timeout=2):pass
        parent.communicate(b'\n',timeout=6)
        child.wait(timeout=4)
        with socket.socket() as check:
            check.settimeout(.5)
            assert check.connect_ex(('127.0.0.1',port))!=0
    finally:
        if child.is_running():child.kill()
print('PASS: abrupt parent exit closed the synthetic server and listener')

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
         patch('local_vision.guard_server',return_value=None), \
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
    # The interrupt monitor also waits on this event. Cancel only the caller
    # retrying the ownership check, without racing the monitor's real wait.
    wait=viewer.stop.wait
    retries=[]
    def cancel_retry(timeout):
        if threading.current_thread() is not threading.main_thread():return wait(timeout)
        retries.append(timeout)
        return True
    with patch.object(psutil,'net_connections',return_value=[]), \
         patch.object(http.client.HTTPConnection,'request') as sent, \
         patch.object(viewer.stop,'wait',cancel_retry):
        try:viewer.describe(image)
        except RuntimeError as exc:assert 'Cannot verify' in str(exc)
        else:raise AssertionError('Missing TCP ownership should cancel')
        assert len(retries)==1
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
             patch('local_vision.guard_server',return_value=None), \
             patch('local_vision.probe_devices',return_value='Vulkan0: NVIDIA GeForce RTX 5060'), \
             patch.object(subprocess,'Popen',side_effect=start_child):
            refused(viewer.start,listener)
finally:
    viewer.stop.set()
    viewer.close()
    proc.stdout.close()
print('PASS: child health and inference accepted, unrelated sockets received zero bytes')

slow=SERVER.replace("self.wfile.write(b'{\"status\":\"ok\"}')","""import time
        for i in range(100):
            self.wfile.write(b' ')
            self.wfile.flush()
            time.sleep(.05)""")
viewer=Viewer(threading.Event())
viewer.proc=subprocess.Popen([sys._base_executable,'-c',slow],stdout=subprocess.PIPE,env=child_env(),
                             creationflags=subprocess.CREATE_NO_WINDOW)
try:
    viewer.port=int(viewer.proc.stdout.readline())
    start=time.monotonic()
    try:viewer.call('/health',timeout=.7)
    except TimeoutError:pass
    else:raise AssertionError('Trickling helper escaped the request deadline')
    assert time.monotonic()-start<3 and viewer.proc.poll() is not None
finally:
    viewer.close()
    viewer.proc.stdout.close()
print('PASS: slow streaming helper retired at the absolute deadline')
