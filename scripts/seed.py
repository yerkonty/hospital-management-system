import random
from datetime import date, time, timedelta

from faker import Faker
from werkzeug.security import generate_password_hash

from hms.db import get_conn

fake=Faker()

Faker.seed(42)
random.seed(42)

departments = [
    ("Cardiology", 2, "Cardiologist"),
    ("Neurology", 3, "Neurologist"),
    ("Pediatrics", 1, "Pediatrician"),
    ("Orthopedics", 2, "Orthopedist"),
    ("Dermatology", 1, "Dermatologist"),
    ("Therapy", 1, "General practitioner"),
]

medicines = [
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

diagnosis_texts = [
    "Hypertension", "Migraine", "Acute bronchitis", "Type 2 diabetes",
    "Gastritis", "Allergic rhinitis", "Lower back pain", "Dermatitis",
    "Influenza", "Anxiety disorder", "Arrhythmia", "Knee sprain",
]

password_hash=generate_password_hash("password123")
today=date.today()

with get_conn() as conn:
    with conn.cursor() as cur:
        cur.execute("""
            truncate prescription, diagnosis, appointment, medicine,
                     patient, doctor, staff, department
            restart identity cascade
        """)

        staff_ids=[]
        for full_name, email, role in [
            ("Main Admin", "admin@hospital.uz", "admin"),
            ("Reception One", "reception1@hospital.uz", "receptionist"),
            ("Reception Two", "reception2@hospital.uz", "receptionist"),
        ]:
            cur.execute(
                "insert into staff (full_name, email, role, password_hash) "
                "values (%s, %s, %s, %s) returning staff_id",
                (full_name, email, role, password_hash),
            )
            staff_ids.append(cur.fetchone()["staff_id"])

        department_info = []
        for name, floor, specialization in departments:
            cur.execute(
                "insert into department (name, floor, phone) "
                "values (%s, %s, %s) returning department_id",
                (name, floor, fake.numerify("+99871#######")),
            )
            department_info.append((cur.fetchone()["department_id"], specialization))

        doctors = []
        for i in range(15):
            department_id, specialization = department_info[i % len(department_info)]
            start_hour = random.choice([8, 9, 10])
            work_start = time(start_hour, 0)
            work_end = time(start_hour + 8, 0)
            cur.execute(
                "insert into doctor (department_id, full_name, specialization, email, "
                "work_start, work_end, password_hash) "
                "values (%s, %s, %s, %s, %s, %s, %s) returning doctor_id",
                (department_id, "Dr. " + fake.name(), specialization,
                 f"doctor{i + 1}@hospital.uz", work_start, work_end, password_hash),
            )
            doctors.append((cur.fetchone()["doctor_id"], start_hour))

        patient_ids = []
        for i in range(200):
            cur.execute(
                "insert into patient (registered_by, full_name, birth_date, gender, "
                "phone, email, password_hash) "
                "values (%s, %s, %s, %s, %s, %s, %s) returning patient_id",
                (random.choice(staff_ids + [None]), fake.name(),
                 fake.date_of_birth(minimum_age=1, maximum_age=90),
                 random.choice(["M", "F"]), fake.numerify("+99890#######"),
                 f"patient{i + 1}@mail.uz", password_hash),
            )
            patient_ids.append(cur.fetchone()["patient_id"])

        medicine_ids = []
        for name, form in medicines:
            cur.execute(
                "insert into medicine (name, form, stock_qty, unit_price) "
                "values (%s, %s, %s, %s) returning medicine_id",
                (name, form, random.randint(0, 300), round(random.uniform(1, 50), 2)),
            )
            medicine_ids.append(cur.fetchone()["medicine_id"])

        used_slots = set()
        created = 0
        while created < 400:
            doctor_id, start_hour = random.choice(doctors)
            appt_date = today + timedelta(days=random.randint(-60, 14))
            appt_time = time(random.randint(start_hour, start_hour + 7), random.choice([0, 30]))

            slot = (doctor_id, appt_date, appt_time)
            if slot in used_slots:
                continue
            used_slots.add(slot)

            if appt_date < today:
                status = "completed" if random.random() < 0.85 else "cancelled"
            else:
                status = "booked" if random.random() < 0.9 else "cancelled"

            cur.execute(
                "insert into appointment (patient_id, doctor_id, appt_date, appt_time, "
                "status, reason) values (%s, %s, %s, %s, %s, %s) returning appointment_id",
                (random.choice(patient_ids), doctor_id, appt_date, appt_time,
                 status, fake.sentence(nb_words=4)),
            )
            appointment_id = cur.fetchone()["appointment_id"]
            created += 1

            if status == "completed":
                cur.execute(
                    "insert into diagnosis (appointment_id, diagnosis_text, report_date) "
                    "values (%s, %s, %s) returning diagnosis_id",
                    (appointment_id, random.choice(diagnosis_texts), appt_date),
                )
                diagnosis_id = cur.fetchone()["diagnosis_id"]

                for medicine_id in random.sample(medicine_ids, random.randint(1, 3)):
                    cur.execute(
                        "insert into prescription (diagnosis_id, medicine_id, dosage, "
                        "duration_days) values (%s, %s, %s, %s)",
                        (diagnosis_id, medicine_id,
                         random.choice(["1 tablet 2x a day", "1 tablet 3x a day", "5 ml 2x a day"]),
                         random.randint(3, 14)),
                    )

print("Seed done: 3 staff, 6 departments, 15 doctors, 200 patients, 40 medicines, 400 appointments")