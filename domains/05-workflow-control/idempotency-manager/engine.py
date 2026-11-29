import sqlite3
from contextlib import closing
class IdempotencyStore:
    def __init__(self,path): self.path=path
    def claim(self,tenant,key,digest):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS claims(tenant TEXT,key TEXT,digest TEXT,PRIMARY KEY(tenant,key))")
            cursor=db.execute("INSERT OR IGNORE INTO claims VALUES(?,?,?)",(tenant,key,digest))
            if cursor.rowcount: return True
            if db.execute("SELECT digest FROM claims WHERE tenant=? AND key=?",(tenant,key)).fetchone()[0]!=digest: raise ValueError("idempotency conflict")
            return False
