"""Lower other Windows playback sessions during Type T speech, never master volume."""
from child_env import child_env
import os,sys,subprocess,time,threading,queue
from pathlib import Path

def claim_mixer():
    # One helper owns the baseline for this Windows session. A competing
    # helper retries on its next tick after the owner restores the mixer.
    import ctypes as ct
    from ctypes import wintypes as w
    from _winapi import CloseHandle
    kernel=ct.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateMutexW
    create.argtypes=[ct.c_void_p,w.BOOL,w.LPCWSTR]
    create.restype=w.HANDLE
    ct.set_last_error(0)
    handle=create(None,False,r'Local\TypeT.AudioDucking.v1')
    if not handle:return None
    if ct.get_last_error()==183: # ERROR_ALREADY_EXISTS
        CloseHandle(handle)
        return None
    return handle

class Mixer:
    def __init__(self,pid):
        self.pid=pid
        self.saved={}
        self.owner=None

    def lower(self,sessions,percent):
        if self.owner is None:
            self.owner=claim_mixer()
            if self.owner is None:return
        for session in sessions:
            try:
                if session.ProcessId==self.pid or session.State!=1:continue
                key=session.InstanceIdentifier
                if key in self.saved:continue
                v=session.SimpleAudioVolume
                before=v.GetMasterVolume()
                if not before or v.GetMute():continue
                level=before*percent/100
                self.saved[key]=(v,before,level)
                v.SetMasterVolume(level,None)
            except Exception:continue # A session may disappear between enumeration and access.

    def restore(self):
        for v,before,level in self.saved.values():
            try:
                # Preserve any manual mixer changes made during speech.
                if abs(v.GetMasterVolume()-level)<.0001:v.SetMasterVolume(before,None)
            except Exception:continue
        self.saved.clear()
        if self.owner is not None:
            from _winapi import CloseHandle
            CloseHandle(self.owner)
            self.owner=None

def sessions():
    from pycaw.utils import AudioUtilities,AudioSession,IAudioSessionControl2
    for device in AudioUtilities.GetAllDevices(data_flow=0,device_state=1):
        try:
            items=device.AudioSessionManager.GetSessionEnumerator()
            for i in range(items.GetCount()):
                item=items.GetSession(i)
                if item:yield AudioSession(item.QueryInterface(IAudioSessionControl2))
        except Exception:continue

def serve(pid):
    # A separate process can restore on pipe EOF even if the UI exits unexpectedly.
    mixer=Mixer(pid)
    commands=queue.SimpleQueue()
    def reader():
        try:
            for line in sys.stdin:commands.put(line.strip())
        finally:commands.put('quit')
    threading.Thread(target=reader,daemon=True).start()
    from pycaw.utils import AudioUtilities
    until=0
    try:
        while True:
            try:cmd=commands.get(timeout=.25 if until else None)
            except queue.Empty:cmd=None
            if cmd=='quit':break
            if cmd:
                mixer.restore()
                percent,duration=map(float,cmd.split())
                until=time.monotonic()+duration if duration and 0<=percent<100 else 0
            if until and time.monotonic()>=until:
                mixer.restore();until=0
            if until:
                try:mixer.lower(sessions(),percent)
                except Exception:pass
    finally:mixer.restore()

class Ducking:
    def __init__(self):
        self.proc=None
    def warm(self):
        if self.proc is not None and self.proc.poll() is None:return
        exe=Path(sys.executable).with_name('python.exe')
        self.proc=subprocess.Popen([str(exe),str(Path(__file__).resolve()),str(os.getpid())],
                stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                text=True,env=child_env(),creationflags=subprocess.CREATE_NO_WINDOW)
    def start(self,percent,duration):
        if percent>=100:return
        try:
            self.warm()
            self.proc.stdin.write(f'{percent} {duration+1}\n');self.proc.stdin.flush()
        except OSError:pass
    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:self.proc.stdin.write('100 0\n');self.proc.stdin.flush()
            except (OSError,ValueError):pass
    def close(self):
        if self.proc:
            try:self.proc.stdin.close()
            except OSError:pass
            self.proc=None

if __name__=='__main__':serve(int(sys.argv[1]))
