# Portfolio Catalog

A simple command-line catalog for tracking creative sample assets. It uses Python and SQLite to remember filenames, categories and whether each asset has been posted. It is a local tracker, not an uploader or a marketplace integration.

## Run it

Use Python 3.10 or newer. No extra dependencies are needed. From the repository root:

```sh
cd projects/portfolio-catalog
python catalog.py --db demo.sqlite3 add amber-bottle.png --category product
python catalog.py --db demo.sqlite3 add cafe-evening.png --category storefront
python catalog.py --db demo.sqlite3 list
python catalog.py --db demo.sqlite3 mark-posted 1
python catalog.py --db demo.sqlite3 list --status ready
```

These are fictional filenames; no images are needed. Use a fresh database filename for the walkthrough. The final command should list only cafe-evening.png. The database is created on first use and persists between commands. Omitting the database option uses catalog.sqlite3 in the current directory.

Each filename is a unique, case-sensitive label, not a path. Status is initially ready and can be changed to posted once; repeating mark-posted is harmless. The list command outputs JSON in ID order. The original commands track a general status independently of any marketplace. It does not check that any file exists or that a platform accepted an upload. Keep your real working database local and out of Git. The included ignore rules cover local .sqlite3 database files and journals inside this project.

## Track each marketplace separately

Add `--platform fiverr`, `--platform upwork`, or `--platform freelancer` to the list and mark-posted commands:

```sh
python catalog.py --db demo.sqlite3 mark-posted 1 --platform freelancer
python catalog.py --db demo.sqlite3 list --platform freelancer --status posted
python catalog.py --db demo.sqlite3 list --platform fiverr --status ready
```

The first of these records a manual posting on Freelancer only. The last command still lists both demo assets for Fiverr, because no Fiverr posting has been recorded. Mark a platform only after confirming the real upload yourself. In a platform list, `ready` means no posting is recorded, not proof the asset is unpublished; `posted` means a manually recorded posting, not platform-verified. The platform list also returns the platform name in its JSON records.

The original `list` and `mark-posted` commands (without `--platform`) retain their existing behavior. Existing SQLite databases gain a new `postings` table on first use, with no changes to the `assets` records and no guessed platform assignments. The composite primary key `(asset_id, platform)` allows multiple marketplaces per asset while preventing duplicate records for the same marketplace. Foreign keys prevent postings for missing assets.

## Tests

```sh
python -m unittest -v
```

Tests launch the real command-line program in isolated temporary directories. They cover persistence, duplicate rejection, status changes, filtering, invalid input, parameterized SQL, independent marketplace states, repeat posting, constraints and legacy database compatibility.

## Learning exercise

Why should the filename column be UNIQUE even if the program checks for duplicates before inserting? Try adding the same filename twice, then inspect the resulting list. Next, examine the INSERT statement: which values replace the two question marks, and why is that safer than joining user input into the query?

Next, explain why UNIQUE(asset_id) alone would prevent recording the same sample on Fiverr after marking it posted on Freelancer.

This project was developed with AI assistance for planning, implementation and testing. The exercise is intended for Aryan to practice and explain independently.
