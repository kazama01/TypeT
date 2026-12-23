from pathlib import Path
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
from unittest.mock import Mock,patch
sd.play=Mock()
def tick_now():
    if idle_timer:app.after_cancel(idle_timer)
    idle_due()
try:
    pump()
    assert prefs.idle_mode=='Luna API' and can_chat()
    with patch.object(engine,'idle_line',return_value=acknowledgments['idle'].next()) as generate:
        field.insert(0,'draft');tick_now();pump();assert not generate.called
        field.delete(0,'end');tick_now();pump()
        assert generate.called and idle_context and speech and not memory.turns(memory.chat)
        stop()
        tick_now();restart_idle();pump();assert not speech
        save_preferences(replace(prefs,idle_mode='Local only'))
        tick_now();pump();assert speech and generate.call_count==2
        stop()
    idle_recent_ja=idle_context[1]
    calls=[]
    def fake(data,image=None,on_text=None):
        if data.get('allow_screen') and 'screen' in data['text']:
            assert image is None and data['local_screen'] is None
            return dict(request_screen=dict(processing='cloud',allow_upload=True,decision='confirm'))
        calls.append((data,Image.open(image).size if image else None))
        answer=dict(audio=Path('47-0.wav').read_bytes(),ja='はい。',en='Test')
        if on_text:on_text(answer)
        return answer
    engine.reply=fake
    pet.entryvar.set('A blue one');pet.send_text();idle()
    assert calls[-1][0]['history'][-1]['reply']==idle_recent_ja and not idle_context
    stop()
    save_preferences(replace(prefs,idle_mode='Off'))
    assert not idle_timer and ms.load().idle_mode=='Off'
    second=Memory(memory.path)
    deleted=memory.chat
    second.delete(deleted)
    second.save(second.chat,'unrelated',dict(ja='test',en='test'))
    pet.entryvar.set('A fresh question');pet.send_text();idle()
    assert memory.chat not in (deleted,second.chat)
    assert calls[-1][0]['history']==[] and calls[-1][0]['text']=='A fresh question'
    assert [row['user'] for row in memory.turns(memory.chat)]==['A fresh question']
    stop()
    # The selection was valid at submit time, but vanished before the read.
    pinned=memory.chat
    read_context=memory.context
    def delete_first(question,ident,**kwargs):
        assert ident==pinned
        second.delete(ident)
        return read_context(question,ident,**kwargs)
    count=len(calls)
    with patch.object(memory,'context',delete_first),patch.object(memory,'save') as save:
        pet.entryvar.set('A question for the deleted chat');pet.send_text();idle()
        assert 'Chat deleted' in status['text'] and not busy and len(calls)==count
        save.assert_not_called()
    assert memory.chat==pinned and [r['user'] for r in second.turns(second.chat)]==['unrelated']
    memory.ensure_chat()
    restore()
    grab=Mock(return_value=Image.new('RGB',(600,400),'gray'))
    action_ui._grab_image=grab
    with patch.object(messagebox,'askyesno',return_value=False) as confirm:
        pet.entryvar.set('You can see on my screen.');pet.send_text();idle()
        assert confirm.called and not grab.called
        confirm.return_value=True
        pet.entryvar.set('I already activated it, so you should be able to see on my screen.');pet.send_text();idle()
        assert calls[-1][1]==(600,400) and grab.call_count==1
    stop()
    # Reopen the same disposable store under an exclusive writer. Shorten
    # SQLite's busy timeout to exercise a real retry without a long sleep.
    path=memory.path
    previous=memory.chat
    # After deletion, ensure_chat() intentionally preserves the other
    # window's startup choice until this window explicitly selects a chat.
    memory.select(previous)
    original_connect=sqlite3.connect
    attempts=[]
    def connect(*args,**kwargs):
        attempts.append(threading.get_ident())
        return original_connect(*args,**dict(kwargs,timeout=.05))
    ticks=[]
    with memory.connection() as writer:
        writer.execute('BEGIN EXCLUSIVE')
        with patch.object(sqlite3,'connect',connect):
            update('Opening history',True)
            worker(load_history,loaded)
            app.after(30,lambda:ticks.append(True))
            pump(.55)
            assert ticks and busy and len(attempts)>=2
            assert threading.main_thread().ident not in attempts
    idle()
    assert memory.path==path and memory.chat==previous and last_reply=='Test'
    pet.entryvar.set('After unlocking');pet.send_text();idle()
    assert Memory(path).turns(previous)[-1]['user']=='After unlocking'
    print('PASS: idle API mock, local backup, draft safety, reply context, settings, screen permission and synthetic image')
finally:close()
