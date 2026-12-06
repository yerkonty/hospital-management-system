from flask import Blueprint, flash, redirect, render_template, url_for

from hms.access import require_role
from hms.queries import cancel_visit, group_visits, patient_history, upcoming_visits

bp = Blueprint("patient", __name__, url_prefix="/patient")


@bp.route("/")
def home():
    patient_id = require_role("patient")
    upcoming = upcoming_visits(patient_id)
    visits = group_visits(patient_history(patient_id))
    last_visit = visits[0] if visits else None
    return render_template("patient_home.html", upcoming=upcoming, last_visit=last_visit)


@bp.route("/history")
def history():
    patient_id = require_role("patient")
    visits = group_visits(patient_history(patient_id))
    return render_template("history.html", visits=visits)


@bp.route("/appointments/<int:appointment_id>/cancel", methods=["POST"])
def cancel(appointment_id):
    patient_id = require_role("patient")
    if cancel_visit(appointment_id, patient_id):
        flash("Visit cancelled", "success")
    else:
        flash("This visit cannot be cancelled")
    return redirect(url_for("patient.home"))
