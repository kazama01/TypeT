"""Keep a warm local Whisper model in a disposable Windows job."""
import base64,io,json,subprocess,sys,threading,time,weakref
from pathlib import Path
from types import SimpleNamespace

if __name__!='__main__':
    import guarded
    from child_env import child_env

_launch=threading.Lock()
LOAD_SECONDS=45
DECODE_SECONDS=60

class WhisperModel:
    def __init__(self,folder,*,startup_stop=None,**options):
        self.config=[folder,options]
        self.proc=None
        self._start(startup_stop or threading.Event())

    def _start(self,stop):
        command=[sys._base_executable,'-I','-S',str(Path(__file__).resolve()),
                 str(Path(sys.prefix)/'Lib'/'site-packages')]
        def create():
            return guarded.spawn(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW|4,
                                 env=child_env())
        deadline=time.monotonic()+LOAD_SECONDS
        proc=guarded.launch_until(create,stop,deadline,_launch)
        if proc is None:raise RuntimeError('Speech model load cancelled')
        try:guarded.resume(proc,stop)
        except BaseException:
            # resume closes the job on failure.
            proc.wait(timeout=2)
            proc.stdin.close()
            proc.stdout.close()
            raise
        self.proc=proc
        self._retire=weakref.finalize(self,guarded.dispose,proc)
        self._exchange(self.config,stop,deadline)

    def close(self):
        if self.proc is not None:
            self.proc=None
            self._retire()

    def _exchange(self,request,stop,deadline):
        proc=self.proc
        done=threading.Event()
        def watch():
            while not done.wait(.025):
                if stop.is_set() or time.monotonic()>=deadline:
                    # Interrupt either a blocked pipe or native inference.
                    if not guarded.kernel.TerminateJobObject(proc.job,1):proc.kill()
                    return
        monitor=threading.Thread(target=watch,daemon=True)
        try:
            try:
                monitor.start()
                if stop.is_set():raise RuntimeError('Speech request cancelled')
                proc.stdin.write(json.dumps(request).encode('ascii')+b'\n')
                proc.stdin.flush()
                line=proc.stdout.readline()
            finally:
                done.set()
                if monitor.ident is not None:monitor.join()
            if time.monotonic()>=deadline:raise TimeoutError('Local speech request timed out')
            if not line or stop.is_set():raise RuntimeError('Local speech worker stopped')
            return json.loads(line)
        except BaseException:
            # Reap before engine releases its single decode slot.
            self.close()
            raise

    def transcribe(self,buf,*,cancel,**options):
        if self.proc is not None and self.proc.poll() is not None:self.close()
        if self.proc is None:self._start(cancel)
        audio=base64.b64encode(buf.getvalue()).decode('ascii')
        parts=self._exchange([audio,options],cancel,time.monotonic()+DECODE_SECONDS)
        return [SimpleNamespace(text=text) for text in parts],None

def main():
    sys.path.append(sys.argv[1])
    from faster_whisper import WhisperModel as Decoder
    source=sys.stdin.buffer
    sink=sys.stdout.buffer
    folder,options=json.loads(source.readline())
    decoder=Decoder(folder,**options)
    sink.write(b'true\n')
    sink.flush()
    for line in source:
        audio,settings=json.loads(line)
        segments,_=decoder.transcribe(io.BytesIO(base64.b64decode(audio)),**settings)
        try:parts=[segment.text for segment in segments]
        finally:
            if hasattr(segments,'close'):segments.close()
        sink.write(json.dumps(parts).encode('ascii')+b'\n')
        sink.flush()
        del audio,settings,parts,segments,line

if __name__=='__main__':main()
