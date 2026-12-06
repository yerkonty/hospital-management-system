drop table if exists prescription, medicine, diagnosis, appointment, 
                     patient, doctor, staff, department CASCADE;

create table department (
    department_id serial primary key,
    name varchar(80) not null unique,
    floor smallint,
    phone varchar(20)
);

CREATE TABLE doctor (
    doctor_id      SERIAL PRIMARY KEY,
    department_id  INT NOT NULL REFERENCES department(department_id),
    full_name      VARCHAR(100) NOT NULL,
    specialization VARCHAR(80)  NOT NULL,
    email          VARCHAR(100) NOT NULL UNIQUE,
    work_start     TIME NOT NULL,
    work_end       TIME NOT NULL,
    password_hash  VARCHAR(255) NOT NULL,
    CHECK (work_end > work_start)
);

CREATE TABLE staff (
    staff_id      SERIAL PRIMARY KEY,
    full_name     VARCHAR(100) NOT NULL,
    email         VARCHAR(100) NOT NULL UNIQUE,
    role          VARCHAR(15)  NOT NULL CHECK (role IN ('admin', 'receptionist')),
    password_hash VARCHAR(255) NOT NULL
);

CREATE TABLE patient (
    patient_id    SERIAL PRIMARY KEY,
    registered_by INT REFERENCES staff(staff_id),
    full_name     VARCHAR(100) NOT NULL,
    birth_date    DATE NOT NULL CHECK (birth_date <= CURRENT_DATE),
    gender        CHAR(1) CHECK (gender IN ('M', 'F')),
    phone         VARCHAR(20)  NOT NULL,
    email         VARCHAR(100) UNIQUE,
    password_hash VARCHAR(255) NOT NULL
);

CREATE TABLE appointment (
    appointment_id SERIAL PRIMARY KEY,
    patient_id     INT  NOT NULL REFERENCES patient(patient_id),
    doctor_id      INT  NOT NULL REFERENCES doctor(doctor_id),
    appt_date      DATE NOT NULL,
    appt_time      TIME NOT NULL,
    status         VARCHAR(10) NOT NULL DEFAULT 'booked'
                   CHECK (status IN ('booked', 'completed', 'cancelled')),
    reason         VARCHAR(200)
);

CREATE UNIQUE INDEX uq_doctor_slot
    ON appointment (doctor_id, appt_date, appt_time)
    WHERE status <> 'cancelled';

CREATE TABLE diagnosis (
    diagnosis_id   SERIAL PRIMARY KEY,
    appointment_id INT NOT NULL UNIQUE REFERENCES appointment(appointment_id),
    diagnosis_text TEXT NOT NULL,
    notes          TEXT,
    report_date    DATE DEFAULT CURRENT_DATE
);

CREATE TABLE medicine (
    medicine_id SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    form        VARCHAR(30),
    stock_qty   INT NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
    unit_price  NUMERIC(10, 2) CHECK (unit_price >= 0)
);

CREATE TABLE prescription (
    prescription_id SERIAL PRIMARY KEY,
    diagnosis_id    INT NOT NULL REFERENCES diagnosis(diagnosis_id),
    medicine_id     INT NOT NULL REFERENCES medicine(medicine_id),
    dosage          VARCHAR(60) NOT NULL,
    duration_days   SMALLINT NOT NULL CHECK (duration_days > 0),
    UNIQUE (diagnosis_id, medicine_id)
);