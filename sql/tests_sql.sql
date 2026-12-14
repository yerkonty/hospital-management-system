-- constraint tests T1-T4, R2, R7, R8, R12, R13, R14, R15, R16, R17, R18 and R20, plus the new roles and supply stock check.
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

\echo '===== R7a: second room with the same room_no (expect unique violation) ====='
insert into room (department_id, room_no, room_type) values (:department_id, 'T-1', 'consultation');
insert into room (department_id, room_no, room_type) values (:department_id, 'T-1', 'procedure');

\echo '===== R7b: room_type = garage (expect check violation) ====='
insert into room (department_id, room_no, room_type) values (:department_id, 'T-2', 'garage');

insert into department (name, floor) values ('Test department 2', 8)
returning department_id as other_department_id \gset
insert into room (department_id, room_no, room_type) values (:department_id, 'T-4', 'consultation')
returning room_id as room_a \gset
insert into room (department_id, room_no, room_type) values (:other_department_id, 'T-5', 'consultation')
returning room_id as room_b \gset
insert into room (department_id, room_no, room_type) values (:department_id, 'T-6', 'ward')
returning room_id as ward_id \gset

\echo '===== R8a: doctor room is in another department (expect foreign key violation) ====='
update doctor set room_id = :room_b where doctor_id = :doctor_id;

\echo '===== R8b: doctor room is in the own department (expect success) ====='
update doctor set room_id = :room_a where doctor_id = :doctor_id;

\echo '===== R8c: second doctor in the same room (expect unique violation uq_doctor_room) ====='
insert into doctor (department_id, room_id, full_name, specialization, email, work_start, work_end, password_hash)
values (:department_id, :room_a, 'Dr. Second Doctor', 'Tester', 'second.doctor@hospital.uz', '09:00', '17:00', 'x');

\echo '===== R12a: bed in a consultation room (expect foreign key violation) ====='
insert into bed (room_id, bed_no) values (:room_a, '1');

\echo '===== R12b: bed in a ward (expect success) ====='
insert into bed (room_id, bed_no) values (:ward_id, '1');

\echo '===== R12c: a ward with beds changes type (expect foreign key violation) ====='
update room set room_type = 'procedure' where room_id = :ward_id;

select bed_id as test_bed from bed where room_id = :ward_id and bed_no = '1' \gset
insert into staff (full_name, email, role, password_hash)
values ('Test Admitter', 'test.admitter@hospital.uz', 'nurse', 'x')
returning staff_id as admitter_id \gset
insert into patient (full_name, birth_date, gender, phone, password_hash)
values ('Test Patient Two', '1991-01-01', 'F', '+998901234568', 'x')
returning patient_id as patient_two \gset

\echo '===== R13: discharge before admission (expect check violation) ====='
insert into admission (patient_id, bed_id, admitted_by, reason, admitted_at, discharged_at)
values (:patient_id, :test_bed, :admitter_id, 'test', now(), now() - interval '1 day');

\echo '===== R14a: first active admission (expect success) ====='
insert into admission (patient_id, bed_id, admitted_by, reason)
values (:patient_id, :test_bed, :admitter_id, 'test');

\echo '===== R14b: second patient into the same bed (expect unique violation uq_bed_occupied) ====='
insert into admission (patient_id, bed_id, admitted_by, reason)
values (:patient_two, :test_bed, :admitter_id, 'test');

\echo '===== R14c: same patient into a second bed (expect unique violation uq_patient_admitted) ====='
insert into bed (room_id, bed_no) values (:ward_id, '2') returning bed_id as other_bed \gset
insert into admission (patient_id, bed_id, admitted_by, reason)
values (:patient_id, :other_bed, :admitter_id, 'test');

\echo '===== R14d: after discharge the bed accepts a new admission (expect success) ====='
update admission set discharged_at = now() where bed_id = :test_bed and discharged_at is null;
insert into admission (patient_id, bed_id, admitted_by, reason)
values (:patient_two, :test_bed, :admitter_id, 'test');

\echo '===== roles: nurse and pharmacist are accepted (expect success) ====='
insert into staff (full_name, email, role, password_hash)
values ('Test Nurse', 'test.nurse@hospital.uz', 'nurse', 'x'),
       ('Test Pharmacist', 'test.pharmacist@hospital.uz', 'pharmacist', 'x');

\echo '===== roles: janitor (expect check violation) ====='
insert into staff (full_name, email, role, password_hash)
values ('Test Janitor', 'test.janitor@hospital.uz', 'janitor', 'x');

insert into staff (full_name, email, role, password_hash)
values ('Test Attendee', 'test.attendee@hospital.uz', 'nurse', 'x')
returning staff_id as attendee_id \gset

\echo '===== R17a: first check-in of the day (expect success) ====='
insert into attendance (staff_id) values (:attendee_id);

\echo '===== R17b: second check-in the same day (expect unique violation) ====='
insert into attendance (staff_id) values (:attendee_id);

\echo '===== R17c: check-out before check-in (expect check violation) ====='
update attendance set check_out = check_in - interval '1 hour' where staff_id = :attendee_id;

\echo '===== R17d: check-out after check-in (expect success) ====='
update attendance set check_out = check_in + interval '8 hours' where staff_id = :attendee_id;

\echo '===== R15: severity 6 (expect check violation) ====='
insert into emergency_case (patient_name, severity, complaint, registered_by)
values ('Unknown', 6, 'test', :attendee_id);

\echo '===== R16a: case in treatment without a doctor (expect check violation) ====='
insert into emergency_case (patient_name, severity, complaint, status, registered_by)
values ('Unknown', 2, 'test', 'in_treatment', :attendee_id);

\echo '===== R16b: closed case without closed_at (expect check violation) ====='
insert into emergency_case (patient_name, severity, complaint, status, doctor_id, registered_by)
values ('Unknown', 2, 'test', 'closed', :doctor_id, :attendee_id);

\echo '===== R16c: waiting case, then closed with a doctor and closed_at (expect success) ====='
insert into emergency_case (patient_name, severity, complaint, registered_by)
values ('Unknown', 2, 'test', :attendee_id);
update emergency_case set status = 'closed', doctor_id = :doctor_id, closed_at = now()
where complaint = 'test';

\echo '===== supply: stock_qty = -1 (expect check violation) ====='
insert into supply (name, unit, stock_qty) values ('Test supply', 'box', -1);

\echo '===== R19: supply crosses its reorder level (expect success) ====='
insert into supply (name, unit, stock_qty, reorder_level) values ('Test supply', 'box', 12, 10);
update supply set stock_qty = 9 where name = 'Test supply';
update supply set stock_qty = 8 where name = 'Test supply';
\echo '===== R19: low_stock notifications for Test supply (expect one per active pharmacist and admin, none repeated) ====='
select count(*) as notifications, (select count(*) from staff where role in ('pharmacist', 'admin') and is_active) as expected
from notification where kind = 'low_stock' and message like 'Test supply%';

\echo '===== R18a: notification for a patient and a doctor at once (expect check violation) ====='
insert into notification (patient_id, doctor_id, kind, message)
values (:patient_id, :doctor_id, 'booked', 'two recipients');

\echo '===== R18b: notification with no recipient (expect check violation) ====='
insert into notification (kind, message) values ('booked', 'no recipient');

\echo '===== R18c: notification for one patient (expect success) ====='
insert into notification (patient_id, kind, message) values (:patient_id, 'booked', 'one recipient');

\echo '===== R20a: insert an audit row (expect success) ====='
insert into audit_log (action, details) values ('test', 'probe') returning audit_id \gset

\echo '===== R20b: update an audit row (expect error audit_log is append-only) ====='
update audit_log set details = 'changed' where audit_id = :audit_id;

\echo '===== R20c: delete an audit row (expect error audit_log is append-only) ====='
delete from audit_log where audit_id = :audit_id;

rollback;
\echo '===== done, all test rows were rolled back ====='
