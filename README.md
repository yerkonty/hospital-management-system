# Hospital Management System

Final project for **Database Systems** and **Data Structures** (CAU Tashkent).

**Live demo:** https://hms-fd59.onrender.com (free hosting: the first visit after a quiet spell takes about 50 seconds to wake up).

A web app for a small clinic. Patients create an account or are registered by reception,
then book visits; doctors keep a daily queue and write
diagnoses and prescriptions, reception registers patients, and the admin watches statistics
and the medicine stock.

**Stack:** Python 3.11+, Flask, PostgreSQL 16+ (psycopg 3), Jinja2 templates, plain CSS and JS.

## Data structures (written from scratch, no `dict` / `heapq` inside)

| Structure | File | Where it is used | Cost |
|---|---|---|---|
| Hash table (chaining, resize at load factor 0.75) | `src/hms/ds/hash_table.py` | login by email, patients and medicines by id, duplicate checks, children of every trie node | put / get O(1) average |
| Min-heap (array-based binary heap) | `src/hms/ds/min_heap.py` | doctor's queue ordered by visit time, admin's "running out soon" by stock | push / pop O(log n), peek O(1) |
| Trie (prefix tree) | `src/hms/ds/trie.py` | medicine autocomplete for doctors, patient search for reception and doctors | insert / prefix lookup O(L) |

PostgreSQL is the source of truth. `src/hms/indexes.py` builds the structures from `select`
queries when the app starts, and every write updates the database first and then the index.

## Project structure

```
sql/
  schema.sql        8 tables, constraints, unique index (R1), trigger (R2)
  queries.sql       Q1-Q6 for psql
  tests_sql.sql     T1-T4 + R2 constraint tests, rolled back at the end
scripts/
  init_db.py        recreate the schema and fill it with seed data
  seed.py           demo data (Faker)
src/hms/
  app.py            Flask app: blueprints, error pages
  db.py             connection, query(), transaction()
  queries.py        all SQL used by the app (Q1-Q6 and the rest)
  indexes.py        in-memory hash tables and tries
  access.py         require_role(): role check and R6
  ratelimit.py      sign-in rate limit: fixed window, 5 failures per minute per email
  ds/               HashTable, MinHeap, Trie
  routes/           auth, patient, booking, doctor, reception, admin, api
  templates/        Jinja2 pages
  static/           style.css, app.js (confirm dialog), visit.js, search.js
tests/
  test_ds.py        unit tests of the three data structures
  test_ratelimit.py unit tests of the sign-in rate limit
  test_app.py       end-to-end test T5, role checks and the sign-in limit
docs/
  HMS_Presentation.pdf          18 slides for the 15-minute defense
  HMS_Project_Report.pdf        5-page project report, requirements coverage
  HMS_Questions_and_Answers.pdf complexity tables, ~60 Q&A with links to code lines, speaker script
  DEFENSE.md                    short markdown cheat sheet
  source/                       HTML sources of the PDFs and screenshots
```

To rebuild a PDF after editing its HTML source (Windows, Edge):

```powershell
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new --no-pdf-header-footer --print-to-pdf="docs\HMS_Presentation.pdf" "file:///$((Resolve-Path docs\source\slides.html) -replace '\\','/')"
```

## Setup

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          # then put your PostgreSQL password and a secret key in .env
psql -U postgres -c "create database hospital;"
python scripts/init_db.py       # schema + seed data
python -m hms                   # http://127.0.0.1:5000
```

Generate a secret key with `python -c "import secrets; print(secrets.token_hex(32))"`.

The seed puts demo visits on **today's** date. Run `python scripts/init_db.py` again on the day
of a demo, then restart the app, because the in-memory indexes are built at startup.

## Demo accounts (password `password123`)

| Role | Email |
|---|---|
| Admin | admin@hospital.uz |
| Receptionist | reception1@hospital.uz |
| Doctor (has visits today) | doctor1@hospital.uz |
| Nurse | nurse1@hospital.uz |
| Pharmacist | pharmacist1@hospital.uz |
| Patient (has history and upcoming visits) | patient1@mail.uz |

## Deploy (Render + Neon, free)

1. Create a database on [Neon](https://neon.tech) and copy its connection string.
2. Load the schema and seed into it from your machine:
   ```powershell
   $env:DATABASE_URL = "<neon connection string>"; $env:PGTZ = "Asia/Tashkent"
   venv\Scripts\python.exe scripts\init_db.py
   ```
3. On [Render](https://render.com) choose New → Blueprint, pick this repository and paste the
   same connection string into `DATABASE_URL`. `render.yaml` sets everything else.

The app runs as one gunicorn worker because the in-memory indexes (HashTable, Trie, MinHeap)
belong to a single long-lived process. `TZ` and `PGTZ` keep "today" in Tashkent time.

## Tests

```powershell
python tests/test_ds.py
python tests/test_ratelimit.py
python tests/test_app.py
psql -U postgres -d hospital -P pager=off -f sql/tests_sql.sql
```
