"""Disposable, offline fixtures for native calls that stop responding."""
import socket,sys,threading,time
from unittest.mock import Mock,patch
from pathlib import Path
import actions,isolated,local_vision

spawn=isolated.spawn
processes=[]
def fixture(code):
    def start(argv,**options):
        proc=spawn([sys._base_executable,'-I','-S','-c',code],**options)
        processes.append(proc)
        return proc
    return patch.object(isolated,'spawn',start)

blocked='import time; time.sleep(30)'
request="import sys; sys.stdin.buffer.readline(); print('BEGIN',flush=True); assert sys.stdin.buffer.readline()==b'OK\\n'; "
for op,script in [('inspect',blocked),('capture',request+blocked),('click',request+blocked)]:
    begin=Mock(side_effect=lambda handoff=None:handoff() is None if handoff else True)
    with fixture(script):
        try:isolated.run(op,[],time.monotonic()+.65,begin=begin)
        except TimeoutError:pass
        else:raise AssertionError('Native helper escaped its deadline')
    assert processes[-1].poll() is not None
    assert begin.call_count==int(op!='inspect')
    if op=='capture':
        with fixture(request+"print('[1,1]',flush=True);sys.stdout.buffer.write(b'abc')"):
            assert isolated.run(op,[],time.monotonic()+2,begin=lambda:True).tobytes()==b'abc'
    elif op=='inspect':
        with fixture("import sys;sys.stdin.buffer.readline();print('[1,2,3]')"):
            assert isolated.run(op,[],time.monotonic()+2)==[1,2,3]
    else:
        approved=Mock(side_effect=lambda handoff:handoff() is None)
        with fixture(request+"print('true')"):
            assert isolated.run('click',[],time.monotonic()+2,begin=approved) is True
        approved.assert_called_once()

# A pending click can be revoked before the actual pipe write.
consent=threading.Event()
consent.set()
def revoked(handoff):
    consent.clear()
    handoff()
    raise AssertionError('A revoked grant reached the worker')
with fixture(request+"print('true')"):
    try:isolated.run('click',[],time.monotonic()+2,consent.is_set,revoked)
    except isolated.Cancelled:pass
    else:raise AssertionError('Revoked click was accepted')
assert processes[-1].poll() is not None

# The actual capture helper must ask before accessing any pixels.
deny=Mock(return_value=False)
try:isolated.run('capture',[],time.monotonic()+3,begin=deny)
except isolated.Cancelled:pass
else:raise AssertionError('Capture proceeded without approval')
deny.assert_called_once()

# A descendant holding an inherited pipe must not extend the deadline.
descendant="""import subprocess,sys
subprocess.Popen([sys.executable,'-I','-S','-c','import time; time.sleep(5)'],
                 stdout=sys.stdout,stderr=sys.stderr)
"""
with fixture(descendant):
    start=time.monotonic()
    try:isolated.run('inspect',[],start+.7)
    except TimeoutError:pass
    else:raise AssertionError('Inherited pipe kept helper alive')
    assert time.monotonic()-start<2.5

# A momentary stop still transfers ownership of a late child to cleanup.
import guarded
release=threading.Event()
slot=threading.Lock()
child=object()
def pending():
    assert release.wait(3)
    return child
with patch.object(guarded,'dispose') as dispose:
    transient=Mock()
    transient.is_set.side_effect=[False,True,False]
    try:assert guarded.launch_until(pending,transient,time.monotonic()+2,slot) is None
    finally:release.set()
    assert slot.acquire(timeout=2)
    slot.release()
    dispose.assert_called_once_with(child)

stop=threading.Event()
with fixture(blocked) as start_search,patch.object(actions,'folder',return_value=Path('.')):
    before=len(processes)
    def cancel_after_spawn(*args,**kw):
        child=start_search(*args,**kw)
        stop.set()
        return child
    with patch.object(isolated,'spawn',cancel_after_spawn):
        start=time.monotonic()
        assert actions.search('sample',start+8,lambda:not stop.is_set()) is None
    assert len(processes)==before+1 and stop.is_set()
    assert time.monotonic()-start<2 and processes[before].poll() is not None

with socket.socket() as listener,fixture(blocked):
    listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2)
    viewer=local_vision.Viewer(threading.Event())
    viewer.port=listener.getsockname()[1]
    viewer.proc=Mock()
    viewer.proc.poll.return_value=None
    start=time.monotonic()
    threading.Timer(.35,viewer.stop.set).start()
    try:viewer.call('/health',timeout=10)
    except isolated.Cancelled:pass
    else:raise AssertionError('Stalled ownership scan was not cancelled')
    assert time.monotonic()-start<2 and processes[-1].poll() is not None
    peer,_=listener.accept()
    with peer:
        peer.settimeout(1)
        assert not peer.recv(1)
print('PASS: hung native workers reaped, retries accepted, cancelled search and ownership scan stopped')

# Cancellation must return even while CreateProcess is stuck, and a late
# suspended process must be reaped without running user code.
from concurrent.futures import ThreadPoolExecutor
for server in (False,True):
    gate=threading.Event()
    entered=threading.Event()
    cancel=threading.Event()
    late=[]
    def create(argv,**options):
        entered.set()
        assert gate.wait(5)
        proc=spawn([sys._base_executable,'-I','-S','-c',blocked],**options)
        late.append(proc)
        return proc
    with patch.object(Path,'is_file',return_value=True), \
         patch.object(local_vision,'probe_devices',return_value='Vulkan0: NVIDIA GeForce RTX 5060'), \
         patch.object(local_vision,'spawn_guarded',create),patch.object(isolated,'spawn',create), \
         patch.object(local_vision.psutil.Process,'resume') as resume,ThreadPoolExecutor(1) as pool:
        if server:
            slot=local_vision._server_launch
            fut=pool.submit(local_vision.Viewer(cancel).start)
        else:
            slot=isolated._launch['resolve']
            fut=pool.submit(isolated.run,'resolve',[],time.monotonic()+10,lambda:not cancel.is_set())
        try:
            assert entered.wait(2)
            cancel.set()
            if server:assert fut.result(1) is None
            else:assert isinstance(fut.exception(1),isolated.Cancelled)
        finally:gate.set()
        assert slot.acquire(timeout=3)
        slot.release()
        assert len(late)==1 and late[0].poll() is not None
        resume.assert_not_called()
print('PASS: cancellation during DNS and vision process creation')
