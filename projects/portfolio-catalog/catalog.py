"""A small local catalog for creative portfolio assets."""

import argparse
from contextlib import closing
import json
import sqlite3
import sys


SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY,
    filename TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ready'
        CHECK (status IN ('ready', 'posted'))
)
"""


PLATFORMS = ("fiverr", "upwork", "freelancer")
POSTINGS_SCHEMA = """
CREATE TABLE IF NOT EXISTS postings (
    asset_id INTEGER NOT NULL REFERENCES assets(id),
    platform TEXT NOT NULL CHECK (platform IN ('fiverr', 'upwork', 'freelancer')),
    PRIMARY KEY (asset_id, platform)
)
"""


def nonempty(value):
    value = value.strip()
    if not value:
        raise argparse.ArgumentTypeError("must not be empty")
    return value


def filename(value):
    value = nonempty(value)
    if "/" in value or "\\" in value or value in (".", ".."):
        raise argparse.ArgumentTypeError("use a filename, not a path")
    return value


def positive_id(value):
    try:
        result = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("asset ID must be a positive integer")
    if not 1 <= result <= 2**63 - 1:
        raise argparse.ArgumentTypeError("asset ID must be a positive SQLite integer")
    return result


def make_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="catalog.sqlite3",
                        help="SQLite file (default: catalog.sqlite3)")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="Register a ready asset")
    add.add_argument("filename", type=filename)
    add.add_argument("--category", required=True, type=nonempty)

    listing = commands.add_parser("list", help="List assets as JSON")
    listing.add_argument("--status", choices=("ready", "posted"))

    listing.add_argument("--platform", choices=PLATFORMS,
                         help="Show manually recorded status for one marketplace")

    posted = commands.add_parser("mark-posted", help="Mark an asset as posted")
    posted.add_argument("id", type=positive_id)
    posted.add_argument("--platform", choices=PLATFORMS,
                        help="Record a manual posting for one marketplace")
    return parser


def main(argv=None):
    args = make_parser().parse_args(argv)
    try:
        with closing(sqlite3.connect(args.db)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(SCHEMA)
            conn.execute(POSTINGS_SCHEMA)

            if args.command == "add":
                cursor = conn.execute(
                    "INSERT INTO assets (filename, category) VALUES (?, ?)",
                    (args.filename, args.category),
                )
                output = f"Added asset {cursor.lastrowid}"
            elif args.command == "list":
                if args.platform is not None:
                    # The left join retains every asset even without a posting.
                    rows = conn.execute("""
                        WITH platform_assets AS (
                            SELECT a.id, a.filename, a.category,
                                   CASE WHEN p.asset_id IS NULL
                                        THEN 'ready' ELSE 'posted' END AS status,
                                   ? AS platform
                            FROM assets AS a
                            LEFT JOIN postings AS p
                                ON p.asset_id = a.id AND p.platform = ?
                        )
                        SELECT * FROM platform_assets
                        WHERE (? IS NULL OR status = ?) ORDER BY id
                    """, (args.platform, args.platform, args.status, args.status))
                elif args.status is None:
                    rows = conn.execute("SELECT * FROM assets ORDER BY id")
                else:
                    rows = conn.execute(
                        "SELECT * FROM assets WHERE status = ? ORDER BY id",
                        (args.status,),
                    )
                output = json.dumps([dict(row) for row in rows], indent=2,
                                    ensure_ascii=True)
            elif args.platform is not None:
                if conn.execute("SELECT 1 FROM assets WHERE id = ?",
                                (args.id,)).fetchone() is None:
                    print(f"Asset {args.id} not found", file=sys.stderr)
                    return 1
                conn.execute("""
                    INSERT INTO postings (asset_id, platform) VALUES (?, ?)
                    ON CONFLICT(asset_id, platform) DO NOTHING
                """, (args.id, args.platform))
                output = f"Asset {args.id} marked posted on {args.platform}"
            else:
                cursor = conn.execute(
                    "UPDATE assets SET status = 'posted' WHERE id = ?",
                    (args.id,),
                )
                if cursor.rowcount == 0:
                    print(f"Asset {args.id} not found", file=sys.stderr)
                    return 1
                output = f"Asset {args.id} marked posted"
        # Report success only after the transaction has committed.
        print(output)
        return 0
    except sqlite3.IntegrityError:
        print("An asset with that filename already exists or violates a constraint.",
              file=sys.stderr)
        return 1
    except sqlite3.Error as exc:
        print(f"Database error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
