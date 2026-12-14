import os
from datetime import date, datetime

from dotenv import load_dotenv
from flask import Flask, redirect, render_template, session, url_for

from hms import indexes
from hms.notifications import unread_count
from hms.routes import admin, api, auth, beds, booking, doctor, emergency, hospital, notifications, patient, pharmacy, reception, staff

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

for module in (auth, patient, booking, doctor, reception, admin, hospital, api, notifications, staff, emergency, beds, pharmacy):
    app.register_blueprint(module.bp)

indexes.build()


@app.context_processor
def unread_badge():
    if "user_id" not in session:
        return {"unread": 0}
    return {"unread": unread_count(session["role"], session["user_id"])}


@app.template_global()
def greeting():
    hour = datetime.now().hour
    return "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"


@app.template_filter("age")
def age(birth_date):
    today = date.today()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


@app.errorhandler(401)
def not_signed_in(error):
    return redirect(url_for("auth.login"))


@app.errorhandler(403)
def forbidden(error):
    return render_template("error.html", code=403,
                           message="You do not have access to this page."), 403


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404,
                           message="This page does not exist."), 404
