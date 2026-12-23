"""Type T estimates in integer nanodollars. No prompt, audio or key stored."""
import sqlite3,os,threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from contextlib import closing
from queue import SimpleQueue
changes=SimpleQueue()
audio_writes=ThreadPoolExecutor(max_workers=1,thread_name_prefix='voice-cost')
path=Path(os.environ['LOCALAPPDATA'])/'TypeT'/'usage.sqlite3'

def price(usage,tier):
    # https://developers.openai.com/api/docs/pricing — GPT-6 Luna USD per million
    d=usage.input_tokens_details
    cached=getattr(d,'cached_tokens',0) or 0
    writes=getattr(d,'cache_write_tokens',0) or 0
    long_writes=getattr(getattr(d,'cache_write_tokens_details',None),'ttl_12h_tokens',0) or 0
    regular=usage.input_tokens-cached-writes
    if regular<0 or long_writes>writes:raise ValueError('usage')
    inputs=100*regular+10*cached+125*(writes-long_writes)+250*long_writes
    output=500*usage.output_tokens
    cost=inputs*2+output*3//2 if usage.input_tokens>272000 else inputs+output
    return cost*(2 if tier in ('priority','fast') else 1)

def summary(result=None,*,audio_seconds=None):
    path.parent.mkdir(exist_ok=True,parents=True)
    with closing(sqlite3.connect(path)) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS spending(
            id TEXT PRIMARY KEY,day TEXT DEFAULT (date('now','localtime')),
            tier TEXT, input INTEGER,output INTEGER,cost INTEGER)""")
        if audio_seconds is not None:
            import uuid
            db.execute('INSERT INTO spending(id,tier,input,output,cost) VALUES(?,?,?,?,?)',
                (uuid.uuid4().hex,'gpt-transcribe',round(audio_seconds*1000),0,round(audio_seconds*75000)))
        if result is not None:
            u=result.usage
            db.execute('INSERT OR IGNORE INTO spending(id,tier,input,output,cost) VALUES(?,?,?,?,?)',
                (result.id,result.service_tier,u.input_tokens,u.output_tokens,price(u,result.service_tier)))
        count,total,today=db.execute("""SELECT count(*),sum(cost),
            sum(CASE WHEN day=date('now','localtime') THEN cost ELSE 0 END) FROM spending""").fetchone()
        last=db.execute('SELECT cost,tier,input,output FROM spending ORDER BY rowid DESC LIMIT 1').fetchone()
        return count,(total or 0)/1e9,(today or 0)/1e9,last

_publication=threading.Lock()

def _publish(**entry):
    # Commit and enqueue in the same order for both chat and voice.
    with _publication:
        try:changes.put(summary(**entry))
        except Exception:changes.put(None) # Accounting must never cause a second API request.

def log(result):
    _publish(result=result)

def log_audio(seconds):
    _publish(audio_seconds=seconds)

def web_calls(count=0):
    """Codex subscription searches are separate from API token charges."""
    try:
        path.parent.mkdir(exist_ok=True,parents=True)
        with closing(sqlite3.connect(path)) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS web_usage(day TEXT PRIMARY KEY, calls INTEGER)")
            if count:
                db.execute("""INSERT INTO web_usage VALUES(date('now','localtime'),?)
                    ON CONFLICT(day) DO UPDATE SET calls=calls+excluded.calls""",(count,))
            return db.execute("""SELECT coalesce(sum(calls),0),
                coalesce(sum(CASE WHEN day=date('now','localtime') THEN calls END),0) FROM web_usage""").fetchone()
    except (sqlite3.Error,OSError):return None

def mark_unresolved():
    """Keep only a timestamp. Never infer a charge or retry a request."""
    try:
        path.parent.mkdir(exist_ok=True,parents=True)
        with closing(sqlite3.connect(path,timeout=.2)) as db,db:
            db.execute('CREATE TABLE IF NOT EXISTS shutdown_warning(id INTEGER PRIMARY KEY, stamp TEXT)')
            db.execute("INSERT OR REPLACE INTO shutdown_warning VALUES(1,datetime('now','localtime'))")
    except (OSError,sqlite3.Error):changes.put(None)

def last_unresolved():
    if not path.is_file():return None
    try:
        with closing(sqlite3.connect(path,timeout=.2)) as db:
            row=db.execute('SELECT stamp FROM shutdown_warning WHERE id=1').fetchone()
            return row[0] if row else None
    except sqlite3.Error:return None
