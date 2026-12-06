from datetime import date

import psycopg
from flask import Blueprint, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from hms import indexes
from hms.access import require_role
from hms.forms import PATIENT_FIELDS, read_patient_form, validate_patient
from hms.queries import recent_patients, register_patient

bp = Blueprint("reception", __name__, url_prefix="/reception")


@bp.route("/")
def home():
    require_role("receptionist")
    text = request.args.get("q", "").strip()
    patients = indexes.search_patients(text, limit=20) if text else recent_patients()
    return render_template("reception_home.html", patients=patients, q=text)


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
