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
    def prepare(name):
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
        engine.cancel_transcription()
        idle()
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

def test_images():
    for route in ('Luna','Astra','fallback'):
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
            if route=='Luna':wait_for_revoke()
            return client
        error=RuntimeError()
        error.status_code=429
        client.responses.create.side_effect=error
        with patch.object(action_ui,'_grab_image',return_value=Image.new('RGB',(16,16))), \
             patch.object(routing,'configured_key',return_value='test'),patch.object(routing,'api_client',prepare), \
             patch.object(routing,'codex_env',env),patch.object(routing,'run_cli') as send:
            if route=='Astra':globals()['astra_next']=True
            action_ui.dispatch(globals(),('look','read the screen'))
            pump(.75)
            assert started.is_set(),route
            save_preferences(replace(enabled,permissions={**enabled.permissions,'look':'Blocked'}))
            resume.set();pump(.65)
            send.assert_not_called()
            assert client.responses.create.call_count==int(route=='fallback')
            assert 'cancelled' in status['text'].lower(),status['text']

try:
    test_models()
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
    test_images()
    print('PASS: newest model wins, revoked audio, vocabulary and screen requests stayed local')
finally:close()
