"""Validate desktop intents and execute local operations."""
import ctypes as ct
from contextlib import contextmanager,ExitStack
from ctypes import wintypes as w
import datetime,io,json,os,re,subprocess,sys,tempfile,threading,time,winreg
from pathlib import Path
from child_env import child_env
import isolated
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

def screen_opt_out(message):
    """Check the user's original wording before any screen data leaves the PC."""
    words=re.sub(r"[\W_]+"," ",re.sub(r"['’]","",message.casefold())).strip()
    # Normalize contractions before checking either a directive or a passive
    # restriction ("make sure it isn't uploaded"). Also handle speech spacing.
    words=re.sub(r'\b(is|are|was|were|has|have|had|does|did|would|could|might|need|should|must|do|ca|wo|sha)n ?t\b',
                 r'\1 not',words)
    # Hyphens and speech pauses normalize to spaces. A location restriction
    # may precede or follow the device, independent of the requested action.
    limit=r'(?:only|solely|exclusively|strictly|entirely|fully|wholly|completely|purely|just)'
    local=rf'(?:(?:the|my|our|a|{limit}) ){{0,3}}local(?: (?:vision|processing|ocr|model))?'
    if re.search(rf'\b(?:off ?line|locally|on device|(?:use|using) {local})\b',words):
        return True
    device=r'(?:my |this |the |our )?(?:own |local )?(?:pc|computer|device|machine|laptop|desktop|workstation)'
    on_device=rf'(?:on|within|inside) {device}'
    location=rf'(?:{on_device}|{local})'
    # Apply both the place of processing and where the data must stay,
    # regardless of whether the request uses an imperative or a statement.
    processing=(r'(?:process(?:ing|ed)?|analy[sz](?:e|ed|ing)|run ocr|'
                r'(?:do|handle|run|perform) (?:it|this|that|everything|all|the analysis|the processing))')
    if re.search(rf'\b{processing} (?:\w+ ){{0,4}}{on_device}\b',words):
        return True
    if re.search(rf'\b(?:keep|kept|stays?|remains?) (?:\w+ ){{0,4}}(?:{on_device}|private|local|here)\b',words):
        return True
    if re.search(rf'\b(?:{limit} {location}|{location} {limit}|{location} (?:and )?nowhere else|'
                 rf'{limit} (?:run|use|read) (?:\w+ ){{0,4}}{on_device})\b',words):
        return True
    # Withholding consent does not require an imperative or a named service.
    # Leave ordinary observations ("I don't understand this error") alone.
    if re.search(r'\b(?:i|we) (?:\w+ ){0,3}(?:not|never) (?:\w+ ){0,2}'
                 r'(?:(?:want|wish) (?:the |my |our |any )?(?:this|that|it|anything|image|screen|data|information|pictures?)|'
                 r'consent|authorize|authorise|allow|permit|approve|'
                 r'give (?:you )?(?:permission|consent))\b',words):
        return True
    # A read-only request can prohibit changes while still allowing inspection.
    if re.search(r'\b(?:dont|don t|not|never|avoid|without|refrain from) (?:ever )?'
                 r'(?:look|see|read|access|record|view|inspect|process|analy[sz]e|save|store)\b',words):
        return True
    # Crossing the device boundary can be described without "upload" or
    # "share", e.g. "nothing goes beyond this PC" or "not off my laptop".
    if (re.search(rf'\b(?:outside(?: of)?|beyond|off(?: of)?|out of|away from) {device}\b',words)
            and re.search(r'\b(?:no|not|never|nothing|without|avoid|stop|prevent|keep|forbid|prohibit)\b',words)):
        return True
    # Bind a refusal to the following transfer or destination. A server,
    # website or upload mentioned before "is not responding" is diagnostic.
    refusal=r'(?:off|out of|away from|nowhere|no|not|never|nothing|without|avoid|skip|stop|disable|refuse|refrain|cannot|forbid|prohibit|prevent|don t)'
    # Include disclosure to recipients even when neither "upload" nor a
    # particular provider is mentioned. "Don't give me advice" is unrelated.
    disclosure=(r'(?:disclos(?:e|ed|ing|ure)|reveal(?:ed|ing)?|distribut(?:e|ed|ing|ion)|'
                r'(?:giv(?:e|en|ing)|show(?:n|ing)?|pass(?:ed|ing)?|hand(?:ed|ing)?) '
                r'(?:\w+ ){0,4}(?:it|this|images?|pictures?|screens?|screenshots?|contents?|data|access|copies|copy))')
    transfer=(rf'(?:{disclosure}|send(?:ing)?|sent|uploads?|uploading|uploaded|shar(?:e|ed|ing)|transmit(?:ting|ted)?|'
              r'transfer(?:ring|red)?|pass(?:ing)? (?:it|this|the image) along|put (?:it|this|the image) anywhere|'
              r'forward(?:ing|ed)?|post(?:ing|ed)?|publish(?:ing|ed)?|leaves?|leaving|captur(?:e|ing)|screenshots?)')
    destination=(r'(?:cloud|on ?line|web|websites?|www|internet|net|public(?:ly)?|third part(?:y|ies)|'
                 r'(?:chat ?)?gpt|open ?ai|api|social media|data centers?|networks?|platforms?|storage|'
                 r'servers?|(?:other|external|online|outside|third party) services?|'
                 r'the wire|external(?:ly)?|remote(?:ly)?)')
    if re.search(rf'\b(?:ask|permission|approval|consent|confirm) (?:\w+ ){{0,3}}before '
                 rf'(?:\w+ ){{0,3}}(?:{transfer}|{destination})\b',words):
        return True
    return bool(re.search(rf'\b{refusal} (?:(?!but |because |why )\w+ ){{0,8}}(?:{transfer}|{destination})\b',words)
                or re.search(rf'\b(?:{transfer}|{destination}(?: processing)?) (?:is |are )?(?:forbidden|prohibited|not allowed|disabled|off limits)\b',words))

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
ROUTES=('astra','web')
NO_ARGUMENT=('save','copy','click',*ROUTES)

# These cues can only waive an extra confirmation. They never select an
# operation or change the user's payload. Unfamiliar wording still reaches UI.
ACTION_CUES={
    'save':r'screen ?shot|screen capture|snapshot|screen|desktop|display',
    'open':r'open|launch|start|bring up|pull up|fire (?:it )?up|run',
    'copy':r'copy|clipboard',
    'click':r'click|press|activate|tap',
    'volume':r'volume|louder|quieter|sound|audio|turn (?:it )?(?:up|down)',
    'find':r'find|search|locate|look for',
    'type':r'type|write|insert|enter|put|paste',
    'note':r'note|jot|write (?:this |it )?down',
    'handoff':r'ask|tell|pass|send|hand (?:it )?off',
    'astra':r'astra',
    'web':r'web|online|internet|google|browse|look (?:it |this )?up|sources',
}

def mentioned_apps(text):
    return {ALIASES.get(key,key) for key in APPS.keys()|ALIASES.keys()
            if re.search(r'(?<!\w)'+re.escape(key)+r'(?!\w)',text,re.I)}

def needs_confirmation(name,arg,evidence,original,web_mode):
    if re.search(r"\b(?:never|avoid|not|unless|instead of|if|without|no|dont|stop)\b|n['’]t\b",original,re.I):
        return True
    if name=='web' and web_mode in ('Ask first','Automatic'):
        # Freshness is an explicit exception to keyword-only routing.
        import web_lookup
        if web_lookup.CURRENT.search(original):return False
    if name not in ROUTES and re.search(r'\b(?:how (?:do|can|would|should) (?:i|we)|how to|what does|what is|explain how)\b',original,re.I):
        return True
    if not re.search(rf'\b(?:{ACTION_CUES[name]})\b',evidence,re.I):
        return True
    if name=='open':
        return mentioned_apps(evidence)!={arg}
    if name=='volume':
        directions={'up':r'up|louder|increase|raise','down':r'down|quieter|decrease|lower|reduce'}
        matches={key for key,words in directions.items() if re.search(rf'\b(?:{words})\b',evidence,re.I)}
        return matches!={arg}
    if name=='save':
        # A request to inspect the screen does not imply permission to keep a PNG.
        return not re.search(r'\b(?:(?:take|grab|save|capture|snap|keep) (?:a |the |this |my )?'
                             r'(?:screen ?shot|snapshot|screen capture)|'
                             r'(?:save|capture) (?:my |the |this |current ){0,2}(?:screen|desktop|display))\b',
                             evidence,re.I)
    return False

def operation(name,arg):
    """Validate data, never a command line. Both entry points use these limits."""
    if not isinstance(name,str) or not isinstance(arg,str) or (arg and not arg.isprintable()):
        raise ValueError('Invalid operation')
    if name in NO_ARGUMENT and not arg:return name,''
    if name=='open':
        key=ALIASES.get(arg.casefold(),arg.casefold())
        if key in APPS:return name,key
    if name=='volume' and arg in ('up','down'):return name,arg
    if name in LIMITS and len(arg)<=LIMITS[name] and (arg.strip() or name=='find'):
        return name,arg
    raise ValueError('Unknown or unsupported desktop operation')

def shortcut(text):
    """Explicit slash commands let the user keep literal payloads off the chat API."""
    fields=text.strip().split(maxsplit=1)
    if not fields or not fields[0].startswith('/'):return None
    name=fields[0][1:].casefold()
    if name not in (*ACTIONS,'handoff',*ROUTES):return None
    arg=fields[1] if len(fields)>1 else ''
    if name in ROUTES:return name,arg
    if name=='look' and not arg:return name,''
    return operation(name,arg)

def interpret(args,original,*,web_mode='Keyword only'):
    """Bind a single proposal to this turn without parsing its sentence structure."""
    if not isinstance(args,dict) or set(args)!={'action','argument','evidence','intent'}:
        raise ValueError('Invalid command proposal')
    evidence=args['evidence']
    if (args['intent'] not in ('direct','implied') or not isinstance(evidence,str)
            or not evidence.strip() or evidence not in original):
        raise ValueError('Missing current instruction')
    name,arg=operation(args['action'],args['argument'])
    if name in LIMITS and arg not in original:raise ValueError('Changed payload')
    if name=='open' and arg not in mentioned_apps(original):raise ValueError('Unrequested app')
    if name in ('astra','handoff'):
        target=r'\bastra\b' if name=='astra' else r'\bsky\s?dive\b'
        if not re.search(target,original,re.I):raise ValueError('Missing named destination')
    confirm=args['intent']=='implied' or needs_confirmation(name,arg,evidence,original,web_mode)
    return (name,arg),confirm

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

# Disk operations take only their own worker lock. Tk pauses new admissions
# before checking locked(), then applies generation changes once writes finish.
output_commits={kind:threading.Lock() for kind in ('save','note')}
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

def _open_note(path):
    import _winapi,msvcrt
    # OPEN_ALWAYS, FILE_FLAG_OPEN_REPARSE_POINT and no sharing. A rollback
    # must never truncate text written by another instance.
    handle=_winapi.CreateFile(str(path),_winapi.GENERIC_WRITE,0,0,4,0x00200000,0)
    try:fd=msvcrt.open_osfhandle(handle,os.O_BINARY|os.O_APPEND)
    except BaseException:
        _winapi.CloseHandle(handle)
        raise
    # OPEN_REPARSE_POINT does not cover hard links. Check the same exclusive
    # handle that will be used for appending and any short-write rollback.
    try:
        if os.fstat(fd).st_nlink!=1:raise OSError('Expected a single link to Notes.txt')
    except BaseException:
        os.close(fd)
        raise
    return os.fdopen(fd,'ab',buffering=0)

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
                f=_open_note(path)
                if 'note' in output_pending or (allowed is not None and not allowed()):return None
                before=f.seek(0,os.SEEK_END)
                if 'note' in output_pending or (allowed is not None and not allowed()):return None
                try:
                    if f.write(data)!=len(data):raise OSError('Incomplete note')
                except BaseException:
                    f.truncate(before)
                    raise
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
    # Invoke the element we actually verified. Never inject global mouse input.
    if not target or not click_input_clear() or window_info(point,desktop_pid)!=target:return False
    control=control_at(point)
    if not control or control[0]!=target[4]:return False
    if native_window(point,desktop_pid)!=target[:4] or not click_input_clear():return False
    # The confirmation dialog itself can move the pointer off the approved control.
    if not confirmed and not cursor_at(point):return False
    if begin is not None and not begin():return False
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
    if (allowed is not None and not allowed()) or focus_snapshot()!=target:return False
    if user.SendMessageTimeoutW(target[1],0xC2,1,ct.addressof(value),2,1000,ct.byref(result)):return True
    return None
