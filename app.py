import os
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import check_password_hash
from dotenv import load_dotenv
from queries import patient_history, upcoming_visits,cancel_visit

from db import query
from ds.hash_table import HashTable

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

users = HashTable()


def load_users():
    rows = query("select staff_id as id, full_name, email, password_hash, role from staff")
    rows += query("select doctor_id as id, full_name, email, password_hash, 'doctor' as role from doctor")
    rows += query("select patient_id as id, full_name, email, password_hash, 'patient' as role "
                  "from patient where email is not null")
    for row in rows:
        users.put(row["email"].lower(), row)

def current_patient_id():
    if session.get("role") != "patient":
        abort(403)
    return session["user_id"]


def group_visits(rows):
    visits = []
    for row in rows:
        if not visits or visits[-1]["appointment_id"] != row["appointment_id"]:
            visits.append({
                "appointment_id": row["appointment_id"],
                "appt_date": row["appt_date"],
                "appt_time": row["appt_time"],
                "doctor": row["doctor"],
                "department": row["department"],
                "diagnosis_text": row["diagnosis_text"],
                "notes": row["notes"],
                "medicines": [],
            })
        if row["medicine"] is not None:
            visits[-1]["medicines"].append({
                "name": row["medicine"],
                "dosage": row["dosage"],
                "days": row["duration_days"],
            })
    return visits


load_users()


@app.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))
    if session["role"] == "patient":
        patient_id = session["user_id"]
        upcoming = upcoming_visits(patient_id)
        visits = group_visits(patient_history(patient_id))
        last_visit = visits[0] if visits else None
        return render_template("patient_home.html", upcoming=upcoming, last_visit=last_visit)
    return render_template("home.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        user = users.get(email)
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password")
            return render_template("login.html")
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        session["name"] = user["full_name"]
        return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/history")
def history():
    patient_id = current_patient_id()
    visits = group_visits(patient_history(patient_id))
    return render_template("history.html", visits=visits)


@app.route("/appointments/<int:appointment_id>/cancel", methods=["POST"])
def cancel(appointment_id):
    patient_id = current_patient_id()
    if cancel_visit(appointment_id, patient_id):
        flash("Visit cancelled", "success")
    else:
        flash("This visit cannot be cancelled")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)