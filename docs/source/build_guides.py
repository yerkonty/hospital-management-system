"""Build the two English study guides (docs/HMS_Guide_*_EN.pdf) from guide_ds.html and guide_db.html.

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

# table -> (column in the grid, row in the grid, attribute lines); lines starting with PK / FK are drawn bold
GRID = {
    "department": (0, 0, ["PK department_id", "name  (unique)", "floor", "phone"]),
    "doctor": (1, 0, ["PK doctor_id", "FK department_id", "FK room_id", "email  (unique)", "work_start, work_end"]),
    "appointment": (2, 0, ["PK appointment_id", "FK patient_id", "FK doctor_id", "appt_date, appt_time", "status  (check)"]),
    "diagnosis": (3, 0, ["PK diagnosis_id", "FK appointment_id  (unique)", "diagnosis_text"]),
    "prescription": (4, 0, ["PK prescription_id", "FK diagnosis_id", "FK medicine_id", "dosage", "duration_days > 0"]),
    "medicine": (5, 0, ["PK medicine_id", "name  (unique)", "stock_qty >= 0", "unit_price"]),
    "room": (0, 1, ["PK room_id", "FK department_id", "room_no  (unique)", "room_type  (check)"]),
    "patient": (2, 1, ["PK patient_id", "FK registered_by", "email  (unique)", "birth_date, gender", "password_hash"]),
    "emergency_case": (3, 1, ["PK case_id", "FK patient_id (null)", "patient_name", "severity 1..5", "status, FK doctor_id"]),
    "staff": (4, 1, ["PK staff_id", "email  (unique)", "role  (check)", "is_active"]),
    "attendance": (5, 1, ["PK attendance_id", "FK staff_id", "work_date", "check_in, check_out"]),
    "bed": (0, 2, ["PK bed_id", "FK room_id (ward only)", "bed_no"]),
    "admission": (1, 2, ["PK admission_id", "FK patient_id", "FK bed_id", "FK doctor_id", "FK admitted_by", "discharged_at"]),
    "audit_log": (3, 2, ["PK audit_id", "actor_*, action  (no FK)", "append-only"]),
    "notification": (4, 2, ["PK notification_id", "FK patient_id | doctor_id | staff_id", "(exactly one)", "kind, read_at"]),
    "supply": (5, 2, ["PK supply_id", "name  (unique)", "stock_qty, reorder_level"]),
}
W, ROW, HEAD = 190, 16, 22
X0, Y0, PX, PY = 20, 10, 246, 140


def box_h(cols):
    return HEAD + 6 + ROW * len(cols)


def pos(name):
    c, r, _ = GRID[name]
    return X0 + c * PX, Y0 + r * PY


def box(name):
    x, y = pos(name)
    cols = GRID[name][2]
    h = box_h(cols)
    out = [f'<rect x="{x}" y="{y}" width="{W}" height="{h}" rx="4" fill="#fff" stroke="#0b3d5c" stroke-width="1.4"/>',
           f'<rect x="{x}" y="{y}" width="{W}" height="{HEAD}" rx="4" fill="#0b3d5c"/>',
           f'<text x="{x + 8}" y="{y + 15}" fill="#fff" font-size="12" font-weight="700">{name}</text>']
    for i, col in enumerate(cols):
        weight = "700" if col.startswith(("PK ", "FK ")) else "400"
        color = "#b36200" if col.startswith("FK ") else "#1c2430"
        out.append(f'<text x="{x + 8}" y="{y + HEAD + 15 + i * ROW}" font-size="10.5" font-weight="{weight}" fill="{color}">{col}</text>')
    return "\n".join(out)


def label(x, y, text, anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="11" font-weight="700" fill="#0b7285" text-anchor="{anchor}">{text}</text>'


def hline(a, b, ca, cb, dashed=False):
    """Horizontal link from the right edge of the left table to the left edge of the right table."""
    (ax, ay), (bx, by) = pos(a), pos(b)
    left, right = (a, b) if ax < bx else (b, a)
    (lx, ly) = pos(left)
    (rx, _) = pos(right)
    y = ly + 40
    x1, x2 = lx + W, rx
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    out = f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#4a5b6b" stroke-width="1.4"{dash}/>'
    if ca:
        out += label(x1 + 3, y - 5, ca if left == a else cb)
        out += label(x2 - 3, y - 5, cb if left == a else ca, "end")
    return out


def vline(top, bottom, ct, cb):
    (tx, ty), (bx, by) = pos(top), pos(bottom)
    y1, y2 = ty + box_h(GRID[top][2]), by
    x = tx + W // 2
    return (f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2}" stroke="#4a5b6b" stroke-width="1.4"/>'
            + label(x + 5, y1 + 13, ct) + label(x + 5, y2 - 5, cb))


def diag(a, b, ya, yb, ca, cb):
    """Link from the right edge of a (at height ya) to the left edge of b (at height yb)."""
    (ax, ay), (bx, by) = pos(a), pos(b)
    x1, y1, x2, y2 = ax + W, ay + ya, bx, by + yb
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#4a5b6b" stroke-width="1.4"/>'
            + label(x1 + 3, y1 + (14 if y2 > y1 else -4), ca) + label(x2 - 3, y2 + (-5 if y2 > y1 else 14), cb, "end"))


def erd():
    width = X0 + 5 * PX + W + 20
    height = 478
    parts = [f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">',
             f'<rect width="{width}" height="{height}" fill="#fbfcfd" stroke="#d3dbe2"/>']
    parts += [box(n) for n in GRID]
    parts += [
        hline("department", "doctor", "1", "N"),
        hline("doctor", "appointment", "1", "N"),
        hline("appointment", "diagnosis", "1", "0..1"),
        hline("diagnosis", "prescription", "1", "N"),
        hline("prescription", "medicine", "N", "1"),
        vline("department", "room", "1", "N"),
        diag("room", "doctor", 40, 95, "0..1", "1"),
        vline("appointment", "patient", "N", "1"),
        hline("patient", "emergency_case", "0..1", "N"),
        vline("room", "bed", "1", "N"),
        hline("bed", "admission", "1", "N"),
        diag("admission", "patient", 40, 95, "N", "1"),
        hline("staff", "attendance", "1", "N"),
        hline("supply", "notification", "", "", dashed=True),
        label(1222, 322, "R19", "middle"),
    ]
    notes = [
        "M:N patient-doctor = appointment;  M:N diagnosis-medicine = prescription.  notification: exactly one of patient / doctor / staff.  Dashed: trigger R19 (low stock -> notification).",
        "doctor.room_id: composite FK (room_id, department_id), R8.  Not drawn: staff -> patient (registered_by), staff and doctor -> admission, doctor -> emergency_case.",
    ]
    for i, text in enumerate(notes):
        parts.append(f'<text x="20" y="{446 + i * 14}" font-size="10.5" fill="#5b6773">{text}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def render(src_html, out_pdf):
    uri = src_html.resolve().as_uri()
    subprocess.run([EDGE, "--headless=new", "--no-pdf-header-footer", "--disable-gpu",
                    f"--print-to-pdf={out_pdf}", uri], check=True, capture_output=True, timeout=180)


def main():
    ds = HERE / "guide_ds.html"
    render(ds, DOCS / "HMS_Guide_DataStructures_EN.pdf")

    db_src = (HERE / "guide_db.html").read_text(encoding="utf-8")
    built = HERE / "_guide_db_built.html"
    built.write_text(db_src.replace("<!--ERD-->", erd()), encoding="utf-8")
    try:
        render(built, DOCS / "HMS_Guide_Databases_EN.pdf")
    finally:
        built.unlink(missing_ok=True)
    print("done")


if __name__ == "__main__":
    sys.exit(main())
