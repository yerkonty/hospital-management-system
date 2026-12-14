from hms.db import query


def open_cases():
    return query("""
        select c.case_id, c.patient_name, c.patient_id, c.severity, c.complaint, c.status,
               c.arrived_at, d.full_name as doctor, c.doctor_id
        from emergency_case c
        left join doctor d on d.doctor_id = c.doctor_id
        where c.status <> 'closed'
    """)


def closed_today():
    return query("select count(*) as n from emergency_case "
                 "where status = 'closed' and closed_at >= current_date")[0]["n"]


def register_case(staff_id, patient_id, patient_name, severity, complaint):
    return query("""
        insert into emergency_case (patient_id, patient_name, severity, complaint, registered_by)
        values (%s, %s, %s, %s, %s)
        returning case_id
    """, (patient_id, patient_name, severity, complaint, staff_id))[0]["case_id"]


def assign_case(case_id, doctor_id):
    return bool(query("""
        update emergency_case set status = 'in_treatment', doctor_id = %s
        where case_id = %s and status = 'waiting'
        returning case_id
    """, (doctor_id, case_id)))


def close_case(case_id, doctor_id=None):
    # R6: a doctor only closes a case assigned to them; a nurse passes no doctor_id.
    return bool(query("""
        update emergency_case set status = 'closed', closed_at = now()
        where case_id = %s and status = 'in_treatment'
          and (%s::int is null or doctor_id = %s::int)
        returning case_id
    """, (case_id, doctor_id, doctor_id)))


def doctors_for_assign():
    return query("""
        select doctor_id, full_name, specialization,
               (work_start <= localtime and localtime < work_end) as on_duty
        from doctor
        order by on_duty desc, full_name
    """)


def assigned_count(doctor_id):
    return query("select count(*) as n from emergency_case "
                 "where doctor_id = %s and status = 'in_treatment'", (doctor_id,))[0]["n"]
