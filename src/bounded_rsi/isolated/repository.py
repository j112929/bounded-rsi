import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from .protocol import sha, canonical

class Repository:
    """Each role owns a separate SQLite database. Transactions serialize pointer updates."""
    def __init__(self,path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True,exist_ok=True)
        with self.transaction() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS objects(id TEXT PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS control(id TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY, body TEXT NOT NULL, previous TEXT NOT NULL, hash TEXT NOT NULL);
                CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END;
                CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END;
                CREATE TRIGGER IF NOT EXISTS objects_no_update BEFORE UPDATE ON objects BEGIN SELECT RAISE(ABORT,'immutable'); END;
                CREATE TRIGGER IF NOT EXISTS objects_no_delete BEFORE DELETE ON objects BEGIN SELECT RAISE(ABORT,'immutable'); END;
            ''')

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path,timeout=5)
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally: db.close()

    def put(self,db,kind,body):
        identifier=sha(body)
        db.execute('INSERT OR IGNORE INTO objects VALUES(?,?,?)',(identifier,kind,canonical(body).decode()))
        return identifier
    def get(self,db,identifier,kind=None):
        row=db.execute('SELECT kind,body FROM objects WHERE id=?',(identifier,)).fetchone()
        if not row or (kind and row[0]!=kind): raise ValueError('object not found')
        body=json.loads(row[1])
        if sha(body)!=identifier: raise PermissionError('object integrity violation')
        return body
    def objects(self,db,kind):
        return [json.loads(row[0]) for row in db.execute('SELECT body FROM objects WHERE kind=? ORDER BY rowid',(kind,))]
    def read(self,db,key,default=None):
        row=db.execute('SELECT body FROM control WHERE id=?',(key,)).fetchone()
        return json.loads(row[0]) if row else default
    def write(self,db,key,body):
        db.execute('INSERT INTO control VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(key,canonical(body).decode()))
    def audit(self,db,role,action,reference):
        row=db.execute('SELECT hash FROM audit ORDER BY seq DESC LIMIT 1').fetchone()
        previous=row[0] if row else '0'*64
        body={'role':role,'action':action,'reference':reference,'timestamp':time.time()}
        db.execute('INSERT INTO audit(body,previous,hash) VALUES(?,?,?)',(canonical(body).decode(),previous,sha([previous,body])))
    def verify_audit(self,db):
        previous='0'*64
        for body,parent,digest in db.execute('SELECT body,previous,hash FROM audit ORDER BY seq'):
            if parent!=previous or digest!=sha([previous,json.loads(body)]): return False
            previous=digest
        return True
