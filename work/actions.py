"""Validate desktop intents and execute local operations."""
import ctypes as ct
from contextlib import contextmanager,ExitStack
from ctypes import wintypes as w
import datetime,io,json,os,re,subprocess,sys,tempfile,threading,time,winreg
from pathlib import Path
from child_env import child_env
import isolated
import action_policy
from spoken_requests import validate_reference
from guarded import spawn as spawn_guarded

LEVELS=('Automatic','Ask first','Blocked')
ACTIONS={
    'save':('Save screenshot','Automatic','Take a screenshot'),
    'look':('Send screen to GPT','Ask first','Look at my screen'),
    'open':('Open apps','Automatic','Open Rider'),
    'copy':('Write clipboard','Ask first','Copy that to my clipboard'),
    'volume':('Volume','Automatic','Turn down the volume'),
    'find':('Search filenames','Ask first','Search my files for PlayerController'),
    'click':('Click at pointer','Ask first','Click that button'),
    'type':('Type in Notepad','Ask first','Type in Notepad hello'),
    'note':('Append local note','Ask first','Add a note buy milk'),
}
def defaults():return {k:v[1] for k,v in ACTIONS.items()}

SCREEN_SKIPPED='Screen sharing skipped as requested · No screen data sent.'

APPS={
 'skydive':'Skydive',
 'rider':r'JetBrains Rider(?: [\d.]+)?','unity hub':'Unity Hub','notepad':'Notepad',
 'calculator':'Calculator','chrome':'Google Chrome','edge':'Microsoft Edge','explorer':'File Explorer',
 'spotify':'Spotify','discord':'Discord','vs code':'Visual Studio Code','paint':'Paint',
 'firefox':'(?:Mozilla )?Firefox','snipping tool':'Snipping Tool','settings':'Settings',
}
ALIASES={'sky dive':'skydive','jetbrains rider':'rider','google chrome':'chrome','microsoft edge':'edge','file explorer':'explorer',
         'visual studio code':'vs code','vs code':'vs code','vscode':'vs code','unity':'unity hub'}

LIMITS={'find':120,'type':500,'note':500,'handoff':900}
ROUTES=action_policy.ROUTES
NO_ARGUMENT=('save','copy','click')

def operation(name,arg):
    """Validate data, never a command line. Both entry points use these limits."""
    if not isinstance(name,str) or not isinstance(arg,str) or (name not in ROUTES and arg and not arg.isprintable()):
        raise ValueError('Invalid operation')
    if name in NO_ARGUMENT and not arg:return name,''
    if name in ROUTES and len(arg)<=action_policy.MESSAGE_LIMIT:return name,arg
    if name=='open':
        key=ALIASES.get(arg.casefold(),arg.casefold())
        if key in APPS:return name,key
    if name=='volume' and arg in ('up','down'):return name,arg
    if name in LIMITS and len(arg)<=LIMITS[name] and (arg.strip() or name=='find'):
        return name,arg
    raise ValueError('Unknown or unsupported desktop operation')

def shortcut(text):
    """Explicit slash commands let the user keep literal payloads off the chat API."""
    instruction=action_policy.Instruction.parse(text)
    name,arg=instruction.shortcut,instruction.content
    if name not in (*ACTIONS,'handoff',*ROUTES):return None
    if name in ROUTES:return name,arg
    if name=='look' and not arg:return name,''
    return operation(name,arg)

def interpret(args,original,*,web_mode='Keyword only'):
    """Accept only typed model decisions and payloads grounded in this turn."""
    fields={'action','argument','evidence','intent','decision','reference'}
    if not isinstance(args,dict) or set(args)!=fields:raise ValueError('Invalid command proposal')
    evidence=args['evidence']
    if (args['intent'] not in ('direct','implied') or not isinstance(evidence,str)
            or not evidence.strip() or evidence not in original):
        raise ValueError('Missing current instruction')
    name,arg=operation(args['action'],args['argument'])
    decision=action_policy.model_decision(args['decision'])
    if decision is action_policy.Decision.BLOCK:return (name,arg),decision
    if name=='web' and web_mode==action_policy.MEMORY_WEB:
        # The subject may come from either speaker or older matches. The
        # instruction to act must still come from this exact turn.
        if (evidence!=original or args['reference'] is not None or not arg
                or arg.strip()!=arg or not arg.isprintable()):
            raise ValueError('Invalid contextual search')
        return (name,arg),decision
    if args['reference'] is not None:
        if name!='web':raise ValueError('Unexpected reference')
        validate_reference(arg,args['reference'])
    if name in ROUTES:
        if name=='web' and not arg:raise ValueError('Missing web topic')
        if arg!=arg.strip() or arg not in evidence:raise ValueError('Changed route topic')
        if ((name=='web' and web_mode not in action_policy.WEB_MODES) or
                (args['intent']=='implied' and (name!='web' or web_mode=='Keyword only'))):
            return (name,arg),action_policy.Decision.BLOCK
        return (name,arg),action_policy.Decision.ASK
    if name in LIMITS and arg not in original:raise ValueError('Changed payload')
    if args['intent']=='implied' or evidence!=original:decision=action_policy.Decision.ASK
    return (name,arg),decision

def folder(name):
    key=r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'
    value={'Documents':'Personal','Pictures':'My Pictures','Downloads':'{374DE290-123F-4565-9164-39C4925E467B}'}.get(name,name)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k,value)[0]))
    except OSError:return Path.home()/name

def _create_directory(path,kind,allowed):
    # Each missing component is a separate disk change. Settings can revoke
    # permission while the worker is locating or pinning its parent.
    with output_commits[kind]:
        if kind in output_pending or (allowed is not None and not allowed()):return False
        try:path.mkdir()
        except FileExistsError:pass
        return True

@contextmanager
def output_directory(name,kind,allowed):
    import _winapi
    directory=folder(name)/'Type T'
    # Reject UNC/device paths before any filesystem probe. Drive letters may
    # also map to a remote share. Permit removable, fixed and RAM drives.
    if (not directory.is_absolute() or not re.fullmatch('[A-Za-z]:',directory.drive)
            or '..' in directory.parts or ct.windll.kernel32.GetDriveTypeW(directory.anchor) not in (2,3,6)):
        raise OSError('Type T output requires a local drive')
    with ExitStack() as handles:
        current=Path(directory.anchor)
        for part in directory.parts[1:]:
            current=current/part
            check_directory(current)
            # Descend one component at a time. Open the entry itself with
            # LIST_DIRECTORY | READ_ATTRIBUTES and no FILE_SHARE_DELETE.
            # Holding every ancestor prevents replacement until publication.
            def pin():
                return _winapi.CreateFile(str(current),0x81,3,0,3,0x02200000,0)
            try:handle=pin()
            except FileNotFoundError:
                if not _create_directory(current,kind,allowed):
                    yield None
                    return
                handle=pin()
            handles.callback(_winapi.CloseHandle,handle)
            info=(w.DWORD*2)()  # FileAttributeTagInfo
            if not kernel.GetFileInformationByHandleEx(handle,9,ct.byref(info),ct.sizeof(info)):
                raise ct.WinError(ct.get_last_error())
            if not info[0]&0x10 or info[1]&0x20000000:  # name-surrogate reparse tag
                raise OSError('Redirected Type T output folder')
        yield directory

def check_directory(directory):
    if directory.is_symlink() or directory.is_junction():
        raise OSError('Redirected Type T output folder')

# Each side effect takes only its own worker lock. Tk pauses new admissions
# before checking locked(), then applies generation changes once writes finish.
output_commits={kind:threading.Lock() for kind in ('save','note','open','type')}
output_pending=set()

class CaptureCleanupError(OSError):pass

def _remove_capture(path):
    # Windows indexers can briefly open the file without delete sharing.
    for delay in (.04,.08,.16,.32,None):
        try:
            path.unlink(missing_ok=True)
            return
        except OSError as exc:
            if delay is None or (not isinstance(exc,PermissionError) and getattr(exc,'winerror',None) not in (32,33)):
                raise CaptureCleanupError('Private screenshot cleanup failed · Remove Pictures / Type T / '+path.name) from exc
            time.sleep(delay)

def save_image(image,allowed=None):
    if allowed is not None and not allowed():return None
    with output_directory('Pictures','save',allowed) as directory:
        if directory is None:return None
        return _save_image(directory,image,allowed)

def _save_image(directory,image,allowed):
    if allowed is not None and not allowed():return None
    encoded=io.BytesIO()
    image.save(encoded,'PNG')
    path=directory/datetime.datetime.now().strftime('Screen %Y-%m-%d %H-%M-%S-%f.png')
    check_directory(directory)
    # The temporary PNG is private too. Keep the whole write, buffered close
    # and any cancellation cleanup inside the same commit as publication.
    with output_commits['save']:
        if 'save' in output_pending or (allowed is not None and not allowed()):return None
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(dir=directory,delete=False) as f:
                temporary=Path(f.name)
                if 'save' in output_pending or (allowed is not None and not allowed()):return None
                data=encoded.getbuffer()
                if f.write(data)!=len(data):raise OSError('Incomplete screenshot')
            # Windows rename is atomic and refuses to overwrite an existing capture.
            check_directory(directory)
            if 'save' in output_pending or (allowed is not None and not allowed()):return None
            temporary.rename(path)
            temporary=None
        finally:
            if temporary is not None:_remove_capture(temporary)
    return path

def _discard_new_note(handle):
    # FileDispositionInfo deletes this exact file on close. Never unlink a
    # path that could have been occupied by another writer after close.
    delete=ct.c_ubyte(1)
    if not kernel.SetFileInformationByHandle(w.HANDLE(handle),4,ct.byref(delete),ct.sizeof(delete)):
        raise ct.WinError(ct.get_last_error())

def _open_note(path):
    import _winapi,msvcrt
    # OPEN_EXISTING or CREATE_NEW, with no sharing and OPEN_REPARSE_POINT.
    # Only a successful exclusive creation can give us rollback ownership.
    created=False
    try:handle=_winapi.CreateFile(str(path),_winapi.GENERIC_WRITE,0,0,3,0x00200000,0)
    except FileNotFoundError:
        handle=_winapi.CreateFile(str(path),_winapi.GENERIC_WRITE|0x10000,0,0,1,0x00200000,0)
        created=True
    fd=None
    try:
        fd=msvcrt.open_osfhandle(handle,os.O_BINARY|os.O_APPEND)
        if os.fstat(fd).st_nlink!=1:raise OSError('Expected a single link to Notes.txt')
        return os.fdopen(fd,'ab',buffering=0),created
    except BaseException:
        try:
            if created:_discard_new_note(handle)
        finally:
            if fd is None:_winapi.CloseHandle(handle)
            else:os.close(fd)
        raise

_note_writer=threading.Lock()
def append_note(text,allowed=None):
    if allowed is not None and not allowed():return None
    with output_directory('Documents','note',allowed) as directory:
        if directory is None:return None
        return _append_note(directory/'Notes.txt',text,allowed)

def _append_note(path,text,allowed):
    data=(text+os.linesep).encode('utf8')
    # Serialize through close, but release the commit lock after the single
    # unbuffered append. Closing cannot flush any further note data.
    with _note_writer:
        check_directory(path.parent)
        if path.is_symlink():raise OSError()
        f=None
        try:
            with output_commits['note']:
                if 'note' in output_pending or (allowed is not None and not allowed()):return None
                f,created=_open_note(path)
                committed=False
                before=None
                try:
                    if 'note' in output_pending or (allowed is not None and not allowed()):return None
                    before=f.seek(0,os.SEEK_END)
                    if 'note' in output_pending or (allowed is not None and not allowed()):return None
                    if f.write(data)!=len(data):raise OSError('Incomplete note')
                    committed=True
                except BaseException:
                    if not created and before is not None:f.truncate(before)
                    raise
                finally:
                    if created and not committed:
                        import msvcrt
                        _discard_new_note(msvcrt.get_osfhandle(f.fileno()))
        finally:
            if f is not None:f.close()
    return path

SEARCH_SECONDS=8
def search(term,deadline=None,allowed=None):
    # Resolve roots locally, then supervise the enumerator until it exits.
    end=time.monotonic()+SEARCH_SECONDS if deadline is None else deadline
    roots=[]
    for key in ('Desktop','Downloads','Documents','Pictures'):
        if allowed is not None and not allowed():return None
        if time.monotonic()>=end:raise TimeoutError()
        roots.append(str(folder(key)))
    try:paths,partial=isolated.run('search',[term,roots,end-.5],end,allowed)
    except isolated.Cancelled:return None
    return [Path(p) for p in paths],partial

APP_IDS={
    'skydive':{'OpenAI.Codex_2p2nqsd0c76g0!Skydive'},
    'unity hub':{'UnityTechnologies.UnityHub_2vrhnee42bhxm!UnityHub',
                 r'{6D809377-6AF0-444B-8957-A3773F02200E}\Unity Hub\Unity Hub.exe'},
    'notepad':{'Microsoft.WindowsNotepad_8wekyb3d8bbwe!App','Microsoft.Windows.Notepad'},
    'calculator':{'Microsoft.WindowsCalculator_8wekyb3d8bbwe!App'},
    'chrome':{'Chrome'},'edge':{'MSEdge'},'explorer':{'Microsoft.Windows.Explorer'},
    'settings':{'windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel'},
    'spotify':{'SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify',str(Path(os.environ['APPDATA'])/'Spotify'/'Spotify.exe')},
    'discord':{'com.squirrel.Discord.Discord'},
    'vs code':{'Microsoft.VisualStudioCode'},
    'paint':{'Microsoft.Paint_8wekyb3d8bbwe!App'},
    'firefox':{'308046B0AF4A39CB','E7CF176E110C211B'},
    'snipping tool':{'Microsoft.ScreenSketch_8wekyb3d8bbwe!App'},
}

def trusted_app(name,app):
    if name=='rider':
        # JetBrains registers its versioned executable under FOLDERID_ProgramFilesX64.
        title=app['Name']
        return (re.fullmatch(APPS[name],title,re.I) and
                app.get('AppID')==rf'{{6D809377-6AF0-444B-8957-A3773F02200E}}\JetBrains\{title}\bin\rider64.exe')
    return app.get('AppID') in APP_IDS[name]

def _start_apps(command,allowed,env):
    from local_vision import guard_server,stop_probe_job
    if not allowed():return None
    deadline=time.monotonic()+12
    # Suspend until the whole process tree is in a kill-on-close job. A
    # descendant can inherit stdout, so never depend on pipe EOF to finish.
    with tempfile.TemporaryFile() as output:
        proc=spawn_guarded(command,stdin=subprocess.DEVNULL,stdout=output,
                              stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW|4,env=env)
        job=None
        try:
            job=guard_server(proc)
            while allowed():
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError()
                try:code=proc.wait(timeout=min(.08,remaining))
                except subprocess.TimeoutExpired:continue
                if not allowed():return None
                if code:raise subprocess.CalledProcessError(code,command)
                break
            else:return None
        finally:
            try:
                if job:stop_probe_job(job,proc)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=1)
        if not allowed():return None
        output.seek(0)
        return output.read()

def discover_app(name,allowed=lambda:True):
    # Never substitute user text into PowerShell or execute a user-supplied path.
    script='[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress'
    system=Path(os.environ['SystemRoot'])
    result=_start_apps([str(system/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',script],
                       allowed,env=child_env())
    if result is None:return None
    apps=json.loads(result.decode('utf-8-sig') or '[]')
    if isinstance(apps,dict):apps=[apps]
    matches=[a for a in apps if trusted_app(name,a)]
    if len(matches)!=1:raise FileNotFoundError()
    app=matches[0]
    return app['Name'],[str(system/'explorer.exe'),'shell:AppsFolder\\'+app['AppID']],child_env()

def launch(plan,allowed):
    # Permissions may have changed since Tk scheduled this worker.
    name,command,env=plan
    if not allowed():return None
    with output_commits['open']:
        if 'open' in output_pending or not allowed():return None
        subprocess.Popen(command,env=env)
    return name

user=ct.WinDLL('user32',use_last_error=True)
user.WindowFromPoint.argtypes=[w.POINT]
user.WindowFromPoint.restype=w.HWND
user.GetForegroundWindow.restype=w.HWND
user.GetAncestor.argtypes=[w.HWND,w.UINT]
user.GetAncestor.restype=w.HWND
user.GetWindowThreadProcessId.argtypes=[w.HWND,ct.POINTER(w.DWORD)]
user.GetClassNameW.argtypes=[w.HWND,w.LPWSTR,ct.c_int]
user.GetWindowTextW.argtypes=[w.HWND,w.LPWSTR,ct.c_int]
user.SendMessageTimeoutW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM,w.UINT,w.UINT,ct.POINTER(ct.c_size_t)]
def volume(direction):
    vk=0xAF if direction=='up' else 0xAE
    for _ in range(3):
        user.keybd_event(vk,0,0,0);user.keybd_event(vk,0,2,0)

def control_at(point):
    # A browser can replace a control without changing the native window.
    try:
        from comtypes.client import CreateObject,GetModule
        uia=GetModule('UIAutomationCore.dll')
        client=CreateObject(uia.CUIAutomation,interface=uia.IUIAutomation)
        element=client.ElementFromPoint(uia.tagPOINT(*point))
        if not element or not element.CurrentIsEnabled or element.CurrentIsOffscreen:return None
        runtime=tuple(element.GetRuntimeId())
        kind=element.CurrentControlType
        name=element.CurrentName or element.CurrentAutomationId
        if not runtime or not name or kind in (uia.UIA_WindowControlTypeId,
                uia.UIA_PaneControlTypeId,uia.UIA_DocumentControlTypeId):return None
        pattern=element.GetCurrentPattern(uia.UIA_InvokePatternId)
        if not pattern:return None
        invoke=pattern.QueryInterface(uia.IUIAutomationInvokePattern)
        return (runtime,kind,element.CurrentAutomationId,name),invoke
    except Exception:
        # Providers can disappear mid-query. Never fall back to window identity.
        return None

def native_window(point,desktop_pid=None):
    h=user.WindowFromPoint(w.POINT(*point))
    root=user.GetAncestor(h,2)
    pid=w.DWORD()
    if not root or not user.GetWindowThreadProcessId(root,ct.byref(pid)) or pid.value in (os.getpid(),desktop_pid):return None
    title=ct.create_unicode_buffer(256)
    user.GetWindowTextW(root,title,len(title))
    return h,root,pid.value,title.value

def window_info(point,desktop_pid=None):
    native=native_window(point,desktop_pid)
    if not native:return None
    control=control_at(point)
    if not control or native_window(point,desktop_pid)!=native:return None
    # Pass only value data across worker apartments.
    return (*native,control[0])

def cursor_at(point):
    actual=w.POINT()
    return bool(user.GetCursorPos(ct.byref(actual))) and (actual.x,actual.y)==point

def click_input_clear():
    # All mouse buttons, Shift, Ctrl, Alt and both Windows keys.
    return not any(user.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,5,6,16,17,18,91,92))

def click(point,target,confirmed=False,begin=None,desktop_pid=None):
    def eligible():
        if not target or not click_input_clear() or window_info(point,desktop_pid)!=target:return None
        control=control_at(point)
        if not control or control[0]!=target[4]:return None
        if native_window(point,desktop_pid)!=target[:4] or not click_input_clear():return None
        # The confirmation dialog itself can move the pointer off the approved control.
        if not confirmed and not cursor_at(point):return None
        return control
    # Tk may take time to grant the click. Invoke only a freshly verified control.
    if begin is not None and (not eligible() or not begin()):return False
    control=eligible()
    if not control:return False
    try:control[1].Invoke()
    except Exception:return None  # The provider may have acted before disconnecting.
    return True

kernel=ct.WinDLL('kernel32',use_last_error=True)
kernel.GetFileInformationByHandleEx.argtypes=[w.HANDLE,ct.c_int,ct.c_void_p,w.DWORD]
kernel.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
kernel.OpenProcess.restype=w.HANDLE
kernel.CloseHandle.argtypes=[w.HANDLE]
kernel.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,ct.POINTER(w.DWORD)]
kernel.GetPackageFamilyName.argtypes=[w.HANDLE,ct.POINTER(w.UINT),w.LPWSTR]
user.IsChild.argtypes=[w.HWND,w.HWND]

def is_notepad(pid):
    process=kernel.OpenProcess(0x1000,False,pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:return False
    try:
        name=ct.create_unicode_buffer(32768)
        size=w.DWORD(len(name))
        if not kernel.QueryFullProcessImageNameW(process,0,name,ct.byref(size)):return False
        path=Path(name.value)
        windows=Path(os.environ['SystemRoot'])
        if path in (windows/'System32/notepad.exe',windows/'notepad.exe'):return True
        if path.name.casefold()!='notepad.exe':return False
        family=ct.create_unicode_buffer(128)
        length=w.UINT(len(family))
        return (kernel.GetPackageFamilyName(process,ct.byref(length),family)==0 and
                family.value=='Microsoft.WindowsNotepad_8wekyb3d8bbwe')
    finally:kernel.CloseHandle(process)

def focus_snapshot():
    # Capture only native window identities on Tk. Process verification and
    # cross-process messaging stay on the worker.
    class Info(ct.Structure):
        _fields_=[('size',w.DWORD),('flags',w.DWORD)]+[(k,w.HWND) for k in ('active','focus','cap','menu','move','caret')]+[('rect',w.RECT)]
    info=Info();info.size=ct.sizeof(info)
    if not user.GetGUIThreadInfo(0,ct.byref(info)):return None
    if not info.active or not info.focus or user.GetForegroundWindow()!=info.active:return None
    owner,editor=w.DWORD(),w.DWORD()
    if not user.GetWindowThreadProcessId(info.active,ct.byref(owner)):return None
    if not user.GetWindowThreadProcessId(info.focus,ct.byref(editor)):return None
    if owner.value!=editor.value or not user.IsChild(info.active,info.focus):return None
    return info.active,info.focus,owner.value

def notepad_target():
    target=focus_snapshot()
    if not target:return None
    active,focus,pid=target
    def cls(hwnd):
        name=ct.create_unicode_buffer(128)
        user.GetClassNameW(hwnd,name,128)
        return name.value.lower()
    if cls(active)=='notepad' and cls(focus) in ('edit','richeditd2dpt','richedit50w') and is_notepad(pid):
        return target
    return None

def insert(target,text,allowed=None):
    if not target or notepad_target()!=target:return False
    value=ct.create_unicode_buffer(text)
    result=ct.c_size_t()
    # A timed-out editor can still apply EM_REPLACESEL. Never retry.
    with output_commits['type']:
        if focus_snapshot()!=target:return False
        if 'type' in output_pending or (allowed is not None and not allowed()):return False
        if user.SendMessageTimeoutW(target[1],0xC2,1,ct.addressof(value),2,1000,ct.byref(result)):return True
    return None
