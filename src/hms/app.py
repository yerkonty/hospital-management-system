import os
from datetime import date

from dotenv import load_dotenv
from flask import Flask, redirect, render_template, url_for

from hms import indexes
from hms.routes import api, auth, booking, doctor, patient, reception

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

for module in (auth, patient, booking, doctor, reception, api):
    app.register_blueprint(module.bp)

app.jinja_env.globals["view_functions"] = app.view_functions

indexes.build()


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
