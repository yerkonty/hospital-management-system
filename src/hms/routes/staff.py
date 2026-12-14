from datetime import date

import psycopg
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from hms import indexes, queries_staff as staff_db
from hms.access import STAFF_ROLES, require_role
from hms.audit import audit
from hms.notifications import notify

bp = Blueprint("staff", __name__, url_prefix="/staff")


@bp.route("/")
def index():
    require_role("admin")
    try:
        day = date.fromisoformat(request.args.get("day", date.today().isoformat()))
    except ValueError:
        day = date.today()
    return render_template("staff.html", staff=staff_db.all_staff(day), day=day,
                           today=date.today(), roles=STAFF_ROLES)


@bp.route("/new", methods=["POST"])
def new():
    require_role("admin")
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    role = request.form.get("role", "")
    phone = request.form.get("phone", "").strip() or None
    password = request.form.get("password", "")

    if len(full_name.split()) < 2:
        flash("Enter first and last name")
    elif "@" not in email:
        flash("Enter a valid email")
    elif indexes.users.contains(email):
        flash("This email is already registered")
    elif role not in STAFF_ROLES:
        flash("Choose a role")
    elif len(password) < 6:
        flash("Password needs at least 6 characters")
    else:
        try:
            row = staff_db.add_staff(full_name, email, role, phone, generate_password_hash(password))
        except psycopg.errors.UniqueViolation:
            flash("This email is already registered")
        else:
            indexes.add_user(row)
            audit("staff_created", "staff", row["id"], f"{email} {role}")
            flash(f"{full_name} is added and can sign in with {email}", "success")
    return redirect(url_for("staff.index"))


@bp.route("/<int:staff_id>/role", methods=["POST"])
def set_role(staff_id):
    require_role("admin")
    role = request.form.get("role", "")
    if staff_id == session["user_id"]:
        flash("You cannot change your own role")
    elif role not in STAFF_ROLES:
        flash("Choose a role")
    else:
        current = staff_db.staff_row(staff_id)
        row = staff_db.set_role(staff_id, role) if current else None
        if row is None:
            flash("Staff member not found")
        elif current["role"] != role:
            login = indexes.users.get(row["email"].lower())
            if login:
                login["role"] = role
            audit("role_changed", "staff", staff_id, f"{current['role']} -> {role}")
            notify(role, staff_id, "account", f"Your role is now {role.capitalize()}")
            flash(f"{row['full_name']} is now {role}", "success")
    return redirect(url_for("staff.index"))


@bp.route("/<int:staff_id>/active", methods=["POST"])
def set_active(staff_id):
    require_role("admin")
    active = request.form.get("active") == "1"
    if staff_id == session["user_id"]:
        flash("You cannot deactivate yourself")
    else:
        row = staff_db.set_active(staff_id, active)
        if row is None:
            flash("Staff member not found")
        else:
            login = indexes.users.get(row["email"].lower())
            if login:
                login["is_active"] = active
            audit("staff_activated" if active else "staff_deactivated", "staff", staff_id,
                  row["email"])
            flash(f"{row['full_name']} is {'active' if active else 'deactivated'}", "success")
    return redirect(url_for("staff.index"))


@bp.route("/attendance")
def my_attendance():
    staff_id = require_role("admin", "receptionist", "nurse", "pharmacist")
    rows = staff_db.my_attendance(staff_id)
    today = rows[0] if rows and rows[0]["work_date"] == date.today() else None
    return render_template("attendance.html", rows=rows, today=today)


@bp.route("/attendance/check-in", methods=["POST"])
def check_in():
    staff_id = require_role("admin", "receptionist", "nurse", "pharmacist")
    try:
        staff_db.check_in(staff_id)
    except psycopg.errors.UniqueViolation:
        flash("You already checked in today")
    else:
        audit("check_in", "staff", staff_id)
        flash("You are checked in", "success")
    return redirect(url_for("staff.my_attendance"))


@bp.route("/attendance/check-out", methods=["POST"])
def check_out():
    staff_id = require_role("admin", "receptionist", "nurse", "pharmacist")
    if staff_db.check_out(staff_id):
        audit("check_out", "staff", staff_id)
        flash("You are checked out", "success")
    else:
        flash("Nothing to check out: you are not checked in, or already checked out")
    return redirect(url_for("staff.my_attendance"))
