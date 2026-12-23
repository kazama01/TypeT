import mic_settings as ms,tempfile
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
scratch=tempfile.TemporaryDirectory()
ms.FILE=Path(scratch.name)/'config.json'
assert ms.load()==ms.Settings()
legacy=ms.asdict(ms.Settings(cloud_voice=True,vocabulary='PrivateProject'))
del legacy['cloud_vocabulary']
ms.FILE.write_text(ms.json.dumps(legacy))
assert ms.load().cloud_voice and not ms.load().cloud_vocabulary
ms.FILE.write_text(ms.json.dumps(dict(legacy,cloud_vocabulary='false')))
assert not ms.load().cloud_vocabulary
for field_name,invalid in [('key','F13'),('key',None),('mods',0),('mods',None)]:
    data=ms.asdict(ms.Settings(enabled=True,mods=2,key='F9',cloud_voice=True,auto_send=True))
    if invalid is None:del data[field_name]
    else:data[field_name]=invalid
    ms.FILE.write_text(ms.json.dumps(data))
    recovered=ms.load()
    assert not recovered.enabled and not recovered.register(lambda:None).active
for key in ('live_scale','manual_scale'):
    ms.FILE.write_text(ms.json.dumps({**ms.asdict(ms.Settings()),key:75.0}))
    warnings=[]
    assert type(getattr(ms.load(warnings.append),key)) is int and warnings
for content in ('{','{}','null','{"permissions":false}','{"enabled":false}'):
    ms.FILE.write_text(content)
    warnings=[]
    recovered=ms.load(warnings.append)
    assert warnings and set(recovered.permissions.values())=={'Blocked'}
    assert not recovered.enabled and not recovered.auto_send and recovered.idle_mode=='Off' and recovered.web_mode=='Blocked'
ms.FILE.write_text('{"permissions":{"save":"Blocked","copy":"Ask first"},"pause":-1,"auto_send":false}')
recovered=ms.load()
assert recovered.permissions['save']=='Blocked' and recovered.permissions['copy']=='Ask first'
assert not recovered.auto_send and recovered.pause==900
ms.Settings(enabled=False)
ms.FILE.write_text(ms.json.dumps(ms.asdict(ms.Settings(enabled=False))))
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
    with patch.object(ms.MicKey,'cleanup_pending',return_value=True),patch.object(ms,'apply') as apply:
        next(c for c in widgets(w) if isinstance(c,tk.Checkbutton) and c['text']=='Enable global shortcut').invoke()
        next(c for c in widgets(w) if isinstance(c,tk.Button) and c['text']=='Save').invoke()
        assert w.winfo_exists()
        timers=set(app.tk.call('after','info'))
        w.destroy()
        assert timers-set(app.tk.call('after','info'))
        pump(.12);apply.assert_not_called()
    w=preferences();pump()
    print('settings',w.winfo_geometry(),w.winfo_screenwidth(),w.winfo_screenheight())
    assert w.grab_current()==w
    for c in widgets(w):
        if isinstance(c,tk.Checkbutton) and c['text'] in ['Enable global shortcut','Send after transcription']:c.invoke()
    combos=[c for c in widgets(w) if isinstance(c,ms.ttk.Combobox)]
    combos[0].set('F9');combos[1].set('1.5 s')
    next(c for c in widgets(w) if isinstance(c,ms.ttk.Notebook)).select(1)
    combos[3].current(1);combos[4].current(1)
    beats=[]
    with patch.object(ms.MicKey,'cleanup_pending',return_value=True) as pending:
        w.after(20,lambda:beats.append(True))
        click(w,'Save')
        assert beats and w.winfo_exists() and not hotkey.active
        pending.return_value=False
        pump(.2)
    assert not w.winfo_exists()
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
    # Simulate starting with a shortcut already owned by another process.
    inactive=prefs.register(lambda:None)
    assert not inactive.active
    restricted=replace(prefs,permissions={**prefs.permissions,'save':'Blocked'})
    inactive=ms.apply(inactive,restricted,lambda:None)
    assert not inactive.active and ms.load()==restricted and 'busy' in restricted.hint(inactive)
    inactive.close()
    w=preferences()
    switches=[c for c in widgets(w) if isinstance(c,tk.Checkbutton)]
    voice=next(c for c in switches if c['text'].startswith('GPT-Transcribe'))
    share=next(c for c in switches if 'vocabulary hints' in c['text'])
    assert share['state']=='disabled'
    voice.invoke();share.invoke();click(w,'Save')
    assert ms.load().cloud_vocabulary and ms.load().cloud_voice
    w=preferences()
    next(c for c in widgets(w) if isinstance(c,tk.Checkbutton) and c['text'].startswith('GPT-Transcribe')).invoke()
    click(w,'Save')
    assert not ms.load().cloud_vocabulary and not ms.load().cloud_voice
    w=preferences();click(w,'Defaults');click(w,'Cancel');assert prefs.key=='F9'
    save_preferences(replace(prefs,enabled=False));assert not old.active
    pet.settings();pump();w=preferences();click(w,'Cancel')
    print('full',app.winfo_geometry())
    from PIL import ImageDraw,ImageFont
    from text_reader import TextReader,OcrEngine,fit_for_ocr
    reader=TextReader(threading.Event());reader.start()
    limit=OcrEngine.max_image_dimension
    wide=Image.new('RGB',(limit+1,320),'white')
    assert fit_for_ocr(wide).size==(limit,round(320*limit/(limit+1)))
    assert reader.describe(wide).startswith('Screen text')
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
