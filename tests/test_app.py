"""End-to-end tests through the real Flask app and the real database.

T5 from the proposal: a patient books a visit, the doctor completes it with
a diagnosis and a prescription, and the patient sees it in their history.
Every row the test creates is deleted at the end.

Run: python tests/test_app.py   (needs a seeded database)
"""
import re
from datetime import date, datetime

from hms.app import app
from hms.db import query
from hms.queries import free_slots

app.testing = True


def sign_in(email):
    client = app.test_client()
    response = client.post("/login", data={"email": email, "password": "password123"})
    assert response.status_code == 302, f"cannot sign in as {email}"
    return client


def find_slot_today():
    now = datetime.now().time()
    for doctor in query("select doctor_id, department_id, email from doctor order by doctor_id"):
        for row in free_slots(doctor["doctor_id"], date.today()):
            if row["free_time"] > now:
                return doctor, row["free_time"].strftime("%H:%M")
    return None, None


def delete_visit(appointment_id):
    query("delete from prescription where diagnosis_id in "
          "(select diagnosis_id from diagnosis where appointment_id = %s)", (appointment_id,))
    query("delete from diagnosis where appointment_id = %s", (appointment_id,))
    query("delete from appointment where appointment_id = %s", (appointment_id,))


def test_roles_and_r6():
    anonymous = app.test_client()
    assert anonymous.get("/patient/").status_code == 302, "signed-out user must go to login"

    patient = sign_in("patient1@mail.uz")
    assert patient.get("/doctor/").status_code == 403
    assert patient.get("/admin/").status_code == 403
    assert patient.get("/api/medicines?q=a").status_code == 403

    other = query("select appointment_id from appointment "
                  "where patient_id <> 1 and status = 'booked' limit 1")[0]["appointment_id"]
    patient.post(f"/patient/appointments/{other}/cancel")
    status = query("select status from appointment where appointment_id = %s", (other,))[0]["status"]
    assert status == "booked", "a patient must not cancel another patient's visit"

    doctor = sign_in("doctor1@hospital.uz")
    foreign = query("select appointment_id from appointment where doctor_id <> 1 limit 1")[0]["appointment_id"]
    assert doctor.get(f"/doctor/visits/{foreign}").status_code == 404, "another doctor's visit must be hidden"
    print("Roles and R6: all tests passed")


def test_t5_full_visit():
    doctor_row, slot = find_slot_today()
    if doctor_row is None:
        print("T5: skipped, no free slot left today (run it during working hours)")
        return

    patient_id = 1
    patient = sign_in("patient1@mail.uz")
    today = date.today().isoformat()
    form = {"department_id": doctor_row["department_id"], "doctor_id": doctor_row["doctor_id"],
            "day": today, "slot": slot, "reason": "T5 end-to-end test"}

    response = patient.post("/book", data=form)
    assert response.headers["Location"].endswith("/patient/"), "booking failed"
    appointment_id = query("""
        select appointment_id from appointment
        where patient_id = %s and doctor_id = %s and appt_date = %s and appt_time = %s
          and status = 'booked'
    """, (patient_id, doctor_row["doctor_id"], today, slot))[0]["appointment_id"]

    try:
        # R1: the same slot cannot be booked twice
        again = patient.post("/book", data=form)
        assert "/book" in again.headers["Location"], "double booking must be refused"

        doctor = sign_in(doctor_row["email"])
        schedule = doctor.get("/doctor/").get_data(as_text=True)
        assert f"/doctor/visits/{appointment_id}" in schedule, "the visit must be in the doctor's queue"

        medicines = doctor.get("/api/medicines?q=para").get_json()
        assert medicines and medicines[0]["name"] == "Paracetamol", "trie autocomplete must find Paracetamol"

        response = doctor.post(f"/doctor/visits/{appointment_id}", data={
            "diagnosis_text": "Influenza",
            "notes": "T5 notes",
            "medicine_id": [medicines[0]["id"]],
            "dosage": ["1 tablet 3x a day"],
            "days": ["5"],
        })
        assert response.status_code == 302, "completing the visit failed"

        saved = query("""
            select a.status, dg.diagnosis_text, m.name, pr.dosage, pr.duration_days
            from appointment a
            join diagnosis dg    on dg.appointment_id = a.appointment_id
            join prescription pr on pr.diagnosis_id = dg.diagnosis_id
            join medicine m      on m.medicine_id = pr.medicine_id
            where a.appointment_id = %s
        """, (appointment_id,))
        assert len(saved) == 1
        assert saved[0]["status"] == "completed"
        assert saved[0]["diagnosis_text"] == "Influenza"
        assert saved[0]["name"] == "Paracetamol" and saved[0]["duration_days"] == 5

        # R3: a second diagnosis for the same visit is refused
        doctor.post(f"/doctor/visits/{appointment_id}", data={"diagnosis_text": "Again"})
        count = query("select count(*) as n from diagnosis where appointment_id = %s", (appointment_id,))[0]["n"]
        assert count == 1, "a visit can have only one diagnosis"

        history = patient.get("/patient/history").get_data(as_text=True)
        assert "Influenza" in history and "T5 notes" in history and "1 tablet 3x a day" in history, \
            "the patient must see the diagnosis and prescription in their history"
        print("T5 (book -> complete -> diagnosis -> prescription -> history): all tests passed")
    finally:
        delete_visit(appointment_id)


def test_slot_grid_and_one_visit_per_day():
    from datetime import timedelta

    patient = sign_in("patient1@mail.uz")
    day = (date.today() + timedelta(days=25)).isoformat()
    doctor = query("select doctor_id, department_id from doctor where doctor_id = 2")[0]
    url = f"/book?department_id={doctor['department_id']}&doctor_id=2&day={day}"

    page = patient.get(url).get_data(as_text=True)
    free = re.findall(r'value="([0-9:]+)" required >', page)
    assert len(free) >= 2, "free slots must be clickable"

    form = {"department_id": doctor["department_id"], "doctor_id": 2, "day": day, "reason": "grid test"}
    patient.post("/book", data={**form, "slot": free[0]})
    created = query("select appointment_id from appointment where patient_id = 1 and doctor_id = 2 "
                    "and appt_date = %s and status = 'booked'", (day,))
    try:
        assert len(created) == 1
        page = patient.get(url).get_data(as_text=True)
        assert "slot-mine" in page and "You already have a visit with this doctor" in page
        assert 'required >' not in page, "all slots must be disabled once the patient has a visit that day"

        response = patient.post("/book", data={**form, "slot": free[1]}, follow_redirects=True)
        assert "You already have a visit with" in response.get_data(as_text=True)
        count = query("select count(*) as n from appointment where patient_id = 1 and doctor_id = 2 "
                      "and appt_date = %s and status = 'booked'", (day,))[0]["n"]
        assert count == 1, "a second visit with the same doctor on the same day must be refused"

        other = sign_in("patient2@mail.uz")
        page = other.get(url).get_data(as_text=True)
        taken = re.search(rf'slot-taken"[^>]*>\s*<input[^>]*value="{free[0]}"[^>]*disabled', page)
        assert taken, "a slot booked by someone else must be shown greyed out and disabled"
        print("Slot grid and one visit per doctor per day: all tests passed")
    finally:
        for row in created:
            delete_visit(row["appointment_id"])


def test_self_registration():
    from hms import indexes

    email = "self.register.test@mail.uz"
    query("delete from patient where email = %s", (email,))
    client = app.test_client()
    form = {"full_name": "Test Selfregister", "birth_date": "2000-01-15", "gender": "M",
            "phone": "+998901234567", "email": email, "password": "secret1",
            "password_confirm": "secret2"}

    page = client.post("/register", data=form).get_data(as_text=True)
    assert "Passwords do not match" in page, "mismatched passwords must be refused"

    form["password_confirm"] = "secret1"
    response = client.post("/register", data=form)
    try:
        assert response.headers["Location"].endswith("/patient/"), "new patient must land on their home page"
        assert client.get("/patient/").status_code == 200, "new patient must be signed in"
        row = query("select registered_by from patient where email = %s", (email,))
        assert row and row[0]["registered_by"] is None, "self-registered patient has no registered_by"
        assert indexes.users.contains(email), "login hash table must know the new email"

        again = app.test_client().post("/register", data=form).get_data(as_text=True)
        assert "already registered" in again, "the same email cannot register twice"

        fresh = app.test_client()
        signed_in = fresh.post("/login", data={"email": email, "password": "secret1"})
        assert signed_in.status_code == 302, "the new account must be able to sign in"
        print("Self-registration: all tests passed")
    finally:
        query("delete from patient where email = %s", (email,))


def test_heap_matches_q5():
    from hms.routes.admin import running_out

    lowest, _ = running_out(5)
    heap_stocks = [m["stock_qty"] for m in lowest]
    sql_stocks = [r["stock_qty"] for r in query("select stock_qty from medicine order by stock_qty limit 5")]
    assert heap_stocks == sql_stocks, f"heap {heap_stocks} != sql {sql_stocks}"
    print("MinHeap low stock = Q5 order by stock_qty: all tests passed")


def test_nurse_and_pharmacist_sign_in():
    for email in ("nurse1@hospital.uz", "pharmacist1@hospital.uz"):
        client = sign_in(email)
        assert client.get("/").headers["Location"].endswith("/notifications/"), "new roles land on notifications"
        assert client.get("/notifications/").status_code == 200
    assert sign_in("nurse1@hospital.uz").get("/admin/").status_code == 403, "a nurse is not an admin"

    refused = app.test_client().post("/login", data={"email": "nurse3@hospital.uz", "password": "password123"})
    assert refused.status_code == 200, "a deactivated account must not sign in"
    print("Nurse and pharmacist sign in, deactivated staff refused: all tests passed")


def test_notifications_are_private():
    row = query("select notification_id from notification where doctor_id = 1 and read_at is null "
                "order by notification_id limit 1")[0]
    notification_id = row["notification_id"]
    sign_in("patient1@mail.uz").post(f"/notifications/{notification_id}/open")
    read_at = query("select read_at from notification where notification_id = %s", (notification_id,))[0]["read_at"]
    assert read_at is None, "a patient must not open or read a doctor's notification"
    print("Notifications are private (R6): all tests passed")


def test_badge_counts_unread():
    doctor = sign_in("doctor1@hospital.uz")
    unread = query("select count(*) as n from notification where doctor_id = 1 and read_at is null")[0]["n"]
    assert unread >= 2
    page = doctor.get("/doctor/").get_data(as_text=True)
    assert f'<span class="nav-badge">{unread}</span>' in page, "the badge must show the unread count"

    ids = [r["notification_id"] for r in query("select notification_id from notification "
                                               "where doctor_id = 1 and read_at is null")]
    try:
        doctor.post("/notifications/read-all")
        assert "nav-badge" not in doctor.get("/doctor/").get_data(as_text=True), "no badge after read-all"
    finally:
        query("update notification set read_at = null where notification_id = any(%s)", (ids,))
    print("Badge counts unread notifications: all tests passed")


def test_audit_sign_in():
    import psycopg

    email = "nobody.audit.test@hospital.uz"
    app.test_client().post("/login", data={"email": email, "password": "wrong"})
    row = query("select actor_role from audit_log where action = 'sign_in_failed' and details = %s", (email,))
    assert len(row) >= 1 and row[0]["actor_role"] is None, "a failed sign-in is logged without an actor"

    admin = sign_in("admin@hospital.uz")
    page = admin.get("/admin/audit?action=sign_in_failed").get_data(as_text=True)
    assert email in page, "the admin must see the failed sign-in"
    assert admin.get("/admin/audit").status_code == 200

    try:
        query("delete from audit_log where action = 'sign_in_failed'")
        raise AssertionError("audit_log rows must not be deletable")
    except psycopg.errors.RaiseException:
        pass
    print("Audit log (sign-in, filter, append-only): all tests passed")


if __name__ == "__main__":
    test_roles_and_r6()
    test_t5_full_visit()
    test_slot_grid_and_one_visit_per_day()
    test_self_registration()
    test_heap_matches_q5()
    test_nurse_and_pharmacist_sign_in()
    test_notifications_are_private()
    test_badge_counts_unread()
    test_audit_sign_in()
