from hms.db import query


def bed_board():
    return query("""
        select r.room_id, r.room_no, dep.name as department, b.bed_id, b.bed_no,
               a.admission_id, a.patient_id, p.full_name as patient, a.admitted_at,
               d.full_name as doctor
        from room r
        join department dep on dep.department_id = r.department_id
        join bed b on b.room_id = r.room_id
        left join admission a on a.bed_id = b.bed_id and a.discharged_at is null
        left join patient p on p.patient_id = a.patient_id
        left join doctor d on d.doctor_id = a.doctor_id
        order by r.room_no, b.bed_no
    """)


def bed_row(bed_id):
    rows = query("""
        select b.bed_id, b.bed_no, r.room_id, r.room_no, dep.department_id, dep.name as department
        from bed b
        join room r on r.room_id = b.room_id
        join department dep on dep.department_id = r.department_id
        where b.bed_id = %s
    """, (bed_id,))
    return rows[0] if rows else None


def department_doctors(department_id):
    return query("select doctor_id, full_name from doctor where department_id = %s order by full_name",
                 (department_id,))


def admit(patient_id, bed_id, doctor_id, staff_id, reason):
    return query("""
        insert into admission (patient_id, bed_id, doctor_id, admitted_by, reason)
        values (%s, %s, %s, %s, %s)
        returning admission_id
    """, (patient_id, bed_id, doctor_id, staff_id, reason))[0]["admission_id"]


def discharge(admission_id):
    rows = query("""
        with done as (
            update admission set discharged_at = now()
            where admission_id = %s and discharged_at is null
            returning admission_id, patient_id, bed_id
        )
        select done.admission_id, done.patient_id, r.room_no, b.bed_no
        from done
        join bed b on b.bed_id = done.bed_id
        join room r on r.room_id = b.room_id
    """, (admission_id,))
    return rows[0] if rows else None


def recent_discharges(limit=10):
    return query("""
        select a.admission_id, p.full_name as patient, r.room_no, b.bed_no,
               a.admitted_at, a.discharged_at
        from admission a
        join patient p on p.patient_id = a.patient_id
        join bed b on b.bed_id = a.bed_id
        join room r on r.room_id = b.room_id
        where a.discharged_at is not null
        order by a.discharged_at desc
        limit %s
    """, (limit,))


def occupancy():
    return query("""
        select (select count(*) from bed) as total,
               (select count(*) from admission where discharged_at is null) as occupied
    """)[0]
