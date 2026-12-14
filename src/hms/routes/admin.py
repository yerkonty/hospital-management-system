from datetime import date

from flask import Blueprint, render_template, request

from hms import indexes
from hms.queries_beds import occupancy
from hms.access import require_role
from hms.audit import audit_actions, recent_audit
from hms.ds.min_heap import MinHeap
from hms.queries import (admin_kpis, appointments_per_day, appointments_today, doctor_workload,
                         emergency_waiting_by_severity, visits_per_department)
from hms.routes.emergency import SEVERITY
from hms.queries_pharmacy import low_supply_count
from hms.routes.pharmacy import LOW_STOCK

bp = Blueprint("admin", __name__, url_prefix="/admin")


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
    per_day = appointments_per_day(14)
    return render_template("admin_home.html", month=date.today(), kpis=admin_kpis(),
                           by_department=by_department,
                           max_visits=max([row["visits"] for row in by_department] or [1]),
                           per_day=per_day, max_day=max([row["visits"] for row in per_day] or [0]) or 1,
                           today_list=appointments_today(), severity=SEVERITY,
                           emergency=emergency_waiting_by_severity(),
                           lowest=lowest, low_count=low_count, low_limit=LOW_STOCK,
                           workload=doctor_workload(), beds=occupancy(), low_supplies=low_supply_count(),
                           audit_rows=recent_audit(limit=8))


@bp.route("/audit")
def audit():
    require_role("admin")
    action = request.args.get("action") or None
    return render_template("audit.html", rows=recent_audit(action), actions=audit_actions(),
                           action=action)
