from datetime import date

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from hms import indexes
from hms.queries_beds import occupancy
from hms.access import require_role
from hms.audit import audit_actions, recent_audit
from hms.ds.min_heap import MinHeap
from hms.queries import add_medicine, doctor_workload, month_stats, update_stock, visits_per_department

bp = Blueprint("admin", __name__, url_prefix="/admin")

LOW_STOCK = 20
FORMS = ["tablet", "capsule", "syrup", "drops", "inhaler", "injection", "gel", "cream"]


def running_out(k=5):
    # min-heap keyed by stock: the smallest stock is always at the root.
    # building it is O(n log n), then each of the k pops is O(log n).
    heap = MinHeap()
    for medicine_id, medicine in indexes.medicines.items():
        heap.push(medicine["stock_qty"], medicine)
    lowest = []
    while not heap.is_empty() and len(lowest) < k:
        lowest.append(heap.pop()[1])
    low_count = sum(1 for _, m in indexes.medicines.items() if m["stock_qty"] < LOW_STOCK)
    return lowest, low_count


@bp.route("/")
def home():
    require_role("admin")
    this_month = date.today().strftime("%Y-%m")
    by_department = [row for row in visits_per_department() if row["month"] == this_month]
    by_department.sort(key=lambda row: row["visits"], reverse=True)
    lowest, low_count = running_out()
    return render_template("admin_home.html", stats=month_stats(), month=date.today(),
                           by_department=by_department,
                           max_visits=max([row["visits"] for row in by_department] or [1]),
                           lowest=lowest, low_count=low_count, low_limit=LOW_STOCK,
                           workload=doctor_workload(), beds=occupancy())


@bp.route("/audit")
def audit():
    require_role("admin")
    action = request.args.get("action") or None
    return render_template("audit.html", rows=recent_audit(action), actions=audit_actions(),
                           action=action)


@bp.route("/medicines")
def medicines():
    require_role("admin")
    text = request.args.get("q", "").strip()
    only_low = request.args.get("low") == "1"
    if text:
        rows = indexes.search_medicines(text, limit=100)
    else:
        rows = sorted((m for _, m in indexes.medicines.items()), key=lambda m: m["name"])
    if only_low:
        rows = [m for m in rows if m["stock_qty"] < LOW_STOCK]
    return render_template("medicines.html", medicines=rows, q=text, only_low=only_low,
                           total=len(indexes.medicines), low_limit=LOW_STOCK, forms=FORMS)


@bp.route("/medicines/<int:medicine_id>/stock", methods=["POST"])
def set_stock(medicine_id):
    require_role("admin")
    medicine = indexes.medicines.get(medicine_id)
    if medicine is None:
        abort(404)
    try:
        new_stock = int(request.form["stock_qty"])
        stock = update_stock(medicine_id, new_stock)
    except ValueError:
        flash("Stock must be a whole number")
    except psycopg.errors.CheckViolation:
        flash("Stock cannot be negative (database check stock_qty >= 0)")
    else:
        medicine["stock_qty"] = stock
        flash(f"{medicine['name']}: stock is now {stock}", "success")
    return redirect(request.form.get("back") or url_for("admin.medicines"))


@bp.route("/medicines/new", methods=["POST"])
def new_medicine():
    require_role("admin")
    name = request.form.get("name", "").strip()
    form = request.form.get("form", "")
    try:
        stock = int(request.form.get("stock_qty", "0"))
        price = float(request.form.get("unit_price", "0"))
    except ValueError:
        flash("Stock and price must be numbers")
        return redirect(url_for("admin.medicines"))
    if not name or form not in FORMS:
        flash("Enter a name and choose a form")
        return redirect(url_for("admin.medicines"))
    try:
        row = add_medicine(name, form, stock, price)
    except psycopg.errors.UniqueViolation:
        flash(f"{name} already exists")
    except psycopg.errors.CheckViolation:
        flash("Stock and price cannot be negative")
    else:
        indexes.add_medicine(row)
        flash(f"{row['name']} added", "success")
        return redirect(url_for("admin.medicines", q=row["name"]))
    return redirect(url_for("admin.medicines"))
