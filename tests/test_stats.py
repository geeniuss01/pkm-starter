import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import stats


class ParseMetadataTests(unittest.TestCase):
    def test_extracts_key_and_value_lines(self):
        body = "# Cab\n- **Driver:** Ravi\n- **Language:** Telugu\n"
        self.assertEqual(
            stats.parse_metadata(body),
            [("Driver", "Ravi"), ("Language", "Telugu")],
        )

    def test_key_with_spaces(self):
        self.assertEqual(
            stats.parse_metadata("- **Age group:** Middle aged"),
            [("Age group", "Middle aged")],
        )

    def test_ignores_lines_that_do_not_start_with_the_pattern(self):
        body = "Some text - **Conduct:** Slow\n  - **Conduct:** Slow\n"
        self.assertEqual(stats.parse_metadata(body), [])

    def test_strips_trailing_whitespace_from_value(self):
        self.assertEqual(
            stats.parse_metadata("- **Conduct:**   Slow   \n"),
            [("Conduct", "Slow")],
        )

    def test_repeated_key_lines_are_all_returned(self):
        body = "- **Language:** Telugu\n- **Language:** Kannada\n"
        self.assertEqual(
            stats.parse_metadata(body),
            [("Language", "Telugu"), ("Language", "Kannada")],
        )

    def test_empty_or_none_body_returns_nothing(self):
        self.assertEqual(stats.parse_metadata(""), [])
        self.assertEqual(stats.parse_metadata(None), [])


class CollectMetadataTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("CREATE TABLE notes (id TEXT, body TEXT)")
        self.conn.executemany(
            "INSERT INTO notes VALUES (?, ?)",
            [
                ("cab-1", "- **Language:** Telugu\n- **Conduct:** Slow\n"),
                ("cab-2", "- **Language:** Telugu\n- **Language:** Kannada\n"),
                ("cab-3", "No metadata here."),
                ("cab-4", None),
            ],
        )

    def tearDown(self):
        self.conn.close()

    def test_counts_values_per_key(self):
        result = stats.collect_metadata(self.conn)
        self.assertEqual(result["Language"]["values"]["Telugu"], 2)
        self.assertEqual(result["Language"]["values"]["Kannada"], 1)
        self.assertEqual(result["Conduct"]["values"]["Slow"], 1)

    def test_counts_distinct_notes_per_key(self):
        result = stats.collect_metadata(self.conn)
        self.assertEqual(result["Language"]["notes"], {"cab-1", "cab-2"})
        self.assertEqual(result["Conduct"]["notes"], {"cab-1"})

    def test_notes_without_metadata_are_skipped(self):
        result = stats.collect_metadata(self.conn)
        for key in result:
            self.assertNotIn("cab-3", result[key]["notes"])
            self.assertNotIn("cab-4", result[key]["notes"])

    def test_empty_db_returns_empty_dict(self):
        self.conn.execute("DELETE FROM notes")
        self.assertEqual(stats.collect_metadata(self.conn), {})

    def test_does_not_write_to_db(self):
        before = self.conn.execute("SELECT id, body FROM notes ORDER BY id").fetchall()
        stats.collect_metadata(self.conn)
        after = self.conn.execute("SELECT id, body FROM notes ORDER BY id").fetchall()
        self.assertEqual(before, after)


class ImportTests(unittest.TestCase):
    def test_import_does_not_open_pkm_db(self):
        import importlib
        import unittest.mock as mock

        with mock.patch("sqlite3.connect") as connect:
            importlib.reload(stats)
            connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
