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
def submit(*,auto_sent):
    assert auto_sent
    sent.append(field.get())
def change(name):
    previous=engine.whisper
    win=preferences()
    radio=next(w for w in widgets(win) if isinstance(w,tk.Radiobutton) and w['value']==name)
    radio.invoke();click(win,'Save')
    idle()
    assert ms.load().speech_model==name==engine.speech_name
    if previous is not engine.whisper:assert previous.proc is None
def say(text):
    engine.whisper=SimpleNamespace(transcribe=lambda *a,**k:([SimpleNamespace(text=text)],None))
    field.delete(0,'end');record();record();idle();pump()
def verify_cloud():
    import io
    from unittest.mock import create_autospec,patch,AsyncMock,ANY
    from openai.resources.audio.transcriptions import AsyncTranscriptions
    from inspect import unwrap
    cloud=replace(ms.Settings(),cloud_voice=True,vocabulary='PrivateProject, Unity')
    buf=io.BytesIO(b'test')
    result=SimpleNamespace(text='Unity',usage=SimpleNamespace(seconds=1))
    with patch.object(routing,'configured_key',return_value='test'), \
         patch.object(routing,'transcription_client') as client, \
         patch.object(routing.spending.audio_writes,'submit'), \
         patch.object(engine,'transcribe',return_value='local') as local:
        api=client.return_value.__aenter__.return_value.audio.transcriptions
        api.create=create_autospec(unwrap(AsyncTranscriptions.create),return_value=result).__get__(api,AsyncTranscriptions)
        assert engine.recognize(buf,cloud)==('Unity','GPT-Transcribe')
        assert not {'keywords','prompt'} & api.create.call_args.kwargs.keys()
        shared=replace(cloud,cloud_vocabulary=True)
        assert engine.recognize(buf,shared)==('Unity','GPT-Transcribe')
        assert 'Unity' in api.create.call_args.kwargs['keywords']
        prompts=[]
        async def legacy(*,model,file,timeout,prompt=None):
            prompts.append(prompt)
            return result
        api.create=legacy
        assert engine.recognize(buf,cloud)==('Unity','GPT-Transcribe')
        assert engine.recognize(buf,shared)==('Unity','GPT-Transcribe')
        assert prompts==[None,cloud.vocabulary]
        local.assert_not_called()
        for missing in ({},{'text':None},{'text':42},{'text':'   '}):
            buf.seek(0,2)
            api.create=AsyncMock(return_value=SimpleNamespace(usage=result.usage,**missing))
            text,source=engine.recognize(buf,cloud)
            assert text=='local' and 'Local fallback' in source and buf.tell()==0
            local.assert_called_with(buf,cloud.vocabulary,engine.whisper,ANY)
        conflict=RuntimeError()
        conflict.status_code=409
        for exc,reason in ((TypeError(),'settings'),(TimeoutError(),'temporarily'),(conflict,'temporarily')):
            buf.seek(0,2)
            async def failed(*,model,file,timeout,prompt=None):raise exc
            api.create=AsyncMock(side_effect=failed)
            local.reset_mock()
            routing.spending.audio_writes.submit.reset_mock()
            text,source=engine.recognize(buf,cloud)
            api.create.assert_awaited_once()
            local.assert_called_once()
            routing.spending.audio_writes.submit.assert_not_called()
            assert text=='local' and reason in source and buf.tell()==0
            local.assert_called_with(buf,cloud.vocabulary,engine.whisper,ANY)
    def fake_model(name):
        return SimpleNamespace(transcribe=lambda *a,**kw:([SimpleNamespace(text=name)],None))
    first,second=fake_model('first'),fake_model('second')
    async def switch_during_request(**kwargs):
        engine.select_speech('base.en')
        raise TimeoutError()
    with patch.object(engine,'whisper',first),patch.object(engine,'speech_name','small.en'), \
         patch.object(engine,'WhisperModel',return_value=second), \
         patch.object(routing,'configured_key',return_value='test'),patch.object(routing,'transcription_client') as client:
        client.return_value.__aenter__.return_value.audio.transcriptions.create=switch_during_request
        recognized,source=engine.recognize(buf,cloud)
        assert recognized=='first' and 'Local fallback' in source
        assert engine.recognize(buf,replace(cloud,cloud_voice=False))==('second','base.en')
try:
    for failure in ('stop','close'):
        for cancel in (True,False):
            record()
            with patch.object(stream,failure,side_effect=OSError('lost device')),patch.object(engine,'recognize') as recognize:
                record(cancel=cancel)
                assert stream is None and not busy and str(field['state'])=='normal'
                recognize.assert_not_called()
    original_prefs=prefs
    for phase in ('record','decode'):
        prefs=replace(original_prefs,auto_send=False)
        field.delete(0,'end')
        with patch.object(engine,'recognize',return_value=('Review me','local')):
            record()
            if phase=='record':prefs=replace(prefs,auto_send=True)
            record()
            prefs=replace(prefs,auto_send=True)
            idle()
        assert not sent and field.get()=='Review me',phase
    field.delete(0,'end')
    save_preferences(replace(original_prefs,auto_send=True))
    with patch.object(engine,'recognize',return_value=('Keep this draft','local')):
        record();record()
        # Tk has not consumed the transcription completion yet.
        save_preferences(replace(prefs,auto_send=False))
        save_preferences(replace(prefs,auto_send=True))
        idle()
        assert not sent and field.get()=='Keep this draft'
    field.delete(0,'end')
    save_preferences(original_prefs)
    verify_cloud()
    print('Starting model',engine.speech_name)
    from unittest.mock import patch
    with patch.object(engine,'select_speech',side_effect=[FileNotFoundError(),None]) as select:
        engine.start_speech('base.en')
        assert [call.args[0] for call in select.call_args_list]==['base.en','small.en']
        assert select.call_args_list[0].kwargs['ticket']==select.call_args_list[1].kwargs['ticket']
    # A newer selection wins even if the original startup load fails late.
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    started,release=Event(),Event()
    selected=object()
    def slow_start(name,*,ticket):
        if not started.is_set():
            started.set()
            assert release.wait(4) and ticket.is_set()
            raise FileNotFoundError()
        return selected
    with patch.object(engine,'speech_name',None),patch.object(engine,'whisper',None), \
         patch.object(engine,'prepare_speech',side_effect=slow_start) as prepare,ThreadPoolExecutor(1) as pool:
        startup=pool.submit(engine.start_speech,'base.en')
        try:
            assert started.wait(3)
            assert engine.select_speech('base.en')
        finally:release.set()
        startup.result(4)
        assert engine.speech_name=='base.en' and engine.whisper is selected and prepare.call_count==2
    other='base.en' if engine.speech_name=='small.en' else 'small.en'
    original=ms.FILE.read_bytes()
    with patch.object(engine,'prepare_speech',side_effect=FileNotFoundError):
        save_preferences(replace(prefs,speech_model=other));idle()
        assert ms.FILE.read_bytes()==original and prefs.speech_model==engine.speech_name!=other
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
