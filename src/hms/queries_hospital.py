from hms.db import query


def all_doctors():
    return query("""
        select d.doctor_id, d.full_name, d.specialization, d.email, d.work_start, d.work_end,
               dep.name as department, r.room_no,
               (select count(*) from appointment a
                where a.doctor_id = d.doctor_id and a.appt_date = current_date
                  and a.status <> 'cancelled') as visits_today
        from doctor d
        join department dep on dep.department_id = d.department_id
        left join room r on r.room_id = d.room_id
        order by dep.name, d.full_name
    """)


def doctor_row(doctor_id):
    rows = query("""
        select doctor_id, department_id, room_id, full_name, specialization, email,
               work_start, work_end
        from doctor
        where doctor_id = %s
    """, (doctor_id,))
    return rows[0] if rows else None


def add_doctor(department_id, room_id, full_name, specialization, email, work_start, work_end,
               password_hash):
    return query("""
        insert into doctor (department_id, room_id, full_name, specialization, email,
                            work_start, work_end, password_hash)
        values (%s, %s, %s, %s, %s, %s, %s, %s)
        returning doctor_id as id, full_name, email, password_hash, 'doctor' as role
    """, (department_id, room_id, full_name, specialization, email, work_start, work_end,
          password_hash))[0]


def update_doctor(doctor_id, department_id, room_id, full_name, specialization, work_start,
                  work_end):
    return query("""
        update doctor
        set department_id = %s, room_id = %s, full_name = %s, specialization = %s,
            work_start = %s, work_end = %s
        where doctor_id = %s
        returning doctor_id, full_name, email
    """, (department_id, room_id, full_name, specialization, work_start, work_end,
          doctor_id))[0]


def visits_outside_hours(doctor_id, work_start, work_end):
    # R2 only fires when an appointment is written, so a changed shift must
    # not leave booked visits outside it.
    return query("""
        select count(*) as n
        from appointment
        where doctor_id = %s and status = 'booked' and appt_date >= current_date
          and (appt_time < %s or appt_time >= %s)
    """, (doctor_id, work_start, work_end))[0]["n"]


def free_consultation_rooms(department_id=None, doctor_id=None):
    return query("""
        select r.room_id, r.room_no, r.department_id, dep.name as department
        from room r
        join department dep on dep.department_id = r.department_id
        where r.room_type = 'consultation'
          and (%(dep)s::int is null or r.department_id = %(dep)s)
          and (not exists (select 1 from doctor d where d.room_id = r.room_id)
               or exists (select 1 from doctor d
                          where d.room_id = r.room_id and d.doctor_id = %(doc)s))
        order by dep.name, r.room_no
    """, {"dep": department_id, "doc": doctor_id})


def all_departments():
    return query("select department_id, name from department order by name")


def department_row(department_id):
    rows = query("select department_id, name, floor, phone from department "
                 "where department_id = %s", (department_id,))
    return rows[0] if rows else None


def department_overview():
    return query("""
        select dep.department_id, dep.name, dep.floor, dep.phone,
               (select count(*) from doctor d where d.department_id = dep.department_id) as doctors,
               (select count(*) from room r where r.department_id = dep.department_id) as rooms,
               (select count(*) from room r where r.department_id = dep.department_id
                  and r.room_type = 'ward') as wards
        from department dep
        order by dep.name
    """)


def add_department(name, floor, phone):
    return query("""
        insert into department (name, floor, phone) values (%s, %s, %s)
        returning department_id, name, floor, phone
    """, (name, floor, phone))[0]


def update_department(department_id, name, floor, phone):
    rows = query("""
        update department set name = %s, floor = %s, phone = %s
        where department_id = %s
        returning department_id, name, floor, phone
    """, (name, floor, phone, department_id))
    return rows[0] if rows else None


def rooms_of(department_id):
    return query("""
        select r.room_id, r.room_no, r.room_type, d.full_name as doctor,
               (select count(*) from bed b where b.room_id = r.room_id) as beds
        from room r
        left join doctor d on d.room_id = r.room_id
        where r.department_id = %s
        order by r.room_no
    """, (department_id,))


def add_room(department_id, room_no, room_type):
    return query("""
        insert into room (department_id, room_no, room_type) values (%s, %s, %s)
        returning room_id, room_no
    """, (department_id, room_no, room_type))[0]


def delete_room(room_id):
    return bool(query("delete from room where room_id = %s returning room_id", (room_id,)))


def public_counts():
    return query("""
        select (select count(*) from doctor)     as doctors,
               (select count(*) from department) as departments,
               (select count(*) from bed)        as beds,
               (select count(*) from patient)    as patients
    """)[0]
