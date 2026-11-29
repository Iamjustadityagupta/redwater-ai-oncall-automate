import sqlite3,json

def history(path,limit=30):
    with sqlite3.connect(path) as db:
        rows=db.execute("SELECT document FROM incidents ORDER BY rowid DESC LIMIT ?",(min(max(int(limit),1),100),)).fetchall()
    return [json.loads(row[0]) for row in rows]
