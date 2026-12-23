"""Exercise both FTS deletion paths on disposable conversation databases."""
from pathlib import Path
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier,Event
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from unittest.mock import patch

from memory import Memory,MissingChat,IncompatibleHistory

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
    assert first==second==owner.chat
    assert Memory(path).chat==other.chat
    assert first not in (old,other.chat)
    with owner.connection() as db:
        assert {row[0] for row in db.execute('SELECT id FROM chats')}=={first,other.chat}
    assert {turn['user'] for turn in owner.turns(first)}=={'one','two'}
    assert not other.turns(other.chat)

def enable_wal(store):
    # Allow another window's write to commit while the test reader is open.
    with store.connection() as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0]=='wal'

def check_deleted_selection(path):
    store=Memory(path)
    old=store.chat
    store.save(old,'deleted',dict(ja='old',en='old'))
    selected,resume=Event(),Event()
    ensure=store.ensure_chat
    def pause_selection():
        ident=ensure()
        if ident==old:
            selected.set()
            assert resume.wait(5)
        return ident
    with patch.object(store,'ensure_chat',pause_selection),ThreadPoolExecutor(max_workers=1) as pool:
        pending=pool.submit(store.context,'hello')
        try:
            assert selected.wait(5)
            store.delete(old)
            replacement=store.chat
        finally:resume.set()
        assert pending.result(timeout=5)==dict(history=[],recalled=[])
    assert store.chat==replacement!=old
    try:store.context('hello',old)
    except MissingChat:pass
    else:raise AssertionError('Explicit lookup silently switched to another chat')

def check_snapshot(path):
    reader=Memory(path)
    enable_wal(reader)
    writer=Memory(path)
    old=reader.chat
    answer=dict(ja='test',en='test')
    reader.save(old,'older quartz',answer)
    for i in range(6):reader.save(old,f'current {i}',answer)
    turns=reader._turns
    def delete_between_queries(db,ident,limit):
        rows=turns(db,ident,limit)
        writer.delete(old)
        return rows
    with patch.object(reader,'_turns',delete_between_queries):
        context=reader.context('quartz')
    assert [r['user'] for r in context['history']]==[f'current {i}' for i in range(6)]
    assert [r['user'] for r in context['recalled']]==['older quartz']
    for include in (True,False):
        try:reader.context('quartz',old,include_history=include)
        except MissingChat:pass
        else:raise AssertionError('Deleted chat accepted as empty')
    assert reader.chat==old and not writer.turns(writer.chat)
    assert writer.context('quartz',writer.chat,include_history=False)=={}
    assert reader.context('quartz')==dict(history=[],recalled=[])
    assert Memory(path).chat==writer.chat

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


def check_busy_startup(path):
    first=Memory(path)
    answer=dict(ja='test',en='test')
    first.save(first.chat,'saved before startup',answer)
    with first.connection() as writer:
        writer.execute('BEGIN IMMEDIATE')
        second=Memory(path)
        assert second.chat==first.chat
        assert second.turns(second.chat)[0]['user']=='saved before startup'
    second.save(second.chat,'saved after startup',answer)
    assert first.turns(first.chat)[-1]['user']=='saved after startup'

with TemporaryDirectory() as tmp:
    guarded=Memory(Path(tmp)/'guarded.db')
    revoked=Event()
    def authorize():
        if revoked.is_set():raise PermissionError()
    with ThreadPoolExecutor(1) as pool:
        with guarded.connection() as reader:
            reader.execute('BEGIN')
            reader.execute('SELECT * FROM turns').fetchall()
            job=pool.submit(guarded.save,guarded.chat,'synthetic',dict(en='test',ja='test'),check=authorize)
            from concurrent.futures import wait
            assert not wait([job],timeout=.15).done
            revoked.set()
        assert isinstance(job.exception(timeout=4),PermissionError)
    assert not guarded.turns(guarded.chat)
    with guarded.connection() as reader:assert not reader.execute('SELECT * FROM terms').fetchall()

    check_busy_startup(Path(tmp)/'busy.db')
    check_selection(Path(tmp)/'race.db')
    check_concurrent_repair(Path(tmp)/'repair.db')
    check_deleted_selection(Path(tmp)/'deleted-selection.db')
    check_snapshot(Path(tmp)/'snapshot.db')
    owner=Memory(Path(tmp)/'different-selections.db')
    other=Memory(owner.path)
    old=owner.chat
    other.new()
    other.save(other.chat,'different conversation',dict(ja='test',en='test'))
    owner.delete(old)
    assert owner.chat not in (old,other.chat)
    assert owner.context('question')==dict(history=[],recalled=[])
    assert other.context('question')['history'][0]['user']=='different conversation'
    assert Memory(owner.path).chat==other.chat
    first=Memory(Path(tmp)/'two-windows.db')
    second=Memory(first.path)
    old=first.chat
    answer=dict(ja='test',en='test')
    first.save(old,'old question',answer)
    second.delete(old)
    second.save(second.chat,'unrelated conversation',answer)
    assert first.context('question')==dict(history=[],recalled=[])
    assert first.chat not in (old,second.chat)
    assert Memory(first.path).chat==second.chat
    first.save(first.chat,'new question',answer)
    assert [r['user'] for r in first.turns(first.chat)]==['new question']
    assert [r['user'] for r in second.turns(second.chat)]==['unrelated conversation']
    try:first.save(old,'late result',answer)
    except MissingChat:pass
    else:raise AssertionError('Delayed save redirected to another chat')
    try:first.require_chat(old)
    except MissingChat:pass
    else:raise AssertionError('Deleted destination still accepted')
    first.require_chat(first.chat)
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
    enable_wal(store)
    turns=store._turns
    def switch(db,ident,limit):
        result=turns(db,ident,limit)
        store.select(b)
        return result
    with patch.object(store,'_turns',switch):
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
        upgraded=Path(tmp)/'current.db'
        with sqlite3.connect(upgraded) as db:
            assert db.execute("SELECT v FROM terms_config WHERE k='version'").fetchone()[0]==5
        db.close()
        before=upgraded.read_bytes()
        with patch.object(sqlite3,'sqlite_version_info',(3,41,2)):
            try:Memory(upgraded)
            except IncompatibleHistory as error:assert '3.42' in str(error)
            else:raise AssertionError('Older SQLite accepted a format 5 index')
        assert upgraded.read_bytes()==before
        path=Path(tmp)/'legacy.db'
        with patch.object(sqlite3,'sqlite_version_info',(3,41,0)):
            legacy=Memory(path)
        legacy.save(legacy.chat,'quartzjigsaw',dict(ja='test',en='legacy'))
        with legacy.connection() as db:
            db.execute('DELETE FROM turns')
        assert b'quartzjigsaw' in segments(legacy)
        assert b'quartzjigsaw' not in segments(Memory(path))
print('PASS: deleted terms removed, retained chat searchable, legacy segments rebuilt')
