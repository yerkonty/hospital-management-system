from datetime import date

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from hms import indexes
from hms.access import require_role
from hms.audit import audit
from hms.forms import PATIENT_FIELDS, read_patient_form, save_patient_edit, validate_patient
from hms.notifications import notify
from hms.queries import admin_kpis, recent_patients, register_patient

bp = Blueprint("reception", __name__, url_prefix="/reception")


@bp.route("/")
def home():
    require_role("receptionist")
    text = request.args.get("q", "").strip()
    patients = indexes.search_patients(text, limit=20) if text else recent_patients()
    return render_template("reception_home.html", patients=patients, q=text, kpis=admin_kpis(), today=date.today())


@bp.route("/patients/new", methods=["GET", "POST"])
def new_patient():
    staff_id = require_role("receptionist")
    form = {key: "" for key in PATIENT_FIELDS}
    errors = {}

    if request.method == "POST":
        form = read_patient_form(request.form)
        errors = validate_patient(form)
        if not errors:
            try:
                row = register_patient(staff_id, form["full_name"], form["birth_date"], form["gender"],
                                       form["phone"], form["email"],
                                       generate_password_hash(form["password"]))
            except psycopg.errors.UniqueViolation:
                errors["email"] = "This email is already registered"
            else:
                indexes.add_patient(row)
                flash(f"{row['full_name']} is registered and can sign in with {row['email']}", "success")
                return redirect(url_for("reception.home", q=row["full_name"]))

    return render_template("new_patient.html", form=form, errors=errors, today=date.today().isoformat())


@bp.route("/patients/<int:patient_id>/edit", methods=["GET", "POST"])
def edit_patient(patient_id):
    require_role("receptionist")
    current = indexes.patients.get(patient_id)
    if current is None:
        abort(404)
    form = {**current, "birth_date": current["birth_date"].isoformat(), "password": ""}
    errors = {}

    if request.method == "POST":
        form = read_patient_form(request.form)
        row, errors = save_patient_edit(patient_id, form)
        if row:
            audit("patient_updated", "patient", patient_id)
            notify("patient", patient_id, "account", "Reception updated your personal details",
                   url_for("patient.profile"))
            flash(f"{row['full_name']} is updated", "success")
            return redirect(url_for("reception.home", q=row["full_name"]))

    return render_template("edit_patient.html", form=form, errors=errors,
                           today=date.today().isoformat(), title="Edit patient",
                           cancel_url=url_for("reception.home"))
