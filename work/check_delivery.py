"""Offline checks for ambiguous API outcomes and definitive rejections."""
from unittest.mock import patch
from openai import APITimeoutError,APIConnectionError
import httpx2
import routing
import json
import actions
from action_policy import ScreenGrant,Decision

request=httpx2.Request('POST','https://example.invalid/')
with patch.object(routing,'configured_key',return_value='test'), \
     patch.object(routing,'api_client') as client, \
     patch.object(routing,'codex',return_value='{"parts":[]}') as codex:
    create=client.return_value.responses.create
    for error in (APITimeoutError(request=request),APIConnectionError(request=request),RuntimeError()):
        if type(error) is RuntimeError:error.status_code=503
        create.side_effect=error
        try:routing.deliver('codex','question',None,False)
        except routing.UncertainDelivery as exc:assert 'unknown' in str(exc)
        else:raise AssertionError('Expected an uncertain outcome')
        codex.assert_not_called()
    def revoked_timeout(**kwargs):
        global allowed
        routing._before_send(None)
        allowed=False
        raise APITimeoutError(request=request)
    allowed=True
    create.side_effect=revoked_timeout
    with patch.object(routing.spending,'log') as charge:
        try:routing.deliver('codex','timeout',None,False,grant=ScreenGrant(lambda:allowed))
        except routing.UncertainDelivery:pass
        else:raise AssertionError('Lost ambiguous transport outcome')
        charge.assert_not_called()
        codex.assert_not_called()
    for status in (401,403,429):
        error=RuntimeError()
        error.status_code=status
        create.side_effect=error
        assert routing.deliver('codex','test',None,False)==([], 'Codex fallback')
    assert codex.call_count==3
    for key in ('test',None):
        with patch.object(routing,'configured_key',return_value=key):
            def select(*args,schema,**kwargs):
                choices=json.loads(schema.read_text())['properties']['selection']['anyOf']
                assert len(choices)==3
                return json.dumps(dict(selection=dict(name='request_command',arguments=dict(action='copy',argument='',intent='implied',evidence='clipboard',decision='confirm',reference=None))))
            codex.side_effect=select
            text='Put your previous answer on the clipboard.'
            args,route=routing.deliver('codex',text,None,False,commands=True,allow_screen=True)
            assert route=='Command requested' and actions.interpret(args,text)==(('copy',''),Decision.ASK)
            codex.side_effect=None
            for service,text,topic in [('web','Do an internet lookup for Unity','Unity'),
                                       ('astra','Have Astra diagnose the crash','diagnose the crash')]:
                proposal=dict(action=service,argument=topic,intent='direct',evidence=text,decision='proceed',reference=None)
                codex.return_value=json.dumps(dict(selection=dict(name='request_command',arguments=proposal)))
                args,route=routing.deliver('codex',text,None,False,commands=True,allow_screen=True)
                assert route=='Command requested'
                assert actions.interpret(args,text)==((service,topic),Decision.ASK)
            for selection in ('cloud','cloud_text','local_only','clarify','not_needed'):
                screen=dict(processing=selection,allow_upload=selection in ('cloud','cloud_text'),decision='proceed')
                codex.return_value=json.dumps(dict(selection=dict(name='request_current_screen',arguments=screen)))
                assert routing.deliver('codex','read my screen',None,False,allow_screen=True)==(screen,'Screen requested')
                assert routing.deliver('codex','read my screen',None,False,allow_screen=True,context_check=True)==(screen,'Screen requested')
                for bad in ({},dict(screen,allow_upload=0),dict(screen,allow_upload=not screen['allow_upload'])):
                    try:routing.unpack_selection('request_current_screen',bad,[routing.SCREEN_TOOL],'test')
                    except ValueError:pass
                    else:raise AssertionError('Invalid screen intent')
            try:routing.deliver('codex','hello',None,False,commands=True)
            except ValueError:pass
            else:raise AssertionError('Disabled screen selection was accepted')
print('PASS: no second submission after timeout, connection failure or server error')

# A synthetic CLI and its descendant keep inherited output handles open.
# Both must die on timeout or permission revocation.
import guarded,psutil,sys,time,subprocess,tempfile,threading
from pathlib import Path
from child_env import child_env
with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    ready=root/'ready'
    sent=root/'sent'
    launcher="""
import os,subprocess,sys,time
from pathlib import Path
child=subprocess.Popen([sys.executable,'-I','-S','-c','import time;time.sleep(30)'],
                       stdout=sys.stdout,stderr=sys.stderr)
Path('pending').write_text(f'{os.getpid()} {child.pid}')
Path('pending').replace('ready')
time.sleep(4)
Path('sent').touch()
"""
    command=[sys._base_executable,'-I','-S','-c']
    assert guarded.run_cli(command+['import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())'],
                           input=b'x'*100000,cwd=root,env=child_env(),timeout=5).stdout==b'x'*100000
    # Expiry during process creation must prevent the stdin handoff.
    original_spawn=guarded.spawn
    writes=[]
    def observe_spawn(*args,**kwargs):
        proc=original_spawn(*args,**kwargs)
        write=proc.stdin.write
        def observed(data):
            writes.append(data)
            return write(data)
        proc.stdin.write=observed
        return proc
    with patch.object(guarded,'spawn',observe_spawn):
        guarded.run_cli(command+['import sys;sys.stdin.read()'],cwd=root,env=child_env(),input=b'control',timeout=5)
        def expired():raise routing.ScreenCancelled()
        try:
            guarded.run_cli(command+["import sys;sys.stdin.read()"],cwd=root,env=child_env(),
                            input=b'private',timeout=5,before_input=expired)
        except routing.ScreenCancelled:pass
        else:raise AssertionError('Missing final check before CLI input')
        # A caller passing only the lifetime check gets the same writer gate.
        supervisor=threading.current_thread()
        def revoked_on_writer():
            if threading.current_thread() is not supervisor:raise routing.RequestCancelled()
        try:
            guarded.run_cli(command+["import sys;sys.stdin.read()"],cwd=root,env=child_env(),
                            input=b'private',timeout=5,check=revoked_on_writer)
        except routing.RequestCancelled:pass
        else:raise AssertionError('CLI writer skipped the lifetime check')
    assert writes==[b'control']
    for revoke in (True,False):
        ready.unlink(missing_ok=True)
        def check():routing.check_permission(ScreenGrant(lambda:not ready.exists()))
        started=time.monotonic()
        try:
            guarded.run_cli(command+[launcher],cwd=root,env=child_env(),timeout=8 if revoke else 1.5,
                            input=b'synthetic',check=check if revoke else None)
        except (routing.ScreenCancelled if revoke else subprocess.TimeoutExpired):pass
        else:raise AssertionError('CLI escaped cancellation')
        assert time.monotonic()-started<3 and not sent.exists()
        pids=list(map(int,ready.read_text().split()))
        assert len(set(pids))==len(pids)==2
        for pid in pids:
            try:psutil.Process(pid).wait(timeout=2)
            except psutil.NoSuchProcess:pass
print('PASS: bounded CLI tree termination and screen cancellation')

# Simulate a slow answer without sleeping for the 12-second OCR lifetime.
def delayed_cli(*args,check,before_input,**kwargs):
    global fresh,active
    before_input()
    fresh=False
    check()
    try:before_input()
    except routing.ScreenCancelled:pass
    else:raise AssertionError('Expired observation could be retransmitted')
    active=False
    try:check()
    except routing.ScreenCancelled:pass
    else:raise AssertionError('Revoked request still running')
    active=True
    return subprocess.CompletedProcess(args,0,b'answer')

with patch.object(routing,'run_cli',delayed_cli),patch.object(routing,'codex_env',return_value={}):
    for model in (routing.ASTRA,routing.LUNA):
        active=fresh=True
        grant=ScreenGrant(lambda:active,lambda:fresh)
        assert routing.codex('test','synthetic OCR',model,grant=grant)=='answer'
print('PASS: OCR expiry blocks a new submission while ongoing work honors revocation')

# The fallback classifier must keep the original turn's cancellation check
# through process creation, stdin and the wait for a response.
from unittest.mock import Mock
for phase in ('writer','wait'):
    active=True
    def pending(*args,before_input,check,**kwargs):
        global active
        check()
        if phase=='wait':before_input()
        active=False
        (before_input if phase=='writer' else check)()
        raise AssertionError('Unprotected text handoff')
    with patch.object(routing,'configured_key',return_value=None),patch.object(routing,'codex_env',return_value={}), \
         patch.object(routing,'run_cli',pending):
        try:routing.deliver('test','private conversation',None,False,commands=True,grant=lambda:active)
        except routing.RequestCancelled:pass
        else:raise AssertionError('Cancelled fallback finished')

# Revoke just before the SDK transport gets the request. The shared client
# must use the current worker's check and clear it even when the SDK throws.
import openai
sent=Mock()
def offline(**kwargs):
    def revoke(request):
        global active
        active=False
    kwargs['event_hooks']['request'].insert(0,revoke)
    return httpx2.Client(transport=httpx2.MockTransport(sent),**kwargs)
active=True
with patch.object(routing,'_client',None),patch.object(routing,'configured_key',return_value='test'), \
     patch.object(openai,'DefaultHttpxClient',offline),patch.object(routing,'codex') as fallback:
    try:routing.deliver('test','private',None,False,grant=ScreenGrant(lambda:active))
    except routing.ScreenCancelled:pass
    else:raise AssertionError('Revoked request reached transport')
    sent.assert_not_called()
    fallback.assert_not_called()
    assert routing._http_grant.get() is None
    routing._client.close()
print('PASS: pending fallback selection and HTTP input honor revocation')

# Use the SDK's actual client defaults with offline transports. A 307/308
# preserves the POST body, including any private text, pixels or audio.
import asyncio
async def check_redirects(code):
    requests=[]
    def redirect(req):
        requests.append((req.method,req.url.host))
        if len(requests)>1:raise AssertionError('Replayed a private POST')
        return httpx2.Response(code,headers={'Location':'https://other.invalid/replay'})
    transport=httpx2.MockTransport(redirect)
    sync,async_client=openai.DefaultHttpxClient,openai.DefaultAsyncHttpxClient
    with patch.object(openai,'DefaultHttpxClient',lambda **kw:sync(transport=transport,**kw)), \
         patch.object(openai,'DefaultAsyncHttpxClient',lambda **kw:async_client(transport=transport,**kw)), \
         patch.object(routing,'_client',None),patch.object(routing,'configured_key',return_value='test'), \
         patch.object(routing,'codex') as fallback,patch.object(routing.spending,'log') as charge:
        try:routing.deliver('test','synthetic',None,False)
        except openai.APIStatusError as exc:assert exc.status_code==code
        else:raise AssertionError('Accepted redirected chat response')
        finally:routing._client.close()
        assert requests==[('POST','api.openai.com')]
        fallback.assert_not_called()
        charge.assert_not_called()
        requests.clear()
        async with routing.transcription_client('test',lambda:None) as client:
            try:await client.audio.transcriptions.create(file=('mock.wav',b'fake','audio/wav'),model='gpt-transcribe')
            except openai.APIStatusError as exc:assert exc.status_code==code
            else:raise AssertionError('Accepted redirected audio response')
        assert requests==[('POST','api.openai.com')]
for status in (307,308):asyncio.run(check_redirects(status))
print('PASS: chat and voice reject 307 and 308 without replay')

# Count attempts below the SDK retry layer, with all network access mocked.
for failure in (httpx2.ReadTimeout,httpx2.ConnectError,503):
    attempts=[]
    def fail(request):
        attempts.append(request.method)
        if failure==503:return httpx2.Response(503,json={'error':{'message':'offline'}})
        raise failure('synthetic',request=request)
    http_client=openai.DefaultHttpxClient
    with patch.object(openai,'DefaultHttpxClient',lambda **kw:http_client(transport=httpx2.MockTransport(fail),**kw)), \
         patch.object(routing,'_client',None),patch.object(routing,'configured_key',return_value='test'), \
         patch.object(routing,'codex') as fallback,patch.object(routing.spending,'log') as charge:
        try:routing.deliver('test','synthetic',None,False)
        except routing.UncertainDelivery:pass
        else:raise AssertionError('Ambiguous delivery accepted')
        finally:routing._client.close()
        assert attempts==['POST'],attempts
        fallback.assert_not_called()
        charge.assert_not_called()

# Delete the chat immediately before the production HTTP hook runs.
from memory import Memory,MissingChat
from action_policy import RequestGrant
with tempfile.TemporaryDirectory() as folder:
    store=Memory(Path(folder)/'chat.db')
    other=Memory(store.path)
    ident=store.chat
    def available():
        try:store.require_chat(ident)
        except MissingChat:raise routing.RequestCancelled('Chat deleted')
        return True
    def offline_delete(**options):
        options['event_hooks']['request'].insert(0,lambda req:other.delete(ident))
        return httpx2.Client(transport=httpx2.MockTransport(sent),**options)
    with patch.object(openai,'DefaultHttpxClient',offline_delete),patch.object(routing,'_client',None), \
         patch.object(routing,'configured_key',return_value='test'):
        try:routing.deliver('test','history',None,False,grant=RequestGrant(lambda:True,chat_available=available))
        except routing.RequestCancelled as exc:assert 'deleted' in str(exc)
        else:raise AssertionError('Deleted history reached transport')
        finally:routing._client.close()
    sent.assert_not_called()
    assert other.chat!=ident and not other.turns(other.chat)
print('PASS: deletion prevented HTTP transport')
