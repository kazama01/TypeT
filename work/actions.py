"""Explicit Type T desktop commands. Only parse the current user input."""
import ctypes as ct
from ctypes import wintypes as w
import datetime,json,os,re,subprocess,sys,tempfile,time,winreg
from pathlib import Path
from child_env import child_env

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

RULES=[
 ('handoff',r'(?:ask|tell) sky ?dive to (.{1,900})'),
 ('save',r'(?:take|save|capture|grab) (?:a |the )?(?:screen ?shot|screen capture)(?: of (?:my |the )?screen)?|screenshot'),
 ('look',r'(?:look at|analy[sz]e|check|read|see) (?:my |the )?screen(?: and (.+))?'),
 ('copy',r'copy (?:that|it|(?:the |your )?(?:last |previous )?(?:reply|answer|response))(?: to (?:my |the )?clipboard)?'),
 ('volume',r'turn (up|down) (?:the |my )?volume|(?:turn )?(?:the |my )?volume (up|down)|(raise|lower) (?:the |my )?volume'),
 ('open',r'(?:open|launch|start) (.{1,72})'),
 ('find',r'(?:search (?:my )?files for|find (?:my |the )?files? (?:named |called )?)(.{1,120})'),
 ('find',r'(?:search|find) (?:my )?files'),
 ('click',r'click (?:that button|this button|here|there|at (?:the |my )?(?:pointer|cursor))'),
 ('type',r'type (?:in|into) notepad[,: ]+(.{1,500})'),
 ('note',r'(?:add|save|take) a note[,: ]+(.{1,500})'),
]
APPS={
 'skydive':'Skydive',
 'rider':r'JetBrains Rider(?: [\d.]+)?','unity hub':'Unity Hub','notepad':'Notepad',
 'calculator':'Calculator','chrome':'Google Chrome','edge':'Microsoft Edge','explorer':'File Explorer',
 'spotify':'Spotify','discord':'Discord','vs code':'Visual Studio Code','paint':'Paint',
 'firefox':'(?:Mozilla )?Firefox','snipping tool':'Snipping Tool','settings':'Settings',
}
ALIASES={'sky dive':'skydive','jetbrains rider':'rider','google chrome':'chrome','microsoft edge':'edge','file explorer':'explorer',
         'visual studio code':'vs code','vs code':'vs code','vscode':'vs code','unity':'unity hub'}

def parse(message):
    line=message.strip()
    line=re.sub(r'^(?:(?:hey[, ]+)?type ?t[, ]+)?(?:(?:can|could|would|will) you )?(?:please[, ]+)?','',line,flags=re.I)
    for action,pattern in RULES:
        text=line if action in ('note','type','handoff') else re.sub(r'(?:[, ]+please)?[?.!]*$','',line,flags=re.I)
        m=re.fullmatch(pattern,text,re.I)
        if not m:continue
        arg=next((v.strip() for v in m.groups() if v),'')
        if action=='open':
            arg=ALIASES.get(arg.lower(),arg.lower())
            if arg not in APPS:return None
        if action=='volume':arg='up' if arg.lower() in ('up','raise') else 'down'
        return action,arg
    return None

def interpret(args,original):
    """Accept known operations with data arguments, never a command line."""
    name=args.get('action')
    arg=args.get('argument')
    if not isinstance(arg,str) or any(ord(c)<32 for c in arg):raise ValueError('Invalid argument')
    arg=arg.strip()
    def checked(value):
        operation=(name,value)
        return operation,parse(original)!=operation
    if name in ('save','copy','click'):return checked('')
    if name=='open':
        key=ALIASES.get(arg.casefold(),arg.casefold())
        if key in APPS:return checked(key)
    if name=='volume' and arg in ('up','down'):return checked(arg)
    limits={'find':120,'type':500,'note':500,'handoff':900}
    if name in limits and len(arg)<=limits[name] and (arg or name=='find'):
        return checked(arg)
    raise ValueError('Unknown or unsupported desktop operation')

def folder(name):
    key=r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'
    value={'Documents':'Personal','Pictures':'My Pictures','Downloads':'{374DE290-123F-4565-9164-39C4925E467B}'}.get(name,name)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k,value)[0]))
    except OSError:return Path.home()/name

def save_image(image):
    directory=folder('Pictures')/'Type T'
    directory.mkdir(parents=True,exist_ok=True)
    path=directory/datetime.datetime.now().strftime('Screen %Y-%m-%d %H-%M-%S-%f.png')
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=directory,delete=False) as f:
            temporary=Path(f.name)
            image.save(f,'PNG')
        # Windows rename is atomic and refuses to overwrite an existing capture.
        temporary.rename(path)
        temporary=None
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)
    return path

def append_note(text):
    path=folder('Documents')/'Type T'/'Notes.txt'
    path.parent.mkdir(exist_ok=True,parents=True)
    if path.is_symlink() or path.parent.is_junction():raise OSError()
    with path.open('a',encoding='utf8') as f:f.write(text+'\n')
    return path

SEARCH_SECONDS=8
def search(term):
    # Redirected folders can block inside a single directory read. Keep all
    # filesystem enumeration in a child that subprocess.run can kill and reap.
    end=time.monotonic()+SEARCH_SECONDS
    roots=[str(folder(k)) for k in ('Desktop','Downloads','Documents','Pictures')]
    request=json.dumps([term,roots,end-.5]).encode('ascii')
    try:
        result=subprocess.run([sys.executable,'-I','-S',str(Path(__file__).with_name('file_search.py'))],
            input=request,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,env=child_env(),timeout=SEARCH_SECONDS)
    except subprocess.TimeoutExpired as exc:raise TimeoutError() from exc
    paths,partial=json.loads(result.stdout)
    return [Path(p) for p in paths],partial

def launch(name):
    # Never substitute user text into PowerShell or execute a user-supplied path.
    script='[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress'
    system=Path(os.environ['SystemRoot'])
    result=subprocess.check_output([str(system/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',script],
        creationflags=subprocess.CREATE_NO_WINDOW,timeout=12,env=child_env())
    apps=json.loads(result.decode('utf-8-sig') or '[]')
    if isinstance(apps,dict):apps=[apps]
    if name=='skydive':
        matches=[a for a in apps if a.get('AppID')=='OpenAI.Codex_2p2nqsd0c76g0!Skydive']
    else:
        matches=[a for a in apps if re.fullmatch(APPS[name],a['Name'],re.I)]
    if not matches:raise FileNotFoundError()
    app=matches[0]
    subprocess.Popen([str(system/'explorer.exe'),'shell:AppsFolder\\'+app['AppID']],env=child_env())
    return app['Name']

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

def control_identity(point):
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
        return runtime,kind,element.CurrentAutomationId,name
    except Exception:
        # Providers can disappear mid-query. Never fall back to window identity.
        return None

def window_info(point):
    h=user.WindowFromPoint(w.POINT(*point))
    root=user.GetAncestor(h,2)
    pid=w.DWORD()
    if not root or not user.GetWindowThreadProcessId(root,ct.byref(pid)) or pid.value==os.getpid():return None
    title=ct.create_unicode_buffer(256)
    user.GetWindowTextW(root,title,len(title))
    identity=control_identity(point)
    if not identity:return None
    return h,root,pid.value,title.value,identity

def cursor_at(point):
    actual=w.POINT()
    return bool(user.GetCursorPos(ct.byref(actual))) and (actual.x,actual.y)==point

def click_input_clear():
    # All mouse buttons, Shift, Ctrl, Alt and both Windows keys.
    return not any(user.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,5,6,16,17,18,91,92))

class MouseInput(ct.Structure):
    _fields_=[('dx',w.LONG),('dy',w.LONG),('mouseData',w.DWORD),('flags',w.DWORD),
              ('time',w.DWORD),('extra',ct.c_size_t)]

class Input(ct.Structure):
    # MOUSEINPUT is the largest member of the Win32 INPUT union.
    _fields_=[('type',w.DWORD),('mouse',MouseInput)]

user.SendInput.argtypes=[w.UINT,ct.POINTER(Input),ct.c_int]
user.SendInput.restype=w.UINT

def click_batch(point):
    # SM_X/Y/CX/CYVIRTUALSCREEN include monitors left of or above the primary.
    left,top,width,height=(user.GetSystemMetrics(i) for i in (76,77,78,79))
    x,y=point[0]-left,point[1]-top
    if not (0<=x<width<=65536 and 0<=y<height<=65536):return None
    # Aim at the pixel centre in the normalized 16-bit coordinate space.
    move=MouseInput((2*x+1)*32768//width,(2*y+1)*32768//height,0,0x8000|0x4000|0x0001)
    return (Input*3)(Input(0,move),Input(0,MouseInput(flags=2)),Input(0,MouseInput(flags=4)))

def click(point,target):
    if not target or window_info(point)!=target:return False
    if not click_input_clear():return False
    if not user.SetCursorPos(*point):return False
    if not cursor_at(point) or window_info(point)!=target or not cursor_at(point):return False
    batch=click_batch(point)
    if batch is None or not click_input_clear() or not cursor_at(point):return False
    accepted=user.SendInput(len(batch),batch,ct.sizeof(Input))
    if accepted==2:
        # A partial batch may have left the button down. Release only, never retry.
        user.SendInput(1,ct.byref(batch[2]),ct.sizeof(Input))
    return accepted==len(batch)

def notepad_target():
    # Only an already focused Notepad editor. No terminal or general keystrokes.
    class Info(ct.Structure):
        _fields_=[('size',w.DWORD),('flags',w.DWORD)]+[(k,w.HWND) for k in ('active','focus','cap','menu','move','caret')]+[('rect',w.RECT)]
    info=Info();info.size=ct.sizeof(info)
    if not user.GetGUIThreadInfo(0,ct.byref(info)):return None
    def cls(hwnd):
        name=ct.create_unicode_buffer(128)
        user.GetClassNameW(hwnd,name,128)
        return name.value.lower()
    if cls(info.active)=='notepad' and cls(info.focus) in ('edit','richeditd2dpt','richedit50w'):
        return info.active,info.focus
    return None

def insert(target,text):
    if not target or notepad_target()!=target:return False
    value=ct.create_unicode_buffer(text)
    result=ct.c_size_t()
    return bool(user.SendMessageTimeoutW(target[1],0xC2,1,ct.addressof(value),2,1000,ct.byref(result)))
