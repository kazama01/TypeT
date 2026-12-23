from pathlib import Path
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
from unittest.mock import Mock,patch
from PIL import Image
base=Path(scratch.name)
actions.folder=lambda name:base/name
action_ui._grab_image=Mock(return_value=Image.new('RGB',(1280,800),'gray'))
sd.play=Mock()
try:
    pet.settings();pump()
    import _winapi
    outside=base/'outside';outside.mkdir()
    note=outside/'Notes.txt';note.write_text('original')
    for dest in (Path(r'\\example.invalid\share'),Path(r'Z:\mapped')):
        with patch.object(actions,'folder',return_value=dest), \
             patch.object(actions.ct.windll.kernel32,'GetDriveTypeW',return_value=4) as drive, \
             patch.object(Path,'mkdir') as mkdir,patch.object(Path,'is_symlink') as probe:
            for write in (lambda:actions.save_image(Image.new('RGB',(8,8))),lambda:actions.append_note('private')):
                try:write()
                except OSError:pass
                else:raise AssertionError('Network destination accepted')
            assert drive.called==(dest.drive=='Z:')
            mkdir.assert_not_called()
            probe.assert_not_called()
    for key in ('Pictures','Documents'):
        parent=base/key;parent.mkdir()
        link=parent/'Type T'
        def reject_redirect():
            try:
                if key=='Pictures':actions.save_image(Image.new('RGB',(8,8)))
                else:actions.append_note('never append')
            except OSError:pass
            else:raise AssertionError('Redirected destination accepted')
            assert list(outside.iterdir())==[note] and note.read_text()=='original'
        _winapi.CreateJunction(str(outside),str(link))
        try:reject_redirect()
        finally:link.rmdir()
        try:link.symlink_to(outside,target_is_directory=True)
        except OSError as exc:
            if exc.winerror!=1314:raise
            with patch.object(Path,'is_symlink',return_value=True):reject_redirect()
            assert not link.exists()
        else:
            try:reject_redirect()
            finally:link.unlink()
    class BadImage:
        def save(self,file,format):
            file.write(b'partial PNG')
            raise OSError('encoding failed')
    try:actions.save_image(BadImage())
    except OSError:pass
    else:raise AssertionError('Incomplete capture was published')
    directory=base/'Pictures'/'Type T'
    assert not list(directory.iterdir())
    allowed=Mock(return_value=True)
    def revoke(name):
        allowed.return_value=False
        return base/name
    with patch.object(actions,'folder',revoke),patch.object(actions.tempfile,'NamedTemporaryFile') as create:
        assert actions.save_image(Image.new('RGB',(8,8)),allowed) is None
        create.assert_not_called()
    assert not list(directory.iterdir())
    # Pause before each kind of commit. Restoring the old permission must
    # not resurrect a request whose permission generation has expired.
    original=prefs
    waiting=threading.Event()
    resume=threading.Event()
    results=[]
    class Gate:
        def __enter__(self):
            waiting.set()
            assert resume.wait(4)
            commit.acquire()
        def __exit__(self,*exc):commit.release()
        def locked(self):return commit.locked()
    def publish():
        allowed=lambda:action_ui.authorized(globals(),epoch,(kind,),True)
        if kind=='note':results.append(actions.append_note('private',allowed))
        else:results.append(actions.save_image(Image.new('RGB',(8,8)),allowed))
    notes=base/'Documents'/'Type T'/'Notes.txt'
    directory.rmdir()
    for existing in (False,True):
        results.clear()
        for kind,destination in (('save',directory),('note',notes.parent)):
            if existing:destination.mkdir()
            commit=actions.output_commits[kind]
            with patch.dict(actions.output_commits,{kind:Gate()}):
                waiting.clear();resume.clear()
                epoch=action_ui.generation(globals(),(kind,))
                thread=threading.Thread(target=publish)
                thread.start()
                try:
                    assert waiting.wait(3) and destination.exists()==existing
                    save_preferences(replace(original,permissions={**original.permissions,kind:'Blocked'}))
                    save_preferences(original)
                finally:resume.set();thread.join(3)
                assert not thread.is_alive() and destination.exists()==existing
                if existing:assert not list(destination.iterdir())
        assert results==[None,None]
    # Try to swap out both the validated folder and its parent at the
    # last possible instant before opening either kind of private file.
    for owner,method,folder_path in ((actions,'_open_note',notes.parent),
                                      (actions.tempfile,'NamedTemporaryFile',directory)):
        original_open=getattr(owner,method)
        attempts=[]
        def replace_parent(*args,**kw):
            for parent in (folder_path,folder_path.parent):
                moved=parent.with_name('moved')
                try:parent.rename(moved)
                except PermissionError:attempts.append(parent)
                else:
                    moved.rename(parent)
                    raise AssertionError('Output ancestor could be replaced')
            return original_open(*args,**kw)
        with patch.object(owner,method,replace_parent):
            result=actions.append_note('sample') if owner is actions else actions.save_image(Image.new('RGB',(8,8)))
        assert attempts==[folder_path,folder_path.parent] and result.is_file()
        result.unlink()
        assert list(outside.iterdir())==[note] and note.read_text()=='original'
    # A hard link looks like a regular file, even in a pinned directory.
    notes.hardlink_to(note)
    try:
        try:actions.append_note('private')
        except OSError:pass
        else:raise AssertionError('Hard-linked note accepted')
        assert note.read_bytes()==notes.read_bytes()==b'original'
    finally:notes.unlink()
    seed=b'complete\r\n'
    notes.write_bytes(seed)
    actual_note=actions._open_note
    def interrupted(path):
        raw,created=actual_note(path)
        def short(data):
            try:second,_=actual_note(path)
            except PermissionError:pass
            else:
                second.close()
                raise AssertionError('Notes opened by a second writer')
            return raw.write(data[:len(data)//2])
        writer=Mock(wraps=raw)
        writer.write.side_effect=short
        return writer,created
    with patch.object(actions,'_open_note',interrupted):
        try:actions.append_note('retry')
        except OSError as exc:assert str(exc)=='Incomplete note'
        else:raise AssertionError('Short write accepted')
    assert notes.read_bytes()==seed
    actions.append_note('retry')
    assert notes.read_bytes()==seed+b'retry\r\n'
    notes.unlink()
    # Revoke after a real exclusive open. Only rollback files we created,
    # including when a previously existing file happened to be empty.
    def pause_note(path):
        opened=actual_note(path)
        waiting.set()
        assert resume.wait(3)
        return opened
    for content in (None,b'',seed):
        if content is not None:notes.write_bytes(content)
        waiting.clear();resume.clear();results.clear()
        epoch=action_ui.generation(globals(),('note',))
        with patch.object(actions,'_open_note',pause_note):
            thread=threading.Thread(target=publish)
            thread.start()
            try:
                assert waiting.wait(2)
                save_preferences(replace(original,permissions={**original.permissions,'note':'Blocked'}))
                assert 'note' in actions.output_pending
            finally:resume.set();thread.join(3)
            assert results==[None]
        if content is None:assert not notes.exists()
        else:
            assert notes.read_bytes()==content
            notes.unlink()
        pump(.15);save_preferences(original)
    # A settings change queued while the file seeks must prevent the write,
    # even though the old generation remains current until the lock clears.
    def slow_seek(*args):
        waiting.set()
        assert resume.wait(3)
        return 0
    waiting.clear();resume.clear();results.clear()
    epoch=action_ui.generation(globals(),('note',))
    file=Mock()
    file.seek.side_effect=slow_seek
    with patch.object(actions,'_open_note',return_value=(file,False)):
        thread=threading.Thread(target=publish)
        thread.start()
        try:
            assert waiting.wait(2) and actions.output_commits['note'].locked()
            save_preferences(replace(original,permissions={**original.permissions,'note':'Blocked'}))
            assert 'note' in actions.output_pending
        finally:resume.set();thread.join(2)
        assert results==[None]
        file.close.assert_called_once()
        file.write.assert_not_called()
    pump(.15)
    save_preferences(original)
    # A blocked close must not hold the permission lock. Revoke a second
    # note queued behind that close while continuing to pump Tk.
    waiting.clear();resume.clear();results.clear()
    epoch=action_ui.generation(globals(),('note',))
    writes=[]
    class SlowNote:
        def seek(self,*args):return 0
        def write(self,data):
            writes.append(data)
            return len(data)
        def close(self):
            waiting.set()
            resume.wait(3)
    with patch.object(actions,'_open_note',return_value=(SlowNote(),False)):
        first_note=threading.Thread(target=publish)
        second_note=threading.Thread(target=publish)
        first_note.start()
        assert waiting.wait(2) and not commit.locked()
        second_note.start()
        beats=[]
        app.after(10,lambda:beats.append(True))
        save_preferences(replace(original,permissions={**original.permissions,'note':'Blocked'}))
        pump(.12)
        assert beats and first_note.is_alive()
        resume.set();first_note.join(2);second_note.join(2)
        assert len(writes)==1 and results.count(None)==1 and len(results)==2
    save_preferences(original)
    # A blocked open can be cancelled before writing. A committed rename
    # must finish before revocation takes effect, without blocking Tk.
    def stalled_open(path):
        waiting.set();assert resume.wait(3)
        return SlowNote(),False
    actual_rename=Path.rename
    def stalled_rename(*args):
        waiting.set();assert resume.wait(3)
        return actual_rename(*args)
    for kind in ('note','save'):
        commit=actions.output_commits[kind]
        waiting.clear();resume.clear();results.clear()
        epoch=action_ui.generation(globals(),(kind,))
        beats=[]
        with patch.object(actions,'_open_note',stalled_open),patch.object(Path,'rename',stalled_rename):
            thread=threading.Thread(target=publish)
            thread.start()
            assert waiting.wait(2) and commit.locked()
            app.after(10,lambda:beats.append(True))
            if kind=='note':reset()
            else:save_preferences(replace(original,permissions={**original.permissions,kind:'Blocked'}))
            pump(.12)
            assert beats and kind in actions.output_pending and action_ui.generation(globals(),(kind,))==epoch
            resume.set();thread.join(2);pump(.18)
            assert not actions.output_pending and action_ui.generation(globals(),(kind,))!=epoch
            assert len(writes)==1 and len(results)==1
            if kind=='note':assert results==[None]
            else:
                assert results[0].is_file() and prefs.permissions['save']=='Blocked'
                results[0].unlink()
    save_preferences(original)
    # Settings must stay responsive, but cannot finish revocation in the
    # middle of writing (or flushing) an already admitted temporary PNG.
    kind='save'
    commit=actions.output_commits[kind]
    actual_temp=actions.tempfile.NamedTemporaryFile
    class SlowPNG:
        def __init__(self,**kwargs):
            self.file=actual_temp(**kwargs)
            self.name=self.file.name
        def __enter__(self):return self
        def write(self,data):
            waiting.set()
            assert resume.wait(3)
            assert commit.locked() and prefs.permissions['save']!='Blocked'
            return self.file.write(data)
        def __exit__(self,*args):
            self.file.close()
            assert commit.locked() and prefs.permissions['save']!='Blocked'
    waiting.clear();resume.clear();results.clear()
    epoch=action_ui.generation(globals(),('save',))
    with patch.object(actions.tempfile,'NamedTemporaryFile',SlowPNG):
        thread=threading.Thread(target=publish)
        thread.start()
        assert waiting.wait(2)
        save_preferences(replace(original,permissions={**original.permissions,'save':'Blocked'}))
        pump(.1)
        assert 'save' in actions.output_pending
        resume.set();thread.join(2)
    pump(.15)
    assert results==[None] and prefs.permissions['save']=='Blocked' and not list(directory.iterdir())
    save_preferences(original)
    def check_rename(*args):
        assert commit.locked()
        raise PermissionError()
    with patch.object(Path,'rename',check_rename):
        try:actions.save_image(Image.new('RGB',(8,8)))
        except PermissionError:pass
        else:raise AssertionError('Publication should fail')
    assert not commit.locked() and not list(directory.iterdir())
    # Simulate an indexer holding the finished PNG without delete sharing.
    permitted=Mock(return_value=True)
    check_dir=actions.check_directory
    remove=Path.unlink
    held=[]
    retries=[]
    def cancel_on_close(path):
        check_dir(path)
        files=list(directory.iterdir())
        if files and not held:
            held.append(files[0].open('rb'))
            permitted.return_value=False
    def release_after_failure(path,**kw):
        try:return remove(path,**kw)
        except PermissionError:
            retries.append(path)
            held[0].close()
            raise
    with patch.object(actions,'check_directory',cancel_on_close),patch.object(Path,'unlink',release_after_failure):
        try:assert actions.save_image(Image.new('RGB',(8,8)),permitted) is None
        finally:
            for handle in held:handle.close()
    assert len(retries)==1 and not list(directory.iterdir())
    with patch.object(Path,'rename',side_effect=PermissionError),patch.object(Path,'unlink',side_effect=PermissionError) as remove_failed:
        action_ui.dispatch(globals(),('save',''));idle()
        leaked,=directory.iterdir()
        assert 'Private screenshot cleanup failed' in status['text'] and leaked.name in status['text']
        assert remove_failed.call_count==5 and not busy
    leaked.unlink()
    other=tk.Toplevel(app)
    caret=tk.Entry(other);caret.pack()
    pump()
    app.attributes('-alpha',.85)
    alpha=app.attributes('-alpha')
    delivered=[]
    attributes=other.attributes
    schedule=app.after
    def fail_timer(delay,callback,*args):
        if callback.__name__==step:raise tk.TclError('timer unavailable')
        return schedule(delay,callback,*args)
    def fail_hide(*args):
        if args==('-alpha',0):raise tk.TclError('hide interrupted')
        return attributes(*args)
    for step in ('winfo_children','winfo_ismapped','attributes','complete','hide','start'):
        if step in ('complete','start'):fault=patch.object(app,'after',side_effect=fail_timer)
        elif step=='hide':fault=patch.object(other,'attributes',side_effect=fail_hide)
        else:fault=patch.object(other,step,side_effect=tk.TclError('window disappeared'))
        with fault as broken,patch.object(action_ui,'_grab_image') as grab:
            action_ui.dispatch(globals(),('save',''))
            assert broken.called and 'capture unavailable' in status['text'],step
            assert not busy and not globals().get('_capture_pending') and not globals().get('_cancel_capture')
            assert all(str(w['state'])=='normal' for w in (send,mic,screen,field))
            grab.assert_not_called()
        assert app.attributes('-alpha')==alpha and other.attributes('-alpha')==1
    failures=[]
    def transient(*args):
        if len(args)==2 and args[0]=='-alpha' and args[1] and not failures:
            failures.append(True)
            raise tk.TclError('restore interrupted')
        return attributes(*args)
    with patch.object(other,'attributes',transient):
        update('Capturing',True)
        action_ui.capture_hidden(globals(),[other,app],None,delivered.append)
        idle()
    assert failures and not delivered and not busy and not _capture_pending
    assert 'cleanup failed' in status['text'] and app.attributes('-alpha')==alpha
    assert other.attributes('-alpha')==1
    # Timeout while a helper is running. Even if it returns before Tk can
    # restore the window, no new capture may snapshot its temporary zero.
    attributes('-alpha',.65)
    original_alpha=attributes('-alpha')
    restore_attempts=[]
    unblock_restore=False
    worker_release=threading.Event()
    def reject_restore(*args):
        if args==('-alpha',original_alpha):
            restore_attempts.append(threading.current_thread())
            if not unblock_restore:raise tk.TclError('window temporarily busy')
        return attributes(*args)
    def late_image(deadline,allowed):
        worker_release.wait(3)
        return Image.new('RGB',(8,8))
    with patch.object(other,'attributes',reject_restore),patch.object(action_ui,'CAPTURE_SECONDS',.35), \
         patch.object(action_ui,'_grab_image',side_effect=late_image) as grab:
        update('Capturing',True)
        action_ui.capture_hidden(globals(),[other,app],None,delivered.append,delay=0)
        pump(.55)
        worker_release.set()
        pump(.15)
        assert len(restore_attempts)>=2 and attributes('-alpha')==0
        assert _capture_pending and busy and not delivered
        action_ui.capture_hidden(globals(),[other,app],None,delivered.append,delay=0)
        pump(.08)
        assert grab.call_count==1 and busy
        unblock_restore=True
        pump(.35)
        assert not _capture_pending and not busy and not delivered
        assert all(thread is threading.main_thread() for thread in restore_attempts)
        assert attributes('-alpha')==original_alpha and app.attributes('-alpha')==alpha
    # A lasting Tk error must leave the native window usable. The next
    # capture must restore the real alpha even if Tk cached zero.
    import ctypes as ct
    restore_attempts.clear()
    unblock_restore=False
    with patch.object(other,'attributes',reject_restore),patch.object(action_ui,'RESTORE_RETRIES',2):
        update('Capturing',True)
        action_ui.capture_hidden(globals(),[other,app],None,delivered.append,delay=0)
        pump(.55)
        assert len(restore_attempts)==3 and not delivered and not busy and not _capture_pending
        hwnd=ct.c_void_p(actions.user.GetAncestor(other.winfo_id(),2))
        native_alpha=ct.c_ubyte()
        assert actions.user.GetLayeredWindowAttributes(hwnd,None,ct.byref(native_alpha),None)
        assert abs(native_alpha.value-255*original_alpha)<1
    def finish_recovery(image):
        delivered.append(image)
        update('Ready')
    update('Capturing',True)
    action_ui.capture_hidden(globals(),[other,app],None,finish_recovery,delay=0)
    pump(.35)
    assert len(delivered)==1 and not _capture_pending and attributes('-alpha')==original_alpha
    delivered.clear()
    attributes('-alpha',1)
    started=threading.Event()
    cancelled=threading.Event()
    release=threading.Event()
    def until_cancelled(deadline,allowed):
        started.set()
        while allowed() and time.monotonic()<deadline:time.sleep(.01)
        cancelled.set()
        release.wait(3)
        return Image.new('RGB',(8,8))
    with patch.object(action_ui,'_grab_image',side_effect=until_cancelled) as grab:
        update('Capturing',True)
        action_ui.capture_hidden(globals(),[app],None,delivered.append,delay=0)
        pump(.12)
        assert started.is_set() and app.attributes('-alpha')==0
        popup=tk.Toplevel(app)
        pump(.18)
        assert cancelled.is_set() and app.attributes('-alpha')==alpha and not busy
        assert _capture_pending=='expired' and not delivered
        action_ui.capture_hidden(globals(),[app],None,delivered.append,delay=0)
        assert grab.call_count==1 and 'still running' in status['text']
        popup.destroy()
        release.set();pump(.2)
        assert not _capture_pending and not delivered
    # A preview owns the same Cancel and Escape behavior as a command. The
    # unrelated live session must survive both early and in-flight cancellation.
    live=session=threading.Event()
    live.mode='Text only';live.since=time.monotonic();live.visual=live.words=None
    for method in ('button','pet','escape'):
        started.clear();cancelled.clear();release.clear()
        with patch.object(action_ui,'_grab_image',side_effect=until_cancelled) as grab:
            capture()
            token=foreground_cancel
            try:
                assert busy and token and cancel_button.winfo_manager()
                if method=='button':cancel_button.invoke()
                elif method=='pet':pet.escape(None)
                else:
                    pump(.5)
                    assert started.is_set()
                    escape()
                    assert cancelled.wait(1)
                assert token.is_set() and not busy and foreground_cancel is None
                assert live is session and not session.is_set()
                assert shot is None and app.attributes('-alpha')==alpha and other.attributes('-alpha')==1
                assert 'cancelled' in status['text'].lower()
                if method!='escape':grab.assert_not_called()
            finally:
                release.set();pump(.4)
            assert not _capture_pending and shot is None
    end_live()
    with patch.object(action_ui,'_grab_image',return_value=Image.new('RGB',(100,100))) as once:
        update('Capturing',True)
        def request():action_ui.capture_hidden(globals(),[app],None,delivered.append)
        request();app.after(100,request);pump(.6)
        assert len(delivered)==1 and once.call_count==1 and app.attributes('-alpha')==alpha
        update('Ready')
    for fail in (True,False):
        beats=[]
        workers=[]
        def slow_grab(*args,**kw):
            workers.append(threading.get_ident())
            time.sleep(.5)
            if fail:raise OSError('unavailable')
            return Image.new('RGB',(320,200),'navy')
        def tick():
            if workers:beats.append(app.attributes('-alpha'))
            if busy:app.after(40,tick)
        with patch.object(action_ui,'_grab_image',slow_grab):
            capture();app.after(400,caret.focus_force);tick();idle();pump(.1)
        assert workers and threading.get_ident() not in workers
        assert beats.count(0)>=4 and app.winfo_viewable() and app.attributes('-alpha')==alpha
        assert other.focus_displayof()==caret
        assert (shot is None)==fail
        if shot is not None:preview(None)
    other.destroy()
    app.attributes('-alpha',1)
    live=threading.Event()
    live.since=0;live.mode='Intel + OCR';live.visual=live.words=None;live.failed=False
    errors=[]
    app.tk.createcommand('bgerror',errors.append)
    for via_button in (True,False):
        read_scene();pump(.08)
        window=next(w for w in app.winfo_children() if isinstance(w,tk.Toplevel) and w.title().startswith('Local vision'))
        def polling():
            return [i for i in app.tk.call('after','info') if str(app.tk.call('after','info',i)[0]).endswith('tick')]
        timers=set(polling())
        if via_button:click(window,'Close')
        else:app.tk.call(window.protocol('WM_DELETE_WINDOW'))
        assert not window.winfo_exists() and timers-set(polling())
        pump(.4)
        assert not errors,errors
    app.tk.deletecommand('bgerror')
    first=Image.new('RGB',(480,320),(255,0,0))
    second=first.copy()
    second.putpixel((1,1),(0,130,0))
    assert first.convert('L').getpixel((1,1))==second.convert('L').getpixel((1,1))
    start=time.monotonic()-2
    received((live,first,start))
    for kind in ('Intel','OCR'):
        report_vision((live,'old '+kind,start,None,kind,fingerprint(first)))
    assert scene[0]=='old Intel\nold OCR'
    received((live,first,start+.5))
    assert scene[1]==start
    received((live,second,start+1))
    assert scene is None
    report_vision((live,'current',start+1,None,'OCR',fingerprint(second)))
    report_vision((live,'late',start,None,'Intel',fingerprint(first)))
    assert scene[0]=='current'
    report_vision((live,'late',start,None,'OCR',fingerprint(first)))
    assert scene[0]=='current'
    with patch.object(time,'monotonic',return_value=start+SCENE_TTL+2):
        refresh_scene(live)
        assert scene is None
    refresh_scene(live)
    edited=second.copy();edited.putpixel((12,40),(0,0,0))
    received((live,edited,start+2))
    assert scene is None
    # Rapid edits in the same tile must not count as incidental motion.
    from PIL import ImageDraw
    letters=[]
    for char in 'ABC':
        frame=Image.new('RGB',(480,320),'black')
        ImageDraw.Draw(frame).text((3,3),char,fill='white')
        mark=fingerprint(frame,previous=letters[-1] if letters else None)
        letters.append(mark)
    assert changed(letters[0],letters[2]) and changed(letters[1],letters[2])
    live.words=('stale A',letters[0],time.monotonic())
    received((live,frame,time.monotonic(),letters[2]))
    assert scene is None
    live.words=None
    received((live,edited,time.monotonic()))
    # Each OCR observation finishes one frame late while a clock keeps changing.
    base_time=time.monotonic()-1
    clock=edited.copy()
    for index in range(5):
        previous=latest[2]
        clock=clock.copy()
        clock.putpixel((470,310),(index,20,30))
        stamp=base_time+index*.1
        received((live,clock,stamp))
        if index:
            report_vision((live,'stable task',stamp-.1,None,'OCR',previous))
            assert scene==('stable task',stamp-.1)
    with patch.object(time,'monotonic',return_value=stamp+6):
        refresh_scene(live)
        assert scene is None
    with patch.object(actions.user,'GetForegroundWindow',return_value=123):
        mark=fingerprint(clock,123)
        received((live,clock,stamp,mark))
        report_vision((live,'first task',stamp,None,'OCR',mark))
        assert scene[0]=='first task'
        # A missing handle, rejected exclusion or Windows error must leave
        # no preview, registered handle or pending caption update.
        for hwnd,error in ((None,None),(234,None),(345,OSError('unavailable'))):
            before=set(app.winfo_children())
            with patch.object(actions.user,'GetAncestor',return_value=hwnd), \
                 patch.object(ctypes.windll.user32,'SetWindowDisplayAffinity',return_value=0,side_effect=error) as exclude, \
                 patch.dict(globals(),refresh_scene=Mock()):
                read_scene()
                assert exclude.call_count==int(bool(hwnd))
                assert set(app.winfo_children())==before and not preview_handles
                assert 'Preview closed' in status['text']
                refresh_scene.assert_not_called()
        read_scene()
    window=next(w for w in app.winfo_children() if isinstance(w,tk.Toplevel) and w.title().startswith('Local vision'))
    handle=actions.user.GetAncestor(window.winfo_id(),2)
    assert handle in preview_handles
    with patch.object(actions.user,'GetForegroundWindow',return_value=handle):
        pump(.4)
        assert scene[0]=='first task'
        token=threading.Event()
        with patch.object(token,'wait',side_effect=lambda delay:token.set()),patch.object(ImageGrab,'grab') as grab:
            watch(token)
            grab.assert_not_called()
    window.destroy()
    assert handle not in preview_handles
    with patch.object(actions.user,'GetForegroundWindow',return_value=456):
        refresh_scene(live)
        assert scene is None
    received((live,Image.new('RGB',clock.size,'navy'),stamp+.1))
    assert scene is None
    scene=('stale summary',time.monotonic())
    sync_live()
    assert str(screen['state'])=='normal'
    screen.invoke();pump(.55)
    assert shot and send['text']=='Send + screen'
    old=shot
    fresh=Image.new('RGB',(80,80),'green')
    with patch.object(action_ui,'_grab_image',return_value=fresh),patch.object(actions,'save_image',return_value=Path('fresh.png')) as saved, \
         patch.object(action_ui.messagebox,'askyesno',return_value=True) as approve:
        action_ui.dispatch(globals(),('save',''),confirm=True);idle()
        assert saved.call_args.args[0] is fresh and shot is old
        assert 'current primary screen' in approve.call_args.args[1]
        action_ui.dispatch(globals(),('save',''),confirm=True,save_preview=True);idle()
        assert saved.call_args.args[0] is old and 'attached preview' in approve.call_args.args[1]
    field.insert(0,'draft text')
    save_screen();idle()
    assert field.get()=='draft text' and len(list(base.rglob('*.png')))==1
    assert len(list(directory.iterdir()))==1
    with Image.open(next(directory.iterdir())) as png:
        assert png.format=='PNG'
        png.verify()
    # Check the selected preview without sending any image or OCR first.
    # A model request for confirmation applies even under Automatic.
    before_review=prefs
    prefs=replace(prefs,permissions={**prefs.permissions,'look':'Automatic'})
    with patch.object(engine,'reply') as decide,patch.object(messagebox,'askyesno',return_value=False) as consent:
        decide.return_value=dict(request_screen=dict(processing='cloud',allow_upload=True,decision='confirm'))
        field.delete(0,'end');field.insert(0,'Ask me before sharing this preview')
        submit();idle()
        consent.assert_called_once()
        assert shot is old and decide.call_count==1 and len(decide.call_args.args)==1
        field.delete(0,'end');field.insert(0,'draft text')
    with patch.object(engine,'reply') as decide,patch.object(messagebox,'askyesno',return_value=True) as consent:
        for choice in (dict(processing='local_only',allow_upload=False,decision='proceed'),
                       dict(processing='local_only',allow_upload=False,decision='deny'),
                       dict(processing='clarify',allow_upload=False,decision='clarify'),
                       dict(processing='cloud',allow_upload=True,decision='hold'),
                       dict(processing='cloud',allow_upload=True,decision='deny'),
                       dict(processing='cloud',allow_upload=True,decision='clarify'),
                       dict(processing='cloud',allow_upload=False,decision='proceed'),
                       dict(processing='cloud',allow_upload=True,decision='maybe'),
                       dict(processing='cloud',allow_upload=True),True):
            decide.return_value=dict(request_screen=choice)
            submit();idle()
            assert shot is old and decide.call_count==1 and len(decide.call_args.args)==1,choice
            assert decide.call_args.args[0]['local_screen'] is None
            consent.assert_not_called()
            decide.reset_mock()
    prefs=before_review
    engine.reply=Mock(side_effect=[dict(request_screen=dict(processing='cloud',allow_upload=True,decision='proceed')),
                                   dict(audio=Path('47-0.wav').read_bytes(),ja='はい。',en='Test')])
    with patch.object(messagebox,'askyesno',return_value=True) as consent:
        submit();idle()
        consent.assert_called_once()
    assert engine.reply.call_args.args[1] and not engine.reply.call_args.args[0]['local_screen']
    assert shot is None and live is not None
    engine.reply.side_effect=None
    engine.reply.return_value=dict(audio=Path('47-0.wav').read_bytes(),ja='はい。',en='Test')
    stop()
    field.insert(0,'What does this say?')
    with patch.object(messagebox,'askyesno',return_value=True):
        original_refresh=refresh_scene
        refresh_scene=lambda token:None
        scene=('synthetic OCR',time.monotonic())
        denied=dict(processing='cloud_text',allow_upload=True,decision='deny')
        with patch.object(engine,'reply',return_value=dict(request_screen=denied)) as decide, \
             patch.object(messagebox,'askyesno',return_value=True) as consent:
            submit();idle()
            decide.assert_called_once()
            consent.assert_not_called()
            assert decide.call_args.args[0]['local_screen'] is None and status['text']==actions.SCREEN_SKIPPED
        requests=[]
        def answer(data,on_text):
            requests.append(data.copy())
            if data['allow_screen']:return dict(request_screen=dict(processing='cloud_text',allow_upload=True,decision='proceed'))
            return engine.reply.return_value
        engine.reply.side_effect=answer
        with patch.object(messagebox,'askyesno',return_value=False) as consent:
            submit();idle()
            consent.assert_called_once()
            assert len(requests)==1 and requests[0]['local_screen'] is None
            requests.clear()
        for replacement in (None,('different foreground',time.monotonic())):
            def changed_during_consent(*args,**kwargs):
                globals()['scene']=replacement
                return True
            with patch.object(messagebox,'askyesno',side_effect=changed_during_consent) as consent:
                submit();idle()
                consent.assert_called_once()
                assert len(requests)==1 and requests[0]['local_screen'] is None
                requests.clear()
                scene=('synthetic OCR',time.monotonic())
        def approve_dialog(*args,**kwargs):
            frame,_,mark=latest
            assert live.capture_after==float('inf')
            # A frame sampled during the prompt is delivered late by Tk.
            dialog_mark=fingerprint(frame,foreground=987)
            sampled=time.monotonic()
            app.after(1,lambda:received((live,frame,sampled,dialog_mark)))
            app.after(90,lambda:received((live,frame,time.monotonic(),mark)))
            return True
        with patch.object(messagebox,'askyesno',side_effect=approve_dialog):
            submit();idle()
        assert len(requests)==2 and requests[0]['local_screen'] is None,status['text']
        assert requests[1]['local_screen']=='synthetic OCR' and not requests[1]['commands']
        engine.reply.side_effect=None
        refresh_scene=original_refresh
    stop()
    # Exercise both fresh captures through the actual submission path.
    for request in ('/look','Read my screen'):
        for choice in (False,True,'error'):
            def ask_fresh(*args,**kwargs):
                assert live.capture_after==float('inf')
                with patch.object(live,'is_set',side_effect=[False,True]),patch.object(live,'wait'), \
                     patch.object(ImageGrab,'grab') as grab:
                    watch(live)
                    grab.assert_not_called()
                if choice=='error':raise tk.TclError('dialog closed')
                return choice
            def captured(*args,**kwargs):
                assert live.capture_after<=time.monotonic()
                update('Ready')
            with patch.object(messagebox,'askyesno',side_effect=ask_fresh) as ask, \
                 patch.object(action_ui,'capture_hidden',side_effect=captured) as capture_mock, \
                 patch.object(engine,'reply',return_value=dict(request_screen=dict(
                     processing='cloud',allow_upload=True,decision='proceed'))) as decide:
                field.delete(0,'end');field.insert(0,request)
                before=time.monotonic()
                submit();idle()
                ask.assert_called_once()
                assert decide.call_count==int(request!='/look')
                assert before<=live.capture_after<=time.monotonic()
                assert capture_mock.call_count==int(choice is True)
    field.delete(0,'end');end_live()
    field.insert(0,'private draft')
    with patch.object(action_ui.messagebox,'askyesno',return_value=True),patch.object(action_ui,'capture_size',side_effect=ValueError()):
        action_ui.dispatch(globals(),('look','Read the heading'),confirm=True)
        pump(.55)
        assert not busy and str(send['state'])=='normal' and field.get()=='private draft'
        assert 'unavailable' in status['text']
    with patch.object(action_ui.messagebox,'askyesno',return_value=True):
        auxiliary=tk.Toplevel(app)
        auxiliary.attributes('-alpha',.75)
        pump(.1)
        opacity=auxiliary.attributes('-alpha')
        during=[]
        def try_switch():
            preferences();pet.show();read_scene()
            during.append((pet.active,app.attributes('-alpha'),auxiliary.attributes('-alpha')))
        action_ui.dispatch(globals(),('look','Read the heading'),confirm=True,preserve_draft=True)
        app.after(60,try_switch)
        pump(.55);idle()
        assert during==[(False,0,0)] and auxiliary.attributes('-alpha')==opacity
        auxiliary.destroy()
    assert field.get()=='private draft'
    assert engine.reply.call_args.args[0]['text']=='Read the heading' and engine.reply.call_args.args[1]
    stop();field.delete(0,'end');pet.show()
    pump(.15)
    with patch.object(action_ui.messagebox,'askyesno',return_value=True):
        count=engine.reply.call_count
        opened=[]
        action_ui.dispatch(globals(),('look','Inspect the screen'),confirm=True)
        app.after(40,pet.settings)
        app.after(80,lambda:opened.append(tk.Toplevel(app)))
        pump(.6);idle()
        assert pet.active and opened and engine.reply.call_count==count
        assert 'Nothing sent' in status['text']
        opened[0].destroy()
    pet.menu.invoke('Save screenshot');pump(.6);idle()
    assert len(list(base.rglob('*.png')))==2
    def request(data,**kw):
        return dict(command=dict(action='save',argument='',intent='implied',evidence='Remember this moment',
                                 decision='confirm',reference=None))
    engine.reply=request
    with patch.object(action_ui.messagebox,'askyesno',return_value=True) as ask:
        pet.entryvar.set('Remember this moment as a picture');pet.send_text();idle()
        ask.assert_called_once()
    assert len(list(base.rglob('*.png')))==3
    prefs=replace(prefs,permissions={**prefs.permissions,'save':'Blocked'})
    pet.entryvar.set('Save it for me');pet.send_text();idle()
    assert 'Unsupported command' in status['text'] and len(list(base.rglob('*.png')))==3
    pet.entryvar.set('Remember this moment as a picture');pet.send_text();idle()
    assert 'blocked' in status['text'] and len(list(base.rglob('*.png')))==3
    print('PASS: preview with vision, menu, save, permissions and model routing')
finally:close()
