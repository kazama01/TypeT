"""Local streaming speech endpoint and Windows microphone shortcut."""
import ctypes
from ctypes import wintypes
import threading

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
    def __init__(self,callback,modifiers=3,key=0x54):
        self.combo=(modifiers,key)
        self.ready=threading.Event()
        self.retiring=threading.Event()
        self.active=False
        if not key:return
        self.startup=threading.Lock()
        self.thread=threading.Thread(target=self.run,args=(callback,),daemon=True)
        self.thread.start()
        if not self.ready.wait(self.STARTUP_TIMEOUT):
            with self.startup:
                self.retiring.set()
                self.active=False

    def run(self,callback):
        registered=False
        try:
            try:
                user=ctypes.windll.user32
                self.tid=ctypes.windll.kernel32.GetCurrentThreadId()
                msg=wintypes.MSG()
                user.PeekMessageW(ctypes.byref(msg),None,0,0,0)
                mods,key=self.combo
                if self.retiring.is_set():return
                registered=bool(user.RegisterHotKey(None,1,0x4000|mods,key))
                with self.startup:
                    if not registered or self.retiring.is_set():return
                    self.active=True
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
            finally:self.active=False

    def close(self):
        self.retiring.set()
        if self.active:
            ctypes.windll.user32.PostThreadMessageW(self.tid,0x12,0,0)
            # Wait for UnregisterHotKey and thread exit before publishing a replacement.
            self.thread.join()
