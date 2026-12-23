"""Offline consent and speech-selection races using only synthetic data."""
from pathlib import Path
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
from unittest.mock import Mock,patch
from types import SimpleNamespace

def test_models():
    old=object()
    started=threading.Event()
    resume=threading.Event()
    outcomes=[]
    def load(*a,**kw):
        started.set()
        assert resume.wait(4)
        return object()
    with patch.object(engine,'speech_name','small.en'),patch.object(engine,'whisper',old), \
         patch.object(engine,'WhisperModel',load):
        worker=threading.Thread(target=lambda:outcomes.append(engine.select_speech('base.en')))
        worker.start()
        assert started.wait(3)
        engine.select_speech('small.en')
        resume.set();worker.join(3)
        assert outcomes==[False] and engine.speech_name=='small.en' and engine.whisper is old

def test_pending_settings():
    shared=replace(prefs,cloud_voice=True,permissions={**prefs.permissions,'look':'Automatic','note':'Automatic'})
    save_preferences(shared)
    started=threading.Event()
    release=threading.Event()
    def prepare(name,*,ticket):
        started.set()
        assert release.wait(5)
        raise OSError('synthetic model unavailable')
    target='base.en' if shared.speech_model!='base.en' else 'small.en'
    update_settings=replace(shared,speech_model=target,cloud_voice=False,
                            permissions={**shared.permissions,'look':'Blocked','note':'Blocked'})
    def assert_revoked():
        assert cloud_generation!=consent and not action_ui.authorized(globals(),grant,('look',),True)
        assert cancel.called
    with patch.object(engine,'speech_name',shared.speech_model),patch.object(engine,'prepare_speech',prepare), \
         patch.object(engine,'cancel_cloud_transcription') as cancel:
        for waiting in (False,True):
            consent=cloud_generation
            grant=action_ui.generation(globals(),('look',))
            cancel.reset_mock();started.clear();release.clear()
            try:
                if waiting:
                    with actions.output_commits['note']:
                        save_preferences(update_settings)
                        assert_revoked()
                        assert not started.is_set()
                    pump(.15)
                else:save_preferences(update_settings)
                assert started.wait(2)
                assert_revoked()
            finally:release.set()
            idle()
            assert prefs==shared

def test_model_ownership():
    other='base.en' if prefs.speech_model=='small.en' else 'small.en'
    new=replace(prefs,speech_model=other,cloud_voice=False)
    jobs=[]
    with patch.object(engine,'prepare_speech',side_effect=OSError()), \
         patch.object(messagebox,'showwarning') as warning, \
         patch.dict(globals(),prefs=replace(prefs,cloud_voice=True),worker=lambda fn,done:jobs.append((fn,done))):
        save_preferences(new)
        first=engine.speech_generation
        save_preferences(new)
        assert first.is_set() and len(jobs)==2 and busy
        jobs[0][1](jobs[0][0]())
        assert busy and 'Loading' in status['text']
        warning.assert_not_called()
        owner=begin_foreground('Working')
        jobs[1][1](jobs[1][0]())
        warning.assert_called_once()
        assert 'Settings not saved' in warning.call_args.args[1]
        assert 'Cloud Voice is still enabled' in warning.call_args.args[1]
        assert busy and foreground_cancel is owner and status['text']=='Working'
    update('Ready')

def test_microphone():
    class Input:
        def __init__(self,**kw):self.callback=kw['callback']
        def start(self):pass
        def stop(self):pass
        def close(self):pass
    sd.query_devices=lambda **kw:dict(default_samplerate=24000)
    sd.RawInputStream=Input
    for key in ('cloud_voice','cloud_vocabulary'):
        shared=replace(prefs,cloud_voice=True,cloud_vocabulary=True,auto_send=False)
        save_preferences(shared)
        started=threading.Event()
        resume=threading.Event()
        send=Mock()
        from contextlib import asynccontextmanager
        async def create(*,model,file,timeout,keywords=None):return send(file)
        @asynccontextmanager
        async def client(_,check):
            started.set()
            assert resume.wait(4)
            yield SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
        with patch.object(routing,'configured_key',return_value='test'),patch.object(routing,'transcription_client',client), \
             patch.object(engine,'transcribe',return_value='local transcript') as local:
            field.delete(0,'end');record();record()
            assert started.wait(3)
            save_preferences(replace(shared,**{key:False}))
            resume.set();pump(.5)
            send.assert_not_called()
            local.assert_called_once()
            assert field.get()=='local transcript'
    field.delete(0,'end')

def test_voice_transport():
    import httpx2,openai
    # Exercise the installed SDK with an offline transport, including a retry.
    for attempt in (1,2):
        shared=replace(prefs,cloud_voice=True,cloud_vocabulary=False,auto_send=False)
        save_preferences(shared)
        started=threading.Event()
        resume=threading.Event()
        requests=[]
        async def pause(request):
            if len(requests)+1==attempt:
                started.set()
                assert resume.wait(4)
        async def send(request):
            requests.append(request)
            return httpx2.Response(503,json={'error':{'message':'retry'}})
        def offline(**options):
            options['event_hooks']['request'].insert(0,pause)
            return httpx2.AsyncClient(transport=httpx2.MockTransport(send),**options)
        factory=routing.transcription_client
        def retrying(key,check):
            client=factory(key,check)
            client.max_retries=attempt-1
            return client
        with patch.object(routing,'configured_key',return_value='test-only'), \
             patch.object(openai,'DefaultAsyncHttpxClient',offline),patch.object(routing,'transcription_client',retrying), \
             patch.object(engine,'transcribe',return_value='local transcript') as local:
            field.delete(0,'end');record();record()
            assert started.wait(4)
            save_preferences(replace(shared,cloud_voice=False))
            save_preferences(shared)
            resume.set();idle()
            assert len(requests)==attempt-1
            local.assert_called_once()
            assert field.get()=='local transcript'

def test_voice_cancel_in_transport():
    import asyncio,httpx2,openai
    entered=threading.Event()
    cancelled=threading.Event()
    closed=threading.Event()
    consumed=[]
    class WaitingTransport(httpx2.AsyncBaseTransport):
        async def handle_async_request(self,request):
            entered.set()
            try:await asyncio.sleep(4)
            except asyncio.CancelledError:
                cancelled.set()
                raise
            consumed.append(await request.aread())
            return httpx2.Response(200,json={'text':'unexpected'})
        async def aclose(self):closed.set()
    def offline(**options):
        return httpx2.AsyncClient(transport=WaitingTransport(),**options)
    shared=replace(prefs,cloud_voice=True,auto_send=False)
    save_preferences(shared)
    with patch.object(routing,'configured_key',return_value='test-only'), \
         patch.object(openai,'DefaultAsyncHttpxClient',offline), \
         patch.object(engine,'transcribe',return_value='cancelled locally') as local:
        field.delete(0,'end');record();record()
        assert entered.wait(3)
        save_preferences(replace(shared,cloud_voice=False))
        save_preferences(shared)
        assert cancelled.wait(1) and closed.wait(1)
        idle()
        assert not consumed and field.get()=='cancelled locally'
        assert 'permission changed' in last_recognizer
        local.assert_called_once()
        field.delete(0,'end')

def test_recording_cancel():
    import asyncio,sys
    from contextlib import asynccontextmanager
    started=threading.Event()
    closed=threading.Event()
    async def create(**kwargs):
        started.set()
        await asyncio.sleep(5)
        return SimpleNamespace(text='stale')
    @asynccontextmanager
    async def client(key,check):
        try:yield SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
        finally:closed.set()
    save_preferences(replace(prefs,cloud_voice=True,cloud_vocabulary=False,auto_send=True))
    with patch.object(routing,'configured_key',return_value='test-only'), \
         patch.object(routing,'transcription_client',client),patch.object(engine,'transcribe') as local, \
         patch.object(sys.modules[__name__],'submit',Mock()):
        field.delete(0,'end')
        record();record()
        assert started.wait(1)
        request=engine._active_cloud
        pet.refresh()
        assert pet.cancel_button.winfo_manager() and not pet.settings_button.winfo_manager()
        pet.cancel_button.invoke()
        idle()
        pet.refresh()
        assert pet.settings_button.winfo_manager() and not pet.cancel_button.winfo_manager()
        assert closed.wait(1) and request.done.wait(1)
        local.assert_not_called()
        submit.assert_not_called()
        assert not field.get() and 'cancelled' in status['text']
    save_preferences(replace(prefs,cloud_voice=False,auto_send=True))
    started.clear();closed.clear()
    release=threading.Event()
    continued=Mock()
    def segments():
        try:
            yield SimpleNamespace(text='partial')
            started.set()
            assert release.wait(3)
            yield SimpleNamespace(text='stale')
            continued()
        finally:closed.set()
    model=Mock()
    model.transcribe.return_value=(segments(),None)
    with patch.object(engine,'whisper',model),patch.object(sys.modules[__name__],'submit',Mock()):
        record();record()
        assert started.wait(1)
        pet.escape(None)
        release.set()
        idle()
        assert closed.is_set() and not field.get() and 'cancelled' in status['text']
        continued.assert_not_called()
        submit.assert_not_called()
    save_preferences(replace(prefs,auto_send=False))

def test_decoder_failure():
    import io
    from concurrent.futures import ThreadPoolExecutor
    local=replace(prefs,cloud_voice=False)
    for cancel in (True,False):
        token=threading.Event()
        started=threading.Event()
        release=threading.Event()
        failure=RuntimeError('decoder failed')
        def decode(*args,**kwargs):
            started.set()
            assert release.wait(3)
            raise failure
        with patch.object(engine,'whisper') as model,ThreadPoolExecutor(max_workers=1) as pool:
            model.transcribe.side_effect=decode
            result=pool.submit(engine.recognize,io.BytesIO(b'test'),local,token=token)
            try:
                assert started.wait(2) and token in engine._recordings
                if cancel:engine.cancel_transcription(token)
            finally:release.set()
            if cancel:assert result.result(2) is None
            else:assert result.exception(2) is failure
            assert token not in engine._recordings

def test_local_admission():
    import io
    from concurrent.futures import ThreadPoolExecutor
    local=replace(prefs,cloud_voice=False)
    for phase in ('native','iteration','cleanup'):
        token=threading.Event()
        entered=threading.Event()
        release=threading.Event()
        def pause(where):
            if phase==where:
                entered.set()
                assert release.wait(4)
        def segments():
            try:
                pause('iteration')
                yield SimpleNamespace(text='fresh')
            finally:pause('cleanup')
        def decode(*args,**kwargs):
            pause('native')
            return segments(),None
        def recognize_once(cancel=None):
            return engine.recognize(io.BytesIO(b'test'),local,token=cancel)
        with patch.object(engine,'whisper') as model,ThreadPoolExecutor(max_workers=2) as pool:
            model.transcribe.side_effect=decode
            first=pool.submit(recognize_once,token)
            try:
                assert entered.wait(2)
                engine.cancel_transcription(token)
                for _ in range(3):
                    assert isinstance(pool.submit(recognize_once).exception(1),engine.LocalDecoderBusy)
                model.transcribe.assert_called_once()
            finally:release.set()
            assert first.result(2) is None
            assert recognize_once()[0]=='fresh' and model.transcribe.call_count==2

def test_decoder_process():
    import io,sys,guarded,speech_worker
    from concurrent.futures import ThreadPoolExecutor
    marker=Path(scratch.name)/'decoder-started'
    script="""import sys,time,pathlib
src=sys.stdin.buffer
src.readline()
print('true',flush=True)
for line in src:
    marker=pathlib.Path(sys.argv[1])
    if not marker.exists():
        marker.touch()
        time.sleep(60)
    print('["fresh"]',flush=True)
"""
    launch=guarded.spawn
    def fake(command,**options):
        return launch([sys._base_executable,'-I','-S','-c',script,str(marker)],**options)
    local=replace(prefs,cloud_voice=False)
    with patch.object(guarded,'spawn',fake),ThreadPoolExecutor(max_workers=1) as pool:
        model=speech_worker.WhisperModel('synthetic')
        try:
            with patch.object(engine,'whisper',model):
                token=threading.Event()
                proc=model.proc
                first=pool.submit(engine.recognize,io.BytesIO(b'test'),local,token=token)
                until=time.monotonic()+3
                while not marker.exists() and time.monotonic()<until:time.sleep(.01)
                engine.cancel_transcription(token)
                assert marker.exists() and first.result(2) is None and proc.poll() is not None
                assert engine.recognize(io.BytesIO(b'test'),local)[0]=='fresh'
                assert model.proc is not proc
        finally:model.close()

def test_voice_executor_deadline():
    import asyncio
    from contextlib import asynccontextmanager
    started=threading.Event()
    release=threading.Event()
    cancelled=threading.Event()
    async def create(**kwargs):
        def lookup():
            started.set()
            release.wait(5)
        try:await asyncio.to_thread(lookup)
        except asyncio.CancelledError:cancelled.set()
        return SimpleNamespace(text='late result')
    @asynccontextmanager
    async def client(key,check):
        yield SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
    shared=replace(prefs,cloud_voice=True,cloud_vocabulary=False,auto_send=False)
    save_preferences(shared)
    with patch.object(routing,'configured_key',return_value='test-only'), \
         patch.object(routing,'transcription_client',client), \
         patch.object(engine,'TRANSCRIPTION_SECONDS',.45), \
         patch.object(engine,'transcribe',return_value='local once') as local:
        field.delete(0,'end')
        start=time.monotonic()
        record();record()
        try:
            assert started.wait(1)
            request=engine._active_cloud
            idle()
            assert .4<=time.monotonic()-start<1.6
            assert cancelled.wait(.5) and not request.done.is_set()
            assert field.get()=='local once' and 'temporarily' in last_recognizer
        finally:release.set()
        assert request.done.wait(2)
        pump(.2)
        local.assert_called_once()
        assert field.get()=='local once'
        field.delete(0,'end')

def test_voice_accounting(revoke):
    import asyncio,io
    from contextlib import asynccontextmanager
    closing=threading.Event()
    release=threading.Event()
    closed=threading.Event()
    uploads=[]
    async def create(**kwargs):
        uploads.append(True)
        return SimpleNamespace(text='cloud result',usage=SimpleNamespace(seconds=3))
    @asynccontextmanager
    async def client(key,check):
        yield SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
        closing.set()
        while not release.is_set():await asyncio.sleep(.01)
        closed.set()
    shared=replace(prefs,cloud_voice=True,cloud_vocabulary=False,auto_send=False)
    save_preferences(shared)
    with patch.object(routing,'configured_key',return_value='test-only'), \
         patch.object(routing,'transcription_client',client), \
         patch.object(routing.spending,'path',Path(scratch.name)/f'voice-cost-{revoke}.db'), \
         patch.object(engine,'TRANSCRIPTION_SECONDS',4 if revoke else .55), \
         patch.object(engine,'transcribe',return_value='local only') as local:
        field.delete(0,'end')
        record();record()
        try:
            assert closing.wait(1)
            request=engine._active_cloud
            if revoke:
                save_preferences(replace(shared,cloud_voice=False))
                save_preferences(shared)
            idle()
            assert field.get()=='local only' and request.cancelled.is_set()
            local.assert_called_once()
            assert not request.done.wait(.1) and engine._active_cloud is request
            assert engine.recognize(io.BytesIO(b'test'),shared)[0]=='local only'
            assert len(uploads)==1 and not closed.is_set()
        finally:release.set()
        assert request.done.wait(1) and closed.is_set() and engine._active_cloud is None
        routing.spending.audio_writes.submit(lambda:None).result(2)
        count,_,_,last=routing.spending.summary()
        assert count==1 and last[1:3]==('gpt-transcribe',3000)
        assert engine.recognize(io.BytesIO(b'test'),shared)==('cloud result','GPT-Transcribe')
        routing.spending.audio_writes.submit(lambda:None).result(2)
        assert len(uploads)==2 and routing.spending.summary()[0]==2
        field.delete(0,'end')

def test_stalled_close(revoke):
    import asyncio,io
    from contextlib import asynccontextmanager
    closing=threading.Event()
    aborted=threading.Event()
    results=[]
    async def create(**kwargs):
        return SimpleNamespace(text='cloud',usage=SimpleNamespace(seconds=1))
    @asynccontextmanager
    async def client(key,check):
        yield SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
        if not closing.is_set():
            closing.set()
            try:await asyncio.Event().wait()
            except asyncio.CancelledError:
                aborted.set()
                raise
    cloud=replace(prefs,cloud_voice=True,cloud_vocabulary=False)
    def recognize():
        results.append(engine.recognize(io.BytesIO(b'test'),cloud))
    with patch.object(routing,'configured_key',return_value='test-only'), \
         patch.object(routing,'transcription_client',client), \
         patch.object(routing.spending,'log_audio') as ledger, \
         patch.object(engine,'TRANSCRIPTION_SECONDS',5 if revoke else .35), \
         patch.object(engine,'TRANSCRIPTION_CLOSE_SECONDS',.25), \
         patch.object(engine,'transcribe',return_value='local') as local:
        caller=threading.Thread(target=recognize)
        caller.start()
        assert closing.wait(1)
        request=engine._active_cloud
        if revoke:engine.cancel_cloud_transcription()
        caller.join(1)
        assert results[0][0]=='local' and request.cancelled.is_set()
        assert aborted.wait(1) and request.done.wait(1) and engine._active_cloud is None
        recognize()
        routing.spending.audio_writes.submit(lambda:None).result(2)
        assert results[1]==('cloud','GPT-Transcribe') and ledger.call_count==2
        local.assert_called_once()

def test_slow_ledger(block_at):
    import io
    from contextlib import asynccontextmanager
    entered=threading.Event()
    release=threading.Event()
    def blocked(audio_seconds):
        entered.set()
        assert release.wait(4)
    async def create(**kwargs):
        return SimpleNamespace(text='cloud',usage=SimpleNamespace(seconds=2))
    @asynccontextmanager
    async def client(key,check):
        yield SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
    cloud=replace(prefs,cloud_voice=True,cloud_vocabulary=False)
    with patch.object(routing,'configured_key',return_value='test-only'), \
         patch.object(routing,'transcription_client',client), \
         patch.object(routing.spending,block_at,side_effect=blocked) as ledger, \
         patch.object(engine,'TRANSCRIPTION_SECONDS',.35), \
         patch.object(engine,'transcribe',return_value='local') as local:
        try:
            for _ in range(2):
                assert engine.recognize(io.BytesIO(b'test'),cloud)==('cloud','GPT-Transcribe')
                assert entered.wait(1) and engine._active_cloud is None
            assert ledger.call_count==1
            local.assert_not_called()
        finally:
            release.set()
            routing.spending.audio_writes.submit(lambda:None).result(2)
        assert ledger.call_count==2
        if block_at=='summary':ledger.assert_called_with(audio_seconds=2)
        else:ledger.assert_called_with(2)

def test_voice_deadline():
    global submit
    import isolated,sys
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    import openai
    closed=threading.Event()
    requests=[]
    class SlowResponse(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            requests.append(self.path)
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.end_headers()
            try:
                for _ in range(80):
                    self.wfile.write(b' ')
                    time.sleep(.05)
                self.wfile.write(b'{"text":"late cloud result"}')
            except OSError:closed.set()
    with ThreadingHTTPServer(('127.0.0.1',0),SlowResponse) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        factory=openai.AsyncOpenAI
        http=openai.DefaultAsyncHttpxClient
        def loopback(**kwargs):
            kwargs['base_url']=f'http://localhost:{server.server_port}/v1'
            return factory(**kwargs)
        previous=submit
        submit=Mock()
        try:
            save_preferences(replace(prefs,cloud_voice=True,auto_send=True))
            with patch.object(openai,'AsyncOpenAI',loopback), \
                 patch.object(openai,'DefaultAsyncHttpxClient',lambda **kw:http(trust_env=False,**kw)), \
                 patch.object(routing,'configured_key',return_value='test-only'), \
                 patch.object(engine,'TRANSCRIPTION_SECONDS',.8), \
                 patch.object(engine,'transcribe',return_value='one local result') as local:
                # Exercise the installed SDK's resolver, including real process
                # shutdown. Only the first lookup is replaced by a stalled job.
                children=[]
                started=threading.Event()
                spawn=isolated.spawn
                def stalled(argv,**options):
                    children.append(spawn([sys._base_executable,'-I','-S','-c',
                                           'import time;time.sleep(30)'],**options))
                    started.set()
                    return children[-1]
                with patch.object(isolated,'spawn',stalled):
                    field.delete(0,'end')
                    record();record()
                    assert started.wait(2)
                    request=engine._active_cloud
                    idle()
                    assert request.done.wait(1) and engine._active_cloud is None
                    assert len(children)==1 and children[0].poll() is not None
                    assert not requests and field.get()=='one local result'
                    local.assert_called_once()
                    submit.assert_called_once()
                local.reset_mock();submit.reset_mock()
                field.delete(0,'end')
                start=time.monotonic()
                record();record();idle()
                assert time.monotonic()-start<2.5 and closed.wait(1)
                pump(.25)
                assert requests==['/v1/audio/transcriptions']
                assert field.get()=='one local result' and 'temporarily' in last_recognizer
                local.assert_called_once()
                submit.assert_called_once()
                field.delete(0,'end')
        finally:
            submit=previous
            server.shutdown();thread.join(2)

def offline_shortcut(cli,route,text,fast,*,grant):
    assert grant()
    reference=None
    if route=='web' and text=='its release date':
        reference=dict(span='its',occurrence=1,possessive=True,topic='')
    return dict(decision='proceed',reference=reference)

def offline_reference(cli,text,previous,fast,*,grant):
    assert grant() and text=='its release date' and previous=='Tell me about Unity 6.'
    return 'Unity 6'

def test_screen_refusal():
    import sys
    global live
    save_preferences(replace(prefs,permissions={**prefs.permissions,'look':'Automatic'}))
    with patch.object(action_ui,'_grab_image') as grab,patch.object(engine,'reply') as reply, \
         patch.object(sys.modules[__name__],'read_scene') as local_preview, \
         patch.object(messagebox,'askyesno',return_value=True) as consent:
        def refuse(text,decision='deny'):
            reply.reset_mock()
            mode='local_only' if decision=='deny' else 'clarify'
            reply.return_value=dict(request_screen=dict(processing=mode,allow_upload=False,decision=decision))
            field.delete(0,'end');field.insert(0,text)
            submit();idle()
            # The model decides from text alone. No follow-up may send the preview or OCR.
            reply.assert_called_once()
            data,=reply.call_args.args
            assert data['text']==text and data['allow_screen'] and data['local_screen'] is None
            assert '_screen_allowed' not in data and 'private OCR text' not in repr(data)
            assert not any(isinstance(value,Image.Image) for value in data.values())
            if decision=='deny':assert status['text']==actions.SCREEN_SKIPPED
        for attachment in (None,Image.new('RGB',(32,32))):
            preview(attachment)
            for text in ('Look at my screen, but do not put this image on the cloud.',
                         "Read my screen. Don't use the cloud.",
                         'Look at my screen but do not use GPT',
                         'Read my screen. I decline consent.',
                         'Read my screen. I withdraw consent to sharing my screen.'):
                refuse(text)
                assert shot is attachment
        preview(None)
        live=threading.Event()
        try:
            live.mode='Text only'
            live.since=time.monotonic()
            live.visual=None
            live.words=('private OCR text',None,live.since)
            for text in ("Read my screen. Don't use the cloud.",'Look at my screen but do not use GPT'):
                refuse(text)
            refuse('Read my screen when I give the signal.','hold')
            refuse('I might want to share my screen.','clarify')
        finally:live=None
        consent.assert_not_called()
        local_preview.assert_not_called()
        grab.assert_not_called()
    preview(None);field.delete(0,'end')
    # The same diagnostic can receive a text answer or an indirect screen
    # proposal. A model request for confirmation still applies in Automatic.
    diagnostic='Why does my desktop say offline?'
    with patch.object(sd,'play'),patch.object(engine,'reply') as reply,patch.object(action_ui,'capture_hidden') as grab, \
         patch.object(messagebox,'askyesno') as ask,patch.dict(acknowledgments,{},clear=True):
        reply.return_value=dict(en='Check the connection.',ja='確認。',audio=Path('47-0.wav').read_bytes())
        field.insert(0,diagnostic)
        submit();idle();stop()
        assert last_reply=='Check the connection.'
        assert reply.call_args.args[0]['text']==diagnostic and reply.call_args.args[0]['local_screen'] is None
        ask.assert_not_called()
        attachment=Image.new('RGB',(32,32))
        preview(attachment)
        field.insert(0,diagnostic)
        reply.return_value=dict(request_screen=dict(processing='cloud',allow_upload=True,decision='confirm'))
        ask.return_value=False
        submit();idle()
        ask.assert_called_once()
        assert 'Screen sharing' in ask.call_args.args[0]
        assert shot is attachment and reply.call_count==2 and len(reply.call_args.args)==1
        grab.assert_not_called()
        ask.reset_mock();ask.return_value=True
        preview(None);field.delete(0,'end')
        field.insert(0,'/web best offline screen recorders')
        reply.return_value=dict(en='Text search.',ja='検索。',audio=Path('47-0.wav').read_bytes())
        submit();idle();wait_until(lambda:not astra_pending);stop()
        assert last_reply=='Text search.'
        data=reply.call_args.args[0]
        assert data['web'] and data['text']=='best offline screen recorders'
        assert data['local_screen'] is None and not data.get('history')
        grab.assert_not_called()
        ask.assert_called_once()
        assert ask.call_args.args[1].endswith('best offline screen recorders')

def wait_until(ready):
    deadline=time.monotonic()+4
    while not ready() and time.monotonic()<deadline:pump(.04)
    assert ready(),status['text']

def test_live_delivery():
    global live,latest,scene,SCENE_TTL
    original_reply=engine.reply
    def choose(data,**kwargs):
        if data['allow_screen']:
            return dict(request_screen=dict(processing='cloud_text',allow_upload=True,decision='confirm'))
        approvals.append(data['_screen_allowed'])
        return original_reply(data,**kwargs)
    image=Image.new('RGB',(32,32))
    mark=fingerprint(image)
    for change in ('expire','text','frame','resolution','fallback'):
        approvals=[]
        live=threading.Event()
        live.since=time.monotonic()
        live.mode='Text only'
        live.visual=None
        live.words=('synthetic OCR',mark,live.since)
        latest=(image,live.since,mark)
        entered=threading.Event();release=threading.Event()
        client=Mock()
        def pause(result):
            entered.set()
            assert release.wait(5)
            return result
        fallback=change=='fallback'
        ttl=SCENE_TTL
        def approve(*args,**kwargs):
            # Mirror watch(): only produce the test frame after the dialog
            # closes and the Windows clock advances beyond its last tick.
            token=live
            def next_frame():
                if token is not live:return
                stamp=time.monotonic()
                if stamp<=token.capture_after:
                    app.after(10,next_frame)
                    return
                received((token,image,stamp,mark))
            app.after_idle(next_frame)
            return True
        with patch.object(engine,'reply',choose),patch.object(messagebox,'askyesno',side_effect=approve), \
             patch.object(routing,'configured_key',return_value=None if fallback else 'test'), \
             patch.object(routing,'api_client',lambda key:pause(client)), \
             patch.object(routing,'codex_env',lambda:pause({})),patch.object(routing,'run_cli') as send:
            try:
                field.delete(0,'end');field.insert(0,'What does this say?')
                submit();wait_until(entered.is_set)
                # Simulate an identical OCR refresh while delivery is paused.
                refreshed=time.monotonic()
                latest=(image,refreshed,mark)
                live.words=('synthetic OCR',mark,refreshed)
                refresh_scene(live)
                assert refreshed>live.since and approvals[0]()
                if change=='expire':
                    with patch.object(time,'monotonic',return_value=refreshed+ttl):
                        assert not approvals[0]()  # The refresh cannot extend consent.
                        assert approvals[0].active()  # Existing work may finish.
                    SCENE_TTL=0
                elif change=='text':scene=('changed OCR',refreshed)
                elif change=='frame':latest=(image,live.since,fingerprint(image,foreground=42))
                elif change=='resolution':
                    save_preferences(replace(prefs,live_scale=50 if prefs.live_scale!=50 else 75))
                else:scene=None
            finally:
                release.set();idle()
                SCENE_TTL=ttl
                end_live()
            send.assert_not_called()
            client.responses.create.assert_not_called()
            assert 'cancelled' in status['text'].lower(),status['text']
    field.delete(0,'end')

def test_permission_scope():
    # Flip each setting off and on before a delayed proposal arrives. Only
    # the capabilities the user would actually exercise should be invalidated.
    enabled=replace(prefs,permissions=dict.fromkeys(actions.ACTIONS,'Automatic'))
    save_preferences(enabled)
    for operation,request,argument,required in (
            ('save','Take a screenshot','',{'save'}),
            ('handoff','Ask Skydive to "test"','test',{'copy','open'}),
            ('look','Read my screen','',{'look'})):
        for key in ('save','look','open','copy'):
            reset()
            waiting=threading.Event();release=threading.Event()
            def propose(data,on_text):
                waiting.set()
                assert release.wait(5)
                if operation=='look':
                    return dict(request_screen=dict(processing='cloud',allow_upload=True,decision='proceed'))
                return dict(command=dict(action=operation,argument=argument,intent='direct',evidence=request,
                                         decision='proceed',reference=None))
            with patch.object(engine,'reply',side_effect=propose),patch.object(action_ui,'dispatch') as dispatch:
                dispatch.side_effect=lambda *args,**kwargs:update('Dispatched')
                field.insert(0,request);submit()
                try:
                    wait_until(waiting.is_set)
                    save_preferences(replace(enabled,permissions={**enabled.permissions,key:'Blocked'}))
                    save_preferences(enabled)
                finally:release.set()
                idle()
                if key in required:
                    dispatch.assert_not_called()
                    assert 'cancelled' in status['text'].lower()
                else:
                    dispatch.assert_called_once()
                    assert dispatch.call_args.args[1][0]==operation
    reset()

def test_astra_preflight_cancellation():
    """No classifier result can resurrect a cancelled route."""
    global live
    for control in ('label','escape'):
        reset()
        live=threading.Event()
        live.mode='Text only';live.since=time.monotonic()
        live.words=live.visual=None
        waiting=threading.Event();release=threading.Event()
        def classify(*args,grant,**kwargs):
            assert grant()
            waiting.set()
            assert release.wait(5)
            # Simulate a backend that ignores a late cancellation.
            return dict(processing='not_needed',allow_upload=False,decision='proceed'),'Screen requested'
        try:
            with patch.object(routing,'deliver',side_effect=classify) as classifier, \
                 patch.object(messagebox,'askyesno',return_value=True) as review, \
                 patch.object(engine,'reply') as background,patch.dict(acknowledgments,{},clear=True):
                field.insert(0,'/astra');submit()
                assert astra_next
                field.insert(0,'keep this question');submit()
                try:
                    wait_until(waiting.is_set)
                    assert busy and 'Click to cancel' in route_info.get()
                    assert classifier.call_args.kwargs['grant']()
                    if control=='label':cancel_astra()
                    else:pet.escape(None)
                    assert not classifier.call_args.kwargs['grant']()
                finally:release.set()
                idle()
                assert not astra_pending and not astra_next and astra_preflight is None
                assert field.get()=='keep this question' and 'cancelled' in status['text'].lower()
                assert 'Click to cancel' not in route_info.get()
                review.assert_called_once()
                background.assert_not_called()
        finally:
            release.set()
            end_live()
    reset()

def test_web_revocation():
    # A pending intent decision also belongs to the original permission generation.
    enabled=replace(prefs,web_mode='Automatic')
    save_preferences(enabled)
    entered=threading.Event();resume=threading.Event()
    def decision(data,on_text):
        entered.set()
        assert resume.wait(5)
        return dict(command=dict(action='web',argument='Unity',intent='direct',evidence=data['text'],
                                 decision='proceed',reference=None))
    with patch.object(engine,'reply',side_effect=decision) as reply,patch.dict(acknowledgments,{},clear=True):
        field.delete(0,'end');field.insert(0,'Search online for Unity')
        submit()
        try:
            wait_until(entered.is_set)
            save_preferences(replace(enabled,web_mode='Blocked'))
            save_preferences(enabled)
        finally:resume.set()
        idle()
        assert not astra_pending and 'Web search cancelled' in status['text']
        reply.assert_called_once()

    # A shortcut also has a text-only classifier. A late positive result
    # cannot use a permission that was revoked and then restored.
    entered.clear();resume.clear()
    def delayed_shortcut(cli,route,text,fast,*,grant):
        assert route=='web' and text=='Unity' and grant()
        entered.set()
        assert resume.wait(5)
        return dict(decision='proceed',reference=None)
    with patch.object(routing,'classify_shortcut',side_effect=delayed_shortcut) as classify, \
         patch.object(messagebox,'askyesno',return_value=True) as review,patch.object(engine,'reply') as reply:
        field.delete(0,'end');field.insert(0,'/web Unity')
        submit()
        try:
            wait_until(entered.is_set)
            save_preferences(replace(enabled,web_mode='Blocked'))
            save_preferences(enabled)
        finally:resume.set()
        idle()
        classify.assert_called_once()
        review.assert_not_called()
        reply.assert_not_called()
        assert not astra_pending and 'cancelled' in status['text'].lower(),status['text']

    # Simulate the CLI on both sides of the login-to-search handoff.
    for phase in ('prepare','login','search'):
        enabled=replace(prefs,web_mode='Automatic')
        save_preferences(enabled)
        started=threading.Event();release=threading.Event()
        submitted=Mock()
        def pause():
            started.set()
            assert release.wait(5)
        def env():
            if phase=='prepare':pause()
            return {}
        def cli(command,*,check,**options):
            check()
            if 'login' in command:
                if phase=='login':pause()
                return SimpleNamespace(stdout=b'Logged in using ChatGPT',returncode=0)
            if phase=='search':pause()
            check()
            submitted()
            raise AssertionError('Unexpected web submission')
        with patch.object(web_lookup,'codex_env',env),patch.object(web_lookup,'run_cli',side_effect=cli) as run, \
             patch.dict(acknowledgments,{},clear=True):
            field.delete(0,'end');field.insert(0,'/web synthetic')
            submit()
            try:
                wait_until(started.is_set)
                save_preferences(replace(enabled,web_mode='Blocked'))
                save_preferences(enabled)
            finally:release.set()
            wait_until(lambda:not astra_pending)
            assert run.call_count=={'prepare':0,'login':1,'search':2}[phase]
            submitted.assert_not_called()
            assert 'Web search cancelled' in status['text'],status['text']

def test_pending_replies():
    """Wait for a completed response before changing permissions."""
    for route,delay in (('web','dialog'),('astra','dialog'),('web','writer'),('astra','silent'),('web','silent')):
        enabled=replace(prefs,web_mode='Automatic',permissions={**prefs.permissions,'look':'Automatic'})
        save_preferences(enabled)
        stop()
        before=memory.turns(memory.chat)
        prompt=f'/{route} Read my screen' if route=='astra' else '/web synthetic topic'
        field.delete(0,'end');field.insert(0,prompt)
        if route=='astra':preview(Image.new('RGB',(16,16)))
        waiting=threading.Event()
        after=app.after
        def observe(ms,fn=None,*args):
            if getattr(fn,'__name__','')=='arrive':waiting.set()
            return after(ms,fn,*args)
        answer=dict(en='Pending private answer',ja='秘密。',audio=Path('47-0.wav').read_bytes())
        def deliver_answer(data,*images,on_text):
            if delay=='silent':
                on_text(answer)
                raise RuntimeError('synthesis failed')
            return answer
        with patch.dict(acknowledgments,{},clear=True),patch.object(app,'after',side_effect=observe), \
             patch.object(engine,'reply',side_effect=deliver_answer) as generate, \
             patch.object(routing,'deliver',return_value=(dict(processing='cloud',allow_upload=True,decision='proceed'),'test')), \
             patch.object(messagebox,'askyesno',return_value=True),memory.connection() as writer:
            if delay=='writer':writer.execute('BEGIN IMMEDIATE')
            else:app.grab_set()
            try:
                submit()
                wait_until(waiting.is_set)
                assert astra_pending and generate.call_count==1
                assert ('_screen_allowed' in generate.call_args.args[0])==(route=='astra')
                assert memory.turns(memory.chat)==before
                assert answer['en'] not in repr(memory.context('private answer'))
                disabled=(replace(enabled,web_mode='Blocked') if route=='web' else
                          replace(enabled,permissions={**enabled.permissions,'look':'Blocked'}))
                save_preferences(disabled)
                save_preferences(enabled)
            finally:
                if delay!='writer':app.grab_release()
        wait_until(lambda:not astra_pending)
        assert 'cancelled' in status['text'].lower(),status['text']
        assert last_reply!=answer['en'] and memory.turns(memory.chat)==before

def test_deleted_screen_consent():
    """Deleting a chat during approval or the next frame wait prevents transfer."""
    global live,latest
    save_preferences(replace(prefs,permissions={**prefs.permissions,'look':'Ask first'}))
    for astra in (False,True):
        for ocr in (False,True):
            reset()
            ident=memory.chat
            memory.save(ident,'private question',dict(ja='秘密。',en='private history'))
            other=Memory(memory.path)
            frame=Image.new('RGB',(32,32))
            if ocr:
                mark=fingerprint(frame)
                live=threading.Event()
                live.mode='Text only';live.since=time.monotonic();live.visual=None
                live.words=('synthetic OCR',mark,live.since)
                latest=frame,live.since,mark
            else:preview(frame)
            def next_frame():
                other.delete(ident)
                received((live,frame,time.monotonic(),mark))
            def approve(title,*args,**kwargs):
                if 'Screen sharing' in title:
                    if ocr:app.after(20,next_frame)
                    else:other.delete(ident)
                return True
            decision=dict(processing='cloud_text' if ocr else 'cloud',allow_upload=True,decision='proceed')
            with patch.dict(acknowledgments,{},clear=True),patch.object(messagebox,'askyesno',side_effect=approve), \
                 patch.object(routing,'deliver',return_value=(decision,'Screen requested')), \
                 patch.object(engine,'reply',return_value=dict(request_screen=decision)) as reply:
                field.insert(0,('/astra ' if astra else '')+'Read my screen')
                submit()
                wait_until(lambda:not busy and not astra_pending)
                assert other.chat!=ident and not memory.turns(ident)
                assert reply.call_count==int(not astra),(astra,ocr,reply.call_count)
                assert 'Chat deleted' in status['text'],status['text']
    reset()

def test_history_controls():
    """A stale list selection must not restore or expose the deleted conversation."""
    global memory
    original=memory
    try:
        memory=Memory(Path(scratch.name)/'history-controls.db')
        other=Memory(memory.path)
        first=memory.chat
        memory.save(first,'keep me',dict(en='remaining reply',ja='保存'))
        memory.new()
        memory.save(memory.chat,'deleted question',dict(en='deleted reply',ja='削除'))
        show_history();pump(.1)
        win=app.grab_current()
        items=next(w for w in widgets(win) if isinstance(w,tk.Listbox))
        log=next(w for w in widgets(win) if isinstance(w,tk.Text))
        assert 'deleted reply' in log.get('1.0','end')
        other.delete(memory.chat)
        click(win,'Resume chat')
        assert items.size()==1 and 'deleted reply' not in log.get('1.0','end')
        assert any('deleted in another window' in str(w['text']) for w in widgets(win) if isinstance(w,tk.Label))
        assert memory.chat!=first and win.winfo_exists()
        click(win,'Resume chat')
        assert memory.chat==first and last_reply=='remaining reply'
        show_history();pump(.1)
        win=app.grab_current()
        other.delete(first)
        click(win,'Resume chat')
        assert all(str(w['state'])=='disabled' for w in widgets(win)
                   if isinstance(w,tk.Button) and w['text'] in ('Resume chat','Delete chat'))
        click(win,'Close')
    finally:
        memory=original
        reset()
    with patch.object(spending,'web_calls',return_value=None),patch.object(messagebox,'showinfo') as info:
        costs()
        assert 'Codex web searches · Usage unavailable' in info.call_args.args[1]

def test_history_delete():
    """A busy or failed deletion leaves the current chat and its draft intact."""
    global memory
    original=memory
    try:
        memory=Memory(Path(scratch.name)/'history-delete.db')
        keep=memory.chat
        memory.save(keep,'keep',dict(en='kept reply',ja='保存'))
        memory.new()
        target=memory.chat
        memory.save(target,'delete',dict(en='current reply',ja='削除'))
        restore();field.insert(0,'draft')
        show_history();pump(.1)
        win=app.grab_current()
        items=next(w for w in widgets(win) if isinstance(w,tk.Listbox))
        remove=next(w for w in widgets(win) if isinstance(w,tk.Button) and w['text']=='Delete chat')
        def notice(text):
            return any(text in str(w['text']) for w in widgets(win) if isinstance(w,tk.Label))
        def unchanged():
            assert memory.chat==target and memory.turns(target) and memory.turns(keep)
            assert last_reply=='current reply' and field.get()=='draft'
            assert items.size()==2 and str(remove['state'])=='normal'
        with patch.object(messagebox,'askyesno',return_value=True) as confirm, \
             patch.object(app,'report_callback_exception') as uncaught:
            with memory.connection() as writer:
                writer.execute('BEGIN IMMEDIATE')
                beats=[]
                start=time.monotonic()
                app.after(20,lambda:beats.append(time.monotonic()-start))
                click(win,'Delete chat')
                assert beats and beats[0]<1 and str(remove['state'])=='disabled'
                while str(remove['state'])=='disabled' and time.monotonic()-start<3:pump(.05)
                assert notice('not deleted') and notice('busy')
                unchanged()
            pump(.2);unchanged()
            with patch.object(memory,'delete',side_effect=sqlite3.OperationalError('disk I/O error')) as failed:
                click(win,'Delete chat')
                failed.assert_called_once()
                assert notice('not deleted') and notice('storage')
                unchanged()
            # Even a failed commit (a reader holds a shared lock) must not
            # publish the replacement selection until a retry succeeds.
            with memory.connection() as reader:
                reader.execute('BEGIN')
                reader.execute('SELECT id FROM chats').fetchall()
                click(win,'Delete chat')
                assert memory.chat==target and last_reply=='current reply'
                assert str(remove['state'])=='disabled'
            pump(.3)
            assert confirm.call_count==3 and notice('Conversation deleted.')
            assert memory.chat not in (keep,target) and not last_reply and not field.get()
            assert not memory.turns(target) and memory.turns(keep) and items.size()==1
            with memory.connection() as writer:
                writer.execute('BEGIN IMMEDIATE')
                click(win,'Delete chat');click(win,'Close')
            pump(.2)
            assert memory.turns(keep)
            uncaught.assert_not_called()
    finally:
        memory=original
        reset()

def test_deleted_text_transport():
    """An earlier snapshot never authorizes another transfer after deletion."""
    for key in ('history','recalled'):
        for grant in (None,lambda:True,action_policy.RequestGrant(lambda:True)):
            data={'text':'question',key:[{'user':'private'}],'_request_allowed':grant}
            with patch.object(routing,'deliver') as send:
                try:engine.reply(data)
                except routing.RequestCancelled:pass
                else:raise AssertionError('Unbound conversation data accepted')
                send.assert_not_called()

    save_preferences(replace(prefs,web_mode='Automatic'))
    for phase in ('http','locked','fallback','astra','findings','summary','web'):
        reset()
        ident=memory.chat
        memory.save(ident,'Tell me about Unity 6.',dict(ja='秘密。',en='private history'))
        other=Memory(memory.path)
        sent=Mock()
        client=Mock()
        def cli(command,*,check,before_input=None,**options):
            if 'login' in command:
                check()
                return SimpleNamespace(returncode=0,stdout=b'Logged in using ChatGPT')
            if phase=='web':
                assert b"Unity 6's release date" in options['input'] and b'private history' not in options['input']
            else:assert b'private history' in options['input']
            if phase in ('web','fallback','astra'):
                other.delete(ident)
                # Polling only checks revocation. The writer must verify the
                # original conversation again right before writing stdin.
                check()
            before_input()
            sent('CLI')
            if phase=='findings':other.delete(ident)
            return SimpleNamespace(returncode=0,stdout=b'private findings')
        def create(**kwargs):
            assert 'private history' in str(kwargs['input'])
            if phase=='fallback':
                routing._before_send(None)
                error=RuntimeError()
                error.status_code=429
                raise error
            if phase=='locked':
                with other.connection() as writer:
                    writer.execute('BEGIN EXCLUSIVE')
                    routing._before_send(None)
            else:
                other.delete(ident)
                routing._before_send(None)
            sent('HTTP')
        client.responses.create.side_effect=create
        with patch.dict(acknowledgments,{},clear=True),patch.object(messagebox,'askyesno',return_value=True), \
             patch.object(routing,'configured_key',return_value='test'),patch.object(routing,'api_client',return_value=client), \
             patch.object(routing,'codex_env',return_value={}),patch.object(routing,'run_cli',side_effect=cli), \
             patch.object(web_lookup,'codex_env',return_value={}),patch.object(web_lookup,'run_cli',side_effect=cli):
            question='/web its release date' if phase=='web' else (
                '/astra explain' if phase in ('astra','findings','summary') else 'explain')
            field.insert(0,question)
            submit()
            wait_until(lambda:not busy and not astra_pending)
            if phase in ('findings','summary'):sent.assert_called_once_with('CLI')
            else:sent.assert_not_called()
            if phase=='findings':client.responses.create.assert_not_called()
            if phase=='locked':assert 'Could not verify chat' in status['text'],status['text']
            else:assert other.chat!=ident and 'Chat deleted' in status['text'],(phase,status['text'])
    reset()

def test_deleted_screen_transport():
    """A fresh capture can be revoked during HTTP, CLI or Astra summary setup."""
    for phase in ('http','cli','summary'):
        reset()
        ident=memory.chat
        memory.save(ident,'private question',dict(ja='秘密。',en='private history'))
        other=Memory(memory.path)
        sent=Mock()
        def cli(*args,before_input,**kwargs):
            if phase=='cli':other.delete(ident)
            before_input()
            sent('Astra')
            return SimpleNamespace(returncode=0,stdout=b'private findings')
        def create(**kwargs):
            other.delete(ident)
            routing._before_send(None)
            sent('Luna')
        client=Mock()
        client.responses.create.side_effect=create
        with patch.dict(acknowledgments,{},clear=True),patch.object(messagebox,'askyesno',return_value=True), \
             patch.object(routing,'configured_key',return_value='test'),patch.object(routing,'api_client',return_value=client), \
             patch.object(routing,'codex_env',return_value={}),patch.object(routing,'run_cli',side_effect=cli):
            question='Read my screen'
            submit(direct_image=Image.new('RGB',(16,16)),screen_question=question,
                   requested_route=action_policy.RoutePlan('astra',question,question,'confirm') if phase!='http' else None,
                   screen_allowed=action_policy.ScreenGrant(lambda:True))
            wait_until(lambda:not busy and not astra_pending)
            if phase=='summary':sent.assert_called_once_with('Astra')
            else:sent.assert_not_called()
            assert other.chat!=ident and 'Chat deleted' in status['text'],(phase,status['text'])
    reset()

def test_screen_save_retry():
    """A long consent dialog cannot exhaust the final answer's lock retries."""
    save_preferences(replace(prefs,permissions={**prefs.permissions,'look':'Ask first'}))
    def lock_once(operation):
        locked=False
        def attempt(*args,**kwargs):
            nonlocal locked
            if locked or threading.current_thread() is not threading.main_thread():
                return operation(*args,**kwargs)
            locked=True
            assert kwargs['timeout']==0
            with memory.connection() as writer:
                writer.execute('BEGIN EXCLUSIVE')
                return operation(*args,**kwargs)
        return attempt
    for astra in (False,True):
        reset()
        clock=time.monotonic
        delay=0
        def approve(title,*args,**kwargs):
            nonlocal delay
            if 'Screen sharing' in title:delay=5
            return True
        decision=dict(processing='cloud',allow_upload=True,decision='proceed')
        answer=dict(en='Saved exactly once',ja='保存。',audio=Path('47-0.wav').read_bytes())
        def choose(data,*images,on_text):
            return dict(request_screen=decision) if data['allow_screen'] else answer
        with patch.dict(acknowledgments,{},clear=True),patch.object(messagebox,'askyesno',side_effect=approve), \
             patch.object(time,'monotonic',lambda:clock()+delay),patch.object(sd,'play'), \
             patch.object(routing,'deliver',return_value=(decision,'Screen requested')),patch.object(engine,'reply',choose), \
             patch.object(memory,'require_chat',side_effect=lock_once(memory.require_chat)), \
             patch.object(memory,'save',side_effect=lock_once(memory.save)) as save,patch.object(messagebox,'showwarning') as warning:
            preview(Image.new('RGB',(16,16)))
            field.insert(0,('/astra ' if astra else '')+'Read my screen')
            submit();idle();wait_until(lambda:not astra_pending);stop()
            assert delay==5 and save.call_count==2,(astra,status['text'],save.call_count)
            assert [row['en'] for row in memory.turns(memory.chat)]==[answer['en']]
            warning.assert_not_called()
    reset()

def test_delivery_gate():
    """Synthesis, retries and chat deletion cannot publish a rejected answer."""
    global live,latest
    enabled=replace(prefs,web_mode='Keyword only',permissions={**prefs.permissions,'look':'Automatic'})
    save_preferences(enabled)
    for reason in ('cancel','cancel on synthesis failure','stop vision','delete','delete on synthesis failure',
                   'delete web','delete Astra','delete before action'):
        reset();stop()
        ident=memory.chat
        question={'delete web':'/web synthetic topic','delete Astra':'/astra synthetic topic',
                  'stop vision':'Read my screen','delete before action':'Open Rider'}.get(reason,'Hello')
        if reason=='stop vision':
            live=threading.Event()
            live.mode='Text only';live.since=time.monotonic();live.visual=None
            frame=Image.new('RGB',(32,32))
            mark=fingerprint(frame)
            latest=frame,live.since,mark
            live.words=('synthetic text',mark,live.since)
            sync_live()
        prepared=threading.Event();release=threading.Event()
        secret=dict(en='Withheld answer',ja='秘密。')
        def delayed(data,on_text):
            if reason=='stop vision' and data['allow_screen']:
                return dict(request_screen=dict(processing='cloud_text',allow_upload=True,decision='proceed'))
            if reason!='delete before action':on_text(secret)
            prepared.set()
            assert release.wait(5)
            if reason=='delete before action':
                return dict(command=dict(action='open',argument='rider',intent='direct',evidence=question,
                                         decision='proceed',reference=None))
            if reason.endswith('synthesis failure'):raise RuntimeError('synthesis failed')
            return dict(**secret,audio=Path('47-0.wav').read_bytes(),findings='private',sources=['private'])
        def visible():
            return en['text'],ja['text'],last_reply,audio,astra_notes,list(web_sources)
        before=visible()
        with patch.dict(acknowledgments,{},clear=True),patch.object(engine,'reply',delayed), \
             patch.object(messagebox,'askyesno',return_value=True), \
             patch.object(sd,'play') as play_audio,patch.object(messagebox,'showwarning') as warning, \
             patch.object(action_ui,'dispatch') as dispatch:
            field.insert(0,question)
            submit()
            try:
                wait_until(prepared.is_set)
                pump(.1)
                assert visible()==before,reason
                if reason.startswith('delete'):
                    other=Memory(memory.path)
                    other.delete(ident)
                elif reason=='stop vision':end_live()
                else:pet.escape(None)
            finally:release.set()
            wait_until(lambda:not busy and not astra_pending)
            pet.refresh()
            assert visible()==before and pet.en['text']!=secret['en'],reason
            assert 'cancelled' in status['text'].lower(),(reason,status['text'])
            assert not memory.turns(ident)
            if reason.startswith('delete'):assert not other.turns(other.chat)
            play_audio.assert_not_called()
            dispatch.assert_not_called()
            warning.assert_not_called()
    reset()

def test_response_revocation():
    global live,latest
    save_preferences(replace(prefs,permissions={**prefs.permissions,'look':'Automatic'}))
    original=engine.reply
    def choose(data,**kwargs):
        if data['allow_screen']:
            return dict(request_screen=dict(processing='cloud_text',allow_upload=True,decision='proceed'))
        return original(data,**kwargs)
    pet.settings();pump(.1)
    assert app.winfo_viewable()
    for reason in ('stop vision','cancel task'):
        live=threading.Event()
        live.since=time.monotonic()
        live.mode='Text only'
        live.visual=None
        frame=Image.new('RGB',(32,32))
        mark=fingerprint(frame)
        live.words=('private text',mark,live.since)
        latest=frame,live.since,mark
        sync_live()
        entered=threading.Event();release=threading.Event()
        client=Mock()
        def create(**kwargs):
            entered.set()
            assert release.wait(5)
            return SimpleNamespace(output=[],output_text=json.dumps(dict(parts=[dict(ja='画像',en='secret')])))
        client.responses.create.side_effect=create
        with patch.object(engine,'reply',choose),patch.object(routing,'configured_key',return_value='test'), \
             patch.object(routing,'api_client',return_value=client),patch.object(spending,'log') as log, \
             patch.object(engine,'render_reply') as speak,patch.object(memory,'save') as save:
            field.delete(0,'end');field.insert(0,'Read my screen')
            submit()
            try:
                wait_until(entered.is_set)
                app.update_idletasks()
                if reason=='stop vision':
                    assert livebtn.winfo_viewable()
                    livebtn.invoke()
                else:
                    assert cancel_button.winfo_viewable() and not settings_button.winfo_viewable()
                    cancel_button.invoke()
                    assert busy and live is not None
            finally:
                release.set();idle()
                end_live()
            log.assert_called_once()
            speak.assert_not_called()
            save.assert_not_called()
            assert en['text']!='secret' and 'cancelled' in status['text'].lower(),status['text']
    field.delete(0,'end')
    assert settings_button.winfo_viewable() and not cancel_button.winfo_viewable()
    pet.show();pump(.1)
    # Check the SQLite commit boundary as well as the earlier UI checks.
    before=memory.turns(memory.chat)
    def deny():raise routing.ScreenCancelled()
    try:memory.save(memory.chat,'private text',dict(ja='画像',en='secret'),check=deny)
    except routing.ScreenCancelled:pass
    else:raise AssertionError('Revoked answer committed')
    assert memory.turns(memory.chat)==before

def test_cancel_action():
    enabled=replace(prefs,permissions={**prefs.permissions,'open':'Automatic'})
    save_preferences(enabled)
    entered=threading.Event();release=threading.Event()
    def pause(key,allowed):
        assert allowed()
        entered.set()
        assert release.wait(5)
        return 'synthetic app'
    with patch.object(actions,'discover_app',pause),patch.object(actions,'launch') as launch:
        action_ui.dispatch(globals(),('open','rider'))
        try:
            wait_until(entered.is_set)
            pet.refresh();app.update_idletasks()
            assert pet.cancel_button.winfo_viewable() and not pet.settings_button.winfo_viewable()
            pet.cancel_button.invoke()
            assert busy and str(field['state'])=='disabled'
        finally:
            release.set();idle()
        launch.assert_not_called()
        assert 'cancelled' in status['text'].lower()

def test_text_fallback():
    # Exercise the actual desktop worker, including its route selection.
    for reason in ('cancel','close'):
        entered=threading.Event();release=threading.Event()
        client=Mock()
        def reject(**kwargs):
            entered.set()
            assert release.wait(5)
            error=RuntimeError()
            error.status_code=429
            raise error
        client.responses.create.side_effect=reject
        with patch.object(routing,'configured_key',return_value='test'),patch.object(routing,'api_client',return_value=client), \
             patch.object(routing,'codex_selection') as fallback,patch.object(routing,'run_cli') as cli:
            field.delete(0,'end');field.insert(0,'Keep this local after cancellation')
            submit()
            try:
                wait_until(entered.is_set)
                if reason=='cancel':cancel_button.invoke()
                else:closing.set()
            finally:
                release.set();idle()
                closing.clear()
            fallback.assert_not_called()
            cli.assert_not_called()
            assert 'cancelled' in status['text'].lower(),status['text']
    field.delete(0,'end')

def test_images():
    for route in ('Luna','Astra','fallback','shutdown'):
        enabled=replace(prefs,permissions={**prefs.permissions,'look':'Automatic'})
        save_preferences(enabled)
        started=threading.Event()
        resume=threading.Event()
        def wait_for_revoke():
            started.set()
            assert resume.wait(4)
        def env():
            wait_for_revoke()
            return {}
        client=Mock()
        def prepare(_):
            if route in ('Luna','shutdown'):wait_for_revoke()
            return client
        error=RuntimeError()
        error.status_code=429
        client.responses.create.side_effect=error
        with patch.object(action_ui,'_grab_image',return_value=Image.new('RGB',(16,16))), \
             patch.object(routing,'configured_key',return_value='test'),patch.object(routing,'api_client',prepare), \
             patch.object(messagebox,'askyesno',return_value=True), \
             patch.object(routing,'codex_env',env),patch.object(routing,'run_cli') as send:
            if route=='Astra':globals()['astra_next']=True
            action_ui.dispatch(globals(),('look','read the screen'))
            try:
                wait_until(started.is_set)
                if route=='shutdown':closing.set()
                else:save_preferences(replace(enabled,permissions={**enabled.permissions,'look':'Blocked'}))
            finally:resume.set()
            wait_until(lambda:not busy and not astra_pending)
            send.assert_not_called()
            assert client.responses.create.call_count==int(route=='fallback')
            assert 'cancelled' in status['text'].lower(),status['text']

try:
    test_models()
    test_model_ownership()
    test_pending_settings()
    test_microphone()
    test_voice_transport()
    test_voice_cancel_in_transport()
    test_recording_cancel()
    test_decoder_failure()
    test_local_admission()
    test_decoder_process()
    test_voice_executor_deadline()
    test_voice_accounting(False)
    test_voice_accounting(True)
    test_stalled_close(False)
    test_stalled_close(True)
    test_slow_ledger('summary')
    test_slow_ledger('log_audio')
    test_voice_deadline()
    with patch.object(routing,'classify_shortcut',offline_shortcut), \
         patch.object(routing,'resolve_reference',offline_reference):
        test_screen_refusal()
        test_live_delivery()
        test_web_revocation()
        test_permission_scope()
        test_astra_preflight_cancellation()
        test_pending_replies()
        test_deleted_screen_consent()
        test_deleted_screen_transport()
        test_deleted_text_transport()
        test_history_controls()
        test_history_delete()
        test_screen_save_retry()
        test_delivery_gate()
        test_response_revocation()
        test_cancel_action()
        test_text_fallback()
        test_images()
    print('PASS: newest model wins, revoked audio, vocabulary and screen requests stayed local')
finally:close()
