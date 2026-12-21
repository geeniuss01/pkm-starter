import argparse
import json
import struct
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import pkm_db

FAKE_VECTOR = struct.pack("384f", *([0.0] * 384))


def make_args(**fields):
    return argparse.Namespace(**fields)


def upsert_note(note_id, title="Title", body="Body text", type="topic", status="active"):
    pkm_db.upsert(make_args(
        id=note_id, title=title, body=body, body_file=None, type=type, status=status,
    ))


class PkmDbTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.patches = [
            mock.patch.object(pkm_db, "DB_PATH", str(self.db_path)),
            mock.patch.object(pkm_db, "embed", return_value=FAKE_VECTOR),
        ]
        for p in self.patches:
            p.start()
        self.quiet = mock.patch("sys.stdout", new_callable=StringIO)
        self.quiet.start()

    def tearDown(self):
        self.quiet.stop()
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def row(self, note_id):
        with pkm_db.db() as c:
            return c.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()

    def count(self, table):
        with pkm_db.db() as c:
            return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


class UpsertTests(PkmDbTestCase):
    def test_creates_a_new_note(self):
        upsert_note("cab-1", title="Cab 1", body="Driver is Ravi", type="entity")

        note = self.row("cab-1")
        self.assertEqual(note["title"], "Cab 1")
        self.assertEqual(note["body"], "Driver is Ravi")
        self.assertEqual(note["type"], "entity")

    def test_updates_an_existing_note_and_keeps_created_at(self):
        upsert_note("cab-1", body="first")
        created = self.row("cab-1")["created_at"]

        upsert_note("cab-1", body="second")

        note = self.row("cab-1")
        self.assertEqual(note["body"], "second")
        self.assertEqual(note["created_at"], created)
        self.assertEqual(self.count("notes"), 1)

    def test_keeps_search_index_in_step_with_the_note(self):
        upsert_note("cab-1", body="first body")
        upsert_note("cab-1", body="second body")

        self.assertEqual(self.count("notes_fts"), 1)
        self.assertEqual(self.count("notes_vec"), 1)

    def test_reads_body_from_file(self):
        body_file = Path(self.tmp.name) / "note.md"
        body_file.write_text("From file", encoding="utf-8")

        pkm_db.upsert(make_args(
            id="cab-2", title="From file", body="", body_file=str(body_file),
            type="topic", status="active",
        ))

        self.assertEqual(self.row("cab-2")["body"], "From file")

    def test_refuses_an_empty_body(self):
        with self.assertRaises(SystemExit):
            upsert_note("cab-3", body="")


class CliTestCase(PkmDbTestCase):
    def run_cli(self, *argv):
        with mock.patch.object(sys, "argv", ["pkm_db.py", *argv]):
            with mock.patch("sys.stdout", new_callable=StringIO) as out:
                pkm_db.main()
        return out.getvalue()


class GetTests(CliTestCase):
    def test_prints_the_note_as_json(self):
        upsert_note("cab-1", title="Cab 1", body="Driver is Ravi", type="entity")

        note = json.loads(self.run_cli("get", "cab-1"))

        self.assertEqual(note["id"], "cab-1")
        self.assertEqual(note["title"], "Cab 1")
        self.assertEqual(note["body"], "Driver is Ravi")

    def test_missing_note_exits_with_error(self):
        with self.assertRaises(SystemExit):
            self.run_cli("get", "nope")


class DeleteTests(CliTestCase):
    def test_removes_note_from_notes_and_both_indexes(self):
        upsert_note("cab-1")

        self.run_cli("delete", "--id", "cab-1")

        self.assertIsNone(self.row("cab-1"))
        self.assertEqual(self.count("notes_fts"), 0)
        self.assertEqual(self.count("notes_vec"), 0)

    def test_leaves_other_notes_alone(self):
        upsert_note("cab-1")
        upsert_note("cab-2")

        self.run_cli("delete", "--id", "cab-1")

        self.assertIsNotNone(self.row("cab-2"))
        self.assertEqual(self.count("notes_fts"), 1)
        self.assertEqual(self.count("notes_vec"), 1)


class ListTests(CliTestCase):
    def test_newest_first_and_respects_limit(self):
        upsert_note("cab-1")
        upsert_note("cab-2")
        upsert_note("cab-3")
        with pkm_db.db() as c:
            c.execute("UPDATE notes SET created_at='2026-01-01' WHERE id='cab-1'")
            c.execute("UPDATE notes SET created_at='2026-03-01' WHERE id='cab-2'")
            c.execute("UPDATE notes SET created_at='2026-02-01' WHERE id='cab-3'")

        ids = [n["id"] for n in json.loads(self.run_cli("list", "--limit", "2"))]

        self.assertEqual(ids, ["cab-2", "cab-3"])


class InboxTests(CliTestCase):
    def test_returns_only_active_inbox_items(self):
        upsert_note("raw-1", type="inbox", status="active")
        upsert_note("raw-2", type="inbox", status="superseded")
        upsert_note("cab-1", type="entity", status="active")

        ids = [n["id"] for n in json.loads(self.run_cli("inbox"))]

        self.assertEqual(ids, ["raw-1"])


class ConflictTests(PkmDbTestCase):
    def conflict(self, note_id, existing="old fact", new="new fact", source="inbox-9"):
        pkm_db.conflict(make_args(id=note_id, existing=existing, new=new, source=source))

    def test_marks_note_disputed(self):
        upsert_note("cab-1", body="Driver is Ravi")

        self.conflict("cab-1")

        self.assertEqual(self.row("cab-1")["status"], "disputed")

    def test_adds_conflicts_heading_once_with_the_entry(self):
        upsert_note("cab-1", body="Driver is Ravi")

        self.conflict("cab-1", existing="Ravi", new="Suresh")

        body = self.row("cab-1")["body"]
        self.assertIn("## Open Questions / Conflicts", body)
        self.assertIn("existing: Ravi | new: Suresh | source: inbox-9", body)

    def test_second_conflict_appends_under_the_same_heading(self):
        upsert_note("cab-1", body="Driver is Ravi")

        self.conflict("cab-1", existing="Ravi", new="Suresh")
        self.conflict("cab-1", existing="Suresh", new="Arjun", source="inbox-10")

        body = self.row("cab-1")["body"]
        self.assertEqual(body.count("## Open Questions / Conflicts"), 1)
        self.assertIn("existing: Suresh | new: Arjun | source: inbox-10", body)

    def test_keeps_the_original_body(self):
        upsert_note("cab-1", body="Driver is Ravi")

        self.conflict("cab-1")

        self.assertTrue(self.row("cab-1")["body"].startswith("Driver is Ravi"))

    def test_unknown_note_exits_with_error(self):
        with self.assertRaises(SystemExit):
            self.conflict("missing")


class SearchTests(CliTestCase):
    def test_finds_a_note_by_keyword(self):
        upsert_note("cab-1", title="Cab 1", body="driver was slow to respond")
        upsert_note("cab-2", title="Cab 2", body="driver was polite")

        results = json.loads(self.run_cli("search", "slow"))

        self.assertEqual(results[0]["note_id"], "cab-1")
        self.assertIn("score", results[0])


if __name__ == "__main__":
    unittest.main()
