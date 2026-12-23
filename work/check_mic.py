from pathlib import Path
import spending,tempfile
from types import SimpleNamespace as Obj
scratch=tempfile.TemporaryDirectory()
import mic_settings
mic_settings.FILE=Path(scratch.name)/'mic.json'
from dataclasses import asdict,replace
from unittest.mock import patch
import json
import threading,time,ctypes
from mic_control import MicKey
entered=threading.Event()
release=threading.Event()
def blocked():
    entered.set()
    release.wait(4)
old=MicKey(blocked,7,mic_settings.KEYS['F9'])
assert old.active and ctypes.windll.user32.PostThreadMessageW(old.tid,0x312,1,0)
assert entered.wait(1)
switched=[]
def rebind():
    switched.append(mic_settings.apply(old,mic_settings.Settings(key='F10',mods=7),lambda:None))
pending=threading.Thread(target=rebind)
pending.start()
try:
    assert old.retiring.wait(1)
    pending.join(.65)
    assert not pending.is_alive() and switched[0].active and not old.active
    assert old.thread.is_alive() and MicKey.cleanup_pending(old.combo)
finally:
    release.set()
    pending.join(2)
    old.thread.join(2)
assert not old.active and len(switched)==1
switched[0].close()
switched[0].thread.join(2)
# The native unregistration itself may also stall. A successor must wait
# off the caller thread and must not race the chord still owned by Windows.
native_unregister=ctypes.windll.user32.UnregisterHotKey
entered.clear();release.clear()
def slow_unregister(*args):
    entered.set()
    assert release.wait(3)
    return native_unregister(*args)
with patch.object(ctypes.windll.user32,'UnregisterHotKey',slow_unregister):
    first=MicKey(lambda:None,7,mic_settings.KEYS['F10'])
    assert first.active
    start=time.monotonic()
    first.close()
    assert time.monotonic()-start<.5 and entered.wait(1)
    second=MicKey(lambda:None,*first.combo)
    try:
        assert not second.ready.is_set() and MicKey.cleanup_pending(first.combo)
        release.set()
        assert second.ready.wait(2) and second.active and not first.thread.is_alive()
    finally:
        release.set()
        second.close()
        second.thread.join(2)
# Let Windows actually reserve the chord before the startup deadline, but
# delay the result until a successor has been requested on the same thread.
native=ctypes.windll.user32.RegisterHotKey
waiting=threading.Event()
release.clear()
def blocked_registration(*args):
    waiting.set()
    release.wait(3)
    return False
with patch.object(ctypes.windll.user32,'RegisterHotKey',side_effect=blocked_registration) as attempt, \
     patch.object(MicKey,'STARTUP_TIMEOUT',.2):
    first=MicKey(lambda:None,7,mic_settings.KEYS['F10'])
    assert waiting.is_set() and first.retiring.is_set()
    second=MicKey(lambda:None,*first.combo)
    try:
        assert second.ready.wait(.6) and not second.active
        assert first.thread.is_alive() and not release.is_set()
    finally:
        release.set()
        first.thread.join(1);second.thread.join(1)
    assert not second.thread.is_alive() and attempt.call_count==1
    assert not MicKey.cleanup_pending(first.combo)
held=threading.Event()
resume=threading.Event()
pressed=threading.Event()
calls=[]
def delay_result(*args):
    result=native(*args)
    if not held.is_set():
        assert result
        held.set()
        assert resume.wait(3)
    return result
def press():
    calls.append(True)
    pressed.set()
with patch.object(ctypes.windll.user32,'RegisterHotKey',delay_result),patch.object(MicKey,'STARTUP_TIMEOUT',.25):
    first=MicKey(press,7,mic_settings.KEYS['F10'])
    assert held.is_set() and not first.active and MicKey.cleanup_pending(first.combo)
    first.close()
    second=MicKey(press,*first.combo)
    try:
        assert not second.ready.is_set()
        resume.set()
        assert second.ready.wait(2) and second.active and not first.thread.is_alive()
        assert ctypes.windll.user32.PostThreadMessageW(second.tid,0x312,1,0)
        assert pressed.wait(1)
    finally:
        resume.set()
        second.close()
        second.thread.join(2)
    assert calls==[True] and not MicKey.cleanup_pending(first.combo)
mic_settings.FILE.write_text(json.dumps(asdict(mic_settings.Settings(key='F9',mods=7))))
spending.path=Path(scratch.name)/'usage.db'
exec(Path('test_pet_controls.py').read_text(encoding='utf8').split('def fake(')[0])
assert hotkey.active
class Input:
    def __init__(self,**kw):self.callback=kw['callback']
    def start(self):pass
    def stop(self):pass
    def close(self):pass
sd.query_devices=lambda **kw:dict(default_samplerate=24000)
sd.RawInputStream=Input
engine.whisper=Obj(transcribe=lambda *a,**k:([Obj(text='hello')],None))
sent=[]
def submit(*,auto_sent):
    assert auto_sent
    sent.append(field.get())
def trigger():
    assert ctypes.windll.user32.PostThreadMessageW(hotkey.tid,0x312,1,0)
    pump(.16)
try:
    original=hotkey
    register=mic_settings.Settings.register
    def capture_binding(settings,callback):
        global provisional
        provisional=register(settings,callback)
        return provisional
    def fail_save(*args):
        assert ctypes.windll.user32.PostThreadMessageW(provisional.tid,0x312,1,0)
        time.sleep(.1)
        raise PermissionError()
    def snapshot():
        return {p.name:p.read_bytes() for p in mic_settings.FILE.parent.iterdir() if p.is_file()}
    baseline=snapshot()
    for delay in (False,True):
        started=threading.Event()
        release=threading.Event()
        retired=threading.Event()
        def register_native(*args):
            started.set()
            if not delay:raise OSError('Registration failed')
            assert release.wait(3)
            return True
        with patch.object(mic_settings.Settings,'register',capture_binding), \
             patch.object(MicKey,'STARTUP_TIMEOUT',.2), \
             patch.object(ctypes.windll.user32,'RegisterHotKey',register_native), \
             patch.object(ctypes.windll.user32,'UnregisterHotKey',lambda *args:retired.set()):
            start=time.monotonic()
            try:mic_settings.apply(hotkey,replace(prefs,key='F10'),mic_pressed)
            except ValueError as exc:assert 'Shortcut unavailable' in str(exc)
            else:raise AssertionError('Failed binding accepted')
            finally:release.set()
            assert started.is_set() and time.monotonic()-start<1
            provisional.thread.join(1)
            assert not provisional.thread.is_alive() and retired.is_set()==delay
            assert not provisional.active and original.active and snapshot()==baseline
    for obj,method in ((mic_settings.os,'replace'),(mic_settings.json,'dump')):
        with patch.object(mic_settings.Settings,'register',capture_binding),patch.object(obj,method,fail_save):
            try:mic_settings.apply(hotkey,replace(prefs,key='F10'),mic_pressed)
            except PermissionError:pass
            else:raise AssertionError('Save should fail')
        provisional.thread.join(2)
        assert snapshot()==baseline and not provisional.active and original.active
    pump(.2)
    assert not stream and not provisional.active and original.active
    trigger()
    assert stream
    pet.escape(None);pump()
    assert not stream
    mic_pressed()
    save_preferences(replace(prefs,key='F10'))
    pump(.2)
    assert not stream and not original.active
    trigger()
    assert stream and busy
    stream.callback(bytes(48000))
    pump()
    assert stream and not sent
    with wave.open('47-0.wav') as w:sample=w.readframes(w.getnframes())
    stream.callback(sample+bytes(4800));pump()
    assert stream and not sent
    stream.callback(bytes(48000));pump(.5)
    assert sent==['hello'] and stream is None
    trigger();assert field.get()=='hello' and stream is None
    field.delete(0,'end')
    trigger();pet.escape(None);pump()
    assert not stream and len(sent)==1
    trigger();trigger();pump()
    assert sent==['hello','hello']
    detail=Obj(cached_tokens=200,cache_write_tokens=100,cache_write_tokens_details=Obj(ttl_12h_tokens=20))
    u=Obj(input_tokens=1000,output_tokens=100,input_tokens_details=detail)
    assert spending.price(u,'default')==137000
    for ident,tier in [('1','default'),('2','priority'),('2','priority')]:
        spending.log(Obj(id=ident,service_tier=tier,usage=u))
    pump()
    assert usage_stats[0]==2 and usage_stats[1]==.000411 and spending.summary()==usage_stats
    print(meter.get(),pet.chat.winfo_geometry(),mic_hint)
    print('PASS')
finally:close()
assert not hotkey.active
