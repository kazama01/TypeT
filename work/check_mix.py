from pathlib import Path
exec(Path('test_pet_controls.py').read_text(encoding='utf8').split('def fake(')[0])
sd.play=lambda *args:None
parts=[dict(ja='不具合、直ったんですね。',en='Fixed.',delivery='calm'),dict(ja='おめでとうございます。',en='Congrats.',delivery='relaxed'),dict(ja='おやすみなさい。',en='Good night.',delivery='whisper')]
engine.reply=lambda data,image=None,on_text=None:engine.render_reply(parts,on_text)
pet.entryvar.set('Done');pet.send_text();idle()
assert len(memory.turns(memory.chat))==1 and memory.turns(memory.chat)[0]['en']=='Fixed. Congrats. Good night.'
pump(.35);assert en['text']=='Fixed.'
stop();assert en['text']=='Fixed. Congrats. Good night.'
pump(.45);play()
seen=set();t=time.monotonic()
while speech and time.monotonic()-t<9:
    pump(.035)
    if speech:
        if en['text'] not in seen:print(en['text'],voice_label['text'],round(time.monotonic()-t,2))
        seen.add(en['text'])
assert all(p['en'] in seen for p in parts)
assert en['text']=='Fixed. Congrats. Good night.' and speech is None
assert len(memory.turns(memory.chat))==1
print('PASS')
close();tmp.cleanup()
