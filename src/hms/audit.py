from flask import session

from hms.db import query


def audit(action, entity=None, entity_id=None, details=None):
    # own connection, run after the main write has committed.
    actor_name = session.get("name")
    query(
        "insert into audit_log (actor_role, actor_id, actor_name, action, entity, entity_id, details) "
        "values (%s, %s, %s, %s, %s, %s, %s)",
        (session.get("role"), session.get("user_id"), actor_name and actor_name[:100],
         action, entity, entity_id, details and details[:300]),
    )


def recent_audit(action=None, limit=200):
    return query("""
        select audit_id, at, actor_role, actor_id, actor_name, action, entity, entity_id, details
        from audit_log
        where %(action)s::text is null or action = %(action)s
        order by at desc, audit_id desc
        limit %(limit)s
    """, {"action": action, "limit": limit})


def audit_actions():
    return [row["action"] for row in query("select distinct action from audit_log order by action")]
