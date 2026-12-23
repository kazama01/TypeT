from pathlib import Path
exec(Path('check_preferences.py').read_text(encoding='utf8').split('def widgets')[0])
from ctypes import wintypes as wt
user=ctypes.windll.user32
user.GetAncestor.restype=wt.HWND
def flag(win):
    value=wt.DWORD()
    hwnd=user.GetAncestor(ctypes.c_void_p(win.winfo_id()),2)
    assert user.GetWindowDisplayAffinity(ctypes.c_void_p(hwnd),ctypes.byref(value))
    return value.value
def flags():
    pump(.18)
    return tuple(flag(w) for w in (app,pet.pet,pet.chat))
ImageGrab.grab=lambda **kw:Image.new('RGB',(480,320),'gray')
vision_mode.set('Text only')
try:
    assert flags()==(0,0,0)
    pet.settings();pump()
    toggle_live();assert flag(app)==17
    pet.show()
    print('During',flags(),flush=True)
    assert flags()[1:]==(17,17)
    pet.escape(None)
    print('Stopped via Escape',flags(),flush=True)
    assert flags()==(0,0,0)
    pet.settings();toggle_live();pet.show();assert flags()[1:]==(17,17)
    pet.hide_chat();pump();end_live()
    print('Stopped with chat hidden',flags(),flush=True)
    assert flags()==(0,0,0)
    pet.show_chat();assert flags()==(0,0,0)
    pet.settings();toggle_live();pet.show();assert flags()[1:]==(17,17)
    pet.settings();toggle_live();assert flags()==(0,0,0)
    pet.show();assert flags()==(0,0,0)
    pet.settings();toggle_live();pet.show();assert flags()[1:]==(17,17)
    received((live,None,0));assert flags()==(0,0,0)
    # Protect each destination before the capture loop can see its first frame.
    from unittest.mock import Mock,patch
    import local_vision
    import sys
    real_affinity=affinity
    pet.settings()
    toggle_live()
    session=live
    def verify_mapping(window):
        original=window.deiconify
        def show():
            assert session.capture_after==float('inf')
            return original()
        return patch.object(window,'deiconify',show)
    def verify_protection(value,window=None):
        if value:assert session.capture_after==float('inf')
        return real_affinity(value,window)
    with verify_mapping(pet.pet),verify_mapping(pet.chat),verify_mapping(app), \
         patch.object(sys.modules[__name__],'affinity',verify_protection):
        pet.show()
        assert live is session and session.capture_after<=time.monotonic()
        with action_ui.pause_capture(globals()):
            pet.show_chat()
            assert session.capture_after==float('inf')
        pet.hide_chat()
        sampled=time.monotonic()
        pet.show_chat()
        assert sampled<=session.capture_after<=time.monotonic()
        previous=latest
        received((session,Image.new('RGB',(8,8)),sampled))
        assert latest is previous
        pet.settings()
        assert flag(app)==17 and session.capture_after<=time.monotonic()
    def fail_protection(value,window=None):
        if value and window is pet.chat:
            assert session.capture_after==float('inf')
            return 0
        return real_affinity(value,window)
    with patch.object(sys.modules[__name__],'affinity',fail_protection):
        pet.show()
    assert live is None and session.is_set() and session.capture_after==float('inf')
    assert flags()==(0,0,0)
    print('PASS: captures paused through window transitions and stopped on protection failure')
    for persistent in (False,True):
        toggle_live();assert flag(app)==17
        attempts=[]
        def fail_clear(value,window=None):
            if not value and window is None:
                attempts.append(value)
                if persistent or len(attempts)==1:return 0
            return real_affinity(value,window)
        with patch.object(sys.modules[__name__],'affinity',fail_clear):
            end_live()
        assert attempts==[0,0] and live is None
        if persistent:
            assert restore_pending and 'Could not restore' in liveinfo['text'] and flag(app)==17
            end_live()
        assert not restore_pending and flags()==(0,0,0)
    # Stop while Windows has created a suspended child, before launch returns
    # to the vision worker. Neither discovery nor inference should resume.
    vision_mode.set('RTX 5060')
    spawn_guarded=local_vision.spawn_guarded
    real_probe=local_vision.probe_devices
    for discovery in (True,False):
        created=threading.Event()
        release=threading.Event()
        children=[]
        def paused(command,**kwargs):
            assert ('--list-devices' in command)==discovery and kwargs['creationflags']&4
            proc=spawn_guarded([sys._base_executable,'-I','-S','-c','pass'],**kwargs)
            children.append(proc)
            created.set()
            release.wait(4)
            return proc
        probe=real_probe if discovery else Mock(return_value='Vulkan0: NVIDIA GeForce RTX 5060')
        with patch.object(Path,'is_file',return_value=True),patch.object(local_vision,'probe_devices',probe), \
             patch.object(local_vision,'spawn_guarded',paused), \
             patch.object(local_vision.psutil.Process,'resume') as resume:
            toggle_live()
            try:
                assert created.wait(3)
                token=live
                toggle_live()
                assert token.is_set() and stopping is token
            finally:release.set()
            for _ in range(50):
                pump(.05)
                if stopping is None:break
            assert stopping is None and not gpu_session.locked() and str(livebtn['state'])=='normal'
            assert len(children)==1 and children[0].poll() is not None
            resume.assert_not_called()
    print('PASS: Stop during GPU probe and server creation reaped suspended children')
    # A cleanup exception after reaping must still release the GPU and UI.
    for _ in range(2):
        entered=threading.Event()
        def await_stop(viewer):
            entered.set()
            viewer.stop.wait(3)
        with patch.object(Viewer,'start',await_stop),patch.object(Viewer,'close',side_effect=OSError('after reap')):
            toggle_live()
            assert entered.wait(2)
            toggle_live();pump(.4)
            assert stopping is None and not gpu_session.locked()
            assert 'cleanup' in liveinfo['text']
    started=threading.Event();interrupted=threading.Event();reaped=threading.Event()
    servers=[]
    replacement=threading.Event()
    def spawn(*args,**kwargs):
        proc=Mock()
        proc.poll.return_value=None
        proc.terminate.side_effect=interrupted.set
        def wait(timeout=None):
            time.sleep(.45)
            proc.poll.return_value=0
            reaped.set()
        proc.wait.side_effect=wait
        servers.append((proc,reaped.is_set()))
        return proc
    def request(self,path,*args,**kwargs):
        if path=='/health':return {'status':'ok'}
        if len(servers)==2:
            replacement.set()
            return {'choices':[{'message':{'content':'replacement active'}}]}
        started.set()
        interrupted.wait(3)
        raise OSError('connection closed')
    vision_mode.set('RTX 5060')
    with patch.object(Path,'is_file',return_value=True),patch.object(Viewer,'call',request), \
         patch.object(local_vision,'guard_server',return_value=None), \
         patch.object(local_vision,'probe_devices',return_value='Vulkan0: NVIDIA GeForce RTX 5060'), \
         patch.object(local_vision,'spawn_guarded',side_effect=spawn):
        toggle_live()
        for _ in range(30):
            if started.is_set():break
            pump(.1)
        assert started.is_set()
        token=live
        toggle_live()
        assert not live and flag(app)==0 and stopping is token
        assert latest is None and scene is None and not token.visual and not token.words
        assert str(livebtn['state'])=='disabled' and 'Stopping' in livebtn['text']
        toggle_live()
        pump(.2)
        assert interrupted.is_set() and len(servers)==1 and live is None
        pump(.6)
        assert reaped.is_set() and stopping is None and str(livebtn['state'])=='normal'
        toggle_live()
        deadline=time.monotonic()+5
        while not replacement.is_set() and live and time.monotonic()<deadline:pump(.04)
        assert len(servers)==2 and servers[1][1] and replacement.is_set()
        pump(.12)
        assert live is not None and servers[1][0].poll() is None
        toggle_live()
        deadline=time.monotonic()+5
        while stopping is not None and time.monotonic()<deadline:pump(.04)
        assert servers[1][0].poll()==0 and not gpu_session.locked()
    print('PASS: Escape, hidden chat, mode switching, capture error, repeated sessions')
finally:close()
