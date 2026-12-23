from pathlib import Path
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
from unittest.mock import Mock,patch
from PIL import Image
base=Path(scratch.name)
actions.folder=lambda name:base/name
fake=Image.new('RGB',(120,80),'blue')
action_ui.ImageGrab.grab=Mock(return_value=fake)
actions.launch=Mock(return_value='Skydive')
actions.volume=Mock()
def verify_click_guards():
    point=(120,125)
    ident=((1,2),50000,'button','Test')
    with patch.object(actions,'user') as user,patch.object(actions,'control_identity') as identity:
        user.WindowFromPoint.return_value=1
        user.GetAncestor.return_value=2
        user.GetAsyncKeyState.return_value=0
        user.GetSystemMetrics.side_effect={76:-1920,77:-300,78:4480,79:1900}.__getitem__
        def position(out):
            out._obj.x,out._obj.y=point
            return True
        user.GetCursorPos.side_effect=position
        identity.return_value=ident
        target=actions.window_info(point)
        assert target
        identity.return_value=((1,3),*ident[1:])
        assert not actions.click(point,target)
        identity.return_value=None
        assert not actions.click(point,target)
        identity.side_effect=[ident,((1,3),*ident[1:])]
        assert not actions.click(point,target)
        identity.side_effect=None
        identity.return_value=ident
        user.GetCursorPos.side_effect=lambda out:True  # clipped to (0,0)
        assert not actions.click(point,target)
        user.SendInput.assert_not_called()
        user.GetCursorPos.side_effect=position
        for key in (17,16,1,4,5):
            held=set()
            user.GetAsyncKeyState.side_effect=lambda k:0x8000 if k in held else 0
            def lookup(point):
                if identity.call_count==2:held.add(key)
                return ident
            identity.reset_mock()
            identity.side_effect=lookup
            assert not actions.click(point,target)
        user.SendInput.assert_not_called()
        user.GetAsyncKeyState.side_effect=None
        identity.side_effect=None
        def drift(key):
            if identity.call_count==2:user.GetCursorPos.side_effect=lambda out:True
            return 0
        identity.reset_mock()
        user.GetAsyncKeyState.side_effect=drift
        assert not actions.click(point,target)
        user.GetAsyncKeyState.side_effect=None
        user.SendInput.assert_not_called()
        user.GetCursorPos.side_effect=position
        user.SendInput.return_value=3
        assert actions.click(point,target)
        count,batch,size=user.SendInput.call_args.args
        assert count==3 and size==(40 if ctypes.sizeof(ctypes.c_void_p)==8 else 28)
        assert [item.mouse.flags for item in batch]==[0xc001,2,4]
        assert batch[0].mouse.dx*4480//65536-1920==point[0]
        assert batch[0].mouse.dy*1900//65536-300==point[1]
        for rejected in (0,1,2):
            user.SendInput.reset_mock()
            user.SendInput.return_value=rejected
            assert not actions.click(point,target)
            assert user.SendInput.call_count==(2 if rejected==2 else 1)
verify_click_guards()
actions.window_info=Mock(return_value=(1,2,3,'Test window',((1,2),50000,'button','Test')))
actions.click=Mock(return_value=True)
actions.insert=Mock(return_value=True)
actions.notepad_target=Mock(return_value=(1,2))
root=app
root.clipboard_clear=Mock()
root.clipboard_append=Mock()
sent=[]
def reply(data,image=None,on_text=None):
    sent.append((data['text'],Image.open(image).size))
    return engine.render_reply([dict(ja='こんにちは。',en='Open Rider',delivery='calm')],on_text)
engine.reply=reply;sd.play=lambda *args:None
messagebox.askyesno=Mock(return_value=False)
def run(q):
    pet.entryvar.set(q);pet.send_text();pump(.08)
try:
    w=preferences()
    tabs=next(c for c in widgets(w) if isinstance(c,ms.ttk.Notebook))
    tabs.select(2);pump()
    combos=[c for c in widgets(w) if isinstance(c,ms.ttk.Combobox)][5:5+len(actions.ACTIONS)]
    assert len(combos)==len(actions.ACTIONS)
    for c in combos:c.set('Blocked')
    click(w,'Save')
    assert ms.load().permissions==prefs.permissions
    sky_button=next(w for w in top.winfo_children() if isinstance(w,tk.Button) and 'Skydive' in w['text'])
    pet.entryvar.set('keep this draft')
    sky_button.invoke()
    assert not actions.launch.called and 'blocked' in status['text'] and field.get()=='keep this draft'
    for k,v in actions.ACTIONS.items():
        assert actions.parse(v[2])[0]==k,(k,v)
        run(v[2]);assert 'blocked' in status['text']
    last_reply='Sample reply'
    for mode in ('Ask first','Automatic'):
        save_preferences(replace(prefs,permissions=dict.fromkeys(actions.ACTIONS,mode)))
        if mode=='Ask first':
            sky_button.invoke()
            assert not actions.launch.called and messagebox.askyesno.called
            messagebox.askyesno.reset_mock()
            for k,v in actions.ACTIONS.items():
                run(v[2]);idle()
            assert messagebox.askyesno.call_count==len(actions.ACTIONS)
            assert not actions.launch.called and not actions.volume.called and not actions.click.called
            assert not root.clipboard_clear.called and not action_ui.ImageGrab.grab.called and not sent
    def slow_failure(name):
        time.sleep(.45)
        raise FileNotFoundError(name)
    with patch.object(actions,'launch',side_effect=slow_failure):
        pet.entryvar.set('keep this draft')
        ticked=[]
        app.after(20,lambda:ticked.append(True))
        sky_button.invoke();pump(.1)
        assert busy and ticked
        idle()
        assert 'Could not open' in status['text'] and field.get()=='keep this draft'
    for action,arg in [('open','Notepad'),('save',''),('click',''),('volume','down'),('copy','')]:
        request=dict(action=action,argument=arg)
        for original in ('Do not open Notepad.', 'What does this window say?'):
            operation,confirm=actions.interpret(request,original)
            assert confirm
    assert not actions.interpret(dict(action='open',argument='Notepad'),'Open Notepad')[1]
    assert actions.interpret(dict(action='open',argument='Notepad'),'Open Rider')[1]
    with patch.object(engine,'reply',return_value=dict(command=dict(action='open',argument='Notepad'))):
        for question in ('Do not open Notepad.', 'What does this window say?'):
            messagebox.askyesno.reset_mock()
            run(question);idle()
            messagebox.askyesno.assert_called_once()
            assert not actions.launch.called
    run('Take a screenshot');pump(.55);idle()
    assert len(list(base.rglob('*.png')))==1 and not sent and not field.get()
    run('Open Skydive');idle();actions.launch.assert_called_once_with('skydive')
    run('Copy that to my clipboard');root.clipboard_append.assert_called_once_with('Sample reply')
    for operation in ('clipboard_clear','clipboard_append'):
        with patch.object(root,operation,side_effect=tk.TclError('busy')):
            run('Copy that to my clipboard')
            assert 'Could not copy' in status['text'] and field.get()=='Copy that to my clipboard'
            assert not busy and all(str(w['state'])=='normal' for w in (field,send,mic,clear))
    root.clipboard_append.reset_mock()
    run('Copy that to my clipboard')
    run('Turn down the volume');actions.volume.assert_called_once_with('down')
    run('Click that button');idle();assert actions.click.called
    workers=[]
    beats=[]
    def slow(result):
        workers.append(threading.get_ident())
        app_timer.wait(.35)
        return result
    app_timer=threading.Event()
    def heartbeat():
        beats.append(len(workers))
        if busy:app.after(20,heartbeat)
    target=actions.window_info.return_value
    with patch.object(actions,'window_info',lambda p:slow(target)), \
         patch.object(actions,'click',lambda p,t:slow(False)):
        app.after(10,heartbeat)
        run('Click that button');idle()
        assert 1 in beats and 2 in beats and threading.get_ident() not in workers
        assert 'cancelled' in status['text']
    run('Add a note hello');idle();assert (base/'Documents'/'Type T'/'Notes.txt').read_text().strip()=='hello'
    with patch.object(actions,'append_note',side_effect=PermissionError()):
        run('Add a note retry later');idle()
        assert 'Could not save note' in status['text'] and field.get()=='Add a note retry later'
        assert all(str(widget['state'])=='normal' for widget in (field,send,mic,clear))
    run('Find files named Notes');idle();assert app.grab_current();app.grab_current().destroy()
    sample=base/'Documents'/'Sample 日本.txt'
    sample.parent.mkdir(exist_ok=True)
    sample.touch()
    assert actions.search('日本')==([sample],False)
    # Simulate enumeration stuck in a system call, even past the soft deadline.
    spawn=actions.subprocess.run
    def stuck_child(argv,**kwargs):
        return spawn([*argv[:-1],'-c','import time; time.sleep(30)'],**kwargs)
    with patch.object(actions,'SEARCH_SECONDS',.25),patch.object(actions.subprocess,'run',stuck_child):
        start=time.monotonic()
        try:actions.search('Notes')
        except TimeoutError:pass
        else:raise AssertionError('Blocked search should be terminated')
        assert time.monotonic()-start<3
    for fail in (False,True):
        gate=threading.Event()
        released=threading.Event()
        def blocked(arg):
            gate.wait(3)
            released.set()
            if fail:raise OSError()
            return [sample],False
        with patch.object(actions,'SEARCH_SECONDS',.25),patch.object(actions,'search',blocked):
            run('Find files named Notes')
            idle()
            assert not released.is_set() and 'timed out' in status['text'] and field['state']=='normal'
            assert field.get()=='Find files named Notes'
            update('New status')
            gate.set();pump(.25)
            assert released.is_set() and not app.grab_current() and status['text']=='New status'
    for switch in (pet.hide_chat,pet.settings):
        gate=threading.Event()
        def delayed(arg):
            gate.wait(2)
            return [],False
        with patch.object(actions,'search',delayed):
            pet.show();pump()
            run('Find files named Notes')
            assert busy
            switch();pump()
            gate.set();idle();pump()
            result=app.grab_current()
            if pet.active:
                assert not result and field.get()=='Find files named Notes'
            else:
                assert result and result.winfo_viewable() and result.master is app
                result.destroy()
    pet.show();pump()
    run('Type in Notepad hello');escape();assert not actions.insert.called
    workers.clear();beats.clear()
    completed=[]
    def find_editor():
        workers.append(threading.get_ident())
        return (1,2)
    def slow_insert(target,text):
        assert target==(1,2) and text=='hello'
        workers.append(threading.get_ident())
        time.sleep(1)
        return True
    def trace_status(*args,**kwargs):
        if kwargs.get('text')=='Text sent to Notepad':completed.append(threading.get_ident())
        return configure(*args,**kwargs)
    configure=status.config
    with patch.object(actions,'notepad_target',find_editor),patch.object(actions,'insert',slow_insert), \
         patch.object(status,'config',trace_status):
        run('Type in Notepad hello')
        heartbeat();idle()
        assert beats.count(2)>=3 and len(workers)==2 and threading.get_ident() not in workers
        assert completed==[threading.get_ident()] and not field.get()
    run('Look at my screen and open Rider');pump(.55);idle()
    assert sent==[('open Rider',(120,80))] and actions.launch.call_count==1
    assert not field.get()
    stop()
    for k in ('open','copy'):
        save_preferences(replace(prefs,permissions={**actions.defaults(),k:'Blocked'}))
        run('Ask Skydive to check the layout')
        assert actions.launch.call_count==root.clipboard_append.call_count==1
    save_preferences(replace(prefs,permissions=actions.defaults()))
    messagebox.askyesno.return_value=True
    run('Ask Skydive to check the layout');idle()
    actions.launch.assert_called_with('skydive')
    root.clipboard_append.assert_called_with('check the layout')
    assert actions.launch.call_count==2 and len(sent)==1
    task='Ask Skydive to keep this task for retry'
    root.clipboard_clear.reset_mock()
    root.clipboard_append.reset_mock()
    actions.launch.side_effect=FileNotFoundError()
    run(task);idle()
    assert 'Could not open Skydive' in status['text']
    root.clipboard_clear.assert_not_called()
    root.clipboard_append.assert_not_called()
    assert field.get()==task and str(field['state'])=='normal'
    assert not actions.parse('Do not open Rider') and not actions.parse('What does take a screenshot mean?')
    print('PASS: all permissions, commands, local files, no command recursion')
finally:close()
