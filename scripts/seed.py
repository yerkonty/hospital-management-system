import random
from datetime import date, datetime, time, timedelta

from faker import Faker
from werkzeug.security import generate_password_hash

from hms.db import get_conn

fake = Faker()
Faker.seed(42)
random.seed(42)
# the new tables draw from their own generator, so the original demo data stays the same
rng = random.Random(7)

DEPARTMENTS = [
    ("Cardiology", 2, "Cardiologist", ["Hypertension", "Arrhythmia"]),
    ("Neurology", 3, "Neurologist", ["Migraine", "Anxiety disorder", "Lower back pain"]),
    ("Pediatrics", 1, "Pediatrician", ["Acute bronchitis", "Influenza", "Allergic rhinitis"]),
    ("Orthopedics", 2, "Orthopedist", ["Lower back pain", "Knee sprain"]),
    ("Dermatology", 1, "Dermatologist", ["Dermatitis", "Allergic rhinitis"]),
    ("Therapy", 1, "General practitioner", ["Type 2 diabetes", "Gastritis", "Influenza", "Hypertension"]),
]

MEDICINES = [
    ("Paracetamol", "tablet"), ("Ibuprofen", "tablet"), ("Amoxicillin", "capsule"),
    ("Azithromycin", "tablet"), ("Omeprazole", "capsule"), ("Metformin", "tablet"),
    ("Amlodipine", "tablet"), ("Lisinopril", "tablet"), ("Atorvastatin", "tablet"),
    ("Aspirin", "tablet"), ("Cetirizine", "tablet"), ("Loratadine", "tablet"),
    ("Salbutamol", "inhaler"), ("Prednisolone", "tablet"), ("Diclofenac", "gel"),
    ("Insulin", "injection"), ("Ceftriaxone", "injection"), ("Metoprolol", "tablet"),
    ("Furosemide", "tablet"), ("Losartan", "tablet"), ("Clopidogrel", "tablet"),
    ("Pantoprazole", "tablet"), ("Ciprofloxacin", "tablet"), ("Doxycycline", "capsule"),
    ("Fluconazole", "capsule"), ("Acyclovir", "cream"), ("Hydrocortisone", "cream"),
    ("Vitamin D3", "drops"), ("Ambroxol", "syrup"), ("Magnesium", "tablet"),
    ("Gabapentin", "capsule"), ("Carbamazepine", "tablet"), ("Sertraline", "tablet"),
    ("Diazepam", "tablet"), ("Tramadol", "capsule"), ("Heparin", "injection"),
    ("Warfarin", "tablet"), ("Levothyroxine", "tablet"), ("Paroxetine", "tablet"),
    ("Montelukast", "tablet"),
]

TREATMENT = {
    "Hypertension": ["Amlodipine", "Lisinopril", "Losartan", "Metoprolol", "Aspirin"],
    "Arrhythmia": ["Metoprolol", "Warfarin", "Clopidogrel"],
    "Migraine": ["Ibuprofen", "Paracetamol", "Magnesium"],
    "Anxiety disorder": ["Sertraline", "Paroxetine", "Diazepam"],
    "Lower back pain": ["Diclofenac", "Ibuprofen", "Tramadol", "Gabapentin"],
    "Acute bronchitis": ["Ambroxol", "Azithromycin", "Amoxicillin", "Salbutamol"],
    "Influenza": ["Paracetamol", "Vitamin D3", "Ambroxol"],
    "Allergic rhinitis": ["Cetirizine", "Loratadine", "Montelukast"],
    "Knee sprain": ["Diclofenac", "Ibuprofen", "Paracetamol"],
    "Dermatitis": ["Hydrocortisone", "Cetirizine", "Acyclovir"],
    "Type 2 diabetes": ["Metformin", "Insulin", "Atorvastatin"],
    "Gastritis": ["Omeprazole", "Pantoprazole"],
}

DOSAGES = {
    "tablet": ["1 tablet once a day", "1 tablet 2x a day", "1 tablet 3x a day"],
    "capsule": ["1 capsule 2x a day", "1 capsule 3x a day"],
    "syrup": ["5 ml 3x a day", "10 ml 2x a day"],
    "drops": ["5 drops once a day", "10 drops 2x a day"],
    "inhaler": ["2 puffs when needed", "1 puff 2x a day"],
    "injection": ["1 injection once a day", "1 injection 2x a day"],
    "gel": ["apply 2x a day"],
    "cream": ["apply a thin layer 2x a day"],
}

NOTES = [
    None, None, "Follow-up visit in 2 weeks", "Drink more water and rest",
    "Avoid heavy lifting", "Measure blood pressure every morning", "Repeat blood test in a month",
]

SUPPLIES = [
    ("Examination gloves", "box", 40, 15), ("Syringes 5 ml", "box", 25, 10),
    ("Sterile gauze", "pack", 60, 20), ("Surgical masks", "box", 35, 12),
    ("IV sets", "pcs", 8, 30), ("Elastic bandages", "pcs", 45, 15),
    ("Urinary catheters", "pcs", 0, 10), ("Alcohol swabs", "box", 50, 20),
    ("Cotton wool", "pack", 30, 10), ("Thermometer covers", "box", 22, 8),
    ("IV cannulas", "pcs", 70, 25), ("Surgical sutures", "pack", 18, 6),
    ("Disposable gowns", "pcs", 5, 20), ("Glucose test strips", "bottle", 33, 10),
    ("Saline 500 ml", "bottle", 90, 30),
]

WALK_INS = [
    "Chest pain, sweating", "Car accident, head injury", "Deep cut on the hand",
    "Shortness of breath", "High fever since morning", "Sprained ankle",
    "Allergic reaction", "Abdominal pain", "Burn on the arm",
]

LOW_STOCK = {"Insulin": 3, "Amoxicillin": 8, "Heparin": 0, "Salbutamol": 12, "Warfarin": 15}

REASONS = [
    "Routine check-up", "Headache for several days", "Chest pain after exercise",
    "Persistent cough", "Back pain", "Skin rash", "High blood pressure",
    "Follow-up visit", "Fever and weakness", "Knee pain after sport",
]


def clean_name():
    return f"{fake.first_name()} {fake.last_name()}"


def add_visit(cur, patient_id, doctor, appt_date, appt_time, status, medicines):
    cur.execute(
        "insert into appointment (patient_id, doctor_id, appt_date, appt_time, status, reason) "
        "values (%s, %s, %s, %s, %s, %s) returning appointment_id",
        (patient_id, doctor["id"], appt_date, appt_time, status, random.choice(REASONS)),
    )
    appointment_id = cur.fetchone()["appointment_id"]
    if status != "completed":
        return

    diagnosis_text = random.choice(doctor["diagnoses"])
    cur.execute(
        "insert into diagnosis (appointment_id, diagnosis_text, notes, report_date) "
        "values (%s, %s, %s, %s) returning diagnosis_id",
        (appointment_id, diagnosis_text, random.choice(NOTES), appt_date),
    )
    diagnosis_id = cur.fetchone()["diagnosis_id"]

    options = TREATMENT[diagnosis_text]
    for name in random.sample(options, random.randint(1, min(3, len(options)))):
        medicine_id, form = medicines[name]
        cur.execute(
            "insert into prescription (diagnosis_id, medicine_id, dosage, duration_days) "
            "values (%s, %s, %s, %s)",
            (diagnosis_id, medicine_id, random.choice(DOSAGES[form]), random.choice([5, 7, 10, 14, 30])),
        )


def work_slots(doctor):
    slots = []
    for hour in range(doctor["start_hour"], doctor["start_hour"] + 8):
        slots.append(time(hour, 0))
        slots.append(time(hour, 30))
    return slots


def seed_hospital(cur, today, doctors, wards, patient_ids, patient_names, staff_ids):
    admin_id, reception1_id, reception2_id, nurse1_id, nurse2_id, pharmacist_id, nurse3_id = staff_ids
    now = datetime.now().astimezone()

    beds = []
    for ward in wards:
        for number in range(1, 6):
            cur.execute("insert into bed (room_id, bed_no) values (%s, %s) returning bed_id",
                        (ward["room_id"], str(number)))
            beds.append({"id": cur.fetchone()["bed_id"], "department_id": ward["department_id"]})

    def admit(patient_id, bed, admitted_at, discharged_at):
        ward_doctors = [d for d in doctors if d["department_id"] == bed["department_id"]]
        cur.execute(
            "insert into admission (patient_id, bed_id, doctor_id, admitted_by, reason, "
            "admitted_at, discharged_at) values (%s, %s, %s, %s, %s, %s, %s)",
            (patient_id, bed["id"], rng.choice(ward_doctors)["id"], nurse1_id,
             rng.choice(REASONS), admitted_at, discharged_at))

    others = rng.sample(patient_ids[1:], 27)
    for patient_id, bed in zip(others[:12], rng.sample(beds, 12)):
        admit(patient_id, bed, now - timedelta(days=rng.randint(0, 6), hours=rng.randint(0, 5)), None)
    for patient_id in others[12:]:
        admitted_at = now - timedelta(days=rng.randint(4, 30), hours=rng.randint(0, 5))
        admit(patient_id, rng.choice(beds), admitted_at, admitted_at + timedelta(days=rng.randint(2, 3)))

    def add_case(patient_id, name, severity, complaint, status, doctor_id, arrived_at, closed_at, registered_by):
        cur.execute(
            "insert into emergency_case (patient_id, patient_name, severity, complaint, status, "
            "doctor_id, registered_by, arrived_at, closed_at) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (patient_id, name, severity, complaint, status, doctor_id, registered_by, arrived_at, closed_at))

    severity_one = None
    linked = rng.sample(range(1, 200), 2)
    for k, severity in enumerate([3, 1, 4, 2, 3]):
        index = linked[k] if k < 2 else None
        name = patient_names[index] if index is not None else rng.choice(["Unknown", "Walk-in patient"])
        add_case(patient_ids[index] if index is not None else None, name, severity, WALK_INS[k],
                 "waiting", None, now - timedelta(minutes=rng.randint(10, 180)), None,
                 rng.choice([reception1_id, nurse1_id]))
        if severity == 1:
            severity_one = (WALK_INS[k], name)
    for k in (5, 6):
        add_case(None, "Walk-in patient", rng.randint(2, 4), WALK_INS[k], "in_treatment",
                 rng.choice(doctors)["id"], now - timedelta(minutes=rng.randint(200, 300)), None, nurse1_id)
    for k in range(6):
        arrived = now - timedelta(days=rng.randint(1, 6), hours=rng.randint(0, 5))
        add_case(None, "Walk-in patient", rng.randint(2, 5), WALK_INS[7 + k % 2], "closed",
                 rng.choice(doctors)["id"], arrived, arrived + timedelta(hours=rng.randint(1, 3)), nurse1_id)

    low_supplies = []
    for name, unit, stock, reorder in SUPPLIES:
        cur.execute("insert into supply (name, unit, stock_qty, reorder_level) values (%s, %s, %s, %s)",
                    (name, unit, stock, reorder))
        if stock <= reorder:
            low_supplies.append((name, unit, stock, reorder))

    for staff_id in [admin_id, reception1_id, reception2_id, nurse1_id, nurse2_id, pharmacist_id]:
        for days in range(1, 8):
            day = today - timedelta(days=days)
            check_in = datetime.combine(day, time(7, 45)) + timedelta(minutes=rng.randint(0, 35))
            check_out = datetime.combine(day, time(16, 0)) + timedelta(minutes=rng.randint(0, 90))
            cur.execute("insert into attendance (staff_id, work_date, check_in, check_out) "
                        "values (%s, %s, %s, %s)", (staff_id, day, check_in, check_out))
    cur.execute("insert into attendance (staff_id, work_date, check_in) "
                "values (%s, current_date, now() - interval '30 minutes')", (nurse2_id,))

    def notify(column, user_id, kind, message, link, read=False):
        cur.execute(
            f"insert into notification ({column}, kind, message, link, read_at) "
            f"values (%s, %s, %s, %s, {'now()' if read else 'null'})", (user_id, kind, message, link))

    stamp = today.strftime("%d.%m")
    notify("patient_id", patient_ids[0], "booked", f"Your visit on {stamp} was booked", "/patient/")
    notify("patient_id", patient_ids[0], "completed", "Your visit is complete, see your history",
           "/patient/history", read=True)
    notify("doctor_id", doctors[0]["id"], "booked", f"{patient_names[10]} booked {stamp} 10:30", "/doctor/")
    notify("doctor_id", doctors[0]["id"], "booked", f"{patient_names[11]} booked {stamp} 11:30", "/doctor/")
    complaint, name = severity_one
    notify("staff_id", nurse1_id, "emergency", f"Severity 1: {complaint}, {name}", "/emergency/")
    for name, unit, stock, reorder in low_supplies:
        notify("staff_id", pharmacist_id, "low_stock",
               f"{name} is running low: {stock} {unit} left (reorder level {reorder})", "/pharmacy/supplies")


def main():
    password_hash = generate_password_hash("password123")
    today = date.today()
    now = datetime.now().time()

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                truncate audit_log, notification, attendance, emergency_case, admission, bed,
                         supply, prescription, diagnosis, appointment, medicine,
                         patient, doctor, room, staff, department
                restart identity cascade
            """)

            staff_ids = []
            for full_name, email, role, is_active in [
                ("Main Admin", "admin@hospital.uz", "admin", True),
                ("Malika Rakhimova", "reception1@hospital.uz", "receptionist", True),
                ("Aziz Tursunov", "reception2@hospital.uz", "receptionist", True),
                ("Nodira Yusupova", "nurse1@hospital.uz", "nurse", True),
                ("Dilfuza Karimova", "nurse2@hospital.uz", "nurse", True),
                ("Bahodir Saidov", "pharmacist1@hospital.uz", "pharmacist", True),
                ("Zarina Ergasheva", "nurse3@hospital.uz", "nurse", False),
            ]:
                cur.execute(
                    "insert into staff (full_name, email, role, phone, hired_on, is_active, password_hash) "
                    "values (%s, %s, %s, %s, %s, %s, %s) returning staff_id",
                    (full_name, email, role, "+99871" + "".join(rng.choices("0123456789", k=7)),
                     today - timedelta(days=rng.randint(365, 365 * 8)), is_active, password_hash),
                )
                staff_ids.append(cur.fetchone()["staff_id"])

            departments = []
            for name, floor, specialization, diagnoses in DEPARTMENTS:
                cur.execute(
                    "insert into department (name, floor, phone) "
                    "values (%s, %s, %s) returning department_id",
                    (name, floor, fake.numerify("+99871#######")),
                )
                departments.append((cur.fetchone()["department_id"], specialization, diagnoses))

            floor_count = {}

            def add_room(department_index, prefix, room_type):
                floor = DEPARTMENTS[department_index][1]
                floor_count[floor] = floor_count.get(floor, 0) + 1
                cur.execute(
                    "insert into room (department_id, room_no, room_type) values (%s, %s, %s) "
                    "returning room_id",
                    (departments[department_index][0], f"{prefix}-{floor}{floor_count[floor]:02d}", room_type))
                return cur.fetchone()["room_id"]

            for index in range(len(departments)):
                add_room(index, "P", "procedure")

            wards = []
            for number, index in enumerate([0, 2, 3, 5], start=1):
                cur.execute(
                    "insert into room (department_id, room_no, room_type) values (%s, %s, 'ward') "
                    "returning room_id", (departments[index][0], f"W-{number}"))
                wards.append({"room_id": cur.fetchone()["room_id"], "department_id": departments[index][0]})

            doctors = []
            for i in range(15):
                department_id, specialization, diagnoses = departments[i % len(departments)]
                start_hour = random.choice([8, 9, 10])
                room_id = add_room(i % len(departments), "C", "consultation")
                cur.execute(
                    "insert into doctor (department_id, room_id, full_name, specialization, email, "
                    "work_start, work_end, password_hash) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s) returning doctor_id",
                    (department_id, room_id, "Dr. " + clean_name(), specialization,
                     f"doctor{i + 1}@hospital.uz", time(start_hour, 0), time(start_hour + 8, 0),
                     password_hash),
                )
                doctors.append({"id": cur.fetchone()["doctor_id"], "start_hour": start_hour,
                                "diagnoses": diagnoses, "department_id": department_id})

            # spare consultation rooms, so the admin can give a room to a new doctor
            for index in range(len(departments)):
                for _ in range(2):
                    add_room(index, "C", "consultation")

            patient_ids = []
            patient_names = []
            for i in range(200):
                name = clean_name()
                cur.execute(
                    "insert into patient (registered_by, full_name, birth_date, gender, "
                    "phone, email, password_hash) "
                    "values (%s, %s, %s, %s, %s, %s, %s) returning patient_id",
                    (random.choice(staff_ids[1:3] + [None]), name,
                     fake.date_of_birth(minimum_age=1, maximum_age=90),
                     random.choice(["M", "F"]), fake.numerify("+99890#######"),
                     f"patient{i + 1}@mail.uz", password_hash),
                )
                patient_ids.append(cur.fetchone()["patient_id"])
                patient_names.append(name)

            medicines = {}
            for name, form in MEDICINES:
                stock = LOW_STOCK.get(name, random.randint(25, 300))
                cur.execute(
                    "insert into medicine (name, form, stock_qty, unit_price) "
                    "values (%s, %s, %s, %s) returning medicine_id",
                    (name, form, stock, random.randint(5, 120) * 1000),
                )
                medicines[name] = (cur.fetchone()["medicine_id"], form)

            used = set()

            def visit(patient_id, doctor, appt_date, appt_time, status):
                used.add((doctor["id"], appt_date, appt_time))
                add_visit(cur, patient_id, doctor, appt_date, appt_time, status, medicines)

            demo_doctor = doctors[0]
            for index, appt_time in enumerate(work_slots(demo_doctor)[1::2][:7]):
                # the last visits stay booked even late in the day, so the demo always has a queue
                status = "completed" if appt_time < now and index < 2 else "booked"
                visit(random.choice(patient_ids[1:]), demo_doctor, today, appt_time, status)

            demo_patient = patient_ids[0]
            for days, doctor in [(-40, doctors[0]), (-21, doctors[5]), (-6, doctors[1])]:
                visit(demo_patient, doctor, today + timedelta(days=days), work_slots(doctor)[2], "completed")
            for days, doctor in [(2, doctors[0]), (5, doctors[4])]:
                visit(demo_patient, doctor, today + timedelta(days=days), work_slots(doctor)[4], "booked")

            created = 0
            while created < 400:
                doctor = random.choice(doctors)
                appt_date = today + timedelta(days=random.randint(-60, 14))
                appt_time = random.choice(work_slots(doctor))
                if (doctor["id"], appt_date, appt_time) in used:
                    continue
                if appt_date < today or (appt_date == today and appt_time < now):
                    status = "completed" if random.random() < 0.85 else "cancelled"
                else:
                    status = "booked" if random.random() < 0.9 else "cancelled"
                visit(random.choice(patient_ids), doctor, appt_date, appt_time, status)
                created += 1

            seed_hospital(cur, today, doctors, wards, patient_ids, patient_names, staff_ids)

    print("Seed done: 7 staff, 6 departments, 37 rooms, 15 doctors, 200 patients, 40 medicines, "
          f"{created + 12} appointments, 20 beds, 27 admissions, 13 emergency cases, "
          "15 supplies, attendance and notifications")


if __name__ == "__main__":
    main()
