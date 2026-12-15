# Hospital Management System

Final project for **Database Systems** and **Data Structures** (CAU Tashkent).
Group: Yerkhan Nurulla (250385), Elbek Kurbanov (260773).

**Live demo:** https://hms-fd59.onrender.com (free hosting: the first visit after a quiet spell takes about 50 seconds to wake up).

A web app for a hospital, used by staff, with a portal for patients. Six roles, each with its own
sidebar and home page:

| Role | What they do |
|---|---|
| Admin | dashboard with charts, doctors, departments and rooms, staff and attendance, beds, audit log |
| Receptionist | registers and edits patients, books visits, sees today's appointments |
| Doctor | daily queue, visit page with diagnosis and prescriptions, own patients and their history |
| Nurse | emergency triage board, bed admission and discharge, attendance |
| Pharmacist | medicine stock (in stock, low, out), medical supplies (receive and use) |
| Patient | books and cancels visits, sees history and prescriptions, edits own profile |

Modules: patient management, appointments, doctors and departments, staff and attendance,
emergency triage, beds and admissions, pharmacy stock, medical supplies, notifications, audit log.

**Stack:** Python 3.11+, Flask, PostgreSQL 16+ (psycopg 3), Jinja2 templates, plain CSS and JS
(charts are server-side SVG, no CDN). Hosted on Render, database on Neon.

## Data structures (written from scratch, no `dict` / `heapq` inside)

| Structure | File | Where it is used | Cost |
|---|---|---|---|
| Hash table (chaining, resize at load factor 0.75) | `src/hms/ds/hash_table.py` | login by email, patients and medicines by id, duplicate checks, sign-in rate limit, children of every trie node | put / get O(1) average |
| Min-heap (array-based binary heap) | `src/hms/ds/min_heap.py` | doctor's queue by visit time, emergency triage by (severity, arrival time), admin's "running out soon" by stock | push / pop O(log n), peek O(1) |
| Trie (prefix tree, with `remove`) | `src/hms/ds/trie.py` | medicine autocomplete for doctors, patient search for reception and doctors | insert / remove / prefix lookup O(L) |

PostgreSQL is the source of truth. `src/hms/indexes.py` builds the structures from `select`
queries when the app starts, and every write updates the database first and then the index
(for example, renaming a patient removes the old name from the trie and inserts the new one).

## Database

16 tables: `department`, `room`, `doctor`, `staff`, `patient`, `appointment`, `diagnosis`,
`medicine`, `prescription`, `bed`, `admission`, `emergency_case`, `supply`, `attendance`,
`notification`, `audit_log`. The proposal had 8; the other 8 came with the new modules.

Business rules live in `sql/schema.sql` and are enforced by the database itself (R9 to R11 were
planned for prescription dispensing, which was cut, so the numbers skip them):

| Rule | How |
|---|---|
| R1 no double booking of a doctor's slot | partial unique index `uq_doctor_slot` |
| R2 visit inside the doctor's working hours | trigger `trg_working_hours` |
| R3 one diagnosis per visit, R4 and R5 diagnosis to medicine m:n | unique key, link table `prescription` |
| R6 each user sees only their own data | checked in the app (`access.py`) |
| R7, R8 a room belongs to one department, a doctor's room is in the doctor's department | composite foreign key |
| R8b two doctors cannot share a room | partial unique index `uq_doctor_room` |
| R12 a bed stands only in a ward | composite foreign key on (room_id, room_type) |
| R13, R14 discharge after admission, one patient per bed and one bed per patient | check, partial unique indexes |
| R15, R16 triage severity 1 to 5, closed cases have a doctor and a close time | checks |
| R17 one attendance row per staff member per day | unique key, check |
| R18 a notification has exactly one recipient | check |
| R19 low-stock alert for supplies | trigger `trg_low_supply` creates notifications |
| R20 the audit log is append-only | trigger `trg_audit_append_only` |

The app connects with one database user. Roles (admin, doctor and so on) are implemented in the
application, not as PostgreSQL roles. Sign-in is rate-limited (5 failed attempts per minute per
email, `ratelimit.py`); other requests are not limited.

## Project structure

```
sql/
  schema.sql        16 tables, constraints, indexes and triggers (R1-R20)
  queries.sql       Q1-Q6 for psql
  tests_sql.sql     T1-T4 and rule tests, rolled back at the end
scripts/
  init_db.py        recreate the schema, pin the timezone, fill it with seed data
  seed.py           demo data (Faker)
src/hms/
  app.py            Flask app: blueprints, error pages, template helpers
  db.py             connection, query(), transaction()
  queries*.py       all SQL used by the app (Q1-Q6, hospital, staff, emergency, beds, pharmacy)
  indexes.py        in-memory hash tables and tries
  access.py         require_role(): role check and R6
  forms.py          form validation
  notifications.py  in-app notifications
  audit.py          writes the audit log
  ratelimit.py      sign-in rate limit
  ds/               HashTable, MinHeap, Trie
  routes/           auth, patient, booking, doctor, reception, admin, hospital, staff,
                    emergency, beds, pharmacy, notifications, api
  templates/        Jinja2 pages
  static/           style.css, app.js, visit.js, search.js
tests/
  test_ds.py        unit tests of the three data structures
  test_ratelimit.py unit tests of the sign-in rate limit
  test_app.py       end-to-end test T5 and tests of every module
docs/
  modules-plan.md   design of the modules, roles and schema
  design/           design concepts and screenshots of every role
  *.pdf, source/    presentation, report and Q&A with their HTML sources
render.yaml         Render deploy config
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
   $env:DATABASE_URL = "<neon connection string>"
   venv\Scripts\python.exe scripts\init_db.py
   ```
3. On [Render](https://render.com) choose New → Blueprint, pick this repository and paste the
   same connection string into `DATABASE_URL`. `render.yaml` sets everything else.

The app runs as one gunicorn worker because the in-memory indexes (HashTable, Trie, MinHeap)
belong to a single long-lived process. `init_db.py` sets the database timezone and `TZ` sets the
server's, so "today" is Tashkent time everywhere. After re-running `init_db.py`, restart the
Render service (Manual Deploy → Restart service) so the indexes are rebuilt.

## Tests

```powershell
python tests/test_ds.py
python tests/test_ratelimit.py
python tests/test_app.py
psql -U postgres -d hospital -P pager=off -f sql/tests_sql.sql
```
