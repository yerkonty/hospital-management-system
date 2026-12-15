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
    assert patient.get("/reception/patients/1/edit").status_code == 403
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

    start = query("select now() as t")[0]["t"]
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
        assert query("select count(*) as n from notification where patient_id = 1 and kind = 'completed' "
                     "and created_at >= %s", (start,))[0]["n"] == 1, "completing must notify the patient"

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
        query("delete from notification where created_at >= %s and kind in ('booked', 'cancelled', 'completed') "
              "and (patient_id = 1 or doctor_id = %s)", (start, doctor_row["doctor_id"]))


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
    for email, home in (("nurse1@hospital.uz", "/emergency/"), ("pharmacist1@hospital.uz", "/pharmacy/medicines")):
        client = sign_in(email)
        assert client.get("/").headers["Location"].endswith(home), f"home page of {email} is {home}"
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


def restore_patient(patient_id, original):
    from hms import indexes

    current = indexes.patients.get(patient_id)
    row = query("update patient set full_name = %s, phone = %s, email = %s where patient_id = %s "
                "returning patient_id, full_name, birth_date, gender, phone, email, password_hash",
                (original["full_name"], original["phone"], original["email"], patient_id))[0]
    indexes.update_patient(current, row)


def profile_form(row, **changes):
    form = {"full_name": row["full_name"], "birth_date": row["birth_date"].isoformat(),
            "gender": row["gender"], "phone": row["phone"], "email": row["email"], "password": ""}
    return {**form, **changes}


def test_patient_edits_profile():
    from hms import indexes

    original = dict(indexes.patients.get(1))
    old_first, last = original["full_name"].split()[0], original["full_name"].split()[-1]
    new_first = "Zqxeditname"
    client = sign_in("patient1@mail.uz")
    try:
        assert client.get("/patient/profile").status_code == 200
        response = client.post("/patient/profile", follow_redirects=True,
                               data=profile_form(original, full_name=f"{new_first} {last}", phone="+998900000001"))
        assert "Your details are saved" in response.get_data(as_text=True)
        saved = query("select full_name, phone from patient where patient_id = 1")[0]
        assert saved["phone"] == "+998900000001" and saved["full_name"] == f"{new_first} {last}"
        assert [r["patient_id"] for r in indexes.search_patients(new_first)] == [1], "new name must be found"
        assert 1 not in [r["patient_id"] for r in indexes.search_patients(old_first)], "old name must be gone"
        assert new_first in client.get("/patient/").get_data(as_text=True), "session name must follow the edit"
        assert query("select count(*) as n from audit_log where action = 'patient_updated' "
                     "and entity_id = 1")[0]["n"] >= 1

        refused = client.post("/patient/profile", data=profile_form(original, email="patient2@mail.uz"))
        assert "already registered" in refused.get_data(as_text=True)
        print("Patient edits own profile: all tests passed")
    finally:
        restore_patient(1, original)


def test_reception_edit_email_rules():
    from hms import indexes

    original = dict(indexes.patients.get(2))
    other_email = indexes.patients.get(3)["email"]
    new_email = "patient2.renamed.test@mail.uz"
    reception = sign_in("reception1@hospital.uz")
    try:
        assert sign_in("patient1@mail.uz").get("/reception/patients/1/edit").status_code == 403
        assert reception.get("/reception/patients/2/edit").status_code == 200

        page = reception.post("/reception/patients/2/edit",
                              data=profile_form(original, email=other_email)).get_data(as_text=True)
        assert "already registered" in page
        assert query("select email from patient where patient_id = 2")[0]["email"] == original["email"]

        reception.post("/reception/patients/2/edit", data=profile_form(original, email=new_email))
        bad = app.test_client().post("/login", data={"email": original["email"], "password": "password123"})
        assert bad.status_code == 200, "the old email must not sign in any more"
        good = app.test_client().post("/login", data={"email": new_email, "password": "password123"})
        assert good.status_code == 302, "the new email must sign in with the unchanged password"
        assert query("select count(*) as n from notification where patient_id = 2 and kind = 'account' "
                     "and read_at is null")[0]["n"] >= 1
        print("Reception edits a patient, email rules: all tests passed")
    finally:
        restore_patient(2, original)
        query("delete from notification where patient_id = 2 and kind = 'account'")


def test_booking_notifies_doctor():
    from datetime import timedelta

    start = query("select now() as t")[0]["t"]
    day = (date.today() + timedelta(days=25)).isoformat()
    doctor = query("select department_id, email from doctor where doctor_id = 2")[0]
    patient = sign_in("patient1@mail.uz")
    patient_name = query("select full_name from patient where patient_id = 1")[0]["full_name"]
    url = f"/book?department_id={doctor['department_id']}&doctor_id=2&day={day}"
    free = re.findall(r'value="([0-9:]+)" required >', patient.get(url).get_data(as_text=True))
    form = {"department_id": doctor["department_id"], "doctor_id": 2, "day": day, "reason": "notify test"}
    try:
        patient.post("/book", data={**form, "slot": free[0]})
        created = query("select appointment_id from appointment where patient_id = 1 and doctor_id = 2 "
                        "and appt_date = %s and status = 'booked'", (day,))
        assert len(created) == 1
        doctor_client = sign_in(doctor["email"])
        assert patient_name in doctor_client.get("/notifications/").get_data(as_text=True)
        assert "nav-badge" in doctor_client.get("/doctor/").get_data(as_text=True)
        assert query("select count(*) as n from notification where doctor_id = 2 and kind = 'booked' "
                     "and created_at >= %s", (start,))[0]["n"] == 1

        patient.post(f"/patient/appointments/{created[0]['appointment_id']}/cancel")
        assert query("select count(*) as n from notification where doctor_id = 2 and kind = 'cancelled' "
                     "and created_at >= %s", (start,))[0]["n"] == 1, "cancel must notify the doctor"

        reception = sign_in("reception1@hospital.uz")
        reception.post("/book", data={**form, "slot": free[1], "patient_id": 1})
        assert query("select count(*) as n from notification where patient_id = 1 and kind = 'booked' "
                     "and created_at >= %s", (start,))[0]["n"] == 1, "reception booking must notify the patient"
        print("Booking and cancelling notify the right users: all tests passed")
    finally:
        for row in query("select appointment_id from appointment where patient_id = 1 and doctor_id = 2 "
                         "and appt_date = %s", (day,)):
            delete_visit(row["appointment_id"])
        query("delete from notification where created_at >= %s and kind in ('booked', 'cancelled', 'completed') "
              "and (patient_id = 1 or doctor_id = 2)", (start,))


def test_admin_manages_doctors():
    from datetime import timedelta

    from hms import indexes
    from hms.queries_hospital import free_consultation_rooms

    email = "test.newdoctor@hospital.uz"
    admin = sign_in("admin@hospital.uz")
    assert sign_in("reception1@hospital.uz").get("/admin/doctors").status_code == 403
    assert sign_in("doctor1@hospital.uz").get("/admin/doctors").status_code == 403
    assert admin.get("/admin/doctors").status_code == 200
    assert admin.get("/admin/doctors/new").status_code == 200

    department_id = query("select department_id from department order by department_id limit 1")[0]["department_id"]
    other_department = query("select department_id from department where department_id <> %s limit 1",
                             (department_id,))[0]["department_id"]
    query("insert into room (department_id, room_no, room_type) values "
          "(%s, 'TST-A', 'consultation'), (%s, 'TST-B', 'consultation')", (department_id, other_department))
    room_id = query("select room_id from room where room_no = 'TST-A'")[0]["room_id"]
    other_room = query("select room_id from room where room_no = 'TST-B'")[0]["room_id"]
    assert room_id in [r["room_id"] for r in free_consultation_rooms(department_id)]
    form = {"full_name": "Test Newdoctor", "specialization": "Testing", "email": email,
            "department_id": department_id, "room_id": room_id, "work_start": "09:00",
            "work_end": "17:00", "password": "password123"}
    day = date.today() + timedelta(days=2)
    doctor_id = None
    try:
        response = admin.post("/admin/doctors/new", data={**form, "email": "doctor1@hospital.uz"})
        assert response.status_code == 200 and "already registered" in response.get_data(as_text=True)
        response = admin.post("/admin/doctors/new", data={**form, "work_end": "08:00"})
        assert response.status_code == 200 and "End must be after start" in response.get_data(as_text=True)
        response = admin.post("/admin/doctors/new", data={**form, "room_id": other_room})
        assert response.status_code == 200, "a room of another department must be refused, not crash"
        assert "not in the chosen department" in response.get_data(as_text=True)
        assert not query("select 1 from doctor where email = %s", (email,))

        assert admin.post("/admin/doctors/new", data=form).status_code == 302
        doctor_id = query("select doctor_id from doctor where email = %s", (email,))[0]["doctor_id"]
        assert query("select room_id from doctor where doctor_id = %s", (doctor_id,))[0]["room_id"] == room_id

        doctor = sign_in(email)
        assert doctor.get("/doctor/").status_code == 200, "a new doctor signs in at once"

        response = admin.post("/admin/doctors/new", data={**form, "room_id": ""})
        assert "already registered" in response.get_data(as_text=True), "the users index must know the new email"

        patient_name = query("select full_name from patient where patient_id = 1")[0]["full_name"]
        query("insert into appointment (patient_id, doctor_id, appt_date, appt_time, reason) "
              "values (1, %s, %s, '10:00', 'schedule test')", (doctor_id, day))
        page = admin.get(f"/admin/doctors/{doctor_id}/schedule?day={day.isoformat()}")
        assert page.status_code == 200 and patient_name in page.get_data(as_text=True)
        assert patient_name in doctor.get(f"/doctor/?day={day.isoformat()}").get_data(as_text=True)

        edit = {**form, "work_start": "11:00"}
        response = admin.post(f"/admin/doctors/{doctor_id}/edit", data=edit)
        assert response.status_code == 200 and "outside these hours" in response.get_data(as_text=True)
        hours = query("select work_start from doctor where doctor_id = %s", (doctor_id,))[0]["work_start"]
        assert hours.strftime("%H:%M") == "09:00", "refused hours must stay unchanged"

        response = admin.post(f"/admin/doctors/{doctor_id}/edit",
                              data={**edit, "work_start": "08:00", "room_id": other_room})
        assert response.status_code == 200 and "not in the chosen department" in response.get_data(as_text=True)
        assert query("select room_id from doctor where doctor_id = %s", (doctor_id,))[0]["room_id"] == room_id

        renamed = {**form, "full_name": "Test Renamed", "work_start": "08:00", "work_end": "18:00"}
        assert admin.post(f"/admin/doctors/{doctor_id}/edit", data=renamed).status_code == 302
        row = query("select full_name, work_start from doctor where doctor_id = %s", (doctor_id,))[0]
        assert row["full_name"] == "Test Renamed" and row["work_start"].strftime("%H:%M") == "08:00"
        assert indexes.users.get(email)["full_name"] == "Test Renamed"
        assert "Test Renamed" in admin.get("/admin/doctors").get_data(as_text=True)
        print("Admin manages doctors: all tests passed")
    finally:
        if doctor_id:
            query("delete from appointment where doctor_id = %s", (doctor_id,))
            query("delete from notification where doctor_id = %s", (doctor_id,))
            query("delete from doctor where doctor_id = %s", (doctor_id,))
        query("delete from room where room_no in ('TST-A', 'TST-B')")
        indexes.users.remove(email)


def test_departments_and_rooms():
    admin = sign_in("admin@hospital.uz")
    assert sign_in("reception1@hospital.uz").get("/admin/departments").status_code == 403
    assert admin.get("/admin/departments").status_code == 200

    name = "Test Department Zz"
    department_id = None
    try:
        assert admin.post("/admin/departments/new", data={"name": name, "floor": "7"}).status_code == 302
        department_id = query("select department_id from department where name = %s", (name,))[0]["department_id"]
        admin.post("/admin/departments/new", data={"name": name})
        assert query("select count(*) as n from department where name = %s", (name,))[0]["n"] == 1

        url = f"/admin/departments/{department_id}"
        admin.post(url, data={"action": "add_room", "room_no": "TZ-1", "room_type": "ward"})
        admin.post(url, data={"action": "add_room", "room_no": "TZ-2", "room_type": "procedure"})
        page = admin.post(url, data={"action": "add_room", "room_no": "TZ-1", "room_type": "procedure"},
                          follow_redirects=True)
        assert "already exists" in page.get_data(as_text=True)
        assert query("select count(*) as n from room where room_no = 'TZ-1'")[0]["n"] == 1

        admin.post(url, data={"name": name + " 2", "floor": "8", "phone": "123"})
        assert query("select name, floor from department where department_id = %s",
                     (department_id,))[0] == {"name": name + " 2", "floor": 8}
        assert name + " 2" in admin.get("/admin/departments").get_data(as_text=True)

        ward_id = query("select room_id from room where room_no = 'TZ-1'")[0]["room_id"]
        query("insert into bed (room_id, bed_no) values (%s, '1')", (ward_id,))
        page = admin.post(f"/admin/rooms/{ward_id}/delete", data={"department_id": department_id},
                          follow_redirects=True)
        assert page.status_code == 200 and "cannot be deleted" in page.get_data(as_text=True)
        assert query("select count(*) as n from room where room_id = %s", (ward_id,))[0]["n"] == 1

        free_id = query("select room_id from room where room_no = 'TZ-2'")[0]["room_id"]
        admin.post(f"/admin/rooms/{free_id}/delete", data={"department_id": department_id})
        assert query("select count(*) as n from room where room_id = %s", (free_id,))[0]["n"] == 0
        print("Departments and rooms: all tests passed")
    finally:
        if department_id:
            query("delete from bed where room_id in (select room_id from room where department_id = %s)",
                  (department_id,))
            query("delete from room where department_id = %s", (department_id,))
            query("delete from department where department_id = %s", (department_id,))


def test_attendance():
    nurse = sign_in("nurse1@hospital.uz")
    staff_id = query("select staff_id from staff where email = 'nurse1@hospital.uz'")[0]["staff_id"]
    today_row = "select check_out from attendance where staff_id = %s and work_date = current_date"
    query("delete from attendance where staff_id = %s and work_date = current_date", (staff_id,))
    try:
        assert sign_in("doctor1@hospital.uz").get("/staff/attendance").status_code == 403
        page = nurse.get("/staff/attendance")
        assert page.status_code == 200 and "Check in" in page.get_data(as_text=True)

        nurse.post("/staff/attendance/check-in")
        page = nurse.post("/staff/attendance/check-in", follow_redirects=True)
        assert "already" in page.get_data(as_text=True)
        rows = query(today_row, (staff_id,))
        assert len(rows) == 1 and rows[0]["check_out"] is None

        nurse.post("/staff/attendance/check-out")
        first = query(today_row, (staff_id,))[0]["check_out"]
        assert first is not None
        nurse.post("/staff/attendance/check-out")
        assert query(today_row, (staff_id,))[0]["check_out"] == first, "a second check-out must change nothing"

        page = sign_in("admin@hospital.uz").get("/staff/").get_data(as_text=True)
        assert "Nodira Yusupova" in page
        print("Attendance: all tests passed")
    finally:
        query("delete from attendance where staff_id = %s and work_date = current_date", (staff_id,))


def test_admin_adds_staff():
    from hms import indexes

    email = "test.newstaff@hospital.uz"
    admin = sign_in("admin@hospital.uz")
    form = {"full_name": "Test Newstaff", "email": email, "role": "nurse", "phone": "123",
            "password": "password123"}
    try:
        assert sign_in("nurse1@hospital.uz").get("/staff/").status_code == 403
        assert sign_in("nurse1@hospital.uz").post("/staff/new", data=form).status_code == 403
        page = admin.post("/staff/new", data={**form, "role": "janitor"}, follow_redirects=True)
        assert "Choose a role" in page.get_data(as_text=True)
        page = admin.post("/staff/new", data={**form, "email": "nurse1@hospital.uz"}, follow_redirects=True)
        assert "already registered" in page.get_data(as_text=True)
        assert not query("select 1 from staff where email = %s", (email,))

        assert admin.post("/staff/new", data=form).status_code == 302
        assert query("select role from staff where email = %s", (email,))[0]["role"] == "nurse"
        assert sign_in(email).get("/staff/attendance").status_code == 200, "a new staff member signs in at once"
        page = admin.post("/staff/new", data=form, follow_redirects=True)
        assert "already registered" in page.get_data(as_text=True)
        assert query("select count(*) as n from staff where email = %s", (email,))[0]["n"] == 1
        print("Admin adds staff: all tests passed")
    finally:
        for row in query("select staff_id from staff where email = %s", (email,)):
            query("delete from notification where staff_id = %s", (row["staff_id"],))
            query("delete from attendance where staff_id = %s", (row["staff_id"],))
        query("delete from staff where email = %s", (email,))
        indexes.users.remove(email)


def test_deactivate_and_role_change():
    from hms import indexes

    admin = sign_in("admin@hospital.uz")
    nurse_id = query("select staff_id from staff where email = 'nurse1@hospital.uz'")[0]["staff_id"]
    pharmacist_id = query("select staff_id from staff where email = 'pharmacist1@hospital.uz'")[0]["staff_id"]
    admin_id = query("select staff_id from staff where email = 'admin@hospital.uz'")[0]["staff_id"]
    try:
        nurse = sign_in("nurse1@hospital.uz")
        assert nurse.get("/staff/attendance").status_code == 200
        admin.post(f"/staff/{nurse_id}/active", data={"active": "0"})
        assert nurse.get("/staff/attendance").status_code == 302, "a deactivated user is signed out on the next click"
        refused = app.test_client().post("/login", data={"email": "nurse1@hospital.uz", "password": "password123"})
        assert refused.status_code == 200, "a deactivated user cannot sign in"
        assert query("select is_active from staff where staff_id = %s", (nurse_id,))[0]["is_active"] is False
        admin.post(f"/staff/{nurse_id}/active", data={"active": "1"})
        assert sign_in("nurse1@hospital.uz").get("/staff/attendance").status_code == 200

        pharmacist = sign_in("pharmacist1@hospital.uz")
        assert pharmacist.get("/staff/attendance").status_code == 200
        admin.post(f"/staff/{pharmacist_id}/role", data={"role": "nurse"})
        assert query("select role from staff where staff_id = %s", (pharmacist_id,))[0]["role"] == "nurse"
        assert pharmacist.get("/staff/attendance").status_code == 302, "an old role cookie no longer works"
        page = sign_in("pharmacist1@hospital.uz").get("/notifications/").get_data(as_text=True)
        assert "Nurse" in page and "Your role is now Nurse" in page

        admin.post(f"/staff/{admin_id}/role", data={"role": "nurse"})
        admin.post(f"/staff/{admin_id}/active", data={"active": "0"})
        row = query("select role, is_active from staff where staff_id = %s", (admin_id,))[0]
        assert row == {"role": "admin", "is_active": True}, "an admin cannot lock themselves out"
        assert admin.get("/staff/").status_code == 200

        actions = [r["action"] for r in query("select action from audit_log order by audit_id desc limit 20")]
        assert "staff_deactivated" in actions and "role_changed" in actions
        print("Deactivate and role change: all tests passed")
    finally:
        query("update staff set is_active = true where staff_id = %s", (nurse_id,))
        query("update staff set role = 'pharmacist' where staff_id = %s", (pharmacist_id,))
        query("delete from notification where staff_id = %s and kind = 'account'", (pharmacist_id,))
        indexes.users.get("nurse1@hospital.uz")["is_active"] = True
        indexes.users.get("pharmacist1@hospital.uz")["role"] = "pharmacist"


def test_triage_order():
    reception = sign_in("reception1@hospital.uz")
    nurse = sign_in("nurse1@hospital.uz")
    marks = ["zz-urgent-first", "zz-resus-later", "zz-emergent-a", "zz-emergent-b"]
    try:
        for severity, mark in zip((3, 1, 2, 2), marks):
            reception.post("/emergency/new", data={"severity": str(severity), "patient_name": "Unknown",
                                                   "complaint": mark})
        page = nurse.get("/emergency/").get_data(as_text=True)
        position = {mark: page.index(mark) for mark in marks}
        assert position["zz-resus-later"] < position["zz-urgent-first"], "a later severity 1 jumps ahead of severity 3"
        assert position["zz-emergent-a"] < position["zz-emergent-b"], "equal severity keeps arrival order"
        assert position["zz-emergent-b"] < position["zz-urgent-first"], "severity 2 is ahead of severity 3"
        assert "Next case" in page
        print("Triage order: all tests passed")
    finally:
        query("delete from emergency_case where complaint = any(%s)", (marks,))
        query("delete from notification where message like '%%zz-%%'")


def test_admin_sees_every_dashboard_link():
    admin = sign_in("admin@hospital.uz")
    page = admin.get("/admin/").get_data(as_text=True)
    for link in set(re.findall(r'class="view-all" href="(/[^"]*)"', page)):
        assert admin.get(link).status_code == 200, f"dashboard link {link} is broken for the admin"


def test_emergency_flow():
    nurse = sign_in("nurse1@hospital.uz")
    reception = sign_in("reception1@hospital.uz")
    doctor = sign_in("doctor1@hospital.uz")
    other = sign_in("doctor2@hospital.uz")
    nurse_id = query("select staff_id from staff where email = 'nurse1@hospital.uz'")[0]["staff_id"]
    doctor_id = query("select doctor_id from doctor where email = 'doctor1@hospital.uz'")[0]["doctor_id"]
    mark = "zz-flow-case"
    try:
        before = query("select count(*) as n from notification where staff_id = %s and read_at is null",
                       (nurse_id,))[0]["n"]
        reception.post("/emergency/new", data={"severity": "1", "complaint": mark})
        assert query("select count(*) as n from emergency_case where complaint = %s", (mark,))[0]["n"] == 0, \
            "a name is required (Unknown is acceptable)"
        reception.post("/emergency/new", data={"severity": "1", "patient_name": "Unknown", "complaint": mark})
        case_id = query("select case_id from emergency_case where complaint = %s", (mark,))[0]["case_id"]
        after = query("select count(*) as n from notification where staff_id = %s and read_at is null",
                      (nurse_id,))[0]["n"]
        assert after == before + 1, "nurses get a notification for a new case"

        known = query("select full_name from patient where patient_id = 1")[0]
        nurse.post("/emergency/new", data={"severity": "4", "patient_id": "1", "complaint": mark + "-2"})
        linked = query("select patient_name from emergency_case where complaint = %s", (mark + "-2",))[0]
        assert linked["patient_name"] == known["full_name"], "a patient number fills in the name"
        nurse.post("/emergency/new", data={"severity": "4", "patient_id": "99999999", "complaint": mark + "-3"})
        assert not query("select 1 from emergency_case where complaint = %s", (mark + "-3",)), \
            "unknown patient number refused"

        nurse.post(f"/emergency/{case_id}/assign", data={"doctor_id": ""})
        assert query("select status from emergency_case where case_id = %s", (case_id,))[0]["status"] == "waiting"
        nurse.post(f"/emergency/{case_id}/assign", data={"doctor_id": "99999999"})
        assert query("select status from emergency_case where case_id = %s", (case_id,))[0]["status"] == "waiting"
        assert doctor.post(f"/emergency/{case_id}/assign", data={"doctor_id": str(doctor_id)}).status_code == 403

        nurse.post(f"/emergency/{case_id}/assign", data={"doctor_id": str(doctor_id)})
        row = query("select status, doctor_id from emergency_case where case_id = %s", (case_id,))[0]
        assert row == {"status": "in_treatment", "doctor_id": doctor_id}
        assert "assigned to you" in doctor.get("/notifications/").get_data(as_text=True)

        other.post(f"/emergency/{case_id}/close")
        assert query("select status from emergency_case where case_id = %s", (case_id,))[0]["status"] == "in_treatment", \
            "a doctor who is not assigned cannot close the case"
        doctor.post(f"/emergency/{case_id}/close")
        row = query("select status, closed_at from emergency_case where case_id = %s", (case_id,))[0]
        assert row["status"] == "closed" and row["closed_at"] is not None

        assert sign_in("patient1@mail.uz").get("/emergency/").status_code == 403
        assert sign_in("pharmacist1@hospital.uz").get("/emergency/").status_code == 403
        assert nurse.get("/emergency/").status_code == 200 and doctor.get("/emergency/").status_code == 200
        actions = [r["action"] for r in query("select action from audit_log order by audit_id desc limit 30")]
        assert {"emergency_registered", "emergency_assigned", "emergency_closed"} <= set(actions)
        print("Emergency flow: all tests passed")
    finally:
        query("delete from emergency_case where complaint like %s", (mark + "%",))
        query("delete from notification where message like '%%zz-flow%%'")
        query("delete from notification where doctor_id = %s and kind = 'emergency' "
              "and message = 'An emergency case was assigned to you'", (doctor_id,))


def test_beds():
    nurse = sign_in("nurse1@hospital.uz")
    admin = sign_in("admin@hospital.uz")
    patient = sign_in("patient1@mail.uz")
    patient_name = query("select full_name from patient where patient_id = 1")[0]["full_name"]
    start = query("select now() as t")[0]["t"]
    free = query("select b.bed_id, b.bed_no, r.room_no from bed b join room r using (room_id) "
                 "where not exists (select 1 from admission a where a.bed_id = b.bed_id and a.discharged_at is null) "
                 "order by b.bed_id")
    assert len(free) >= 2, "needs two free beds"
    bed, other = free[0], free[1]
    other_patient = query("select patient_id from patient where patient_id <> 1 and patient_id not in "
                          "(select patient_id from admission where discharged_at is null) order by patient_id")[0]["patient_id"]
    try:
        assert query("select count(*) as n from admission where patient_id = 1 and discharged_at is null")[0]["n"] == 0
        assert nurse.get(f"/beds/{bed['bed_id']}/admit?q={patient_name.split()[0]}").status_code == 200
        response = nurse.post(f"/beds/{bed['bed_id']}/admit", data={"patient_id": "1", "reason": "zz-bed-test"},
                              follow_redirects=True)
        assert "admitted to" in response.get_data(as_text=True)
        html = nurse.get("/beds/").get_data(as_text=True)
        assert patient_name in html and "Occupied" in html
        assert "admitted to" in patient.get("/notifications/").get_data(as_text=True)
        assert "Yes, discharge" not in admin.get("/beds/").get_data(as_text=True), "admin sees the board read-only"
        assert "Beds" in admin.get("/admin/").get_data(as_text=True)

        text = nurse.post(f"/beds/{bed['bed_id']}/admit", data={"patient_id": str(other_patient), "reason": "zz-bed-test"},
                          follow_redirects=True).get_data(as_text=True)
        assert "just taken" in text
        text = nurse.post(f"/beds/{other['bed_id']}/admit", data={"patient_id": "1", "reason": "zz-bed-test"},
                          follow_redirects=True).get_data(as_text=True)
        assert "already admitted" in text
        assert query("select count(*) as n from admission where discharged_at is null and reason = 'zz-bed-test'")[0]["n"] == 1
        assert query("select count(*) as n from admission where patient_id = 1 and discharged_at is null")[0]["n"] == 1

        admission_id = query("select admission_id from admission where patient_id = 1 and discharged_at is null")[0]["admission_id"]
        assert sign_in("pharmacist1@hospital.uz").post(f"/beds/admissions/{admission_id}/discharge").status_code == 403
        assert patient.get("/beds/").status_code == 403
        assert admin.post(f"/beds/admissions/{admission_id}/discharge").status_code == 403
        nurse.post(f"/beds/admissions/{admission_id}/discharge")
        assert query("select discharged_at from admission where admission_id = %s", (admission_id,))[0]["discharged_at"]
        assert patient_name not in nurse.get("/beds/").get_data(as_text=True).split("Recent discharges")[0]
        assert "discharged from" in patient.get("/notifications/").get_data(as_text=True)
        text = nurse.post(f"/beds/admissions/{admission_id}/discharge", follow_redirects=True).get_data(as_text=True)
        assert "already discharged" in text
        print("Beds: all tests passed")
    finally:
        query("delete from admission where reason = 'zz-bed-test'")
        query("delete from notification where patient_id = 1 and kind = 'admission' and created_at >= %s", (start,))


def test_pharmacy_stock():
    pharmacist = sign_in("pharmacist1@hospital.uz")
    admin = sign_in("admin@hospital.uz")
    medicine = query("select medicine_id, name, stock_qty from medicine where name = 'Paracetamol'")[0]
    medicine_id, original = medicine["medicine_id"], medicine["stock_qty"]
    from hms import indexes
    try:
        html = pharmacist.get("/pharmacy/medicines").get_data(as_text=True)
        assert "Pharmacy" in html and "Out of stock" in html and "Low" in html and "In stock" in html
        assert "Add medicine" in html
        assert pharmacist.get("/pharmacy/medicines?low=1").status_code == 200
        assert pharmacist.get("/pharmacy/").status_code == 302
        assert pharmacist.get("/api/medicines?q=para").status_code == 200

        response = pharmacist.post(f"/pharmacy/medicines/{medicine_id}/stock", data={"stock_qty": str(original + 7)})
        assert response.status_code == 302
        assert query("select stock_qty from medicine where medicine_id = %s", (medicine_id,))[0]["stock_qty"] == original + 7
        assert indexes.medicines.get(medicine_id)["stock_qty"] == original + 7, "index must follow the write"
        text = pharmacist.post(f"/pharmacy/medicines/{medicine_id}/stock", data={"stock_qty": "-1"},
                               follow_redirects=True).get_data(as_text=True)
        assert "cannot be negative" in text
        assert query("select stock_qty from medicine where medicine_id = %s", (medicine_id,))[0]["stock_qty"] == original + 7
        assert admin.get("/pharmacy/medicines").status_code == 200, "admin keeps access"
        assert sign_in("patient1@mail.uz").get("/pharmacy/medicines").status_code == 403
        assert sign_in("doctor1@hospital.uz").get("/pharmacy/medicines").status_code == 403
        assert sign_in("reception1@hospital.uz").get("/pharmacy/supplies").status_code == 403
        assert sign_in("nurse1@hospital.uz").get("/pharmacy/").status_code == 403
        print("Pharmacy stock: all tests passed")
    finally:
        query("update medicine set stock_qty = %s where medicine_id = %s", (original, medicine_id))
        indexes.medicines.get(medicine_id)["stock_qty"] = original


def test_supply_alert():
    pharmacist = sign_in("pharmacist1@hospital.uz")
    admin = sign_in("admin@hospital.uz")
    start = query("select now() as t")[0]["t"]

    def alerts(email):
        return query("select count(*) as n from notification n join staff s using (staff_id) "
                     "where s.email = %s and n.kind = 'low_stock' and n.message like 'zz Test gloves%%' "
                     "and n.created_at >= %s", (email, start))[0]["n"]

    try:
        assert admin.post("/pharmacy/supplies/new", data={"name": "zz Test gloves", "unit": "box"}).status_code == 403
        pharmacist.post("/pharmacy/supplies/new", data={"name": "zz Test gloves", "unit": "box",
                                                       "stock_qty": "12", "reorder_level": "10"})
        supply_id = query("select supply_id from supply where name = 'zz Test gloves'")[0]["supply_id"]
        html = pharmacist.get("/pharmacy/supplies").get_data(as_text=True)
        assert "zz Test gloves" in html and "Receive" in html
        assert "Receive" not in admin.get("/pharmacy/supplies").get_data(as_text=True), "admin sees supplies read-only"

        pharmacist.post(f"/pharmacy/supplies/{supply_id}/adjust", data={"amount": "2", "op": "use"})
        assert query("select stock_qty from supply where supply_id = %s", (supply_id,))[0]["stock_qty"] == 10
        assert alerts("pharmacist1@hospital.uz") == 1 and alerts("admin@hospital.uz") == 1
        assert "zz Test gloves" in pharmacist.get("/notifications/").get_data(as_text=True)
        low = pharmacist.get("/pharmacy/supplies?low=1").get_data(as_text=True)
        assert "zz Test gloves" in low

        pharmacist.post(f"/pharmacy/supplies/{supply_id}/adjust", data={"amount": "1", "op": "use"})
        assert alerts("pharmacist1@hospital.uz") == 1, "only a crossing alerts"

        text = pharmacist.post(f"/pharmacy/supplies/{supply_id}/adjust", data={"amount": "50", "op": "use"},
                               follow_redirects=True).get_data(as_text=True)
        assert "Not enough zz Test gloves in stock" in text
        assert query("select stock_qty from supply where supply_id = %s", (supply_id,))[0]["stock_qty"] == 9
        text = pharmacist.post(f"/pharmacy/supplies/{supply_id}/adjust", data={"amount": "abc", "op": "use"},
                               follow_redirects=True).get_data(as_text=True)
        assert "whole number" in text
        pharmacist.post(f"/pharmacy/supplies/{supply_id}/adjust", data={"amount": "20", "op": "receive"})
        assert query("select stock_qty from supply where supply_id = %s", (supply_id,))[0]["stock_qty"] == 29
        assert "Low medical supplies" in admin.get("/admin/").get_data(as_text=True)
        print("Supply alert: all tests passed")
    finally:
        query("delete from notification where kind = 'low_stock' and message like 'zz Test gloves%%'")
        query("delete from supply where name = 'zz Test gloves'")


def test_login_rate_limit():
    from hms import ratelimit

    unknown = "ratelimit.test@hospital.uz"
    real = "patient2@mail.uz"
    try:
        for email in (unknown, real):
            ratelimit.reset(email)

        for _ in range(ratelimit.LIMIT):
            ratelimit.record_failure(unknown)
        blocked = app.test_client().post("/login", data={"email": unknown, "password": "wrong"})
        assert blocked.status_code == 429, "after LIMIT failures the next attempt is refused"
        assert "Too many failed attempts" in blocked.get_data(as_text=True)
        logged = query("select 1 from audit_log where action = 'sign_in_blocked' and details = %s", (unknown,))
        assert len(logged) >= 1, "a blocked attempt is written to the audit log"

        for _ in range(ratelimit.LIMIT):
            ratelimit.record_failure(real)
        refused = app.test_client().post("/login", data={"email": real, "password": "password123"})
        assert refused.status_code == 429, "while blocked even the correct password is refused"
        ratelimit.reset(real)

        for _ in range(ratelimit.LIMIT - 1):
            ratelimit.record_failure(real)
        ok = app.test_client().post("/login", data={"email": real, "password": "password123"})
        assert ok.status_code == 302, "below the limit the correct password signs in"
        for _ in range(ratelimit.LIMIT - 1):
            ratelimit.record_failure(real)
        again = app.test_client().post("/login", data={"email": real, "password": "password123"})
        assert again.status_code == 302, "a successful sign-in cleared the earlier failures"
    finally:
        for email in (unknown, real):
            ratelimit.reset(email)
    print("Sign-in rate limit (block, correct password refused, reset): all tests passed")


def test_landing_page():
    page = app.test_client().get("/")
    assert page.status_code == 200, "a signed-out visitor sees the landing page"
    html = page.get_data(as_text=True)
    assert "Clear records." in html and 'href="/login"' in html and 'href="/register"' in html
    doctors = query("select count(*) as n from doctor")[0]["n"]
    assert f'<div class="stat-value">{doctors}</div>' in html, "landing shows the live doctor count"

    for email, home in (("admin@hospital.uz", "/admin/"), ("patient1@mail.uz", "/patient/")):
        response = sign_in(email).get("/")
        assert response.status_code == 302 and response.headers["Location"].endswith(home),             f"signed-in {email} still goes to {home}"
    print("Landing for visitors, role home for signed-in users: all tests passed")


if __name__ == "__main__":
    test_landing_page()
    test_roles_and_r6()
    test_t5_full_visit()
    test_slot_grid_and_one_visit_per_day()
    test_self_registration()
    test_heap_matches_q5()
    test_nurse_and_pharmacist_sign_in()
    test_notifications_are_private()
    test_badge_counts_unread()
    test_audit_sign_in()
    test_login_rate_limit()
    test_patient_edits_profile()
    test_reception_edit_email_rules()
    test_booking_notifies_doctor()
    test_admin_manages_doctors()
    test_departments_and_rooms()
    test_attendance()
    test_admin_adds_staff()
    test_deactivate_and_role_change()
    test_triage_order()
    test_admin_sees_every_dashboard_link()
    test_emergency_flow()
    test_beds()
    test_pharmacy_stock()
    test_supply_alert()
