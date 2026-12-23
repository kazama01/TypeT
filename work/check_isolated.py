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

stop=threading.Event()
with fixture(blocked),patch.object(actions,'folder',return_value=Path('.')):
    start=time.monotonic()
    threading.Timer(.35,stop.set).start()
    assert actions.search('sample',start+8,lambda:not stop.is_set()) is None
    assert time.monotonic()-start<2 and processes[-1].poll() is not None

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
