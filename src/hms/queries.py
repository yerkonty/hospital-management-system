from datetime import date

from hms.db import query, transaction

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
               p.full_name as patient, p.birth_date, p.gender, a.reason, a.status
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
        returning appointment_id, doctor_id, appt_date, appt_time
    """, (appointment_id, patient_id))
    return rows[0] if rows else None

def departments():
    return query("select department_id, name from department order by name")


def doctors_in_department(department_id):
    return query("""
        select doctor_id, full_name, specialization, work_start, work_end
        from doctor
        where department_id = %s
        order by full_name
    """, (department_id,))


def day_slots(doctor_id, day):
    # like Q1, but returns every slot of the working day with a taken flag,
    # so the page can show busy slots greyed out instead of hiding them.
    return query("""
        select slot::time as slot_time,
               a.patient_id as taken_by
        from doctor d
        cross join generate_series(%(day)s::date + d.work_start,
                                   %(day)s::date + d.work_end - interval '30 minutes',
                                   interval '30 minutes') as slot
        left join appointment a
               on a.doctor_id = d.doctor_id
              and a.appt_date = %(day)s
              and a.appt_time = slot::time
              and a.status <> 'cancelled'
        where d.doctor_id = %(doctor_id)s
        order by slot_time
    """, {"doctor_id": doctor_id, "day": day})


def patient_day_visits(patient_id, day):
    return query("""
        select appt_time, doctor_id
        from appointment
        where patient_id = %s and appt_date = %s and status = 'booked'
    """, (patient_id, day))


def patient_conflict(patient_id, doctor_id, day, appt_time):
    # a patient cannot be in two places at the same time, and one visit per
    # doctor per day is enough; returns a message or None.
    rows = query("""
        select a.appt_time, a.doctor_id, d.full_name as doctor
        from appointment a
        join doctor d on d.doctor_id = a.doctor_id
        where a.patient_id = %s
          and a.appt_date = %s
          and a.status = 'booked'
          and (a.doctor_id = %s or a.appt_time = %s)
        order by a.appt_time
        limit 1
    """, (patient_id, day, doctor_id, appt_time))
    if not rows:
        return None
    visit = rows[0]
    time_text = visit["appt_time"].strftime("%H:%M")
    if visit["doctor_id"] == doctor_id:
        return f"You already have a visit with {visit['doctor']} on this day at {time_text}"
    return f"You already have a visit with {visit['doctor']} at {time_text} on this day"


def book_visit(patient_id, doctor_id, day, appt_time, reason):
    rows = query("""
        insert into appointment (patient_id, doctor_id, appt_date, appt_time, reason)
        values (%s, %s, %s, %s, %s)
        returning appointment_id
    """, (patient_id, doctor_id, day, appt_time, reason or None))
    return rows[0]["appointment_id"]


# ---------- doctor ----------

class VisitError(Exception):
    pass


def visit_details(appointment_id, doctor_id):
    # doctor_id in the where clause is R6: a doctor opens only their own visits.
    rows = query("""
        select a.appointment_id, a.appt_date, a.appt_time, a.status, a.reason,
               p.patient_id, p.full_name as patient, p.birth_date, p.gender, p.phone,
               dg.diagnosis_text, dg.notes
        from appointment a
        join patient p          on p.patient_id = a.patient_id
        left join diagnosis dg  on dg.appointment_id = a.appointment_id
        where a.appointment_id = %s
          and a.doctor_id = %s
    """, (appointment_id, doctor_id))
    return rows[0] if rows else None


def visit_prescriptions(appointment_id):
    return query("""
        select m.name, m.form, pr.dosage, pr.duration_days
        from prescription pr
        join diagnosis dg on dg.diagnosis_id = pr.diagnosis_id
        join medicine m   on m.medicine_id = pr.medicine_id
        where dg.appointment_id = %s
        order by m.name
    """, (appointment_id,))


def complete_visit(appointment_id, doctor_id, diagnosis_text, notes, items):
    # one transaction: diagnosis + all prescriptions + status change are saved
    # together or not at all (atomicity). "for update" locks the visit row so
    # two browser tabs cannot complete the same visit at the same time.
    with transaction() as cur:
        cur.execute("""
            select status, appt_date
            from appointment
            where appointment_id = %s and doctor_id = %s
            for update
        """, (appointment_id, doctor_id))
        visit = cur.fetchone()
        if visit is None:
            raise VisitError("Visit not found")
        if visit["status"] != "booked":
            raise VisitError("This visit is already closed")
        if visit["appt_date"] > date.today():
            raise VisitError("A future visit cannot be completed yet")

        cur.execute("""
            insert into diagnosis (appointment_id, diagnosis_text, notes)
            values (%s, %s, %s)
            returning diagnosis_id
        """, (appointment_id, diagnosis_text, notes or None))
        diagnosis_id = cur.fetchone()["diagnosis_id"]

        for item in items:
            cur.execute("""
                insert into prescription (diagnosis_id, medicine_id, dosage, duration_days)
                values (%s, %s, %s, %s)
            """, (diagnosis_id, item["medicine_id"], item["dosage"], item["days"]))

        cur.execute("""
            update appointment
            set status = 'completed'
            where appointment_id = %s
        """, (appointment_id,))


def doctor_patients(doctor_id):
    return query("""
        select p.patient_id, p.full_name, p.birth_date, p.gender, p.phone,
               count(*) filter (where a.status = 'completed') as visits,
               max(a.appt_date) filter (where a.status = 'completed') as last_visit,
               min(a.appt_date) filter (where a.status = 'booked'
                                          and a.appt_date >= current_date) as next_visit
        from appointment a
        join patient p on p.patient_id = a.patient_id
        where a.doctor_id = %s
          and a.status <> 'cancelled'
        group by p.patient_id, p.full_name, p.birth_date, p.gender, p.phone
        order by p.full_name
    """, (doctor_id,))


def doctor_has_patient(doctor_id, patient_id):
    rows = query("""
        select 1
        from appointment
        where doctor_id = %s and patient_id = %s and status <> 'cancelled'
        limit 1
    """, (doctor_id, patient_id))
    return len(rows) == 1


# ---------- reception ----------

def recent_patients(limit=15):
    return query("""
        select patient_id, full_name, birth_date, gender, phone, email
        from patient
        order by patient_id desc
        limit %s
    """, (limit,))


def register_patient(staff_id, full_name, birth_date, gender, phone, email, password_hash):
    rows = query("""
        insert into patient (registered_by, full_name, birth_date, gender, phone, email, password_hash)
        values (%s, %s, %s, %s, %s, %s, %s)
        returning patient_id, full_name, birth_date, gender, phone, email, password_hash
    """, (staff_id, full_name, birth_date, gender, phone, email, password_hash))
    return rows[0]


def update_patient(patient_id, full_name, birth_date, gender, phone, email, password_hash):
    rows = query("""
        update patient
        set full_name = %s, birth_date = %s, gender = %s, phone = %s, email = %s,
            password_hash = coalesce(%s, password_hash)
        where patient_id = %s
        returning patient_id, full_name, birth_date, gender, phone, email, password_hash
    """, (full_name, birth_date, gender, phone, email, password_hash, patient_id))
    return rows[0] if rows else None


# ---------- admin ----------

def update_stock(medicine_id, stock_qty):
    # no python check for negative numbers on purpose: the check constraint
    # stock_qty >= 0 in the database rejects them (R4).
    rows = query("""
        update medicine
        set stock_qty = %s
        where medicine_id = %s
        returning stock_qty
    """, (stock_qty, medicine_id))
    return rows[0]["stock_qty"] if rows else None


def add_medicine(name, form, stock_qty, unit_price):
    rows = query("""
        insert into medicine (name, form, stock_qty, unit_price)
        values (%s, %s, %s, %s)
        returning medicine_id, name, form, stock_qty, unit_price
    """, (name, form, stock_qty, unit_price))
    return rows[0]


if __name__ == "__main__":
    print("Q1", free_slots(1, "2026-12-05"))
    print("Q3", patient_history(5))
    print("Q5", low_stock())

def admin_kpis():
    return query("""
        select (select count(*) from patient) as patients,
               (select count(*) from appointment
                 where appt_date = current_date and status <> 'cancelled') as appointments_today,
               (select count(*) from appointment
                 where appt_date = current_date - 1 and status <> 'cancelled') as appointments_yesterday,
               (select count(*) from attendance where work_date = current_date) as checked_in,
               (select count(*) from staff where is_active) as active_staff,
               (select count(*) from emergency_case where status = 'waiting') as emergency_waiting
    """)[0]


def appointments_per_day(days=14):
    # generate_series keeps days without visits as zero bars.
    return query("""
        select current_date - g.i as day, count(a.appointment_id) as visits
        from generate_series(0, %s - 1) as g(i)
        left join appointment a
               on a.appt_date = current_date - g.i
              and a.status <> 'cancelled'
        group by g.i
        order by day
    """, (days,))


def appointments_today(limit=8):
    return query("""
        select a.appt_time, a.status, p.full_name as patient,
               d.full_name as doctor, dep.name as department
        from appointment a
        join patient p      on p.patient_id = a.patient_id
        join doctor d       on d.doctor_id = a.doctor_id
        join department dep on dep.department_id = d.department_id
        where a.appt_date = current_date and a.status <> 'cancelled'
        order by a.status = 'completed', a.appt_time
        limit %s
    """, (limit,))


def emergency_waiting_by_severity():
    return query("""
        select s.severity, count(c.case_id) as waiting
        from generate_series(1, 5) as s(severity)
        left join emergency_case c
               on c.severity = s.severity
              and c.status = 'waiting'
        group by s.severity
        order by s.severity
    """)
