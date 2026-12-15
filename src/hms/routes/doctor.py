from datetime import date, timedelta

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from hms import indexes
from hms.access import require_role
from hms.ds.hash_table import HashTable
from hms.ds.min_heap import MinHeap
from hms.notifications import notify
from hms.queries_emergency import assigned_count
from hms.queries import (VisitError, complete_visit, doctor_has_patient, doctor_patients,
                         doctor_schedule, group_visits, patient_history, visit_details,
                         visit_prescriptions)

bp = Blueprint("doctor", __name__, url_prefix="/doctor")


@bp.route("/")
def home():
    doctor_id = require_role("doctor")
    try:
        day = date.fromisoformat(request.args.get("day", date.today().isoformat()))
    except ValueError:
        day = date.today()

    # waiting patients go into a min-heap keyed by visit time:
    # peek() is the next patient in O(1), each pop() is O(log n).
    queue = MinHeap()
    finished = []
    for visit in doctor_schedule(doctor_id, day):
        if visit["status"] == "booked":
            queue.push(visit["appt_time"], visit)
        else:
            finished.append(visit)

    next_visit = queue.pop()[1] if not queue.is_empty() else None
    waiting = []
    while not queue.is_empty():
        waiting.append(queue.pop()[1])

    return render_template("doctor_home.html", day=day, today=date.today(),
                           prev_day=day - timedelta(days=1), next_day=day + timedelta(days=1),
                           next_visit=next_visit, waiting=waiting, finished=finished,
                           patient_count=len(doctor_patients(doctor_id)), emergency_count=assigned_count(doctor_id))


def read_prescriptions(form):
    ids = form.getlist("medicine_id")
    dosages = form.getlist("dosage")
    days = form.getlist("days")
    items = []
    seen = HashTable()
    for medicine_id, dosage, duration in zip(ids, dosages, days):
        medicine = indexes.medicines.get(int(medicine_id)) if medicine_id.isdigit() else None
        if medicine is None:
            raise VisitError("Unknown medicine")
        if seen.contains(medicine["medicine_id"]):
            raise VisitError(f"{medicine['name']} is added twice")
        seen.put(medicine["medicine_id"], True)
        dosage = dosage.strip()
        if not dosage or not duration.isdigit() or int(duration) < 1:
            raise VisitError(f"Enter dosage and days (at least 1) for {medicine['name']}")
        items.append({"medicine_id": medicine["medicine_id"], "dosage": dosage[:60],
                      "days": int(duration)})
    return items


@bp.route("/visits/<int:appointment_id>", methods=["GET", "POST"])
def visit(appointment_id):
    doctor_id = require_role("doctor")
    details = visit_details(appointment_id, doctor_id)
    if details is None:
        abort(404)

    if request.method == "POST":
        diagnosis_text = request.form.get("diagnosis_text", "").strip()
        notes = request.form.get("notes", "").strip()
        try:
            if not diagnosis_text:
                raise VisitError("Enter a diagnosis")
            items = read_prescriptions(request.form)
            complete_visit(appointment_id, doctor_id, diagnosis_text, notes, items)
        except VisitError as error:
            flash(str(error))
            return redirect(url_for("doctor.visit", appointment_id=appointment_id))
        except psycopg.errors.UniqueViolation:
            flash("This visit already has a diagnosis")
            return redirect(url_for("doctor.visit", appointment_id=appointment_id))
        notify("patient", details["patient_id"], "completed",
               f"{session['name']} completed your visit on {details['appt_date']:%d.%m}",
               url_for("patient.history"))
        flash("Visit completed", "success")
        return redirect(url_for("doctor.home", day=details["appt_date"].isoformat()))

    return render_template("visit.html", visit=details,
                           prescriptions=visit_prescriptions(appointment_id),
                           can_complete=details["status"] == "booked"
                           and details["appt_date"] <= date.today())


@bp.route("/patients")
def patients():
    doctor_id = require_role("doctor")
    rows = doctor_patients(doctor_id)
    text = request.args.get("q", "").strip()
    if text:
        # the trie finds matching names, the hash table keeps only this doctor's patients
        mine = HashTable()
        for row in rows:
            mine.put(row["patient_id"], row)
        rows = [mine.get(p["patient_id"]) for p in indexes.search_patients(text, limit=500)
                if mine.contains(p["patient_id"])]
    return render_template("doctor_patients.html", patients=rows, q=text)


@bp.route("/patients/<int:patient_id>")
def patient_card(patient_id):
    doctor_id = require_role("doctor")
    if not doctor_has_patient(doctor_id, patient_id):
        abort(403)
    patient = indexes.patients.get(patient_id)
    visits = group_visits(patient_history(patient_id))
    return render_template("patient_card.html", patient=patient, visits=visits)
