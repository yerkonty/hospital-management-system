import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from hms import indexes, queries_pharmacy as pharmacy
from hms.access import require_role
from hms.audit import audit
from hms.queries import add_medicine, update_stock

bp = Blueprint("pharmacy", __name__, url_prefix="/pharmacy")

LOW_STOCK = 20
FORMS = ["tablet", "capsule", "syrup", "drops", "inhaler", "injection", "gel", "cream"]


@bp.route("/")
def home():
    require_role("pharmacist", "admin")
    return redirect(url_for("pharmacy.medicines"))


@bp.route("/medicines")
def medicines():
    require_role("pharmacist", "admin")
    text = request.args.get("q", "").strip()
    only_low = request.args.get("low") == "1"
    if text:
        rows = indexes.search_medicines(text, limit=100)
    else:
        rows = sorted((m for _, m in indexes.medicines.items()), key=lambda m: m["name"])
    everything = [m for _, m in indexes.medicines.items()]
    counts = {"out": sum(1 for m in everything if m["stock_qty"] == 0),
              "low": sum(1 for m in everything if 0 < m["stock_qty"] < LOW_STOCK)}
    if only_low:
        rows = [m for m in rows if m["stock_qty"] < LOW_STOCK]
    return render_template("medicines.html", medicines=rows, q=text, only_low=only_low,
                           total=len(everything), counts=counts, low_limit=LOW_STOCK, forms=FORMS)


@bp.route("/medicines/<int:medicine_id>/stock", methods=["POST"])
def set_stock(medicine_id):
    require_role("pharmacist", "admin")
    medicine = indexes.medicines.get(medicine_id)
    if medicine is None:
        abort(404)
    old_stock = medicine["stock_qty"]
    try:
        new_stock = int(request.form["stock_qty"])
        stock = update_stock(medicine_id, new_stock)
    except ValueError:
        flash("Stock must be a whole number")
    except psycopg.errors.CheckViolation:
        flash("Stock cannot be negative (database check stock_qty >= 0)")
    else:
        medicine["stock_qty"] = stock
        audit("stock_changed", "medicine", medicine_id, f"{old_stock} -> {stock}")
        flash(f"{medicine['name']}: stock is now {stock}", "success")
    return redirect(request.form.get("back") or url_for("pharmacy.medicines"))


@bp.route("/medicines/new", methods=["POST"])
def new_medicine():
    require_role("pharmacist", "admin")
    name = request.form.get("name", "").strip()
    form = request.form.get("form", "")
    try:
        stock = int(request.form.get("stock_qty", "0"))
        price = float(request.form.get("unit_price", "0"))
    except ValueError:
        flash("Stock and price must be numbers")
        return redirect(url_for("pharmacy.medicines"))
    if not name or form not in FORMS:
        flash("Enter a name and choose a form")
        return redirect(url_for("pharmacy.medicines"))
    try:
        row = add_medicine(name, form, stock, price)
    except psycopg.errors.UniqueViolation:
        flash(f"{name} already exists")
    except psycopg.errors.CheckViolation:
        flash("Stock and price cannot be negative")
    else:
        indexes.add_medicine(row)
        audit("medicine_created", "medicine", row["medicine_id"], f"{row['name']} {row['stock_qty']}")
        flash(f"{row['name']} added", "success")
        return redirect(url_for("pharmacy.medicines", q=row["name"]))
    return redirect(url_for("pharmacy.medicines"))


@bp.route("/supplies")
def supplies():
    require_role("pharmacist", "admin")
    only_low = request.args.get("low") == "1"
    rows = pharmacy.all_supplies()
    low_count = sum(1 for s in rows if s["is_low"])
    total = len(rows)
    if only_low:
        rows = [s for s in rows if s["is_low"]]
    return render_template("supplies.html", supplies=rows, only_low=only_low, total=total,
                           low_count=low_count)


@bp.route("/supplies/new", methods=["POST"])
def new_supply():
    require_role("pharmacist")
    name = request.form.get("name", "").strip()
    unit = request.form.get("unit", "").strip()
    try:
        stock = int(request.form.get("stock_qty", "0"))
        reorder = int(request.form.get("reorder_level", "10"))
    except ValueError:
        flash("Stock and reorder level must be whole numbers")
        return redirect(url_for("pharmacy.supplies"))
    if not name or not unit:
        flash("Enter a name and a unit")
        return redirect(url_for("pharmacy.supplies"))
    try:
        row = pharmacy.add_supply(name, unit, stock, reorder)
    except psycopg.errors.UniqueViolation:
        flash(f"{name} already exists")
    except psycopg.errors.CheckViolation:
        flash("Stock and reorder level cannot be negative")
    else:
        audit("supply_created", "supply", row["supply_id"], f"{row['name']} {stock}")
        flash(f"{row['name']} added", "success")
    return redirect(url_for("pharmacy.supplies"))


@bp.route("/supplies/<int:supply_id>/adjust", methods=["POST"])
def adjust_supply(supply_id):
    require_role("pharmacist")
    supply = pharmacy.supply_row(supply_id)
    if supply is None:
        abort(404)
    receive = request.form.get("op") == "receive"
    try:
        amount = int(request.form["amount"])
        if amount <= 0:
            raise ValueError
        delta = amount if receive else -amount
        row = pharmacy.adjust_supply(supply_id, delta)
    except ValueError:
        flash("Enter a whole number above zero")
    except psycopg.errors.CheckViolation:
        flash(f"Not enough {supply['name']} in stock")
    else:
        audit("supply_received" if receive else "supply_used", "supply", supply_id, f"{delta:+d}")
        flash(f"{row['name']}: {row['stock_qty']} {row['unit']} in stock", "success")
    return redirect(request.form.get("back") or url_for("pharmacy.supplies"))


@bp.route("/supplies/<int:supply_id>/reorder", methods=["POST"])
def set_reorder(supply_id):
    require_role("pharmacist")
    try:
        level = int(request.form["reorder_level"])
        row = pharmacy.set_reorder_level(supply_id, level)
    except ValueError:
        flash("Reorder level must be a whole number")
    except psycopg.errors.CheckViolation:
        flash("Reorder level cannot be negative")
    else:
        if row is None:
            abort(404)
        audit("supply_reorder_changed", "supply", supply_id, str(level))
        flash(f"{row['name']}: reorder level is now {level}", "success")
    return redirect(request.form.get("back") or url_for("pharmacy.supplies"))
