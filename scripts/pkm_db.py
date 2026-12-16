#!/usr/bin/env python3
import argparse, json, os, sqlite3, struct, sys
from datetime import datetime, timezone
from pathlib import Path
import sqlite_vec
from fastembed import TextEmbedding

DB_PATH = os.environ.get("PKM_DB_PATH", "pkm.db")
EMBED_DIM = 384
_embedder = None

def embed(text: str) -> bytes:
    global _embedder
    if _embedder is None:
        _embedder = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
    vec = next(_embedder.embed([text]))
    return struct.pack(f"{len(vec)}f", *vec)

def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    conn.executescript(f"""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS notes (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, type TEXT DEFAULT 'topic',
            status TEXT DEFAULT 'active', body TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(id UNINDEXED, title, body);
        CREATE VIRTUAL TABLE IF NOT EXISTS notes_vec USING vec0(note_id TEXT PRIMARY KEY, embedding float[{EMBED_DIM}]);
    """)
    return conn

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def upsert(args):
    body = Path(args.body_file).read_text(encoding="utf-8") if args.body_file else args.body
    if not body: sys.exit("Error: --body or --body-file required")
    ts = now()
    with db() as c:
        exists = c.execute("SELECT 1 FROM notes WHERE id=?", (args.id,)).fetchone()
        if exists:
            c.execute("UPDATE notes SET title=?,type=?,status=?,body=?,updated_at=? WHERE id=?", (args.title, args.type, args.status, body, ts, args.id))
        else:
            c.execute("INSERT INTO notes (id,title,type,status,body,created_at,updated_at) VALUES (?,?,?,?,?,?,?)", (args.id, args.title, args.type, args.status, body, ts, ts))
        c.execute("DELETE FROM notes_fts WHERE id=?", (args.id,))
        c.execute("INSERT INTO notes_fts (id,title,body) VALUES (?,?,?)", (args.id, args.title, body))
        c.execute("DELETE FROM notes_vec WHERE note_id=?", (args.id,))
        c.execute("INSERT INTO notes_vec (note_id,embedding) VALUES (?,?)", (args.id, embed(f"{args.title}\n{body}")))
    print(f"Upserted: {args.id}")

def conflict(args):
    with db() as c:
        old = c.execute("SELECT * FROM notes WHERE id=?", (args.id,)).fetchone()
    if not old: sys.exit(f"Not found: {args.id}")
    heading = "## Open Questions / Conflicts"
    entry = f"- {now()} | existing: {args.existing} | new: {args.new} | source: {args.source or 'unknown'}"
    body = old["body"].rstrip()
    body = f"{body}\n{entry}" if heading in body else f"{body}\n\n{heading}\n{entry}"
    upsert(argparse.Namespace(id=args.id, title=old["title"], type=old["type"], status="disputed", body=body, body_file=None))
    print(f"Conflict logged: {args.id}")

def search(args):
    with db() as c:
        v_rows = c.execute("SELECT v.note_id, n.title, n.type, n.status, substr(n.body,1,240) snippet, v.distance FROM notes_vec v JOIN notes n ON n.id=v.note_id WHERE v.embedding MATCH ? AND k=? ORDER BY v.distance", (embed(args.query), args.limit)).fetchall()
        v_rows = [r for r in v_rows if r["distance"] <= args.max_distance]
        f_rows = c.execute("SELECT f.id note_id, n.title, n.type, n.status, substr(n.body,1,240) snippet FROM notes_fts f JOIN notes n ON n.id=f.id WHERE notes_fts MATCH ? ORDER BY bm25(notes_fts) LIMIT ?", (args.query, args.limit)).fetchall()
    scores, recs = {}, {}
    for rows in (v_rows, f_rows):
        for i, r in enumerate(rows, 1):
            nid = r["note_id"]
            scores[nid] = scores.get(nid, 0.0) + 1.0 / (60 + i)
            recs.setdefault(nid, dict(r))
    out = [{**recs[k], "score": round(s, 4)} for k, s in sorted(scores.items(), key=lambda x: x[1], reverse=True)[:args.limit]]
    print(json.dumps(out, indent=2))

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    u = sub.add_parser("upsert")
    for k in ("--id", "--title"): u.add_argument(k, required=True)
    u.add_argument("--type", default="topic"); u.add_argument("--status", default="active")
    for k in ("--body", "--body-file"): u.add_argument(k, default="")
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--limit", type=int, default=5)
    s.add_argument("--max-distance", type=float, default=0.9)
    g = sub.add_parser("get"); g.add_argument("id")
    ib = sub.add_parser("inbox"); ib.add_argument("--limit", type=int, default=25)
    ls = sub.add_parser("list"); ls.add_argument("--limit", type=int, default=50)
    cf = sub.add_parser("conflict")
    for k in ("--id", "--existing", "--new"): cf.add_argument(k, required=True)
    cf.add_argument("--source", default="")
    d = sub.add_parser("delete"); d.add_argument("--id", required=True)
    a = p.parse_args()
    if a.cmd == "init": db(); print(f"Initialized {DB_PATH}")
    elif a.cmd == "upsert": upsert(a)
    elif a.cmd == "delete":
        with db() as c:
            c.execute("DELETE FROM notes WHERE id=?", (a.id,))
            c.execute("DELETE FROM notes_fts WHERE id=?", (a.id,))
            c.execute("DELETE FROM notes_vec WHERE note_id=?", (a.id,))
        print(f"Deleted: {a.id}")
    elif a.cmd == "search": search(a)
    elif a.cmd == "get":
        with db() as c:
            r = c.execute("SELECT * FROM notes WHERE id=?", (a.id,)).fetchone()
            print(json.dumps(dict(r), indent=2) if r else sys.exit(f"Not found: {a.id}"))
    elif a.cmd == "inbox":
        with db() as c:
            print(json.dumps([dict(r) for r in c.execute("SELECT id,title,created_at,body FROM notes WHERE type='inbox' AND status='active' LIMIT ?", (a.limit,))], indent=2))
    elif a.cmd == "list":
        with db() as c:
            print(json.dumps([dict(r) for r in c.execute("SELECT id,type,status,title,created_at FROM notes ORDER BY created_at DESC LIMIT ?", (a.limit,))], indent=2))
    elif a.cmd == "conflict": conflict(a)

if __name__ == "__main__":
    main()
