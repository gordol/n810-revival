"""Best-effort disk cache for complete, native 22.05 kHz mono lines.

Only the speech worker and the offline tools touch SQLite. A short-lived
connection on misses keeps the game independent of cache lifecycle/locking.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import zlib

MAX_BYTES=5*22050*2
BUDGET=64*1024*1024


def cache_path():
    root=Path(os.getenv('XDG_CACHE_HOME') or Path.home()/'.cache')
    return root/'pocket/rainier-walk/speech-v1.sqlite3'


class ClipCache:
    def __init__(self,path,version,budget=BUDGET):
        self.path=path
        self.version=version
        self.budget=budget

    def _key(self,request):
        data=json.dumps((sys.byteorder,self.version,request)).encode()
        return hashlib.sha256(data).digest()

    def _open(self):
        self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        return sqlite3.connect(self.path,timeout=.05)

    def get(self,request):
        key=self._key(request)
        try:
            with closing(self._open()) as db,db:
                row=db.execute('SELECT pcm,crc FROM clips WHERE id=? AND length(pcm) BETWEEN 2 AND ?',
                               (key,MAX_BYTES)).fetchone()
                if row and isinstance(row[0],bytes) and len(row[0])%2==0 and zlib.crc32(row[0])==row[1]:
                    db.execute('UPDATE clips SET used=? WHERE id=?',(time.time_ns(),key))
                    return row[0]
        except (OSError,sqlite3.Error):
            pass
        return None

    def put(self,request,pcm):
        if not 0<len(pcm)<=min(self.budget,MAX_BYTES) or len(pcm)%2:return False
        try:
            with closing(self._open()) as db,db:
                db.execute('CREATE TABLE IF NOT EXISTS clips (id BLOB PRIMARY KEY, used INTEGER, pcm BLOB, crc INTEGER)')
                db.execute('INSERT OR REPLACE INTO clips VALUES (?,?,?,?)',
                           (self._key(request),time.time_ns(),pcm,zlib.crc32(pcm)))
                excess=db.execute('SELECT sum(length(pcm)) FROM clips').fetchone()[0]-self.budget
                if excess>0:
                    for key,size in db.execute('SELECT id,length(pcm) FROM clips ORDER BY used').fetchall():
                        db.execute('DELETE FROM clips WHERE id=?',(key,))
                        excess-=size
                        if excess<=0:break
            return True
        except (OSError,sqlite3.Error):
            return False
