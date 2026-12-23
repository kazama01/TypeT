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
        def create(*,model,file,timeout,keywords=None):return send(file)
        def client(_):
            started.set()
            assert resume.wait(4)
            return SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
        with patch.object(routing,'configured_key',return_value='test'),patch.object(routing,'api_client',client), \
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
        def pause(request):
            if len(requests)+1==attempt:
                started.set()
                assert resume.wait(4)
        def send(request):
            requests.append(request)
            return httpx2.Response(503,json={'error':{'message':'retry'}})
        def offline(**options):
            options['event_hooks']['request'].insert(0,pause)
            return httpx2.Client(transport=httpx2.MockTransport(send),**options)
        with patch.object(routing,'configured_key',return_value='test-only'), \
             patch.object(openai,'DefaultHttpxClient',offline),patch.object(routing,'_client',None), \
             patch.object(engine,'transcribe',return_value='local transcript') as local:
            client=routing.api_client('test-only')
            client.max_retries=attempt-1
            field.delete(0,'end');record();record()
            assert started.wait(4)
            save_preferences(replace(shared,cloud_voice=False))
            save_preferences(shared)
            resume.set();idle()
            assert len(requests)==attempt-1
            local.assert_called_once()
            assert field.get()=='local transcript'
            client.close()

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
             patch.object(routing,'child_env',env),patch.object(routing.subprocess,'run') as send:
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
    test_microphone()
    test_voice_transport()
    test_images()
    print('PASS: newest model wins, revoked audio, vocabulary and screen requests stayed local')
finally:close()
