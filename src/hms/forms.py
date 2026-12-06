from datetime import date

from hms import indexes

PATIENT_FIELDS = ["full_name", "birth_date", "gender", "phone", "email", "password"]


def read_patient_form(values):
    form = {key: values.get(key, "").strip() for key in PATIENT_FIELDS}
    form["email"] = form["email"].lower()
    return form


def validate_patient(form):
    """Used by reception and by patients who create their own account."""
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
    elif indexes.users.contains(form["email"]):
        # O(1) lookup in the users hash table instead of a database query
        errors["email"] = "This email is already registered"
    if len(form["password"]) < 6:
        errors["password"] = "At least 6 characters"
    return errors
