"""
routes_coupons.py — Coupon Code System for SapthaEvent

Allows SPOCs and Admins to create discount coupons for events.
Supports percentage and fixed-amount discounts with usage limits.

Blueprint prefix: /coupons
"""
import logging
import datetime
import uuid
import secrets

import re

from flask import Blueprint, abort, flash, redirect, render_template, request, session, jsonify
try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None

from extensions import limiter
from services_payments import WRONG_CODES, was_a_wrong_code
from utils import login_required, role_required

logger = logging.getLogger(__name__)
coupons_bp = Blueprint("coupons", __name__, url_prefix="/coupons")

# What a coupon code may be, so it can be typed and read aloud (UPG-520)
CODE_RE = re.compile(r"[A-Z0-9][A-Z0-9_-]{2,23}")
CODE_HELP = "A coupon code is 3 to 24 letters or digits (dashes and underscores allowed), e.g. EARLY50."


def _number(raw):
    """A finite number from a form or JSON value, else None (no "inf", "nan" or text)."""
    import math
    try:
        n = float(str(raw).strip())
    except (TypeError, ValueError, OverflowError):
        return None
    return n if math.isfinite(n) and abs(n) <= 1e9 else None


def _db():
    from app import db
    return db


ADMIN_ROLES = ("SuperAdmin", "Super Admin", "Admin", "UniversityAdmin")


def _event_owned(event_id):
    """The event, when the signed-in user runs it or is an admin (UPG-505, QA Q-15).
    Returns (event, None), or (None, status) with 404 or 403."""
    db = _db()
    doc = db.collection("events").document(event_id).get() if event_id else None
    if not doc or not doc.exists:
        return None, 404
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if session.get("role") in ADMIN_ROLES:
        return ev, None
    from services_permission import can
    if not can(session, "edit_event", ev, db=db):
        return None, 403
    return ev, None


def _coupons_for(event_id):
    rows = []
    for doc in _db().collection("coupons").where("event_id", "==", event_id).stream():
        c = dict(doc.to_dict() or {}, id=doc.id)
        c["usage_pct"] = round(c.get("current_uses", 0) / max(c.get("max_uses", 1), 1) * 100, 1)
        rows.append(c)
    return sorted(rows, key=lambda c: str(c.get("created_at") or ""), reverse=True)


def _generate_code(length: int = 8) -> str:
    """Generate a random coupon code like 'SAPTHA-X7K9'."""
    chars = secrets.token_hex(length // 2).upper()
    return f"SAPTHA-{chars}"


@coupons_bp.route("/create", methods=["POST"])
@role_required(["ClubSPOC", "Admin", "SuperAdmin"])
def create_coupon():
    """Create a new coupon code.

    Body: { event_id, discount_type, discount_value, max_uses, code?, valid_from?, valid_until? }
    """
    db = _db()
    data = request.get_json(silent=True) or {}

    event_id = data.get("event_id")
    if not event_id:
        return jsonify({"error": "event_id is required"}), 400
    _ev, denied = _event_owned(event_id)
    if denied:
        return jsonify({"error": "You can only add coupons to your own events"}), denied

    discount_type = data.get("discount_type", "percentage")
    if discount_type not in ("percentage", "fixed"):
        return jsonify({"error": "discount_type must be 'percentage' or 'fixed'"}), 400

    discount_value = _number(data.get("discount_value", 0))
    if discount_value is None or discount_value <= 0:
        return jsonify({"error": "discount_value must be positive"}), 400
    if discount_type == "percentage" and discount_value > 100:
        return jsonify({"error": "Percentage discount cannot exceed 100%"}), 400
    max_uses = _number(data.get("max_uses", 50))
    if max_uses is None or max_uses < 1 or max_uses != int(max_uses):
        return jsonify({"error": "max_uses must be a whole number of at least 1"}), 400

    code = (data.get("code") or _generate_code()).upper().strip()
    if not CODE_RE.fullmatch(code):
        return jsonify({"error": CODE_HELP}), 400

    # Check uniqueness
    existing = (
        db.collection("coupons")
        .where(filter=FieldFilter("code", "==", code))
        .where(filter=FieldFilter("event_id", "==", event_id))
        .limit(1)
        .stream()
    )
    if any(True for _ in existing):
        return jsonify({"error": f"Coupon code '{code}' already exists for this event"}), 409

    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    coupon_id = str(uuid.uuid4())
    coupon_data = {
        "id": coupon_id,
        "code": code,
        "event_id": event_id,
        "discount_type": discount_type,
        "discount_value": discount_value,
        "max_uses": int(max_uses),
        "current_uses": 0,
        "valid_from": data.get("valid_from", now),
        "valid_until": data.get("valid_until", ""),
        "is_active": True,
        "created_by": session.get("user_id", ""),
        "created_at": now,
    }
    db.collection("coupons").document(coupon_id).set(coupon_data)

    return jsonify({"message": "Coupon created", "coupon": coupon_data}), 201


@coupons_bp.route("/validate", methods=["POST"])
@limiter.limit(WRONG_CODES, deduct_when=was_a_wrong_code)
@login_required
def validate_coupon():
    """Validate a coupon code and return discount amount.

    Body: { code, event_id, original_amount }
    """
    db = _db()
    data = request.get_json(silent=True) or {}
    code = str(data.get("code") or "").upper().strip()
    event_id = str(data.get("event_id") or "")
    original_amount = _number(data.get("original_amount") or 0)

    if not code or not event_id or original_amount is None:
        return jsonify({"valid": False, "error": "Code and event_id required"}), 400

    # Same rules the server applies when it prices an order (BLK-03)
    from services_payments import coupon_discount, find_valid_coupon
    coupon, error = find_valid_coupon(db, code, event_id)
    if not coupon:
        return jsonify({"valid": False, "error": error})

    discount = coupon_discount(coupon, original_amount)
    final_amount = max(0, original_amount - discount)

    return jsonify({
        "valid": True,
        "code": code,
        "discount_type": coupon["discount_type"],
        "discount_value": coupon["discount_value"],
        "discount_amount": discount,
        "original_amount": original_amount,
        "final_amount": final_amount,
    })


@coupons_bp.route("/apply", methods=["POST"])
@login_required
def apply_coupon():
    """Count one use of a coupon by hand, for the event's own staff. A payment
    counts its use itself (routes_payment), so nobody else needs this (UPG-851)."""
    db = _db()
    data = request.get_json(silent=True) or {}
    code = str(data.get("code") or "").upper().strip()
    event_id = str(data.get("event_id") or "")
    _ev, denied = _event_owned(event_id)
    if denied:
        return jsonify({"applied": False, "error": "Not your event"}), denied

    for doc in (
        db.collection("coupons")
        .where(filter=FieldFilter("code", "==", code))
        .where(filter=FieldFilter("event_id", "==", event_id))
        .limit(1)
        .stream()
    ):
        try:
            from google.cloud.firestore_v1 import Increment
        except Exception:
            google = None
        db.collection("coupons").document(doc.id).update({
            "current_uses": Increment(1),
        })
        return jsonify({"applied": True})

    return jsonify({"applied": False, "error": "Coupon not found"}), 404


@coupons_bp.route("/list/<event_id>", methods=["GET"])
@role_required(["ClubSPOC", "Admin", "SuperAdmin"])
def list_coupons(event_id):
    """List all coupons for an event."""
    db = _db()
    _ev, denied = _event_owned(event_id)
    if denied:
        return jsonify({"error": "Not your event"}), denied
    coupons = []
    for doc in (
        db.collection("coupons")
        .where(filter=FieldFilter("event_id", "==", event_id))
        .stream()
    ):
        c = doc.to_dict()
        c["id"] = doc.id
        c["usage_pct"] = round(c.get("current_uses", 0) / max(c.get("max_uses", 1), 1) * 100, 1)
        coupons.append(c)

    return jsonify({"coupons": coupons, "total": len(coupons)})


@coupons_bp.route("/<coupon_id>/deactivate", methods=["PUT"])
@role_required(["ClubSPOC", "Admin", "SuperAdmin"])
def deactivate_coupon(coupon_id):
    """Deactivate a coupon."""
    db = _db()
    doc = db.collection("coupons").document(coupon_id).get()
    if not doc.exists:
        return jsonify({"error": "Coupon not found"}), 404
    _ev, denied = _event_owned((doc.to_dict() or {}).get("event_id"))
    if denied:
        return jsonify({"error": "Not your event"}), denied
    try:
        db.collection("coupons").document(coupon_id).update({"is_active": False})
        return jsonify({"message": "Coupon deactivated"})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@coupons_bp.route("/analytics/<event_id>", methods=["GET"])
@role_required(["ClubSPOC", "Admin", "SuperAdmin"])
def coupon_analytics(event_id):
    """Get coupon usage analytics for an event."""
    db = _db()
    _ev, denied = _event_owned(event_id)
    if denied:
        return jsonify({"error": "Not your event"}), denied
    coupons = []
    total_discount = 0
    total_uses = 0

    for doc in (
        db.collection("coupons")
        .where(filter=FieldFilter("event_id", "==", event_id))
        .stream()
    ):
        c = doc.to_dict()
        uses = c.get("current_uses", 0)
        discount_per_use = c.get("discount_value", 0)
        if c.get("discount_type") == "fixed":
            total_discount += discount_per_use * uses
        total_uses += uses
        coupons.append({
            "code": c.get("code"),
            "type": c.get("discount_type"),
            "value": discount_per_use,
            "uses": uses,
            "max_uses": c.get("max_uses", 0),
            "is_active": c.get("is_active", False),
        })

    return jsonify({
        "event_id": event_id,
        "total_coupons": len(coupons),
        "total_uses": total_uses,
        "estimated_discount_given": total_discount,
        "coupons": coupons,
    })


# ──────────────────────────────────────────
# Coupon screen for organisers (UPG-505)
# ──────────────────────────────────────────
@coupons_bp.route("/event/<event_id>", methods=["GET"])
@login_required
def manage(event_id):
    ev, denied = _event_owned(event_id)
    if denied:
        abort(denied)
    return render_template("coupons/manage.html", ev=ev, coupons=_coupons_for(event_id))


@coupons_bp.route("/event/<event_id>/new", methods=["POST"])
@login_required
def manage_create(event_id):
    ev, denied = _event_owned(event_id)
    if denied:
        abort(denied)
    f = request.form
    kind = f.get("discount_type") if f.get("discount_type") in ("percentage", "fixed") else "percentage"
    value = _number(f.get("discount_value") or 0) or 0
    uses = _number(f.get("max_uses") or 50)
    max_uses = int(uses) if uses is not None and uses == int(uses) else 0
    code = (f.get("code") or "").upper().strip() or _generate_code()
    if value <= 0 or (kind == "percentage" and value > 100):
        flash("Enter a discount above zero (at most 100%).", "warning")
    elif max_uses < 1:
        flash("Allow at least one use, as a whole number.", "warning")
    elif not CODE_RE.fullmatch(code):
        flash(CODE_HELP, "warning")
    elif any(c.get("code") == code for c in _coupons_for(event_id)):
        flash(f"{code} already exists for this event.", "warning")
    else:
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        cid = str(uuid.uuid4())
        _db().collection("coupons").document(cid).set({
            "id": cid, "code": code, "event_id": event_id, "discount_type": kind,
            "discount_value": value, "max_uses": max_uses, "current_uses": 0,
            "valid_from": now, "valid_until": (f.get("valid_until") or "").strip(),
            "is_active": True, "created_by": session.get("user_id", ""), "created_at": now,
        })
        flash(f"Coupon {code} created.", "success")
    return redirect(f"/coupons/event/{event_id}")


@coupons_bp.route("/event/<event_id>/<coupon_id>/off", methods=["POST"])
@login_required
def manage_off(event_id, coupon_id):
    ev, denied = _event_owned(event_id)
    if denied:
        abort(denied)
    doc = _db().collection("coupons").document(coupon_id).get()
    if not doc.exists or (doc.to_dict() or {}).get("event_id") != event_id:
        abort(404)
    _db().collection("coupons").document(coupon_id).update({"is_active": False})
    flash("Coupon turned off.", "info")
    return redirect(f"/coupons/event/{event_id}")
