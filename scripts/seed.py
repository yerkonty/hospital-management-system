import random
from datetime import date, datetime, time, timedelta

from faker import Faker
from werkzeug.security import generate_password_hash

from hms.db import get_conn

fake = Faker()
Faker.seed(42)
random.seed(42)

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


def main():
    password_hash = generate_password_hash("password123")
    today = date.today()
    now = datetime.now().time()

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                truncate prescription, diagnosis, appointment, medicine,
                         patient, doctor, staff, department
                restart identity cascade
            """)

            staff_ids = []
            for full_name, email, role in [
                ("Main Admin", "admin@hospital.uz", "admin"),
                ("Malika Rakhimova", "reception1@hospital.uz", "receptionist"),
                ("Aziz Tursunov", "reception2@hospital.uz", "receptionist"),
            ]:
                cur.execute(
                    "insert into staff (full_name, email, role, password_hash) "
                    "values (%s, %s, %s, %s) returning staff_id",
                    (full_name, email, role, password_hash),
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

            doctors = []
            for i in range(15):
                department_id, specialization, diagnoses = departments[i % len(departments)]
                start_hour = random.choice([8, 9, 10])
                cur.execute(
                    "insert into doctor (department_id, full_name, specialization, email, "
                    "work_start, work_end, password_hash) "
                    "values (%s, %s, %s, %s, %s, %s, %s) returning doctor_id",
                    (department_id, "Dr. " + clean_name(), specialization,
                     f"doctor{i + 1}@hospital.uz", time(start_hour, 0), time(start_hour + 8, 0),
                     password_hash),
                )
                doctors.append({"id": cur.fetchone()["doctor_id"], "start_hour": start_hour,
                                "diagnoses": diagnoses})

            patient_ids = []
            for i in range(200):
                cur.execute(
                    "insert into patient (registered_by, full_name, birth_date, gender, "
                    "phone, email, password_hash) "
                    "values (%s, %s, %s, %s, %s, %s, %s) returning patient_id",
                    (random.choice(staff_ids[1:] + [None]), clean_name(),
                     fake.date_of_birth(minimum_age=1, maximum_age=90),
                     random.choice(["M", "F"]), fake.numerify("+99890#######"),
                     f"patient{i + 1}@mail.uz", password_hash),
                )
                patient_ids.append(cur.fetchone()["patient_id"])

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
            for appt_time in work_slots(demo_doctor)[1::2][:7]:
                status = "completed" if appt_time < now else "booked"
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

    print("Seed done: 3 staff, 6 departments, 15 doctors, 200 patients, 40 medicines, "
          f"{created + 12} appointments")


if __name__ == "__main__":
    main()
