insert into department(name, floor) values ('Cardiology', 2);

insert into doctor (department_id, full_name, specialization, email, work_start, work_end, password_hash)
values (1, 'Dr. Aliev', 'Cardiologist', 'aliev@hospital.uz', '09:00', '17:00', 'x');

insert into patient (full_name, birth_date, gender, phone, password_hash)
values ('Ivan Petrov', '1990-05-10', 'M', '+998901234567', 'x');

insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (1, 1, '2026-12-10', '10:00');

insert into medicine (name, form, stock_qty, unit_price)
values ('Paracetamol', 'tablet', 100, 2.50);

insert into diagnosis (appointment_id, diagnosis_text)
values (1, 'Hypertension');

\echo '===== T1: тот же врач, дата и время (ждём ошибку unique) ====='
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (1, 1, '2026-12-10', '10:00');

\echo '===== T1b: отменяем запись, слот освобождается (ждём успех) ====='
update appointment set status = 'cancelled' where appointment_id = 1;
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (1, 1, '2026-12-10', '10:00');

\echo '===== T2: несуществующий пациент 9999 (ждём ошибку foreign key) ====='
insert into appointment (patient_id, doctor_id, appt_date, appt_time)
values (9999, 1, '2026-12-11', '11:00');

\echo '===== T3: второй диагноз на тот же визит (ждём ошибку unique) ====='
insert into diagnosis (appointment_id, diagnosis_text)
values (1, 'Another diagnosis');

\echo '===== T4a: duration_days = 0 (ждём ошибку check) ====='
insert into prescription (diagnosis_id, medicine_id, dosage, duration_days)
values (1, 1, '1 tablet', 0);

\echo '===== T4b: stock_qty = -5 (ждём ошибку check) ====='
insert into medicine (name, stock_qty) values ('Aspirin', -5);