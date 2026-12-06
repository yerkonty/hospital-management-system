from datetime import date

import psycopg
from flask import Blueprint, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from hms import indexes
from hms.access import require_role
from hms.queries import recent_patients, register_patient

bp = Blueprint("reception", __name__, url_prefix="/reception")


@bp.route("/")
def home():
    require_role("receptionist")
    text = request.args.get("q", "").strip()
    patients = indexes.search_patients(text, limit=20) if text else recent_patients()
    return render_template("reception_home.html", patients=patients, q=text)


def validate(form):
    errors = {}
    if len(form["full_name"].split()) < 2:
        errors["full_name"] = "Enter first and last name"
    try:
        if date.fromisoformat(form["birth_date"]) > date.today():
            errors["birth_date"] = "Date of birth cannot be in the future"
    except ValueError:
        errors["birth_date"] = "Enter a valid date"
    if form["gender"] not in ("M", "F"):
        errors["gender"] = "Choose a gender"
    if len(form["phone"]) < 7:
        errors["phone"] = "Enter a phone number"
    if "@" not in form["email"]:
        errors["email"] = "Enter a valid email"
    elif indexes.users.contains(form["email"]):
        # O(1) lookup in the users hash table instead of a database query
        errors["email"] = "This email is already registered"
    if len(form["password"]) < 6:
        errors["password"] = "At least 6 characters"
    return errors


@bp.route("/patients/new", methods=["GET", "POST"])
def new_patient():
    staff_id = require_role("receptionist")
    form = {"full_name": "", "birth_date": "", "gender": "", "phone": "", "email": "", "password": ""}
    errors = {}

    if request.method == "POST":
        for key in form:
            form[key] = request.form.get(key, "").strip()
        form["email"] = form["email"].lower()
        errors = validate(form)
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
