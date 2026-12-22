from pathlib import Path
from types import SimpleNamespace
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
class Input:
    def __init__(self,**kw):self.callback=kw['callback']
    def start(self):pass
    def stop(self):pass
    def close(self):pass
sd.query_devices=lambda **kw:dict(default_samplerate=24000)
sd.RawInputStream=Input
sent=[]
submit=lambda *a:sent.append(field.get())
def change(name):
    win=preferences()
    radio=next(w for w in widgets(win) if isinstance(w,tk.Radiobutton) and w['value']==name)
    radio.invoke();click(win,'Save')
    idle()
    assert ms.load().speech_model==name==engine.speech_name
def say(text):
    engine.whisper=SimpleNamespace(transcribe=lambda *a,**k:([SimpleNamespace(text=text)],None))
    field.delete(0,'end');record();record();idle();pump()
try:
    print('Starting model',engine.speech_name)
    change('base.en')
    if Path('speech-small.en/model.bin').exists():change('small.en')
    for text in ('P S L','BSR','BSL','VSL','What about B.S.R.?'):
        say(text)
        assert not sent and field.get()==text and 'Did you mean VSR' in pet.note['text']
        pet.note.event_generate('<Button-1>',x=4,y=4);pump(.1)
        assert 'VSR' in field.get() and not sent
    say('What about V S R?')
    assert sent==['What about VSR?']
    say('Open Rider')
    assert sent[-1]=='Open Rider'
    print('PASS: selection, persistence, editable alternatives, normal speech')
finally:close()
