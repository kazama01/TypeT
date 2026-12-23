"""Type T microphone and capture preferences. Reject unavailable replacement shortcuts."""
import json,os,string,tempfile,threading
from pathlib import Path
from dataclasses import dataclass,asdict,field
import actions
import web_lookup
import tkinter as tk
from tkinter import ttk
from mic_control import MicKey

FILE=Path(os.environ['LOCALAPPDATA'])/'TypeT'/'microphone.json'
KEYS={k:ord(k) for k in string.ascii_uppercase+string.digits}
KEYS.update({'Space':32,**{f'F{i}':111+i for i in range(1,13)}})
MODS={'Ctrl':2,'Alt':1,'Shift':4}

@dataclass(frozen=True)
class Settings:
    enabled:bool=True
    mods:int=3
    key:str='T'
    auto_stop:bool=True
    pause:int=900
    auto_send:bool=True
    maximum:int=30
    live_scale:int=100
    manual_scale:int=0
    enlarge_text:bool=False
    permissions:dict=field(default_factory=actions.defaults)
    speech_model:str='small.en'
    vocabulary:str='Unity, Rider, Astra, Type T, Skydive, RTX'
    review_acronyms:bool=True
    background_volume:int=30
    web_mode:str='Keyword only'
    idle_mode:str='Luna API'
    idle_min:int=5
    idle_max:int=12
    cloud_voice:bool=False
    cloud_vocabulary:bool=False

    def __post_init__(self):
        if type(self.cloud_voice)!=bool or type(self.cloud_vocabulary)!=bool:raise ValueError()
        if self.idle_mode not in ('Luna API','Local only','Off'):raise ValueError()
        if type(self.idle_min)!=int or type(self.idle_max)!=int or not 1<=self.idle_min<self.idle_max<=180:raise ValueError()
        if self.web_mode not in web_lookup.MODES:raise ValueError()
        if type(self.background_volume)!=int or not 0<=self.background_volume<=100:raise ValueError()
        if self.speech_model not in ('small.en','base.en'):raise ValueError()
        if not isinstance(self.vocabulary,str) or len(self.vocabulary)>200 or type(self.review_acronyms)!=bool:raise ValueError()
        if not isinstance(self.permissions,dict):raise ValueError()
        if any(v not in actions.LEVELS for v in self.permissions.values()):raise ValueError()
        if any(type(x)!=bool for x in (self.enabled,self.auto_stop,self.auto_send,self.enlarge_text)):raise ValueError()
        if type(self.mods)!=int or self.mods not in (1,2,3,5,6,7) or self.key not in KEYS:raise ValueError()
        if self.pause not in range(400,2600,100) or self.maximum not in (15,30,45,60):raise ValueError()
        if type(self.live_scale)!=int or type(self.manual_scale)!=int:raise ValueError()
        if self.live_scale not in (50,75,100) or self.manual_scale not in (0,50,75,100):raise ValueError()

    def register(self,callback):
        return MicKey(callback,self.mods,KEYS[self.key] if self.enabled else 0)

    def hint(self,binding):
        if not self.enabled:return 'Mic shortcut off'
        if not binding.active:return 'Shortcut busy · Use Talk'
        return '+'.join([k for k,v in MODS.items() if self.mods&v]+[self.key])+'  Mic'

def load(warn=None):
    try:
        raw=json.loads(FILE.read_text(encoding='utf8'))
    except FileNotFoundError:return Settings()
    except (OSError,ValueError):raw=None
    shortcut={'enabled','mods','key'}
    if (isinstance(raw,dict) and shortcut<=raw.keys()
            and {'permissions','auto_send','idle_mode','web_mode'}<=raw.keys()
            and isinstance(raw['permissions'],dict) and actions.ACTIONS.keys()<=raw['permissions'].keys()):
        try:return Settings(**raw)
        except (ValueError,TypeError):pass
    if warn:warn('Settings damaged or unreadable · Check permissions in Settings')
    # Recover independent preferences without granting missing permissions.
    raw=raw if isinstance(raw,dict) else {}
    safe=Settings(enabled=False,auto_send=False,idle_mode='Off',web_mode='Blocked',
                  permissions=dict.fromkeys(actions.ACTIONS,'Blocked'))
    values=asdict(safe)
    levels=raw.get('permissions')
    if isinstance(levels,dict):
        for key in values['permissions']:
            if levels.get(key) in actions.LEVELS:values['permissions'][key]=levels[key]
    # An incomplete binding must never acquire a default key or modifier.
    if shortcut<=raw.keys():
        combo={key:raw[key] for key in shortcut}
        try:Settings(**combo)
        except (TypeError,ValueError):pass
        else:values.update(combo)
    for key in values.keys()-shortcut-{'permissions','idle_min','idle_max'}:
        if key not in raw:continue
        try:Settings(**{key:raw[key]})
        except (TypeError,ValueError):continue
        values[key]=raw[key]
    try:
        return Settings(**{**values,**{k:raw[k] for k in ('idle_min','idle_max') if k in raw}})
    except (TypeError,ValueError):return Settings(**values)

def apply(old,new,callback):
    combo=(new.mods,KEYS[new.key] if new.enabled else 0)
    reuse=combo==old.combo and old.active
    committed=threading.Event()
    def on_press():
        if committed.is_set() and binding.active:callback()
    binding=old if reuse else new.register(on_press)
    # Retry an occupied startup shortcut, but let unrelated preferences save.
    if new.enabled and not binding.active and combo!=old.combo:
        binding.close()
        raise ValueError('Shortcut unavailable. Try another combination.')
    temporary=None
    try:
        FILE.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile('w',dir=FILE.parent,delete=False) as f:
            temporary=Path(f.name)
            json.dump(asdict(new),f)
        os.replace(temporary,FILE)
        temporary=None
    except Exception:
        if not reuse:binding.close()
        raise
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)
    if not reuse:
        old.close()
        committed.set()
    return binding

def dialog(g):
    if g['busy'] or g['app'].grab_current():return
    pet=g.get('pet')
    floating=pet and pet.active
    parent=pet.chat if floating else g['app']
    if floating:
        pet.opened=True;pet.show_chat()
    win=tk.Toplevel(parent)
    win.title('Type T · Settings')
    win.transient(parent);win.resizable(False,False)
    bg=g['bg'];ink=g['ink'];accent=g['clay']
    win.configure(bg=bg,padx=20,pady=16)
    tabs=ttk.Notebook(win);tabs.pack(fill='x')
    page=tk.Frame(tabs,bg=bg,padx=12,pady=10)
    tabs.add(page,text='  Microphone  ')
    def line(t=5):
        frame=tk.Frame(page,bg=bg);frame.pack(fill='x',pady=(t,0));return frame
    def label(parent,text,heading=False):
        w=tk.Label(parent,text=text,fg=accent if heading else ink,bg=bg,
                   font=('Segoe UI',12,'bold') if heading else ('Segoe UI',10))
        w.pack(side='left');return w
    def check(parent,text,var):
        w=tk.Checkbutton(parent,text=text,variable=var,bg=bg,activebackground=bg,fg=ink,
                         font=('Segoe UI',10),cursor='hand2',highlightthickness=0,padx=4)
        w.pack(side='left');return w
    def choice(parent,var,values):
        w=ttk.Combobox(parent,textvariable=var,values=values,width=8,state='readonly',font=('Segoe UI',10))
        w.pack(side='right');return w
    flags={m:tk.BooleanVar(win) for m in MODS}
    enabled,auto,send=[tk.BooleanVar(win) for _ in range(3)]
    key,pause,maximum=[tk.StringVar(win) for _ in range(3)]
    label(line(0),'Microphone',True)
    check(line(),'Enable global shortcut',enabled)
    keys=line()
    boxes=[check(keys,m,var) for m,var in flags.items()]
    letter=choice(keys,key,list(KEYS))
    label(line(),'Press once to talk. Press again to finish.')
    ttk.Separator(page).pack(fill='x',pady=(15,5))
    check(line(),'Finish automatically after a pause',auto)
    timing=line(8);label(timing,'Pause length')
    delay=choice(timing,pause,[f'{i/10:.1f} s' for i in range(4,26)])
    duration=line(9);label(duration,'Recording limit')
    choice(duration,maximum,[f'{i} s' for i in (15,30,45,60)])
    check(line(12),'Send after transcription',send)
    label(line(2),'Attached previews always wait for review.')
    ttk.Separator(page).pack(fill='x',pady=(12,2))
    label(line(),'Speech recognition',True)
    cloud_voice=tk.BooleanVar(win);cloud_vocabulary=tk.BooleanVar(win)
    check(line(),'GPT-Transcribe · $0.0045/min',cloud_voice)
    label(line(1),'Sends voice clips to OpenAI. Local fallback below.').config(wraplength=365,justify='left')
    share=check(line(0),'Also send all vocabulary hints to OpenAI',cloud_vocabulary)
    def sync_cloud(*_):
        share.config(state='normal' if cloud_voice.get() else 'disabled')
        if not cloud_voice.get():cloud_vocabulary.set(False)
    cloud_voice.trace_add('write',sync_cloud)
    speech_model=tk.StringVar(win);vocabulary=tk.StringVar(win);review=tk.BooleanVar(win)
    options=line()
    for value,title in [('small.en','Small.en · Accuracy'),('base.en','Base.en · Speed')]:
        tk.Radiobutton(options,text=title,variable=speech_model,value=value,bg=bg,fg=ink,
                       font=('Segoe UI',9),highlightthickness=0).pack(side='left')
    label(line(),'Vocabulary hints · separate with commas')
    tk.Entry(line(),textvariable=vocabulary,font=('Segoe UI',10),width=30).pack(fill='x',ipady=3)
    check(line(),'Review possible VSR mix-ups',review)
    page=tk.Frame(tabs,bg=bg,padx=12,pady=10)
    tabs.add(page,text='  Screen capture  ')
    live,manual=tk.StringVar(win),tk.StringVar(win)
    enlarge=tk.BooleanVar(win)
    label(line(0),'Screen capture',True)
    def resolution(title,var,options):
        label(line(12),title)
        w=ttk.Combobox(line(),textvariable=var,values=list(options.values()),state='readonly',font=('Segoe UI',10))
        w.pack(fill='x')
    sizes={i:f'{i}%   ·   {max(1,parent.winfo_screenwidth()*i//100)} × {max(1,parent.winfo_screenheight()*i//100)}' for i in (100,75,50)}
    shot_sizes={0:'Auto   ·   Fit within 2048 × 1536',**sizes}
    resolution('Local vision and text recognition',live,sizes)
    label(line(),'Use 100% for small code and console text.')
    label(line(),'Lower resolutions reduce local processing.')
    check(line(),'Enlarge small text for OCR (1.5×)',enlarge)
    resolution('Send + screen',manual,shot_sizes)
    label(line(),'Larger uploads can cost more API tokens.')
    label(line(),'Changes apply to the next capture.')
    page=tk.Frame(tabs,bg=bg,padx=12,pady=8)
    tabs.add(page,text='  Permissions  ')
    label(line(0),'Voice and text commands',True)
    permissions={}
    for action,(title,default,example) in actions.ACTIONS.items():
        bar=line(4)
        label(bar,title)
        permissions[action]=tk.StringVar(win)
        choice(bar,permissions[action],actions.LEVELS).config(width=12)
    web_mode=tk.StringVar(win)
    bar=line(8)
    label(bar,'Web search · Codex')
    choice(bar,web_mode,web_lookup.MODES).config(width=12)
    web_help=label(line(6),'')
    web_help.config(wraplength=320,justify='left')
    def explain_web(*_):
        mode=web_mode.get()
        web_help.config(text={
            web_lookup.MEMORY_WEB:'Search without asking. Queries may share details from this chat and its memories with Codex Web and search providers.',
            'Automatic':'Suggest searches for current information. Review the query before sending.',
            'Ask first':'Review every web query, including /web shortcuts.',
            'Blocked':'Disable web searches.',
        }.get(mode,'Ask for a search or use /web. Review conversational searches before sending.'))
    web_mode.trace_add('write',explain_web)
    def examples():
        from tkinter import messagebox
        messagebox.showinfo('Type T · Desktop commands',
            'Luna interprets your request and any conditions. Type T applies your permissions on this PC. '
            'For local commands without chat, type /save, /open Rider, /copy, /volume down, /find filename, /note text, /type text, /click or /handoff task.\n\n'+
            '\n'.join('• '+v[2] for v in actions.ACTIONS.values())+
            '\n\n“Take a screenshot” captures the current primary screen. Ctrl+Shift+S or the pet menu saves the attached preview if present, otherwise a fresh screenshot. Files go to Pictures / Type T. Local saving works with sharing blocked. Send screen to GPT also applies when Luna recognizes a request for visual help. Ask first includes attached previews. Automatic can skip the prompt when Luna understands you want to share. '
            'For notes, typing, file searches and Skydive tasks, Luna must copy your text exactly. Quotes are optional. '
            'Search checks Desktop, Downloads, Documents and Pictures. Notes append to Documents / Type T / Notes.txt.'
            '\n\nKeep the pointer on the target from submission until the click. For typing, focus the Notepad editor during the countdown. '
            'Type T verifies the control before routing and again before clicking. Use Ask first for important work.'
            '\n\n“Ask Skydive to…” opens Skydive and copies your task. Paste it there to continue. Both Open apps and Write clipboard apply.'
            '\n\nReview the proposed Astra question before sending it with chat context and relevant memories. Only a manually submitted single term like /astra Unity can skip review.'
            '\n\nLuna interprets /web and /astra questions before review. This can cost API tokens even if you decline. For /web follow-ups Luna may also receive your previous question. Codex runs the search. No privacy uses recent chat and relevant memories to build and send searches automatically. Other modes review multiword queries. Ask first always prompts.'
            '\n\nApps: '+', '.join(actions.APPS),parent=win)
    g['button'](line(),'Command examples',examples).pack(anchor='w')
    page=tk.Frame(tabs,bg=bg,padx=12,pady=12)
    tabs.add(page,text=' Audio ')
    label(line(0),'While Type T speaks',True)
    label(line(12),'Other apps’ volume (% of original)')
    background_volume=tk.IntVar(win)
    tk.Scale(line(),from_=0,to=100,resolution=5,orient='horizontal',variable=background_volume,
             bg=bg,fg=ink,troughcolor=g['soft'],activebackground=accent,highlightthickness=0).pack(fill='x')
    label(line(5),'0% mutes other apps. 100% turns ducking off.').config(wraplength=320,justify='left')
    label(line(10),'Type T stays at her usual volume. Other apps return to their previous levels when speech ends.').config(wraplength=320,justify='left')
    ttk.Separator(page).pack(fill='x',pady=(16,4))
    label(line(),'Idle conversation',True)
    idle_mode=tk.StringVar(win)
    minimum,maximum_idle=tk.StringVar(win),tk.StringVar(win)
    row=line(10);label(row,'Conversation source')
    choice(row,idle_mode,['Luna API','Local only','Off']).config(width=12)
    for title,var in [('Minimum minutes',minimum),('Maximum minutes',maximum_idle)]:
        row=line(10);label(row,title)
        tk.Spinbox(row,from_=1,to=180,textvariable=var,width=7,font=('Segoe UI',10)).pack(side='right')
    label(line(12),'Random pauses after your last interaction. Luna uses API credits. No screen or chat history is attached.').config(wraplength=320,justify='left')
    page=win
    error=label(line(8),'')
    error.config(fg='#af2534',wraplength=350,justify='left')
    def sync(*_):
        for b in boxes:b.config(state='normal' if enabled.get() else 'disabled')
        letter.config(state='readonly' if enabled.get() else 'disabled')
        delay.config(state='readonly' if auto.get() else 'disabled')
        error.config(text='')
    enabled.trace_add('write',sync);auto.trace_add('write',sync)
    def populate(s):
        cloud_vocabulary.set(s.cloud_vocabulary);cloud_voice.set(s.cloud_voice)
        idle_mode.set(s.idle_mode);minimum.set(s.idle_min);maximum_idle.set(s.idle_max)
        web_mode.set(s.web_mode)
        background_volume.set(s.background_volume)
        speech_model.set(s.speech_model);vocabulary.set(s.vocabulary);review.set(s.review_acronyms)
        enabled.set(s.enabled);auto.set(s.auto_stop);send.set(s.auto_send)
        for m,v in flags.items():v.set(bool(s.mods&MODS[m]))
        key.set(s.key);pause.set(f'{s.pause/1000:.1f} s');maximum.set(f'{s.maximum} s')
        live.set(sizes[s.live_scale]);manual.set(shot_sizes[s.manual_scale])
        enlarge.set(s.enlarge_text)
        for action,var in permissions.items():var.set(s.permissions.get(action,'Blocked'))
        sync()
    populate(g['prefs'])
    if enabled.get() and not g['hotkey'].active:error.config(text='Shortcut unavailable. Choose another or retry Save.')
    pending=retry_id=None
    def cancel_retry(event):
        nonlocal retry_id
        if event.widget is win and retry_id is not None:
            win.after_cancel(retry_id)
            retry_id=None
    win.bind('<Destroy>',cancel_retry,add='+')
    def save():
        nonlocal pending,retry_id
        waiting,remaining=pending or (None,80)
        pending=None
        try:
            low,high=int(minimum.get()),int(maximum_idle.get())
            if not 1<=low<high<=180:raise ValueError()
        except ValueError:
            error.config(text='Audio · Choose 1–180 minutes with minimum below maximum.');return
        if len(vocabulary.get())>200:
            error.config(text='Use at most 200 characters for vocabulary hints.');return
        mods=sum(MODS[m] for m,v in flags.items() if v.get())
        if not mods&3:
            if enabled.get():error.config(text='Select Ctrl or Alt for a global shortcut.');return
            mods=3
        new=Settings(enabled.get(),mods,key.get(),auto.get(),round(float(pause.get().split()[0])*1000),
                     send.get(),int(maximum.get().split()[0]),
                     next(k for k,v in sizes.items() if v==live.get()),
                     next(k for k,v in shot_sizes.items() if v==manual.get()),enlarge.get(),
                     {k:v.get() for k,v in permissions.items()},speech_model.get(),vocabulary.get().strip(),review.get(),background_volume.get(),web_mode.get(),
                     idle_mode.get(),low,high,cloud_voice.get(),cloud_vocabulary.get())
        if waiting is not None and waiting!=new:
            error.config(text='Settings changed. Press Save to confirm.');return
        if new.enabled and MicKey.cleanup_pending((new.mods,KEYS[new.key])):
            if not remaining:
                error.config(text='Shortcut still busy. Retry Save or choose another.');return
            # Leave the old shortcut in place and keep Cancel responsive.
            error.config(text='Waiting for the previous shortcut to be released…')
            save_button.config(state='disabled')
            pending=(new,remaining-1)
            def retry():
                nonlocal retry_id
                retry_id=None
                save_button.config(state='normal')
                save_button.invoke()
            retry_id=win.after(50,retry)
            return
        try:g['save_preferences'](new)
        except ValueError as e:error.config(text=str(e));return
        except OSError:error.config(text='Could not save settings. Check local storage.');return
        win.destroy()
    bar=line(10)
    button=g['button']
    button(bar,'Defaults',lambda:populate(Settings())).pack(side='left')
    save_button=button(bar,'Save',save,True)
    save_button.pack(side='right')
    button(bar,'Cancel',win.destroy).pack(side='right',padx=6)
    win.bind('<Escape>',lambda e:win.destroy())
    win.update_idletasks()
    x=parent.winfo_rootx()+(parent.winfo_width()-win.winfo_reqwidth())//2
    y=parent.winfo_rooty()+(parent.winfo_height()-win.winfo_reqheight())//2
    win.geometry(f'+{max(0,min(x,win.winfo_screenwidth()-win.winfo_reqwidth()-16))}+{max(0,min(y,win.winfo_screenheight()-win.winfo_reqheight()-80))}')
    win.grab_set();win.lift();win.focus_force()
    return win
