"""Offline usage accounting with a temporary ledger and synthetic responses."""
import json,tempfile,threading
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import spending,web_lookup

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

    summary=spending.summary
    entered=threading.Event()
    release=threading.Event()
    def pause(**kwargs):
        snapshot=summary(**kwargs)
        if 'result' in kwargs:
            entered.set()
            assert release.wait(4)
        return snapshot
    result=SimpleNamespace(id='test',service_tier='default',
        usage=SimpleNamespace(input_tokens=10,output_tokens=5,input_tokens_details=None))
    with patch.object(spending,'summary',pause),ThreadPoolExecutor(2) as pool:
        chat=pool.submit(spending.log,result)
        try:
            assert entered.wait(2)
            audio=pool.submit(spending.log_audio,10)
            assert not spending.changes.qsize()
        finally:release.set()
        chat.result(3);audio.result(3)
    assert spending.changes.get_nowait()[0]==1
    final=spending.changes.get_nowait()
    assert final[0]==2 and final==summary()
print('PASS: completed searches counted once and latest spending snapshot published last')
