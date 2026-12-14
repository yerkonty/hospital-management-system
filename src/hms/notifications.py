from hms.db import query

RECIPIENT_COLUMN = {"patient": "patient_id", "doctor": "doctor_id"}


def _column(role):
    # the column name comes from this fixed mapping, never from user input.
    return RECIPIENT_COLUMN.get(role, "staff_id")


def notify(role, user_id, kind, message, link=None):
    query(f"insert into notification ({_column(role)}, kind, message, link) "
          "values (%s, %s, %s, %s)", (user_id, kind, message[:300], link))


def notify_staff_role(role, kind, message, link=None):
    query("insert into notification (staff_id, kind, message, link) "
          "select staff_id, %s, %s, %s from staff where role = %s and is_active",
          (kind, message[:300], link, role))


def unread_count(role, user_id):
    return query(f"select count(*) as n from notification where {_column(role)} = %s and read_at is null",
                 (user_id,))[0]["n"]


def recent(role, user_id, limit=50):
    return query(f"""
        select notification_id, kind, message, link, created_at, read_at
        from notification
        where {_column(role)} = %s
        order by created_at desc, notification_id desc
        limit %s
    """, (user_id, limit))


def open_one(role, user_id, notification_id):
    # R6: the update only matches a notification that belongs to this user.
    rows = query(f"""
        update notification set read_at = coalesce(read_at, now())
        where notification_id = %s and {_column(role)} = %s
        returning link
    """, (notification_id, user_id))
    return rows[0]["link"] if rows else None


def mark_all_read(role, user_id):
    query(f"update notification set read_at = now() where {_column(role)} = %s and read_at is null",
          (user_id,))
