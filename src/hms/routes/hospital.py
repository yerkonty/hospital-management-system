from datetime import date, time, timedelta

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from hms import indexes, queries_hospital as hospital
from hms.access import require_role
from hms.audit import audit
from hms.queries import doctor_schedule

bp = Blueprint("hospital", __name__, url_prefix="/admin")

ROOM_TYPES = ["consultation", "procedure", "ward"]
DOCTOR_FIELDS = ["full_name", "specialization", "email", "department_id", "room_id",
                 "work_start", "work_end", "password"]


def read_time(text):
    try:
        return time.fromisoformat(text)
    except ValueError:
        return None


def read_int(text):
    return int(text) if text.isdigit() else None


def read_doctor_form(values):
    form = {key: values.get(key, "").strip() for key in DOCTOR_FIELDS}
    form["email"] = form["email"].lower()
    return form


def validate_doctor(form, creating):
    errors = {}
    if len(form["full_name"].split()) < 2:
        errors["full_name"] = "Enter first and last name"
    if not form["specialization"]:
        errors["specialization"] = "Enter a specialization"
    if read_int(form["department_id"]) is None:
        errors["department_id"] = "Choose a department"
    start, end = read_time(form["work_start"]), read_time(form["work_end"])
    if start is None:
        errors["work_start"] = "Enter a start time"
    if end is None:
        errors["work_end"] = "Enter an end time"
    if start and end and end <= start:
        errors["work_end"] = "End must be after start"
    if creating:
        if "@" not in form["email"]:
            errors["email"] = "Enter a valid email"
        elif indexes.users.contains(form["email"]):
            errors["email"] = "This email is already registered"
        if len(form["password"]) < 6:
            errors["password"] = "At least 6 characters"
    return errors


def doctor_page(form, errors, title, doctor_id=None, editing=False):
    return render_template("doctor_form.html", form=form, errors=errors, title=title,
                           editing=editing, departments=hospital.all_departments(),
                           rooms=hospital.free_consultation_rooms(None, doctor_id))


@bp.route("/doctors")
def doctors():
    require_role("admin")
    return render_template("doctors.html", doctors=hospital.all_doctors())


@bp.route("/doctors/new", methods=["GET", "POST"])
def new_doctor():
    require_role("admin")
    form = {key: "" for key in DOCTOR_FIELDS}
    form.update(work_start="09:00", work_end="17:00")
    errors = {}

    if request.method == "POST":
        form = read_doctor_form(request.form)
        errors = validate_doctor(form, creating=True)
        if not errors:
            try:
                row = hospital.add_doctor(int(form["department_id"]), read_int(form["room_id"]),
                                          form["full_name"], form["specialization"], form["email"],
                                          form["work_start"], form["work_end"],
                                          generate_password_hash(form["password"]))
            except psycopg.errors.ForeignKeyViolation:
                errors["room_id"] = "This room is not in the chosen department"
            except psycopg.errors.UniqueViolation as error:
                if error.diag.constraint_name == "uq_doctor_room":
                    errors["room_id"] = "Another doctor already uses this room"
                else:
                    errors["email"] = "This email is already registered"
            except psycopg.errors.CheckViolation:
                errors["work_end"] = "End must be after start"
            else:
                indexes.add_user(row)
                audit("doctor_created", "doctor", row["id"], row["email"])
                flash(f"{row['full_name']} is added and can sign in with {row['email']}", "success")
                return redirect(url_for("hospital.doctors"))

    return doctor_page(form, errors, "Add doctor")


@bp.route("/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
def edit_doctor(doctor_id):
    require_role("admin")
    current = hospital.doctor_row(doctor_id)
    if current is None:
        abort(404)
    form = {**{key: str(current[key] or "") for key in
               ("full_name", "specialization", "email", "department_id", "room_id")},
            "work_start": current["work_start"].strftime("%H:%M"),
            "work_end": current["work_end"].strftime("%H:%M"), "password": ""}
    errors = {}

    if request.method == "POST":
        form = read_doctor_form(request.form)
        form["email"] = current["email"]
        errors = validate_doctor(form, creating=False)
        department_id = read_int(form["department_id"])
        room_id = read_int(form["room_id"])
        if not errors and department_id != current["department_id"] and room_id == current["room_id"]:
            # the old room belongs to the old department, so it is released
            room_id = None
            form["room_id"] = ""
            flash("Department changed, so the room was cleared. Pick a room of the new department.")
        if not errors and hospital.visits_outside_hours(doctor_id, form["work_start"], form["work_end"]):
            errors["work_start"] = "Booked visits fall outside these hours. Move or cancel them first."
        if not errors:
            try:
                row = hospital.update_doctor(doctor_id, department_id, room_id, form["full_name"],
                                             form["specialization"], form["work_start"],
                                             form["work_end"])
            except psycopg.errors.ForeignKeyViolation:
                errors["room_id"] = "This room is not in the chosen department"
            except psycopg.errors.UniqueViolation:
                errors["room_id"] = "Another doctor already uses this room"
            except psycopg.errors.CheckViolation:
                errors["work_end"] = "End must be after start"
            else:
                login = indexes.users.get(row["email"].lower())
                if login:
                    login["full_name"] = row["full_name"]
                audit("doctor_updated", "doctor", doctor_id, form["full_name"])
                flash(f"{row['full_name']} is updated", "success")
                return redirect(url_for("hospital.doctors"))

    return doctor_page(form, errors, "Edit doctor", doctor_id, editing=True)


@bp.route("/doctors/<int:doctor_id>/schedule", endpoint="doctor_schedule")
def doctor_schedule_view(doctor_id):
    require_role("admin")
    doctor = hospital.doctor_row(doctor_id)
    if doctor is None:
        abort(404)
    try:
        day = date.fromisoformat(request.args.get("day", date.today().isoformat()))
    except ValueError:
        day = date.today()
    return render_template("doctor_schedule_admin.html", doctor=doctor, day=day,
                           today=date.today(), prev_day=day - timedelta(days=1),
                           next_day=day + timedelta(days=1),
                           visits=doctor_schedule(doctor_id, day))


@bp.route("/departments")
def departments():
    require_role("admin")
    return render_template("departments.html", departments=hospital.department_overview())


def read_department_form(values):
    name = values.get("name", "").strip()
    floor = values.get("floor", "").strip()
    phone = values.get("phone", "").strip()
    if not name:
        return None, "Enter a department name"
    if floor and not (floor.isdigit() and int(floor) < 100):
        return None, "Floor must be a number below 100"
    return (name, int(floor) if floor else None, phone or None), None


@bp.route("/departments/new", methods=["POST"])
def new_department():
    require_role("admin")
    fields, error = read_department_form(request.form)
    if error:
        flash(error)
        return redirect(url_for("hospital.departments"))
    try:
        row = hospital.add_department(*fields)
    except psycopg.errors.UniqueViolation:
        flash(f"{fields[0]} already exists")
        return redirect(url_for("hospital.departments"))
    audit("department_created", "department", row["department_id"], row["name"])
    flash(f"{row['name']} is added", "success")
    return redirect(url_for("hospital.department", department_id=row["department_id"]))


@bp.route("/departments/<int:department_id>", methods=["GET", "POST"])
def department(department_id):
    require_role("admin")
    current = hospital.department_row(department_id)
    if current is None:
        abort(404)

    if request.method == "POST":
        if request.form.get("action") == "add_room":
            room_no = request.form.get("room_no", "").strip().upper()
            room_type = request.form.get("room_type", "")
            if not room_no or len(room_no) > 10 or room_type not in ROOM_TYPES:
                flash("Enter a room number (up to 10 characters) and choose a type")
            else:
                try:
                    room = hospital.add_room(department_id, room_no, room_type)
                except psycopg.errors.UniqueViolation:
                    flash(f"Room {room_no} already exists")
                else:
                    audit("room_created", "room", room["room_id"], f"{room_no} {room_type}")
                    flash(f"Room {room_no} is added", "success")
        else:
            fields, error = read_department_form(request.form)
            if error:
                flash(error)
            else:
                try:
                    hospital.update_department(department_id, *fields)
                except psycopg.errors.UniqueViolation:
                    flash(f"{fields[0]} already exists")
                else:
                    audit("department_updated", "department", department_id, fields[0])
                    flash("Department is saved", "success")
        return redirect(url_for("hospital.department", department_id=department_id))

    return render_template("department.html", department=current,
                           rooms=hospital.rooms_of(department_id), room_types=ROOM_TYPES)


@bp.route("/rooms/<int:room_id>/delete", methods=["POST"])
def delete_room(room_id):
    require_role("admin")
    back = request.form.get("department_id", "")
    target = (url_for("hospital.department", department_id=int(back)) if back.isdigit()
              else url_for("hospital.departments"))
    try:
        deleted = hospital.delete_room(room_id)
    except psycopg.errors.ForeignKeyViolation:
        flash("Room is in use by a doctor or has beds, so it cannot be deleted")
    else:
        if deleted:
            audit("room_deleted", "room", room_id)
            flash("Room is deleted", "success")
    return redirect(target)
