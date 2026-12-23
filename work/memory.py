"""Type T text-only conversation store. Each connection belongs to one operation."""
from pathlib import Path
import sqlite3, os, re, threading, uuid
from contextlib import contextmanager

class IncompatibleHistory(sqlite3.DatabaseError):pass
class MissingChat(sqlite3.IntegrityError):pass

class Memory:
    def __init__(self, path=None):
        # Keep database commits and publication of this window's selection
        # together. Other windows may intentionally use different chats.
        self._selection=threading.Lock()
        self.path = Path(path) if path else Path(os.environ['LOCALAPPDATA'])/'TypeT'/'memory.sqlite3'
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.secure_fts=sqlite3.sqlite_version_info>=(3,42,0)
        with self.connection() as db:
            # Readers can resume an initialized store alongside a reserved writer.
            db.execute('BEGIN')
            objects={row[0] for row in db.execute('SELECT name FROM sqlite_master')}
            required={'chats','state','turns','by_chat','terms','terms_config','add_terms','remove_terms'}
            if required<=objects and not self._needs_fts_upgrade(db):
                active=self._active(db)
                if active is not None:
                    self.chat=active
                    return
            # Drop the read snapshot before competing for the writer lock.
            # Recheck schema, migration and selection under that lock.
            db.rollback()
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1), active TEXT);
                CREATE TABLE IF NOT EXISTS turns(
                    id INTEGER PRIMARY KEY, chat TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                    stamp TEXT DEFAULT CURRENT_TIMESTAMP, user TEXT NOT NULL, ja TEXT NOT NULL, en TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS by_chat ON turns(chat,id);
                CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(user,en,tokenize='porter unicode61');
                CREATE TRIGGER IF NOT EXISTS add_terms AFTER INSERT ON turns BEGIN
                    INSERT INTO terms(rowid,user,en) VALUES(new.id,new.user,new.en);
                END;
                CREATE TRIGGER IF NOT EXISTS remove_terms AFTER DELETE ON turns BEGIN
                    DELETE FROM terms WHERE rowid=old.id;
                END;
            """)
            if self._needs_fts_upgrade(db):
                db.execute("INSERT INTO terms(terms,rank) VALUES('secure-delete',1)")
                # Remove segments left behind by deletions in earlier app versions.
                db.execute("INSERT INTO terms(terms) VALUES('rebuild')")
            active=self._active(db)
            self.chat=active if active is not None else self._new(db)

    def _needs_fts_upgrade(self,db):
        # Inspect the config before an older SQLite engine touches a format 5 index.
        if not self.secure_fts and db.execute(
                "SELECT 1 FROM terms_config WHERE k='version' AND v>=5").fetchone():
            raise IncompatibleHistory('Saved history requires SQLite 3.42 or newer.')
        return self.secure_fts and not db.execute(
            "SELECT 1 FROM terms_config WHERE k='secure-delete' AND v=1").fetchone()

    @contextmanager
    def connection(self,*,timeout=3):
        db=sqlite3.connect(self.path,timeout=timeout)
        try:
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA secure_delete=ON')
            with db:yield db
        finally:db.close()

    @staticmethod
    def _active(db):
        row=db.execute('SELECT active FROM state JOIN chats ON chats.id=state.active WHERE state.id=1').fetchone()
        return row[0] if row else None

    def _new(self,db,*,activate=True):
        ident=uuid.uuid4().hex
        db.execute('INSERT INTO chats VALUES(?)',(ident,))
        if activate:db.execute('INSERT OR REPLACE INTO state VALUES(1,?)',(ident,))
        return ident

    def new(self):
        with self._selection:
            with self.connection() as db:
                ident=self._new(db)
            self.chat=ident

    def ensure_chat(self):
        """Start an empty chat if another instance deleted this one's selection."""
        with self._selection:
            with self.connection() as db:
                ident=self.chat
                if db.execute('SELECT 1 FROM chats WHERE id=?',(ident,)).fetchone():return ident
                db.execute('BEGIN IMMEDIATE')
                if not db.execute('SELECT 1 FROM chats WHERE id=?',(ident,)).fetchone():
                    # A local repair must not replace another window's startup selection.
                    ident=self._new(db,activate=self._active(db) is None)
            self.chat=ident
            return ident

    def select(self,ident):
        with self._selection:
            with self.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                if not db.execute('SELECT 1 FROM chats WHERE id=?',(ident,)).fetchone():
                    raise MissingChat('Chat was deleted')
                db.execute('UPDATE state SET active=?',(ident,))
            self.chat=ident

    def delete(self,ident,*,timeout=3):
        with self._selection:
            selected=self.chat==ident
            with self.connection(timeout=timeout) as db:
                db.execute('DELETE FROM chats WHERE id=?',(ident,))
                if not self.secure_fts:
                    db.execute("INSERT INTO terms(terms) VALUES('rebuild')")
                needs_active=self._active(db) is None
                if selected or needs_active:
                    replacement=self._new(db,activate=needs_active)
            if selected:self.chat=replacement

    def require_chat(self,ident,*,timeout=3):
        """Check the original destination without selecting a replacement."""
        with self.connection(timeout=timeout) as db:
            if not db.execute('SELECT 1 FROM chats WHERE id=?',(ident,)).fetchone():
                raise MissingChat('Chat was deleted')

    def save(self,ident,user,answer,*,check=None,timeout=3):
        with self.connection(timeout=timeout) as db:
            # In rollback mode, acquire the reader-blocking lock before
            # checking authorization so COMMIT cannot wait behind a reader.
            if check is not None:
                db.execute('BEGIN EXCLUSIVE')
                check()
            # The insert checks chat identity atomically, even if another
            # window deleted it while this connection waited for a lock.
            try:
                db.execute('INSERT INTO turns(chat,user,ja,en) VALUES(?,?,?,?)',
                           (ident,user,answer['ja'],answer['en']))
            except sqlite3.IntegrityError as exc:
                if getattr(exc,'sqlite_errorcode',None)==sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                    raise MissingChat('Chat was deleted') from exc
                raise
            # SQLite can wait for another writer. Roll back if authorization
            # was withdrawn while the insert was blocked.
            if check is not None:check()

    def chats(self):
        with self.connection() as db:
            return db.execute("""SELECT chat,datetime(max(stamp),'localtime') AS stamp,count(*) AS n,
                (SELECT user FROM turns t WHERE t.chat=x.chat ORDER BY id LIMIT 1) AS title
                FROM turns x GROUP BY chat ORDER BY max(id) DESC""").fetchall()

    def turns(self,ident,limit=-1):
        with self.connection() as db:
            return self._turns(db,ident,limit)

    @staticmethod
    def _turns(db,ident,limit):
        return db.execute("""SELECT id,datetime(stamp,'localtime') AS stamp,user,ja,en
            FROM turns WHERE chat=? ORDER BY id DESC LIMIT ?""",(ident,limit)).fetchall()[::-1]

    def context(self,question,ident=None,*,include_history=True):
        if ident is not None:return self._read_context(question,ident,include_history)
        # A deletion may commit between selection and the first snapshot
        # read. Only implicit lookups may follow the replacement selection.
        while True:
            selected=self.ensure_chat()
            try:return self._read_context(question,selected,include_history)
            except MissingChat:continue

    def _read_context(self,question,ident,include_history):
        older=[]
        with self.connection() as db:
            # Read history and search results from the same snapshot.
            db.execute('BEGIN')
            if not db.execute('SELECT 1 FROM chats WHERE id=?',(ident,)).fetchone():
                raise MissingChat('Chat was deleted')
            if not include_history:return {}
            recent=self._turns(db,ident,6)
            if len(recent)==6:
                skip=set('the this that those about from with what when where how can could should would did does are was have you your our for and tell remember again please why who which said'.split())
                words=[w for w in dict.fromkeys(re.findall(r'[a-z0-9]{3,}',question.lower())) if w not in skip][:12]
                if words:
                    query=' OR '.join('"'+w+'"' for w in words)
                    older=db.execute("""SELECT t.user,t.ja,t.en FROM terms JOIN turns t ON t.id=terms.rowid
                        WHERE terms MATCH ? AND t.chat=? AND t.id<? ORDER BY rank,t.id DESC LIMIT 3""",
                        (query,ident,recent[0]['id'])).fetchall()[::-1]
        return dict(history=[dict(user=r['user'],reply=r['ja'],en=r['en']) for r in recent],
                    recalled=[dict(user=r['user'][:500],reply=r['ja'],en=r['en']) for r in older])
