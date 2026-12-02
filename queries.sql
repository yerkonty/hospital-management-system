\echo '===== Q1: free slots of doctor 1 on 2026-12-05 ====='
select slot::time as free_time
from doctor d,
     generate_series(date '2026-12-05' + d.work_start,
                     date '2026-12-05' + d.work_end - interval '30 minutes',
                     interval '30 minutes') as slot
where d.doctor_id = 1
  and slot::time not in (
      select appt_time
      from appointment
      where doctor_id = 1
        and appt_date = '2026-12-05'
        and status <> 'cancelled'
  )
order by free_time;

\echo '===== Q2: schedule of doctor 1 for today ====='
select a.appt_time, p.full_name as patient, a.reason, a.status
from appointment a
join patient p on p.patient_id = a.patient_id
where a.doctor_id = 1
  and a.appt_date = current_date
  and a.status <> 'cancelled'
order by a.appt_time;

\echo '===== Q3: full medical history of patient 5 ====='
select a.appt_date, d.full_name as doctor, dg.diagnosis_text,
       m.name as medicine, pr.dosage, pr.duration_days
from appointment a
join doctor d       on d.doctor_id = a.doctor_id
join diagnosis dg   on dg.appointment_id = a.appointment_id
left join prescription pr on pr.diagnosis_id = dg.diagnosis_id
left join medicine m      on m.medicine_id = pr.medicine_id
where a.patient_id = 5
order by a.appt_date desc;

\echo '===== Q4: appointments per department per month ====='
select dep.name as department,
       to_char(a.appt_date, 'YYYY-MM') as month,
       count(*) as visits
from appointment a
join doctor d       on d.doctor_id = a.doctor_id
join department dep on dep.department_id = d.department_id
where a.status <> 'cancelled'
group by dep.name, month
order by month, dep.name;

\echo '===== Q5: medicines with low stock ====='
select name, form, stock_qty
from medicine
where stock_qty < 20
order by stock_qty;

\echo '===== Q6: doctor workload, completed visits in last 30 days ====='
select d.full_name, d.specialization,
       count(a.appointment_id) as completed_visits,
       rank() over (order by count(a.appointment_id) desc) as place
from doctor d
left join appointment a
       on a.doctor_id = d.doctor_id
      and a.status = 'completed'
      and a.appt_date >= current_date - interval '30 days'
group by d.doctor_id, d.full_name, d.specialization
order by completed_visits desc;