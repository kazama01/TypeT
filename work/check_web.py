from pathlib import Path
from unittest.mock import Mock,patch
import spending,tempfile
dbdir=tempfile.TemporaryDirectory()
spending.path=Path(dbdir.name)/'cost.db'
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
sd.play=lambda *a:None
routing.deliver=Mock(side_effect=AssertionError('No API'))
routing.api_client=Mock(side_effect=AssertionError('No API'))
def send_query(q):
    pet.entryvar.set(q);pet.send_text();pump(.1)
def wait_search():
    deadline=time.monotonic()+135
    while astra_pending and time.monotonic()<deadline:pump(.1)
    assert not astra_pending
try:
    assert web_lookup.query('Could you search online for Unity?',prefs.web_mode)=='Unity?'
    assert web_lookup.query('what is the latest Unity release?',prefs.web_mode) is None
    assert web_lookup.query('what is the latest Unity release?','Automatic')
    assert not web_lookup.safe_url('file:///etc') and not web_lookup.safe_url('javascript:alert(1)')
    w=preferences()
    next(c for c in widgets(w) if isinstance(c,ms.ttk.Notebook)).select(2)
    box=next(c for c in widgets(w) if isinstance(c,ms.ttk.Combobox) and c.get()=='Keyword only')
    box.set('Blocked');click(w,'Save')
    assert ms.load().web_mode=='Blocked'
    send_query('/web test')
    assert 'blocked' in status['text']
    save_preferences(replace(prefs,web_mode='Ask first'))
    with patch.object(messagebox,'askyesno',return_value=False):
        send_query('Search online for a test')
        assert 'cancelled' in status['text']
    save_preferences(replace(prefs,web_mode='Keyword only'))
    with patch.object(web_lookup,'run',side_effect=PermissionError):
        send_query('/web test');wait_search()
        assert 'failed' in route_info.get()
    before=spending.summary()
    send_query('Search online for the official Unity editor download archive.')
    assert astra_pending and not busy
    pet.entryvar.set('still typing');wait_search()
    print(route_info.get(),en['text'],web_sources[:1],flush=True)
    assert web_sources and field.get()=='still typing' and audio[:4]==b'RIFF'
    assert spending.summary()==before and spending.web_calls()[0]>0
    assert not routing.deliver.called and not routing.api_client.called
    stop();cancel_astra();pump()
    assert app.grab_current() and app.grab_current().title().endswith('web results')
    app.grab_current().destroy()
    print('PASS: live Codex search, settings, fail closed, sources and isolated usage')
finally:close()
