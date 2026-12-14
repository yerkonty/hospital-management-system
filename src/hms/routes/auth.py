from datetime import date

import psycopg
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from hms import indexes, ratelimit
from hms.forms import PATIENT_FIELDS, read_patient_form, validate_patient
from hms.audit import audit
from hms.queries import register_patient
from hms.queries_hospital import department_overview, public_counts

bp = Blueprint("auth", __name__)

HOME = {
    "patient": "patient.home",
    "doctor": "doctor.home",
    "receptionist": "reception.home",
    "admin": "admin.home",
    "nurse": "emergency.board",
    "pharmacist": "pharmacy.medicines",
}


def start_session(user_id, role, name, email):
    session.clear()
    session["user_id"] = user_id
    session["role"] = role
    session["name"] = name
    session["email"] = email.lower()


@bp.route("/")
def index():
    if "user_id" not in session:
        return render_template("landing.html", counts=public_counts(), departments=department_overview())
    return redirect(url_for(HOME[session["role"]]))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        wait = ratelimit.seconds_left(email)
        if wait:
            audit("sign_in_blocked", details=email)
            flash(f"Too many failed attempts. Try again in {wait} seconds")
            return render_template("login.html"), 429
        user = indexes.users.get(email)
        if (user is None or user.get("is_active", True) is False
                or not check_password_hash(user["password_hash"], password)):
            ratelimit.record_failure(email)
            audit("sign_in_failed", details=email)
            flash("Invalid email or password")
            return render_template("login.html")
        ratelimit.reset(email)
        start_session(user["id"], user["role"], user["full_name"], user["email"])
        audit("sign_in")
        return redirect(url_for("auth.index"))
    return render_template("login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    # only patients create their own accounts; doctors and staff are added by the hospital.
    form = {key: "" for key in PATIENT_FIELDS}
    errors = {}

    if request.method == "POST":
        form = read_patient_form(request.form)
        errors = validate_patient(form)
        if form["password"] != request.form.get("password_confirm", ""):
            errors["password_confirm"] = "Passwords do not match"
        if not errors:
            try:
                row = register_patient(None, form["full_name"], form["birth_date"], form["gender"],
                                       form["phone"], form["email"],
                                       generate_password_hash(form["password"]))
            except psycopg.errors.UniqueViolation:
                errors["email"] = "This email is already registered"
            else:
                indexes.add_patient(row)
                start_session(row["patient_id"], "patient", row["full_name"], row["email"])
                flash("Your account is ready. You can book your first visit now.", "success")
                return redirect(url_for("patient.home"))

    return render_template("register.html", form=form, errors=errors, today=date.today().isoformat())


@bp.route("/logout")
def logout():
    if "user_id" in session:
        audit("sign_out")
    session.clear()
    return redirect(url_for("auth.login"))
