import psycopg
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from hms import indexes, queries_emergency as emergency
from hms.access import require_role
from hms.audit import audit
from hms.ds.min_heap import MinHeap
from hms.notifications import notify, notify_staff_role

bp = Blueprint("emergency", __name__, url_prefix="/emergency")

SEVERITY = {
    1: ("Resuscitation", "pill-red"),
    2: ("Emergent", "pill-red"),
    3: ("Urgent", "pill-orange"),
    4: ("Less urgent", "pill-blue"),
    5: ("Non-urgent", "pill-green"),
}


@bp.route("/")
def board():
    user_id = require_role("nurse", "doctor", "receptionist", "admin")

    # the key (severity, arrived_at, case_id) puts the most severe case at the root,
    # ties go to whoever arrived first, and case_id keeps keys unique so rows are never compared.
    queue = MinHeap()
    in_treatment = []
    for case in emergency.open_cases():
        if case["status"] == "waiting":
            queue.push((case["severity"], case["arrived_at"], case["case_id"]), case)
        else:
            in_treatment.append(case)

    next_case = queue.pop()[1] if not queue.is_empty() else None
    waiting = []
    while not queue.is_empty():
        waiting.append(queue.pop()[1])
    in_treatment.sort(key=lambda case: case["arrived_at"])

    return render_template("emergency.html", next_case=next_case, waiting=waiting,
                           in_treatment=in_treatment, closed_today=emergency.closed_today(),
                           doctors=emergency.doctors_for_assign(), severity=SEVERITY,
                           user_id=user_id)


@bp.route("/new", methods=["GET", "POST"])
def new():
    staff_id = require_role("nurse", "receptionist")
    form = {"severity": "", "patient_id": "", "patient_name": "", "complaint": ""}
    if request.method == "POST":
        form = {key: request.form.get(key, "").strip() for key in form}
        severity = int(form["severity"]) if form["severity"] in ("1", "2", "3", "4", "5") else None
        patient = None
        if form["patient_id"]:
            patient = indexes.patients.get(int(form["patient_id"])) if form["patient_id"].isdigit() else None
        name = patient["full_name"] if patient else form["patient_name"]

        if severity is None:
            flash("Choose a severity")
        elif form["patient_id"] and patient is None:
            flash("No patient with this number")
        elif not name:
            flash("Enter the patient name, or Unknown")
        elif not form["complaint"]:
            flash("Describe the complaint")
        else:
            case_id = emergency.register_case(staff_id, patient["patient_id"] if patient else None,
                                              name[:100], severity, form["complaint"][:200])
            audit("emergency_registered", "emergency_case", case_id, f"severity {severity}")
            notify_staff_role("nurse", "emergency", f"Severity {severity}: {form['complaint']}, {name}",
                              url_for("emergency.board"))
            flash("Case registered", "success")
            return redirect(url_for("emergency.board"))
    return render_template("emergency_new.html", form=form, severity=SEVERITY)


@bp.route("/<int:case_id>/assign", methods=["POST"])
def assign(case_id):
    require_role("nurse")
    doctor_id = request.form.get("doctor_id", "")
    if not doctor_id.isdigit():
        flash("Choose a doctor")
        return redirect(url_for("emergency.board"))
    try:
        assigned = emergency.assign_case(case_id, int(doctor_id))
    except psycopg.errors.ForeignKeyViolation:
        flash("Choose a doctor")
    else:
        if assigned:
            audit("emergency_assigned", "emergency_case", case_id, f"doctor {doctor_id}")
            notify("doctor", int(doctor_id), "emergency", "An emergency case was assigned to you",
                   url_for("emergency.board"))
            flash("Doctor assigned", "success")
        else:
            flash("This case is no longer waiting")
    return redirect(url_for("emergency.board"))


@bp.route("/<int:case_id>/close", methods=["POST"])
def close(case_id):
    user_id = require_role("nurse", "doctor")
    doctor_id = user_id if session["role"] == "doctor" else None
    if emergency.close_case(case_id, doctor_id):
        audit("emergency_closed", "emergency_case", case_id)
        flash("Case closed", "success")
    else:
        flash("This case cannot be closed")
    return redirect(url_for("emergency.board"))
