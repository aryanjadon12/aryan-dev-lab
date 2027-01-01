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

Each filename is a unique, case-sensitive label, not a path. Status is initially ready and can be changed to posted once; repeating mark-posted is harmless. The list command outputs JSON in ID order. This version tracks a single posting state, not a separate state per site. It does not check that any file exists or that a platform accepted an upload. Keep your real working database local and out of Git. The included ignore rules cover local .sqlite3 database files and journals inside this project.

## Tests

```sh
python -m unittest -v
```

Tests launch the real command-line program in isolated temporary directories. They cover persistence, duplicate rejection, status changes, filtering, invalid input and parameterized SQL.

## Learning exercise

Why should the filename column be UNIQUE even if the program checks for duplicates before inserting? Try adding the same filename twice, then inspect the resulting list. Next, examine the INSERT statement: which values replace the two question marks, and why is that safer than joining user input into the query?

This project was developed with AI assistance for planning, implementation and testing. The exercise is intended for Aryan to practice and explain independently.
