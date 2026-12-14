from datetime import date, datetime, timedelta

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from hms import indexes
from hms.access import require_role
from hms.notifications import notify
from hms.ds.hash_table import HashTable
from hms.queries import (book_visit, day_slots, departments, doctors_in_department, free_slots,
                         patient_conflict, patient_day_visits)

bp = Blueprint("booking", __name__)


def available_slots(doctor_id, day):
    slots = [row["free_time"] for row in free_slots(doctor_id, day)]
    if day == date.today():
        now = datetime.now().time()
        slots = [s for s in slots if s > now]
    return slots


def slot_grid(patient_id, doctor_id, day):
    """Every slot of the doctor's day with a state, like a calendar:
    free, taken (by someone else), mine, busy (patient has another visit then), past."""
    now = datetime.now().time()
    patient_times = HashTable()
    for visit in patient_day_visits(patient_id, day):
        patient_times.put(visit["appt_time"], visit)

    grid = []
    for row in day_slots(doctor_id, day):
        slot = row["slot_time"]
        if row["taken_by"] == patient_id:
            state = "mine"
        elif row["taken_by"] is not None:
            state = "taken"
        elif day == date.today() and slot <= now:
            state = "past"
        elif patient_times.contains(slot):
            state = "busy"
        else:
            state = "free"
        grid.append({"time": slot, "state": state})
    return grid


def booking_patient(values):
    """A patient books for themselves, a receptionist books for a chosen patient."""
    user_id = require_role("patient", "receptionist")
    if session["role"] == "patient":
        return user_id, None
    patient = indexes.patients.get(values.get("patient_id", type=int))
    if patient is None:
        abort(404)
    return patient["patient_id"], patient


@bp.route("/book", methods=["GET", "POST"])
def book():
    values = request.form if request.method == "POST" else request.args
    patient_id, patient = booking_patient(values)
    extra = {"patient_id": patient_id} if patient else {}

    if request.method == "POST":
        department_id = request.form["department_id"]
        doctor_id = int(request.form["doctor_id"])
        day = date.fromisoformat(request.form["day"])
        slot = request.form.get("slot")
        reason = request.form.get("reason", "").strip()
        back = url_for("booking.book", department_id=department_id, doctor_id=doctor_id,
                       day=day.isoformat(), **extra)

        # first guard: the slot must still be free and inside working hours (Q1).
        free = [s.strftime("%H:%M") for s in available_slots(doctor_id, day)]
        if day < date.today() or slot not in free:
            flash("This time is not available. Please choose another slot")
            return redirect(back)

        conflict = patient_conflict(patient_id, doctor_id, day, slot)
        if conflict:
            flash(conflict)
            return redirect(back)

        # second guard: the unique index uq_doctor_slot (R1) catches two requests
        # that passed the first check at the same moment.
        try:
            appointment_id = book_visit(patient_id, doctor_id, day, slot, reason)
        except psycopg.errors.UniqueViolation:
            flash("Someone has just booked this slot. Please choose another one")
            return redirect(back)

        when = f"{day:%d.%m} {slot}"
        name = patient["full_name"] if patient else session["name"]
        notify("doctor", doctor_id, "booked", f"{name} booked {when}",
               url_for("doctor.visit", appointment_id=appointment_id))
        if patient:
            doctor = [d for d in doctors_in_department(department_id)
                      if d["doctor_id"] == doctor_id]
            with_doctor = f" with {doctor[0]['full_name']}" if doctor else ""
            notify("patient", patient_id, "booked", f"Reception booked you{with_doctor} on {when}",
                   url_for("patient.home"))

        flash("Visit booked", "success")
        if patient:
            return redirect(url_for("reception.home", q=patient["full_name"]))
        return redirect(url_for("patient.home"))

    department_id = request.args.get("department_id", type=int)
    doctor_id = request.args.get("doctor_id", type=int)
    day = request.args.get("day")

    doctors = doctors_in_department(department_id) if department_id else []
    if doctor_id not in [d["doctor_id"] for d in doctors]:
        doctor_id = None

    slots = []
    if doctor_id and day:
        if date.fromisoformat(day) < date.today():
            day = None
        else:
            slots = slot_grid(patient_id, doctor_id, date.fromisoformat(day))
    else:
        day = None

    mine = [s for s in slots if s["state"] == "mine"]
    return render_template("book.html",
                           departments=departments(), doctors=doctors,
                           department_id=department_id, doctor_id=doctor_id,
                           day=day, slots=slots, mine=mine[0] if mine else None,
                           free_count=len([s for s in slots if s["state"] == "free"]),
                           patient=patient,
                           today=date.today().isoformat(),
                           max_day=(date.today() + timedelta(days=30)).isoformat())
