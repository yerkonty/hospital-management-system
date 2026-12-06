from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from hms import indexes

bp = Blueprint("auth", __name__)

HOME = {
    "patient": "patient.home",
    "doctor": "doctor.home",
    "receptionist": "reception.home",
    "admin": "admin.home",
}


@bp.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("auth.login"))
    endpoint = HOME[session["role"]]
    if endpoint not in current_app.view_functions:
        return render_template("home.html")
    return redirect(url_for(endpoint))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        user = indexes.users.get(email)
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password")
            return render_template("login.html")
        session.clear()
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        session["name"] = user["full_name"]
        return redirect(url_for("auth.index"))
    return render_template("login.html")


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
