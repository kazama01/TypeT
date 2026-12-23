"""Offline checks for ambiguous API outcomes and definitive rejections."""
from unittest.mock import patch
from openai import APITimeoutError,APIConnectionError
import httpx2
import routing
import json
import actions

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
                return json.dumps(dict(selection=dict(name='request_command',arguments=dict(action='copy',argument='',intent='implied',evidence='clipboard'))))
            codex.side_effect=select
            text='Put your previous answer on the clipboard.'
            args,route=routing.deliver('codex',text,None,False,commands=True,allow_screen=True)
            assert route=='Command requested' and actions.interpret(args,text)==(('copy',''),True)
            codex.side_effect=None
            for selection in ('cloud','cloud_text','local_only','clarify','not_needed'):
                screen=dict(processing=selection,allow_upload=selection in ('cloud','cloud_text'))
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
import guarded,psutil,sys,time,subprocess,tempfile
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
Path('ready').write_text(f'{os.getpid()} {child.pid}')
time.sleep(4)
Path('sent').touch()
"""
    command=[sys._base_executable,'-I','-S','-c']
    assert guarded.run_cli(command+['import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())'],
                           input=b'x'*100000,cwd=root,env=child_env(),timeout=5).stdout==b'x'*100000
    for revoke in (True,False):
        ready.unlink(missing_ok=True)
        def check():routing.check_screen(None,lambda:not ready.exists())
        started=time.monotonic()
        try:
            guarded.run_cli(command+[launcher],cwd=root,env=child_env(),timeout=8 if revoke else 1.5,
                            input=b'synthetic',check=check if revoke else None)
        except (routing.ScreenCancelled if revoke else subprocess.TimeoutExpired):pass
        else:raise AssertionError('CLI escaped cancellation')
        assert time.monotonic()-started<3 and not sent.exists()
        for pid in map(int,ready.read_text().split()):
            try:psutil.Process(pid).wait(timeout=2)
            except psutil.NoSuchProcess:pass
print('PASS: bounded CLI tree termination and screen cancellation')
