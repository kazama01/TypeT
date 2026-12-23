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
    assert not {'HF_TOKEN','AWS_SECRET_ACCESS_KEY','ANTHROPIC_API_KEY'} & env.keys()
    assert env['PATH']==os.environ['PATH']
    return env


with patch.dict(os.environ,OPENAI_API_KEY='dummy',OPENAI_PROJECT='dummy',CODEX_API_KEY='dummy',
                HF_TOKEN='dummy',AWS_SECRET_ACCESS_KEY='dummy',ANTHROPIC_API_KEY='dummy',
                LLAMA_API_KEY='inherited',LLAMA_ARG_API_KEY_FILE='unused'):
    with patch.object(routing,'run_cli',return_value=Mock(returncode=0,stdout=b'ok')) as run:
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
        assert actions.launch(plan,Mock(side_effect=[True,False])) is None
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

# Revalidate after control returns from Tk or a slow native query.
target=(1,2,3,4,5)
invoke=Mock()
position=Mock(return_value=True)
def grant():
    position.return_value=False
    return True
with patch.object(actions,'click_input_clear',return_value=True),patch.object(actions,'window_info',return_value=target), \
     patch.object(actions,'native_window',return_value=target[:4]),patch.object(actions,'control_at',return_value=(5,invoke)), \
     patch.object(actions,'cursor_at',position):
    assert actions.click((1,2),target,begin=grant) is False
    invoke.Invoke.assert_not_called()
allowed=threading.Event()
allowed.set()
def final_focus():
    allowed.clear()
    return target
with patch.object(actions,'notepad_target',return_value=target),patch.object(actions,'focus_snapshot',final_focus), \
     patch.object(actions.user,'SendMessageTimeoutW') as send:
    assert actions.insert(target,'text',allowed.is_set) is False
    send.assert_not_called()
print('PASS: click, edit and launch rejected after invalidation')

# Exercise the real digest checks under -O using tiny fixtures and a fake hub.
import sys,tempfile
vision_code="""
import hashlib,runpy,sys
from pathlib import Path
from types import SimpleNamespace

def download(repo,name,*,local_dir):
    if sys.argv[2]=='offline':raise RuntimeError('unexpected download')
    path=Path(local_dir,name)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b'corrupt' if name==sys.argv[2] else name.encode())
    return str(path)

sys.modules['huggingface_hub']=SimpleNamespace(hf_hub_download=download)
installer=runpy.run_path(sys.argv[1])
for name in installer['ASSETS']:
    installer['ASSETS'][name]=hashlib.sha256(name.encode()).hexdigest()
installer['install']()
"""
def run_vision_install(cwd,bad_name):
    return subprocess.run([sys._base_executable,'-I','-S','-O','-c',vision_code,Path('downloadvision.py').resolve(),bad_name],
                          cwd=cwd,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=8)

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp,'vision')
    root.mkdir()
    names=(local_vision.MODEL.name,local_vision.PROJ.name)
    for originals in ({},{name:b'original' for name in names}):
        for name,data in originals.items():(root/name).write_bytes(data)
        for bad_name in names:
            result=run_vision_install(tmp,bad_name)
            assert result.returncode and b'SHA-256 mismatch for '+bad_name.encode() in result.stderr, result.stderr
            assert b'OK' not in result.stdout
            assert {path.name:path.read_bytes() for path in root.iterdir()}==originals
    for mode in ('valid','offline'):
        result=run_vision_install(tmp,mode)
        assert result.returncode==0, result.stderr
        assert all((root/name).read_bytes()==name.encode() for name in names)
print('PASS: optimized vision installer verifies both models before replacing either and reuses valid files')

# Run the real speech installer under -O. Simulate the model's full size so
# the digest check runs on a tiny, deliberately corrupt file.
code="""
import io,runpy,sys,urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

stat=Path.stat
def model_stat(path,*args,**kwargs):
    info=stat(path,*args,**kwargs)
    if path.name in ('model.partial','model.bin'):
        return SimpleNamespace(st_size=483545366)
    return info

with patch.object(Path,'stat',model_stat),patch.object(urllib.request,'urlopen',lambda *a,**kw:io.BytesIO(b'corrupt')):
    runpy.run_path(sys.argv[1],run_name='__main__')
"""
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp,'speech-small.en')
    root.mkdir()
    for name,error in [('config.json',b'Size mismatch'),('model.bin',b'SHA-256 mismatch')]:
        if name=='model.bin':
            for asset,size in [('config.json',2657),('tokenizer.json',2128466),('vocabulary.txt',422309)]:
                (root/asset).write_bytes(bytes(size))
        target=root/name
        for cached in (False,True):
            if cached:target.write_bytes(b'original')
            result=subprocess.run([sys._base_executable,'-I','-S','-O','-c',code,Path('install_speech.py').resolve()],
                                  cwd=tmp,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=8)
            assert result.returncode and error+b' for '+name.encode() in result.stderr, (result.stdout,result.stderr)
            assert b'Verified '+name.encode() not in result.stdout
            if cached:assert target.read_bytes()==b'original'
            else:assert not target.exists()
print('PASS: optimized speech installer rejects corrupt downloads and preserves cached files')
