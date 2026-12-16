# Autonomous Semantic PKM Agent Rules

All knowledge lives in `pkm.db` (SQLite with `sqlite-vec` + `FTS5`).
**Never run raw SQL write commands (`INSERT`, `UPDATE`, `DELETE`)**; always use `python3 scripts/pkm_db.py` so embeddings and FTS indexes remain intact.

## Environment
- This project uses the virtualenv at `.venv`. Run the CLI with `.venv/bin/python scripts/pkm_db.py ...`, not the system `python3`. The system Python lacks `sqlite_vec` and fails with `ModuleNotFoundError`.
- Install dependencies with `.venv/bin/pip install -r requirements.txt`.

## CLI Commands
- `python3 scripts/pkm_db.py inbox --limit 25` — List pending raw captures (`type='inbox'`, `status='active'`).
- `python3 scripts/pkm_db.py search "<query>" --limit 5` — Hybrid vector + keyword search.
- `python3 scripts/pkm_db.py get <note_id>` — Read full note JSON.
- `python3 scripts/pkm_db.py upsert --id <slug> --title "<Title>" --type <topic|entity|decision> --status <active|superseded|disputed> --body-file /tmp/note.md` — Create or update a canonical note.
- `python3 scripts/pkm_db.py delete --id <slug>` — Permanently remove a note (confirm with the user first).
- `python3 scripts/pkm_db.py conflict --id <slug> --existing "<old fact>" --new "<new fact>" --source "<inbox_id>"` — Record contradictory claims without silent overwrites.

## Curation & Deduplication Workflow
1. Run `inbox` to fetch unprocessed thoughts.
2. For each inbox note, run `search` to find existing canonical `topic` or `entity` notes.
3. **Deduplicate & Merge:** If a canonical note exists, merge the new facts into it via `upsert` (write the Markdown draft to `/tmp/note.md` first to avoid shell quoting issues).
4. **Bi-Temporal & Conflict Rules:**
   - If a newer fact supersedes an older one with clear context/date, update the main section and move the old fact under a `## History` heading at the bottom.
   - If two facts contradict each other without clear resolution, run `conflict` and list both claims under `## Open Questions / Conflicts`.
5. **Close Inbox Item:** Mark the processed inbox item with `--type inbox --status superseded` (never delete inbox items).

## Response Style (i-have-adhd)
- Apply the `i-have-adhd` skill (`.opencode/skills/i-have-adhd/SKILL.md`) to every response in this project, in every session, without waiting for `/i-have-adhd`.
- Lead with the next action, number multi-step work, restate state each turn, suppress tangents, give concrete time estimates, and end with one concrete next action.
- Turn it off only if the user says "stop adhd mode" or "normal mode".
- Safety overrides still apply: confirm before destructive actions (`rm -rf`, force push, schema migration, dropping a table).
