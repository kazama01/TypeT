"""Exercise loopback ownership with synthetic images and no GPU or API calls."""
from pathlib import Path
import socket
import tempfile
import subprocess
import sys
import threading
import time
import http.client
import psutil
import local_vision
from unittest.mock import Mock,patch

from PIL import Image
from child_env import child_env
from local_vision import Viewer,probe_devices

def check_expired_send():
    # Advance the clock during watchdog startup without running its callback.
    viewer=Viewer(threading.Event())
    viewer.port=12345
    viewer.proc=Mock(pid=42)
    viewer.proc.poll.return_value=None
    with patch.object(http.client,'HTTPConnection') as connect, \
         patch.object(local_vision,'socket_owners',return_value={42}), \
         patch.object(threading,'Thread') as watcher, \
         patch.object(time,'monotonic',return_value=10) as clock:
        def stall():clock.return_value=12
        watcher.return_value.start.side_effect=stall
        try:viewer.call('/v1/chat/completions',{'image':'synthetic'},timeout=2)
        except TimeoutError:pass
        else:raise AssertionError('Expired request accepted')
        watcher.return_value.start.assert_called_once()
        connect.return_value.request.assert_not_called()
        connect.return_value.close.assert_called_once()

check_expired_send()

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
sys.path.insert(0,sys.argv[2])
from local_vision import guard_server,spawn_guarded
from child_env import child_env
p=spawn_guarded([sys._base_executable,'-c',sys.argv[1]],env=child_env(),
                   stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW|4)
try:
    job=guard_server(p)
    print(p.pid,flush=True)
    print(int(p.stdout.readline()),flush=True)
    sys.stdin.readline()
    os._exit(0)
finally:p.kill()
"""
def read_signal(proc,timeout=6):
    lines=[]
    reader=threading.Thread(target=lambda:lines.append(proc.stdout.readline()),daemon=True)
    reader.start()
    reader.join(timeout)
    if reader.is_alive():
        proc.kill()
        proc.wait(timeout=3)
        raise TimeoutError('Supervisor readiness timed out')
    if not lines or not lines[0]:raise RuntimeError('Worker exited before readiness')
    return lines[0]

def check_abrupt_exit(server,timeout=6,*,silent=False):
    # Launch the supervisor directly so kill() cannot leave a venv redirector's
    # child blocked in the readiness handshake.
    packages=str(Path(sys.prefix)/'Lib'/'site-packages')
    parent=subprocess.Popen([sys._base_executable,'-c',parent_code,server,packages],
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                            env=child_env(),creationflags=subprocess.CREATE_NO_WINDOW)
    child=None
    try:
        child=psutil.Process(int(read_signal(parent)))
        if silent:
            try:read_signal(parent,timeout)
            except TimeoutError:return
            raise AssertionError('Silent server accepted')
        port=int(read_signal(parent,timeout))
        with socket.create_connection(('127.0.0.1',port),timeout=2):pass
        parent.stdin.write(b'\n');parent.stdin.flush()
        assert parent.wait(timeout=6)==0
        child.wait(timeout=4)
        with socket.socket() as check:
            check.settimeout(.5)
            assert check.connect_ex(('127.0.0.1',port))!=0
    finally:
        if parent.poll() is None:parent.kill()
        parent.wait(timeout=3)
        parent.stdin.close()
        parent.stdout.close()
        if child:
            try:child.wait(timeout=3)
            except psutil.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)
                raise

check_abrupt_exit(SERVER)
check_abrupt_exit('import time; time.sleep(30)',timeout=1,silent=True)
print('PASS: abrupt parent exit closed the synthetic server and listener')

# Kill the supervisor before resume. Exercise each production stream layout.
probe_parent="""
import sys,tempfile,subprocess
sys.path.insert(0,sys.argv[2])
import local_vision,isolated,actions
with tempfile.TemporaryFile() as output:
    null,pipe=subprocess.DEVNULL,subprocess.PIPE
    launch,src,sink,err={
        'probe':(local_vision.spawn_guarded,null,output,subprocess.STDOUT),
        'server':(local_vision.spawn_guarded,null,null,null),
        'app':(actions.spawn_guarded,null,output,null),
        'helper':(isolated.spawn,pipe,pipe,null)
    }[sys.argv[1]]
    payload="import pathlib,sys,time;pathlib.Path(sys.argv[1]).touch();time.sleep(30)"
    p=launch([sys._base_executable,'-I','-S','-c',payload,sys.argv[3]],stdin=src,stdout=sink,stderr=err,
             env=local_vision.child_env(),creationflags=subprocess.CREATE_NO_WINDOW)
    print(p.pid,flush=True)
    sys.stdin.readline()
"""
for role in ('probe','server','app','helper'):
    with tempfile.TemporaryDirectory() as folder,subprocess.Popen(
                          [sys._base_executable,'-c',probe_parent,role,str(Path(sys.prefix)/'Lib'/'site-packages'),str(Path(folder)/'ran')],
                          cwd=Path(__file__).resolve().parent,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          env=child_env(),creationflags=subprocess.CREATE_NO_WINDOW) as parent:
        child=psutil.Process(int(read_signal(parent)))
        try:
            assert child.is_running() and child.status()==psutil.STATUS_STOPPED
            parent.kill()
            parent.wait(timeout=5)
            child.wait(timeout=4)
            assert not (Path(folder)/'ran').exists()
        finally:
            if child.is_running():child.kill()
print('PASS: suspended probes, server and helpers exited with their supervisor')

viewer=Viewer(threading.Event())
# The Windows venv launcher delegates to a different PID. Launch Python directly.
proc=subprocess.Popen([sys._base_executable,'-c',SERVER],stdout=subprocess.PIPE,env=child_env(),
                      creationflags=subprocess.CREATE_NO_WINDOW)
try:
    viewer.proc=proc
    viewer.port=int(read_signal(proc))
    actual=viewer.port
    snapshots=[]
    requests=[]
    connections=local_vision.socket_owners
    request=http.client.HTTPConnection.request
    def snapshot(*args,**kwargs):
        snapshots.append(1)
        return [] if len(snapshots)==1 else connections(*args,**kwargs)
    def send(conn,*args,**kwargs):
        requests.append(len(snapshots))
        return request(conn,*args,**kwargs)
    def existing_child(*args,**kwargs):
        viewer.port=actual
        return proc
    with patch.object(Path,'is_file',return_value=True), \
         patch('local_vision.guard_server',return_value=None), \
         patch('local_vision.probe_devices',return_value='Vulkan0: NVIDIA GeForce RTX 5060'), \
         patch.object(local_vision,'spawn_guarded',side_effect=existing_child), \
         patch.object(local_vision,'socket_owners',side_effect=snapshot), \
         patch.object(http.client.HTTPConnection,'request',send):
        viewer.start()
        assert requests==[2]
    assert viewer.call('/health')=={'status':'ok'}
    image=Image.new('RGB',(32,32),'navy')
    snapshots.clear();requests.clear()
    with patch.object(local_vision,'socket_owners',side_effect=snapshot), \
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
    with patch.object(local_vision,'socket_owners',return_value=[]), \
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
             patch.object(local_vision,'spawn_guarded',side_effect=start_child):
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
    viewer.port=int(read_signal(viewer.proc))
    start=time.monotonic()
    try:viewer.call('/v1/chat/completions',timeout=.7)
    except TimeoutError:pass
    else:raise AssertionError('Trickling helper escaped the request deadline')
    assert time.monotonic()-start<3 and viewer.proc.poll() is not None
finally:
    viewer.close()
    viewer.proc.stdout.close()
print('PASS: slow streaming helper retired at the absolute deadline')

# Exercise a blocked HTTP read independently of the server process watcher.
for body_started in (False,True):
    pause="print('paused',flush=True); __import__('time').sleep(12)"
    line="self.wfile.write(b'{\"status\":\"ok\"}')" if body_started else 'self.send_response(200)'
    stalled=SERVER.replace(line,pause,1)
    viewer=Viewer(threading.Event())
    proc=subprocess.Popen([sys._base_executable,'-c',stalled],stdout=subprocess.PIPE,env=child_env(),
                          creationflags=subprocess.CREATE_NO_WINDOW)
    outcome=[]
    def read_stalled():
        try:viewer.call('/v1/chat/completions',timeout=8)
        except RuntimeError as exc:outcome.append(str(exc))
        finally:viewer.close()
    try:
        viewer.proc=proc
        viewer.port=int(read_signal(proc))
        thread=threading.Thread(target=read_stalled)
        thread.start()
        assert read_signal(proc).strip()==b'paused'
        viewer.stop.set()
        thread.join(2)
        assert not thread.is_alive() and outcome==['Vision request cancelled']
        assert proc.poll() is not None
    finally:
        viewer.close()
        proc.stdout.close()
print('PASS: cancellation interrupted both header and body reads before the deadline')

warming=SERVER.replace('def do_GET(self):','''def do_GET(self):
        if not getattr(self.server,'warmed',False):
            import time
            self.server.warmed=True
            time.sleep(2.3)
            return''')
viewer=Viewer(threading.Event())
proc=subprocess.Popen([sys._base_executable,'-c',warming],stdout=subprocess.PIPE,env=child_env(),
                      creationflags=subprocess.CREATE_NO_WINDOW)
try:
    port=int(read_signal(proc))
    def warming_child(*args,**kwargs):
        viewer.port=port
        return proc
    with patch.object(Path,'is_file',return_value=True), \
         patch('local_vision.probe_devices',return_value='Vulkan0: NVIDIA GeForce RTX 5060'), \
         patch('local_vision.guard_server',return_value=None), \
         patch.object(local_vision,'spawn_guarded',side_effect=warming_child) as spawn:
        viewer.start()
        spawn.assert_called_once()
        assert proc.poll() is None and viewer.call('/health')['status']=='ok'
finally:
    viewer.stop.set()
    viewer.close()
    proc.stdout.close()
print('PASS: slow health poll retried on the same process')

probe_code="""
import subprocess,time,sys
child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'])
print(child.pid,flush=True)
time.sleep(30)
"""
spawn_suspended=local_vision.spawn_guarded
def check_probe_launch():
    from concurrent.futures import ThreadPoolExecutor
    options=dict(env=child_env(),creationflags=subprocess.CREATE_NO_WINDOW)
    for cancel in (True,False):
        entered,release,stop=threading.Event(),threading.Event(),threading.Event()
        children=[]
        def delayed(command,**kwargs):
            entered.set()
            assert release.wait(3)
            proc=spawn_suspended([sys._base_executable,'-I','-S','-c','pass'],**kwargs)
            children.append(proc)
            return proc
        with patch.object(local_vision,'spawn_guarded',delayed),ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(probe_devices,stop,options,5 if cancel else .02)
            try:
                assert entered.wait(1)
                if cancel:
                    stop.set()
                    assert future.result(1) is None
                else:assert isinstance(future.exception(1),TimeoutError)
            finally:release.set()
            until=time.monotonic()+2
            while local_vision._probe_launch.locked() and time.monotonic()<until:time.sleep(.01)
            assert len(children)==1 and children[0].poll() is not None and children[0].stdout.closed
    clock=Mock(wraps=time)
    clock.monotonic.return_value=time.monotonic()
    waited=[]
    def late_exit(command,**kwargs):
        proc=spawn_suspended([sys._base_executable,'-I','-S','-c','pass'],**kwargs)
        wait=proc.wait
        def delayed_wait(timeout):
            result=wait(3)
            waited.append(timeout)
            clock.monotonic.return_value+=20
            return result
        proc.wait=delayed_wait
        return proc
    with patch.object(local_vision,'spawn_guarded',late_exit),patch.object(local_vision,'time',clock):
        try:probe_devices(threading.Event(),options,10)
        except TimeoutError:assert len(waited)==1
        else:raise AssertionError('Late GPU discovery result accepted')
check_probe_launch()
for cancel in (True,False):
    stop=threading.Event()
    probes=[]
    def test_probe(command,**kwargs):
        assert kwargs['creationflags']&4
        proc=spawn_suspended([sys._base_executable,'-c',probe_code],**kwargs)
        probes.append(proc)
        return proc
    import local_vision
    guard=local_vision.guard_server
    children=[]
    def watch_probe(proc,token):
        job=guard(proc,token)
        until=time.monotonic()+3
        while time.monotonic()<until:
            children.extend(p for p in psutil.Process(proc.pid).children() if p.name()!='conhost.exe')
            if children:break
            time.sleep(.02)
        if cancel:stop.set()
        return job
    with patch.object(local_vision,'spawn_guarded',test_probe),patch('local_vision.guard_server',watch_probe):
        try:probe_devices(stop,dict(env=child_env(),creationflags=subprocess.CREATE_NO_WINDOW),timeout=.7)
        except TimeoutError:assert not cancel
        else:assert cancel
    assert probes[0].poll() is not None and children and not any(p.is_running() for p in children)
print('PASS: probe cancellation and timeout reaped descendants')

# A successful probe can exit while a helper still owns the output handle.
# Signal that helper at rewind and check that it can no longer move the cursor.
import tempfile
def check_late_writer(tmp,apps,expired=False):
    ready=Path(tmp)/'ready'
    rewind=Path(tmp)/'rewind'
    spawn_now=Path(tmp)/'spawn'
    outcome=Path(tmp)/'outcome'
    child_code="""
from pathlib import Path
import sys,time,os,subprocess
Path(sys.argv[1]).write_text(str(os.getpid()))
while not Path(sys.argv[3]).exists():time.sleep(.005)
try:
    subprocess.Popen([sys.executable,'-I','-S','-c','import time;time.sleep(10)'],stdout=sys.stdout)
except OSError as exc:result=str(exc.winerror)
else:result='spawned'
Path(sys.argv[4]).write_text(result)
while not Path(sys.argv[2]).exists():time.sleep(.005)
print('late write',flush=True)
"""
    successful_probe="""
from pathlib import Path
import sys,subprocess,time
print('Vulkan0: Intel',flush=True)
subprocess.Popen([sys.executable,'-I','-S','-c',*sys.argv[1:]],stdout=sys.stdout)
ready=Path(sys.argv[2])
while not ready.exists() or not ready.stat().st_size:time.sleep(.005)
"""
    def launch_probe(command,**kwargs):
        if expired:
            assert '--list-devices' in command,'Expired discovery started the vision server'
            kwargs['cwd']=tmp
        return spawn_suspended([sys._base_executable,'-I','-S','-c',successful_probe,
                           child_code,str(ready),str(rewind),str(spawn_now),str(outcome)],**kwargs)
    terminate=local_vision.kernel.TerminateJobObject
    def race_termination(job,code):
        # The original probe has exited. Its surviving writer tries to
        # create another writer between the snapshot and job termination.
        spawn_now.touch()
        deadline=time.monotonic()+3
        while not outcome.exists() or not outcome.stat().st_size:
            assert time.monotonic()<deadline
            time.sleep(.01)
        return terminate(job,code)
    with tempfile.TemporaryFile() as output:
        real_seek=output.seek
        def checked_seek(*args):
            result=real_seek(*args)
            rewind.touch()
            assert not psutil.pid_exists(int(ready.read_text()))
            return result
        import actions
        with patch.object(actions,'spawn_guarded',launch_probe),patch.object(tempfile,'TemporaryFile',return_value=output), \
             patch.object(local_vision,'spawn_guarded',launch_probe), \
             patch.object(output,'seek',checked_seek), \
             patch.object(local_vision.kernel,'TerminateJobObject',race_termination), \
             patch.object(local_vision.kernel,'CloseHandle',wraps=local_vision.kernel.CloseHandle) as closed:
            if apps:
                devices=actions._start_apps(['synthetic'],lambda:True,child_env()).decode()
            elif expired:
                # Advance only the probe's clock, after real descendant cleanup.
                clock=Mock(wraps=time)
                cleanup=local_vision.stop_probe_job
                def slow_cleanup(job,proc):
                    cleanup(job,proc)
                    clock.monotonic.return_value=time.monotonic()+16
                with patch.object(local_vision,'time',clock),patch.object(Path,'is_file',return_value=True), \
                     patch.object(local_vision,'stop_probe_job',slow_cleanup):
                    try:Viewer(threading.Event()).start()
                    except TimeoutError:pass
                    else:raise AssertionError('Expired GPU discovery result used')
                assert not psutil.pid_exists(int(ready.read_text())) and not rewind.exists()
                closed.assert_called_once()
                return
            else:
                devices=probe_devices(threading.Event(),dict(env=child_env(),creationflags=subprocess.CREATE_NO_WINDOW))
            assert outcome.read_text()=='1816'  # ERROR_NOT_ENOUGH_QUOTA
            assert devices.strip()=='Vulkan0: Intel' and rewind.exists()
            closed.assert_called_once()
for apps in (False,True):
    with tempfile.TemporaryDirectory() as tmp:check_late_writer(tmp,apps)
with tempfile.TemporaryDirectory() as tmp:check_late_writer(tmp,False,expired=True)
print('PASS: GPU and app probes denied late children, retired writers before rewind and closed each job once')
