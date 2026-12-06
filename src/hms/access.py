from flask import abort, session


def require_role(*roles):
    """R6: return the signed-in user's id, or stop the request.

    The id always comes from the signed session cookie, never from the URL,
    so a user cannot open someone else's data by changing a number.
    """
    if "user_id" not in session:
        abort(401)
    if session["role"] not in roles:
        abort(403)
    return session["user_id"]
