-- constraint tests T1-T4 and R2.
-- run: psql -U postgres -d hospital -P pager=off -f sql/tests_sql.sql
-- every test that should fail prints an error, the rest print insert/update.
-- everything runs inside one transaction that is rolled back at the end,
-- so the database is left exactly as it was.

\set ON_ERROR_ROLLBACK on
begin;

insert into department (name, floor) values ('Test department', 9)
returning department_id \gset

insert into doctor (department_id, full_name, specialization, email, work_start, work_end, password_hash)
values (:department_id, 'Dr. Test Doctor', 'Tester', 'test.doctor@hospital.uz', '09:00', '17:00', 'x')
returning doctor_id \gset

insert into patient (full_name, birth_date, gender, phone, password_hash)
values ('Test Patient', '1990-05-10', 'M', '+998901234567', 'x')
returning patient_id \gset

insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (:patient_id, :doctor_id, '2030-01-10', '10:00')
returning appointment_id \gset

insert into medicine (name, form, stock_qty, unit_price)
values ('Test medicine', 'tablet', 100, 2.50)
returning medicine_id \gset

insert into diagnosis (appointment_id, diagnosis_text)
values (:appointment_id, 'Hypertension')
returning diagnosis_id \gset

\echo '===== T1: same doctor, date and time (expect unique violation uq_doctor_slot) ====='
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (:patient_id, :doctor_id, '2030-01-10', '10:00');

\echo '===== T1b: cancel the visit, the slot becomes free (expect success) ====='
update appointment set status = 'cancelled' where appointment_id = :appointment_id;
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (:patient_id, :doctor_id, '2030-01-10', '10:00');

\echo '===== T2: patient 999999 does not exist (expect foreign key violation) ====='
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (999999, :doctor_id, '2030-01-11', '11:00');

\echo '===== T3: second diagnosis for the same visit (expect unique violation) ====='
insert into diagnosis (appointment_id, diagnosis_text)
values (:appointment_id, 'Another diagnosis');

\echo '===== T4a: duration_days = 0 (expect check violation) ====='
insert into prescription (diagnosis_id, medicine_id, dosage, duration_days)
values (:diagnosis_id, :medicine_id, '1 tablet', 0);

\echo '===== T4b: same medicine twice in one diagnosis (expect unique violation) ====='
insert into prescription (diagnosis_id, medicine_id, dosage, duration_days)
values (:diagnosis_id, :medicine_id, '1 tablet', 5);
insert into prescription (diagnosis_id, medicine_id, dosage, duration_days)
values (:diagnosis_id, :medicine_id, '2 tablets', 5);

\echo '===== T4c: stock_qty = -5 (expect check violation) ====='
update medicine set stock_qty = -5 where medicine_id = :medicine_id;

\echo '===== R2a: 07:00, before the doctor starts at 09:00 (expect trigger error) ====='
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (:patient_id, :doctor_id, '2030-01-12', '07:00');

\echo '===== R2b: 17:00, the doctor ends at 17:00 (expect trigger error) ====='
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (:patient_id, :doctor_id, '2030-01-12', '17:00');

\echo '===== R2c: 16:30, last slot of the day (expect success) ====='
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (:patient_id, :doctor_id, '2030-01-12', '16:30');

rollback;
\echo '===== done, all test rows were rolled back ====='
