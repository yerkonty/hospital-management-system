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

-- R1: one doctor cannot have two active visits in the same slot.
-- cancelled visits are ignored, so a cancelled slot can be booked again.
create unique index uq_doctor_slot
    on appointment (doctor_id, appt_date, appt_time)
    where status <> 'cancelled';

-- R2: a visit must be inside the doctor's working hours.
-- a check constraint cannot read another table (doctor), so this is a trigger.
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

-- R3: at most one diagnosis per visit (unique appointment_id).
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

-- R4 and R5: the m:n link between diagnosis and medicine.
-- a medicine appears at most once per diagnosis, duration must be positive.
create table prescription (
    prescription_id serial primary key,
    diagnosis_id    int not null references diagnosis(diagnosis_id),
    medicine_id     int not null references medicine(medicine_id),
    dosage          varchar(60) not null,
    duration_days   smallint not null check (duration_days > 0),
    unique (diagnosis_id, medicine_id)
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
                    check (kind in ('booked', 'cancelled', 'completed', 'emergency',
                                    'admission', 'low_stock', 'account')),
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
