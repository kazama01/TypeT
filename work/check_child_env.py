"""Exercise subprocess boundaries without starting apps, GPU servers or Codex."""
import os
import subprocess
import threading
from pathlib import Path
from unittest.mock import Mock,patch

import actions
import local_vision
import routing


def check_env(call):
    env=call.kwargs['env']
    assert not any(k.upper().startswith(('OPENAI_','CODEX_API_KEY')) for k in env)
    assert env['PATH']==os.environ['PATH']
    return env


with patch.dict(os.environ,OPENAI_API_KEY='dummy',OPENAI_PROJECT='dummy',CODEX_API_KEY='dummy',
                LLAMA_API_KEY='inherited',LLAMA_ARG_API_KEY_FILE='unused'):
    with patch.object(subprocess,'run',return_value=Mock(returncode=0,stdout=b'ok')) as run:
        assert routing.codex('codex','test',routing.ASTRA)=='ok'
        check_env(run.call_args)
    with patch.object(subprocess,'Popen') as launch, patch.object(actions,'_start_apps') as probe:
        fake=b'{"Name":"Notepad","AppID":"test"}'
        real=b'{"Name":"Notepad","AppID":"Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"}'
        for entries in (fake,b'['+real+b','+real+b']'):
            probe.return_value=entries
            try:actions.discover_app('notepad')
            except FileNotFoundError:pass
            else:raise AssertionError('Untrusted or ambiguous app accepted')
            launch.assert_not_called()
        probe.return_value=b'['+fake+b','+real+b']'
        plan=actions.discover_app('notepad')
        assert actions.launch(plan,lambda:False) is None
        launch.assert_not_called()
        actions.launch(plan,lambda:True)
        assert launch.call_args.args[0][-1].endswith('Microsoft.WindowsNotepad_8wekyb3d8bbwe!App')
        try:actions.discover_app('skydive')
        except FileNotFoundError:pass
        else:raise AssertionError('Unregistered app accepted')
        assert launch.call_count==1
        probe.return_value=b'{"Name":"Skydive","AppID":"OpenAI.Codex_2p2nqsd0c76g0!Skydive"}'
        actions.launch(actions.discover_app('skydive'),lambda:True)
        check_env(probe.call_args)
        assert launch.call_count==2
        probe.return_value=b'{"Name":"Calculadora","AppID":"Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"}'
        assert actions.launch(actions.discover_app('calculator'),lambda:True)=='Calculadora'
        assert launch.call_args.args[0][-1].endswith('Microsoft.WindowsCalculator_8wekyb3d8bbwe!App')
        probe.return_value=b'{"Name":"Calculator","AppID":"untrusted"}'
        try:actions.discover_app('calculator')
        except FileNotFoundError:pass
        else:raise AssertionError('Untrusted app accepted')
        assert launch.call_count==3
        for call in launch.call_args_list:check_env(call)
        for intel in (True,False):
            viewer=local_vision.Viewer(threading.Event(),intel=intel)
            viewer.call=Mock(return_value={'status':'ok'})
            launch.return_value.poll.return_value=None
            launch.reset_mock()
            outputs=iter([b'Vulkan1: Intel',b'Vulkan0: Intel'] if intel
                         else [b'Vulkan2: NVIDIA GeForce RTX 5060'])
            def spawn(args,**kw):
                if '--list-devices' not in args:return launch.return_value
                proc=Mock()
                proc.wait.return_value=0
                proc.poll.return_value=0
                kw['stdout'].write(next(outputs))
                return proc
            launch.side_effect=spawn
            with patch.object(Path,'is_file',return_value=True),patch.object(local_vision,'guard_server',return_value=None), \
                 patch.object(local_vision,'spawn_guarded',launch):
                viewer.start()
            assert launch.call_args.kwargs['creationflags']&4
            for call in launch.call_args_list:check_env(call)
            env=check_env(launch.call_args)
            args=launch.call_args.args[0]
            assert all('LLAMA_API_KEY' not in call.kwargs['env'] for call in launch.call_args_list[:-1])
            assert 'LLAMA_ARG_API_KEY_FILE' not in env and env['LLAMA_API_KEY']==viewer.key
            assert os.environ['LLAMA_API_KEY']=='inherited'
            assert '--api-key' not in args and all(viewer.key not in arg for arg in args)
            assert args[args.index('--device')+1]==('Vulkan0' if intel else 'Vulkan2')
            if intel:assert env['GGML_VK_VISIBLE_DEVICES']=='1'
            launch.return_value.poll.return_value=0
            viewer.stop.set()
    assert os.environ['CODEX_API_KEY']=='dummy'
stop=threading.Event()
blocked=threading.Event()
proc=Mock()
proc.poll.return_value=None
def wait(timeout=None):
    if timeout==1:return 1
    blocked.set()
    stop.wait(timeout)
    raise subprocess.TimeoutExpired('probe',timeout)
proc.wait.side_effect=wait
with patch.object(Path,'is_file',return_value=True),patch.object(local_vision,'spawn_guarded',return_value=proc) as launch, \
     patch.object(local_vision,'guard_server',return_value=None):
    viewer=local_vision.Viewer(stop,intel=True)
    thread=threading.Thread(target=viewer.start)
    thread.start()
    assert blocked.wait(1)
    stop.set();thread.join(1)
    assert not thread.is_alive()
    launch.assert_called_once()
    proc.kill.assert_called_once()
    assert proc.wait.call_args.kwargs=={'timeout':1}
    proc.communicate.assert_not_called()
print('PASS: credentials isolated, app registration checked, GPU probe cancelled and reaped')
