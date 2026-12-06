from hms.db import query

def free_slots(doctor_id, day):
    return query("""
        select slot::time as free_time
        from doctor d,
             generate_series(%(day)s::date + d.work_start,
                             %(day)s::date + d.work_end - interval '30 minutes',
                             interval '30 minutes') as slot
        where d.doctor_id = %(doctor_id)s
          and slot::time not in (
              select appt_time
              from appointment
              where doctor_id = %(doctor_id)s
                and appt_date = %(day)s
                and status <> 'cancelled'
          )
        order by free_time
    """, {"doctor_id": doctor_id, "day": day})


def doctor_schedule(doctor_id,day):
    return query("""
        select a.appointment_id, a.appt_time, p.patient_id,
               p.full_name as patient, a.reason, a.status
        from appointment a
        join patient p on p.patient_id = a.patient_id
        where a.doctor_id = %s
          and a.appt_date = %s
          and a.status <> 'cancelled'
        order by a.appt_time
    """, (doctor_id, day))

def patient_history(patient_id):
    return query("""
        select a.appointment_id, a.appt_date, a.appt_time,
               d.full_name as doctor, dep.name as department,
               dg.diagnosis_text, dg.notes,
               m.name as medicine, pr.dosage, pr.duration_days
        from appointment a
        join doctor d       on d.doctor_id = a.doctor_id
        join department dep on dep.department_id = d.department_id
        join diagnosis dg   on dg.appointment_id = a.appointment_id
        left join prescription pr on pr.diagnosis_id = dg.diagnosis_id
        left join medicine m      on m.medicine_id = pr.medicine_id
        where a.patient_id = %s
        order by a.appt_date desc, a.appointment_id
    """, (patient_id,))

def visits_per_department():
    return query("""
        select dep.name as department,
               to_char(a.appt_date, 'YYYY-MM') as month,
               count(*) as visits
        from appointment a
        join doctor d       on d.doctor_id = a.doctor_id
        join department dep on dep.department_id = d.department_id
        where a.status <> 'cancelled'
        group by dep.name, month
        order by month, dep.name
    """)

def low_stock(threshold=20):
    return query("""
        select medicine_id, name, form, stock_qty
        from medicine
        where stock_qty < %s
        order by stock_qty
    """, (threshold,))


def doctor_workload():
    return query("""
        select d.doctor_id, d.full_name, d.specialization,
               count(a.appointment_id) as completed_visits,
               rank() over (order by count(a.appointment_id) desc) as place
        from doctor d
        left join appointment a
               on a.doctor_id = d.doctor_id
              and a.status = 'completed'
              and a.appt_date >= current_date - interval '30 days'
        group by d.doctor_id, d.full_name, d.specialization
        order by completed_visits desc
    """)

def group_visits(rows):
    # Q3 returns one row per prescription. This joins rows of the same visit
    # into one visit with a list of medicines, in one pass, O(n). It works
    # because the query orders rows so that one visit's rows are adjacent.
    visits = []
    for row in rows:
        if not visits or visits[-1]["appointment_id"] != row["appointment_id"]:
            visits.append({
                "appointment_id": row["appointment_id"],
                "appt_date": row["appt_date"],
                "appt_time": row["appt_time"],
                "doctor": row["doctor"],
                "department": row["department"],
                "diagnosis_text": row["diagnosis_text"],
                "notes": row["notes"],
                "medicines": [],
            })
        if row["medicine"] is not None:
            visits[-1]["medicines"].append({
                "name": row["medicine"],
                "dosage": row["dosage"],
                "days": row["duration_days"],
            })
    return visits


def upcoming_visits(patient_id):
    return query("""
        select a.appointment_id, a.appt_date, a.appt_time, a.reason,
               d.full_name as doctor, dep.name as department
        from appointment a
        join doctor d       on d.doctor_id = a.doctor_id
        join department dep on dep.department_id = d.department_id
        where a.patient_id = %s
          and a.status = 'booked'
          and a.appt_date >= current_date
        order by a.appt_date, a.appt_time
    """, (patient_id,))


def cancel_visit(appointment_id, patient_id):
    rows = query("""
        update appointment
        set status = 'cancelled'
        where appointment_id = %s
          and patient_id = %s
          and status = 'booked'
        returning appointment_id
    """, (appointment_id, patient_id))
    return len(rows) == 1

def departments():
    return query("select department_id, name from department order by name")


def doctors_in_department(department_id):
    return query("""
        select doctor_id, full_name, specialization, work_start, work_end
        from doctor
        where department_id = %s
        order by full_name
    """, (department_id,))


def book_visit(patient_id, doctor_id, day, appt_time, reason):
    rows = query("""
        insert into appointment (patient_id, doctor_id, appt_date, appt_time, reason)
        values (%s, %s, %s, %s, %s)
        returning appointment_id
    """, (patient_id, doctor_id, day, appt_time, reason or None))
    return rows[0]["appointment_id"]


if __name__ == "__main__":
    print("Q1", free_slots(1, "2026-12-05"))
    print("Q3", patient_history(5))
    print("Q5", low_stock())