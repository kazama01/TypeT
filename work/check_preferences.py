import mic_settings as ms,tempfile
from pathlib import Path
from dataclasses import replace
scratch=tempfile.TemporaryDirectory()
ms.FILE=Path(scratch.name)/'config.json'
ms.Settings(enabled=False)
ms.FILE.write_text('{"enabled":false}')
exec(Path('test_pet_controls.py').read_text(encoding='utf8').split('def fake(')[0])
def widgets(w):
    for child in w.winfo_children():
        yield child
        yield from widgets(child)
def click(w,text):
    next(c for c in widgets(w) if isinstance(c,tk.Button) and c['text']==text).invoke()
    pump(.12)
try:
    w=preferences();pump()
    print('settings',w.winfo_geometry(),w.winfo_screenwidth(),w.winfo_screenheight())
    assert w.grab_current()==w
    for c in widgets(w):
        if isinstance(c,tk.Checkbutton) and c['text'] in ['Enable global shortcut','Send after transcription']:c.invoke()
    combos=[c for c in widgets(w) if isinstance(c,ms.ttk.Combobox)]
    combos[0].set('F9');combos[1].set('1.5 s')
    next(c for c in widgets(w) if isinstance(c,ms.ttk.Notebook)).select(1)
    combos[3].current(1);combos[4].current(1)
    click(w,'Save')
    assert hotkey.active and prefs.key=='F9' and prefs.pause==1500 and not prefs.auto_send
    assert prefs==ms.load() and prefs.live_scale==75 and prefs.manual_scale==100
    old=hotkey
    blocked=ms.Settings(key='F8').register(lambda:None)
    try:
        try:save_preferences(replace(prefs,key='F8'))
        except ValueError:pass
        else:raise AssertionError('expected conflict')
        assert old.active and prefs.key=='F9' and prefs==ms.load()
    finally:blocked.close()
    w=preferences();click(w,'Defaults');click(w,'Cancel');assert prefs.key=='F9'
    save_preferences(replace(prefs,enabled=False));assert not old.active
    pet.settings();pump();w=preferences();click(w,'Cancel')
    print('full',app.winfo_geometry())
    from PIL import ImageDraw,ImageFont
    from text_reader import TextReader
    reader=TextReader(threading.Event());reader.start()
    for pct in (50,75,100,0):
        img=Image.new('RGB',(2880,1800),'#222222')
        ImageDraw.Draw(img).text((60,100),'Unity Error CS0103 PlayerController.cs line 42',fill='white',font=ImageFont.truetype('consola.ttf',15))
        im=capture_size(img,pct)
        txt=reader.describe(im)
        print(pct,im.size,txt)
        if pct==100:assert 'Unity' in txt and '42' in txt
    reader.close()
    ImageGrab.grab=lambda **kw:Image.new('RGB',(1200,800),'#222222')
    vision_mode.set('Text only')
    toggle_live();pump(1)
    assert latest[0].size==(900,600) and scene
    save_preferences(replace(prefs,live_scale=100,enlarge_text=True))
    pump(1)
    assert latest[0].size==(1200,800) and scene
    toggle_live()
    assert ms.load().enlarge_text
    print('PASS')
finally:close()
