import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from hms import indexes, queries_beds as beds
from hms.access import require_role
from hms.audit import audit
from hms.notifications import notify

bp = Blueprint("beds", __name__, url_prefix="/beds")


def group_wards(rows):
    # rows arrive ordered by room_no, bed_no, so one pass groups the beds of a ward.
    wards = []
    for row in rows:
        if not wards or wards[-1]["room_id"] != row["room_id"]:
            wards.append({"room_id": row["room_id"], "room_no": row["room_no"],
                          "department": row["department"], "beds": [], "occupied": 0})
        wards[-1]["beds"].append(row)
        if row["admission_id"]:
            wards[-1]["occupied"] += 1
    return wards


@bp.route("/")
def board():
    require_role("nurse", "admin")
    wards = group_wards(beds.bed_board())
    return render_template("beds.html", wards=wards, stats=beds.occupancy(),
                           discharges=beds.recent_discharges())


@bp.route("/<int:bed_id>/admit")
def admit_form(bed_id):
    require_role("nurse")
    bed = beds.bed_row(bed_id)
    if bed is None:
        abort(404)
    text = request.args.get("q", "").strip()
    matches = indexes.search_patients(text, limit=10) if text else []
    return render_template("admit.html", bed=bed, q=text, matches=matches,
                           doctors=beds.department_doctors(bed["department_id"]))


@bp.route("/<int:bed_id>/admit", methods=["POST"])
def admit(bed_id):
    staff_id = require_role("nurse")
    bed = beds.bed_row(bed_id)
    if bed is None:
        abort(404)
    patient_id = request.form.get("patient_id", "")
    patient = indexes.patients.get(int(patient_id)) if patient_id.isdigit() else None
    reason = request.form.get("reason", "").strip()
    doctor_id = request.form.get("doctor_id", "")
    allowed = {str(d["doctor_id"]) for d in beds.department_doctors(bed["department_id"])}
    if patient is None:
        flash("Choose a patient")
    elif not reason:
        flash("Enter the reason for admission")
    elif doctor_id and doctor_id not in allowed:
        flash("Choose a doctor of this ward's department")
    else:
        place = f"{bed['room_no']} bed {bed['bed_no']}"
        try:
            admission_id = beds.admit(patient["patient_id"], bed_id,
                                      int(doctor_id) if doctor_id else None, staff_id, reason[:200])
        except psycopg.errors.UniqueViolation as error:
            if error.diag.constraint_name == "uq_bed_occupied":
                flash("This bed was just taken. Choose another bed")
            elif error.diag.constraint_name == "uq_patient_admitted":
                flash(f"{patient['full_name']} is already admitted")
            else:
                raise
        else:
            audit("admitted", "admission", admission_id, place)
            notify("patient", patient["patient_id"], "admission", f"You were admitted to {place}",
                   url_for("patient.home"))
            if doctor_id:
                notify("doctor", int(doctor_id), "admission",
                       f"{patient['full_name']} was admitted to {place}", url_for("doctor.home"))
            flash(f"{patient['full_name']} admitted to {place}", "success")
            return redirect(url_for("beds.board"))
    return redirect(url_for("beds.admit_form", bed_id=bed_id, q=request.form.get("q", "")))


@bp.route("/admissions/<int:admission_id>/discharge", methods=["POST"])
def discharge(admission_id):
    require_role("nurse")
    row = beds.discharge(admission_id)
    if row is None:
        flash("This patient is already discharged")
    else:
        place = f"{row['room_no']} bed {row['bed_no']}"
        audit("discharged", "admission", admission_id, place)
        notify("patient", row["patient_id"], "admission", f"You were discharged from {place}",
               url_for("patient.home"))
        flash("Patient discharged", "success")
    return redirect(url_for("beds.board"))
