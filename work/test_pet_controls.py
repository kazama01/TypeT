from pathlib import Path
import tempfile
tmp=tempfile.TemporaryDirectory()
src=Path('desktop.py').read_text(encoding='utf8').replace('memory=Memory()', 'memory=Memory(Path(tmp.name)/"test.db")').replace('app.mainloop()','')
from unittest.mock import Mock
exec(src.replace('duck=audio_duck.Ducking()', 'duck=Mock()'))
def pump(t=.2):
    until=time.monotonic()+t
    while time.monotonic()<until:app.update();time.sleep(.015)
def idle():
    start=time.monotonic()
    while busy:
        pump(.1);assert time.monotonic()-start<20
idle()
print('READY',pet.active,pet.pet.winfo_geometry(),pet.chat.winfo_geometry(),pet.entry['state'],flush=True)
def fake(data,image=None,on_text=None):
    assert data['text']=='hello'
    on_text(dict(ja='こんにちは。今日も一緒に頑張りましょう。',en="Hello! Let’s do our best together today."))
    return dict(ja='こんにちは。',en='Hello!',audio=Path('47-0.wav').read_bytes())
engine.reply=fake;sd.play=lambda *args:None
pet.hide_chat();pump();assert not pet.chat.winfo_ismapped()
pet.enter(None);pump();assert pet.chat.winfo_ismapped()
pet.focus();pump(.35);print('focus',app.focus_get(),flush=True)
pet.entry.insert(0,'hello');pet.entry.event_generate('<Return>');pump(.3);idle()
assert len(memory.chats())==1
print('subtitle',pet.en['text'],flush=True)
pet.x=650;pet.y=300;pet.position();pump()
assert pet.chat.winfo_x()<pet.x
pet.x=75;pet.position();pump()
assert pet.chat.winfo_x()>pet.x
pet.settings();pump();print('settings',app.state(),app.winfo_geometry(),flush=True)
assert app.winfo_ismapped() and not pet.pet.winfo_ismapped()
pet.show();pump();assert pet.pet.winfo_ismapped()
print('pet',pet.chat.winfo_geometry(),pet.pet.winfo_geometry(),flush=True)

from types import SimpleNamespace
pet.pref=Path(tmp.name)/'pet.json'
pet.down(SimpleNamespace(x_root=100,y_root=330))
pet.move(SimpleNamespace(x_root=200,y_root=355));pet.release(SimpleNamespace(widget=pet.avatar))
assert pet.x==175 and pet.y==325 and pet.pref.exists()
pet.resize(130);pump();assert pet.pet.winfo_height()==130
pet.settings();pump()
vision_mode.set('Text only')
ImageGrab.grab=lambda **kw:Image.open('fake.png')
livebtn.invoke();pump(.8);assert live is not None
pet.show();pump()
assert live and pet.badge.winfo_ismapped()
pet.hide_chat();pump();assert pet.badge.winfo_ismapped()
pet.badge.event_generate('<Button-1>');pump()
assert not live and not pet.badge.winfo_ismapped()
print('Drag, resize, live indicator, stopping while collapsed passed')
close();tmp.cleanup()
