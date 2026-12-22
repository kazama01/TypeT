from pathlib import Path
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
from unittest.mock import Mock
from PIL import Image
base=Path(scratch.name)
actions.folder=lambda name:base/name
ImageGrab.grab=Mock(return_value=Image.new('RGB',(1280,800),'gray'))
sd.play=Mock()
try:
    pet.settings();pump()
    live=threading.Event()
    scene=('stale summary',time.monotonic())
    sync_live()
    assert str(screen['state'])=='normal'
    screen.invoke();pump(.55)
    assert shot and send['text']=='Send + screen'
    field.insert(0,'draft text')
    save_screen();idle()
    assert field.get()=='draft text' and len(list(base.rglob('*.png')))==1
    engine.reply=Mock(return_value=dict(audio=Path('47-0.wav').read_bytes(),ja='はい。',en='Test'))
    submit();idle()
    assert engine.reply.call_args.args[1] and not engine.reply.call_args.args[0]['local_screen']
    assert shot is None and live is not None
    stop();end_live();pet.show()
    pet.menu.invoke('Save screenshot');pump(.6);idle()
    assert len(list(base.rglob('*.png')))==2
    def request(data,**kw):return dict(command=dict(action='save',argument=''))
    engine.reply=request
    pet.entryvar.set('Remember this moment as a picture');pet.send_text();idle()
    assert len(list(base.rglob('*.png')))==3
    prefs=replace(prefs,permissions={**prefs.permissions,'save':'Blocked'})
    pet.entryvar.set('Save it for me');pet.send_text();idle()
    assert 'blocked' in status['text'] and len(list(base.rglob('*.png')))==3
    print('PASS: preview with vision, menu, save, permissions and model routing')
finally:close()
