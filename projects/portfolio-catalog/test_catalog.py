"""Exercise the catalog through its actual CLI using temporary databases."""

import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("catalog.py")


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "test.sqlite3"

    def run_cli(self, *args, expected=0):
        run = subprocess.run(
            [sys.executable, str(SCRIPT), "--db", str(self.db), *args],
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, expected, run.stderr)
        return run

    def rows(self, *args):
        return json.loads(self.run_cli("list", *args).stdout)

    def add(self, filename="sample.png", category="product"):
        return self.run_cli("add", filename, "--category", category)

    def test_empty_catalog(self):
        self.assertEqual(self.rows(), [])

    def test_add_persists_across_invocations(self):
        self.assertIn("Added asset 1", self.add().stdout)
        self.add("cafe.png", "storefront")
        self.assertEqual(self.rows(), [
            {"id": 1, "filename": "sample.png", "category": "product",
             "status": "ready"},
            {"id": 2, "filename": "cafe.png", "category": "storefront",
             "status": "ready"},
        ])

    def test_duplicate_is_rejected_without_overwrite(self):
        self.add()
        result = self.run_cli("add", "sample.png", "--category", "fashion",
                              expected=1)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0]["category"], "product")

    def test_mark_posted_and_filter(self):
        self.add()
        self.add("second.png")
        self.run_cli("mark-posted", "1")
        self.assertEqual([r["id"] for r in self.rows("--status", "ready")], [2])
        self.assertEqual([r["id"] for r in self.rows("--status", "posted")], [1])
        self.run_cli("mark-posted", "1")
        self.assertEqual(len(self.rows("--status", "posted")), 1)

    def test_mark_unknown_id(self):
        self.add()
        run = self.run_cli("mark-posted", "999", expected=1)
        self.assertIn("not found", run.stderr)
        self.assertEqual(self.rows()[0]["status"], "ready")

    def test_sql_like_input_is_stored_literally(self):
        text = "x'); DROP TABLE assets; --"
        self.add("o'neil.png", text)
        self.assertEqual(self.rows()[0]["category"], text)
        self.add("another.png")
        self.assertEqual(len(self.rows()), 2)

    def test_reject_blank_category_and_path(self):
        self.run_cli("add", "sample.png", "--category", " ", expected=2)
        self.run_cli("add", "../example.png", "--category", "test", expected=2)
        self.run_cli("add", "folder\\example.png", "--category", "test", expected=2)
        self.run_cli("add", " ", "--category", "test", expected=2)
        self.assertFalse(self.db.exists())

    def test_reject_invalid_status_and_id(self):
        self.run_cli("list", "--status", "unknown", expected=2)
        self.run_cli("mark-posted", "0", expected=2)
        self.run_cli("mark-posted", str(2**63), expected=2)
        self.assertFalse(self.db.exists())

    def test_schema_enforces_valid_status(self):
        self.add()
        with sqlite3.connect(self.db) as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE assets SET status = 'unknown' WHERE id = 1")
        self.assertEqual(self.rows()[0]["status"], "ready")


if __name__ == "__main__":
    unittest.main()
