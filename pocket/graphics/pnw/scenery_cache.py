"""Disposable, bounded worker cache for mapped geometry. No Python objects on disk."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import zlib

MAX_TILE=4*1024**2
BUDGET=128*1024**2


def cache_key(kind,path,revision,*parts):
    # Bump the kind's version when changing its geometry or packed layout.
    return repr((kind,sys.byteorder,str(path),revision,*parts))


def database():
    root=Path(os.getenv('XDG_CACHE_HOME') or Path.home()/'.cache')/'pocket/rainier-walk'
    root.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(root/'scenery.sqlite',timeout=.02)
    try:
        db.execute('CREATE TABLE IF NOT EXISTS tiles (key TEXT UNIQUE, data BLOB)')
        return db
    except sqlite3.Error:
        db.close()
        raise


def read(key):
    try:
        with closing(database()) as db:
            row=db.execute('SELECT data FROM tiles WHERE key=? AND length(data)<=?',(key,MAX_TILE)).fetchone()
        if row and isinstance(row[0],bytes):
            stream=zlib.decompressobj()
            raw=stream.decompress(row[0],MAX_TILE)
            if stream.eof and not stream.unused_data:return raw
    except (sqlite3.Error,OSError,zlib.error):
        pass
    return None


def write(key,data):
    if not data or len(data)>MAX_TILE:return
    try:
        packed=zlib.compress(data,1)
        if len(packed)>MAX_TILE:return
        with closing(database()) as db,db:
            db.execute('INSERT OR REPLACE INTO tiles VALUES(?,?)',(key,packed))
            # Most inserts fit. Only scan blob lengths once the occupied
            # pages could actually exceed the limit.
            pages=db.execute('PRAGMA page_count').fetchone()[0]-db.execute('PRAGMA freelist_count').fetchone()[0]
            if pages*db.execute('PRAGMA page_size').fetchone()[0]<=BUDGET:return
            size=db.execute('SELECT sum(length(data)) FROM tiles').fetchone()[0]
            if size>BUDGET:
                # Free several pages at once. SQLite reuses them on the next insert.
                for rowid,n in db.execute('SELECT rowid,length(data) FROM tiles ORDER BY rowid'):
                    size-=n
                    if size<=BUDGET*7//8:break
                db.execute('DELETE FROM tiles WHERE rowid<=?',(rowid,))
    except (sqlite3.Error,OSError):
        pass  # A busy cache or read-only home must never prevent a trip.
