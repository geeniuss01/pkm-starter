# Local-First SQLite Semantic PKM

Single-database PKM powered by SQLite (`WAL` mode + `sqlite-vec` + `FTS5`), local CPU embeddings (`fastembed`), and OpenCode.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 scripts/pkm_db.py init
```

## Capture a Thought

```bash
python3 scripts/pkm_db.py upsert \
  --id "inbox-$(date +%Y%m%d-%H%M%S)" \
  --title "Quick note" \
  --type inbox \
  --body "SQLite WAL mode allows concurrent reads while OpenCode curates."
```

## Run OpenCode Curation

Open this folder in `opencode` (which automatically reads `AGENTS.md`) or run headlessly:

```bash
opencode run "Curate all active inbox notes in pkm.db following AGENTS.md."
```

## Search Knowledge Base

```bash
python3 scripts/pkm_db.py search "concurrent database access"
```
