from flask import Blueprint, redirect, render_template, session, url_for

from hms.access import ALL_ROLES, require_role
from hms.notifications import mark_all_read, open_one, recent

bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@bp.route("/")
def index():
    user_id = require_role(*ALL_ROLES)
    return render_template("notifications.html", rows=recent(session["role"], user_id))


@bp.route("/<int:notification_id>/open", methods=["POST"])
def open(notification_id):
    user_id = require_role(*ALL_ROLES)
    link = open_one(session["role"], user_id, notification_id)
    if link and link.startswith("/") and not link.startswith("//"):
        return redirect(link)
    return redirect(url_for("notifications.index"))


@bp.route("/read-all", methods=["POST"])
def read_all():
    user_id = require_role(*ALL_ROLES)
    mark_all_read(session["role"], user_id)
    return redirect(url_for("notifications.index"))
