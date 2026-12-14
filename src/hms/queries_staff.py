from hms.db import query


def all_staff(day):
    return query("""
        select s.staff_id, s.full_name, s.email, s.role, s.phone, s.hired_on, s.is_active,
               a.check_in, a.check_out
        from staff s
        left join attendance a on a.staff_id = s.staff_id and a.work_date = %s
        order by s.is_active desc, s.role, s.full_name
    """, (day,))


def add_staff(full_name, email, role, phone, password_hash):
    return query("""
        insert into staff (full_name, email, role, phone, password_hash)
        values (%s, %s, %s, %s, %s)
        returning staff_id as id, full_name, email, password_hash, role, is_active
    """, (full_name, email, role, phone, password_hash))[0]


def staff_row(staff_id):
    rows = query("select staff_id, full_name, email, role, is_active from staff "
                 "where staff_id = %s", (staff_id,))
    return rows[0] if rows else None


def set_role(staff_id, role):
    rows = query("update staff set role = %s where staff_id = %s "
                 "returning staff_id, full_name, email, role, is_active", (role, staff_id))
    return rows[0] if rows else None


def set_active(staff_id, is_active):
    rows = query("update staff set is_active = %s where staff_id = %s "
                 "returning staff_id, full_name, email, role, is_active", (is_active, staff_id))
    return rows[0] if rows else None


def my_attendance(staff_id, days=14):
    return query("""
        select work_date, check_in, check_out
        from attendance
        where staff_id = %s and work_date > current_date - %s
        order by work_date desc
    """, (staff_id, days))


def check_in(staff_id):
    # R17: the unique (staff_id, work_date) makes a second check-in a UniqueViolation.
    return query("insert into attendance (staff_id) values (%s) returning attendance_id",
                 (staff_id,))[0]


def check_out(staff_id):
    return bool(query("""
        update attendance set check_out = now()
        where staff_id = %s and work_date = current_date and check_out is null
        returning attendance_id
    """, (staff_id,)))
