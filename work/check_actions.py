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
actions.window_info=Mock(return_value=(1,2,3,'Test window'))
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
    for k,v in actions.ACTIONS.items():
        assert actions.parse(v[2])[0]==k,(k,v)
        run(v[2]);assert 'blocked' in status['text']
    last_reply='Sample reply'
    for mode in ('Ask first','Automatic'):
        save_preferences(replace(prefs,permissions=dict.fromkeys(actions.ACTIONS,mode)))
        if mode=='Ask first':
            for k,v in actions.ACTIONS.items():run(v[2])
            assert messagebox.askyesno.call_count==len(actions.ACTIONS)
            assert not actions.launch.called and not actions.volume.called and not actions.click.called
            assert not root.clipboard_clear.called and not action_ui.ImageGrab.grab.called and not sent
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
    run('Turn down the volume');actions.volume.assert_called_once_with('down')
    run('Click that button');pump(.3);assert actions.click.called
    run('Add a note hello');idle();assert (base/'Documents'/'Type T'/'Notes.txt').read_text().strip()=='hello'
    with patch.object(actions,'append_note',side_effect=PermissionError()):
        run('Add a note retry later');idle()
        assert 'Could not save note' in status['text'] and field.get()=='Add a note retry later'
        assert all(str(widget['state'])=='normal' for widget in (field,send,mic,clear))
    run('Find files named Notes');pump(.35);assert app.grab_current();app.grab_current().destroy()
    run('Type in Notepad hello');escape();assert not actions.insert.called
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
