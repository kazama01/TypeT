import json
import tkinter as tk
import sqlite3
import routing
import spending,mic_control,mic_settings
import actions,action_ui,action_policy
import web_lookup,webbrowser
import random
web_sources=[]
pending_label='Astra'
import audio_duck
duck=audio_duck.Ducking()
last_reply=''
typing_timer=None
astra_pending=False
background_worker=None
astra_next=False
astra_preflight=None
astra_notes=''
chat_epoch=0
permission_generation=dict.fromkeys(actions.ACTIONS,0)
cloud_generation=0
web_generation=0
from memory import Memory,IncompatibleHistory,MissingChat
from local_vision import Viewer,capture_size,fingerprint,changed
from tkinter import messagebox
from pathlib import Path
import os,sys,threading,queue,tempfile,subprocess,io,wave,time,ctypes
from PIL import Image, ImageTk,ImageGrab
os.chdir(Path(__file__).parent)
ctypes.windll.user32.SetProcessDPIAware()
app=tk.Tk()
app.title('Type T  •  Luna')
storage_warning='Storage unavailable. This session is in memory only.'
memory=None
closing=threading.Event()
foreground_cancel=None
def begin_foreground(message):
    """Register cancellation and lock both views together for a user task."""
    global foreground_cancel
    foreground_cancel=threading.Event()
    update(message,True)
    return foreground_cancel

def cancel_pending():
    """One dispatch point for Escape and both Cancel buttons."""
    global typing_timer
    cancel_capture=globals().get('_cancel_capture') if globals().get('_capture_epoch')==chat_epoch else None
    if foreground_cancel is None and not cancel_capture:return False
    if foreground_cancel is not None:foreground_cancel.set()
    if cancel_capture:
        cancel_capture()
    elif typing_timer is not None:
        app.after_cancel(typing_timer);typing_timer=None;update('Typing cancelled')
    elif stream is not None:record(cancel=True)
    elif recognition_cancel is not None:
        engine.cancel_transcription(recognition_cancel)
        update('Cancelling transcription…',True)
    else:
        status.config(text='Cancellation requested…')
    return True

app.iconbitmap('type.ico')
bg='#fcfaf7'; ink='#382b2c'; clay='#974731'; soft='#efe6df'
app.configure(bg=bg)
app.resizable(False,False)
small=app.winfo_screenheight()<870
width=440
def row(parent=app,**kw):
    w=tk.Frame(parent,bg=bg);w.pack(fill='x',padx=18,**kw);return w
def label(parent,text,size=10,color=ink,weight='normal'):
    return tk.Label(parent,text=text,font=('Segoe UI',size,weight),fg=color,bg=parent['bg'],bd=0,wraplength=width-42)
def button(parent,text,fn,accent=False):
    return tk.Button(parent,text=text,command=fn,borderwidth=0,highlightthickness=0,font=('Segoe UI',10,'bold'),fg='white' if accent else ink,bg=clay if accent else soft,activebackground='#e3d2c6',cursor='hand2',padx=10,pady=6)
def sky():
    if not busy:action_ui.dispatch(globals(),('open','skydive'),preserve_draft=True)
top=row(pady=10)
label(top,'TYPE T',15,clay,'bold').pack(side='left')
button(top,'Open Skydive ↗',sky).pack(side='right')
def pin():
    on=not app.attributes('-topmost')
    app.attributes('-topmost',on);pinbtn.config(text='Unpin' if on else 'Pin')
fast=tk.BooleanVar(value=False)
def speed_change():
    if not busy:status.config(text='Fast  ·  Higher API cost or Codex usage' if fast.get() else 'Standard speed')
speed=tk.Checkbutton(top,text='Fast',variable=fast,command=speed_change,indicatoron=False,
    font=('Segoe UI',10,'bold'),fg=ink,bg=soft,selectcolor='#ffcf94',activebackground='#e3d2c6',
    cursor='hand2',bd=0,padx=11,pady=6,highlightthickness=0)
speed.pack(side='right',padx=4)
def set_speed_label(*args):
    speed.config(text='Fast ✓' if fast.get() else 'Fast')
fast.trace_add('write',set_speed_label)
pinbtn=button(top,'Pin',pin);pinbtn.pack(side='right',padx=6)
portrait=Image.open('portrait.png').crop((50,28,515,492))
size=max(125,min(304,app.winfo_screenheight()-615))
portrait.thumbnail((size,size),Image.Resampling.LANCZOS)
pic=ImageTk.PhotoImage(portrait)
panel=tk.Label(app,image=pic,bg='white',bd=0);panel.pack(fill='x')
box=tk.Frame(app,bg='#342a2b',width=width,height=120 if small else 142);box.pack(fill='x')
box.pack_propagate(False)
captions=tk.Frame(box,bg=box['bg']);captions.place(relx=.5,rely=.5,anchor='center',width=width-20)
en=label(captions,'What’s on your mind?',12,'white','bold');en.pack()
ja=label(captions,'何か気になることがありますか？',10,'#f4c7b5');ja.pack(pady=3)
status=label(app,'Loading local speech models…',10,clay);status.pack(pady=7)
route_info=tk.StringVar(value='')
def cancel_astra(event=None):
    global astra_next
    # The visible route control and Escape revoke the same in-flight
    # approval. Never cancel an unrelated task just because Astra is armed.
    if astra_preflight is not None and astra_preflight is foreground_cancel:
        cancel_pending()
        return
    if astra_next:
        astra_next=False
        route_info.set('')
        status.config(text='Ready')
    elif astra_notes and 'View notes' in route_info.get():show_notes()
    elif web_sources and 'Sources' in route_info.get():show_sources()

def show_sources():
    if capturing():return
    parent=pet.chat if globals().get('pet') and pet.active else app
    win=tk.Toplevel(parent);win.transient(parent);win.title('Type T · Codex web results')
    win.configure(bg=bg,padx=18,pady=14)
    label(win,'Search results  ·  Codex subscription',11,clay,'bold').pack(anchor='w')
    for url,title in web_sources:
        link=label(win,web_lookup.urlsplit(url).hostname+'  ·  '+title[:75],10,'#275c88')
        link.config(cursor='hand2',justify='left',anchor='w')
        link.pack(fill='x',pady=5)
        link.bind('<Button-1>',lambda e,u=url:webbrowser.open_new_tab(u))
    button(win,'Close',win.destroy).pack(pady=5)
    win.bind('<Escape>',lambda e:win.destroy())
    win.grab_set();win.focus_force()
route_label=label(app,'',9,clay,'bold')
route_label.config(textvariable=route_info,cursor='hand2')
route_label.pack()
route_label.bind('<Button-1>',cancel_astra)
heard=label(app,'',9);heard.pack()
bar=row(pady=4)
field=tk.Entry(bar,font=('Segoe UI',12),relief='solid',borderwidth=1,fg=ink)
field.pack(side='left',expand=True,fill='x',ipady=5,padx=(0,6))
send=button(bar,'Send',lambda:submit(),True);send.pack(side='right')
buttons=row(pady=4)
mic=button(buttons,'●  Talk',lambda:record(),True)
replay=button(buttons,'Replay',lambda:play())
screen=button(buttons,'Preview screen',lambda:capture())
for w in [mic,replay,screen]:w.pack(side='left',expand=True,fill='x',padx=2)
livebar=row(pady=3)
livebtn=button(livebar,'Local vision',lambda:toggle_live())
livebtn.pack(side='left')
vision_mode=tk.StringVar(value='Intel + OCR')
litebtn=tk.OptionMenu(livebar,vision_mode,'Intel + OCR','Text only','RTX 5060')
litebtn.config(bg=soft,fg=ink,font=('Segoe UI',10),highlightthickness=0,bd=0)
litebtn.pack(side='left',padx=4)
hint='On send, GPT gets screen text or a visual summary.'
liveinfo=label(livebar,hint,9)
liveinfo.config(wraplength=235,justify='left')
liveinfo.pack(side='left',padx=8)
mini=tk.Label(panel,bd=0,highlightthickness=2,highlightbackground=clay)
live=None
stopping=None
latest=None
scene=None
styles=row(pady=5)
voice_label=label(styles,'Voice  ·  Automatic',10,clay,'bold')
voice_label.pack(side='left')
clear=button(styles,'New chat',lambda:reset());clear.pack(side='right')
archive=button(styles,'History',lambda:show_history());archive.pack(side='right',padx=4)
meter=tk.StringVar()
def refresh_cost(stats):
    global usage_stats
    usage_stats=stats
    if stats is None:
        meter.set('API estimate unavailable · Click for pricing');return
    count,total,today,last=stats
    recent=f'Last ${last[0]/1e9:.7f}' if last else 'No calls logged'
    meter.set(f'API est.  ·  {recent}  ·  Total ${total:.7f}')
def costs(event=None):
    if capturing():return
    info='No estimate available.'
    if usage_stats:
        count,total,today,last=usage_stats
        info=f'Today  ${today:.7f}     Total  ${total:.7f}   ({count} calls)'
        if last and last[1]=='gpt-transcribe':
            info+=f'\nLast call · GPT-Transcribe · {last[2]/1000:g} s'
        elif last:
            mode='Fast' if last[1] in ('priority','fast') else 'Standard'
            info+=f'\nLast API call  ·  {mode}  ·  {last[2]} in / {last[3]} out'
    searches=spending.web_calls()
    if searches is not None:
        info+=f'\n\nCodex web searches · {searches[1]} today · {searches[0]} total\nCodex runs the searches. Luna interprets /web and /astra first.\nAPI estimates include these checks, even if you decline.'
    else:info+='\n\nCodex web searches · Usage unavailable'
    warning=spending.last_unresolved()
    if warning:info+='\n\nBackground usage uncertain at shutdown ('+warning+'). Check provider usage.'
    messagebox.showinfo('Type T · Estimated API spend',info+
        '\n\nGPT-6 Luna · USD per million tokens\nStandard   $0.10 input   $0.01 cached   $0.50 output'
        '\nFast   $0.20 input   $0.02 cached   $1.00 output'
        '\nCache writes and long prompts cost extra and are included.'
        '\nGPT-Transcribe · $0.0045 per minute'
        '\n\nMetered API calls on this PC since tracking began. Includes model routing and transcription. Excludes Codex, earlier calls, credits and tax. Check OpenAI Usage for billing.')
try:refresh_cost(spending.summary())
except (sqlite3.Error,OSError):refresh_cost(None)
def capturing():
    return globals().get('_capture_pending')=='active'
def capture_map(event):
    cancel=globals().get('_cancel_capture')
    if cancel and isinstance(event.widget,(tk.Toplevel,tk.Tk)):cancel()
app.bind_all('<Map>',capture_map,add='+')
def preferences():
    if capturing():return
    return mic_settings.dialog(globals())
settings_row=row()
settings_button=button(settings_row,'Settings',preferences)
settings_button.pack(side='right')
cancel_button=button(settings_row,'Cancel',cancel_pending,True)
costlabel=label(settings_row,'',9,clay)
costlabel.config(textvariable=meter,cursor='hand2')
costlabel.pack(side='left',expand=True)
costlabel.bind('<Button-1>',costs)
footer=label(app,'',9,'#725f5a')
footer.pack(pady=(3,8))
def show_notes(event=None):
    if capturing():return
    if astra_notes:messagebox.showinfo('Astra',astra_notes)
footer.bind('<Button-1>',show_notes)
events=queue.Queue();history=[];shot=None;audio=None;stream=None;output=None;playing=0;busy=False
def focus_if_active(entry):
    try:current=entry.focus_displayof()
    except KeyError:return  # Internal Tk widget, such as a combobox popup.
    if current is not None and current.winfo_toplevel() is entry.winfo_toplevel():
        entry.focus_set()
def update(text,locked=False):
    global busy,foreground_cancel,astra_preflight
    busy=locked
    if not locked:
        if astra_preflight is not None:
            if not astra_pending:
                astra_preflight.set()
                route_info.set('')
            astra_preflight=None
        foreground_cancel=None
    show,hide=(cancel_button,settings_button) if foreground_cancel is not None else (settings_button,cancel_button)
    if not show.winfo_manager():
        hide.pack_forget()
        show.pack(side='right',before=costlabel)
    status.config(text=text)
    for b in (mic,screen,field,send,clear,replay,speed,archive):b.config(state='disabled' if locked else 'normal')
    sync_live()
    if not audio:replay.config(state='disabled')
    if not locked:focus_if_active(field)
def sync_live():
    on=live is not None
    pending=stopping is not None
    litebtn.config(state="disabled" if on or busy or pending else "normal")
    livebtn.config(state='normal' if on or (not busy and not pending) else 'disabled',
                   text='Stopping…' if pending else ('■ Stop vision' if on else 'Local vision'),
                   bg='#ac2638' if on else soft,fg='white' if on else ink)
    screen.config(state='disabled' if busy else 'normal')
    send.config(text='Send + screen' if shot is not None else 'Send + context' if on else 'Send')
    app.title(('Type T  •  '+vision_mode.get()+' ON') if on else ('Type T  •  Luna  •  Intel + RTX' if memory else 'Type T  •  Luna'))

def affinity(flag,window=None):
    # Keep our preview and conversation out of Windows desktop captures.
    user=ctypes.windll.user32
    user.GetAncestor.restype=ctypes.c_void_p
    hwnd=user.GetAncestor(ctypes.c_void_p((window or app).winfo_id()),2)
    return user.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd),flag)

restore_pending=False
def end_live(reason=None):
    global live,latest,scene,stopping,restore_pending
    if live is None and not restore_pending:return
    if live is not None:
        token=live
        token.set();live=None;latest=None;scene=None
        token.visual=token.words=None
        if getattr(token,'gpu_pending',False):stopping=token
        mini.place_forget();mini.config(image='');mini.photo=None
    companion=globals().get('pet')
    # Retry transient Windows failures without scheduling a late reset that
    # could remove protection from a newly started session.
    restore_pending=True
    for _ in range(2):
        restored=affinity(0)
        if companion and not companion.protect():restored=False
        if restored:
            restore_pending=False
            break
    if restore_pending:reason='Vision stopped · Could not restore screenshot visibility. Restart Type T.'
    liveinfo.config(text=reason or hint,fg=ink,cursor='')
    sync_live()

def gpu_stopped(token):
    global stopping
    token.gpu_pending=False
    if getattr(token,'cleanup_failed',False) and (stopping is token or live is token) and not restore_pending:
        liveinfo.config(text='Vision server stopped after a cleanup error.')
    if stopping is token:
        stopping=None
        sync_live()

SCENE_TTL=12
preview_handles=set()
def refresh_scene(token):
    global scene
    # A native prompt temporarily owns the foreground. Keep the original
    # observation until a frame from the underlying window can be checked.
    if getattr(token,'capture_after',0)==float('inf'):return
    if latest is None:
        scene=None
        return
    # Keep the original capture time even when incidental animation is ignored.
    now=time.monotonic()
    foreground=actions.user.GetForegroundWindow()
    if latest[2].task[2] not in (None,foreground) and foreground not in preview_handles:
        scene=None
        return
    parts=[item for item in (token.visual,token.words)
           if item and not changed(item[1],latest[2])
           and now-item[2]<=(SCENE_TTL if item[1].tiles==latest[2].tiles else 5)]
    scene=('\n'.join(item[0] for item in parts),min(item[2] for item in parts)) if parts else None

def report_vision(result):
    token,text,when,error,kind,mark=result
    if token is not live:return
    if not error and when<token.since:return
    if error:
        if token.mode=='Intel + OCR' and kind=='Intel':
            token.failed=True
            token.visual=None
        else:
            end_live(error);return
    elif kind in ('Intel','RTX'):
        if token.visual and when<token.visual[2]:return
        token.visual=(text,mark,when)
    else:
        if token.words and when<token.words[2]:return
        token.words=(text,mark,when)
    refresh_scene(token)
    mode=token.mode
    if token.mode=='Intel + OCR':
        if token.failed:mode='GPU unavailable · OCR'
        elif not token.visual:mode='OCR · Intel loading'
    liveinfo.config(text=mode+f' · {prefs.live_scale}%\nPreview shared text',fg=clay,cursor='hand2')

def read_scene(event=None):
    if live is None or capturing():return
    win=tk.Toplevel(app);win.transient(app);win.title('Local vision  ·  '+vision_mode.get())
    win.configure(bg=bg);win.resizable(False,False)
    caption=label(win,'',11);caption.pack(padx=18,pady=16)
    label(win,'Shared only for approved screen questions.\nClose this window to continue.',9,clay).pack(padx=12,pady=6)
    button(win,'Close',win.destroy).pack(pady=10)
    win.update_idletasks()
    # The caption must remain empty until Windows protects this exact window.
    try:
        hwnd=actions.user.GetAncestor(win.winfo_id(),2)
        protected=hwnd and ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd),0x11)
    except (OSError,tk.TclError):
        protected=False
    if not protected:
        if win.winfo_exists():win.destroy()
        status.config(text='Preview closed · Windows could not exclude it from capture.')
        return
    token=live
    timer=None
    def cancel_tick(event):
        if event.widget is not win:return
        preview_handles.discard(hwnd)
        if timer is not None:win.after_cancel(timer)
    win.bind('<Destroy>',cancel_tick)
    preview_handles.add(hwnd)
    def tick():
        nonlocal timer
        timer=None
        if live is not token:win.destroy();return
        refresh_scene(token)
        caption.config(text=scene[0] if scene else 'Reading the screen locally…')
        timer=win.after(350,tick)
    tick()
mini.bind('<Button-1>',read_scene)
liveinfo.bind('<Button-1>',read_scene)

def received(pair):
    global latest
    token,frame,stamp,*marks=pair
    if token is not live:return
    # Two events can share a Windows clock tick. Only admit frames
    # strictly newer than a dismissed prompt, including queued frames.
    if frame is not None and (stamp<token.since or stamp<=getattr(token,'capture_after',-1)):return
    if frame is None:
        end_live('Capture failed. Local vision stopped.');return
    latest=(frame,stamp,marks[0] if marks else fingerprint(frame,previous=latest[2] if latest else None))
    refresh_scene(token)
    mini.photo=ImageTk.PhotoImage(frame.resize((112,max(1,round(112*frame.height/frame.width))),Image.Resampling.BILINEAR))
    mini.config(image=mini.photo,cursor='hand2')
    mini.place(relx=1,rely=1,x=-8,y=-8,anchor='se')

def watch(token):
    previous=None
    while not token.is_set():
        try:
            when=time.monotonic()
            if when<=getattr(token,'capture_after',-1):
                token.wait(.05)
                continue
            foreground=actions.user.GetForegroundWindow()
            if foreground in preview_handles:
                token.wait(.1)
                continue
            image=capture_size(ImageGrab.grab(all_screens=False),prefs.live_scale)
            if when<=getattr(token,'capture_after',-1) or foreground!=actions.user.GetForegroundWindow():
                token.wait(.05)
                continue
            mark=fingerprint(image,foreground,previous)
            previous=mark
        except Exception:
            events.put((received,(token,None,0)));return
        if token.is_set():return
        events.put((received,(token,image,when,mark)))
        if token.wait(.48):return

gpu_session=threading.Lock()
def observe(token,kind):
    text_only=kind=="OCR"
    if not text_only:
        # The old worker releases its slot only after reaping its server.
        while not gpu_session.acquire(timeout=.1):
            if token.is_set():
                events.put((gpu_stopped,token))
                return
    viewer=None
    previous=None
    previous_capture=None
    previous_stamp=0
    try:
        if token.is_set():return
        if text_only:
            from text_reader import TextReader
            viewer=TextReader(token)
        else:viewer=Viewer(token,intel=kind=="Intel")
        viewer.start()
        while not token.is_set():
            source=latest
            if not source or live is not token:
                token.wait(.15);continue
            if not text_only and viewer.proc.poll() is not None:raise RuntimeError()
            frame,stamp,mark=source
            capture_id=(frame.size,token.since)
            if stamp<token.since:continue
            if capture_id!=previous_capture or changed(previous,mark) or stamp-previous_stamp>=SCENE_TTL/2 or (
                    previous.tiles!=mark.tiles and stamp-previous_stamp>=2):
                if text_only and prefs.enlarge_text:
                    from text_reader import enlarge_for_ocr
                    frame=enlarge_for_ocr(frame)
                description=viewer.describe(frame)
                if token.is_set():break
                previous_capture=capture_id
                previous_stamp=stamp
                previous=mark
                events.put((report_vision,(token,description,stamp,None,kind,mark)))
                token.wait(.32 if text_only or kind=="Intel" else 1.0)
            else:token.wait(.15 if text_only else .45)
    except Exception as exc:
        msg='Vision files missing.' if isinstance(exc,FileNotFoundError) else 'Local vision stopped. Check GPU memory and retry.'
        if text_only:msg='Windows OCR unavailable. Check English language support.'
        events.put((report_vision,(token,None,None,msg,kind,None)))
    finally:
        if text_only:
            if viewer:viewer.close()
        else:
            retire_gpu(token,viewer)

def retire_gpu(token,viewer):
    failed=False
    try:
        if viewer:viewer.close()
    except Exception:
        failed=True
    # Keep ownership until Windows confirms exit, even after a failed close.
    proc=getattr(viewer,'proc',None)
    reported=False
    while proc is not None:
        try:
            if proc.poll() is not None:break
            proc.kill()
        except OSError:pass
        if not reported:
            events.put((gpu_cleanup_pending,token))
            reported=failed=True
        time.sleep(.2)
    token.cleanup_failed=failed
    gpu_session.release()
    events.put((gpu_stopped,token))

def gpu_cleanup_pending(token):
    if live is token:end_live()
    if stopping is token:
        liveinfo.config(text='Vision cleanup failed · Waiting for the GPU process to exit.')

def toggle_live():
    global live
    if live is not None:end_live();return
    if busy or stopping is not None:return
    if shot is not None:preview(None)
    if not affinity(0x11):
        liveinfo.config(text='Could not exclude Type T from capture.');return
    live=threading.Event()
    live.since=time.monotonic()
    live.mode=vision_mode.get();live.visual=None;live.words=None;live.failed=False
    live.gpu_pending=live.mode!='Text only'
    liveinfo.config(text=('Starting '+live.mode+'…')+'\nText shared with GPT on send',fg=clay)
    sync_live()
    threading.Thread(target=watch,args=(live,),daemon=True).start()
    kinds={'Intel + OCR':['OCR','Intel'],'Text only':['OCR'],'RTX 5060':['RTX']}
    for kind in kinds[live.mode]:
        threading.Thread(target=observe,args=(live,kind),daemon=False).start()

def worker(fn,done,error='Something went wrong. Please retry.',cue=None):
    finished=threading.Event()
    owner=foreground_cancel
    def failed(message):
        # A late error must not unlock the next request's input controls.
        if owner is None or owner is foreground_cancel:update(message)
    def task():
        try:events.put((done,fn()))
        except (routing.UncertainDelivery,routing.RequestCancelled) as e:
            events.put((failed,str(e)))
        except Exception as e:
            events.put((failed,error+' ('+type(e).__name__+')'))
        finally:finished.set()
    threading.Thread(target=task,daemon=False).start()
    if cue:
        token=playing
        def waiting():
            if not finished.is_set() and playing==token and busy and speech is None and stream is None:
                acknowledge(cue)
        app.after(900,waiting)
def poll():
    try:
        while not spending.changes.empty():refresh_cost(spending.changes.get())
        while True:
            fn,arg=events.get_nowait();fn(arg)
    except queue.Empty:pass
    finally:app.after(40,poll)
acknowledgments={}
def load_history():
    """Open and read the startup selection on the worker, including lock retries."""
    deadline=time.monotonic()+12
    while not closing.is_set():
        try:
            memory=Memory()
            return memory,memory.turns(memory.chat,1),None
        except IncompatibleHistory as error:
            return None,[],f'{error} This session is in memory only.'
        except sqlite3.OperationalError as error:
            code=getattr(error,'sqlite_errorcode',0) & 0xff
            if code not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):break
            if time.monotonic()>=deadline:
                return None,[],'History is locked. This session is in memory only.'
            closing.wait(.2)
        except (OSError,sqlite3.Error):break
    return None,[],storage_warning

def load():
    global engine,sd,np
    if prefs.background_volume<100:
        try:duck.warm()
        except OSError:pass
    import engine,sounddevice as sd,numpy as np
    import acknowledgments as cues
    acknowledgments.update(cues.load(engine.render_reply))
    engine.start_speech(prefs.speech_model,closing=closing)
    events.put((lambda text:update(text,True),'Opening chat history…'))
    return load_history()
def loaded(result):
    global memory,storage_warning
    memory,last,warning=result
    if warning:storage_warning=warning
    restore(last)
    if warning:return
    if settings_warnings:update(settings_warnings[0])
    elif engine.speech_name!=prefs.speech_model:update(f'{prefs.speech_model} unavailable · Using {engine.speech_name}')
speech=None
speech_track=None
phrase_captions=[]
before_cue=None
def acknowledge(kind):
    if kind in acknowledgments and speech is None and stream is None:
        play(acknowledgments[kind].next())

def end_caption():
    global before_cue
    if before_cue is None:
        whole_line()
        return
    english,japanese,voice=before_cue
    before_cue=None
    caption(dict(en=english,ja=japanese))
    voice_label.config(text=voice)
    replay.config(state='disabled' if busy or not audio else 'normal')
def caption(a):
    en.config(text=a['en'],font=('Segoe UI',10 if len(a['en'])>100 else 12,'bold'))
    ja.config(text=a['ja'])
    if a.get('delivery'):voice_label.config(text='Auto voice  ·  '+a['delivery'].capitalize())
def whole_line():
    if len(phrase_captions)>1:
        caption(dict(ja=''.join(p['ja'].strip() for _,p in phrase_captions),
                     en=' '.join(p['en'].strip() for _,p in phrase_captions)))
        voice_label.config(text='Auto voice  ·  Mixed')
def stop():
    global playing,speech
    duck.stop()
    if speech is not None or before_cue is not None:end_caption()
    speech=None
    playing+=1
    sd.stop();replay.config(text='Replay')
def play(cue=None):
    global speech,before_cue
    if replay['text']=='Stop':
        stop();update('Ready');return
    wav=cue['audio'] if cue else audio
    if not wav:return
    stop();token=playing
    try:
        with wave.open(io.BytesIO(wav)) as w:
            rate=w.getframerate();samples=np.frombuffer(w.readframes(w.getnframes()),dtype='int16')
        from speech_motion import Speech
        parts=cue['captions'] if cue else phrase_captions
        track=Speech(samples,rate,cue['speech_track'] if cue else speech_track,parts)
        duck.start(prefs.background_volume,track.duration)
        sd.play(samples,rate)
        try:latency=sd.get_stream().latency
        except Exception:latency=0
        track.begin(latency);speech=track
        replay.config(text='Stop')
        if cue:
            before_cue=(en['text'],ja['text'],voice_label['text'])
            caption(cue)
            if not busy:replay.config(state='normal')
        else:status.config(text='Speaking Japanese…')
        def show_phrase(part):
            if playing==token and speech is track:caption(part)
        for start,part in parts:
            delay=max(0,round(1000*(track.started+start-time.perf_counter())))
            app.after(delay,show_phrase,part)
        def finish():
            global speech
            if token==playing:
                duck.stop()
                end_caption();speech=None;replay.config(text='Replay')
                if not cue:status.config(text='Ready')
        app.after(int(1000*(track.duration+latency))+80,finish)
    except Exception:
        stop()
        if not cue:update('Check your audio output, then press Replay.')
def preview(image):
    global shot,thumb
    shot=image
    if image is None:
        panel.config(image=pic);screen.config(text='Preview screen');send.config(text='Send');mic.config(text='●  Talk')
        update('Ready  ·  Type in English or tap Talk')
    else:
        copy=image.copy();copy.thumbnail((width,size))
        thumb=ImageTk.PhotoImage(copy);panel.config(image=thumb)
        send.config(text='Send + screen');screen.config(text='Remove screen');mic.config(text='●  Dictate')
        update('Manual preview  ·  Screen sharing permissions apply to this image.')
def zoom(event):
    if shot is None or busy:return
    win=tk.Toplevel(app);win.title('Local preview · Close to return to Type T')
    im=shot.copy();im.thumbnail((app.winfo_screenwidth()-100,app.winfo_screenheight()-150))
    win.photo=ImageTk.PhotoImage(im);tk.Label(win,image=win.photo).pack()
    win.bind('<Escape>',lambda e:win.destroy());win.transient(app);win.grab_set()
panel.bind('<Button-1>',zoom)
def capture():
    if busy:return
    if shot is not None:preview(None);return
    stop()
    token=begin_foreground('Preparing screen preview…')
    action_ui.capture_hidden(globals(),[app],prefs.manual_scale,preview,delay=320,
                             allowed=lambda:not token.is_set() and not closing.is_set())

def save_screen(event=None):
    if not busy and not app.grab_current():
        action_ui.dispatch(globals(),('save',''),preserve_draft=True,save_preview=True)
    return 'break'
output_changes=[]
def change_outputs(keys,apply,on_wait=None):
    # Tk is the sole writer of output_pending. Once paused, a worker either
    # already holds its commit lock or will see the pause before making a change.
    keys=set(keys)
    actions.output_pending.update(keys)
    # Test for a wait only after pausing admission, so an unrelated worker
    # cannot enter between the lock check and the pause.
    if on_wait and (output_changes or any(actions.output_commits[k].locked() for k in keys)):
        on_wait()
    output_changes.append((keys,apply))
    if len(output_changes)==1:drain_outputs()

def drain_outputs(deferred=False):
    keys,apply=output_changes[0]
    if any(actions.output_commits[key].locked() for key in keys):
        if not deferred:status.config(text='Waiting for the current action to finish…')
        app.after(40,drain_outputs,True)
        return
    try:
        apply()
    except (ValueError,OSError) as exc:
        if not deferred:raise
        status.config(text='Settings not saved · '+str(exc))
    finally:
        output_changes.pop(0)
        for key in keys:
            if not any(key in pending for pending,_ in output_changes):
                actions.output_pending.discard(key)
        if output_changes:app.after_idle(drain_outputs,True)

def restore(last=None):
    change_outputs(actions.output_commits,lambda:restore_chat(last))
def restore_chat(last=None):
    global audio,chat_epoch,astra_notes,astra_next,last_reply
    global idle_context
    idle_context=None
    last_reply=''
    web_sources.clear()
    astra_next=False
    route_info.set('')
    chat_epoch+=1
    astra_notes=''
    footer.config(text=mic_hint+'   ·   /astra   ·   VOICEVOX:ナースロボ＿タイプＴ',cursor='')
    voice_label.config(text='Voice  ·  Automatic')
    end_live();stop();audio=None;field.delete(0,'end');heard.config(text='')
    en.config(text='What’s on your mind?',font=('Segoe UI',12,'bold'))
    ja.config(text='何か気になることがありますか？');preview(None)
    if memory is None:
        update(storage_warning);return
    if last is None:
        try:last=memory.turns(memory.chat,1)
        except sqlite3.Error:
            update('Cannot load this chat. Check local storage.');return
    if last:
        a=last[0]
        last_reply=a['en']
        heard.config(text='You  ·  '+a['user'][:65]+('…' if len(a['user'])>65 else ''))
        en.config(text=a['en'],font=('Segoe UI',10 if len(a['en'])>100 else 12,'bold'))
        ja.config(text=a['ja'])
        update('Resumed  ·  '+a['stamp'][:16]+'  ·  History for earlier messages')
    else:update('Ready  ·  Text history saved locally')
def reset():
    change_outputs(actions.output_commits,new_chat)
def new_chat():
    if memory:
        try:memory.new()
        except sqlite3.Error:
            update('Could not start a new chat. Check storage.');return
    history.clear();restore_chat()

def show_history():
    if busy:return
    if not memory:
        messagebox.showwarning('History',storage_warning);return
    from tkinter.scrolledtext import ScrolledText
    end_live();stop()
    win=tk.Toplevel(app);win.title('Type T  ·  Conversation history')
    win.configure(bg=bg);win.transient(app);win.grab_set()
    win.geometry(f'{min(870,app.winfo_screenwidth()-50)}x{min(570,app.winfo_screenheight()-95)}')
    def finish():
        win.destroy();field.focus_set()
    win.bind('<Escape>',lambda e:finish())
    title=label(win,'Conversation history',16,clay,'bold');title.pack(anchor='w',padx=18,pady=10)
    line=tk.Label(win,text='Local text only  ·  Start a new chat to keep its context separate.',bg=bg,fg=ink,font=('Segoe UI',10))
    line.pack(anchor='w',padx=18)
    area=row(win,pady=10);area.pack_configure(fill='both',expand=True)
    items=tk.Listbox(area,width=30,exportselection=False,activestyle='none',selectbackground=clay,selectforeground='white',font=('Segoe UI',11),bd=0,highlightthickness=0)
    items.pack(side='left',fill='y')
    scroll=tk.Scrollbar(area,command=items.yview);scroll.pack(side='left',fill='y')
    items.config(yscrollcommand=scroll.set)
    log=ScrolledText(area,wrap='word',font=('Segoe UI',11),padx=12,pady=8,relief='flat',fg=ink)
    log.pack(side='right',fill='both',expand=True,padx=(10,0))
    log.tag_configure('who',foreground=clay,font=('Segoe UI',10,'bold'))
    log.tag_configure('jp',foreground='#785d50',font=('Yu Gothic UI',10))
    bottom=row(win,pady=(0,12))
    def chosen():
        idx=items.curselection()
        return rows[idx[0]]['chat'] if idx else None
    def render(event=None):
        ident=chosen()
        log.config(state='normal');log.delete('1.0','end')
        if ident:
            try:turns=memory.turns(ident)
            except sqlite3.Error:
                log.insert('end','Could not load this conversation. Check local storage and try again.')
                turns=[]
            for a in turns:
                log.insert('end','You   ·   '+a['stamp'][:16]+'\n','who')
                log.insert('end',a['user']+'\n\n')
                log.insert('end','Type T\n','who');log.insert('end',a['en']+'\n')
                log.insert('end',a['ja']+'\n\n','jp')
        else:log.insert('end','Your completed conversations will appear here.')
        log.see('end');log.config(state='disabled')
    def refresh(message=''):
        nonlocal rows
        try:rows=memory.chats()
        except sqlite3.Error:
            finish();update((message+' ' if message else '')+'Could not refresh history. Check local storage.')
            return
        if message:line.config(text=message)
        items.delete(0,'end');index=0
        for i,a in enumerate(rows):
            current=a['chat']==memory.chat
            if current:index=i
            items.insert('end',('● ' if current else '   ')+a['title'][:24])
        if rows:items.selection_set(index);items.see(index)
        for b in [resume,remove]:b.config(state='normal' if rows else 'disabled')
        render()
    def choose(event=None):
        if str(resume['state'])=='disabled':return  # Also guard double-clicks while deleting.
        ident=chosen()
        if not ident:return
        try:memory.select(ident)
        except MissingChat:
            refresh('That conversation was deleted in another window.')
            return
        except sqlite3.Error:
            line.config(text='Could not resume this conversation. Check local storage and try again.')
            return
        finish();restore()
    def try_delete(ident,retries):
        # Closing History cancels pending retries. Never re-read the selection
        # to decide which conversation the user confirmed.
        if not win.winfo_exists():return
        active=ident==memory.chat
        try:memory.delete(ident,timeout=0)
        except sqlite3.Error as error:
            locked=(getattr(error,'sqlite_errorcode',0) & 0xff) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED)
            if locked and retries:
                line.config(text='History is busy. Retrying deletion…')
                app.after(100,try_delete,ident,retries-1)
                return
            reason='History is busy.' if locked else 'Check local storage.'
            line.config(text=f'Conversation not deleted. {reason} Please try again.')
            for widget in (items,remove,resume):widget.config(state='normal')
            return
        items.config(state='normal')
        if active:restore([])
        refresh('Conversation deleted.')
    def delete():
        ident=chosen()
        if ident and messagebox.askyesno('Delete conversation?', 'Permanently delete this conversation from Type T’s local history?',parent=win,default='no'):
            for widget in (items,remove,resume):widget.config(state='disabled')
            try_delete(ident,10)
    rows=[]
    remove=button(bottom,'Delete chat',delete);remove.pack(side='left')
    resume=button(bottom,'Resume chat',choose,True);resume.pack(side='right')
    button(bottom,'Close',finish).pack(side='right',padx=8)
    items.bind('<<ListboxSelect>>',render);items.bind('<Double-Button-1>',choose)
    refresh()

def skipped_status(label,decision):
    if decision=='hold':return label+' skipped · Send again when your condition is met.'
    if decision=='deny':return label+' skipped as requested.'
    if decision=='clarify':return label+' skipped · Please clarify what you want me to do.'
    return label+' skipped · Please give a direct instruction.'

def submit(direct_image=None,requested_route=None,*,screen_question=None,on_screen_success=None,
           screen_allowed=None,submitted_target=None,auto_sent=False):
    global astra_next,idle_context,astra_preflight
    if busy or closing.is_set():return
    # Snapshot before any potentially slow history access or model routing.
    # Keep this out of data, including chat history and telemetry.
    if (submitted_target is None and direct_image is None and not requested_route and shot is None and
            prefs.permissions.get('click') in ('Ask first','Automatic') and action_policy.direct_click(field.get())):
        return action_ui.pin_click(globals(),lambda target:submit(submitted_target=target,auto_sent=auto_sent))
    ident=None
    if memory:
        previous=memory.chat
        try:ident=memory.ensure_chat()
        except sqlite3.Error:
            update('Could not read history. Check local storage.');return
        if previous!=ident:
            # Clear all context from the deleted chat, including its last reply.
            draft=field.get()
            attached=shot is not None or direct_image is not None
            restore()
            field.insert(0,draft)
            if attached or requested_route:
                update('Previous chat deleted · New chat started. Review your request.');return
    restart_idle()
    submitted=field.get()
    request_text=submitted if screen_question is None else screen_question
    text=request_text.strip()
    route=None
    manual_shortcut=False
    plan=requested_route
    if plan is not None:
        if not isinstance(plan,action_policy.RoutePlan):
            update('Missing route interpretation · Nothing sent');return
        route,text=plan.name,plan.resolved
        manual_shortcut=plan.manual
    elif direct_image is None:
        try:shortcut=actions.shortcut(text)
        except ValueError:
            update('Invalid shortcut · See Settings → Permissions');return
        if shortcut:
            kind,arg=shortcut
            if kind not in actions.ROUTES:
                try:action_ui.dispatch(globals(),shortcut,confirm=auto_sent,submitted_target=submitted_target)
                except (OSError,tk.TclError,ValueError):update('Desktop command failed. Check the target and try again.')
                return
            route=kind
            manual_shortcut=not auto_sent
            text=arg
    if len(text)>action_policy.MESSAGE_LIMIT:
        update(f'Please shorten your message to {action_policy.MESSAGE_LIMIT} characters. Nothing sent.');return
    # A pending default cannot change the backend of an explicit request.
    if route is None and astra_next:route='astra'
    web=route=='web'
    use_astra=route=='astra'
    if web:
        if astra_next:cancel_astra()
        if prefs.web_mode=='Blocked':
            update('Web search blocked · Settings → Permissions');return
        if not text:
            update('Include a question or a topic with your search.');return
        if shot is not None or direct_image is not None:
            update('Remove the preview first · Web search uses text only.');return
    if (use_astra or web) and astra_pending:
        status.config(text=pending_label+' is already working. Regular chat is available.');return
    if use_astra and not text:
        astra_next=True
        if screen_question is None:field.delete(0,'end')
        route_info.set('Astra next  ·  Click to cancel')
        status.config(text='Ask your next question, then review it for Astra.')
        return
    background_turn=web or use_astra
    task_label='Codex Web' if web else 'Astra'
    if not text and (shot is not None or live is not None):text='What do you see on my screen?'
    if not text:return
    screen_keys=action_policy.required_settings('look')
    screen_mode=action_policy.configured(screen_keys,prefs.permissions)
    if shot is not None and screen_mode is action_policy.Decision.BLOCK:
        update('Screen upload blocked · Save locally with Ctrl+Shift+S');return
    # Resolve the final operation first. Neither the model's evidence nor
    # "Astra next" can grant permission for a future, unknown question.
    epoch=chat_epoch
    search_mode=prefs.web_mode
    search_ticket=web_generation
    revisions=permission_generation.copy()
    def unchanged(keys):
        # A proposal cannot inherit a new permission. Only the capabilities
        # used by this operation can invalidate it, including on re-enable.
        return all(permission_generation[k]==revisions[k] for k in keys)
    pending_preview=shot
    pending_live=live
    armed=astra_next
    # The model never receives an image or OCR to decide what to do.
    pending_context=shot is not None or live is not None
    check_context=use_astra and not web and direct_image is None and pending_context
    def web_allowed():
        return (not closing.is_set() and chat_epoch==epoch and search_ticket==web_generation
                and prefs.web_mode==search_mode and search_mode!='Blocked')
    # Bind every transfer (including resolved web topics) to its original
    # store and ID. Never follow the active selection or create a replacement.
    store=memory
    def chat_available():
        if store is None:return True  # In-memory conversation only.
        try:store.require_chat(ident,timeout=0)
        except MissingChat as exc:
            raise routing.RequestCancelled('Chat deleted · Request cancelled') from exc
        except sqlite3.Error as exc:
            raise routing.RequestCancelled('Could not verify chat · Request cancelled') from exc
        return True
    if background_turn and plan is None and direct_image is None:
        # Natural-language routes already have a model decision. A shortcut or
        # armed Astra question needs one text-only decision before dispatch.
        token=begin_foreground('Interpreting '+task_label+' request…')
        if use_astra:
            astra_next=False
            astra_preflight=token
            route_info.set('Astra  ·  Checking request  ·  Click to cancel')
        fast_mode=fast.get()
        def current():
            return (not closing.is_set() and not token.is_set() and token is foreground_cancel
                    and epoch==chat_epoch and (not web or web_allowed())
                    and (not check_context or unchanged(screen_keys)))
        grant=action_policy.RequestGrant(current,chat_available=chat_available)
        def interpret_shortcut():
            routing.check_permission(grant,sending=True)
            if web and search_mode==action_policy.MEMORY_WEB:
                context=store.context(text,ident) if store is not None else dict(history=history[-6:])
                result=routing.plan_search(engine.cli,text,context,fast_mode,grant=grant)
                decision=result['decision']
                if action_policy.model_decision(decision) is action_policy.Decision.BLOCK:
                    return action_policy.RoutePlan(route,text,text,decision)
                query=result['query']
                if not isinstance(query,str) or not query.strip() or not query.isprintable():return None
                query=query.strip()
                return action_policy.RoutePlan(route,query,query,decision)
            result=routing.classify_shortcut(engine.cli,route,text,fast_mode,grant=grant)
            decision=result['decision']
            if action_policy.model_decision(decision) is action_policy.Decision.BLOCK:
                return action_policy.RoutePlan(route,text,text,decision)
            reference=result['reference']
            resolved=text
            if reference is not None:
                routing.check_permission(grant,sending=True)
                recent=store.turns(ident,1) if store is not None else history[-1:]
                if not recent:return None
                previous=recent[-1]['user']
                topic=routing.resolve_reference(engine.cli,text,previous,fast_mode,grant=grant)
                resolved=web_lookup.standalone(text,previous,dict(reference,topic=topic))
                if not resolved:return None
            return action_policy.RoutePlan(route,text,resolved,decision,manual_shortcut and reference is None)
        def classified(result):
            if token is not foreground_cancel:return
            if (not current() or field.get()!=submitted or shot is not pending_preview
                    or live is not pending_live or astra_pending):
                update(('Web search' if web else 'Astra')+' cancelled · Request changed');return
            if result is None:
                update('What should I look up? Include the name in your search.');return
            update('Preparing '+task_label+'…')
            submit(requested_route=result,auto_sent=auto_sent)
        worker(interpret_shortcut,classified,'Could not interpret the request. Nothing dispatched.')
        return
    if background_turn:
        destination=route
        decision=action_policy.route_payload(destination,request_text,plan.proposed if plan else text,text,
                                             search_mode,decision=plan.decision if plan else 'confirm',
                                             manual_shortcut=manual_shortcut)
        if decision is action_policy.Decision.BLOCK:
            if armed:cancel_astra()
            update(skipped_status(task_label,plan.decision if plan else None));return
        if decision is action_policy.Decision.ASK:
            owner=pet.chat if globals().get('pet') and pet.active else app
            shown=text if text.isprintable() else repr(text)
            prompt=('Send this entire query to Codex web search?' if web else
                    'Send this question, recent chat and relevant memories to Astra via Codex? '
                    'The chat model will receive the findings for spoken delivery.')
            review=begin_foreground('Review the question for '+task_label)
            consent=action_ui.confirm_transfer(globals(),'Type T · '+task_label,prompt+'\n\n'+shown,owner)
            if closing.is_set() or epoch!=chat_epoch or review is not foreground_cancel:return
            if not consent or review.is_set():
                if armed:cancel_astra()
                update('Web search cancelled · No query sent to Codex Web' if web else
                       'Astra cancelled · No question sent to Astra');return
            if (field.get()!=submitted or shot is not pending_preview or live is not pending_live
                    or astra_next!=armed or astra_pending
                    or ((check_context or direct_image is not None) and not unchanged(screen_keys))
                    or (web and not web_allowed())):
                update(task_label+' cancelled · Request changed');return
            update('Preparing '+task_label+'…')
    started=time.monotonic()
    stop()
    image=direct_image
    try:
        if memory:context=memory.context(text,ident,include_history=not web)
        else:context={} if web else dict(history=history[-6:])
    except MissingChat:
        update('Chat deleted · Nothing sent. Review your request and try again.');return
    except sqlite3.Error:
        update('Could not read history. Check local storage.');return
    data=dict(text=text,astra=use_astra,web=web,local_screen=None,fast=fast.get(),**context)
    cancel=None
    if check_context:
        astra_next=False
        astra_preflight=cancel=begin_foreground('Checking screen sharing…')
        route_info.set('Astra  ·  Checking screen  ·  Click to cancel')
    elif not background_turn:
        cancel=begin_foreground('Looking at your screenshot…' if image else 'Thinking…')
    def request_allowed():
        return (not closing.is_set() and (cancel is None or not cancel.is_set())
                and (background_turn or (epoch==chat_epoch and cancel is foreground_cancel)))
    request_grant=action_policy.RequestGrant(web_allowed if web else request_allowed,chat_available=chat_available)
    data['_request_allowed']=request_grant
    if image is not None:
        if not isinstance(screen_allowed,action_policy.ScreenGrant):
            update('Screen request cancelled · Missing approval');return
        screen_allowed=data['_screen_allowed']=request_grant.with_screen(screen_allowed)
    selecting=not background_turn and image is None
    data['commands']=selecting
    data['allow_screen']=selecting
    data['web_mode']=search_mode
    if background_turn:
        data['_route_grant']=action_policy.RouteGrant(destination,text,request_grant)
    if (selecting or check_context) and pending_context:
        data['pending_screen']='attached preview' if shot is not None else 'local vision text available'
    if idle_context and not web and time.monotonic()-idle_context[0]<300:
        data['history']=[*data.get('history',[]),dict(reply=idle_context[1],en=idle_context[2])]
    idle_context=None
    save_failed=False
    heard.config(text='You  ·  '+text[:65]+('…' if len(text)>65 else ''))
    def start_background():
        global astra_next,astra_pending,pending_label,background_worker
        if not request_allowed() or (check_context and cancel is not astra_preflight):
            update(task_label+' cancelled');return
        astra_next=False
        astra_pending=True
        pending_label=task_label
        route_info.set(task_label+'  ·  Working in the background')
        preview(None)
        if screen_question is None:field.delete(0,'end')
        update(task_label+' is working · You can keep chatting')
        background_worker=threading.Thread(target=background,daemon=True)
        background_worker.start()
        acknowledge('web' if web else 'astra')
    if not background_turn and not astra_pending:
        if image is not None:route_info.set(f'Screen image · {image.width} × {image.height}')
        else:route_info.set('')
    def check_result():
        if web and not web_allowed():raise web_lookup.WebCancelled()
        routing.check_permission(screen_allowed or request_grant)
    def accept_reply(a,retry,deadline):
        """Authorize captions, audio, clipboard state and history together."""
        nonlocal save_failed
        check_result()
        if not memory or not isinstance(a,dict):return True
        try:
            if 'audio' in a:
                memory.save(ident,data['text'],a,check=check_result,timeout=0)
            else:
                # Commands and subtitle-only responses have no INSERT to
                # verify that their destination still exists.
                memory.require_chat(ident,timeout=0)
        except MissingChat as exc:
            raise routing.RequestCancelled('Chat deleted · Request cancelled') from exc
        except sqlite3.Error as exc:
            # Never wait on another writer on Tk. Re-enter through the same
            # delivery and authorization gates on every attempt.
            code=getattr(exc,'sqlite_errorcode',0) & 0xff
            if code in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
                # The screen proposal and its eventual answer each get their
                # own retry window, starting with that result's first lock.
                now=time.monotonic()
                if deadline is None:deadline=now+3
                if now<deadline:
                    app.after(60,retry,a,deadline)
                    return False
            # A storage warning is appropriate only when we can still prove
            # that this reply belongs to an existing conversation.
            try:memory.require_chat(ident,timeout=0)
            except sqlite3.Error as unavailable:
                raise routing.RequestCancelled('Could not verify chat · Request cancelled') from unavailable
            save_failed='audio' in a
        return True
    def request_reply(*images):
        # Keep the partial result private until synthesis finishes. An audio
        # failure can still deliver text through the same acceptance gate.
        subtitles=None
        def notify(a):
            nonlocal subtitles
            # Only already validated answer fields survive a speech failure.
            # In particular, partial output can never be a command or audio.
            subtitles=dict(en=a['en'],ja=a['ja'])
            for key in ('route','findings','sources','searches'):
                if key in a:subtitles[key]=a[key]
        try:return engine.reply(data,*images,on_text=notify)
        except (routing.RequestCancelled,routing.UncertainDelivery,web_lookup.WebCancelled):raise
        except Exception:
            if subtitles is None:raise
            return subtitles
    def generate():
        routing.check_permission(screen_allowed or request_grant,sending=True)
        if image is None:a=request_reply()
        else:
            with tempfile.TemporaryDirectory(prefix='TypeT-') as tmp:
                f=Path(tmp)/'screen.png';image.save(f,compress_level=1)
                a=request_reply(f)
        check_result()
        return a
    def handle_intent(a):
        if epoch!=chat_epoch:return
        if field.get()!=submitted or shot is not pending_preview or live is not pending_live:
            update('Command cancelled · Request or permissions changed');return
        preflight=check_context and 'request_screen' in a and not data.get('_screen_allowed')
        if len(a)!=1 or not (data['commands'] or preflight):
            update('Unexpected command skipped.');return
        if 'command' in a:
            try:
                operation,decision=actions.interpret(a['command'],text,web_mode=search_mode)
                kind,arg=operation
                if decision is action_policy.Decision.BLOCK:
                    if kind=='web' and search_mode=='Blocked':
                        update('Web search blocked · Settings → Permissions')
                    else:
                        label='Request' if kind in actions.ROUTES else 'Command'
                        update(skipped_status(label,a['command']['decision']))
                    return
                if kind in actions.ROUTES:
                    if kind=='astra' and pending_context and not unchanged(screen_keys):
                        update('Astra cancelled · Screen permissions changed');return
                    # An older model proposal cannot inherit a newly enabled web grant.
                    if kind=='web' and not web_allowed():
                        update('Web search cancelled · Check Settings → Permissions');return
                    resolved=arg
                    reference=a['command']['reference']
                    if reference is not None:
                        previous=next((row['user'] for row in reversed(data.get('history',[])) if 'user' in row),None)
                        resolved=web_lookup.standalone(arg,previous,reference)
                        if not resolved:
                            update('What should I look up? Include the name in your search.');return
                    update('Routing your question…')
                    submit(requested_route=action_policy.RoutePlan(kind,arg,resolved,a['command']['decision']))
                else:
                    if not unchanged(action_policy.required_settings(kind)):
                        update('Command cancelled · Permissions changed');return
                    action_ui.dispatch(globals(),operation,confirm=decision is not action_policy.Decision.ALLOW,
                                       submitted_target=submitted_target)
            except (ValueError,TypeError,tk.TclError,OSError):
                update('Unsupported command · Please clarify the action and target.')
            return
        try:
            mode=routing.screen_processing(a['request_screen'])
            sharing=action_policy.model_decision(a['request_screen']['decision'])
        except ValueError:
            update('May I send screen data to GPT? Please clarify. Nothing shared.');return
        if sharing is action_policy.Decision.BLOCK:
            update(actions.SCREEN_SKIPPED);return
        if mode=='local_only':
            update(actions.SCREEN_SKIPPED)
            if pending_live is not None and pending_preview is None:read_scene()
            return
        if mode=='not_needed' and check_context and pending_preview is None:
            start_background();return
        if mode not in ('cloud','cloud_text') or (mode=='cloud_text' and (pending_preview is not None or pending_live is None)):
            update('May I send screen data to GPT? Please clarify. Nothing shared.');return
        if not unchanged(screen_keys):
            update('Screen request cancelled · Permissions changed');return
        if screen_mode is action_policy.Decision.BLOCK:
            update('Screen upload blocked · Settings → Permissions');return
        if pending_preview is None and mode=='cloud':
            if check_context:
                update('Attach a preview to share an image with Astra.');return
            try:action_ui.dispatch(globals(),('look',text),confirm=sharing is action_policy.Decision.ASK)
            except (OSError,tk.TclError,ValueError):update('Screen capture unavailable.')
            return
        generation=action_ui.generation(globals(),screen_keys)
        ask=action_policy.Decision.ASK in (sharing,screen_mode)
        def active():
            return (request_allowed() and action_ui.authorized(globals(),generation,screen_keys,ask)
                    and (pending_preview is not None or live is pending_live))
        current_scene=None
        if pending_preview is None:
            refresh_scene(pending_live)
            if not scene:
                update('Still reading locally. Press Send when the view is ready.');return
            approved_text,captured_at=scene
            approved_mark=latest[2] if latest else None
            def current_scene():
                # Re-reading identical text does not grant extra time. A
                # resolution reset invalidates observations from before it.
                frame=latest
                current=scene
                return (current is not None and current[0]==approved_text
                        and current[1]>=captured_at>=pending_live.since
                        and time.monotonic()-captured_at<=SCENE_TTL
                        and (approved_mark is None or (frame is not None and not changed(approved_mark,frame[2]))))
        approved=action_policy.ScreenGrant(active,current_scene)
        verify_after=None
        if ask:
            owner=pet.chat if globals().get('pet') and pet.active else app
            detail='attached preview' if pending_preview is not None else 'current screen description and OCR text'
            consent=action_ui.confirm_transfer(globals(),'Type T · Screen sharing',f'Share the {detail} with GPT?',owner)
            if pending_preview is None:verify_after=pending_live.capture_after
            if epoch!=chat_epoch:return
            if not consent:
                update('Cancelled · No screen data sent');return
        def send_approved():
            nonlocal image,screen_allowed
            if epoch!=chat_epoch or closing.is_set():return
            if verify_after is not None and approved() and (latest is None or latest[1]<=verify_after):
                # Wait asynchronously for the first frame captured after
                # dismissal. Never extend the original observation's lifetime.
                if time.monotonic()-verify_after<2:
                    app.after(40,send_approved);return
                update('Screen check timed out · No screen data sent');return
            if pending_preview is None and live is pending_live and current_scene():
                refresh_scene(pending_live)
            if not approved() or field.get()!=submitted or shot is not pending_preview:
                update('Screen request cancelled · Check the view and permissions before sending again.');return
            if pending_preview is not None:
                image=pending_preview
                route_info.set(f'Screen image · {image.width} × {image.height}')
            else:
                data['local_screen']=approved_text
                route_info.set('Local vision · Text summary only')
            screen_allowed=data['_screen_allowed']=request_grant.with_screen(approved)
            data['commands']=data['allow_screen']=False
            if check_context:
                start_background();return
            update('Reading screen context…',True)
            worker(generate,done,'Screen request failed.')
        send_approved()
    def done(a,deadline=None):
        if epoch!=chat_epoch or cancel is not foreground_cancel:return
        try:
            if not accept_reply(a,done,deadline):return
        except routing.RequestCancelled as exc:
            update(str(exc));return
        if 'command' in a or 'request_screen' in a:
            handle_intent(a);return
        present(a)
    def present(a):
        global audio,speech_track,phrase_captions,last_reply
        # Publish text and replay state together, even when synthesis failed.
        audio=a.get('audio')
        speech_track=a.get('speech_track')
        phrase_captions=a.get('captions',[])
        last_reply=a['en']
        caption(a)
        if audio is None:
            # start_background freed the entry for the next question. Only
            # restore the original draft if that space is still available.
            if (background_turn and epoch==chat_epoch and screen_question is None
                    and not field.get() and shot is None):
                field.insert(0,submitted)
            voice_label.config(text='Subtitles only')
            update('Subtitles only · Speech unavailable.');return
        if not memory:
            history.append(dict(user=data['text'],reply=a['ja'],en=a['en']));del history[:-6]
        voice_label.config(text='Auto voice  ·  '+('Mixed' if len(phrase_captions)>1 else a.get('delivery','calm').capitalize()))
        if on_screen_success:on_screen_success()
        if not background_turn:
            preview(None)
            if screen_question is None:field.delete(0,'end')
        else:
            replay.config(state='normal')
        play()
        if replay['text']=='Stop':
            mode=a.get('route','Luna')
            status.config(text=f'{mode}  ·  Voice ready in {time.monotonic()-started:.1f}s')
        if save_failed or not memory:
            messagebox.showwarning('Type T memory','This reply could not be saved. Check local storage.')
    def arrive(a,deadline=None):
        global astra_pending,astra_notes
        selected=epoch==chat_epoch and (not memory or memory.chat==ident)
        # Text-only Astra can finish in its original saved chat. Web and
        # screen grants belong exclusively to the active conversation.
        if not selected and (not memory or web or screen_allowed is not None):
            astra_pending=False
            return
        # A ttk popdown owns a Tcl grab without a corresponding Python widget.
        if selected and (busy or stream is not None or speech is not None or app.tk.call('grab','current',app)):
            app.after(250,arrive,a,deadline);return
        try:
            if not isinstance(a,routing.UncertainDelivery) and not accept_reply(a,arrive,deadline):return
        except (routing.RequestCancelled,web_lookup.WebCancelled) as error:a=error
        astra_pending=False
        if not selected:return
        if isinstance(a,(routing.RequestCancelled,web_lookup.WebCancelled)):
            route_info.set(task_label+' · Cancelled')
            status.config(text=str(a));return
        if isinstance(a,routing.UncertainDelivery):
            route_info.set(task_label+' · Delivery uncertain')
            status.config(text=str(a));return
        if a is None:
            route_info.set(task_label+'  ·  Request failed')
            status.config(text='No verified web results · No API fallback' if web else 'Astra failed. Check Codex sign-in and connectivity.');return
        astra_notes=a.get('findings','')
        web_sources[:]=a.get('sources',[])
        if web:
            route_info.set(f'Codex Web · Sources ({len(web_sources)})')
            footer.config(text='/web  ·  '+mic_hint+'  ·  VOICEVOX:ナースロボ＿タイプＴ',cursor='')
        else:
            route_info.set(a.get('route','Astra')+'  ·  View notes')
            footer.config(text='Astra notes  ·  '+mic_hint+'  ·  VOICEVOX:ナースロボ＿タイプＴ',cursor='hand2')
        heard.config(text=task_label+'  ·  '+text[:65])
        present(a)
        if globals().get('pet') and pet.active:
            pet.opened=True;pet.show_chat()
    def background():
        try:a=generate()
        except (routing.UncertainDelivery,routing.RequestCancelled,web_lookup.WebCancelled) as error:
            events.put((arrive,error))
            return
        except Exception:a=None
        events.put((arrive,a))
    if check_context:
        def check_sharing():
            prompt=json.dumps(dict(current=request_text,pending_screen=data['pending_screen']),ensure_ascii=False)
            decision,_=routing.deliver(engine.cli,prompt,None,data['fast'],allow_screen=True,context_check=True,grant=request_grant)
            return dict(request_screen=decision)
        worker(check_sharing,done,'Screen request failed.')
    elif background_turn:start_background()
    else:worker(generate,done,'Reply failed. Check your connection and sign-in.')
def replace_acronym(event=None):
    if busy or not status['text'].startswith('Did you mean VSR'):return
    corrected=engine.VSR_VARIANT.sub('VSR',field.get(),count=1)
    field.delete(0,'end');field.insert(0,corrected)
    status.config(text='Review your message and press Send.')
    if globals().get('pet') and pet.active:pet.focus()
    else:field.focus_set()
status.bind('<Button-1>',replace_acronym)

last_recognizer=''
recognition_cancel=None
def release_input():
    global stream
    device,stream=stream,None
    if device is None:return True
    ok=True
    try:device.stop()
    except Exception:ok=False
    try:device.close()
    except Exception:ok=False
    return ok

recording_auto_send=False
def record(cancel=False):
    global recording_auto_send
    global stream,timer,chunks,rate,recognition_cancel
    restart_idle()
    if busy and stream is None:return
    if stream is not None:
        app.after_cancel(timer)
        released=release_input()
        mic.config(text='●  Dictate' if shot is not None else '●  Talk')
        if not released:
            chunks.clear();update('Microphone disconnected · Recording discarded. Try again.');return
        if cancel:
            chunks.clear();update('Recording cancelled · Nothing sent');return
        update('Transcribing · GPT-Transcribe' if prefs.cloud_voice else f'Transcribing locally · {engine.speech_name}',True)
        recording_prefs=prefs
        may_send=recording_prefs.auto_send
        consent=cloud_generation
        def cloud_allowed():
            return (not closing.is_set() and consent==cloud_generation and prefs.cloud_voice and
                    (not recording_prefs.cloud_vocabulary or prefs.cloud_vocabulary))
        recognition_cancel=token=foreground_cancel
        def decode():
            buf=io.BytesIO()
            with wave.open(buf,'wb') as w:
                w.setparams((1,2,rate,0,'NONE',''));w.writeframes(b''.join(chunks))
            buf.seek(0)
            chunks.clear()
            return engine.recognize(buf,recording_prefs,cloud_allowed,token)
        def listen():
            try:return decode()
            except engine.LocalDecoderBusy as exc:return exc
            except Exception as exc:return type(exc).__name__
        def ready(result):
            global last_recognizer,recognition_cancel
            if recognition_cancel is not token:return
            recognition_cancel=None
            if token.is_set() or result is None:
                update('Transcription cancelled · No message sent');return
            if isinstance(result,engine.LocalDecoderBusy):
                update('Local transcription still busy · Try again shortly.');return
            if isinstance(result,str):
                update('Could not understand the recording. ('+result+')');return
            t,last_recognizer=result
            mic.config(text='●  Talk' if shot is None else '●  Dictate')
            if not t:update('No speech detected. Try again.');return
            update(last_recognizer+(' · Review and Send + screen' if shot is not None else ' · Review and Send'))
            field.delete(0,'end');field.insert(0,t)
            if prefs.review_acronyms and engine.VSR_VARIANT.search(t):
                status.config(text='Did you mean VSR? Click here to replace or Send to keep.')
                return
            if recording_auto_send and may_send and shot is None and prefs.auto_send:submit(auto_sent=True)
        worker(listen,ready,'Could not understand the recording.');return

    if field.get().strip():
        status.config(text='Send or clear your draft before talking.');return
    stop();chunks=[]
    try:
        rate=int(sd.query_devices(kind='input')['default_samplerate'])
        detector=mic_control.Endpoint(rate,prefs.pause if prefs.auto_stop else 65000)
        stream=sd.RawInputStream(samplerate=rate,channels=1,dtype='int16',callback=lambda d,*args,batch=chunks:batch.append(bytes(d)))
        stream.start()
    except Exception:
        release_input()
        update('Check your microphone permission or type below.');return
    begin_foreground(f'Listening…  ·  Speak now  ·  {prefs.maximum} s max')
    recording_auto_send=shot is None and prefs.auto_send
    mic.config(text='Finish + send' if recording_auto_send else 'Finish',state='normal')
    origin=stream
    start=time.monotonic()
    cursor=0
    def monitor():
        nonlocal cursor
        global timer
        if stream is not origin:return
        batch=chunks[cursor:]
        cursor+=len(batch)
        try:
            finished=detector.feed(b''.join(batch)) if batch else False
        except Exception:
            record(cancel=True);update('Speech detection failed · Nothing sent');return
        elapsed=time.monotonic()-start
        if (prefs.auto_stop and finished) or elapsed>=prefs.maximum or (elapsed>=10 and not detector.started):
            record(cancel=not detector.started)
            if not detector.started:update('No speech detected · Nothing sent')
            return
        if detector.started:
            action='Pause' if prefs.auto_stop else 'Press Finish'
            status.config(text='Finishing…' if prefs.auto_stop and detector.quiet>=10 else
                          f'Hearing you  ·  {action} to '+('send' if recording_auto_send and prefs.auto_send else 'review'))
        timer=app.after(50,monitor)
    timer=app.after(50,monitor)

def toggle_mic(event=None):
    if app.grab_current() or (busy and stream is None):return 'break'
    if globals().get('pet') and pet.active:
        pet.opened=True;pet.show_chat()
    elif app.state()=='iconic':app.deiconify()
    record()
    return 'break'

def escape(event=None):
    if not cancel_pending():end_live()
    return 'break'
def close():
    global idle_ticket
    closing.set()
    if globals().get("engine") is not None:engine.speech_generation.set()
    idle_ticket+=1
    if recognition_cancel is not None:engine.cancel_transcription(recognition_cancel)
    duck.close()
    hotkey.close()
    end_live()
    release_input()
    if 'sd' in globals():
        try:sd.stop()
        except Exception:pass
    # Only one background request can be in flight. Let its worker finish
    # logging returned usage, without waiting indefinitely for a provider.
    if background_worker is not None:
        background_worker.join(timeout=3)
        if background_worker.is_alive():spending.mark_unresolved()
    app.destroy()
def send_key(event):
    if not busy and field.get().strip():submit()
    return 'break'
def focus_type(event):
    if not busy:
        field.focus_set()
        field.icursor('end')
    return 'break'
for key in ('<Return>','<KP_Enter>'):
    field.bind(key,send_key)
app.bind('<Control-Return>',send_key)
app.bind('<Control-KP_Enter>',send_key)
app.bind('<Control-l>',focus_type)
app.bind('<Control-Shift-S>',save_screen)
app.bind('<Escape>',escape)
def mic_pressed():
    def deliver_press(binding):
        if binding is hotkey and binding.active:toggle_mic()
    binding=globals().get('hotkey')
    if binding is not None:events.put((deliver_press,binding))
settings_warnings=[]
prefs=mic_settings.load(settings_warnings.append)
idle_timer=None
idle_ticket=0
idle_context=None
idle_recent=[]
idle_topics=[]
def restart_idle(event=None):
    global idle_timer,idle_ticket
    idle_ticket+=1
    if idle_timer is not None:app.after_cancel(idle_timer)
    idle_timer=None
    if prefs.idle_mode!='Off':
        delay=random.randint(prefs.idle_min*60000,prefs.idle_max*60000)
        idle_timer=app.after(delay,idle_due)

def can_chat():
    if (busy or speech is not None or stream is not None or astra_pending or astra_next
        or shot is not None or field.get().strip() or app.grab_current() or not ctypes.windll.user32.GetForegroundWindow()):
        return False
    if globals().get('pet') and pet.active:
        return pet.opened and pet.chat.winfo_ismapped() and not pet.dragging
    return app.state()=='normal'

def idle_due():
    global idle_timer
    idle_timer=None
    if prefs.idle_mode=='Off':return
    if not can_chat():restart_idle();return
    ticket=idle_ticket
    def deliver_idle(answer):
        global idle_context
        if ticket!=idle_ticket:return
        restart_idle()
        if not can_chat():return
        if not answer and 'idle' in acknowledgments:answer=acknowledgments['idle'].next()
        if not answer:return
        idle_recent.append(answer['en']);del idle_recent[:-5]
        idle_context=(time.monotonic(),answer['ja'],answer['en'])
        play(answer)
    if prefs.idle_mode=='Local only':
        deliver_idle(None);return
    if not idle_topics:
        idle_topics.extend(['a tiny win','a curious thought about robots','favorite game sounds',
            'a light question about creativity','an imaginary superpower','a quiet moment',
            'something funny about debugging','a favorite snack','an idea for a game',
            'a small kindness','a playful hypothetical','a restful break'])
        random.shuffle(idle_topics)
    topic=idle_topics.pop()
    recent=idle_recent.copy()
    def generate_idle():
        try:answer=engine.idle_line(topic,recent,grant=lambda:not closing.is_set() and ticket==idle_ticket)
        except Exception:answer=None
        events.put((deliver_idle,answer))
    threading.Thread(target=generate_idle,daemon=True).start()

app.bind_all('<KeyPress>',restart_idle,add='+')
app.bind_all('<ButtonPress>',restart_idle,add='+')
restart_idle()
hotkey=prefs.register(mic_pressed)
mic_hint=prefs.hint(hotkey)
def invalidate_requests(new,keys):
    global cloud_generation,web_generation
    if prefs.web_mode!=new.web_mode:web_generation+=1
    for key in keys:
        if prefs.permissions.get(key)!=new.permissions.get(key):permission_generation[key]+=1
    if (prefs.cloud_voice,prefs.cloud_vocabulary,prefs.vocabulary)!=(new.cloud_voice,new.cloud_vocabulary,new.vocabulary):
        cloud_generation+=1
        engine.cancel_cloud_transcription()

model_loading=None
def save_preferences(new,prepared=None):
    global recording_auto_send
    # A new recording is the only way to grant auto-send again. Revoke
    # immediately, even if another setting needs a worker or a commit lock.
    if not new.auto_send:recording_auto_send=False
    keys={k for k in actions.output_commits if prefs.permissions.get(k)!=new.permissions.get(k)}
    def revoke_pending():
        # Do not wait for an unrelated native or disk operation to cancel uploads.
        invalidate_requests(new,permission_generation.keys()-actions.output_commits.keys())
    # A queued settings snapshot may change the baseline before this one runs.
    if output_changes:keys.update(actions.output_pending)
    change_outputs(keys,lambda:apply_preferences(new,prepared),revoke_pending)
def apply_preferences(new,prepared=None):
    global prefs,hotkey,mic_hint,latest,scene,model_loading
    if prepared is not None:
        ticket,model=prepared
        if ticket.is_set() or closing.is_set():return
    if prepared is None and new.speech_model!=prefs.speech_model and new.speech_model!=engine.speech_name:
        # Retire requests before starting a potentially slow model load.
        invalidate_requests(new,permission_generation)
        ticket=engine.reserve_speech()
        if not busy or (model_loading is not None and foreground_cancel is None):
            model_loading=ticket
            update('Loading '+new.speech_model+'…',True)
        def prepare():
            try:return engine.prepare_speech(new.speech_model,ticket=ticket)
            except Exception:return None
        def ready(model):
            global model_loading
            if ticket.is_set() or closing.is_set():return
            if model is not None:
                try:save_preferences(new,(ticket,model));return
                except (OSError,ValueError) as exc:message='Settings not saved · '+str(exc)
            else:message='Settings not saved · Model unavailable · Still using '+str(engine.speech_name)
            if prefs.cloud_voice and not new.cloud_voice:
                message+=' · Cloud Voice is still enabled.'
            owned=model_loading is ticket
            if owned:model_loading=None
            if owned and foreground_cancel is None:update(message)
            else:
                owner=pet.chat if globals().get('pet') and pet.active else app
                messagebox.showwarning('Type T · Settings',message,parent=owner)
        worker(prepare,ready)
        return
    hotkey=mic_settings.apply(hotkey,new,mic_pressed)
    if prepared is None:engine.reserve_speech()
    else:engine.select_speech(new.speech_model,model,ticket=ticket)
    if new.background_volume!=prefs.background_volume and speech is not None:
        duck.stop()
        duck.start(new.background_volume,max(0,speech.duration+speech.started-time.perf_counter()))
    rescale=new.live_scale!=prefs.live_scale or new.enlarge_text!=prefs.enlarge_text
    invalidate_requests(new,permission_generation)
    prefs=new
    restart_idle()
    if live is not None and rescale:
        live.since=time.monotonic()
        latest=scene=live.visual=live.words=None
        mini.place_forget()
        liveinfo.config(text='Reading at new resolution…')
    mic_hint=prefs.hint(hotkey)
    footer.config(text=mic_hint+'  ·  '+('Astra notes' if astra_notes else '/astra')+'  ·  VOICEVOX:ナースロボ＿タイプＴ')
    # A concurrent permission change must not unlock a pending utterance or action.
    if not busy or (model_loading is not None and foreground_cancel is None):update('Ready  ·  Settings saved')
    model_loading=None
    if globals().get('pet'):pet.last=None
app.protocol('WM_DELETE_WINDOW',close)
update('Loading local speech models…',True)
app.update_idletasks()
app.geometry(f'+{app.winfo_screenwidth()-app.winfo_reqwidth()-40}+30')
poll()
worker(load,loaded,'Speech startup failed. Restart Type T.')
if __name__=='__main__' and '--window' not in sys.argv:
    from pet_view import Pet
    pet=Pet(globals())
    button(top,'Pet mode',pet.show,True).pack(side='left',padx=5)
    app.protocol('WM_DELETE_WINDOW',close)
    pet.show()
app.mainloop()
