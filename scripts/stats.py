import re
import sqlite3
from collections import Counter, defaultdict

import sqlite_vec

META = re.compile(r"^- \*\*(.+?):\*\*\s*(.+?)\s*$", re.MULTILINE)

c = sqlite3.connect("file:pkm.db?mode=ro", uri=True)
c.enable_load_extension(True)
sqlite_vec.load(c)
q = lambda s: c.execute(s).fetchall()

print("== Totals ==")
print("notes:", q("SELECT COUNT(*) FROM notes")[0][0])
for t, s, n in q("SELECT type, status, COUNT(*) FROM notes GROUP BY type, status"):
    print(f"  {t} / {s}: {n}")
print("embeddings:", q("SELECT COUNT(*) FROM notes_vec")[0][0])
print("fts rows:", q("SELECT COUNT(*) FROM notes_fts")[0][0])

values = defaultdict(Counter)
note_ids = defaultdict(set)
for note_id, body in q("SELECT id, body FROM notes"):
    for key, value in META.findall(body or ""):
        values[key.strip()][value.strip()] += 1
        note_ids[key.strip()].add(note_id)

print("\n== Metadata fields (from note bodies) ==")
for key in sorted(values, key=lambda k: -len(note_ids[k])):
    distinct = values[key]
    print(f"{key}: {len(note_ids[key])} notes, {sum(distinct.values())} tags, {len(distinct)} distinct values")
    for value, n in distinct.most_common(5):
        print(f"  {value}: {n}")

print("\n== Topics ==")
for i, t in q("SELECT id, title FROM notes WHERE type='topic'"):
    print(f"  {i}: {t}")
