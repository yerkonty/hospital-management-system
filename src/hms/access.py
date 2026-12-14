from flask import abort, session

from hms import indexes

STAFF_ROLES = ("admin", "receptionist", "nurse", "pharmacist")
ALL_ROLES = ("patient", "doctor") + STAFF_ROLES


def require_role(*roles):
    """R6: return the signed-in user's id, or stop the request.

    The id always comes from the signed session cookie, never from the URL,
    so a user cannot open someone else's data by changing a number.
    The cookie is also checked against the users hash table (one O(1) lookup),
    so a deactivated account or a changed role takes effect on the next click.
    """
    if "user_id" not in session:
        abort(401)
    user = indexes.users.get(session.get("email"))
    if user is None or user.get("is_active", True) is False or user["role"] != session["role"]:
        session.clear()
        abort(401)
    if session["role"] not in roles:
        abort(403)
    return session["user_id"]
