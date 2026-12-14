# Implementation plan: 10 hospital modules

For the implementer of one batch. Read sections 1, 2 and 4 once, then your batch in section 5 and its modules in section 3.

Ground rules for every batch:

- SQL keywords lowercase. App SQL lives in `src/hms/queries.py` (existing areas) or the new per-module query file named in the batch. No SQL in routes.
- One blueprint per area. `require_role(...)` is the first line of every view. POST ends in `flash` + `redirect`. Destructive buttons use `data-confirm` (see the cancel form in `patient_home.html`).
- Database first, index second: after a successful write, update `hms.indexes` (users, patients, medicines) in the same view.
- Templates use only existing CSS classes: `card`, `table-card`, `page-head`, `subtitle`, `pill pill-blue|green|orange|red`, `btn btn-outline btn-small btn-danger`, `field`, `input input-small`, `grid grid-2 grid-3 grid-4 grid-2-equal`, `segmented`, `next-card`, `bar-row bar-track bar`, `stat-label stat-value`, `search-bar`, `modal`, `empty`, `muted small`. The only new class is `.nav-badge` (batch 1).
- Writes that matter call `audit(...)`. Events a user must see call `notify(...)` or `notify_staff_role(...)` (section 4).
- Tests are plain functions with `assert` in `tests/test_app.py`, added to the `__main__` list. They delete the rows they create, except `audit_log` rows, which are append-only by design.
- Done-check commands (PowerShell, repo root):
  ```
  venv\Scripts\python.exe scripts\init_db.py
  venv\Scripts\python.exe tests\test_ds.py
  venv\Scripts\python.exe tests\test_app.py
  & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -d hospital -P pager=off -f sql\tests_sql.sql
  ```
  Then the manual smoke listed per batch: `venv\Scripts\python.exe -m hms`, sign in as the named account, open every new page.

## 1. Overview and role matrix

Six roles. `nurse` and `pharmacist` are new values of `staff.role`. Patients, doctors and staff stay in their three tables. The login hash table `indexes.users` already merges them by email.

| Module | Patient | Doctor | Receptionist | Nurse | Pharmacist | Admin |
|---|---|---|---|---|---|---|
| 1 Patient details | edit own profile | | edit any patient | | | |
| 2 Doctor management | | | | | | add, edit, view any schedule |
| 3 Notifications | own | own | own | own | own | own |
| 4 Departments, rooms | | | | | | manage |
| 5 Beds | | | | board, admit, discharge | | board (read) |
| 7 Dispensing | sees status in history | enters quantity | | | queue, dispense | queue (read) |
| 7 Medicine stock (moved) | | | | | manage | manage |
| 10 Staff, attendance | | | own check-in | own check-in | own check-in | manage staff, all attendance, own check-in |
| 12 Supplies | | | | | manage | read |
| 13 Emergency | | board, close own case | board, register | board, register, assign, close | | |
| 14 Users, audit | | | | | | staff accounts, roles, active flag, audit log |

Final navbar `menus` in `base.html` after batch 7. Every role also gets the bell link "Notifications" with an unread badge in `nav-user` (batch 1).

| Role | Menu (endpoint Label) | `auth.HOME` |
|---|---|---|
| patient | `patient.home` Dashboard, `booking.book` Book a visit, `patient.history` My history, `patient.profile` Profile | `patient.home` |
| doctor | `doctor.home` Today, `doctor.patients` Patients, `emergency.board` Emergency | `doctor.home` |
| receptionist | `reception.home` Patients, `reception.new_patient` New patient, `emergency.board` Emergency, `staff.my_attendance` Attendance | `reception.home` |
| nurse | `emergency.board` Emergency, `beds.board` Beds, `staff.my_attendance` Attendance | `emergency.board` |
| pharmacist | `pharmacy.queue` Prescriptions, `pharmacy.medicines` Medicines, `pharmacy.supplies` Supplies, `staff.my_attendance` Attendance | `pharmacy.queue` |
| admin | `admin.home` Dashboard, `hospital.doctors` Doctors, `hospital.departments` Departments, `staff.index` Staff, `beds.board` Beds, `pharmacy.medicines` Medicines, `admin.audit` Audit log | `admin.home` |

Each batch adds only its own menu entries. Until batches 5 and 7 land, nurse and pharmacist have only the bell and land on `notifications.index`.

## 2. Schema delta

### 2.1 What changes and why

| Object | Change | Business rule |
|---|---|---|
| `room` | new table | R7 a room belongs to one department, `room_no` unique hospital-wide, type consultation, procedure or ward |
| `doctor.room_id` | new nullable column, composite FK `(room_id, department_id) -> room` | R8 a doctor's room is in the doctor's own department, enforced without a trigger |
| `uq_doctor_room` | partial unique index | R8b two doctors cannot share a room |
| `staff.role` | check adds `nurse`, `pharmacist` | new roles |
| `staff.phone`, `hired_on`, `is_active` | new columns | staff profile; a deactivated account cannot sign in |
| `prescription.quantity` | new, default 1, check 1..100 | R10 packs the pharmacy hands out |
| `prescription.dispensed_at`, `dispensed_by` | new, set together or not at all | R11 dispensing status; pending means `dispensed_at is null` |
| `bed` | new, `room_type` pinned to `'ward'`, composite FK `(room_id, room_type) -> room` | R12 a bed stands only in a ward, and a ward with beds cannot change type |
| `admission` | new, `discharged_at >= admitted_at` | R13 |
| `uq_bed_occupied`, `uq_patient_admitted` | partial unique indexes `where discharged_at is null` | R14 one patient per bed and one bed per patient at a time (the R1 idea again) |
| `emergency_case` | new, severity 1..5, status waiting, in_treatment or closed | R15 ESI triage scale; R16 a treated or closed case has a doctor, and `closed_at` is set exactly when closed |
| `ix_emergency_open` | partial index | open-case board |
| `supply` | new, `stock_qty >= 0`, `reorder_level >= 0` | stock cannot go negative |
| `trg_low_supply` | trigger after update on `supply` | R19 automatic low-stock alert: dropping to `stock_qty <= reorder_level` notifies every active pharmacist and admin in the same transaction |
| `attendance` | new, unique `(staff_id, work_date)`, check-out after check-in | R17 |
| `notification` | new, three nullable FKs, `num_nonnulls(...) = 1`, `on delete cascade` | R18 exactly one recipient, with a real FK to the right user table |
| `ix_unread_*` | three partial indexes `where read_at is null` | the badge query on every page is an index lookup |
| `audit_log` | new, no FK on the actor | covers three user tables and anonymous failed sign-ins, and outlives the rows it names |
| `trg_audit_append_only` | trigger before update or delete | R20 append-only. `truncate` in the seed still works because row triggers do not fire on truncate |

There is no `bed.status` or `prescription.status` column. Both are derived (an active admission exists; `dispensed_at is null`). A stored copy could drift, and the partial unique indexes make the derived form safe under concurrency.

### 2.2 Final `sql/schema.sql`

Batch 1 replaces the file with exactly this. It was run against PostgreSQL 18 in a rolled-back transaction with 21 probes, and every rule above refused or accepted as expected; the low-stock trigger fired once per crossing. Copy the existing R1-R5 comment lines back above `uq_doctor_slot`, `check_working_hours`, `diagnosis` and `prescription`; they are shortened here only where the table did not change.

```sql
drop table if exists audit_log, notification, attendance, emergency_case, admission, bed,
                     supply, prescription, medicine, diagnosis, appointment,
                     patient, doctor, room, staff, department cascade;

create table department (
    department_id serial primary key,
    name          varchar(80) not null unique,
    floor         smallint,
    phone         varchar(20)
);

-- R7: a room belongs to one department; its number is unique in the hospital.
-- the two extra uniques exist only as targets for composite foreign keys (R8, R12).
create table room (
    room_id       serial primary key,
    department_id int not null references department(department_id),
    room_no       varchar(10) not null unique,
    room_type     varchar(12) not null
                  check (room_type in ('consultation', 'procedure', 'ward')),
    unique (room_id, department_id),
    unique (room_id, room_type)
);

create table doctor (
    doctor_id      serial primary key,
    department_id  int not null references department(department_id),
    room_id        int,
    full_name      varchar(100) not null,
    specialization varchar(80)  not null,
    email          varchar(100) not null unique,
    work_start     time not null,
    work_end       time not null,
    password_hash  varchar(255) not null,
    check (work_end > work_start),
    -- R8: a doctor's room must be in the doctor's own department.
    foreign key (room_id, department_id) references room (room_id, department_id)
);

-- R8b: two doctors cannot share one room.
create unique index uq_doctor_room on doctor (room_id) where room_id is not null;

create table staff (
    staff_id      serial primary key,
    full_name     varchar(100) not null,
    email         varchar(100) not null unique,
    role          varchar(15)  not null
                  check (role in ('admin', 'receptionist', 'nurse', 'pharmacist')),
    phone         varchar(20),
    hired_on      date not null default current_date,
    is_active     boolean not null default true,
    password_hash varchar(255) not null
);

create table patient (
    patient_id    serial primary key,
    registered_by int references staff(staff_id),
    full_name     varchar(100) not null,
    birth_date    date not null check (birth_date <= current_date),
    gender        char(1) check (gender in ('M', 'F')),
    phone         varchar(20)  not null,
    email         varchar(100) unique,
    password_hash varchar(255) not null
);

create table appointment (
    appointment_id serial primary key,
    patient_id     int  not null references patient(patient_id),
    doctor_id      int  not null references doctor(doctor_id),
    appt_date      date not null,
    appt_time      time not null,
    status         varchar(10) not null default 'booked'
                   check (status in ('booked', 'completed', 'cancelled')),
    reason         varchar(200)
);

create unique index uq_doctor_slot
    on appointment (doctor_id, appt_date, appt_time)
    where status <> 'cancelled';

create or replace function check_working_hours() returns trigger as $$
declare
    d_start time;
    d_end   time;
begin
    select work_start, work_end into d_start, d_end
    from doctor
    where doctor_id = new.doctor_id;

    if new.appt_time < d_start or new.appt_time >= d_end then
        raise exception 'visit at % is outside working hours % - % of doctor %',
            new.appt_time, d_start, d_end, new.doctor_id
            using errcode = 'check_violation';
    end if;
    return new;
end;
$$ language plpgsql;

create trigger trg_working_hours
    before insert or update of doctor_id, appt_time on appointment
    for each row execute function check_working_hours();

create table diagnosis (
    diagnosis_id   serial primary key,
    appointment_id int not null unique references appointment(appointment_id),
    diagnosis_text text not null,
    notes          text,
    report_date    date default current_date
);

create table medicine (
    medicine_id serial primary key,
    name        varchar(100) not null unique,
    form        varchar(30),
    stock_qty   int not null default 0 check (stock_qty >= 0),
    unit_price  numeric(10, 2) check (unit_price >= 0)
);

-- R10: quantity is how many packs the pharmacy hands out (1-100).
-- R11: dispensed_at and dispensed_by are set together or not at all.
create table prescription (
    prescription_id serial primary key,
    diagnosis_id    int not null references diagnosis(diagnosis_id),
    medicine_id     int not null references medicine(medicine_id),
    dosage          varchar(60) not null,
    duration_days   smallint not null check (duration_days > 0),
    quantity        smallint not null default 1 check (quantity between 1 and 100),
    dispensed_at    timestamptz,
    dispensed_by    int references staff(staff_id),
    unique (diagnosis_id, medicine_id),
    check ((dispensed_at is null) = (dispensed_by is null))
);

-- R12: a bed can only stand in a ward. room_type is pinned to 'ward' and the
-- composite key points at room (room_id, room_type), so no trigger is needed.
create table bed (
    bed_id    serial primary key,
    room_id   int not null,
    room_type varchar(12) not null default 'ward' check (room_type = 'ward'),
    bed_no    varchar(5) not null,
    unique (room_id, bed_no),
    foreign key (room_id, room_type) references room (room_id, room_type)
);

-- R13: discharge cannot be before admission.
create table admission (
    admission_id  serial primary key,
    patient_id    int not null references patient(patient_id),
    bed_id        int not null references bed(bed_id),
    doctor_id     int references doctor(doctor_id),
    admitted_by   int not null references staff(staff_id),
    reason        varchar(200) not null,
    admitted_at   timestamptz not null default now(),
    discharged_at timestamptz,
    check (discharged_at is null or discharged_at >= admitted_at)
);

-- R14: one patient per bed and one bed per patient at a time.
-- same idea as R1: discharged rows are ignored.
create unique index uq_bed_occupied     on admission (bed_id)     where discharged_at is null;
create unique index uq_patient_admitted on admission (patient_id) where discharged_at is null;

-- R15: severity 1 (resuscitation) .. 5 (non-urgent), ESI triage scale.
-- R16: a case in treatment or closed has a doctor; closed_at is set exactly when closed.
create table emergency_case (
    case_id       serial primary key,
    patient_id    int references patient(patient_id),
    patient_name  varchar(100) not null,
    severity      smallint not null check (severity between 1 and 5),
    complaint     varchar(200) not null,
    status        varchar(12) not null default 'waiting'
                  check (status in ('waiting', 'in_treatment', 'closed')),
    doctor_id     int references doctor(doctor_id),
    registered_by int not null references staff(staff_id),
    arrived_at    timestamptz not null default now(),
    closed_at     timestamptz,
    check (status = 'waiting' or doctor_id is not null),
    check ((status = 'closed') = (closed_at is not null))
);

create index ix_emergency_open on emergency_case (severity, arrived_at) where status <> 'closed';

create table supply (
    supply_id     serial primary key,
    name          varchar(100) not null unique,
    unit          varchar(20) not null,
    stock_qty     int not null default 0 check (stock_qty >= 0),
    reorder_level int not null default 10 check (reorder_level >= 0)
);

-- R17: one attendance row per staff member per day; check-out after check-in.
create table attendance (
    attendance_id serial primary key,
    staff_id      int not null references staff(staff_id),
    work_date     date not null default current_date,
    check_in      timestamptz not null default now(),
    check_out     timestamptz,
    unique (staff_id, work_date),
    check (check_out is null or check_out > check_in)
);

-- R18: a notification has exactly one recipient, in one of the three user tables.
create table notification (
    notification_id serial primary key,
    patient_id      int references patient(patient_id) on delete cascade,
    doctor_id       int references doctor(doctor_id) on delete cascade,
    staff_id        int references staff(staff_id) on delete cascade,
    kind            varchar(20) not null
                    check (kind in ('booked', 'cancelled', 'completed', 'prescription',
                                    'dispensed', 'emergency', 'admission', 'low_stock', 'account')),
    message         varchar(300) not null,
    link            varchar(200),
    created_at      timestamptz not null default now(),
    read_at         timestamptz,
    check (num_nonnulls(patient_id, doctor_id, staff_id) = 1)
);

create index ix_unread_patient on notification (patient_id) where read_at is null;
create index ix_unread_doctor  on notification (doctor_id)  where read_at is null;
create index ix_unread_staff   on notification (staff_id)   where read_at is null;

-- R19: automatic low-stock alert. when a supply drops to or below its reorder
-- level, every active pharmacist and admin gets a notification, in the same
-- transaction as the stock change.
create or replace function notify_low_supply() returns trigger as $$
begin
    if new.stock_qty <= new.reorder_level and old.stock_qty > old.reorder_level then
        insert into notification (staff_id, kind, message, link)
        select staff_id, 'low_stock',
               format('%s is running low: %s %s left (reorder level %s)',
                      new.name, new.stock_qty, new.unit, new.reorder_level),
               '/pharmacy/supplies'
        from staff
        where role in ('pharmacist', 'admin') and is_active;
    end if;
    return new;
end;
$$ language plpgsql;

create trigger trg_low_supply
    after update of stock_qty, reorder_level on supply
    for each row execute function notify_low_supply();

-- R20: the audit log is append-only. actor columns have no foreign key on
-- purpose: the actor can be a patient, doctor or staff member, or nobody
-- (failed sign-in), and the log must outlive the rows it describes.
create table audit_log (
    audit_id   bigserial primary key,
    at         timestamptz not null default now(),
    actor_role varchar(15),
    actor_id   int,
    actor_name varchar(100),
    action     varchar(40) not null,
    entity     varchar(30),
    entity_id  int,
    details    varchar(300)
);

create index ix_audit_at on audit_log (at desc);

create or replace function audit_append_only() returns trigger as $$
begin
    raise exception 'audit_log is append-only';
end;
$$ language plpgsql;

create trigger trg_audit_append_only
    before update or delete on audit_log
    for each row execute function audit_append_only();
```

### 2.3 What `scripts/seed.py` must generate (batch 1)

Truncate list: add `audit_log, notification, attendance, emergency_case, admission, bed, supply, room`. Insert order: staff, department, room, doctor, patient, medicine, visits, bed, admission, emergency_case, supply, attendance, notification.

| Data | Rows | Details |
|---|---|---|
| staff | 7 | existing 3, plus `nurse1@hospital.uz`, `nurse2@hospital.uz`, `pharmacist1@hospital.uz` (active), `nurse3@hospital.uz` (`is_active = false`, shows the deactivated state). All get phone `+99871#######` and `hired_on` 1-8 years ago |
| room | about 30 | per department: one consultation room per doctor (`room_no` like `C-201`, floor digit + sequence), one procedure room (`P-2xx`). Wards `W-1`..`W-4` in Cardiology, Pediatrics, Orthopedics, Therapy |
| doctor.room_id | 15 | each doctor gets a consultation room of the own department |
| prescription | existing | `quantity` from `[1, 1, 2, 3]`. Visits older than 2 days: `dispensed_at = appt_date + 1 day 10:00`, `dispensed_by = pharmacist1`. Newer (including today's completed visits of doctor1): pending, so the pharmacist queue is never empty. Seeded dispensing does not reduce stock |
| bed | 20 | 5 per ward, `bed_no` 1..5 |
| admission | about 27 | 12 active (60% occupancy) for distinct patients other than patient1, admitted 0-6 days ago, `admitted_by` nurse1, `doctor_id` a doctor of the ward's department; 15 discharged in the last 30 days |
| emergency_case | 13 | today: 5 waiting with severities `[3, 1, 4, 2, 3]` arriving 10-180 minutes ago (two linked to existing patients, the rest walk-ins with `patient_id` null), 2 in_treatment with a doctor; 6 closed earlier this week |
| supply | 15 | gloves, syringes 5 ml, gauze, masks, IV sets, bandages, catheters, alcohol swabs, cotton wool, thermometer covers, cannulas, sutures, gowns, test strips, saline 500 ml. Units box, pcs, pack, bottle. 3 at or below `reorder_level`, one of them at 0 |
| attendance | about 40 | every active staff member for the past 7 days, in 07:45-08:20, out 16:00-17:30. Today: only nurse2 (checked in, not out), so a live check-in demo works for everyone else |
| notification | about 10 | patient1: one `booked` unread, one `dispensed` read. doctor1: two `booked` unread. nurse1: `emergency` for the severity-1 case, unread. pharmacist1: `prescription` unread plus one `low_stock` per low supply (inserted directly, since the trigger fires only on update) |
| audit_log | 0 | the first sign-in fills it |

The print line at the end lists the new counts. `README.md` demo account table gains nurse1 and pharmacist1.

## 3. Modules

Notation: `Q name(args) -> returns`. Routes as `METHOD url blueprint.endpoint [roles]`.

### M1 Patient Management: edit personal details (batch 2)

- Tables: `patient`.
- Queries (`queries.py`): `update_patient(patient_id, full_name, birth_date, gender, phone, email, password_hash_or_none) -> row` (same columns `register_patient` returns). SQL sets `password_hash = coalesce(%s, password_hash)`.
- Forms (`forms.py`): `validate_patient(form, own_email=None, password_required=True)`. The email-taken check skips `own_email`. The password is checked only when required or non-empty. Existing callers keep working unchanged.
- Routes:
  - `GET|POST /patient/profile` `patient.profile` [patient]
  - `GET|POST /reception/patients/<int:patient_id>/edit` `reception.edit_patient` [receptionist]
- Templates: new `edit_patient.html`, a copy of `new_patient.html` with the password labelled "New password (leave blank to keep)" and without `required`; Cancel goes back per role. `reception_home.html` gets an "Edit" `btn btn-outline btn-small` per row.
- Data structure: `Trie` gains `remove(word, value) -> bool`. It walks to the node and removes the first entry that `is` the value, decrementing `size`; empty nodes may stay. `indexes.update_patient(old_row, new_row)` removes each word of the old name from `patient_names`, calls `users.remove(old_email)` if the email changed, then `add_patient(new_row)`. Without this, a renamed patient is still found by the old name.
- Session: the profile route sets `session["name"]` and `session["email"]` after saving.
- Hooks: `audit("patient_updated", "patient", id)`. A reception edit calls `notify("patient", id, "account", "Reception updated your personal details", url_for("patient.profile"))`.
- Tests:
  - `test_patient_edits_profile`: patient1 changes phone and name, then `indexes.search_patients(new_first_name)` finds them and the old first name no longer returns patient_id 1. Catches the stale trie. Restore the original row in `finally`.
  - `test_reception_edit_email_rules`: changing patient2's email to patient3's is refused with "already registered" and the DB is unchanged. After a valid change, the old email cannot sign in and the new one can. Catches a stale users index.
  - In `test_roles_and_r6`, a patient GET of `/reception/patients/1/edit` returns 403.
  - `test_ds.py`: `Trie.remove` leaves other values under the same word, returns False for a missing value, and `starts_with` no longer returns the removed value.

### M3 Appointment notifications (batch 2; helper from batch 1)

- Hooks (call after the DB write succeeds):

| Event | Where | Recipient | kind | Link |
|---|---|---|---|---|
| visit booked | `booking.book` POST | doctor | booked | `doctor.visit` |
| visit booked by reception | `booking.book` POST | patient | booked | `patient.home` |
| visit cancelled | `patient.cancel` | doctor | cancelled | `doctor.home` with `day` |
| visit completed | `doctor.visit` POST | patient | completed | `patient.history` |

- Messages name the other party, the date and the time, for example "Aziz Karimov booked 14.12 10:30".
- `cancel_visit` returns the doctor and date so the hook can address it: change it to `returning appointment_id, doctor_id, appt_date, appt_time`, return the row or None, and make `patient.cancel` test truthiness.
- Tests: `test_booking_notifies_doctor`. Book 25 days ahead as in `test_slot_grid_and_one_visit_per_day` (so it runs at any hour), then the doctor's `/notifications` page contains the patient name and `/doctor/` HTML contains `nav-badge`. Cancel, and the doctor gets a `cancelled` row. Delete created notifications (`created_at >= test start`). Catches a hook that targets the wrong recipient column.

### M2 Doctor Management (batch 3)

- Tables: `doctor`, `room`, `department`, `appointment`.
- Queries (new `src/hms/queries_hospital.py`):
  - `all_doctors() -> doctor_id, full_name, specialization, email, work_start, work_end, department, room_no, visits_today`
  - `doctor_row(doctor_id) -> row or None`
  - `add_doctor(department_id, room_id, full_name, specialization, email, work_start, work_end, password_hash) -> row with id, full_name, email, password_hash`
  - `update_doctor(doctor_id, department_id, room_id, full_name, specialization, work_start, work_end) -> row`
  - `visits_outside_hours(doctor_id, work_start, work_end) -> int`, the count of future `booked` visits outside the new hours
  - `free_consultation_rooms(department_id, doctor_id=None) -> rows`, consultation rooms of that department with no doctor, or the given doctor's own room
- Routes (new blueprint `hospital`, `url_prefix="/admin"`, file `routes/hospital.py`):
  - `GET /admin/doctors` `hospital.doctors` [admin]
  - `GET|POST /admin/doctors/new` `hospital.new_doctor` [admin]
  - `GET|POST /admin/doctors/<int:doctor_id>/edit` `hospital.edit_doctor` [admin]
  - `GET /admin/doctors/<int:doctor_id>/schedule?day=` `hospital.doctor_schedule` [admin], reusing `queries.doctor_schedule` (Q2) with the same prev/next day nav as `doctor_home.html`
- Rules: email is set at creation and not editable. A new email is refused if `indexes.users.contains(email)`. A department change with an incompatible room clears or reselects the room in the same `update`; the composite FK R8 is the DB guard (catch `ForeignKeyViolation`). An hours change is refused when `visits_outside_hours > 0`, because R2 only fires on appointment writes and would not protect existing visits. `CheckViolation` (end before start) is flashed.
- Templates: `doctors.html` (table plus "Schedule" and "Edit" buttons), `doctor_form.html` (new and edit; department select, room select, two `type=time` inputs), `doctor_schedule_admin.html`.
- Index: a new doctor is added with `indexes.users.put(email, {"id", "full_name", "email", "password_hash", "role": "doctor"})`; a name edit updates that row's `full_name`.
- Hooks: `audit("doctor_created" | "doctor_updated", "doctor", id, details)`.
- Tests: `test_admin_manages_doctors`. Admin creates a doctor, who can then sign in and open `/doctor/`. An edit to hours that would orphan a booked visit is refused and the hours stay unchanged (create a booked visit 2 days ahead first). A receptionist gets 403 on `/admin/doctors`. Delete the doctor and visit at the end.

### M4 Department Management (batch 3)

- Queries (`queries_hospital.py`): `department_overview() -> department_id, name, floor, phone, doctors, rooms, wards`; `add_department(name, floor, phone)`; `update_department(id, name, floor, phone)`; `rooms_of(department_id) -> room_id, room_no, room_type, doctor (name or null), beds`; `add_room(department_id, room_no, room_type)`; `delete_room(room_id) -> bool`.
- Routes (`hospital`):
  - `GET /admin/departments` `hospital.departments` [admin], a list with an add-department modal
  - `POST /admin/departments/new` `hospital.new_department` [admin]
  - `GET|POST /admin/departments/<int:department_id>` `hospital.department` [admin], the edit form plus its rooms table and an add-room form
  - `POST /admin/rooms/<int:room_id>/delete` `hospital.delete_room` [admin], with `data-confirm`. A room with a doctor or beds is refused by the FK (`ForeignKeyViolation`, flash "Room is in use")
- Assigning doctors to departments and rooms happens in the doctor edit form (M2), the one place that owns the R8 rule.
- Templates: `departments.html`, `department.html`.
- Hooks: `audit("department_created" | "department_updated" | "room_created" | "room_deleted", ...)`.
- Tests: `test_departments_and_rooms`. Add a department and a room, and a duplicate `room_no` is refused (UniqueViolation flashed, one row). Deleting a ward that has beds is refused and the room still exists. Clean up.
- `tests_sql.sql`: R8 (doctor room in another department, expect FK violation), R8b (second doctor in the same room, expect unique violation), R12 (bed in a consultation room; a ward with beds changes type; both expect FK violation).

### M10 Staff Management and M14 User and Access Control (batch 4)

- Tables: `staff`, `attendance`, `audit_log` (audit page already exists from batch 1).
- Queries (new `src/hms/queries_staff.py`):
  - `all_staff(day) -> staff_id, full_name, email, role, phone, hired_on, is_active, check_in, check_out` (left join attendance on `work_date = day`)
  - `add_staff(full_name, email, role, phone, password_hash) -> row`
  - `set_role(staff_id, role) -> row or None`; `set_active(staff_id, is_active) -> row or None`
  - `my_attendance(staff_id, days=14) -> rows`
  - `check_in(staff_id)` (insert; UniqueViolation means already checked in)
  - `check_out(staff_id) -> bool` (`update ... set check_out = now() where staff_id = %s and work_date = current_date and check_out is null returning`)
- Routes (new blueprint `staff`, `url_prefix="/staff"`, file `routes/staff.py`):
  - `GET /staff/?day=` `staff.index` [admin], staff list with today's attendance, add-staff modal, per-row role select and active toggle
  - `POST /staff/new` `staff.new` [admin]
  - `POST /staff/<int:staff_id>/role` `staff.set_role` [admin]
  - `POST /staff/<int:staff_id>/active` `staff.set_active` [admin], with `data-confirm`
  - `GET /staff/attendance` `staff.my_attendance` [admin, receptionist, nurse, pharmacist], the last 14 days plus a Check in or Check out button
  - `POST /staff/attendance/check-in` `staff.check_in`, `POST /staff/attendance/check-out` `staff.check_out` [same roles]
- Rules: an admin cannot change their own role or deactivate themselves (lockout guard, flash). Role values come from `access.STAFF_ROLES`.
- Index: a new staff member is `users.put`. Role and active changes mutate the row in `indexes.users` (`row["role"] = ...`, `row["is_active"] = ...`), which `require_role` checks on every request (section 4), so a deactivated or re-roled user is signed out on the next click.
- Hooks: `audit("staff_created" | "role_changed" | "staff_deactivated" | "staff_activated", "staff", id, "nurse -> pharmacist")`. `notify("<new role>", id, "account", "Your role is now Pharmacist")`; note that `notify` takes the recipient's role only to pick the column, and every staff role maps to `staff_id`.
- Templates: `staff.html`, `attendance.html`.
- Tests:
  - `test_attendance`: nurse1 checks in, and a second check-in leaves one row and flashes "already". Check-out sets `check_out`, and a second check-out changes nothing. Delete today's nurse1 row.
  - `test_deactivate_and_role_change`: admin deactivates nurse1, whose open session then gets redirected to login on `/staff/attendance` and whose fresh sign-in fails. Reactivate. Change pharmacist1 to nurse, and pharmacist1's open session loses `/pharmacy/` access (after batch 7; before it, assert on `/staff/attendance` staying 200 and the role pill text). Restore in `finally`.
  - Admin posting a role change for their own id is refused.
- `tests_sql.sql`: R17 (two check-ins in one day, check-out before check-in), `staff.role = 'janitor'`.

### M13 Emergency Management (batch 5)

- Tables: `emergency_case`, `doctor`, `staff`, `patient`.
- Queries (new `src/hms/queries_emergency.py`):
  - `open_cases() -> case_id, patient_name, patient_id, severity, complaint, status, arrived_at, doctor, doctor_id` where status is not closed
  - `closed_today() -> int`
  - `register_case(staff_id, patient_id, patient_name, severity, complaint) -> case_id`
  - `assign_case(case_id, doctor_id) -> bool` (`where status = 'waiting'`)
  - `close_case(case_id, doctor_id=None) -> bool` (when `doctor_id` is given, also `and doctor_id = %s`, which is R6 for doctors)
  - `doctors_for_assign() -> doctor_id, full_name, specialization, on_duty`, all doctors with `on_duty = work_start <= localtime and localtime < work_end`, on-duty first. Assign accepts any existing doctor, so tests do not depend on the clock
- Routes (new blueprint `emergency`, `url_prefix="/emergency"`):
  - `GET /emergency/` `emergency.board` [nurse, doctor, receptionist]
  - `GET|POST /emergency/new` `emergency.new` [nurse, receptionist]
  - `POST /emergency/<int:case_id>/assign` `emergency.assign` [nurse]
  - `POST /emergency/<int:case_id>/close` `emergency.close` [nurse, doctor], with `data-confirm`
- Data structure: `MinHeap` keyed by the tuple `(severity, arrived_at, case_id)`. Python compares tuples left to right, so the root is the most severe case and ties go to whoever arrived first; `case_id` makes keys unique so the heap never compares row dicts. Push all waiting cases, pop once for the "Next patient" `next-card`, pop the rest for the waiting table. This is a real priority queue: a later severity-1 arrival jumps ahead of earlier severity-3 cases, which plain arrival order would get wrong. `peek` is O(1), each pop O(log n).
- Optional patient link: the form has `patient_id` (optional number) and `patient_name`. If `patient_id` is given it must exist in `indexes.patients`, and the name comes from there. Otherwise the name is required ("Unknown" is acceptable). Walk-ins without a record are normal in an emergency department.
- Severity labels (constant `SEVERITY` in the route file, rendered with `segmented` radios): 1 Resuscitation `pill-red`, 2 Emergent `pill-red`, 3 Urgent `pill-orange`, 4 Less urgent `pill-blue`, 5 Non-urgent `pill-green`.
- Hooks: on register, `notify_staff_role("nurse", "emergency", "Severity 1: chest pain, Unknown", url_for("emergency.board"))`. On assign, `notify("doctor", doctor_id, "emergency", ...)`. `audit("emergency_registered" | "emergency_assigned" | "emergency_closed", "emergency_case", id)`.
- `auth.HOME["nurse"] = "emergency.board"`.
- Templates: `emergency.html` (next-card, waiting table with an assign form per row holding a doctor select, in-treatment table with close), `emergency_new.html`.
- Tests:
  - `test_triage_order`: register severity 3 then severity 1 (later arrival). The board HTML lists the severity-1 complaint before the severity-3 one. Two severity-2 cases list in arrival order. Catches FIFO ordering or a reversed key.
  - `test_emergency_flow`: nurse1 sees a new `emergency` notification after reception registers a case. Assign without a doctor is refused with the case still waiting. Assign sets `in_treatment`. A doctor who is not assigned cannot close it (still open), and the assigned doctor can. A patient gets 403 on `/emergency/`. Delete the cases.
  - `test_ds.py`: a MinHeap with tuple keys pops `(1, t2)` before `(3, t1)`, and `(2, t1)` before `(2, t2)`.
- `tests_sql.sql`: R15 (severity 6), R16 (in_treatment without a doctor; closed without `closed_at`).

### M5 Bed Management (batch 6)

- Tables: `room` (wards), `bed`, `admission`, `patient`, `doctor`.
- Queries (new `src/hms/queries_beds.py`):
  - `bed_board() -> room_id, room_no, department, bed_id, bed_no, admission_id, patient_id, patient, admitted_at, doctor` (left join the active admission), ordered by `room_no, bed_no`
  - `bed_row(bed_id) -> bed plus ward plus department, or None`
  - `admit(patient_id, bed_id, doctor_id, staff_id, reason) -> admission_id`
  - `discharge(admission_id) -> row (patient_id, bed) or None` (`where discharged_at is null`)
  - `recent_discharges(limit=10)`
  - `occupancy() -> total, occupied`, used by the admin dashboard card
- Routes (new blueprint `beds`, `url_prefix="/beds"`):
  - `GET /beds/` `beds.board` [nurse, admin]. One card per ward with a `bar-track` occupancy bar and a bed table showing Free (`pill-green`) or the patient with "Discharge". Nurse-only buttons are hidden for admin.
  - `GET /beds/<int:bed_id>/admit?q=` `beds.admit_form` [nurse]. A server-side patient search through `indexes.search_patients(q)` (the existing trie, no JS) lists matches, each with an "Admit here" form that has reason and an optional attending-doctor select (doctors of the ward's department).
  - `POST /beds/<int:bed_id>/admit` `beds.admit` [nurse]
  - `POST /beds/admissions/<int:admission_id>/discharge` `beds.discharge` [nurse], with `data-confirm`
- Concurrency: no Python pre-check is needed beyond "bed exists". The partial unique indexes are the guard. Catch `psycopg.errors.UniqueViolation` and branch on `error.diag.constraint_name`: `uq_bed_occupied` gives "This bed was just taken", `uq_patient_admitted` gives "This patient is already admitted".
- Data structure: none new. The rule lives in the DB; the trie is reused for patient lookup.
- Hooks: admit notifies the attending doctor (`admission`) and the patient ("You were admitted to W-2, bed 3"). Discharge notifies the patient. `audit("admitted" | "discharged", "admission", id, "W-2 bed 3")`.
- Admin dashboard: `admin_home.html` gains a "Beds" stat card (`occupied / total`, percent) from `occupancy()`.
- Templates: `beds.html`, `admit.html`.
- Tests: `test_beds`. Nurse admits patient 1 into a free bed, and the board shows the name. Admitting another patient into the same bed is refused ("just taken"), as is admitting patient 1 into another bed ("already admitted"); still one active row each. After discharge the board shows Free for that bed and the patient got a notification. A pharmacist or patient gets 403. Clean up admissions and notifications. (Admission rows have no dependents, so a plain delete works.)
- `tests_sql.sql`: R13 (discharge before admission), R14 (second active admission for the same bed and for the same patient; after a discharge the bed accepts a new admission).

### M7 Pharmacy: processing prescriptions (batch 7)

_Scope change: prescription dispensing was cut by the team; M7 is a medicine stock overview._

- Modelling decision: quantity lives on `prescription` (one line = one medicine for one visit), entered by the doctor in packs. Dispensing works per visit (all lines of one `diagnosis_id`) and is all or nothing.
- Doctor side: `visit.js` adds a "Qty" number cell (`name="quantity"`, min 1, max 100, default 1) between dosage and days, and `visit.html` gets the matching header. `doctor.read_prescriptions` reads `form.getlist("quantity")` by index and treats a missing value as 1, so the existing T5 post without quantity still passes; outside 1..100 it raises `VisitError`. `queries.complete_visit` inserts `quantity`. After completion with at least one item: `notify_staff_role("pharmacist", "prescription", "New prescription for <patient>", url_for("pharmacy.queue"))`.
- Queries (new `src/hms/queries_pharmacy.py`):
  - `pending_prescriptions() -> diagnosis_id, report_date, patient, patient_id, doctor, medicine_id, medicine, form, dosage, quantity, stock_qty` ordered by `report_date, diagnosis_id, medicine`. Group adjacent rows per `diagnosis_id` in Python, the same one-pass technique as `group_visits`, and mark a line short when `stock_qty < quantity`.
  - `recently_dispensed(limit=20)`
  - `dispense(diagnosis_id, staff_id) -> (patient_id, [(medicine_id, new_stock)])`, raising `DispenseError`. One `transaction()`:
    1. `select pr.prescription_id, pr.medicine_id, pr.quantity, m.name, m.stock_qty from prescription pr join medicine m using (medicine_id) where pr.diagnosis_id = %s and pr.dispensed_at is null for update` (this locks the lines and the medicine rows). No rows raises "Already dispensed", which makes a double click or two pharmacists harmless.
    2. First guard: any `stock_qty < quantity` raises "Not enough <name>: <stock> left, <quantity> needed".
    3. `update medicine set stock_qty = stock_qty - %s where medicine_id = %s returning stock_qty` per line. Second guard: the existing `check (stock_qty >= 0)` rolls the whole visit back. The route catches `CheckViolation` too.
    4. `update prescription set dispensed_at = now(), dispensed_by = %s where diagnosis_id = %s and dispensed_at is null`.
    5. Return the patient id from the diagnosis's appointment.
- Medicine stock pages move from `admin.py` to the new `pharmacy` blueprint. Move the routes `medicines`, `set_stock`, `new_medicine`, the `FORMS` list and the `LOW_STOCK` constant. `admin.py` keeps `running_out` and imports `LOW_STOCK` from `routes/pharmacy.py`. `queries.update_stock` and `queries.add_medicine` stay in `queries.py`. Update `url_for` in `medicines.html` and `admin_home.html` (grep for `admin.medicines`, `admin.set_stock`, `admin.new_medicine`). `/api/medicines` allows `pharmacist` too.
- Routes (new blueprint `pharmacy`, `url_prefix="/pharmacy"`):
  - `GET /pharmacy/` `pharmacy.queue` [pharmacist, admin]
  - `POST /pharmacy/dispense/<int:diagnosis_id>` `pharmacy.dispense` [pharmacist], with `data-confirm` naming the patient
  - `GET /pharmacy/medicines` `pharmacy.medicines`, `POST /pharmacy/medicines/<int:medicine_id>/stock` `pharmacy.set_stock`, `POST /pharmacy/medicines/new` `pharmacy.new_medicine` [pharmacist, admin]
- After a dispense, set `indexes.medicines.get(id)["stock_qty"] = new_stock` for each line, so the trie autocomplete and the admin heap show the new stock.
- Patient side: `queries.patient_history` also selects `pr.quantity, pr.dispensed_at`. `group_visits` copies them into each medicine dict. `history.html` and `patient_card.html` show "x2" and a pill: Dispensed `pill-green` or Waiting at pharmacy `pill-orange`.
- Hooks: dispense notifies the patient (`dispensed`, "Your medicines from 14.12 are ready", link `patient.history`). `audit("dispensed", "diagnosis", id, "Paracetamol x2, Ibuprofen x1")`, and `audit("stock_changed", "medicine", id, "40 -> 35")` on manual stock edits.
- `auth.HOME["pharmacist"] = "pharmacy.queue"`.
- Templates: `pharmacy.html` (one `card` per pending visit with its lines, a short-stock line in `text-red`, a Dispense button disabled when any line is short; then a recently dispensed table). `medicines.html` updated.
- Tests:
  - `test_dispense_flow`: complete a visit (reuse the T5 setup; skip if no slot) with Paracetamol, quantity 2. Read stock S. Pharmacist dispenses, so stock is S-2, `dispensed_at` and `dispensed_by` are set, `indexes.medicines` shows S-2, and patient1 has a `dispensed` notification. A second POST leaves stock at S-2 (catches a non-idempotent dispense). Restore stock.
  - `test_dispense_short_stock_is_atomic`: a visit with two medicines, one with stock set to 1 and quantity 2. Dispense is refused, both lines stay pending, and both stocks are unchanged (catches a partial dispense). Restore.
  - T5 asserts the saved `quantity` is 1 when the form omits it, and a variant posting `quantity: ["3"]` saves 3.
  - `test_roles_and_r6`: a doctor and a patient get 403 on `/pharmacy/`; a receptionist gets 403 on `/pharmacy/medicines`.
  - `test_heap_matches_q5` still passes (`running_out` stays in `admin.py`).
- `tests_sql.sql`: R10 (quantity 0), R11 (`dispensed_at` without `dispensed_by`).

### M12 Inventory: medical supplies (batch 7)

- Queries (`queries_pharmacy.py`): `all_supplies() -> supply_id, name, unit, stock_qty, reorder_level, is_low`, ordered by `stock_qty - reorder_level, name` so the most urgent come first. `add_supply(name, unit, stock_qty, reorder_level) -> row`. `adjust_supply(supply_id, delta) -> row` (`update supply set stock_qty = stock_qty + %s ... returning`). `set_reorder_level(supply_id, level) -> row`. `low_supply_count() -> int` for the admin dashboard.
- Routes (`pharmacy`):
  - `GET /pharmacy/supplies?low=1` `pharmacy.supplies` [pharmacist, admin]
  - `POST /pharmacy/supplies/new` `pharmacy.new_supply` [pharmacist]
  - `POST /pharmacy/supplies/<int:supply_id>/adjust` `pharmacy.adjust_supply` [pharmacist]. The form has a number and two submit buttons, `name="op" value="receive"` and `value="use"`, which give delta +n or -n
  - `POST /pharmacy/supplies/<int:supply_id>/reorder` `pharmacy.set_reorder` [pharmacist]
- Automatic alert: the trigger `trg_low_supply` (R19) inserts the notifications, so the Python code does nothing special. `CheckViolation` on a negative result is flashed as "Not enough <name> in stock".
- Data structure: none. The ordering is a single SQL `order by`, and a heap would duplicate it.
- Hooks: `audit("supply_received" | "supply_used" | "supply_created", "supply", id, "+50")`.
- Admin dashboard: `admin_home.html` adds the low-supply count next to "Running out soon".
- Templates: `supplies.html`, modelled on `medicines.html`.
- Tests: `test_supply_alert`. Pick a supply above its reorder level and use enough to cross it; pharmacist1 and the admin each get exactly one new `low_stock` notification. Using one more unit adds none (only crossings alert). Using more than the stock is refused with the stock unchanged. Restore stock and delete the notifications.
- `tests_sql.sql`: R19, an update that crosses the level, then `select count(*) from notification where kind = 'low_stock' and message like 'Test supply%'` returning 1 (echo the expectation).

## 4. Shared pieces built once in batch 1

| Piece | File | Contents |
|---|---|---|
| Roles | `src/hms/access.py` | `STAFF_ROLES = ("admin", "receptionist", "nurse", "pharmacist")`, `ALL_ROLES = ("patient", "doctor") + STAFF_ROLES`. `require_role` additionally looks up `indexes.users.get(session.get("email"))`; if the row is missing, `is_active` is False, or its role differs from `session["role"]`, it clears the session and aborts 401. That is one O(1) hash lookup per request, and it makes deactivation and role changes take effect immediately |
| Login | `src/hms/routes/auth.py` | `start_session` also stores `email`. Login refuses `user.get("is_active", True) is False` with the same "Invalid email or password". `HOME` gains `"nurse": "notifications.index"` and `"pharmacist": "notifications.index"`. `audit("sign_in")` after success; `audit("sign_in_failed", details=email)` on failure; `audit("sign_out")` on logout before `session.clear()` |
| Users index | `src/hms/indexes.py` | the staff query selects `is_active`; inactive staff stay in `users` (so their email still counts as taken) and are refused at login. Add `add_user(row)` used by later batches for new doctors and staff |
| Notifications | `src/hms/notifications.py` | `RECIPIENT_COLUMN = {"patient": "patient_id", "doctor": "doctor_id"}`, every other role maps to `staff_id`. The column name comes from this fixed mapping, never from user input. Functions: `notify(role, user_id, kind, message, link=None)`; `notify_staff_role(role, kind, message, link=None)` (`insert ... select staff_id from staff where role = %s and is_active`); `unread_count(role, user_id) -> int`; `recent(role, user_id, limit=50) -> rows`; `open_one(role, user_id, notification_id) -> link or None`, which marks it read only if it belongs to this user (R6); `mark_all_read(role, user_id)` |
| Audit | `src/hms/audit.py` | `audit(action, entity=None, entity_id=None, details=None)` reads actor role, id and name from `flask.session` when signed in, else null. `recent_audit(action=None, limit=200) -> rows`; `audit_actions() -> distinct actions` for the filter. It runs on its own connection after the main write; see Risks |
| Notifications UI | `src/hms/routes/notifications.py` | blueprint `notifications`, `url_prefix="/notifications"`. `GET /` `notifications.index` [ALL_ROLES]. `POST /<int:notification_id>/open` `notifications.open` redirects to the link or back. `POST /read-all` `notifications.read_all` |
| Badge | `src/hms/app.py` | register `notifications.bp`. Add `@app.context_processor` returning `{"unread": unread_count(session["role"], session["user_id"])}` when signed in, else 0 |
| Navbar | `templates/base.html` | in `nav-user` before the name: `<a href="{{ url_for('notifications.index') }}">Notifications{% if unread %} <span class="nav-badge">{{ unread }}</span>{% endif %}</a>`. Add `'nurse': []` and `'pharmacist': []` to `menus` and `('admin.audit', 'Audit log')` to admin |
| Style | `static/style.css` | one rule: `.nav-badge { display: inline-block; min-width: 18px; padding: 0 6px; border-radius: 999px; background: var(--red); color: #fff; font-size: 12px; text-align: center; }` |
| Audit page | `src/hms/routes/admin.py` + `templates/audit.html` | `GET /admin/audit?action=` `admin.audit` [admin]: a table of time, actor (name and role pill, or "anonymous"), action, entity#id, details, with an action filter select |
| Templates | `templates/notifications.html` | a list; unread rows bold with a `pill-blue` "New" tag; each row is a POST form to `open`; a "Mark all as read" button |

## 5. Batches

Run strictly in order, one implementer per batch. Each batch ends with all done-check commands green and the app starting. Shared files (`schema.sql`, `seed.py`, `queries.py`, `base.html`, `app.py`, `auth.py`, `test_app.py`) are touched by several batches, but never two at once, because batches are sequential. Schema and seed are touched only by batch 1.

### Batch 1. Foundation: schema, seed, roles, notifications, audit

- Files: `sql/schema.sql`, `scripts/seed.py`, `sql/tests_sql.sql`, `README.md`, `src/hms/access.py`, `src/hms/indexes.py`, `src/hms/routes/auth.py`, `src/hms/notifications.py` (new), `src/hms/audit.py` (new), `src/hms/routes/notifications.py` (new), `src/hms/routes/admin.py` (audit route only), `src/hms/app.py`, `src/hms/templates/base.html`, `src/hms/templates/notifications.html` (new), `src/hms/templates/audit.html` (new), `src/hms/static/style.css`, `tests/test_app.py`.
- Seed must also keep passing the existing tests: patient1, doctor1 and doctor2 data stay as today.
- `tests_sql.sql` gains probes for every rule R7-R20 from the 2.1 table that has no batch-specific owner (R18 two recipients, R20 update and delete on `audit_log`). Batches 3-7 add their own R-probes.
- New tests: `test_nurse_and_pharmacist_sign_in` (both land on `/notifications/` with 200, and a nurse gets 403 on `/admin/`). `test_notifications_are_private`: a seeded doctor1 notification id POSTed to `open` by patient1 stays unread (R6). `test_badge_counts_unread`: the badge shows the seeded count for doctor1, and after `read-all` there is no `nav-badge` in the HTML. `test_audit_sign_in`: a failed sign-in adds a `sign_in_failed` row with that email, an admin sees it on `/admin/audit`, and `query("delete from audit_log ...")` raises.
- Done-check: the four commands, plus a smoke sign-in as nurse1, pharmacist1 and admin (audit page shows the three sign-ins), and doctor1 shows the badge.
- Commit: `Add schema, seed, roles, notifications and audit log foundation`

### Batch 2. Patient profile and appointment notifications (M1, M3)

- Files: `src/hms/ds/trie.py`, `tests/test_ds.py`, `src/hms/indexes.py`, `src/hms/forms.py`, `src/hms/queries.py` (`update_patient`, `cancel_visit` return), `src/hms/routes/patient.py`, `src/hms/routes/reception.py`, `src/hms/routes/booking.py`, `src/hms/routes/doctor.py` (completed hook only), `src/hms/templates/edit_patient.html` (new), `src/hms/templates/reception_home.html`, `src/hms/templates/base.html` (patient Profile menu), `tests/test_app.py`.
- Done-check: the four commands. Smoke: patient1 edits their phone; reception renames a patient and finds them by the new name; booking as patient1 lights doctor1's badge.
- Commit: `Add patient profile editing and appointment notifications`

### Batch 3. Doctors, departments and rooms (M2, M4)

- Files: `src/hms/queries_hospital.py` (new), `src/hms/routes/hospital.py` (new), `src/hms/templates/doctors.html`, `doctor_form.html`, `doctor_schedule_admin.html`, `departments.html`, `department.html` (all new), `src/hms/indexes.py` (use `add_user`), `src/hms/app.py`, `src/hms/templates/base.html`, `sql/tests_sql.sql`, `tests/test_app.py`.
- Done-check: the four commands. Smoke: as admin, add a doctor, assign a room, open their schedule, add a room, and try deleting a ward (refused).
- Commit: `Add doctor, department and room management`

### Batch 4. Staff, attendance and access control (M10, M14)

- Files: `src/hms/queries_staff.py` (new), `src/hms/routes/staff.py` (new), `src/hms/templates/staff.html`, `attendance.html` (new), `src/hms/app.py`, `src/hms/templates/base.html` (Staff for admin, Attendance for staff roles), `sql/tests_sql.sql`, `tests/test_app.py`.
- Done-check: the four commands. Smoke: nurse1 checks in and out; admin deactivates nurse1 in another browser and nurse1's next click lands on login; the audit page shows `staff_deactivated`.
- Commit: `Add staff management, attendance and role control`

### Batch 5. Emergency triage (M13)

- Files: `src/hms/queries_emergency.py` (new), `src/hms/routes/emergency.py` (new), `src/hms/templates/emergency.html`, `emergency_new.html` (new), `src/hms/routes/auth.py` (nurse HOME), `src/hms/app.py`, `src/hms/templates/base.html`, `sql/tests_sql.sql`, `tests/test_ds.py`, `tests/test_app.py`.
- Done-check: the four commands. Smoke: reception registers a severity-1 case and it becomes the next card; nurse1's badge increments; the nurse assigns doctor1, who sees the notification and closes the case.
- Commit: `Add emergency triage with a min-heap priority queue`

### Batch 6. Beds and admissions (M5)

- Files: `src/hms/queries_beds.py` (new), `src/hms/routes/beds.py` (new), `src/hms/templates/beds.html`, `admit.html` (new), `src/hms/routes/admin.py` + `src/hms/templates/admin_home.html` (occupancy card), `src/hms/app.py`, `src/hms/templates/base.html`, `sql/tests_sql.sql`, `tests/test_app.py`.
- Done-check: the four commands. Smoke: nurse1 admits a patient into a free bed; the occupancy bar moves; the same bed in a second tab is refused; discharge.
- Commit: `Add bed management with admissions and discharge`

### Batch 7. Pharmacy dispensing and supplies (M7, M12)

_Scope change: prescription dispensing was cut by the team; M7 is a medicine stock overview._

- Files: `src/hms/queries_pharmacy.py` (new), `src/hms/routes/pharmacy.py` (new), `src/hms/routes/admin.py` (medicine routes removed, imports `LOW_STOCK`), `src/hms/routes/api.py` (pharmacist allowed), `src/hms/routes/doctor.py` (quantity, pharmacist hook), `src/hms/queries.py` (`complete_visit` quantity, `patient_history` columns, `group_visits`), `src/hms/static/visit.js`, `src/hms/templates/visit.html`, `history.html`, `patient_card.html`, `medicines.html`, `admin_home.html`, `pharmacy.html` (new), `supplies.html` (new), `src/hms/routes/auth.py` (pharmacist HOME), `src/hms/app.py`, `src/hms/templates/base.html` (pharmacist menu; admin Medicines points to `pharmacy.medicines`), `sql/tests_sql.sql`, `tests/test_app.py`.
- If this is too large for one pass, split it at the supplies routes: 7a is M7 (dispensing and the medicines move), 7b is M12 (supplies), in that order.
- Done-check: the four commands. Smoke: doctor1 completes a visit with quantity 2; pharmacist1 dispenses it and stock drops by 2; patient1 history shows Dispensed; using gloves below the reorder level lights the pharmacist's badge.
- Commit: `Add prescription dispensing and medical supply inventory`

After batch 7, separately and optional: update `docs/DEFENSE.md` with the new rules R7-R20, the triage heap, and a 2-minute demo path for the new roles.

## 6. Risks and open questions

- Audit and notification writes run on their own connection after the main transaction commits. A crash between the two loses an audit row but never corrupts data. This is acceptable for the scope; the fix would be passing `cur` into the helpers.
- Email uniqueness across patient, doctor and staff tables is enforced only by the in-memory `users` hash table, as today. Two concurrent sign-ups with the same email in different tables could both pass. Low risk for a demo.
- Doctors have no attendance. Attendance covers the `staff` table only, because doctors have their own schedule (`work_start`/`work_end`). Open question for the user: is that acceptable, or should doctors check in too (it would need `attendance.doctor_id` with `num_nonnulls`)?
- No extra data structure is proposed. A from-scratch FIFO queue was considered for the pharmacy queue and rejected, because SQL `order by report_date` already gives FIFO and an in-memory copy would only duplicate it. The new DS work is `Trie.remove` (needed for renames) and `MinHeap` with tuple keys (triage).
- Seeded "today" data (emergency cases, attendance, pending prescriptions) is relative to `date.today()`, so run `init_db.py` on the morning of the defense, as already documented.
- `require_role` now reads `session["email"]`. Sessions created before batch 1 lack it and are signed out once; tests sign in fresh, so they are unaffected.
