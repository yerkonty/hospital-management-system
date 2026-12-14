"""Build the two Russian study guides (docs/HMS_Guide_*_RU.pdf) from guide_ds.html and guide_db.html.

Run from anywhere:  python docs/source/build_guides.py
Needs Microsoft Edge (same as the README's PDF recipe). The ERD in the database guide
is generated here as inline SVG and put in place of the <!--ERD--> marker.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

# name -> (x, y, columns); a column starting with "PK " / "FK " is drawn bold
BOXES = {
    "department": (20, 20, ["PK department_id", "name  (unique)", "floor", "phone"]),
    "room": (20, 170, ["PK room_id", "FK department_id", "room_no  (unique)", "room_type  (check)"]),
    "bed": (20, 320, ["PK bed_id", "FK room_id (ward only)", "bed_no"]),
    "admission": (20, 440, ["PK admission_id", "FK patient_id", "FK bed_id", "FK doctor_id", "FK admitted_by", "discharged_at"]),
    "doctor": (280, 20, ["PK doctor_id", "FK department_id", "FK room_id", "email  (unique)", "work_start, work_end"]),
    "appointment": (280, 200, ["PK appointment_id", "FK patient_id", "FK doctor_id", "appt_date, appt_time", "status  (check)"]),
    "patient": (280, 380, ["PK patient_id", "FK registered_by", "email  (unique)", "birth_date, gender", "password_hash"]),
    "emergency_case": (280, 540, ["PK case_id", "FK patient_id (null)", "patient_name", "severity 1..5", "status, FK doctor_id"]),
    "diagnosis": (540, 200, ["PK diagnosis_id", "FK appointment_id  (unique)", "diagnosis_text"]),
    "prescription": (540, 360, ["PK prescription_id", "FK diagnosis_id", "FK medicine_id", "dosage", "duration_days > 0"]),
    "medicine": (540, 540, ["PK medicine_id", "name  (unique)", "stock_qty >= 0", "unit_price"]),
    "staff": (800, 20, ["PK staff_id", "email  (unique)", "role  (check)", "is_active"]),
    "attendance": (800, 170, ["PK attendance_id", "FK staff_id", "work_date", "check_in, check_out"]),
    "notification": (800, 320, ["PK notification_id", "FK patient_id | doctor_id | staff_id", "(exactly one)", "kind, read_at"]),
    "supply": (800, 470, ["PK supply_id", "name  (unique)", "stock_qty, reorder_level"]),
    "audit_log": (800, 590, ["PK audit_id", "actor_*, action  (no FK)", "append-only"]),
}
W, ROW, HEAD = 180, 16, 22


def box_h(cols):
    return HEAD + 6 + ROW * len(cols)


def box(name, x, y, cols):
    h = box_h(cols)
    out = [f'<rect x="{x}" y="{y}" width="{W}" height="{h}" rx="4" fill="#fff" stroke="#0b3d5c" stroke-width="1.4"/>',
           f'<rect x="{x}" y="{y}" width="{W}" height="{HEAD}" rx="4" fill="#0b3d5c"/>',
           f'<text x="{x + 8}" y="{y + 15}" fill="#fff" font-size="12" font-weight="700">{name}</text>']
    for i, col in enumerate(cols):
        weight = "700" if col.startswith(("PK ", "FK ")) else "400"
        color = "#b36200" if col.startswith("FK ") else "#1c2430"
        out.append(f'<text x="{x + 8}" y="{y + HEAD + 15 + i * ROW}" font-size="10.5" font-weight="{weight}" fill="{color}">{col}</text>')
    return "\n".join(out)


def line(x1, y1, x2, y2, a, b, dashed=False):
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    mx1, my1 = x1 + (4 if x2 >= x1 else -14), y1 + (12 if y2 >= y1 else -4)
    mx2, my2 = x2 + (-14 if x2 >= x1 else 4), y2 + (-4 if y2 >= y1 else 12)
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#4a5b6b" stroke-width="1.4"{dash}/>'
            f'<text x="{mx1}" y="{my1}" font-size="11" font-weight="700" fill="#0b7285">{a}</text>'
            f'<text x="{mx2}" y="{my2}" font-size="11" font-weight="700" fill="#0b7285">{b}</text>')


def erd():
    parts = ['<svg viewBox="0 0 1000 750" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">',
             '<rect width="1000" height="750" fill="#fbfcfd" stroke="#d3dbe2"/>']
    for name, (x, y, cols) in BOXES.items():
        parts.append(box(name, x, y, cols))
    L = []
    # department -> doctor, room
    L.append(line(110, 108, 110, 170, "1", "N"))                       # department - room
    L.append(line(200, 55, 280, 55, "1", "N"))                          # department - doctor
    L.append(line(200, 210, 280, 105, "0..1", "1"))                     # room - doctor
    L.append(line(370, 124, 370, 200, "1", "N"))                        # doctor - appointment
    L.append(line(370, 320, 370, 380, "N", "1"))                        # appointment - patient
    L.append(line(460, 250, 540, 250, "1", "0..1"))                     # appointment - diagnosis
    L.append(line(630, 288, 630, 360, "1", "N"))                        # diagnosis - prescription
    L.append(line(630, 464, 630, 540, "N", "1"))                        # prescription - medicine
    L.append(line(110, 258, 110, 320, "1", "N"))                        # room - bed
    L.append(line(110, 392, 110, 440, "1", "N"))                        # bed - admission
    L.append(line(200, 500, 280, 430, "N", "1"))                        # admission - patient
    L.append(line(370, 484, 370, 540, "1", "N"))                        # patient - emergency_case
    L.append(line(890, 108, 890, 170, "1", "N"))                        # staff - attendance
    L.append(line(890, 470, 890, 408, "", "", dashed=True))             # supply - notification (trigger)
    parts.extend(L)
    parts.append('<text x="900" y="455" font-size="10" fill="#b36200" text-anchor="middle">trigger R19</text>')
    # notes
    notes = [
        "M:N patient-doctor = appointment;  M:N diagnosis-medicine = prescription",
        "notification: one of patient / doctor / staff (check num_nonnulls = 1)",
        "doctor.room_id: composite FK (room_id, department_id), R8",
        "staff -> patient (registered_by), staff -> admission (admitted_by),",
        "doctor -> admission, doctor -> emergency_case: FKs not drawn",
    ]
    for i, text in enumerate(notes):
        parts.append(f'<text x="20" y="{684 + i * 12}" font-size="9.5" fill="#5b6773">{text}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def render(src_html, out_pdf):
    uri = src_html.resolve().as_uri()
    subprocess.run([EDGE, "--headless=new", "--no-pdf-header-footer", "--disable-gpu",
                    f"--print-to-pdf={out_pdf}", uri], check=True, capture_output=True, timeout=180)


def main():
    ds = HERE / "guide_ds.html"
    render(ds, DOCS / "HMS_Guide_DataStructures_RU.pdf")

    db_src = (HERE / "guide_db.html").read_text(encoding="utf-8")
    built = HERE / "_guide_db_built.html"
    built.write_text(db_src.replace("<!--ERD-->", erd()), encoding="utf-8")
    try:
        render(built, DOCS / "HMS_Guide_Databases_RU.pdf")
    finally:
        built.unlink(missing_ok=True)
    print("done")


if __name__ == "__main__":
    sys.exit(main())
