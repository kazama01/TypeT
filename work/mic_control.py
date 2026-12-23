"""Local streaming speech endpoint and Windows microphone shortcut."""
import ctypes
from ctypes import wintypes
import threading
import time

class Endpoint:
    def __init__(self,rate,pause_ms=900):
        from faster_whisper.vad import get_vad_model
        import numpy as np
        self.session=get_vad_model().session
        self.rate=rate
        self.frames=(pause_ms+31)//32
        self.resample=None
        self.pending=b''
        self.context=np.zeros(64,dtype='float32')
        self.h=self.c=np.zeros((1,1,128),dtype='float32')
        self.started=False
        self.hits=self.quiet=0

    def feed(self,pcm):
        import audioop,numpy as np
        audio,self.resample=audioop.ratecv(pcm,2,1,self.rate,16000,self.resample)
        self.pending+=audio
        # Silero uses 32 ms windows with 64 samples of preceding context.
        while len(self.pending)>=1024:
            x=np.frombuffer(self.pending[:1024],dtype='<i2').astype('float32')/32768
            self.pending=self.pending[1024:]
            y,self.h,self.c=self.session.run(None,dict(input=np.concatenate((self.context,x))[None,:],h=self.h,c=self.c))
            self.context=x[-64:]
            prob=float(y.item())
            if not self.started:
                self.hits=self.hits+1 if prob>=.50 else max(0,self.hits-1)
                self.started=self.hits>=4
            if self.started:
                self.quiet=self.quiet+1 if prob<.32 else 0
                if self.quiet>=self.frames:return True
        return False

class MicKey:
    # Give WM_HOTKEY its own message queue so Tk cannot consume the event.
    STARTUP_TIMEOUT=1
    # A timed-out RegisterHotKey may still own the chord until its thread
    # returns from Windows and unregisters it. Only its successor waits.
    _cleanup={}
    _lock=threading.Lock()
    @classmethod
    def cleanup_pending(cls,combo):
        with cls._lock:return combo in cls._cleanup

    def __init__(self,callback,modifiers=3,key=0x54):
        self.combo=(modifiers,key)
        self.ready=threading.Event()
        self.retiring=threading.Event()
        self.active=False
        if not key:return
        self._done=False
        with self._lock:previous=self._cleanup.get(self.combo)
        self.deadline=time.monotonic()+self.STARTUP_TIMEOUT
        self.thread=threading.Thread(target=self.run,args=(callback,previous),daemon=True)
        self.thread.start()
        remaining=max(0,self.deadline-time.monotonic())
        if previous is not None:
            # Bound the wait and any subsequent native call without blocking Tk.
            timer=threading.Timer(remaining,self.expire_startup)
            timer.daemon=True
            timer.start()
        elif not self.ready.wait(remaining):self.expire_startup()

    def expire_startup(self):
        with self._lock:
            if self.ready.is_set():return
            self.retiring.set()
            self.active=False
            if not self._done:self._cleanup.setdefault(self.combo,self.thread)
            self.ready.set()

    def run(self,callback,previous):
        registered=False
        try:
            try:
                if previous is not None:
                    while previous.is_alive():
                        remaining=self.deadline-time.monotonic()
                        if remaining<=0 or self.retiring.wait(min(.02,remaining)):return
                user=ctypes.windll.user32
                self.tid=ctypes.windll.kernel32.GetCurrentThreadId()
                msg=wintypes.MSG()
                user.PeekMessageW(ctypes.byref(msg),None,0,0,0)
                mods,key=self.combo
                if self.retiring.is_set() or time.monotonic()>=self.deadline:return
                registered=bool(user.RegisterHotKey(None,1,0x4000|mods,key))
                with self._lock:
                    if not registered:return
                    if self.retiring.is_set() or time.monotonic()>=self.deadline:
                        self._cleanup.setdefault(self.combo,self.thread)
                        return
                    self.active=True
                    self.ready.set()
            except Exception:
                # Settings treats an inactive binding as registration failure.
                return
            finally:self.ready.set()
            while not self.retiring.is_set():
                # Bound the wait even if Windows cannot post the wake-up message.
                if not user.PeekMessageW(ctypes.byref(msg),None,0,0,1):
                    user.MsgWaitForMultipleObjects(0,None,False,250,0x04ff)
                    continue
                if msg.message==0x12:break
                if msg.message==0x312 and msg.wParam==1 and not self.retiring.is_set():callback()
        finally:
            try:
                if registered:user.UnregisterHotKey(None,1)
            finally:
                with self._lock:
                    self.active=False
                    self._done=True
                    if self._cleanup.get(self.combo) is self.thread:
                        del self._cleanup[self.combo]

    def close(self):
        with self._lock:
            if self.retiring.is_set():return
            self.retiring.set()
            wake=self.active
            self.active=False
            if self.combo[1] and not self._done:
                self._cleanup.setdefault(self.combo,self.thread)
        # Never join a callback or native teardown on Tk. The worker removes
        # its cleanup entry after unregistering, even if the wake-up fails.
        if wake:
            try:ctypes.windll.user32.PostThreadMessageW(self.tid,0x12,0,0)
            except OSError:pass
