"""Start private Windows workers suspended inside kill-on-close jobs."""
import ctypes as ct
from ctypes import wintypes as wt
import subprocess
import threading,time

def launch_until(create,stop,deadline,slot):
    """Transfer a suspended child to the caller, or reap it if launch was abandoned."""
    if stop.is_set():return None
    if time.monotonic()>=deadline:raise TimeoutError('Worker launch timed out')
    if not slot.acquire(blocking=False):raise RuntimeError('Previous worker still launching')
    lock=threading.Lock()
    ready=threading.Event()
    abandoned=False
    result=None
    def launch():
        nonlocal result
        try:
            try:proc=create()
            except BaseException as error:
                result=error
                return
            with lock:
                if not abandoned:
                    result=proc
                    return
            dispose(proc)
        finally:
            slot.release()
            ready.set()
    try:threading.Thread(target=launch,daemon=True).start()
    except BaseException:
        slot.release()
        raise
    # A changeable permission predicate must never undo cancellation
    # between leaving the poll loop and transferring process ownership.
    while True:
        cancelled=stop.is_set()
        if cancelled:break
        left=deadline-time.monotonic()
        if left<=0 or ready.wait(min(.02,left)):break
    with lock:
        cancelled=cancelled or stop.is_set()
        if cancelled or time.monotonic()>=deadline:abandoned=True
        elif isinstance(result,BaseException):raise result
        else:return result
    if result is not None and not isinstance(result,BaseException):dispose(result)
    if cancelled:return None
    raise TimeoutError('Worker launch timed out')

def dispose(proc):
    """Close the kill-on-close job before releasing any pipe or file."""
    kernel.CloseHandle(proc.job)
    try:proc.wait(timeout=2)
    finally:
        for stream in ('stdin','stdout'):
            pipe=getattr(proc,stream,None)
            if pipe is not None:pipe.close()

class JobLimits(ct.Structure):
    _fields_=[('process_time',ct.c_longlong),('job_time',ct.c_longlong),('flags',wt.DWORD),
              ('min_working_set',ct.c_size_t),('max_working_set',ct.c_size_t),('processes',wt.DWORD),
              ('affinity',ct.c_size_t),('priority',wt.DWORD),('scheduling',wt.DWORD)]

class ExtendedLimits(ct.Structure):
    _fields_=[('basic',JobLimits),('io',ct.c_ulonglong*6),('memory',ct.c_size_t*4)]

kernel=ct.WinDLL('kernel32',use_last_error=True)
kernel.CreateJobObjectW.argtypes=[ct.c_void_p,wt.LPCWSTR]
kernel.CreateJobObjectW.restype=wt.HANDLE
kernel.SetInformationJobObject.argtypes=[wt.HANDLE,ct.c_int,ct.c_void_p,wt.DWORD]
kernel.CloseHandle.argtypes=[wt.HANDLE]
kernel.TerminateJobObject.argtypes=[wt.HANDLE,wt.UINT]
kernel.QueryInformationJobObject.argtypes=[wt.HANDLE,ct.c_int,ct.c_void_p,wt.DWORD,ct.c_void_p]

def _kill_job():
    job=kernel.CreateJobObjectW(None,None)
    if not job:raise ct.WinError(ct.get_last_error())
    try:
        limits=ExtendedLimits()
        limits.basic.flags=0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(job,9,ct.byref(limits),ct.sizeof(limits)):
            raise ct.WinError(ct.get_last_error())
        return job
    except BaseException:
        kernel.CloseHandle(job)
        raise

class _StartupInfoEx(ct.Structure):
    _fields_=[('cb',wt.DWORD),('reserved',wt.LPWSTR),('desktop',wt.LPWSTR),('title',wt.LPWSTR),
              ('geometry',wt.DWORD*7),('flags',wt.DWORD),('show',wt.WORD),('size',wt.WORD),
              ('reserved2',ct.c_void_p),('stdin',wt.HANDLE),('stdout',wt.HANDLE),('stderr',wt.HANDLE),
              ('attributes',ct.c_void_p)]

class _JobProcess(ct.Structure):
    _fields_=[('process',wt.HANDLE),('thread',wt.HANDLE),('pid',wt.DWORD),('tid',wt.DWORD)]
    def poll(self):
        import _winapi
        if _winapi.WaitForSingleObject(self.handle,0)==0:return _winapi.GetExitCodeProcess(self.handle)
    def wait(self,timeout=None):
        import _winapi
        millis=_winapi.INFINITE if timeout is None else round(1000*timeout)
        if _winapi.WaitForSingleObject(self.handle,millis):
            raise subprocess.TimeoutExpired('Windows worker',timeout)
        return _winapi.GetExitCodeProcess(self.handle)
    def kill(self):
        import _winapi
        try:_winapi.TerminateProcess(self.handle,1)
        except PermissionError:
            # Closing a job or another cancellation path can already have
            # started termination before the process handle becomes signaled.
            if _winapi.WaitForSingleObject(self.handle,1000):raise
    terminate=kill

kernel.InitializeProcThreadAttributeList.argtypes=[ct.c_void_p,wt.DWORD,wt.DWORD,ct.POINTER(ct.c_size_t)]
kernel.UpdateProcThreadAttribute.argtypes=[ct.c_void_p,wt.DWORD,ct.c_size_t,ct.c_void_p,ct.c_size_t,ct.c_void_p,ct.c_void_p]
kernel.DeleteProcThreadAttributeList.argtypes=[ct.c_void_p]
kernel.DeleteProcThreadAttributeList.restype=None
kernel.CreateProcessW.argtypes=[wt.LPCWSTR,wt.LPWSTR,ct.c_void_p,ct.c_void_p,wt.BOOL,wt.DWORD,
                               ct.c_void_p,wt.LPCWSTR,ct.POINTER(_StartupInfoEx),ct.POINTER(_JobProcess)]

def spawn(command,*,stdout,env,creationflags,cwd=None,stdin=subprocess.DEVNULL,stderr=subprocess.STDOUT):
    # Python 3.12 Popen exposes HANDLE_LIST but not JOB_LIST. Windows must
    # own the suspended process in the kill-on-close job from its first instant.
    import _winapi,msvcrt,os
    from contextlib import ExitStack
    if stdin not in (subprocess.DEVNULL,subprocess.PIPE):raise ValueError('Unexpected worker input')
    info=_StartupInfoEx()
    info.cb=ct.sizeof(info)
    info.flags=subprocess.STARTF_USESTDHANDLES
    size=ct.c_size_t()
    kernel.InitializeProcThreadAttributeList(None,2,0,ct.byref(size))
    attributes=ct.create_string_buffer(size.value)
    proc=_JobProcess()
    with ExitStack() as pipes,ExitStack() as resources:
        if not kernel.InitializeProcThreadAttributeList(attributes,2,0,ct.byref(size)):
            raise ct.WinError(ct.get_last_error())
        resources.callback(kernel.DeleteProcThreadAttributeList,attributes)
        info.attributes=ct.addressof(attributes)
        null=resources.enter_context(open(os.devnull,'r+b'))
        def duplicate(stream):
            owner=_winapi.GetCurrentProcess()
            h=_winapi.DuplicateHandle(owner,msvcrt.get_osfhandle(stream.fileno()),owner,0,True,_winapi.DUPLICATE_SAME_ACCESS)
            resources.callback(_winapi.CloseHandle,h)
            return h
        # Parent ends remain non-inheritable. Close the original child ends
        # immediately after CreateProcess so readers can observe EOF.
        if stdin==subprocess.PIPE:
            read,write=os.pipe()
            source=resources.enter_context(os.fdopen(read,'rb'))
            proc.stdin=pipes.enter_context(os.fdopen(write,'wb'))
        else:source=null
        if stdout==subprocess.PIPE:
            read,write=os.pipe()
            proc.stdout=pipes.enter_context(os.fdopen(read,'rb'))
            sink=resources.enter_context(os.fdopen(write,'wb'))
        else:sink=null if stdout==subprocess.DEVNULL else stdout
        info.stdin=duplicate(source)
        info.stdout=duplicate(sink)
        if stderr==subprocess.STDOUT or stderr is stdout:info.stderr=info.stdout
        elif stderr==subprocess.DEVNULL:info.stderr=duplicate(null)
        else:raise ValueError('Unexpected worker error stream')
        inherited=list(dict.fromkeys((info.stdin,info.stdout,info.stderr)))
        handles=(wt.HANDLE*len(inherited))(*inherited)
        proc.job=_kill_job()
        try:
            jobs=(wt.HANDLE*1)(proc.job)
            for key,values in ((0x20002,handles),(0x2000D,jobs)):
                if not kernel.UpdateProcThreadAttribute(attributes,0,key,values,ct.sizeof(values),None,None):
                    raise ct.WinError(ct.get_last_error())
            block=ct.create_unicode_buffer(''.join(f'{k}={env[k]}\0' for k in sorted(env,key=str.upper)))
            args=ct.create_unicode_buffer(subprocess.list2cmdline(command))
            flags=creationflags|0x80000|0x400|4  # extended startup, Unicode environment, suspended
            if not kernel.CreateProcessW(command[0],args,None,None,True,flags,block,cwd,ct.byref(info),ct.byref(proc)):
                raise ct.WinError(ct.get_last_error())
            proc.handle=subprocess.Handle(proc.process)
            _winapi.CloseHandle(proc.thread)
            pipes.pop_all()
            return proc
        except BaseException:
            kernel.CloseHandle(proc.job)
            raise

def resume(proc,stop=None):
    # Stop may arrive during creation. In that case let teardown retire
    # the suspended process without ever running its code.
    try:
        import psutil
        if stop is None or not stop.is_set():psutil.Process(proc.pid).resume()
        return proc.job
    except BaseException:
        kernel.CloseHandle(proc.job)
        raise

# Chat and background work can overlap. Limit only outstanding process creation.
_cli_launch=threading.BoundedSemaphore(4)

def run_cli(command,*,cwd,env,timeout,input=None,check=None,before_input=None,merge_error=False,
            stdout_buffer=None):
    """Own the CLI tree. A supplied bytearray retains stdout even on interruption."""
    deadline=time.monotonic()+timeout
    class Stop:
        error=None
        def is_set(self):
            if self.error is None and check is not None:
                try:check()
                except Exception as exc:self.error=exc
            return self.error is not None or time.monotonic()>=deadline
        def validate(self):
            if self.is_set():
                if self.error is not None:raise self.error
                raise subprocess.TimeoutExpired(command,timeout)
    stop=Stop()
    def create():
        return spawn(command,cwd=str(cwd),env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                     stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT if merge_error else subprocess.DEVNULL)
    proc=launch_until(create,stop,deadline,_cli_launch)
    if proc is None:stop.validate()
    output=bytearray() if stdout_buffer is None else stdout_buffer
    errors=[]
    threads=[]
    def transfer(pipe,write):
        try:
            with pipe:
                if write:
                    # Recheck on the writer itself after launch and thread
                    # scheduling. Expiry after this handoff is not revocation.
                    try:
                        if before_input is not None and before_input is not check:before_input()
                        # Every CLI caller gets a final revocation and timeout
                        # check, even if it supplies no extra freshness rule.
                        stop.validate()
                    except Exception as exc:
                        stop.error=exc
                        return
                    pipe.write(input)
                else:
                    while chunk:=pipe.read1(65536):output.extend(chunk)
        except OSError as exc:errors.append(exc)
    def start(pipe,write):
        thread=threading.Thread(target=transfer,args=(pipe,write),daemon=True)
        thread.start()
        threads.append(thread)
    job=None
    try:
        job=resume(proc,stop)
        stop.validate()
        start(proc.stdout,False)
        if input is not None:
            stop.validate()
            start(proc.stdin,True)
        while True:
            stop.validate()
            try:
                code=proc.wait(timeout=.025)
                break
            except subprocess.TimeoutExpired:pass
    finally:
        # Descendants may still own inherited pipes. Terminate them before
        # waiting for EOF. Never block cancellation on a pipe read or flush.
        if job:kernel.CloseHandle(job)
        proc.wait(timeout=2)
        for thread in threads:thread.join(timeout=1)
        if not threads:proc.stdout.close()
        if input is not None and len(threads)<2:proc.stdin.close()
    stop.validate()
    if any(t.is_alive() for t in threads):raise TimeoutError('CLI pipe did not close')
    if errors:raise errors[0]
    return subprocess.CompletedProcess(command,code,bytes(output))
