from pathlib import Path
import json
import sys
import psutil
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
from unittest.mock import ANY,Mock,patch
from action_policy import Decision
from PIL import Image
base=Path(scratch.name)
actions.folder=lambda name:base/name
fake=Image.new('RGB',(120,80),'blue')
action_ui._grab_image=Mock(return_value=fake)
real_discover=actions.discover_app
real_launch=actions.launch
actions.discover_app=Mock(side_effect=lambda name,allowed:name)
actions.launch=Mock(side_effect=lambda name,allowed:'Skydive' if allowed() else None)
actions.volume=Mock()
def verify_click_guards():
    point=(120,125)
    ident=((1,2),50000,'button','Test')
    invoke=Mock()
    with patch.object(actions,'user') as user,patch.object(actions,'control_at') as control:
        user.WindowFromPoint.return_value=1
        user.GetAncestor.return_value=2
        user.GetAsyncKeyState.return_value=0
        def position(out):
            out._obj.x,out._obj.y=point
            return True
        user.GetCursorPos.side_effect=position
        control.return_value=(ident,invoke)
        target=actions.window_info(point)
        assert target
        # The desktop PID differs from the isolated helper's PID.
        assert actions.window_info(point,desktop_pid=target[2]) is None
        assert not actions.click(point,target,desktop_pid=target[2])
        assert actions.window_info(point,desktop_pid=target[2]+1)==target
        control.return_value=None
        assert actions.click(point,target) is False
        control.side_effect=[(ident,invoke),(((1,3),*ident[1:]),invoke)]
        assert actions.click(point,target) is False
        def covered(point):
            if control.call_count==2:user.WindowFromPoint.return_value=99
            return ident,invoke
        control.reset_mock()
        control.side_effect=covered
        assert actions.click(point,target) is False
        user.WindowFromPoint.return_value=1
        control.side_effect=None
        control.return_value=(ident,invoke)
        user.GetCursorPos.side_effect=lambda out:True
        assert actions.click(point,target) is False
        user.GetCursorPos.side_effect=position
        for key in (17,16,1,4,5):
            held=set()
            user.GetAsyncKeyState.side_effect=lambda k:0x8000 if k in held else 0
            def lookup(point):
                if control.call_count==2:held.add(key)
                return ident,invoke
            control.reset_mock()
            control.side_effect=lookup
            assert actions.click(point,target) is False
        user.GetAsyncKeyState.side_effect=None
        control.side_effect=None
        invoke.Invoke.assert_not_called()
        assert actions.click(point,target,begin=lambda:False) is False
        invoke.Invoke.assert_not_called()
        assert actions.click(point,target) is True
        invoke.Invoke.assert_called_once()
        invoke.Invoke.reset_mock()
        invoke.Invoke.side_effect=OSError()
        assert actions.click(point,target) is None
        invoke.Invoke.assert_called_once()
        user.SendInput.assert_not_called()

def verify_editor():
    assert not actions.is_notepad(os.getpid())
    with patch.object(actions,'user') as user,patch.object(actions,'kernel') as kernel:
        def focus(thread_id,out):
            out._obj.active,out._obj.focus=1,2
            return True
        def owner(hwnd,out):
            out._obj.value=owners[hwnd]
            return 1
        def cls(hwnd,out,size):
            out.value='Notepad' if hwnd==1 else 'Edit'
            return len(out.value)
        def path(handle,flags,out,size):
            out.value=str(executable)
            return True
        owners={1:44,2:44}
        user.GetGUIThreadInfo.side_effect=focus
        user.GetForegroundWindow.return_value=1
        user.GetWindowThreadProcessId.side_effect=owner
        user.GetClassNameW.side_effect=cls
        user.IsChild.return_value=True
        kernel.QueryFullProcessImageNameW.side_effect=path
        kernel.GetPackageFamilyName.return_value=15700
        executable=base/'notepad.exe'
        assert actions.insert((1,2,44),'sample') is False
        executable=Path(os.environ['SystemRoot'])/'System32'/'notepad.exe'
        target=actions.notepad_target()
        assert target==(1,2,44)
        owners[2]=45
        assert actions.insert(target,'sample') is False
        owners[2]=44
        user.IsChild.return_value=False
        assert actions.insert(target,'sample') is False
        user.SendMessageTimeoutW.assert_not_called()
        user.IsChild.return_value=True
        assert actions.insert(target,'sample',lambda:False) is False
        user.SendMessageTimeoutW.assert_not_called()
        from contextlib import contextmanager
        with patch.object(actions,'focus_snapshot',return_value=target) as focus:
            @contextmanager
            def switch_tab():
                focus.return_value=(1,3,44)
                yield
            with patch.dict(actions.output_commits,{'type':switch_tab()}):
                assert actions.insert(target,'sample') is False
            user.SendMessageTimeoutW.assert_not_called()
        user.SendMessageTimeoutW.return_value=0
        assert actions.insert(target,'sample') is None
        user.SendMessageTimeoutW.assert_called_once()
        user.SendMessageTimeoutW.return_value=1
        assert actions.insert(target,'sample') is True
verify_editor()
verify_click_guards()
actions.window_info=Mock(return_value=(1,2,3,'Test window',((1,2),50000,'button','Test')))
actions.native_window=Mock(return_value=actions.window_info.return_value[:4])
app.winfo_pointerxy=Mock(return_value=(10,20))
actions.click=Mock(return_value=True)
def mock_provider(operation,args,deadline,allowed,begin):
    if operation=='inspect':return actions.window_info(*args)
    def handoff():
        assert threading.current_thread()==threading.main_thread() and allowed()
        signals.append(True)
    return actions.click(*args,lambda:begin(handoff))
signals=[]
action_ui._uia_call=mock_provider
real_insert=actions.insert
actions.insert=Mock(return_value=True)
actions.focus_snapshot=Mock(return_value=(1,2,44))
actions.notepad_target=Mock(return_value=(1,2,44))
root=app
root.clipboard_clear=Mock()
root.clipboard_append=Mock()
import winrt.windows.applicationmodel.datatransfer as transfer
publish_text=action_ui.copy_text
copied=action_ui.copy_text=Mock()
def refused_clipboard(failure):
    # Exercise real WinRT text staging, with a synthetic clipboard owner.
    old=Image.new('RGB',(4,4),'blue')
    clipboard=Mock(content=old)
    def overwrite(value):clipboard.content=value
    clipboard.set_content.side_effect=overwrite
    clipboard.set_content_with_options.return_value=False
    if failure:clipboard.set_content_with_options.side_effect=OSError('busy')
    def attempt(text):
        with patch.object(transfer,'Clipboard',clipboard):
            try:publish_text(text)
            finally:
                clipboard.set_content_with_options.assert_called_once()
                clipboard.set_content.assert_not_called()
                clipboard.clear.assert_not_called()
                clipboard.flush.assert_not_called()
                assert clipboard.content is old
    return patch.object(action_ui,'copy_text',attempt)
sent=[]
def proposal_for(name,argument,evidence,*,intent='direct',decision='proceed'):
    return dict(action=name,argument=argument,evidence=evidence,intent=intent,decision=decision,reference=None)

def screen_reply(decision='proceed',processing='cloud'):
    return dict(request_screen=dict(processing=processing,allow_upload=processing=='cloud',decision=decision))

def reply(data,image=None,on_text=None):
    if image is None:
        assert data['commands'] and data['local_screen'] is None
        text=data['text']
        if text=='Look at my screen':return screen_reply()
        if text=='Look at my screen and open Rider':return screen_reply('confirm')
        # Recorded tool replies for the permission and cancellation scenarios.
        fixtures={v[2]:(k,{'open':'rider','volume':'down','find':'PlayerController','type':'hello',
                           'note':'buy milk'}.get(k,'')) for k,v in actions.ACTIONS.items()}
        fixtures.update({'Open Skydive':('open','skydive'),'Find files named Notes':('find','Notes'),
                         'Ask Skydive to check the layout':('handoff','check the layout'),
                         'Ask Skydive to keep this task for retry':('handoff','keep this task for retry')})
        fixtures.update({'Add a note '+payload:('note',payload) for payload in ('hello','private','retry later')})
        name,arg=fixtures[text]
        return dict(command=proposal_for(name,arg,text))
    assert not data['commands'] and not data['allow_screen']
    sent.append((data['text'],Image.open(image).size))
    return engine.render_reply([dict(ja='こんにちは。',en='Open Rider',delivery='calm')],on_text)
engine.reply=reply;sd.play=lambda *args:None
messagebox.askyesno=Mock(return_value=False)
def run(q,until=None):
    pet.entryvar.set(q);pet.send_text()
    deadline=time.monotonic()+2
    ready=until or (lambda:not busy or status['text']!='Thinking…')
    while True:
        pump(.02)
        if ready():return
        assert time.monotonic()<deadline,(q,status['text'])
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
            assert not root.clipboard_clear.called and not action_ui._grab_image.called and not sent
    def slow_failure(name,allowed):
        time.sleep(.45)
        raise FileNotFoundError(name)
    with patch.object(actions,'discover_app',side_effect=slow_failure):
        pet.entryvar.set('keep this draft')
        ticked=[]
        app.after(20,lambda:ticked.append(True))
        sky_button.invoke();pump(.1)
        assert busy and ticked
        idle()
        assert 'Could not open' in status['text'] and field.get()=='keep this draft'
    for kind,question in [('type','Please write the words AbC-123 in Notepad'),
                          ('note','JOT this down: AbC-123'),('handoff','Send to Skydive: AbC-123')]:
        args=proposal_for(kind,'AbC-123',question)
        assert actions.interpret(args,question)==((kind,'AbC-123'),Decision.ALLOW)
        assert actions.interpret(dict(args,decision='confirm'),question)[1] is Decision.ASK
        for bad in (dict(argument='abc-123'),dict(evidence='from history'),dict(intent='maybe'),
                    dict(decision='maybe'),dict(action='shell'),dict(argument='x\ny'),dict(extra='unexpected')):
            try:actions.interpret({**args,**bad},question)
            except ValueError:pass
            else:raise AssertionError('Invalid proposal accepted')
        for missing in ('decision','reference'):
            try:actions.interpret({k:v for k,v in args.items() if k!=missing},question)
            except ValueError:pass
            else:raise AssertionError('Incomplete proposal accepted')
    current='What is the latest Unity version?'
    search_proposal=proposal_for('web',current,current,intent='implied')
    assert actions.interpret(search_proposal,current)[1] is Decision.BLOCK
    for mode in ('Ask first','Automatic'):
        assert actions.interpret(search_proposal,current,web_mode=mode)==(('web',current),Decision.ASK)
    for kind,question in [('web','Look online for the latest Unity version'),
                          ('astra','Ask Astra about the latest Unity version')]:
        proposal=proposal_for(kind,'the latest Unity version',question)
        assert actions.interpret(proposal,question)==((kind,proposal['argument']),Decision.ASK)
        if kind=='web':
            assert actions.interpret(proposal,question,web_mode='Blocked')[1] is Decision.BLOCK
        for changed in (('','Unity 7') if kind=='web' else ('Unity 7',)):
            try:actions.interpret(dict(proposal,argument=changed),question)
            except ValueError:pass
            else:raise AssertionError('Invalid route payload accepted')
    # Hold, refusal and clarification cannot dispatch or open a review,
    # even when the proposed action is otherwise enabled.
    for kind,question,decision in [('save','How do I use Notepad?','clarify'),
                                   ('save','Can you describe the picture?','clarify'),
                                   ('save','Where is my screenshot?','clarify'),
                                   ('save','How do I take a screenshot?','clarify'),
                                   ('copy','What does this do?','clarify'),
                                   ('click','That looks great.','hold'),
                                   ('web','Do not search the web','deny'),
                                   ('astra','Do not ask Astra','deny'),
                                   ('web','If you search online, how much is it?','hold'),
                                   ('open','Do not open Notepad.','deny')]:
        proposal=proposal_for(kind,'notepad' if kind=='open' else '',question,decision=decision)
        assert actions.interpret(proposal,question)[1] is Decision.BLOCK
        with patch.object(engine,'reply',return_value=dict(command=proposal)) as model, \
             patch.object(action_ui,'dispatch') as dispatch,patch.object(messagebox,'askyesno',return_value=False) as prompt:
            run(question);idle()
            assert not astra_pending and not astra_next and field.get()==question
            model.assert_called_once()
            dispatch.assert_not_called()
            prompt.assert_not_called()
    with patch.object(engine,'reply',return_value=dict(command=proposal_for('open','notepad','open Notepad'))):
        run('What does this window say?');idle()
        assert 'Unsupported command' in status['text']
        actions.launch.assert_not_called()
    # A partial quote requires review even on proceed. A complete quote
    # never overrides the model's request to confirm the intended action.
    applications='Open Notepad. Tell me what Calculator does.'
    sound='Turn the volume down while I catch up on email.'
    for name,target,text,quote,decision in [
            ('open','notepad','Why should I open Notepad?','open Notepad','confirm'),
            ('save','','Ask me before you take a screenshot','take a screenshot','confirm'),
            ('note','Tuesday','Add a note buy milk. My appointment is Tuesday','Add a note buy milk','proceed'),
            ('note','buy milk. My appointment is Tuesday','Add a note buy milk. My appointment is Tuesday',
             'Add a note buy milk. My appointment is Tuesday','confirm'),
            ('open','notepad',applications,'Open Notepad','proceed'),
            ('volume','down',sound,'Turn the volume down','proceed'),
            ('open','calculator',applications,'Open Notepad','proceed'),
            ('open','calculator',applications,applications,'confirm'),
            ('volume','up',sound,'Turn the volume down','proceed'),
            ('volume','up',sound,sound,'confirm'),
            ('volume','down','Should I turn the volume up or down?','turn the volume up or down','confirm'),
            ('save','','Take a look at my screen','Take a look at my screen','confirm')]:
        proposal=proposal_for(name,target,quote,decision=decision)
        assert actions.interpret(proposal,text)[1] is Decision.ASK
        with patch.object(engine,'reply',return_value=dict(command=proposal)), \
             patch.object(messagebox,'askyesno',return_value=False) as prompt, \
             patch.object(action_ui,'capture_hidden') as capture,patch.object(actions,'append_note') as note:
            run(text);idle()
            prompt.assert_called_once()
            note.assert_not_called()
            capture.assert_not_called()
            actions.launch.assert_not_called()
            actions.volume.assert_not_called()
    for name,target,text in [
            ('open','notepad','Open Notepad'),
            ('open','chrome','Launch Google Chrome'),
            ('open','chrome','Buka peramban Google sekarang.'),
            ('volume','down','Turn the volume down'),
            ('save','','Take a screenshot')]:
        proposal=proposal_for(name,target,text)
        assert actions.interpret(proposal,text)==((name,target),Decision.ALLOW)
        assert actions.interpret(dict(proposal,intent='implied'),text)[1] is Decision.ASK
    # The model can resolve unusual phrasing and ask for confirmation.
    question='Rider would be perfect for this. Fire it up, please.'
    assert actions.interpret(proposal_for('open','rider','Fire it up'),question)[1] is Decision.ASK
    resolved=proposal_for('open','rider',question)
    assert actions.interpret(resolved,question)==(('open','rider'),Decision.ALLOW)
    with patch.object(engine,'reply',return_value=dict(command=dict(resolved,decision='confirm'))), \
         patch.object(actions,'launch') as launch,patch.object(messagebox,'askyesno',return_value=True) as consent:
        run(question);idle()
        consent.assert_called_once()
        launch.assert_called_once_with('rider',ANY)
    # A result must not survive permission revocation, even after re-enabling.
    started=threading.Event()
    resume_intent=threading.Event()
    def delayed_intent(data,on_text):
        started.set()
        assert resume_intent.wait(3)
        return dict(command=proposal_for('open','rider',question))
    with patch.object(engine,'reply',delayed_intent),patch.object(actions,'launch') as launch:
        run(question,started.is_set)
        assert started.is_set() and busy
        before=prefs
        save_preferences(replace(before,permissions={**before.permissions,'open':'Blocked'}))
        save_preferences(before)
        assert busy
        resume_intent.set();idle()
        launch.assert_not_called()
        assert 'cancelled' in status['text']
    with patch.object(engine,'reply') as model,patch.object(actions,'volume') as volume:
        with patch.object(messagebox,'askyesno',return_value=False) as ask:
            pet.entryvar.set('/volume up');submit(auto_sent=True);idle()
            ask.assert_called_once()
            volume.assert_not_called()
            assert field.get()=='/volume up'
        run('/volume up')
        volume.assert_called_once_with('up')
        model.assert_not_called()
    run('Take a screenshot');pump(.55);idle()
    assert len(list(base.rglob('*.png')))==1 and not sent and not field.get()
    run('Open Skydive');idle();actions.launch.assert_called_once_with('skydive',ANY)
    run('Copy that to my clipboard');copied.assert_called_once_with('Sample reply')
    for failure in (False,True):
        with refused_clipboard(failure):
            run('Copy that to my clipboard')
            assert 'Could not copy' in status['text'] and field.get()=='Copy that to my clipboard'
            assert not busy and all(str(w['state'])=='normal' for w in (field,send,mic,clear))
    copied.reset_mock()
    def replace_reply(*args,**kwargs):
        global last_reply
        last_reply='Replacement'
        return True
    with patch.object(messagebox,'askyesno',replace_reply),patch.object(action_ui,'copy_text') as publish:
        last_reply='Reviewed'
        action_ui.dispatch(globals(),('copy',''),confirm=True)
        publish.assert_called_once_with('Reviewed')
        last_reply='Sample reply'
    # Ordinary messages should not collect the window under the pointer.
    with patch.object(action_ui,'pointer_target') as snapshot:
        run('Copy that to my clipboard')
        snapshot.assert_not_called()
    run('Turn down the volume');actions.volume.assert_called_once_with('down')
    # The helper returns JSON arrays. A covering window can expose a button
    # with the very same title and UIA identity at the same coordinates.
    original_target=list(actions.window_info.return_value)
    with patch.object(actions,'native_window',return_value=None),patch.object(actions,'window_info') as inspect, \
         patch.object(engine,'reply') as model:
        run('Click that button');idle()
        inspect.assert_not_called()
        model.assert_not_called()
        assert 'cancelled' in status['text']
    with patch.object(actions,'window_info',return_value=None),patch.object(engine,'reply') as model:
        run('Click that button');idle()
        model.assert_not_called()
        assert 'cancelled' in status['text'] and field.get()=='Click that button'
    # A delayed model selection must not retarget a click, even if both
    # buttons have the same title, automation ID, position and window.
    for change in ('point','window','runtime','label','unavailable'):
        entered=threading.Event();resume=threading.Event()
        target=json.loads(json.dumps(original_target))
        def delayed_click(data,**kwargs):
            assert 'Test window' not in repr(data)
            entered.set()
            assert resume.wait(4)
            return dict(command=proposal_for('click','',data['text']))
        with patch.object(app,'winfo_pointerxy',return_value=(10,20)) as cursor, \
             patch.object(actions,'native_window',return_value=tuple(original_target[:4])) as native, \
             patch.object(engine,'reply',delayed_click),patch.object(actions,'window_info',return_value=target) as inspect:
            pet.entryvar.set('Click that button');pet.send_text()
            try:
                deadline=time.monotonic()+2
                while not entered.is_set() and time.monotonic()<deadline:pump(.02)
                assert entered.is_set()
                native.assert_called_once_with((10,20))
                inspect.assert_called_once_with((10,20))
                if change=='point':cursor.return_value=(11,20)
                if change=='window':native.return_value=(8,9,*original_target[2:4])
                if change=='runtime':target[4][0][-1]+=1
                if change=='label':target[4][-1]='Replacement'
                if change=='unavailable':inspect.return_value=None
            finally:
                resume.set();idle()
            assert inspect.call_count==(1 if change in ('point','window') else 2)
            assert 'cancelled' in status['text'],status['text']
    snapshots=[]
    def covered_before_inspection(point):
        snapshots.append((point,actions.native_window.call_count))
        if len(snapshots)==1:return original_target
        actions.native_window.return_value=(8,9,*original_target[2:4])
        return [*actions.native_window.return_value,original_target[4]]
    with patch.object(actions,'native_window',return_value=tuple(original_target[:4])), \
         patch.object(actions,'window_info',side_effect=covered_before_inspection) as inspect:
        run('Click that button');idle()
        assert snapshots==[((10,20),1),((10,20),2)],(snapshots,status['text'])
        assert [call.args[0] for call in actions.native_window.call_args_list]==[snapshots[0][0]]*2
        assert 'cancelled' in status['text']
    actions.click.assert_not_called()
    # Simulate Tk refusing either inspection timeout, the handoff delay, or
    # the invocation timeout. Each failure must leave the next click usable.
    schedule=app.after
    for fail_at in (1,2,3,4):
        scheduled=[]
        def fail_timer(ms,callback=None,*args):
            if getattr(callback,'__name__','') in ('settle','perform'):
                scheduled.append(callback.__name__)
                if len(scheduled)==fail_at:raise tk.TclError('timer unavailable')
            return schedule(ms,callback,*args)
        with patch.object(app,'after',fail_timer):
            run('Click that button');idle()
        assert scheduled==['settle','settle','perform','settle'][:fail_at]
        assert 'Click cancelled' in status['text'] and not action_ui._uia_slot.locked()
        assert not busy and all(str(w['state'])=='normal' for w in (field,send,mic,clear))
        actions.click.assert_not_called()
    with patch.object(actions,'window_info',return_value=original_target):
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
         patch.object(actions,'click',lambda p,t,confirmed,begin:slow(False)):
        app.after(10,heartbeat)
        run('Click that button');idle()
        assert {1,2,3}<=set(beats) and threading.get_ident() not in workers
        assert 'cancelled' in status['text']
    with patch.object(actions,'click',return_value=None) as uncertain:
        run('Click that button');idle()
        assert 'outcome unknown' in status['text']
        uncertain.assert_called_once()
    # Tk may handle the timer or the queued response first after a stall.
    for timer_first in (False,True,'revoke','switch'):
        clock=Mock()
        clock.monotonic.return_value=0
        fake_root=Mock()
        result_queue=queue.Queue()
        sent_once=Mock()
        reports=Mock()
        def confirmed_click(point,target,confirmed,begin):
            if not begin():return False
            clock.monotonic.return_value=.99
            return True
        with patch.object(action_ui,'time',clock),patch.object(action_ui,'CLICK_SECONDS',1), \
             patch.object(actions,'click',side_effect=confirmed_click) as provider:
            ctx=dict(globals(),app=fake_root,events=result_queue,update=reports)
            action_ui._dispatch_click(ctx,False,sent_once)
            inspected,arg=result_queue.get(timeout=2)
            inspected(arg)
            delay,perform,*args=fake_root.after.call_args.args
            assert delay==180
            perform(*args)
            _,watchdog,*timer_args=fake_root.after.call_args.args
            grant,arg=result_queue.get(timeout=2)
            signals.clear()
            if timer_first=='revoke':
                initial=prefs
                save_preferences(replace(initial,permissions={**initial.permissions,'click':'Blocked'}))
                save_preferences(initial)
            grant(arg)
            completed,arg=result_queue.get(timeout=2)
            if timer_first=='revoke':
                completed(arg)
                sent_once.assert_not_called()
                assert not signals
                assert 'cancelled' in reports.call_args.args[0]
                continue
            assert signals==[True]
            if timer_first=='switch':
                # Invocation succeeded, but its queued callback no longer
                # owns the status, route label or control state.
                ctx['chat_epoch']+=1
                route_info.set('Replacement route')
                update('Replacement busy',True)
                try:
                    completed(arg)
                    watchdog(*timer_args)
                    sent_once.assert_not_called()
                    reports.assert_not_called()
                    assert status['text']=='Replacement busy' and route_info.get()=='Replacement route'
                    assert busy and str(field['state'])=='disabled'
                    provider.assert_called_once()
                finally:
                    route_info.set('')
                    update('Ready')
                continue
            clock.monotonic.return_value=2
            if timer_first:watchdog(*timer_args)
            completed(arg)
            if not timer_first:watchdog(*timer_args)
            sent_once.assert_called_once_with('Click sent')
            reports.assert_not_called()
            provider.assert_called_once()
    for phase in ('inspect','verify','invoke'):
        gate=threading.Event()
        started=threading.Event()
        attempts=[]
        def inspect(p):
            if phase=='inspect':started.set();gate.wait(3)
            return target
        def activate(p,t,confirmed,begin):
            if phase=='verify':started.set();gate.wait(3)
            if not begin():return False
            attempts.append(True)
            started.set();gate.wait(3)
            return True
        with patch.object(action_ui,'CLICK_SECONDS',.3),patch.object(actions,'window_info',inspect),patch.object(actions,'click',activate):
            run('Click that button');idle()
            assert started.is_set() and field['state']=='normal'
            assert ('outcome unknown' if phase=='invoke' else 'cancelled') in status['text']
            for _ in range(3):
                run('Click that button')
                assert not busy and 'still running' in status['text']
            update('New status');gate.set();pump(.4)
            assert status['text']=='New status' and len(attempts)==int(phase=='invoke')
    original=prefs
    def change_mode(key,mode):
        global prefs
        prefs=replace(original,permissions={**original.permissions,key:mode})
    # The local save confirmation is independent of the upload setting.
    # Verify the entire round trip with a synthetic screen, including
    # separate refusals of sharing and storage.
    for phrase in ('Take a screenshot but do not upload it','Save a screenshot locally',
                   'Take a screenshot but do not access the internet'):
        proposed=dict(command=proposal_for('save','',phrase,decision='confirm'))
        with patch.object(engine,'reply',return_value=proposed) as model, \
             patch.object(actions,'save_image',return_value=base/'screen.png') as save, \
             patch.object(action_ui,'_grab_image',return_value=fake) as grab, \
             patch.object(messagebox,'askyesno',return_value=True) as review:
            change_mode('look','Blocked')
            run(phrase);idle()
            model.assert_called_once()
            assert model.call_args.args[0]['local_screen'] is None and len(model.call_args.args)==1
            review.assert_called_once()
            assert 'Pictures' in review.call_args.args[1]
            grab.assert_called_once();save.assert_called_once()
            review.reset_mock();grab.reset_mock();save.reset_mock()
            change_mode('save','Blocked')
            run(phrase);idle()
            assert 'blocked' in status['text'].lower()
            prefs=original
            model.return_value=screen_reply('deny','local_only')
            run(phrase);idle()
            assert status['text']==actions.SCREEN_SKIPPED
            veto=phrase+'. Do not store it.'
            model.return_value=dict(command=proposal_for('save','',veto,decision='deny'))
            run(veto);idle()
            assert model.call_count==4 and field.get()==veto and 'skipped' in status['text'].lower()
            grab.assert_not_called();save.assert_not_called();review.assert_not_called()
    for diagnostic in ('Read my screen and explain the ‘No internet access’ error',
                       'Look at my screen and explain the “Offline” message'):
        with patch.object(engine,'reply',side_effect=[screen_reply('confirm'),screen_reply('deny','local_only')]) as model, \
             patch.object(messagebox,'askyesno',return_value=False) as confirm,patch.object(action_ui,'capture_hidden') as capture:
            run(diagnostic);idle()
            model.assert_called_once();confirm.assert_called_once();capture.assert_not_called()
            run(diagnostic+'. Do not use the cloud.');idle()
            assert status['text']==actions.SCREEN_SKIPPED and model.call_count==2
            confirm.assert_called_once();capture.assert_not_called()
    # Pause a real isolated child after OK, with a file marker in place of
    # UI Automation. Revocation must still terminate it before invocation.
    original_spawn=actions.isolated.spawn
    def hold_click(command,**kw):
        script="""import sys,time,pathlib
ready,release,invoked=map(pathlib.Path,sys.argv[1:])
sys.stdin.buffer.readline()
print('BEGIN',flush=True)
assert sys.stdin.buffer.readline()==b'OK\\n'
ready.touch()
while not release.exists():time.sleep(.01)
invoked.touch()
print('true',flush=True)"""
        child=original_spawn([sys._base_executable,'-I','-S','-c',script,str(granted),str(release),str(invoked)],**kw)
        children.append(child)
        return child
    def supervised(operation,*args):
        if operation=='inspect':return target
        return actions.isolated.run(operation,*args)
    for revoke in ('permission','chat'):
        granted,release,invoked=(base/(revoke+s) for s in ('-ready','-release','-called'))
        children=[]
        with patch.object(actions.isolated,'spawn',hold_click),patch.object(action_ui,'_uia_call',supervised):
            run('Click that button')
            deadline=time.monotonic()+3
            while not granted.exists() and time.monotonic()<deadline:pump(.04)
            assert granted.exists() and busy
            if revoke=='permission':change_mode('click','Blocked')
            else:
                chat_epoch+=1
                update('Replacement chat')
            try:
                assert children[0].wait(timeout=1) is not None
            finally:release.touch()
            if revoke=='chat':
                pump(.3)
                assert status['text']=='Replacement chat' and not action_ui._uia_slot.locked()
            else:
                idle()
                assert 'outcome unknown' in status['text']
            assert not invoked.exists()
        prefs=original
    def slow_launch(key,allowed):
        assert threading.current_thread()!=threading.main_thread()
        started.set()
        assert gate.wait(3)
        return real_launch(('Skydive',['test-only'],{}),allowed)
    for revoke in (False,True):
        started.clear();gate.clear()
        with patch.object(actions,'launch',slow_launch),patch.object(actions.subprocess,'Popen') as spawn:
            run('Open Skydive');pump(.15)
            assert busy and started.is_set()
            tick=Mock()
            root.after(15,tick);pump(.1)
            tick.assert_called_once()
            if revoke:change_mode('open','Blocked')
            gate.set();idle()
            assert spawn.call_count==int(not revoke)
            assert ('cancelled' if revoke else 'Launch requested') in status['text']
        prefs=original
    processes=[]
    popen=actions.spawn_guarded
    def slow_discovery(command,**kwargs):
        script="""import subprocess,sys,time
subprocess.Popen([sys.executable,'-I','-S','-c','import time;time.sleep(30)'],stdout=sys.stdout)
time.sleep(30)"""
        proc=popen([sys._base_executable,'-I','-S','-c',script],**kwargs)
        processes.append(proc)
        return proc
    launches=actions.launch.call_count
    with patch.object(actions,'discover_app',real_discover),patch.object(actions,'spawn_guarded',slow_discovery):
        run('Open Skydive')
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            children=psutil.Process(processes[0].pid).children() if processes else []
            if children:break
            pump(.04)
        assert busy and children and processes[0].poll() is None
        revoked=time.monotonic()
        change_mode('open','Blocked')
        idle()
        assert time.monotonic()-revoked<2 and processes[0].poll() is not None
        assert not any(child.is_running() for child in children)
        assert actions.launch.call_count==launches and 'cancelled' in status['text']
    prefs=original
    def before_invoke(p,t,confirmed,begin):
        started.set();gate.wait(3)
        if begin():attempts.append(True)
        return False
    gate.clear();started.clear();attempts.clear()
    with patch.object(actions,'click',before_invoke):
        run('Click that button');pump(.4)
        assert started.is_set()
        change_mode('click','Ask first')
        gate.set();idle()
        assert not attempts and 'cancelled' in status['text']
    prefs=original
    messagebox.askyesno.reset_mock()
    change_mode('note','Ask first')
    run('Add a note hello');idle()
    messagebox.askyesno.assert_called_once()
    assert not (base/'Documents'/'Type T'/'Notes.txt').exists()
    messagebox.askyesno.return_value=True
    run('Add a note hello');idle();assert (base/'Documents'/'Type T'/'Notes.txt').read_text().strip()=='hello'
    prefs=original
    def slow_folder(name):
        started.set();gate.wait(3)
        return base/name
    gate.clear();started.clear()
    with patch.object(actions,'folder',slow_folder):
        run('Add a note private',started.is_set)
        assert started.is_set() and busy
        change_mode('note','Blocked');gate.set();idle()
        assert 'cancelled' in status['text']
        assert (base/'Documents'/'Type T'/'Notes.txt').read_text().strip()=='hello'
    prefs=original
    with patch.object(actions,'append_note',side_effect=PermissionError()):
        run('Add a note retry later');idle()
        assert 'Could not save note' in status['text'] and field.get()=='Add a note retry later'
        assert all(str(widget['state'])=='normal' for widget in (field,send,mic,clear))
    # The filename dialog and inline shortcut must enforce identical limits
    # before a confirmation or worker can receive the term.
    for mode in ('Automatic','Ask first'):
        change_mode('find',mode)
        for term in ('x'*120,'x'*121,'foo\u200bbar'):
            for inline in (True,False):
                with patch.object(action_ui.simpledialog,'askstring',return_value=term) as ask_name, \
                     patch.object(messagebox,'askyesno',return_value=True) as approval, \
                     patch.object(actions,'search',return_value=([],False)) as search:
                    run('/find '+term if inline else '/find');idle()
                    assert ask_name.call_count==int(not inline)
                    assert not busy and str(field['state'])=='normal'
                    if term=='x'*120:
                        assert approval.call_count==int(mode=='Ask first')
                        search.assert_called_once_with(term,ANY,ANY)
                        app.grab_current().destroy()
                    else:
                        approval.assert_not_called()
                        search.assert_not_called()
                        assert 'Invalid' in status['text']
    prefs=original
    run('Find files named Notes');idle();assert app.grab_current();app.grab_current().destroy()
    dropdown=ms.ttk.Combobox(pet.chat,values=('One','Two'))
    dropdown.place(x=0,y=0)
    pump(.1)
    gate.clear()
    def pending_results(*args):
        gate.wait(3)
        return [],False
    with patch.object(actions,'search',pending_results):
        run('Find files named Notes')
        assert busy
        app.tk.call('ttk::combobox::Post',dropdown)
        try:
            pump(.1)
            owner=str(app.tk.call('grab','current',app))
            assert owner.startswith(str(dropdown)+'.')
            gate.set();idle()
            assert str(app.tk.call('grab','current',app))==owner
            assert field['state']=='normal' and 'Search finished' in status['text']
        finally:
            app.tk.call('ttk::combobox::Unpost',dropdown)
            dropdown.destroy()
    # Simulate the nested Tk event loop inside each modal. A result for A
    # must not start a second dialog or touch B's controls, even on cancel.
    def switch_during_dialog(answer):
        def modal(*args,**kwargs):
            switched=tk.BooleanVar(app,False)
            def replace_chat():
                global chat_epoch
                chat_epoch+=1
                update('Replacement sending',True)
                switched.set(True)
            app.after(0,replace_chat)
            app.wait_variable(switched)
            return answer
        return modal
    change_mode('find','Ask first')
    for filename,answer in ((True,None),(True,'Notes'),(False,False),(False,True)):
        with patch.object(action_ui.simpledialog,'askstring',side_effect=switch_during_dialog(answer)) as ask_name, \
             patch.object(messagebox,'askyesno',side_effect=switch_during_dialog(answer)) as approval, \
             patch.object(actions,'search') as search:
            action_ui.dispatch(globals(),('find','' if filename else 'Notes'))
            assert ask_name.call_count==int(filename) and approval.call_count==int(not filename)
            assert busy and status['text']=='Replacement sending'
            assert all(str(w['state'])=='disabled' for w in (field,send,mic,clear))
            search.assert_not_called()
            update('Ready')
    prefs=original
    def slow_search(arg,deadline,allowed):
        started.set();gate.wait(3)
        return [base/'private.txt'],False
    for expire_first in (False,True):
        gate.clear();started.clear()
        with patch.object(actions,'SEARCH_SECONDS',.32),patch.object(actions,'search',slow_search):
            run('Find files named Notes',started.is_set)
            assert started.is_set() and busy
            chat_epoch+=1
            update('Replacement search busy',True)
            if expire_first:pump(.4)
            gate.set();pump(.4)
            assert status['text']=='Replacement search busy' and busy and str(send['state'])=='disabled'
            assert not app.grab_current()
            update('Ready')
    gate.clear();started.clear()
    with patch.object(actions,'search',slow_search):
        run('Find files named Notes',started.is_set)
        assert started.is_set() and busy
        change_mode('find','Blocked');gate.set();idle()
        assert 'cancelled' in status['text'] and not app.grab_current()
    prefs=original
    sample=base/'Documents'/'Sample 日本.txt'
    sample.parent.mkdir(exist_ok=True)
    sample.touch()
    assert actions.search('日本')==([sample],False)
    for revoke in (False,True):
        gate.clear();started.clear()
        with patch.object(actions,'folder',slow_folder),patch.object(actions,'SEARCH_SECONDS',.35),patch.object(actions.isolated,'spawn') as child:
            run('Find files named Notes',started.is_set)
            assert started.is_set()
            if revoke:change_mode('find','Blocked')
            else:idle()
            gate.set();idle();pump(.2)
            child.assert_not_called()
            assert ('cancelled' if revoke else 'timed out') in status['text']
            assert not app.grab_current()
        prefs=original
    # Simulate enumeration stuck in a system call, even past the soft deadline.
    spawn=actions.isolated.spawn
    helpers=[]
    def stuck_child(argv,**kwargs):
        proc=spawn([argv[0],'-I','-S','-c','import time; time.sleep(30)'],**kwargs)
        helpers.append(proc)
        return proc
    with patch.object(actions,'SEARCH_SECONDS',1),patch.object(actions.isolated,'spawn',stuck_child):
        start=time.monotonic()
        try:
            try:actions.search('Notes')
            except TimeoutError:pass
            else:raise AssertionError('Blocked search should be terminated')
            assert time.monotonic()-start<3
            assert len(helpers)==1 and helpers[0].poll() is not None
        finally:
            for proc in helpers:
                if proc.poll() is None:proc.kill();proc.wait(timeout=2)
    for fail in (False,True):
        gate=threading.Event()
        released=threading.Event()
        def blocked(arg,deadline,allowed):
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
        def delayed(arg,deadline,allowed):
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
    run('Type in Notepad hello')
    change_mode('type','Blocked');idle()
    assert not actions.insert.called and 'cancelled' in status['text'] and typing_timer is None
    prefs=original
    workers.clear();beats.clear()
    completed=[]
    def find_editor():
        workers.append(threading.get_ident())
        return (1,2,44)
    def slow_insert(hwnd,*args):
        assert hwnd==2
        workers.append(threading.get_ident())
        time.sleep(1)
        return True
    def trace_status(*args,**kwargs):
        if kwargs.get('text')=='Text sent to Notepad':completed.append(threading.get_ident())
        return configure(*args,**kwargs)
    configure=status.config
    with patch.object(actions,'notepad_target',find_editor),patch.object(actions,'insert',real_insert), \
         patch.object(actions.user,'SendMessageTimeoutW',slow_insert), \
         patch.object(status,'config',trace_status):
        run('Type in Notepad hello')
        heartbeat();idle()
        assert beats.count(2)>=3 and len(workers)==2 and threading.get_ident() not in workers
        assert completed==[threading.get_ident()] and not field.get()
    # The active tab changes after Tk snapshots A but before the worker
    # verifies the current Notepad editor. Neither A nor B may receive text.
    snapshots=[]
    def snapshot():
        snapshots.append(threading.get_ident())
        return (1,2,44)
    def new_tab():
        assert snapshots==[threading.main_thread().ident]
        assert threading.current_thread()!=threading.main_thread()
        return (1,3,44)
    with patch.object(actions,'focus_snapshot',snapshot),patch.object(actions,'notepad_target',new_tab), \
         patch.object(actions,'insert',real_insert),patch.object(actions.user,'SendMessageTimeoutW') as edit:
        run('Type in Notepad hello');idle()
        edit.assert_not_called()
        assert 'Cancelled' in status['text'] and field.get()=='Type in Notepad hello'
    with patch.object(actions,'insert',return_value=None) as uncertain:
        run('Type in Notepad hello');idle()
        assert 'Check Notepad before retrying' in status['text']
        uncertain.assert_called_once()
    gate=threading.Event()
    started=threading.Event()
    def stalled(*args,**kwargs):
        started.set()
        gate.wait(4)
        return fake
    pet.show_chat();pump()
    windows=[pet.chat,pet.pet]
    opacity=[win.attributes('-alpha') for win in windows]
    messagebox.askyesno.return_value=False
    assert prefs.permissions['look']=='Automatic'
    # The model decides without receiving an image or OCR, even with an attached preview.
    with patch.object(action_ui,'capture_hidden') as capture, \
         patch.object(engine,'reply',return_value=screen_reply('deny','local_only')) as model, \
         patch.object(messagebox,'askyesno',return_value=True) as prompt:
        for request in ("Look at my screen but don't give the image to any other service",
                        'Read this window. Do not send anything.',
                        "I don't want the image to go outside my computer",
                        'Read my screen. No screen captures.',
                        'Read my screen. Don’t take or save screenshots.',
                        'Read my screen. Never access, save, or upload my display.',
                        'Read my screen. Do not save or capture it.',
                        "Read my screen. Don't use the cloud.",
                        "Look at my screen but do not use GPT",
                        'Read my screen without disclosing it to another provider',
                        'Look at my screen, but do not take a photo of it',
                        'Look at my screen, but do not take a screen shot',
                        'Look at my screen, but do not send anything over the internet',
                        "Look at my screen and don't send it to GPT",
                        'Look at my screen using only the local model',
                        'Look at my screen using exclusively my local OCR',
                        "Look at my screen but don't upload it",
                        'Look at my screen and do everything on this machine',
                        'Look at my screen and make sure it stays local',
                        'Read my screen and ensure all data remains private',
                        'Check my screen and handle everything on my laptop',
                        'Look at my screen and process it entirely on my computer',
                        'Look at my screen and process it on my computer, not remotely',
                        'Read my screen and analyze it exclusively on this machine',
                        'Look at my screen and ensure this must not be uploaded',
                        'Read my screen and avoid any remote processing',
                        "Look at my screen and I don't want the image to go outside my computer",
                        "Look at my screen and I don’t consent to that image going anywhere",
                        "Read my screen and we do not give you permission to pass it along",
                        'Check my screen and ensure nothing goes beyond this PC',
                        'Read my screen and keep my information from going outside my PC',
                        'Check my screen and make sure the preview stays inside this device',
                        'Read the screen and make sure no data leaves my machine',
                        'Analyze my screen and make sure the image does not go outside of my laptop',
                        'Please read my desktop. I do not authorize this image to go anywhere else.',
                        "Look at my screen and make sure it isn't uploaded",
                        "Look at my screen and make sure it isn’t uploaded",
                        'Check my screen and ensure the images aren’t shared.',
                        'Look at my screen and keep it off the internet',
                        'Read my screen and keep it OFF the network!',
                        'Check my screen and leave it out of the cloud',
                        'Read my screen and keep this away from social media',
                        "Look at my screen and don't put it on the web",
                        "Read my screen and don’t put it anywhere else",
                        'Check my screen and describe it without posting it anywhere',
                        'Analyze my screen and explain it without using the web',
                        'Can you see my desktop? No third parties.',
                        'Read my screen and DON’T upload it, please!',
                        'Check my screen and keep this local-only.',
                        'Look at my screen and use local OCR only',
                        'Look at my screen and describe it offline',
                        'Look at my screen and describe it off-line',
                        'Look at my screen and describe it off line',
                        'Look at my screen and process it only on my computer',
                        'Look at my screen and process it on this device only',
                        'Read my screen and run OCR exclusively on my laptop',
                        'Read the screen and make sure it stays on this PC',
                        'Analyze my screen and do it without sharing the image',
                        'Can you see my desktop? No cloud processing.',
                        'Do not look at my screen.'):
            model.reset_mock()
            run(request);idle()
            model.assert_called_once()
            data,=model.call_args.args
            assert data['text']==request and data['local_screen'] is None
            assert status['text']==actions.SCREEN_SKIPPED and not busy,request
            assert field.get()==request
        for decision in ('deny','hold','clarify'):
            model.return_value=screen_reply(decision)
            model.reset_mock()
            run('Look at my screen');idle()
            model.assert_called_once()
            assert status['text']==actions.SCREEN_SKIPPED
        model.return_value=screen_reply('deny','local_only')
        preview(fake)
        for request in ('Keep it on this device. No uploads.', 'Describe it off‑line.',
                        "Don't use the cloud.",'Do not use GPT',
                        'Make sure this remains local.',
                        'Do everything on this machine.',
                        'I do not want this going anywhere else.',
                        'Make sure the image doesn’t go off my computer.',
                        'Keep it off the web.',
                        'Do not put this on the web.',
                        'Process this only on my machine.'):
            model.reset_mock()
            run(request);idle()
            model.assert_called_once()
            data,=model.call_args.args
            assert data['text']==request and data['local_screen'] is None
            assert data['pending_screen']=='attached preview'
            assert shot is fake and status['text']==actions.SCREEN_SKIPPED
        preview(None)
        capture.assert_not_called()
        prompt.assert_not_called()
        assert not sent
    with patch.object(action_ui,'capture_hidden') as capture,patch.object(messagebox,'askyesno',return_value=False) as prompt, \
         patch.object(engine,'reply',return_value=screen_reply('confirm')) as model:
        action_ui.dispatch(globals(),('look','Read my screen, but ask me before sending the image'),confirm=True)
        model.assert_not_called()
        prompt.assert_called_once()
        capture.assert_not_called()
        for request in ('Look at my screen and explain why there is no signal',
                        "Look at my screen but don't give me advice",
                        'Explain the error on my computer',
                        'Read only the highlighted line',
                        "I don't understand the error on my screen",
                        "I don't recognize the icon outside the window",
                        "Explain how to turn off my computer",
                        "I don't want the app to crash",
                        'Explain this web page',
                        'Do you see the error on this machine?'):
            model.reset_mock();prompt.reset_mock()
            run(request);idle()
            model.assert_called_once()
            prompt.assert_called_once()
            capture.assert_not_called()
        prompt.reset_mock()
        prompt.return_value=True
        run("Look at my screen and don't change anything")
        prompt.assert_called_once()
        capture.assert_called_once()
        update('Ready')
    for command in ('type','note'):
        for value in ('::1',':coffee:',',item','text',':value'):
            assert actions.shortcut('/'+command+' '+value)==(command,value)
    change_mode('look','Ask first')
    with patch.object(action_ui,'capture_hidden') as capture,patch.object(messagebox,'askyesno',return_value=False) as prompt, \
         patch.object(engine,'reply',return_value=screen_reply('deny','local_only')) as model:
        for clause in ("make sure it isn't uploaded",'ensure it isn’t shared','make sure it wont be sent',
                       'process it only on this computer','keep it on this machine'):
            model.reset_mock()
            run('Look at my screen and '+clause);idle()
            model.assert_called_once()
            assert status['text']==actions.SCREEN_SKIPPED
        prompt.assert_not_called()
        model.return_value=screen_reply()
        run("Look at my screen. Why can't I connect to the internet?")
        prompt.assert_called_once()
        prompt.reset_mock()
        run('Look at my screen and only describe the desktop wallpaper')
        prompt.assert_called_once()
        for diagnostic in ("don't change anything","don't click on anything",
                           'tell me why the server is not responding','explain why the website is not loading',
                           'explain why my upload is not working'):
            prompt.reset_mock()
            run('Look at my screen and '+diagnostic)
            prompt.assert_called_once()
        capture.assert_not_called()
    prefs=original
    for key,command in [('look','Look at my screen'),('save','Take a screenshot')]:
        with patch.object(action_ui,'_grab_image') as grab:
            run(command)
            assert busy
            change_mode(key,'Blocked');idle()
            grab.assert_not_called()
            assert not sent and [win.attributes('-alpha') for win in windows]==opacity
            assert 'cancelled' in status['text']
        prefs=original
    with patch.object(messagebox,'askyesno',return_value=True), \
         patch.object(action_ui,'CAPTURE_SECONDS',.85),patch.object(action_ui,'_grab_image',side_effect=stalled) as grab:
        run('Look at my screen and open Rider');pump(.4)
        assert busy and started.is_set() and all(win.attributes('-alpha')==0 for win in windows)
        idle()
        assert 'timed out' in status['text'] and field['state']=='normal'
        assert [win.attributes('-alpha') for win in windows]==opacity
        for _ in range(2):
            run('Look at my screen and open Rider')
            assert not busy and 'still running' in status['text']
        assert grab.call_count==1
        update('New status');gate.set();pump(.35)
        assert not sent and status['text']=='New status'
    # A previous confirmation cannot survive revocation and re-enabling.
    ask_save=replace(original,permissions={**original.permissions,'save':'Ask first'})
    save_preferences(ask_save)
    gate.clear();started.clear()
    with patch.object(messagebox,'askyesno',return_value=True),patch.object(action_ui,'_grab_image',stalled),patch.object(actions,'save_image') as save:
        run('Take a screenshot');pump(.4)
        assert started.is_set()
        save_preferences(replace(original,permissions={**original.permissions,'save':'Blocked'}))
        save_preferences(ask_save)
        gate.set();pump(.4)
        assert 'cancelled' in status['text'] and not save.called
    save_preferences(original)
    for kind,request,mode in [('look','Look at my screen','Blocked'),('save','Take a screenshot','Ask first'),
                              ('look','Look at my screen',None)]:
        gate.clear();started.clear()
        with patch.object(action_ui,'_grab_image',stalled),patch.object(actions,'save_image') as save:
            run(request);pump(.4)
            assert started.is_set() and busy
            if mode:
                change_mode(kind,mode)
                gate.set();idle()
                assert 'cancelled' in status['text']
            else:
                chat_epoch+=1
                update('Replacement chat')
                run('Take a screenshot')
                assert 'still running' in status['text'] and not busy and str(send['state'])=='normal'
                update('Replacement busy',True)
                gate.set()
                deadline=time.monotonic()+2
                while capturing() and time.monotonic()<deadline:pump(.04)
                assert not capturing() and not globals().get('_capture_pending')
                assert busy and str(send['state'])=='disabled' and status['text']=='Replacement busy'
                update('Ready')
            assert not sent and not save.called
            assert [win.attributes('-alpha') for win in windows]==opacity
        prefs=original
    with patch.object(messagebox,'askyesno',return_value=True) as consent:
        run('Look at my screen and open Rider');pump(.55);idle()
        consent.assert_called_once()
    assert sent==[('Look at my screen and open Rider',(120,80))] and actions.launch.call_count==1
    assert not field.get()
    stop()
    for k in ('open','copy'):
        save_preferences(replace(prefs,permissions={**actions.defaults(),k:'Blocked'}))
        run('Ask Skydive to check the layout')
        assert actions.launch.call_count==copied.call_count==1
    save_preferences(replace(prefs,permissions=actions.defaults()))
    messagebox.askyesno.return_value=True
    run('Ask Skydive to check the layout');idle()
    actions.launch.assert_called_with('skydive',ANY)
    copied.assert_called_with('check the layout')
    assert actions.launch.call_count==2 and len(sent)==1
    task='Ask Skydive to keep this task for retry'
    copied.reset_mock()
    def delayed_launch(name,allowed):
        assert threading.get_ident()!=threading.main_thread().ident
        started.set();gate.wait(3)
        return name
    completed_handoff=threading.Event()
    original_worker=worker
    def track_handoff(fn,done,*args,**kwargs):
        if kwargs.get('cue')!='work':return original_worker(fn,done,*args,**kwargs)
        def complete(result):
            done(result)
            completed_handoff.set()
        return original_worker(fn,complete,*args,**kwargs)
    with patch.object(actions,'discover_app',delayed_launch),patch.object(sys.modules[__name__],'worker',track_handoff):
        for revoke in ('copy','open',None):
            prefs=original
            gate.clear();started.clear()
            completed_handoff.clear()
            run(task,started.is_set);assert started.is_set()
            if revoke:change_mode(revoke,'Blocked')
            else:
                chat_epoch+=1
                update('Replacement busy',True)
            gate.set()
            if revoke:
                idle()
                assert 'cancelled' in status['text']
            else:
                deadline=time.monotonic()+3
                while not completed_handoff.is_set() and time.monotonic()<deadline:pump(.02)
                assert completed_handoff.is_set()
                assert busy and status['text']=='Replacement busy' and str(send['state'])=='disabled'
                update('Ready')
            root.clipboard_clear.assert_not_called()
            copied.assert_not_called()
    save_preferences(replace(prefs,permissions=actions.defaults()))
    actions.launch.reset_mock()
    for failure in (False,True):
        with refused_clipboard(failure):
            run(task);idle()
            assert 'Could not copy' in status['text'] and field.get()==task
            actions.launch.assert_not_called()
    copied.reset_mock()
    run(task);idle()
    copied.assert_called_once_with('keep this task for retry')
    actions.launch.assert_called_once_with('skydive',ANY)
    copied.reset_mock()
    actions.launch.side_effect=FileNotFoundError()
    run(task);idle()
    assert 'Task copied' in status['text'] and 'Could not open Skydive' in status['text']
    copied.assert_called_once_with('keep this task for retry')
    root.clipboard_clear.assert_not_called()
    root.clipboard_append.assert_not_called()
    assert field.get()==task and str(field['state'])=='normal'
    assert not actions.shortcut('Do not open Rider') and not actions.shortcut('What does take a screenshot mean?')
    print('PASS: all permissions, commands, local files, no command recursion')
finally:close()
