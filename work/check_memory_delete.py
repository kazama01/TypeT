"""Exercise both FTS deletion paths on disposable conversation databases."""
from pathlib import Path
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from unittest.mock import patch

from memory import Memory

def check_selection(path):
    first=Memory(path)
    target=first.chat
    first.new()
    second=Memory(path)
    connection=first.connection
    blocked=[]
    def before_update(sql):
        if sql.startswith('UPDATE state'):
            with second.connection() as other:
                other.execute('PRAGMA busy_timeout=20')
                try:other.execute('DELETE FROM chats WHERE id=?',(target,))
                except sqlite3.OperationalError as error:blocked.append('locked' in str(error))
    @contextmanager
    def traced():
        with connection() as db:
            db.set_trace_callback(before_update)
            yield db
    with patch.object(first,'connection',traced):
        first.select(target)
    assert blocked==[True] and Memory(path).chat==target
    second.delete(target)
    try:first.select(target)
    except sqlite3.IntegrityError:pass
    else:raise AssertionError('Selected a deleted chat')
    with second.connection() as db:
        db.execute('UPDATE state SET active=?',(target,))
    repaired=Memory(path)
    assert repaired.chat!=target and repaired.chat==Memory(path).chat
    repaired.save(repaired.chat,'after repair',dict(ja='test',en='test'))


def check_concurrent_repair(path):
    owner=Memory(path)
    other=Memory(path)
    old=owner.chat
    other.delete(old)
    barrier=Barrier(2,timeout=3)
    def repair(message):
        with owner.connection() as db:
            assert not db.execute('SELECT 1 FROM chats WHERE id=?',(old,)).fetchone()
        barrier.wait()
        selected=owner.ensure_chat()
        owner.save(selected,message,dict(ja='test',en='test'))
        return selected
    with ThreadPoolExecutor(max_workers=2) as pool:
        first,second=pool.map(repair,('one','two'))
    assert first==second==owner.chat==Memory(path).chat
    assert first not in (old,other.chat)
    with owner.connection() as db:
        assert {row[0] for row in db.execute('SELECT id FROM chats')}=={first,other.chat}
    assert {turn['user'] for turn in owner.turns(first)}=={'one','two'}
    assert not other.turns(other.chat)

def segments(store):
    with store.connection() as db:
        return b''.join(row[0] for row in db.execute('SELECT block FROM terms_data'))


def check(path,version):
    with patch.object(sqlite3,'sqlite_version_info',version):
        store=Memory(path)
    old=store.chat
    answer=dict(ja='test',en='english')
    for i in range(9):
        store.save(old,f'quartzjigsaw entry {i}',answer)
    store.new()
    store.save(store.chat,'survivorword',answer)
    assert b'quartzjigsaw' in segments(store)
    store.delete(old)
    assert b'quartzjigsaw' not in segments(store)
    assert b'quartzjigsaw' not in path.read_bytes()
    with store.connection() as db:
        assert db.execute("SELECT user FROM terms WHERE terms MATCH 'survivorword'").fetchone()[0]=='survivorword'
        assert not db.execute("SELECT rowid FROM terms WHERE terms MATCH 'quartzjigsaw'").fetchall()
    assert len(Memory(path).turns(store.chat))==1


with TemporaryDirectory() as tmp:
    check_selection(Path(tmp)/'race.db')
    check_concurrent_repair(Path(tmp)/'repair.db')
    owner=Memory(Path(tmp)/'different-selections.db')
    other=Memory(owner.path)
    old=owner.chat
    other.new()
    other.save(other.chat,'different conversation',dict(ja='test',en='test'))
    owner.delete(old)
    assert owner.chat not in (old,other.chat)
    assert owner.context('question')==dict(history=[],recalled=[])
    assert other.context('question')['history'][0]['user']=='different conversation'
    first=Memory(Path(tmp)/'two-windows.db')
    second=Memory(first.path)
    old=first.chat
    answer=dict(ja='test',en='test')
    first.save(old,'old question',answer)
    second.delete(old)
    second.save(second.chat,'unrelated conversation',answer)
    assert first.context('question')==dict(history=[],recalled=[])
    assert first.chat not in (old,second.chat)
    first.save(first.chat,'new question',answer)
    assert [r['user'] for r in first.turns(first.chat)]==['new question']
    assert [r['user'] for r in second.turns(second.chat)]==['unrelated conversation']
    try:first.save(old,'late result',answer)
    except sqlite3.IntegrityError:pass
    else:raise AssertionError('Delayed save redirected to another chat')
    store=Memory(Path(tmp)/'selection.db')
    b=store.chat
    answer=dict(ja='test',en='test')
    store.save(b,'unrelated jigsaw',answer)
    store.new()
    a=store.chat
    subtitles=dict(ja='日本語の返事',en='Distinctive subtitle jigsaw')
    store.save(a,'subtitle example',subtitles)
    assert store.context('distinctive')['history'][-1]==dict(user='subtitle example',reply=subtitles['ja'],en=subtitles['en'])
    store.save(a,'correct jigsaw',answer)
    for i in range(7):store.save(a,f'current {i}',answer)
    assert store.context('distinctive')['recalled']==[dict(user='subtitle example',reply=subtitles['ja'],en=subtitles['en'])]
    turns=store.turns
    def switch(ident,limit):
        result=turns(ident,limit)
        store.select(b)
        return result
    with patch.object(store,'turns',switch):
        context=store.context('jigsaw')
    assert all(row['user'].startswith('current ') for row in context['history'])
    assert sorted(row['user'] for row in context['recalled'])==['correct jigsaw','subtitle example']
    store.save(a,'delayed',answer)
    assert store.chat==Memory(store.path).chat==b and store.turns(a)[-1]['user']=='delayed'
    store.new()
    store.save(b,'another delayed save',answer)
    assert store.chat==Memory(store.path).chat and store.chat!=b
    check(Path(tmp)/'current.db',sqlite3.sqlite_version_info)
    check(Path(tmp)/'fallback.db',(3,41,0))
    if sqlite3.sqlite_version_info>=(3,42,0):
        path=Path(tmp)/'legacy.db'
        with patch.object(sqlite3,'sqlite_version_info',(3,41,0)):
            legacy=Memory(path)
        legacy.save(legacy.chat,'quartzjigsaw',dict(ja='test',en='legacy'))
        with legacy.connection() as db:
            db.execute('DELETE FROM turns')
        assert b'quartzjigsaw' in segments(legacy)
        assert b'quartzjigsaw' not in segments(Memory(path))
print('PASS: deleted terms removed, retained chat searchable, legacy segments rebuilt')
