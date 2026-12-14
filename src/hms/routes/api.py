from flask import Blueprint, jsonify, request

from hms import indexes
from hms.access import require_role

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.route("/medicines")
def medicines():
    require_role("doctor", "admin", "pharmacist")
    found = indexes.search_medicines(request.args.get("q", ""))
    return jsonify([
        {"id": m["medicine_id"], "name": m["name"], "form": m["form"], "stock": m["stock_qty"]}
        for m in found
    ])


@bp.route("/patients")
def patients():
    require_role("receptionist", "doctor")
    found = indexes.search_patients(request.args.get("q", ""))
    return jsonify([
        {"id": p["patient_id"], "name": p["full_name"], "birth_date": p["birth_date"].isoformat(),
         "phone": p["phone"], "email": p["email"]}
        for p in found
    ])
