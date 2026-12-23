"""Local command interface shared by pet, full window and microphone."""
import time,threading
from contextlib import contextmanager
import tkinter as tk
import isolated
from tkinter import messagebox,simpledialog
import actions,action_policy
from local_vision import capture_size

CAPTURE_SECONDS=8
RESTORE_RETRIES=16
CLICK_SECONDS=5
_uia_slot=threading.Lock()

def generation(g,required):
    return g['chat_epoch'],tuple(g['permission_generation'][key] for key in required)

def authorized(g,epoch,required,confirmed):
    mode=action_policy.configured(required,g['prefs'].permissions)
    return (not g['closing'].is_set() and generation(g,required)==epoch
            and (mode is action_policy.Decision.ALLOW or (confirmed and mode is action_policy.Decision.ASK)))

@contextmanager
def pause_capture(g):
    """Pause Local Vision across nested Tk transitions and discard in-flight frames."""
    token=g.get('live')
    if token is None:
        yield
        return
    already_paused=getattr(token,'capture_after',0)==float('inf')
    token.capture_after=float('inf')
    try:
        yield
    except Exception:
        # A failed transition may leave an unprotected window visible.
        if token is g.get('live'):g['end_live']('Stopped vision to protect the chat.')
        raise
    finally:
        if not already_paused and token is g.get('live'):token.capture_after=time.monotonic()

def confirm_transfer(g,title,prompt,owner):
    """Keep transfer confirmations out of Local Vision, even on errors."""
    with pause_capture(g):
        try:return messagebox.askyesno(title,prompt,parent=owner,default='no')
        except tk.TclError:return False

def _grab_image(deadline,allowed):
    return isolated.run('capture',[],deadline,allowed,allowed)

def _recover_opacity(window,alpha):
    """Last resort on Windows when Tk keeps rejecting a restore."""
    import ctypes as ct
    from ctypes import wintypes as w
    restored=False
    try:
        if not window.winfo_exists():return True
        # Keep the pet's transparent color key, and change only its alpha.
        hwnd=w.HWND(actions.user.GetAncestor(window.winfo_id(),2))
        color,opacity,flags=w.DWORD(),ct.c_ubyte(),w.DWORD()
        if actions.user.GetLayeredWindowAttributes(hwnd,ct.byref(color),ct.byref(opacity),ct.byref(flags)):
            restored=bool(actions.user.SetLayeredWindowAttributes(hwnd,color,round(255*float(alpha)),flags.value|2))
    except (tk.TclError,OSError):pass
    # Synchronize Tk's cached opacity too, if the window manager accepts it.
    try:window.tk.call('wm','attributes',window._w,'-alpha',alpha)
    except tk.TclError:return restored
    return True

def capture_hidden(g,windows,scale,ready,delay=250,allowed=lambda:True):
    """Hide and restore windows on Tk. Only the worker touches screenshot pixels."""
    # All slot transitions happen on Tk. A capture owns its slot until
    # the worker has returned AND all surviving windows are restored.
    if g.get('_capture_pending'):
        owns=g.get('_capture_epoch')==g['chat_epoch']
        g['update']('Previous capture still running · Try again later.',owns and g['_capture_pending']=='active')
        return
    # Tk deiconify activates windows on Windows. Keep their mapping and Z order
    # intact so switching apps while the worker runs never redirects typing.
    root=g['app']
    chat=g['chat_epoch']
    def toplevels(parent):
        for child in parent.winfo_children():
            if isinstance(child,tk.Toplevel):yield child
            yield from toplevels(child)
    deadline=time.monotonic()+CAPTURE_SECONDS
    running=False
    timer=None
    retries=RESTORE_RETRIES
    changed=threading.Event()
    def can_grab():
        return g['chat_epoch']==chat and not changed.is_set() and allowed()
    def grab():
        try:
            if time.monotonic()>=deadline or not can_grab():return None
            image=_grab_image(deadline,can_grab)
            if time.monotonic()>=deadline or not can_grab():return None
            return image if scale is None else capture_size(image,scale)
        except Exception:
            return None
    def release_slot():
        if visible:return
        g['_capture_pending']='expired' if running else None
        if not running:g.pop('_capture_epoch',None)
    def restore():
        nonlocal retries
        retry=[]
        for window,alpha in visible:
            try:
                if window.winfo_exists():window.attributes('-alpha',alpha)
                if hasattr(window,'_capture_alpha'):del window._capture_alpha
            except tk.TclError:retry.append((window,alpha))
        visible[:]=retry
        if retry:
            if retries:
                retries-=1
                try:
                    root.after(50,retry_restore)
                    return False
                except tk.TclError:pass
            recovered=True
            for window,alpha in retry:
                # Tk can still report zero after a native repair. Never take
                # that temporary value as the next capture's starting opacity.
                window._capture_alpha=alpha
                if not _recover_opacity(window,alpha):recovered=False
            visible.clear()
            release_slot()
            if g['chat_epoch']==chat:
                g['update']('Window recovery needed · Nothing sent. Restart Type T.' if not recovered
                            else 'Window visibility restored · Capture cancelled.')
            return False
        release_slot()
        return True
    def retry_restore():
        if restore() and g['chat_epoch']==chat:
            g['update']('Screen capture cleanup failed · Nothing sent.')
    def complete(image,expired=False):
        nonlocal timer
        if timer is None:return
        pending,timer=timer,None
        g.pop('_cancel_capture',None)
        failed=False
        try:root.after_cancel(pending)
        except tk.TclError:failed=True
        if not restore():return
        # The windows and capture slot are shared. The status, input lock and
        # delivery callback belong exclusively to the initiating conversation.
        if g['chat_epoch']!=chat:return
        if failed:
            g['update']('Screen capture cleanup failed · Nothing sent.')
            return
        if changed.is_set():
            g['update']('Type T window opened during capture · Nothing sent.' if allowed()
                        else 'Screen capture cancelled · Nothing sent.')
            return
        if not allowed():
            g['update']('Command cancelled · Chat or permissions changed')
            return
        if expired or time.monotonic()>=deadline:
            g['update']('Screen capture timed out · Nothing sent.')
            return
        if image is None:
            g['update']('Screen capture unavailable.')
            return
        ready(image)
    def cancel():
        # Map events run on Tk. Restore immediately while the helper reaps.
        changed.set()
        complete(None)
    def finished(image):
        nonlocal running
        running=False
        if timer is None:release_slot()
        else:complete(image)
    def start():
        nonlocal running
        if timer is None:return
        if time.monotonic()>=deadline or not can_grab():
            complete(None);return
        def task():
            g['events'].put((finished,grab()))
        running=True
        try:threading.Thread(target=task,daemon=True).start()
        except RuntimeError:finished(None)
    # Snapshot every mapped window before changing the first opacity. A
    # disappearing auxiliary window or a rejected timer must unlock the UI.
    try:
        candidates=dict.fromkeys([*windows,root,*toplevels(root)])
        visible=[(w,w.attributes('-alpha') or getattr(w,'_capture_alpha',0))
                 for w in candidates if w.winfo_ismapped()]
        timer=root.after(round(CAPTURE_SECONDS*1000),complete,None,True)
    except tk.TclError:
        g['update']('Screen capture unavailable.')
        return
    g['_cancel_capture']=cancel
    g['_capture_epoch']=chat
    g['_capture_pending']='active'
    try:
        for window,_ in visible:window.attributes('-alpha',0)
        root.after(delay,start)
    except tk.TclError:complete(None)

def _uia_call(operation,args,deadline,allowed,begin):
    return isolated.run(operation,args,deadline,allowed,begin)

def pointer_target(root):
    """Local native identity only. Do not send it to the intent model."""
    try:
        point=root.winfo_pointerxy()
        return point,actions.native_window(point)
    except (OSError,tk.TclError):
        return None,None

def pin_click(g,ready):
    """Resolve an explicit click locally before history access or routing."""
    draft=g['field'].get()
    live=g.get('live')
    cancel=g['begin_foreground']('Checking control…')
    def pinned(target):
        if g['field'].get()!=draft or g['shot'] is not None or g.get('live') is not live:
            g['update']('Request changed · Click cancelled');return
        g['update']('Checking desktop command…')
        ready(target)
    _dispatch_click(g,True,pinned,cancel,inspect_only=True)

def _dispatch_click(g,ask,finish,cancel=None,submitted_target=None,*,inspect_only=False):
    root=g['app']
    point,native=pointer_target(root)
    epoch=generation(g,('click',))
    def update(message):
        if g['chat_epoch']==epoch[0]:g['update'](message)
    if not native:
        update('Could not verify the window under the pointer. Click cancelled.');return
    if submitted_target is not None and (point!=submitted_target[0] or native!=submitted_target[1][:4]):
        update('Pointer or window changed · Click cancelled');return
    def valid(confirmed):
        return (cancel is None or not cancel.is_set()) and authorized(g,epoch,('click',),confirmed)
    def bounded(operation,args,done,confirmed=False):
        # A UI Automation provider may block indefinitely. Never wait for it
        # on Tk, or allow a late lookup to authorize a fresh invocation.
        lock=threading.Lock()
        deadline=time.monotonic()+CLICK_SECONDS
        pending=True
        committed=False
        completed=None
        def begin(handoff):
            # A queued grant remains revocable until Tk actually signals the
            # waiting helper. Never return permission for a later worker write.
            decided=threading.Event()
            granted=False
            def grant(_):
                nonlocal committed,granted
                try:
                    with lock:
                        if pending and completed is None and not committed and time.monotonic()<deadline and valid(confirmed):
                            handoff()
                            committed=granted=True
                except (OSError,ValueError,isolated.Cancelled,TimeoutError):pass
                finally:decided.set()
            g['events'].put((grant,None))
            return decided.wait(max(0,deadline-time.monotonic())) and granted
        def settle(_=None):
            nonlocal pending
            with lock:
                if not pending:return
                pending=False
                outcome=completed
            try:root.after_cancel(timer)
            except tk.TclError:pass  # pending is already false if the timer fires later.
            # Retire the request even after a chat switch, but never deliver
            # an old result or timeout into the replacement conversation.
            if g['chat_epoch']!=epoch[0]:return
            # Tk can drain either callback first after a slow frame. Honor an
            # on-time click confirmation but never act on a stale inspection.
            if outcome is None or outcome[0]>=deadline or (operation=='inspect' and time.monotonic()>=deadline):
                if committed:complete(None)
                else:update('Control timed out · Click cancelled')
            else:done(outcome[1])
        def task():
            nonlocal completed
            try:
                # A grant means invocation may have started, not that the
                # helper can outlive a change of chat or permissions.
                try:result=_uia_call(operation,args,deadline,lambda:valid(confirmed or operation=='inspect'),begin)
                except Exception:result=None if committed else False
                with lock:completed=(time.monotonic(),result)
            finally:_uia_slot.release()
            g['events'].put((settle,None))
        # Do not overlap providers during timeout cleanup.
        if not _uia_slot.acquire(blocking=False):
            update('Previous control request still running · Click cancelled')
            return
        timer=None
        try:
            timer=root.after(round(CLICK_SECONDS*1000),settle)
            threading.Thread(target=task,daemon=True).start()
        except (tk.TclError,RuntimeError):
            _uia_slot.release()
            pending=False
            if timer is not None:
                try:root.after_cancel(timer)
                except tk.TclError:pass
            update('Control unavailable · Click cancelled')
    def complete(sent):
        if sent is None:update('Click outcome unknown · Check the target before retrying.')
        elif sent:finish('Click sent')
        else:update('Target changed · Click cancelled')
    def perform(target,confirmed):
        if not valid(confirmed):
            update('Click cancelled');return
        bounded('click',[point,target,confirmed],complete,confirmed)
    def inspected(raw):
        confirm=ask or g['prefs'].permissions.get('click')=='Ask first'
        # Freeze the helper's JSON arrays, including the UIA runtime ID.
        try:
            handle,window,pid,title,(runtime,kind,automation_id,name)=raw
            target=handle,window,pid,title,(tuple(runtime),kind,automation_id,name)
        except (TypeError,ValueError):
            target=None
        if not target or not runtime or not name or not valid(confirm):
            update('Could not verify the control under the pointer. Click cancelled.');return
        if target[:4]!=native or (submitted_target is not None and target!=submitted_target[1]):
            update('Target changed · Click cancelled');return
        if inspect_only:
            finish((point,target));return
        if confirm:
            pet=g.get('pet')
            owner=pet.chat if pet and pet.active else root
            prompt=('Activate this control once?\n\n'
                    f'{target[4][-1][:80]} in {target[3][:80]} at {point}')
            approved=owner.winfo_viewable() and messagebox.askyesno(
                    'Type T · Click at pointer',prompt,parent=owner,default='no')
            if g['chat_epoch']!=epoch[0]:return
            if not approved:
                update('Click cancelled');return
        try:root.after(180,perform,target,confirm)
        except tk.TclError:update('Control unavailable · Click cancelled')
    bounded('inspect',[point],inspected)

def copy_text(text):
    from winrt.windows.applicationmodel.datatransfer import Clipboard,ClipboardContentOptions,DataPackage
    package=DataPackage()
    package.set_text(text)
    # Publish a fully formed package in one operation. Never empty the old
    # clipboard or read its contents to make a backup.
    if not Clipboard.set_content_with_options(package,ClipboardContentOptions()):
        raise OSError('Clipboard unavailable')
    try:Clipboard.flush()
    except OSError:pass  # Already published. Windows may still need the app to stay open.

def dispatch(g,command,*,confirm=False,preserve_draft=False,save_preview=False,submitted_target=None):
    kind,arg=command
    root=g['app']
    pet=g.get('pet')
    floating=pet and pet.active
    owner=pet.chat if floating else root
    field=g['field']
    update=g['update']
    if kind=='unsupported':
        update('App unavailable · See Settings → Permissions → Command examples')
        return
    required=action_policy.required_settings(kind)
    epoch=generation(g,required)
    mode=action_policy.configured(required,g['prefs'].permissions)
    label='Skydive handoff' if kind=='handoff' else actions.ACTIONS[kind][0]
    if mode is action_policy.Decision.BLOCK:
        update(label+' blocked · Settings → Permissions')
        return
    if g['shot'] is not None and kind!='save':
        update('Remove the attached preview before using desktop commands.')
        return
    g['stop']()
    cancel=g['begin_foreground']('Checking desktop command…')
    ask=confirm or mode is action_policy.Decision.ASK
    # Modal dialogs pump Tk events. A different chat may now own the input
    # lock, or the original permission may have been revoked while waiting.
    def owns_input():
        return g['chat_epoch']==epoch[0] and g['foreground_cancel'] is cancel
    def owned(callback):
        def deliver(result):
            if owns_input():callback(result)
        return deliver
    def still_current():
        if not owns_input():return False
        if not cancel.is_set() and authorized(g,epoch,required,ask):return True
        update('Command cancelled · Permissions changed')
        return False
    if kind=='find':
        if not arg:
            arg=(simpledialog.askstring('Type T · Local search','Part of the filename',parent=owner) or '').strip()
            if not still_current():return
            if not arg:update('Search cancelled.');return
        # Validate the final term before showing it or starting a worker.
        try:_,arg=actions.operation(kind,arg)
        except ValueError:
            update(f"Invalid search term · Use up to {actions.LIMITS[kind]} printable characters.")
            return
    reply=g['last_reply'] if kind=='copy' else None
    if kind=='copy' and not reply:
        update('There is no reply to copy in this chat.');return
    attached=g['shot'] if kind=='save' and save_preview else None
    details={
        'handoff':'Replace the clipboard with this task and open Skydive. Paste and send it there yourself.',
        'save':('Save the attached preview' if attached is not None else 'Capture the current primary screen and save it')+' to Pictures / Type T as a PNG.',
        'look':'Upload a fresh image of your primary screen to GPT. This can include private information and incur API charges.',
        'copy':'Replace your clipboard with the last English reply.',
        'find':'Search filenames in Desktop, Downloads, Documents and Pictures. Results stay local.',
        'type':'Insert in the focused Notepad editor after 4 seconds. Selected text will be replaced.',
        'note':'Append a line to Documents / Type T / Notes.txt.',
    }
    prompt=details.get(kind,label)+('\n\n'+arg if arg else '')
    if kind!='click' and ask:
        if kind=='look':
            approved=confirm_transfer(g,'Type T · '+label,prompt,owner)
        else:
            approved=messagebox.askyesno('Type T · '+label,prompt,parent=owner,default='no')
        if not still_current():return
        if not approved:update('Cancelled · Nothing sent');return
    def allowed():
        return not cancel.is_set() and authorized(g,epoch,required,ask)
    def cancelled():
        update('Command cancelled · Chat or permissions changed')
    if kind!='click' and not allowed():cancelled();return
    submitted=field.get()
    def clear_submitted():
        if g['chat_epoch']==epoch[0] and not preserve_draft and field.get()==submitted:
            state=field['state']
            field.config(state='normal')
            field.delete(0,'end')
            field.config(state=state)
    if not g['astra_pending'] and not g['astra_next']:g['route_info'].set('')
    g['heard'].config(text='Desktop  ·  '+label)
    def finish(text):
        clear_submitted()
        update(text)
        if not g['astra_pending'] and not g['astra_next']:g['route_info'].set(text)
    if kind in ('save','look'):
        def save_png(im):
            def write():
                try:return actions.save_image(im,allowed) if allowed() else None
                except actions.CaptureCleanupError as exc:return exc
            @owned
            def saved(path):
                if isinstance(path,actions.CaptureCleanupError):update(str(path))
                elif path is None:cancelled()
                else:finish('Saved · Pictures / Type T / '+path.name)
            g['worker'](write,saved,'Could not save screenshot.',cue='work')
        if attached is not None:
            save_png(attached);return
        update('Capturing the primary screen…',True)
        windows=[pet.chat,pet.pet] if floating else [root]
        @owned
        def captured(im):
            if not allowed():cancelled();return
            if kind=='save':
                save_png(im)
            else:
                update('Screen ready')
                g['submit'](direct_image=im,screen_question=arg or 'What do you see on my screen?',
                            on_screen_success=clear_submitted,screen_allowed=action_policy.ScreenGrant(allowed))
        capture_hidden(g,windows,g['prefs'].manual_scale if kind=='look' else None,captured,allowed=allowed)
    elif kind in ('handoff','open'):
        key='skydive' if kind=='handoff' else arg
        title='Skydive' if key=='skydive' else key
        update('Opening '+title+'…',True)
        error='Could not open '+title+'.'
        @owned
        def prepared(plan):
            if plan is None or not allowed():cancelled();return
            if kind=='handoff':
                try:copy_text(arg)
                except (ImportError,OSError,ValueError,RuntimeError):
                    update('Could not copy the task. Skydive was not opened.');return
            failure='Task copied · Could not open Skydive. Open it and paste with Ctrl+V.' if kind=='handoff' else error
            g['worker'](lambda:actions.launch(plan,allowed),launched,failure)
        @owned
        def launched(name):
            if name is None:
                if kind=='handoff':update('Task copied · Launch cancelled')
                else:cancelled()
                return
            if kind=='open':finish('Launch requested · '+name);return
            finish('Task copied · Paste into Skydive with Ctrl+V')
        g['worker'](lambda:actions.discover_app(key,allowed),prepared,error,cue='work')
    elif kind=='volume':
        actions.volume(arg)
        finish('Volume '+arg)
    elif kind=='copy':
        try:copy_text(reply)
        except (ImportError,OSError,ValueError,RuntimeError):
            update('Could not copy the reply. Check the clipboard and retry.');return
        finish('Copied the last English reply')
    elif kind=='find':
        update('Searching local filenames…',True)
        def grab_owner():
            # Tcl-only widgets such as the ttk combobox popdown have no
            # Tkinter wrapper for grab_current() to resolve.
            return str(root.tk.call('grab','current',root))
        def results(pair):
            paths,partial=pair
            # The user can switch views or hide the pet while the search runs.
            current=g.get('pet')
            parent=current.chat if current and current.active else root
            if not parent.winfo_viewable() or grab_owner():
                update('Search finished · Reopen the chat and retry to see results.');return
            win=tk.Toplevel(parent);win.transient(parent);win.title('Type T · Local file matches')
            win.configure(bg=g['bg'],padx=12,pady=12)
            g['label'](win,'Results for “'+arg+'”'+(' · Search limit reached' if partial else ''),11).pack(anchor='w')
            box=tk.Text(win,width=80,height=14,wrap='word',font=('Segoe UI',10),padx=8,pady=8)
            bar=tk.Scrollbar(win,command=box.yview);box.config(yscrollcommand=bar.set)
            bar.pack(side='right',fill='y');box.pack(fill='both',expand=True)
            box.insert('end','\n\n'.join(map(str,paths)) or 'No matching filenames.')
            box.config(state='disabled')
            win.bind('<Escape>',lambda e:win.destroy())
            def release_hidden(event):
                if event.widget is win and grab_owner()==str(win):
                    win.grab_release()
                    win.after_idle(win.destroy)
            win.bind('<Unmap>',release_hidden)
            win.update_idletasks()
            if not allowed():
                win.destroy();cancelled();return
            if not parent.winfo_viewable() or not win.winfo_viewable() or grab_owner():
                win.destroy();update('Search results hidden · Retry when the chat is visible.');return
            finish(f'{len(paths)} file matches'+(' · Partial results' if partial else ''))
            win.grab_set();win.focus_force()
        deadline=time.monotonic()+actions.SEARCH_SECONDS
        def expired():
            nonlocal timer
            if timer is None:return
            timer=None
            if g['chat_epoch']!=epoch[0]:return
            if not allowed():cancelled();return
            update('Search timed out · Try again.')
        def search():
            # Route errors through the same deadline guard as successful results.
            try:return actions.search(arg,deadline,allowed) if allowed() else None
            except TimeoutError:return 'Search timed out · Try again.'
            except Exception:return 'Search unavailable.'
        def completed(result):
            nonlocal timer
            if timer is None:return
            root.after_cancel(timer)
            timer=None
            if g['chat_epoch']!=epoch[0]:return
            if not allowed() or result is None:cancelled()
            elif time.monotonic()>=deadline:update('Search timed out · Try again.')
            elif isinstance(result,str):update(result)
            else:results(result)
        timer=root.after(round(actions.SEARCH_SECONDS*1000),expired)
        try:g['worker'](search,completed,cue='work')
        except RuntimeError:completed('Search unavailable.')
    elif kind=='note':
        @owned
        def saved_note(path):
            if path is None:cancelled()
            else:finish('Added to Documents / Type T / Notes.txt')
        g['worker'](lambda:actions.append_note(arg,allowed),saved_note,'Could not save note.')
    elif kind=='click':
        # Unrecognized wording can still propose a click. Without a target
        # from submission, the user must first approve the current control.
        _dispatch_click(g,ask or submitted_target is None,finish,cancel,submitted_target)
    elif kind=='type':
        @owned
        def inserted(sent):
            if sent is None:update('Edit outcome unknown · Check Notepad before retrying.')
            elif sent:finish('Text sent to Notepad')
            elif not allowed():cancelled()
            else:update('No active Notepad editor · Cancelled')
        @owned
        def countdown(n):
            if not allowed():
                g['typing_timer']=None
                cancelled()
                return
            if n:
                update(f'Focus Notepad · Inserting in {n} s · Esc cancels here',True)
                g['typing_timer']=root.after(1000,countdown,n-1)
                return
            g['typing_timer']=None
            target=actions.focus_snapshot()
            if not target:inserted(False);return
            update('Inserting in Notepad…',True)
            g['worker'](lambda:actions.insert(target,arg,allowed),inserted,'Could not insert text in Notepad.')
        countdown(4)
