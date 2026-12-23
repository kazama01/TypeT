"""Offline usage accounting with a temporary ledger and synthetic responses."""
import json,subprocess,sys,tempfile,threading
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from child_env import child_env
import guarded,spending,web_lookup

with tempfile.TemporaryDirectory() as tmp,patch.object(spending,'path',Path(tmp)/'ledger.db'):
    for calls in (1,2,3):
        items=[dict(type='web_search',action=dict(type='search'),
                    results=[dict(url='https://example.org' if calls!=2 else 'unsafe')]),
               dict(type='agent_message',text='bad JSON' if calls==1 else '{"parts":[]}')]
        events='\n'.join(json.dumps(dict(type='item.completed',item=item)) for item in items)
        try:answer=web_lookup.parse(events)
        except json.JSONDecodeError:assert calls==1
        except RuntimeError:assert calls==2
        else:assert calls==3 and answer[2]==1
        assert spending.web_calls()[0]==calls

    login=SimpleNamespace(returncode=0,stdout=b'Logged in using ChatGPT')
    search=dict(type='web_search',action=dict(type='search'),results=[dict(url='https://example.org')])
    first=dict(type='item.completed',item=dict(search,id='one'))
    second=dict(type='item.completed',item=dict(search,id='two'))
    parts=[dict(ja='確認しました。',en='Verified.',delivery='calm')]
    message=dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(dict(parts=parts))))

    # A file blocking the ledger directory must not hide a verified answer
    # or make the costs dialog report a misleading zero.
    blocked=Path(tmp)/'blocked'
    blocked.touch()
    with patch.object(spending,'path',blocked/'ledger.db'):
        assert web_lookup.parse('\n'.join(map(json.dumps,[first,message])))==(
            parts,[('https://example.org','example.org')],1)
        assert spending.web_calls() is None
    with patch.object(Path,'mkdir',side_effect=PermissionError):
        assert spending.web_calls(1) is None and spending.web_calls() is None

    skipped=[dict(type='item.started',item=first['item']),
             dict(type='item.completed',item=dict(search,action=dict(type='open_page')))]
    for code,events,count,success in [
        (1,[first,second,message],2,False),
        (0,[first,message,dict(type='turn.failed')],1,False),
        (1,[first,'truncated',second],2,False),
        (0,[first,'truncated',second,message],2,False),
        (1,skipped,0,False),
        (0,[*skipped,first,second,message],2,True),
    ]:
        raw='\n'.join(event if isinstance(event,str) else json.dumps(event) for event in events)
        result=SimpleNamespace(returncode=code,stdout=raw.encode())
        before=spending.web_calls()[0]
        with patch.object(web_lookup,'codex_env',return_value={}), \
             patch.object(web_lookup,'run_cli',side_effect=[login,result]):
            try:answer=web_lookup.run('codex','synthetic query','model')
            except RuntimeError as error:assert not success and str(error)=='Codex search failed'
            else:assert success and answer[2]==count
        assert spending.web_calls()[0]==before+count

    # A startup dependency failure must release the suspended worker and
    # preserve the cause. No search can have run before it is resumed.
    before=spending.web_calls()[0]
    children=[]
    original_spawn=guarded.spawn
    def observed_spawn(*args,**kw):
        child=original_spawn(*args,**kw)
        children.append(child)
        return child
    with patch.dict(sys.modules,{'psutil':None}),patch.object(guarded,'spawn',observed_spawn):
        try:guarded.run_cli([sys._base_executable,'-I','-S','-c','pass'],cwd=tmp,env=child_env(),timeout=3)
        except ModuleNotFoundError:pass
        else:raise AssertionError('Expected worker startup failure')
    assert len(children)==1 and children[0].poll() is not None
    assert spending.web_calls()[0]==before

    # Exercise the real pipe and job teardown with a local worker. Even a
    # complete-looking answer must be discarded when the worker stalls.
    for phase,expected in [('success',None),('failure',RuntimeError),
                           ('timeout',subprocess.TimeoutExpired),('revoked',web_lookup.WebCancelled)]:
        ready=Path(tmp)/phase
        events=[*skipped,first,second,message]
        raw='\n'.join(map(json.dumps,events))+'\n'
        if phase=='revoked':raw+='{"type":"item.completed","item":'
        script=f"""
import sys,time
from pathlib import Path
sys.stdin.buffer.read()
sys.stdout.buffer.write({raw.encode()!r})
sys.stdout.buffer.flush()
Path({str(ready)!r}).touch()
if {phase!r} in ('timeout','revoked'):time.sleep(30)
sys.exit(1 if {phase!r}=='failure' else 0)
"""
        def local_cli(command,**options):
            if 'login' in command:return login
            options['timeout']=1.5 if phase=='timeout' else 6
            return guarded.run_cli([sys._base_executable,'-I','-S','-c',script],**options)
        before=spending.web_calls()[0]
        with patch.object(web_lookup,'codex_env',child_env),patch.object(web_lookup,'run_cli',local_cli):
            def allowed():return phase!='revoked' or not ready.exists()
            try:answer=web_lookup.run('codex','synthetic query','model',allowed=allowed)
            except Exception as error:assert type(error) is expected,(phase,error)
            else:assert expected is None and answer[2]==2,phase
        assert ready.exists() and spending.web_calls()[0]==before+2,phase

    summary=spending.summary
    entered=threading.Event()
    release=threading.Event()
    contested=threading.Event()
    lock=spending._publication
    class ObservePublication:
        def __enter__(self):
            if lock.locked():contested.set()
            lock.acquire()
        def __exit__(self,*args):lock.release()
    def pause(**kwargs):
        snapshot=summary(**kwargs)
        if 'result' in kwargs:
            entered.set()
            assert release.wait(4)
        return snapshot
    result=SimpleNamespace(id='test',service_tier='default',
        usage=SimpleNamespace(input_tokens=10,output_tokens=5,input_tokens_details=None))
    with patch.object(spending,'summary',pause),patch.object(spending,'_publication',ObservePublication()),ThreadPoolExecutor(2) as pool:
        chat=pool.submit(spending.log,result)
        try:
            assert entered.wait(2)
            audio=pool.submit(spending.log_audio,10)
            assert contested.wait(2) and not spending.changes.qsize()
        finally:release.set()
        chat.result(3);audio.result(3)
    assert spending.changes.get_nowait()[0]==1
    final=spending.changes.get_nowait()
    assert final[0]==2 and final==summary()
print('PASS: completed searches counted once and latest spending snapshot published last')
