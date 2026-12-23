"""Short-lived Windows workers. Commands and results travel over private pipes."""
import json,os,subprocess,sys,threading,time
from pathlib import Path
if __name__!='__main__':  # The -I -S child needs no process launcher.
    from guarded import spawn,resume,kernel,launch_until
    _launch={op:threading.Lock() for op in ('capture','inspect','click','resolve','search','owners')}

class Cancelled(RuntimeError):pass

def run(operation,args,deadline,allowed=None,begin=None):
    from child_env import child_env
    # Use the real interpreter, not the venv redirector, so killing the PID
    # interrupts even a stuck native call. Load only the app's dependencies.
    command=[sys._base_executable,'-I','-S',str(Path(__file__).resolve()),
             str(Path(sys.prefix)/'Lib'/'site-packages')]
    request=json.dumps([operation,args,deadline,os.getpid()]).encode('ascii')+b'\n'
    env=child_env()
    def check():
        if allowed is not None and not allowed():raise Cancelled()
        if time.monotonic()>=deadline:raise TimeoutError()
    check()
    class Stop:
        def is_set(self):
            return time.monotonic()>=deadline or (allowed is not None and not allowed())
    stop=Stop()
    def create():
        return spawn(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW|4,env=env)
    proc=launch_until(create,stop,deadline,_launch[operation])
    if proc is None:
        check()
        raise Cancelled()
    job=None
    done=threading.Event()
    def monitor():
        try:
            while not done.wait(min(.04,max(0,deadline-time.monotonic()))):check()
        except Exception:
            # A descendant may still own stdout even after the root exits.
            # The caller closes the job only after this watcher has joined.
            if not kernel.TerminateJobObject(job,1) and proc.poll() is None:proc.kill()
    watcher=threading.Thread(target=monitor,daemon=True)
    try:
        job=resume(proc,stop)
        watcher.start()
        check()
        proc.stdin.write(request);proc.stdin.flush()
        line=proc.stdout.readline()
        if line in (b'BEGIN\n',b'BEGIN\r\n'):
            check()
            def handoff():
                # BEGIN acknowledges the request has been fully drained.
                # The only remaining write is this three-byte signal.
                check()
                proc.stdin.write(b'OK\n');proc.stdin.flush()
            if begin is None:raise Cancelled()
            if operation=='click':
                if not begin(handoff):raise Cancelled()
            else:
                if not begin():raise Cancelled()
                handoff()
            line=proc.stdout.readline()
        output=proc.stdout.read()
        code=proc.wait()
        check()
        if code or not line:raise RuntimeError('Desktop helper stopped')
        result=json.loads(line)
        if operation=='capture':
            from PIL import Image
            return Image.frombytes('RGB',tuple(result),output)
        return result
    except BrokenPipeError:
        check()
        raise
    finally:
        done.set()
        if watcher.ident is not None:watcher.join()
        if job:kernel.CloseHandle(job)
        if proc.poll() is None:proc.kill()
        proc.wait()
        # A buffered close may retry a failed write. Preserve the original
        # cancellation or timeout and always release both pipe handles.
        for pipe in (proc.stdin,proc.stdout):
            try:pipe.close()
            except OSError:pass

def main():
    sys.path.extend([sys.argv[1],str(Path(__file__).resolve().parent)])
    source=sys.stdin.buffer
    sink=sys.stdout.buffer
    operation,args,deadline,parent=json.loads(source.readline())
    def begin():
        sink.write(b'BEGIN\n');sink.flush()
        return source.readline()==b'OK\n' and time.monotonic()<deadline
    if time.monotonic()>=deadline:return
    if operation=='capture':
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
        from PIL import ImageGrab
        if not begin():return
        image=ImageGrab.grab(all_screens=False).convert('RGB')
        sink.write(json.dumps(image.size).encode('ascii')+b'\n')
        sink.write(image.tobytes())
        return
    if operation in ('inspect','click'):
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
        sys.coinit_flags=0
        import actions
        point=tuple(args[0])
        if operation=='inspect':
            result=actions.window_info(point,parent)
            if result and result[2]==parent:result=None
        else:
            raw=args[1]
            identity=raw[4]
            target=(*raw[:4],(tuple(identity[0]),*identity[1:]))
            result=target[2]!=parent and actions.click(point,target,args[2],begin,parent)
    elif operation=='resolve':
        import socket
        result=socket.getaddrinfo(*args)
    elif operation=='search':
        from file_search import matches
        result=matches(*args)
    elif operation=='owners':
        import psutil
        peer,local=map(tuple,args)
        result=[c.pid for c in psutil.net_connections(kind='tcp4')
                if c.status==psutil.CONN_ESTABLISHED and c.laddr==peer and c.raddr==local]
    else:raise ValueError('Unknown desktop helper')
    sink.write(json.dumps(result).encode('ascii')+b'\n')

if __name__=='__main__':main()
