from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from hms import indexes
from hms.access import require_role
from hms.audit import audit
from hms.forms import read_patient_form, save_patient_edit
from hms.notifications import notify
from hms.queries import cancel_visit, group_visits, patient_history, upcoming_visits

bp = Blueprint("patient", __name__, url_prefix="/patient")


@bp.route("/")
def home():
    patient_id = require_role("patient")
    upcoming = upcoming_visits(patient_id)
    visits = group_visits(patient_history(patient_id))
    last_visit = visits[0] if visits else None
    prescriptions = sum(len(visit["medicines"]) for visit in visits)
    return render_template("patient_home.html", upcoming=upcoming, last_visit=last_visit, today=date.today(),
                           completed=len(visits), prescriptions=prescriptions)


@bp.route("/history")
def history():
    patient_id = require_role("patient")
    visits = group_visits(patient_history(patient_id))
    return render_template("history.html", visits=visits)


@bp.route("/appointments/<int:appointment_id>/cancel", methods=["POST"])
def cancel(appointment_id):
    patient_id = require_role("patient")
    cancelled = cancel_visit(appointment_id, patient_id)
    if cancelled:
        notify("doctor", cancelled["doctor_id"], "cancelled",
               f"{session['name']} cancelled {cancelled['appt_date']:%d.%m} {cancelled['appt_time']:%H:%M}",
               url_for("doctor.home", day=cancelled["appt_date"].isoformat()))
        flash("Visit cancelled", "success")
    else:
        flash("This visit cannot be cancelled")
    return redirect(url_for("patient.home"))


@bp.route("/profile", methods=["GET", "POST"])
def profile():
    patient_id = require_role("patient")
    current = indexes.patients.get(patient_id)
    form = {**current, "birth_date": current["birth_date"].isoformat(), "password": ""}
    errors = {}

    if request.method == "POST":
        form = read_patient_form(request.form)
        row, errors = save_patient_edit(patient_id, form)
        if row:
            session["name"] = row["full_name"]
            session["email"] = row["email"]
            audit("patient_updated", "patient", patient_id)
            flash("Your details are saved", "success")
            return redirect(url_for("patient.profile"))

    return render_template("edit_patient.html", form=form, errors=errors,
                           today=date.today().isoformat(), title="My profile",
                           cancel_url=url_for("patient.home"))
