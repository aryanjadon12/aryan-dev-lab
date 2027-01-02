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

    def test_platform_states_are_independent(self):
        self.add()
        self.add("second.png")
        self.run_cli("mark-posted", "1", "--platform", "freelancer")
        self.assertEqual([r["id"] for r in self.rows("--platform", "freelancer",
                                                     "--status", "posted")], [1])
        self.assertEqual([r["id"] for r in self.rows("--platform", "fiverr",
                                                     "--status", "ready")], [1, 2])
        self.assertEqual(self.rows("--platform", "upwork", "--status", "posted"), [])
        self.run_cli("mark-posted", "1", "--platform", "fiverr")
        self.assertEqual(self.rows("--platform", "fiverr")[0], {
            "id": 1, "filename": "sample.png", "category": "product",
            "status": "posted", "platform": "fiverr",
        })
        self.assertEqual(self.rows()[0]["status"], "ready")

    def test_platform_mark_is_idempotent(self):
        self.add()
        self.run_cli("mark-posted", "1", "--platform", "upwork")
        self.run_cli("mark-posted", "1", "--platform", "upwork")
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT * FROM postings").fetchall(),
                             [(1, "upwork")])
        self.assertEqual(self.rows("--platform", "upwork", "--status", "ready"), [])

    def test_platform_missing_asset(self):
        self.add()
        run = self.run_cli("mark-posted", "999", "--platform", "fiverr", expected=1)
        self.assertIn("not found", run.stderr)
        self.assertEqual(self.rows("--platform", "fiverr", "--status", "posted"), [])

    def test_invalid_platform(self):
        self.run_cli("list", "--platform", "unknown", expected=2)
        self.run_cli("mark-posted", "1", "--platform", "unknown", expected=2)
        self.assertFalse(self.db.exists())

    def test_postings_constraints(self):
        self.add()
        with sqlite3.connect(self.db) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            for params in [(99, "fiverr"), (1, "unknown")]:
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("INSERT INTO postings VALUES (?, ?)", params)

    def test_legacy_database_preserved_without_guessing_platform(self):
        # Recreate the original schema without any postings table.
        with sqlite3.connect(self.db) as conn:
            conn.executescript("""
                CREATE TABLE assets (
                    id INTEGER PRIMARY KEY, filename TEXT NOT NULL UNIQUE,
                    category TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ready'
                        CHECK (status IN ('ready', 'posted'))
                );
                INSERT INTO assets VALUES (1, 'legacy.png', 'product', 'posted');
                INSERT INTO assets VALUES (2, 'new.png', 'storefront', 'ready');
            """)
        old = [
            {"id": 1, "filename": "legacy.png", "category": "product",
             "status": "posted"},
            {"id": 2, "filename": "new.png", "category": "storefront",
             "status": "ready"},
        ]
        self.assertEqual(self.rows(), old)
        for platform in ("fiverr", "upwork", "freelancer"):
            self.assertEqual(self.rows("--platform", platform, "--status", "posted"), [])
        self.run_cli("mark-posted", "1", "--platform", "freelancer")
        self.assertEqual(self.rows(), old)
        self.run_cli("mark-posted", "2")
        self.assertEqual(self.rows("--platform", "fiverr", "--status", "posted"), [])


if __name__ == "__main__":
    unittest.main()
