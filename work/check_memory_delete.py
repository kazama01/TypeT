"""Exercise both FTS deletion paths on disposable conversation databases."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import patch

from memory import Memory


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
    store=Memory(Path(tmp)/'selection.db')
    b=store.chat
    answer=dict(ja='test',en='test')
    store.save(b,'unrelated jigsaw',answer)
    store.new()
    a=store.chat
    store.save(a,'correct jigsaw',answer)
    for i in range(7):store.save(a,f'current {i}',answer)
    turns=store.turns
    def switch(ident,limit):
        result=turns(ident,limit)
        store.select(b)
        return result
    with patch.object(store,'turns',switch):
        context=store.context('jigsaw')
    assert all(row['user'].startswith('current ') for row in context['history'])
    assert [row['user'] for row in context['recalled']]==['correct jigsaw']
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
