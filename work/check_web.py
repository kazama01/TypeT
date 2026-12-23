from pathlib import Path
from unittest.mock import Mock,patch
import spending,tempfile,sys,json
from types import SimpleNamespace
dbdir=tempfile.TemporaryDirectory()
spending.path=Path(dbdir.name)/'cost.db'
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
sd.play=lambda *a:None
routing.deliver=Mock(side_effect=AssertionError('No API'))
routing.api_client=Mock(side_effect=AssertionError('No API'))
routing.classify_shortcut=Mock(return_value=dict(decision='proceed',reference=None))
online='--live' in sys.argv
before=spending.summary()
base_count=spending.web_calls()[0]
def check_usage(delta):
    assert spending.summary()==before
    assert spending.web_calls()[0]==base_count+delta
def offline(command,**kw):
    if 'login' in command:return SimpleNamespace(returncode=0,stdout=b'Logged in using ChatGPT')
    kw['before_input']()
    items=[dict(type='web_search',id=str(i),action=dict(type='search'),
                results=[dict(url='https://example.invalid/verified')]) for i in range(2)]
    parts=[dict(ja='確認しました。',en='Verified.',delivery='calm')]
    items.append(dict(type='agent_message',text=json.dumps(dict(parts=parts))))
    data='\n'.join(json.dumps(dict(type='item.completed',item=item)) for item in items)
    return SimpleNamespace(returncode=0,stdout=data.encode())
if not online:
    web_lookup.run_cli=offline
    web_lookup.codex_env=lambda:{}
def send_query(q):
    pet.entryvar.set(q);pet.send_text();idle();pump(.1)
def wait_search():
    deadline=time.monotonic()+135
    while astra_pending and time.monotonic()<deadline:pump(.1)
    assert not astra_pending
try:
    assert not web_lookup.safe_url('file:///etc') and not web_lookup.safe_url('javascript:alert(1)')
    w=preferences()
    next(c for c in widgets(w) if isinstance(c,ms.ttk.Notebook)).select(2)
    box=next(c for c in widgets(w) if isinstance(c,ms.ttk.Combobox) and c.get()=='Keyword only')
    box.set(web_lookup.MEMORY_WEB);click(w,'Save')
    assert ms.load().web_mode==prefs.web_mode==web_lookup.MEMORY_WEB
    w=preferences()
    box=next(c for c in widgets(w) if isinstance(c,ms.ttk.Combobox) and c.get()==web_lookup.MEMORY_WEB)
    box.set('Blocked');click(w,'Save')
    assert ms.load().web_mode=='Blocked'
    send_query('/web test')
    assert 'blocked' in status['text']
    check_usage(0)
    save_preferences(replace(prefs,web_mode='Ask first'))
    with patch.object(messagebox,'askyesno',return_value=False):
        send_query('/web a test')
        assert 'cancelled' in status['text']
    check_usage(0)
    save_preferences(replace(prefs,web_mode='Keyword only'))
    with patch.object(web_lookup,'run',side_effect=PermissionError):
        send_query('/web test');wait_search()
        assert 'failed' in route_info.get()
    check_usage(0)
    with patch.object(messagebox,'askyesno',return_value=True) as review:
        send_query('/web the official Unity editor download archive.')
        review.assert_called_once()
    assert astra_pending and not busy
    pet.entryvar.set('still typing');wait_search()
    print(route_info.get(),en['text'],web_sources[:1],flush=True)
    assert web_sources and field.get()=='still typing' and audio[:4]==b'RIFF'
    if online:assert spending.summary()==before and spending.web_calls()[0]>base_count
    else:check_usage(2)
    assert not routing.deliver.called and not routing.api_client.called
    stop();cancel_astra();pump()
    assert app.grab_current() and app.grab_current().title().endswith('web results')
    app.grab_current().destroy()
    if not online:
        started=threading.Event()
        def accepted(*args,**kwargs):
            started.set()
            assert closing.wait(5)
            spending.web_calls(1)
            raise web_lookup.WebCancelled()
        with patch.object(web_lookup,'run',side_effect=accepted) as worker_call:
            send_query('/web shutdown')
            assert started.wait(2)
            close()
            worker_call.assert_called_once()
            check_usage(3)
            assert spending.last_unresolved() is None
    print('PASS: Codex search, settings, fail closed, sources and isolated usage')
finally:
    if not closing.is_set():close()
