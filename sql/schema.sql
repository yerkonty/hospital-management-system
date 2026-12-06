drop table if exists prescription, medicine, diagnosis, appointment,
                     patient, doctor, staff, department cascade;

create table department (
    department_id serial primary key,
    name          varchar(80) not null unique,
    floor         smallint,
    phone         varchar(20)
);

create table doctor (
    doctor_id      serial primary key,
    department_id  int not null references department(department_id),
    full_name      varchar(100) not null,
    specialization varchar(80)  not null,
    email          varchar(100) not null unique,
    work_start     time not null,
    work_end       time not null,
    password_hash  varchar(255) not null,
    check (work_end > work_start)
);

create table staff (
    staff_id      serial primary key,
    full_name     varchar(100) not null,
    email         varchar(100) not null unique,
    role          varchar(15)  not null check (role in ('admin', 'receptionist')),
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
