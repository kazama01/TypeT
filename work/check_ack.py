from pathlib import Path
exec(Path('check_preferences.py').read_text(encoding='utf8').split('def widgets')[0])
from unittest.mock import Mock,patch
sd.play=Mock()
started=threading.Event()
release=threading.Event()
def fake(data,image=None,on_text=None):
    if data.get('commands'):
        return dict(command=dict(action=kind,argument='Unity releases' if kind=='web' else 'Unity crashed.',intent='direct',evidence=data['text'],decision='proceed',reference=None))
    started.set()
    assert release.wait(10)
    return dict(audio=Path('47-0.wav').read_bytes(),ja='はい。',en='Answer',route='Test',findings='Details')
engine.reply=fake
try:
    assert set(acknowledgments)=={'web','work','astra','idle'}
    for pool in acknowledgments.values():
        lines=[pool.next()['ja'] for _ in range(80)]
        assert all(a!=b for a,b in zip(lines,lines[1:]))
        assert all(len(set(lines[i:i+8]))==8 for i in range(0,len(lines),8))
    for i,(request,kind) in enumerate([('Search online for Unity releases.','web'),('Unity crashed. Ask Astra to explain this.','astra')]):
        old=audio
        with patch.object(messagebox,'askyesno',return_value=True) as consent:
            pet.entryvar.set(request);pet.send_text();pump(.15)
            consent.assert_called_once()
        assert started.is_set() and not busy and speech and astra_pending
        assert en['text']==acknowledgments[kind].last['en'] and before_cue and audio is old
        assert len(memory.turns(memory.chat))==i
        print(kind,en['text'],repr(ja['text']),round(speech.duration,2))
        pet.entryvar.set('draft')
        release.set();pump(.15)
        assert before_cue and astra_pending
        assert len(memory.turns(memory.chat))==i
        if kind=='astra':stop()
        end=time.monotonic()+6
        while astra_pending and time.monotonic()<end:pump(.1)
        assert speech and not before_cue and en['text']=='Answer'
        assert field.get()=='draft' and len(memory.turns(memory.chat))==i+1
        stop();release.clear();started.clear()
    update('Working',True)
    worker(lambda:release.wait(5),lambda _:update('Done'),cue='work')
    pump(1.13);assert before_cue and busy
    release.set();pump(3.5)
    assert not busy and not before_cue and status['text']=='Done' and en['text']=='Answer'
    assert sd.play.call_count==5
    print('PASS')
finally:close()
