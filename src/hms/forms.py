from datetime import date

import psycopg
from werkzeug.security import generate_password_hash

from hms import indexes
from hms.queries import update_patient

PATIENT_FIELDS = ["full_name", "birth_date", "gender", "phone", "email", "password"]


def read_patient_form(values):
    form = {key: values.get(key, "").strip() for key in PATIENT_FIELDS}
    form["email"] = form["email"].lower()
    return form


def validate_patient(form, own_email=None, password_required=True):
    """Used by reception and by patients who create their own account.
    When editing, own_email is the current email, which may stay unchanged."""
    errors = {}
    if len(form["full_name"].split()) < 2:
        errors["full_name"] = "Enter first and last name"
    try:
        if date.fromisoformat(form["birth_date"]) > date.today():
            errors["birth_date"] = "Date of birth cannot be in the future"
    except ValueError:
        errors["birth_date"] = "Enter a valid date"
    if form["gender"] not in ("M", "F"):
        errors["gender"] = "Choose a gender"
    if len(form["phone"]) < 7:
        errors["phone"] = "Enter a phone number"
    if "@" not in form["email"]:
        errors["email"] = "Enter a valid email"
    elif form["email"] != own_email and indexes.users.contains(form["email"]):
        # O(1) lookup in the users hash table instead of a database query
        errors["email"] = "This email is already registered"
    if (password_required or form["password"]) and len(form["password"]) < 6:
        errors["password"] = "At least 6 characters"
    return errors


def save_patient_edit(patient_id, form):
    """Validates and saves an edited profile, then updates the indexes.
    Returns (new_row, errors); new_row is None when something was refused."""
    old_row = indexes.patients.get(patient_id)
    errors = validate_patient(form, own_email=old_row["email"], password_required=False)
    if errors:
        return None, errors
    password_hash = generate_password_hash(form["password"]) if form["password"] else None
    try:
        row = update_patient(patient_id, form["full_name"], form["birth_date"], form["gender"],
                             form["phone"], form["email"], password_hash)
    except psycopg.errors.UniqueViolation:
        return None, {"email": "This email is already registered"}
    indexes.update_patient(old_row, row)
    return row, {}
