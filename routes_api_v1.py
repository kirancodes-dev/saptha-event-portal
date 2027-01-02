"""
routes_api_v1.py — RESTful API v1 for SapthaEvent

Provides a JSON API consumed by mobile apps, third-party integrations,
and the future Next.js frontend.  Authenticated via JWT (see auth_jwt.py).

Blueprint prefix: /api/v1
"""
import hmac
import os
import logging
import datetime

from flask import Blueprint, current_app, request, g
from werkzeug.security import generate_password_hash, check_password_hash
try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None

from auth_jwt import (
    jwt_required, jwt_roles_required,
    create_tokens, refresh_access_token, blacklist_token,
    api_success, api_error, api_paginated,
)
import services_login_throttle as throttle
from routes_auth import LOGIN_FAILED_MESSAGE
from utils import safe_int

logger = logging.getLogger(__name__)

api_v1_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")


# ---------------------------------------------------------------------------
# Lazy Firestore access (imported at runtime to avoid circular imports)
# ---------------------------------------------------------------------------

def _db():
    from app import db
    return db


# ═══════════════════════════════════════════════════════════════════════════
# AUTH ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/auth/login", methods=["POST"])
def api_login():
    """Authenticate and receive JWT tokens.

    Body: { "email": "...", "password": "...", "role": "Student" }
    """
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = data.get("role") or "Student"

    if not email or not password:
        return api_error("missing_fields", "Email and password are required")

    # Shares the web login's counters; checked before the account is looked
    # up, so the answer is the same for existing and unknown accounts (BLK-13)
    wait = throttle.retry_after(throttle.LOGIN, request.remote_addr, email)
    if wait:
        body, status = api_error("too_many_attempts", throttle.message(wait),
                                 details={"retry_after": wait}, status=429)
        body.headers["Retry-After"] = str(wait)
        return body, status

    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    user_doc = db.collection("users").document(email).get()
    if not user_doc.exists:
        throttle.record_failure(throttle.LOGIN, request.remote_addr, email)
        return api_error("invalid_credentials", LOGIN_FAILED_MESSAGE, status=401)

    user = user_doc.to_dict()

    # Verify password
    # An old unhashed password answers exactly like a wrong one (UPG-35)
    stored_hash = user.get("password_hash") or user.get("password", "")
    if (not stored_hash or not stored_hash.startswith(("scrypt:", "pbkdf2:"))
            or not check_password_hash(stored_hash, password)):
        throttle.record_failure(throttle.LOGIN, request.remote_addr, email)
        return api_error("invalid_credentials", LOGIN_FAILED_MESSAGE, status=401)
    # Two-factor on: the same request carries the app's code (UPG-851). An
    # admin's second step is the emailed code below.
    import services_api_code
    from routes_auth import needs_2fa
    if needs_2fa(user) and not services_api_code.needed(getattr(user.get("role"), "value", user.get("role"))):
        from auth_2fa import check_code
        if not check_code(db, email, user, data.get("totp")):
            throttle.record_failure(throttle.LOGIN, request.remote_addr, email)
            return api_error("totp_required", "Send the code your authenticator app shows as \"totp\"", status=401)
    throttle.clear_account(throttle.LOGIN, email)

    # Verify role
    user_role = user.get("role", "Student")
    user_role = getattr(user_role, "value", user_role)
    # Accounts touched by the old role migration log in with their old roles (BLK-07)
    user_role = {"UniversityAdmin": "SuperAdmin", "UnitAdmin": "ClubSPOC"}.get(user_role, user_role)
    # Someone on an event's staff may sign in with that role; the token keeps the
    # account's own, and each event's staff list decides (UPG-630, UPG-632)
    import services_staff
    user = services_staff.looked_up(db, email, user)
    if role != user_role and user_role != "SuperAdmin" and role not in services_staff.of_account(user):
        return api_error("role_mismatch", f"Account role is {user_role}, not {role}", status=403)
    # QA Q-13 (UPG-509): like the web login, a deactivated account gets no token.
    if user.get("is_active") is False:
        return api_error("account_deactivated",
                         "This account has been deactivated. Contact the portal administrator.", status=403)
    # UPG-522: a self sign-up confirms its email before it gets a token
    import services_email_check
    if services_email_check.pending(user):
        return api_error("email_check_pending",
                         "Confirm your email first: open the link we emailed you.", status=403)
    # UPG-512 (D-22): an admin account gets an emailed code, then the tokens
    if services_api_code.needed(user_role):
        challenge, status = services_api_code.start(db, email, user.get("name", ""))
        if status != "sent":
            return api_error("code_not_sent",
                             "We couldn't email your login code just now. Try again in a few minutes.",
                             status=503)
        return api_success({"needs_code": True, "challenge": challenge,
                            "message": "We've emailed you a 6-digit code. POST it with this challenge "
                                       "to /api/v1/auth/login/code."})

    return api_success(_login_result(email, user, user_role))


def _login_result(email, user, user_role):
    import services_staff
    from services_accounts import password_mark
    tokens = create_tokens(
        user_email=email,
        role=user_role,
        org_id=user.get("org_id", ""),
        extra={"name": user.get("name", ""), "pwm": password_mark(user)},
    )

    return {
        "tokens": tokens,
        "user": {
            "email": email,
            "name": user.get("name", ""),
            "role": user_role,
            "staff_roles": services_staff.of_account(user),   # roles held at events (UPG-630)
            "phone": user.get("phone", ""),
            "college": user.get("college", ""),
            "department": user.get("department", ""),
            "xp": user.get("xp", 0),
        },
    }


@api_v1_bp.route("/auth/login/code", methods=["POST"])
def api_login_code():
    """Second step of an admin API login (UPG-512).

    Body: { "challenge": "...", "code": "123456" }
    """
    import services_api_code
    data = request.get_json(silent=True) or {}
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    email, problem = services_api_code.finish(db, data.get("challenge"), data.get("code"))
    if problem:
        return api_error(problem, {
            "expired": "This code has expired. Log in again for a new one.",
            "too_many_tries": "Too many wrong codes. Log in again for a new one.",
            "wrong_code": "That code isn't right. Check the email and try again.",
        }.get(problem, "This login can't continue. Log in again."), status=401)
    user = db.collection("users").document(email).get().to_dict() or {}
    user_role = getattr(user.get("role", "Student"), "value", user.get("role", "Student"))
    user_role = {"UniversityAdmin": "SuperAdmin", "UnitAdmin": "ClubSPOC"}.get(user_role, user_role)
    if user.get("is_active") is False or not services_api_code.needed(user_role):
        return api_error("invalid", "This login can't continue. Log in again.", status=401)
    return api_success(_login_result(email, user, user_role))


@api_v1_bp.route("/auth/register", methods=["POST"])
def api_register():
    """Register a new student account.

    Body: { "email", "password", "name", "phone", "college", "department" }
    """
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    name = (data.get("name") or "").strip()

    if not email or not password or not name:
        return api_error("missing_fields", "Email, password, and name are required")

    from utils import validate_password_strength
    strong, problem = validate_password_strength(password)   # the sign-up page's rule (UPG-851)
    if not strong:
        return api_error("weak_password", problem)

    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    # Check existing user
    if db.collection("users").document(email).get().exists:
        return api_error("email_exists", "An account with this email already exists", status=409)

    user_data = {
        "name": name,
        "email": email,
        "phone": data.get("phone", ""),
        "college": data.get("college", ""),
        "department": data.get("department", ""),
        "role": "Student",
        "password_hash": generate_password_hash(password),
        "xp": 0,
        "badges": [],
        "is_active": True,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        # UPG-522: like the web sign-up, the account waits for its email link
        "email_check_pending": True,
        "email_verified": False,
    }
    db.collection("users").document(email).set(user_data)
    import services_email_check
    sent = services_email_check.send(db, email, name)

    return api_success({"email_check": sent, "user": {
        "email": email, "name": name, "role": "Student",
    }, "message": "Open the link we emailed you, then log in."}, status=201)


@api_v1_bp.route("/auth/refresh", methods=["POST"])
def api_refresh():
    """Exchange a refresh token for new tokens.

    Body: { "refresh_token": "..." }
    """
    data = request.get_json(silent=True) or {}
    refresh = data.get("refresh_token")
    if not refresh:
        return api_error("missing_token", "Refresh token required")

    from auth_jwt import account_problem, decode_token
    payload = decode_token(refresh)
    if payload and payload.get("type") == "refresh":
        problem = account_problem(payload, require_account=True)
        if problem:
            return api_error(problem, "This account can no longer refresh its tokens", status=401)
    tokens = refresh_access_token(refresh)
    if not tokens:
        return api_error("invalid_token", "Refresh token is invalid or expired", status=401)

    return api_success({"tokens": tokens})


@api_v1_bp.route("/auth/logout", methods=["POST"])
@jwt_required
def api_logout():
    """Invalidate the current access token."""
    token = request.headers.get("Authorization", "")[7:]
    blacklist_token(token)
    return api_success({"message": "Logged out successfully"})


# ═══════════════════════════════════════════════════════════════════════════
# EVENTS
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/events", methods=["GET"])
def api_list_events():
    """List events with pagination and filtering.

    Query params: page, per_page, category, status, search
    """
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    page = safe_int(request.args.get("page"), 1)
    per_page = min(safe_int(request.args.get("per_page"), 20), 100)
    category = request.args.get("category")
    status = request.args.get("status", "active")
    search = (request.args.get("search") or "").lower()

    query = db.collection("events")
    if status:
        query = query.where(filter=FieldFilter("status", "==", status))
    if category:
        query = query.where(filter=FieldFilter("category", "==", category))

    viewer = _viewer(db)
    all_events = []
    for doc in query.stream():
        ev = doc.to_dict()
        ev["id"] = doc.id
        if search and search not in (ev.get("title", "").lower()):
            continue
        if not _may_see_unpublished(ev):   # ?status=draft lists only the caller's own (QA Q-25)
            continue
        if not _in_listings(ev, viewer):   # private and department-only events, as on every page (UPG-851)
            continue
        all_events.append(ev)

    # Sort by date descending
    all_events.sort(key=lambda x: x.get("date", ""), reverse=True)
    total = len(all_events)
    start = (page - 1) * per_page
    page_events = all_events[start : start + per_page]

    # Clean output
    clean = []
    for ev in page_events:
        clean.append({
            "id": ev.get("id"),
            "title": ev.get("title", ""),
            "description": ev.get("description", "")[:200],
            "category": ev.get("category", "General"),
            "date": ev.get("date", ""),
            "deadline": ev.get("deadline", ""),
            "venue": ev.get("venue", ""),
            "status": ev.get("status", "active"),
            "fee": ev.get("entry_fee", ev.get("fee", 0)),
            "registration_count": ev.get("registration_count", 0),
            "is_team_event": ev.get("is_team_event", False),
            "poster_url": ev.get("poster_url", ev.get("banner_url", "")),
        })

    return api_paginated(clean, page, per_page, total)


@api_v1_bp.route("/events/<event_id>", methods=["GET"])
def api_get_event(event_id):
    """Get full event details."""
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    doc = db.collection("events").document(event_id).get()
    if not doc.exists:
        return api_error("not_found", "Event not found", status=404)

    ev = doc.to_dict()
    if not _may_see_unpublished(ev):
        return api_error("not_found", "Event not found", status=404)   # QA Q-25
    ev["id"] = event_id
    from services_event_visibility import public_facts
    from services_permission import can
    email, role = _caller()
    if not (email and can({"user_id": email, "role": role}, "edit_event", ev, db=db)):
        ev = public_facts(ev)   # the whole record is for those who may change the event (BLK-20)
    return api_success(ev)


# QA Q-25 (UPG-509): events that aren't public yet are seen only by their
# owner and the Super Admin, never by an anonymous caller.
UNPUBLISHED_STATUSES = ("draft", "pending_approval", "pending", "rejected")


def _caller():
    """(email, role) of the signed-in caller, from a Bearer token or the session; ('', '') if none."""
    from flask import session
    from auth_jwt import _extract_token, account_problem, decode_token
    token = _extract_token()
    if token:
        payload = decode_token(token)
        if payload and payload.get("type") == "access" and not account_problem(payload):
            return str(payload.get("sub") or "").lower(), str(payload.get("role") or "")
        return "", ""
    return str(session.get("user_id") or "").lower(), str(session.get("role") or "")


def _may_see_unpublished(ev) -> bool:
    import services_clubs   # a club's members-only event: members, its coordinator, admins (UPG-182)
    if services_clubs.is_members_only(ev):
        email, role = _caller()
        if not services_clubs.may_join_event(_db(), ev, {"user_id": email, "role": role}):
            return False
    if str((ev or {}).get("status") or "").strip().lower() not in UNPUBLISHED_STATUSES:
        return True
    email, role = _caller()
    if not email:
        return False
    if role in ("SuperAdmin", "Super Admin", "UniversityAdmin", "Admin"):
        return True
    organizer = ev.get("organizer") if isinstance(ev.get("organizer"), dict) else {}
    owners = {str(ev.get(k) or "").lower() for k in ("created_by", "spoc_id", "spoc_email")}
    owners.add(str(organizer.get("email") or "").lower())
    return email in owners


def _viewer(db) -> dict:
    """Who is asking, as the public listings need to know it."""
    email, role = _caller()
    doc = db.collection("users").document(email).get() if email else None
    return {"email": email, "admin": role in ("SuperAdmin", "Super Admin", "UniversityAdmin", "Admin"),
            "department": ((doc.to_dict() or {}).get("department") or "") if doc is not None and doc.exists else ""}


def _in_listings(ev, viewer) -> bool:
    """Whether a list may name this event to this caller, whatever its status:
    a private event only to its owner, a department's only to that department."""
    from services_event_types import is_listed
    if viewer["email"] and viewer["email"] in {str(ev.get(k) or "").lower()
                                               for k in ("created_by", "spoc_id", "spoc_email")}:
        return True
    return viewer["admin"] or is_listed(dict(ev, status="active"), viewer_dept=viewer["department"],
                                        viewer_clubs=(str(ev.get("org_unit_id") or ""),))   # members: checked above


# ── Creating events: the wizard's checks, saved as a draft (UPG-82) ───────────
# Owner decision 2026-10-17: an event created through the API starts as a draft
# and goes through the same review as one made in the web wizard.
_API_FIELD_ALIASES = {'fee': 'reg_fee', 'deadline': 'reg_deadline', 'registration_deadline': 'reg_deadline',
                      'min_team_size': 'team_min', 'max_team_size': 'team_max', 'capacity': 'max_participants'}


class _ApiForm(dict):
    """A JSON body that parse_form reads like request.form."""
    def getlist(self, key):
        value = self.get(key)
        return value if isinstance(value, list) else ([] if value in (None, '') else [value])


def _api_form(data):
    form = _ApiForm()
    for key, value in (data or {}).items():
        target = _API_FIELD_ALIASES.get(key, key)
        if target != key and target in data:    # the wizard's own name wins over an old alias
            continue
        form[target] = value if isinstance(value, list) else ('' if value is None else str(value))
    if 'is_team_event' in (data or {}) and 'participation_type' not in form:
        form['participation_type'] = 'Team' if data['is_team_event'] else 'Individual'
    if form.get('date') and not form.get('reg_deadline'):
        form['reg_deadline'] = form['date']     # the old API's default: registration closes on the day
    return form


def _save_api_draft(data):
    """Validate an API body exactly as the wizard does and save it as a draft
    owned by the caller; answers 400 with the wizard's errors, or 201."""
    from services_event_types import apply_preset, get_type, parse_form
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    event, errors, warnings = parse_form(_api_form(data))
    if errors:
        return api_error("invalid_event", errors[0], details={"errors": errors})
    spec = get_type(event["event_type"])
    contact = event.pop("contact", None) or {}
    owner = g.jwt_user.get("sub", "")
    event.update({
        "organization_id": g.jwt_user.get("org_id") or "default",
        "status": "draft",
        "spoc_id": owner,
        "organizer": {"name": g.jwt_user.get("name", ""), "email": owner,
                      "phone": contact.get("phone", ""), "group_link": contact.get("group_link", "")},
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "results_published": False,
        "warnings": warnings,
        "source": "api",
    })
    preset_fields = apply_preset(event, spec)
    _, ref = db.collection("events").add(event)
    event["id"] = ref.id
    import services_staff
    services_staff.refresh(db, *services_staff.people(event))   # a student named coordinator (UPG-630)
    if preset_fields:
        db.collection("event_forms").document(ref.id).set({
            "event_id": ref.id, "form_type": "custom", "fields": preset_fields, "created_by": owner,
            "created_at": event["created_at"], "source": "template"})
        db.collection("events").document(ref.id).update({"has_custom_form": True})
    try:
        from audit_logger import log_action
        log_action("EVENT_CREATED", f"{owner} created draft '{event['title']}' ({event['event_type']}) {ref.id} via the API")
    except Exception:
        pass
    return api_success(event, status=201)


@api_v1_bp.route("/events", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "ClubSPOC", "Admin", "EventCoordinator"])
def api_create_event():
    """Create an event as a draft, with the wizard's checks (UPG-82).

    Body: the wizard's fields ({"title", "event_type", "category", "date",
    "reg_deadline", "venue", ...}); "fee", "deadline", "min_team_size",
    "max_team_size", "capacity" and "is_team_event" are accepted as before.
    """
    return _save_api_draft(request.get_json(silent=True) or {})


@api_v1_bp.route("/events/<event_id>", methods=["PUT"])
@jwt_roles_required(["SuperAdmin", "ClubSPOC", "Admin", "EventCoordinator"])
def api_update_event(event_id):
    """Update an existing event."""
    db = _db()
    data = request.get_json(silent=True) or {}

    _event, denied = _event_gate(db, event_id, "edit_event")
    if denied:
        return denied
    # Publishing and closing go through the event's approval steps and the
    # workflow endpoint, not a plain field edit
    if "status" in data and g.jwt_user.get("role") not in ("SuperAdmin", "Admin"):
        return api_error("status_via_workflow",
                         "Change the status with /events/<id>/workflow-transition or the publish button", status=400)

    allowed_fields = [
        "title", "description", "category", "date", "deadline",
        "venue", "status", "entry_fee", "fee", "rules", "prizes",
        "poster_url", "is_team_event", "min_team_size", "max_team_size",
    ]
    updates = {k: v for k, v in data.items() if k in allowed_fields}
    updates["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()

    db.collection("events").document(event_id).update(updates)

    return api_success({"id": event_id, **updates})


# ═══════════════════════════════════════════════════════════════════════════
# REGISTRATIONS
# ═══════════════════════════════════════════════════════════════════════════

def _only_on_its_page(db, event_id, ev):
    """(code, message) when this event's sign-up needs its own form, else None.
    The short sign-up below takes no payment, checks no seats and asks none of
    the event's questions, so only a free, open event without a form uses it (UPG-851)."""
    import services_registration_state as reg_state
    from routes_forms import _paid_event, team_limits
    from services_placement import is_placement
    from services_reach import access_mode
    if _paid_event(ev) or float(ev.get("fee") or 0) > 0:
        return "payment_required", "This event has a fee: register on its page and pay there"
    view = reg_state.for_event(db, event_id, ev)
    if view["key"] != reg_state.OPEN:
        return "event_closed", view["explanation"]
    if (team_limits(ev)[1] > 1 or is_placement(ev) or access_mode(ev) == "invited"
            or db.collection("event_forms").document(event_id).get().exists):
        return "form_required", "This event has its own registration form: register on its page"
    return None


@api_v1_bp.route("/events/<event_id>/register", methods=["POST"])
@jwt_required
def api_register_event(event_id):
    """Register for an event."""
    db = _db()
    data = request.get_json(silent=True) or {}
    user_email = g.jwt_user["sub"]

    # Check event exists
    ev_doc = db.collection("events").document(event_id).get()
    if not ev_doc.exists:
        return api_error("not_found", "Event not found", status=404)

    ev = ev_doc.to_dict()
    if not _may_see_unpublished(ev):   # a club's members-only event (UPG-182)
        return api_error("not_found", "Event not found", status=404)
    if ev.get("status") != "active":
        return api_error("event_closed", "Event is not accepting registrations")
    why_not = _only_on_its_page(db, event_id, ev)
    if why_not:
        return api_error(*why_not, details={"register_at": f"/forms/register/{event_id}"})

    # Check duplicate
    existing = (
        db.collection("registrations")
        .where(filter=FieldFilter("event_id", "==", event_id))
        .where(filter=FieldFilter("lead_email", "==", user_email))
        .limit(1)
        .stream()
    )
    if any(True for _ in existing):
        return api_error("already_registered", "You are already registered for this event", status=409)

    reg_data = {
        "event_id": event_id,
        "lead_name": data.get("name", g.jwt_user.get("name", "")),
        "lead_email": user_email,
        "lead_phone": data.get("phone", ""),
        "team_name": data.get("team_name", ""),
        "team_members": data.get("team_members", []),
        "status": "confirmed",
        "payment_status": "free",   # an event with a fee was refused above
        "attendance": "Pending",
        "form_data": data.get("form_data", {}),
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }

    doc_ref = db.collection("registrations").add(reg_data)
    reg_data["id"] = doc_ref[1].id

    # Increment registration count
    try:
        from google.cloud.firestore_v1 import Increment
    except Exception:
        google = None
    db.collection("events").document(event_id).update({
        "registration_count": Increment(1),
    })

    return api_success(reg_data, status=201)


@api_v1_bp.route("/registrations", methods=["GET"])
@jwt_required
def api_my_registrations():
    """Get current user's registrations."""
    from services_event_visibility import own_facts
    db = _db()
    user_email = g.jwt_user["sub"]

    regs = []
    for doc in (
        db.collection("registrations")
        .where(filter=FieldFilter("lead_email", "==", user_email))
        .stream()
    ):
        r = doc.to_dict()
        r["id"] = doc.id
        # Attach event title
        ev_doc = db.collection("events").document(r.get("event_id", "")).get()
        ev = (ev_doc.to_dict() or {}) if ev_doc.exists else {}
        if ev:
            r["event_title"] = ev.get("title", "")
            r["event_date"] = ev.get("date", "")
            r["event_venue"] = ev.get("venue", "")
        regs.append(own_facts(r, ev, user_email))   # never the judges' marks (BLK-20)

    return api_success(regs)


# ═══════════════════════════════════════════════════════════════════════════
# USER PROFILE
# ═══════════════════════════════════════════════════════════════════════════

PROFILE_FIELDS = (
    "name", "role", "staff_roles", "category", "status", "phone", "college", "department", "usn", "year", "semester",
    "section", "gender", "participant_type", "avatar", "bio", "skills", "interests", "org_unit_id", "whatsapp_opt_in",
    "created_at", "updated_at", "last_login",
)


@api_v1_bp.route("/users/me", methods=["GET"])
@jwt_required
def api_get_profile():
    """Get current user's profile."""
    db = _db()
    email = g.jwt_user["sub"]

    doc = db.collection("users").document(email).get()
    if not doc.exists:
        return api_error("not_found", "User not found", status=404)

    # A list of what the profile is, so no sign-in secret can come along (BLK-20)
    stored = doc.to_dict() or {}
    user = {k: stored[k] for k in PROFILE_FIELDS if k in stored}
    user["email"] = email

    return api_success(user)


@api_v1_bp.route("/users/me", methods=["PUT"])
@jwt_required
def api_update_profile():
    """Update current user's profile."""
    db = _db()
    email = g.jwt_user["sub"]
    data = request.get_json(silent=True) or {}

    allowed = ["name", "phone", "college", "department", "usn"]
    updates = {k: v for k, v in data.items() if k in allowed}
    if not updates:
        return api_error("no_changes", "No valid fields to update")
    # What the profile page asks of them (UPG-851)
    from utils_validation import validate_phone
    if any(not isinstance(v, str) or len(v) > 200 for v in updates.values()):
        return api_error("invalid_fields", "Every field is text of at most 200 characters")
    updates = {k: v.strip() for k, v in updates.items()}
    if updates.get("name") == "":
        return api_error("invalid_fields", "Your name can't be empty")
    if updates.get("phone") and not validate_phone(updates["phone"]):
        return api_error("invalid_fields", "Enter a 10-digit mobile number, or leave the phone empty")

    if "usn" in updates:   # somebody else's stays theirs (UPG-871)
        from services_accounts import usn_of, usn_taken, usn_taken_message
        updates["usn"] = usn_of(updates["usn"])
        mine = db.collection("users").document(email).get().to_dict() or {}
        if updates["usn"] != usn_of(mine.get("usn")) and usn_taken(db, updates["usn"], email):
            return api_error("usn_taken", usn_taken_message(db), status=409)

    updates["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    db.collection("users").document(email).update(updates)

    return api_success(updates)


# ═══════════════════════════════════════════════════════════════════════════
# ACHIEVEMENTS & LEADERBOARD
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/achievements", methods=["GET"])
@jwt_required
def api_achievements():
    """Get current user's XP and badges."""
    db = _db()
    email = g.jwt_user["sub"]

    doc = db.collection("users").document(email).get()
    if not doc.exists:
        return api_error("not_found", "User not found", status=404)

    user = doc.to_dict()
    return api_success({
        "xp": user.get("xp", 0),
        "badges": user.get("badges", []),
        "level": _calc_level(user.get("xp", 0)),
    })


def _calc_level(xp: int) -> dict:
    """Calculate user level from XP."""
    levels = [
        (0, "Freshman", "🌱"), (100, "Explorer", "🔍"),
        (300, "Achiever", "⭐"), (600, "Champion", "🏆"),
        (1000, "Legend", "👑"), (2000, "Grandmaster", "💎"),
    ]
    current = levels[0]
    for threshold, name, emoji in levels:
        if xp >= threshold:
            current = (threshold, name, emoji)
    return {"name": current[1], "emoji": current[2], "xp_threshold": current[0]}


def _leaderboard_hidden(db, event_id):
    """The API's answer while an event's leaderboard isn't public, else None.
    These addresses need no login, so they answer only once the organiser has
    made the leaderboard public (UPG-300)."""
    import services_leaderboard
    doc = db.collection("events").document(event_id).get()
    if not doc.exists:
        return api_error("not_found", "Event not found", status=404)
    if not services_leaderboard.is_public(doc.to_dict() or {}):
        return api_error("not_public", services_leaderboard.HIDDEN_MESSAGE, status=403)
    return None


def _board_rows(db, event_id):
    """The places and scores of the one ranking every page shows (UPG-84), with
    only what the public live board says: no address, phone, judge, single mark or
    real registration id (UPG-679)."""
    import hashlib
    import services_leaderboard
    return [{
        "id": hashlib.sha256(f"{event_id}:{row['id']}".encode()).hexdigest()[:12],   # as routes_live._public_row
        "rank": row["rank"], "tied": row["tied"],
        "team_name": row["team_name"], "lead_name": row["lead_name"], "round": row["round"],
        "composite_score": row["score"], "score_text": row["score_text"], "penalty_text": row["penalty_text"],
        "judges_count": row["judges"],
    } for row in services_leaderboard.for_event(db, event_id)]


@api_v1_bp.route("/leaderboard/<event_id>", methods=["GET"])
def api_leaderboard(event_id):
    """Get event leaderboard."""
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    hidden = _leaderboard_hidden(db, event_id)
    if hidden:
        return hidden

    return api_success([dict(row, avg_score=row["composite_score"], judge_count=row["judges_count"])
                        for row in _board_rows(db, event_id)])


# ═══════════════════════════════════════════════════════════════════════════
# NOTIFICATIONS
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/notifications", methods=["GET"])
@jwt_required
def api_notifications():
    """Get user's notifications."""
    db = _db()
    email = g.jwt_user["sub"]
    page = safe_int(request.args.get("page"), 1)
    per_page = min(safe_int(request.args.get("per_page"), 20), 50)

    notifs = []
    for doc in (
        db.collection("notifications_v2")
        .where(filter=FieldFilter("user_email", "==", email))
        .order_by("created_at", direction="DESCENDING")
        .limit(per_page)
        .stream()
    ):
        n = doc.to_dict()
        n["id"] = doc.id
        n.pop("metadata", None)   # who sent it, for the record only (BLK-20)
        notifs.append(n)

    return api_success(notifs)


# ═══════════════════════════════════════════════════════════════════════════
# ORGANIZATIONS (Multi-tenant)
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/orgs", methods=["GET"])
@jwt_roles_required(["SuperAdmin"])
def api_list_orgs():
    """List all organizations (SuperAdmin only)."""
    from models_tenant import list_organizations
    db = _db()
    orgs = list_organizations(db)
    return api_success(orgs)


@api_v1_bp.route("/orgs", methods=["POST"])
@jwt_roles_required(["SuperAdmin"])
def api_create_org():
    """Create a new organization (SuperAdmin only)."""
    from models_tenant import create_organization
    db = _db()
    data = request.get_json(silent=True) or {}

    required = ["name", "slug"]
    missing = [f for f in required if not data.get(f)]
    if missing:
        return api_error("missing_fields", f"Required fields: {missing}")

    org = create_organization(
        db,
        name=data["name"],
        slug=data["slug"],
        domain=data.get("domain", ""),
        logo_url=data.get("logo_url", ""),
        plan=data.get("plan", "free"),
        timezone_str=data.get("timezone", "Asia/Kolkata"),
        currency=data.get("currency", "INR"),
        owner_email=data.get("owner_email", g.jwt_user["sub"]),
        theme=data.get("theme"),
    )

    return api_success(org, status=201)



@api_v1_bp.route("/webhooks/email", methods=["POST"])
def api_webhook_email():
    """Webhook handler for Brevo/Resend email delivery events.
    Updates the delivery status of registrations in Firestore.
    """
    # With EMAIL_WEBHOOK_SECRET set, only the provider's address with ?key=<it>
    # is heard; the answer is the same whoever is registered (UPG-851)
    secret = os.environ.get("EMAIL_WEBHOOK_SECRET", "").strip()
    given = request.headers.get("X-Webhook-Key") or request.args.get("key") or ""
    if secret and not hmac.compare_digest(given.encode(), secret.encode()):
        return api_error("forbidden", "Wrong webhook key", status=403)
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}

    target_email = None
    status = None

    # 1. Brevo webhook format
    if "event" in data:
        target_email = data.get("email")
        event = data.get("event")
        # Map Brevo events to nice display statuses
        if event == "delivered":
            status = "Delivered"
        elif event in ("opened", "clicks", "unique_opened"):
            status = "Opened"
        elif event in ("soft_bounce", "hard_bounce", "invalid_email", "blocked"):
            status = "Bounced"
        elif event == "request":
            status = "Sent"

    # 2. Resend webhook format
    elif "type" in data:
        event_type = data.get("type", "")
        if event_type.startswith("email."):
            resend_data = data.get("data", {})
            to_list = resend_data.get("to", [])
            if to_list:
                target_email = to_list[0]
            if event_type == "email.delivered":
                status = "Delivered"
            elif event_type == "email.opened":
                status = "Opened"
            elif event_type == "email.bounced":
                status = "Bounced"
            elif event_type == "email.sent":
                status = "Sent"

    if not target_email or not status:
        return api_error("bad_request", "Invalid webhook format or empty data", status=400)

    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    # Find registrations matching lead_email and update delivery_status
    try:
        regs = list(
            db.collection("registrations")
            .where(filter=FieldFilter("lead_email", "==", target_email))
            .stream()
        )
        if not regs:
            return api_success({"message": "Received"})

        # Update the most recent registration
        regs.sort(key=lambda x: x.to_dict().get("registered_at", ""), reverse=True)
        regs[0].reference.update({
            "delivery_status": status
        })
        logger.info("Updated registration %s email status to %s", regs[0].id, status)
        return api_success({"message": "Received"})
    except Exception as exc:
        logger.error("Failed to update registration status: %s", exc)
        return api_error("internal_error", "The report couldn't be saved", status=500)


# ═══════════════════════════════════════════════════════════════════════════
# EVENT TEMPLATES & WORKFLOW STATE MACHINE
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/templates", methods=["GET"])
def api_list_templates():
    """List all pre-built universal event templates."""
    from services_templates import TemplateService
    templates = TemplateService.list_templates()
    return api_success({"templates": templates, "count": len(templates)})


@api_v1_bp.route("/templates/<template_id>", methods=["GET"])
def api_get_template(template_id):
    """Retrieve full specification for a specific event template."""
    from services_templates import TemplateService
    template = TemplateService.get_template(template_id)
    if not template:
        return api_error("not_found", f"Template '{template_id}' not found", status=404)
    return api_success(template)


@api_v1_bp.route("/events/from-template", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC"])
def api_create_event_from_template():
    """Create a draft from a catalogue template: the event type whose preset
    (or key) is the template, checked and saved like the wizard (UPG-82)."""
    from services_event_types import TYPES
    data = request.get_json(silent=True) or {}
    template_id = (data.get("template_id") or "").strip().lower()
    if not template_id or not (data.get("title") or "").strip() or not (data.get("date") or "").strip():
        return api_error("missing_fields", "template_id, title, and date are required")
    key = template_id if template_id in TYPES else next(
        (k for k, spec in TYPES.items() if spec.get("preset") == template_id), None)
    if not key:
        return api_error("invalid_template", f"Unknown template: {template_id}")
    body = dict(data.get("overrides") or {})
    body.update({k: v for k, v in data.items() if k not in ("overrides", "template_id", "organization_id")})
    body["event_type"] = key
    return _save_api_draft(body)


@api_v1_bp.route("/events/<event_id>/workflow-transition", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC"])
def api_transition_event_workflow(event_id):
    """Execute guarded state transition on an event with audit trail."""
    from services_workflow import WorkflowEngine, WorkflowError
    data = request.get_json(silent=True) or {}
    target_state = (data.get("target_state") or "").strip().lower()
    reason = (data.get("reason") or "").strip()
    metadata = data.get("metadata") or {}
    force = bool(data.get("force", False) and g.jwt_user.get("role") in ("SuperAdmin", "Admin"))

    if not target_state:
        return api_error("missing_fields", "target_state is required")

    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    _event, denied = _event_gate(db, event_id, 'edit_event')
    if denied:
        return denied
    # Publishing goes through the approval steps (UPG-503), as on the web
    if target_state == "published" and g.jwt_user.get("role") not in ("SuperAdmin", "Admin"):
        return api_error("needs_approval", "Publish from the event page, so its approval steps run", status=403)

    try:
        updated = WorkflowEngine.transition_event(
            db,
            event_id=event_id,
            target_state=target_state,
            actor_id=g.jwt_user.get("sub", "system"),
            reason=reason,
            metadata=metadata,
            force=force,
        )
        return api_success(updated)
    except WorkflowError as e:
        return api_error("workflow_violation", str(e), status=400)
    except Exception as e:
        logger.error("Error in event workflow transition: %s", e)
        return api_error("server_error", str(e), status=500)


def _api_event_access(db, event_id, permission):
    """(event dict or None, allowed) for the token's user on one event, by the
    same rule the web uses (services_permission.can): staff only on events
    they own or are assigned to; Super Admin everywhere."""
    import services_permission
    doc = db.collection("events").document(str(event_id or "")).get()
    if not doc.exists:
        return None, False
    event = doc.to_dict() or {}
    event["id"] = doc.id
    user = {"user_id": g.jwt_user.get("sub", ""), "role": g.jwt_user.get("role", ""), "category": "General"}
    return event, bool(services_permission.can(user, permission, event, db=db))


def _event_gate(db, event_id, *permissions):
    """(event, None) when the token's user may act on this event under one of
    `permissions`, else (None, an error response): 404 for no such event, 403
    for someone else's (QA Q-27: the API now takes the ClubSPOC role, so each
    event-scoped endpoint checks the event as the web does)."""
    event = None
    for perm in permissions:
        event, ok = _api_event_access(db, event_id, perm)
        if event is None:
            return None, api_error("not_found", "Event not found", status=404)
        if ok:
            return event, None
    return None, api_error("forbidden", "This is not one of your events", status=403)


# States that change a registration's place at the event (cancel, restore,
# payment, waitlist) are the organisers'; check-in is the door staff's;
# rounds and results are the judges'.
_SEAT_STATES = {"applied", "pending_payment", "waitlisted", "confirmed", "cancelled"}


def _transition_permission(target_state):
    if target_state == "checked_in":
        return ("check_in", "manage_registrations")
    if target_state in _SEAT_STATES:
        return ("manage_registrations",)
    return ("score", "manage_registrations")


@api_v1_bp.route("/registrations/<reg_id>/workflow-transition", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC", "Judge", "Volunteer"])
def api_transition_participant_workflow(reg_id):
    """Execute guarded participant state transition with audit trail."""
    from services_workflow import WorkflowEngine, WorkflowError
    data = request.get_json(silent=True) or {}
    target_state = (data.get("target_state") or "").strip().lower()
    reason = (data.get("reason") or "").strip()
    metadata = data.get("metadata") or {}
    force = bool(data.get("force", False) and g.jwt_user.get("role") in ("SuperAdmin", "Admin"))

    if not target_state:
        return api_error("missing_fields", "target_state is required")

    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    reg_doc = db.collection("registrations").document(reg_id).get()
    if not reg_doc.exists:
        return api_error("not_found", "Registration not found", status=404)
    reg_event = (reg_doc.to_dict() or {}).get("event_id")
    allowed = False
    for perm in _transition_permission(target_state):
        event, ok = _api_event_access(db, reg_event, perm)
        if event is None:
            return api_error("not_found", "Event not found", status=404)
        if ok:
            allowed = True
            break
    if not allowed:
        return api_error("forbidden", "You are not on this event's staff", status=403)

    try:
        updated = WorkflowEngine.transition_participant(
            db,
            registration_id=reg_id,
            target_state=target_state,
            actor_id=g.jwt_user.get("sub", "system"),
            reason=reason,
            metadata=metadata,
            force=force,
        )
        return api_success(updated)
    except WorkflowError as e:
        return api_error("workflow_violation", str(e), status=400)
    except Exception as e:
        logger.error("Error in participant workflow transition: %s", e)
        return api_error("server_error", str(e), status=500)


@api_v1_bp.route("/workflow/history/<entity_type>/<entity_id>", methods=["GET"])
@jwt_required
def api_get_workflow_history(entity_type, entity_id):
    """Retrieve complete audit history of workflow state transitions."""
    from services_workflow import WorkflowEngine
    if entity_type not in ("event", "registration"):
        return api_error("invalid_entity", "entity_type must be 'event' or 'registration'", status=400)

    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    # The stages with who changed them and why are for the event's staff; the
    # people on a registration read its stages and times (UPG-851)
    from services_permission import can
    me = {"user_id": g.jwt_user.get("sub"), "role": g.jwt_user.get("role")}
    doc = db.collection("events" if entity_type == "event" else "registrations").document(entity_id).get()
    record = (doc.to_dict() or {}) if doc.exists else {}
    event = dict(record, id=entity_id) if entity_type == "event" else {}
    if record and entity_type == "registration":
        ev_doc = db.collection("events").document(str(record.get("event_id") or "-")).get()
        event = dict(ev_doc.to_dict() or {}, id=ev_doc.id) if ev_doc.exists else {}
    staff = bool(event) and can(me, "edit_event" if entity_type == "event" else "manage_registrations", event, db=db)
    people = {str(record.get("lead_email") or "").lower()} | {
        str(m.get("email") or "").lower() for m in record.get("members") or [] if isinstance(m, dict)}
    if not staff and (entity_type == "event" or str(me["user_id"] or "-").lower() not in people):
        return api_error("not_found", "Nothing to show here", status=404)

    history = WorkflowEngine.get_workflow_history(db, entity_type=entity_type, entity_id=entity_id)
    if not staff:
        history = [{k: h.get(k) for k in ("entity_type", "entity_id", "from_state", "to_state", "timestamp")}
                   for h in history]
    return api_success({"history": history, "count": len(history)})


# ═══════════════════════════════════════════════════════════════════════════
# OFFLINE CHECK-IN ROSTER & BATCH SYNC
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/events/<event_id>/ticket-manifest", methods=["GET"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC", "EventCoordinator"])
def api_get_ticket_manifest(event_id):
    """Download attendee & ticket manifest for offline scanner IndexedDB caching."""
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    event_data, allowed = _api_event_access(db, event_id, "check_in")
    if event_data is None:
        return api_error("not_found", "Event not found", status=404)
    if not allowed:
        return api_error("forbidden", "You are not on this event's staff", status=403)

    tickets = []
    try:
        if FieldFilter:
            docs = db.collection("tickets").where(filter=FieldFilter("event_id", "==", event_id)).stream()
        else:
            docs = db.collection("tickets").where("event_id", "==", event_id).stream()

        for d in docs:
            t = d.to_dict()
            t["id"] = d.id
            tickets.append({
                "ticket_id": t.get("id"),
                "ticket_code": t.get("ticket_code"),
                "qr_token_hash": t.get("qr_token_hash"),
                "lead_name": t.get("lead_name"),
                "ticket_type": t.get("ticket_type", "General"),
                "status": t.get("status", "active"),
                "gate_assignment": t.get("gate_assignment", "Gate 1"),
                "seat_assignment": t.get("seat_assignment", "General Open"),
            })
    except Exception as e:
        logger.error("Error fetching ticket manifest: %s", e)

    # Fallback: if no tickets generated yet, pull from registrations
    if not tickets:
        try:
            if FieldFilter:
                reg_docs = db.collection("registrations").where(filter=FieldFilter("event_id", "==", event_id)).stream()
            else:
                reg_docs = db.collection("registrations").where("event_id", "==", event_id).stream()

            for rd in reg_docs:
                r = rd.to_dict()
                tickets.append({
                    "ticket_id": r.get("ticket_id") or rd.id,
                    "ticket_code": r.get("ticket_code") or f"REG-{rd.id[:8]}",
                    "qr_token_hash": r.get("signed_token", ""),
                    "lead_name": r.get("lead_name", ""),
                    "ticket_type": r.get("ticket_type", "General"),
                    "status": "checked_in" if r.get("attendance") == "Present" else "active",
                    "gate_assignment": "Gate 1",
                    "seat_assignment": "General Open",
                })
        except Exception:
            pass

    return api_success({
        "event_id": event_id,
        "event_title": event_data.get("title", ""),
        "total_tickets": len(tickets),
        "manifest_version": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "tickets": tickets,
    })


@api_v1_bp.route("/events/<event_id>/checkin-batch", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC", "EventCoordinator"])
def api_sync_checkin_batch(event_id):
    """
    Synchronize offline check-ins queue to server with deterministic conflict resolution.
    Earliest verified scan timestamp wins.
    """
    from services_ticket import TicketService
    data = request.get_json(silent=True) or {}
    checkins = data.get("checkins", [])

    if not isinstance(checkins, list):
        return api_error("invalid_payload", "checkins must be an array of check-in entries")

    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    event_data, allowed = _api_event_access(db, event_id, "check_in")
    if event_data is None:
        return api_error("not_found", "Event not found", status=404)
    if not allowed:
        return api_error("forbidden", "You are not on this event's staff", status=403)

    # Sort check-ins chronologically by scanned_at to enforce 'earliest timestamp wins'
    checkins.sort(key=lambda x: x.get("scanned_at", ""))

    synced = []
    duplicates = []
    errors = []

    for item in checkins:
        token_or_id = item.get("token_or_id") or item.get("ticket_id") or item.get("ticket_code")
        actor_id = g.jwt_user.get("sub", "offline_scanner")   # never a name the client chose
        if not token_or_id:
            continue

        try:
            res = TicketService.checkin_ticket(db, token_or_id, actor_id=actor_id, event_id=event_id)
            if res["status"] == "success":
                synced.append({
                    "ticket_id": token_or_id,
                    "checked_in_at": item.get("scanned_at") or datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "status": "synced",
                })
            elif res["status"] == "already_used":
                duplicates.append({
                    "ticket_id": token_or_id,
                    "message": res.get("message"),
                    "status": "duplicate",
                })
            else:
                errors.append({
                    "ticket_id": token_or_id,
                    "message": res.get("message"),
                    "status": "error",
                })
        except Exception as e:
            errors.append({"ticket_id": token_or_id, "message": str(e), "status": "exception"})

    return api_success({
        "event_id": event_id,
        "processed_count": len(checkins),
        "synced_count": len(synced),
        "duplicate_count": len(duplicates),
        "error_count": len(errors),
        "synced": synced,
        "duplicates": duplicates,
        "errors": errors,
    })


# ═══════════════════════════════════════════════════════════════════════════
# EVALUATION & CERTIFICATION (Phase 6)
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/events/<event_id>/scores", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC", "Judge", "EventCoordinator"])
def api_submit_score(event_id):
    """Submit an evaluation / score for a participant in an event."""
    from services_evaluation import EvaluationEngine
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    data = request.get_json(silent=True) or {}
    registration_id = data.get("registration_id")
    raw_scores = data.get("raw_scores") or data.get("scores") or {}
    remarks = data.get("remarks", "")

    if not registration_id:
        return api_error("missing_fields", "registration_id is required", status=400)

    event_data, allowed = _api_event_access(db, event_id, "score")
    if event_data is None:
        return api_error("not_found", "Event not found", status=404)
    if not allowed:
        return api_error("forbidden", "You are not a judge of this event", status=403)
    reg_doc = db.collection("registrations").document(str(registration_id)).get()
    if not reg_doc.exists or (reg_doc.to_dict() or {}).get("event_id") != event_id:
        return api_error("not_found", "Registration not found in this event", status=404)

    judge_id = g.jwt_user.get("sub", "anonymous_judge")
    import services_judge_conflicts   # nor one they said they know (UPG-166)
    import services_own_entry   # nobody marks their own entry (UPG-633)
    why = services_judge_conflicts.why_not(reg_doc.to_dict(), judge_id, services_own_entry.usn_of(db, judge_id))
    if why:
        return api_error("own_entry" if why == services_own_entry.OWN_ENTRY else "conflict", why, status=403)
    judge_name = g.jwt_user.get("name") or judge_id
    import services_rounds
    from routes_judge import marking_refusal   # what the judge's page refuses, the API refuses (UPG-759)
    refused = marking_refusal(dict(event_data, id=event_id), reg_doc.to_dict(), str(registration_id), safe_int(data.get("round"), 0))
    if refused:
        return api_error(refused[0], refused[1], status=refused[2])
    round_num = services_rounds.round_info(event_data)["current"]   # (UPG-753)

    try:
        res = EvaluationEngine.record_score(
            db,
            event_id=event_id,
            registration_id=registration_id,
            judge_id=judge_id,
            judge_name=judge_name,
            raw_scores=raw_scores,
            round_num=round_num,
            remarks=remarks,
        )
        return api_success(res, status=201)
    except ValueError as e:
        return api_error("not_found", str(e), status=404)
    except Exception as e:
        logger.error("Error recording score: %s", e)
        return api_error("internal_error", str(e), status=500)


@api_v1_bp.route("/events/<event_id>/leaderboard", methods=["GET"])
def api_event_leaderboard(event_id):
    """An event's ranked leaderboard, the same as on its pages; `?round=2` for one round."""
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    hidden = _leaderboard_hidden(db, event_id)
    if hidden:
        return hidden

    round_arg = request.args.get("round")
    round_num = int(round_arg) if round_arg and round_arg.isdigit() else None

    leaderboard = [row for row in _board_rows(db, event_id) if round_num is None or row["round"] == round_num]
    return api_success({
        "event_id": event_id,
        "round": round_num,
        "total_participants": len(leaderboard),
        "leaderboard": leaderboard,
    })


@api_v1_bp.route("/events/<event_id>/issue-certificates", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC"])
def api_bulk_issue_certificates(event_id):
    """Issue an event's certificates through the web's issuing (UPG-137): the
    same `certificates` records, in the background, each person once. Optional
    JSON `category`: one certificate type (e.g. "participation", "winner")."""
    import services_certificate_runs as runs
    import services_certificates as certs
    from services_permission import can
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    doc = db.collection("events").document(event_id).get()
    if not doc.exists:
        return api_error("not_found", "Event not found", status=404)
    caller = {"user_id": g.jwt_user.get("sub", ""), "role": g.jwt_user.get("role", "")}
    if not can(caller, "issue_certificates", dict(doc.to_dict() or {}, id=event_id), db=db):
        return api_error("forbidden", "You can't issue this event's certificates", status=403)
    category = (request.get_json(silent=True) or {}).get("category")
    if category and category not in certs.TYPES:
        return api_error("bad_request", f"Unknown certificate type: {category}", status=400)
    try:
        run = runs.start(db, event_id, caller["user_id"], kinds=[category] if category else None, reason="api")
    except certs.CertificateError as e:
        return api_error("not_ready", str(e), status=409)
    run = runs.get(db, run["id"]) or run
    return api_success(dict(runs.progress(run), run_id=run["id"],
                            certificates=[{"number": c["number"], "name": c["name"], "type": c["cert_type"],
                                           "verify_url": certs.verify_url(c["number"])}
                                          for c in certs.for_event(event_id)
                                          if not category or c["cert_type"] == category]), status=202)


@api_v1_bp.route("/certificates/<cert_id>", methods=["GET"])
def api_verify_certificate(cert_id):
    """Public certificate verification: a certificate number from the web's
    store (UPG-137), else an ID from the older API store."""
    import services_certificates as certs
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    if certs.looks_like_number(cert_id):
        view = certs.public_view(cert_id)
        if not view:
            return api_error("not_found", "No certificate has this number", status=404)
        return api_success({"verified": view["state"] == "valid", "message": view["state"],
                            "certificate": {k: view[k] for k in ("number", "version", "state", "name", "event_title",
                                                                 "date", "type_title", "position", "college",
                                                                 "issued_on", "revoked_on")},
                            "verify_url": certs.verify_url(view["number"])})
    import services_certificate_older as older
    valid, message, cert_data = older.api_check(db, cert_id)
    if not valid and not cert_data:
        return api_error("not_found", message, status=404)

    return api_success({
        "verified": valid,
        "message": message,
        "certificate": cert_data,
    })


# ═══════════════════════════════════════════════════════════════════════════
# AUTOMATION & EVENT TRIGGERS (Phase 7)
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/events/<event_id>/broadcast", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC"])
def api_broadcast_event_trigger(event_id):
    """Broadcast an automated notification trigger to all event participants."""
    from services_automation import NotificationAutomationEngine
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    _event, denied = _event_gate(db, event_id, 'edit_event')
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    trigger_name = data.get("trigger_name") or data.get("trigger")
    if not trigger_name:
        return api_error("missing_fields", "trigger_name is required", status=400)

    try:
        NotificationAutomationEngine.from_request(data.get("context"))   # a link that leaves the site is refused
    except ValueError as e:
        return api_error("invalid_context", str(e), status=400)
    try:
        results = NotificationAutomationEngine.broadcast_event_trigger(
            db,
            event_id=event_id,
            trigger_name=trigger_name,
            extra_context=data.get("context"),
        )
        return api_success({
            "event_id": event_id,
            "trigger_name": trigger_name,
            "broadcast_count": len(results),
            "results": results,
        })
    except ValueError as e:
        return api_error("not_found", str(e), status=404)
    except Exception as e:
        logger.error("Error in broadcast trigger: %s", e)
        return api_error("internal_error", str(e), status=500)


@api_v1_bp.route("/notifications/trigger", methods=["POST"])
# Not for a SPOC: theirs is /events/<event_id>/broadcast (UPG-284).
@jwt_roles_required(["SuperAdmin", "Admin", "EventCoordinator"])
def api_dispatch_single_trigger():
    """One notice to one person of an event the caller manages. Who gets it must
    be registered for it or on its staff, and the facts in it are the portal's,
    not the request's: it was a way to write to anybody in its name (UPG-667)."""
    from services_automation import NotificationAutomationEngine
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    data = request.get_json(silent=True) or {}
    trigger_name = data.get("trigger_name")
    context = data.get("context") or {}
    if not isinstance(context, dict):
        context = {}
    event_id = str(data.get("event_id") or context.get("event_id") or "")
    idempotency_key = data.get("idempotency_key")

    if not trigger_name or not context.get("recipient_email") or not event_id:
        return api_error("missing_fields", "trigger_name, event_id and context.recipient_email are required", status=400)
    event, denied = _event_gate(db, event_id, 'manage_registrations')
    if denied:
        return denied
    facts = NotificationAutomationEngine.context_for(db, event_id, event, context["recipient_email"])
    if not facts:
        return api_error("not_a_participant", "Nobody with this address is registered for this event or on its staff", status=403)

    try:
        res = NotificationAutomationEngine.dispatch_trigger(
            db,
            trigger_name=trigger_name,
            context={**NotificationAutomationEngine.from_request(context), **facts},
            idempotency_key=f"single:{event_id}:{idempotency_key}" if idempotency_key else None,
        )
        return api_success(res)
    except ValueError as e:
        return api_error("invalid_context", str(e), status=400)
    except Exception as e:
        logger.error("Error dispatching notification trigger: %s", e)
        return api_error("internal_error", str(e), status=500)


# ═══════════════════════════════════════════════════════════════════════════
# FINANCIAL MANAGEMENT & MULTI-CURRENCY (Phase 8)
# ═══════════════════════════════════════════════════════════════════════════

def _numbers(data, **defaults):
    """The named values as finite numbers, or None when one isn't a number (UPG-851)."""
    import math
    try:
        found = {k: float(data[k] if data.get(k) is not None else v) for k, v in defaults.items()}
    except (TypeError, ValueError, OverflowError):
        return None
    return found if all(math.isfinite(v) for v in found.values()) else None


@api_v1_bp.route("/finance/checkout-preview", methods=["POST"])
def api_checkout_preview():
    """Calculate itemized pricing breakdown with discounts, taxes, and fees."""
    from services_finance import FinanceEngine
    data = request.get_json(silent=True) or {}
    given = _numbers(data, unit_price=0.0, tax_percentage=18.0, convenience_fee_percentage=2.0)
    if given is None:
        return api_error("invalid_fields", "Prices and percentages are numbers")
    coupon_data = data.get("coupon") if isinstance(data.get("coupon"), dict) else None

    breakdown = FinanceEngine.calculate_checkout(
        quantity=safe_int(data.get("quantity"), 1),
        currency=str(data.get("currency") or "INR"),
        coupon_data=coupon_data,
        **given,
    )
    return api_success(breakdown)


@api_v1_bp.route("/finance/convert", methods=["POST"])
def api_currency_convert():
    """Convert amount between supported currencies."""
    from services_finance import FinanceEngine
    data = request.get_json(silent=True) or {}
    given = _numbers(data, amount=0.0)
    if given is None:
        return api_error("invalid_fields", "The amount is a number")
    amount = given["amount"]
    from_curr = str(data.get("from_currency") or "INR")
    to_curr = str(data.get("to_currency") or "USD")

    converted = FinanceEngine.convert_currency(amount, from_curr, to_curr)
    return api_success({
        "original_amount": amount,
        "from_currency": from_curr.upper(),
        "converted_amount": converted,
        "to_currency": to_curr.upper(),
        "formatted": FinanceEngine.format_currency(converted, to_curr),
    })


@api_v1_bp.route("/events/<event_id>/payout-summary", methods=["GET"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC"])
def api_event_payout_summary(event_id):
    """Aggregate financial ledger, revenue, and net payout for an event."""
    from services_finance import FinanceEngine
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    # Admins read the ledger even after its event is gone; organisers only their own
    if g.jwt_user.get("role") not in ("SuperAdmin", "Admin"):
        _event, denied = _event_gate(db, event_id, 'edit_event')
        if denied:
            return denied

    summary = FinanceEngine.calculate_event_payout_summary(db, event_id)
    return api_success(summary)


# ═══════════════════════════════════════════════════════════════════════════
# CONTROL PLANE & MULTI-TENANT GOVERNANCE (Phase 9)
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/control-plane/overview", methods=["GET"])
@jwt_roles_required(["SuperAdmin"])
def api_control_plane_overview():
    """Retrieve global platform health metrics and tenant distributions (SuperAdmin only)."""
    from services_control_plane import ControlPlaneService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    overview = ControlPlaneService.get_platform_overview(db)
    return api_success(overview)


@api_v1_bp.route("/control-plane/orgs/<org_id>/plan", methods=["POST"])
@jwt_roles_required(["SuperAdmin"])
def api_control_plane_update_plan(org_id):
    """Upgrade or downgrade tenant subscription plan (SuperAdmin only)."""
    from services_control_plane import ControlPlaneService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    data = request.get_json(silent=True) or {}
    new_plan = data.get("plan")
    if not new_plan:
        return api_error("missing_fields", "plan is required (free, pro, enterprise)", status=400)

    actor = g.jwt_user.get("sub", "superadmin")
    try:
        res = ControlPlaneService.update_organization_plan(db, org_id, new_plan, actor_email=actor)
        return api_success(res)
    except ValueError as e:
        return api_error("invalid_request", str(e), status=400)
    except Exception as e:
        logger.error("Error updating org plan: %s", e)
        return api_error("internal_error", str(e), status=500)


@api_v1_bp.route("/control-plane/orgs/<org_id>/status", methods=["POST"])
@jwt_roles_required(["SuperAdmin"])
def api_control_plane_toggle_status(org_id):
    """Suspend or reactivate tenant organization (SuperAdmin only)."""
    from services_control_plane import ControlPlaneService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    data = request.get_json(silent=True) or {}
    status_val = data.get("status")
    reason = data.get("reason", "")
    if not status_val:
        return api_error("missing_fields", "status is required (active, suspended, archived)", status=400)

    actor = g.jwt_user.get("sub", "superadmin")
    try:
        res = ControlPlaneService.toggle_organization_status(db, org_id, status_val, actor_email=actor, reason=reason)
        return api_success(res)
    except ValueError as e:
        return api_error("invalid_request", str(e), status=400)
    except Exception as e:
        logger.error("Error toggling org status: %s", e)
        return api_error("internal_error", str(e), status=500)


@api_v1_bp.route("/control-plane/impersonate", methods=["POST"])
@jwt_roles_required(["SuperAdmin"])
def api_control_plane_impersonate():
    """Log an auditable SuperAdmin impersonation access to a tenant workspace."""
    from services_control_plane import ControlPlaneService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    data = request.get_json(silent=True) or {}
    target_org_id = data.get("target_org_id")
    reason = data.get("reason", "Customer Support Investigation")
    if not target_org_id:
        return api_error("missing_fields", "target_org_id is required", status=400)

    superadmin = g.jwt_user.get("sub", "superadmin")
    log_entry = ControlPlaneService.log_impersonation_session(
        db,
        superadmin_email=superadmin,
        target_org_id=target_org_id,
        reason=reason,
    )
    return api_success(log_entry, status=201)


# ═══════════════════════════════════════════════════════════════════════════
# ZERO-TRUST SECURITY & INCIDENT LOGS (Phase 10)
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/security/incidents", methods=["GET"])
@jwt_roles_required(["SuperAdmin"])
def api_security_incidents():
    """List recent security incidents and tamper alerts (SuperAdmin only)."""
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    incidents = []
    for doc in db.collection("security_incidents").limit(50).stream():
        d = doc.to_dict()
        d["id"] = doc.id
        incidents.append(d)

    return api_success({"total": len(incidents), "incidents": incidents})


@api_v1_bp.route("/security/verify-nonce", methods=["POST"])
def api_verify_security_nonce():
    """Verify validity and expiration of a time-bound security nonce."""
    from security_guard import SecurityGuard
    data = request.get_json(silent=True) or {}
    nonce = data.get("nonce")
    subject = data.get("subject")
    secret = os.environ.get("SECRET_KEY") or current_app.config["SECRET_KEY"]   # never one written in the code (UPG-851)

    if not nonce or not subject:
        return api_error("missing_fields", "nonce and subject are required", status=400)

    is_valid, reason = SecurityGuard.verify_time_bound_nonce(nonce, subject, secret)
    return api_success({"valid": is_valid, "message": reason})


# ═══════════════════════════════════════════════════════════════════════════
# REAL-TIME ANALYTICS & EXECUTIVE BI (Phase 11)
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/analytics/events/<event_id>/funnel", methods=["GET"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC"])
def api_event_conversion_funnel(event_id):
    """Retrieve registration-to-attendance conversion funnel metrics."""
    from services_analytics import AnalyticsService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    _event, denied = _event_gate(db, event_id, 'edit_event')
    if denied:
        return denied

    try:
        funnel = AnalyticsService.get_event_conversion_funnel(db, event_id)
        return api_success(funnel)
    except ValueError as e:
        return api_error("not_found", str(e), status=404)
    except Exception as e:
        logger.error("Error calculating funnel: %s", e)
        return api_error("internal_error", str(e), status=500)


@api_v1_bp.route("/analytics/events/<event_id>/throughput", methods=["GET"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC", "EventCoordinator"])
def api_event_throughput(event_id):
    """Retrieve gate check-in scanner velocity and hourly peaks."""
    from services_analytics import AnalyticsService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    _event, denied = _event_gate(db, event_id, 'edit_event', 'check_in')
    if denied:
        return denied

    throughput = AnalyticsService.get_gate_throughput_velocity(db, event_id)
    return api_success(throughput)


@api_v1_bp.route("/analytics/events/<event_id>/demographics", methods=["GET"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC"])
def api_event_demographics(event_id):
    """Retrieve attendee institution, branch, and demographic distributions."""
    from services_analytics import AnalyticsService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    _event, denied = _event_gate(db, event_id, 'edit_event')
    if denied:
        return denied

    demographics = AnalyticsService.get_demographics_summary(db, event_id)
    return api_success(demographics)


@api_v1_bp.route("/analytics/events/<event_id>/executive-summary", methods=["GET"])
@jwt_roles_required(["SuperAdmin", "Admin", "ClubSPOC"])
def api_event_executive_summary(event_id):
    """Retrieve unified executive BI report card for an event."""
    from services_analytics import AnalyticsService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)
    _event, denied = _event_gate(db, event_id, 'edit_event')
    if denied:
        return denied

    try:
        summary = AnalyticsService.get_executive_summary(db, event_id)
        return api_success(summary)
    except ValueError as e:
        return api_error("not_found", str(e), status=404)
    except Exception as e:
        logger.error("Error generating executive summary: %s", e)
        return api_error("internal_error", str(e), status=500)


# ═══════════════════════════════════════════════════════════════════════════
# HEALTH / DOCS
# ═══════════════════════════════════════════════════════════════════════════

@api_v1_bp.route("/", methods=["GET"])
def api_root():
    """API information and available endpoints."""
    return api_success({
        "name": "SapthaEvent API",
        "version": "1.0.0",
        "description": "Industrial-grade college event management API",
        "endpoints": {
            "auth": {
                "POST /api/v1/auth/login": "Authenticate and receive JWT tokens",
                "POST /api/v1/auth/register": "Register a new account",
                "POST /api/v1/auth/refresh": "Refresh access token",
                "POST /api/v1/auth/logout": "Invalidate current token",
            },
            "events": {
                "GET /api/v1/events": "List events (paginated, filterable)",
                "GET /api/v1/events/<id>": "Get event details",
                "POST /api/v1/events": "Create event (SPOC/Admin)",
                "PUT /api/v1/events/<id>": "Update event",
                "POST /api/v1/events/<id>/register": "Register for event",
            },
            "templates": {
                "GET /api/v1/templates": "List pre-built event templates",
                "GET /api/v1/templates/<id>": "Get template specifications",
                "POST /api/v1/events/from-template": "Create event from template",
            },
            "workflow": {
                "POST /api/v1/events/<id>/workflow-transition": "Transition event lifecycle stage",
                "POST /api/v1/registrations/<id>/workflow-transition": "Transition participant stage",
                "GET /api/v1/workflow/history/<type>/<id>": "Get transition audit history",
            },
            "users": {
                "GET /api/v1/users/me": "Get your profile",
                "PUT /api/v1/users/me": "Update your profile",
                "GET /api/v1/achievements": "Get XP and badges",
                "GET /api/v1/registrations": "Your registrations",
            },
            "other": {
                "GET /api/v1/leaderboard/<event_id>": "Event leaderboard",
                "GET /api/v1/notifications": "Your notifications",
                "GET /api/v1/orgs": "List organizations (SuperAdmin)",
                "POST /api/v1/orgs": "Create organization (SuperAdmin)",
            },
            "ai_copilot": {
                "POST /api/v1/ai/copilot/propose": "Generate structured event proposal from prompt",
                "GET /api/v1/ai/copilot/proposals/<id>": "Get proposal for review",
                "POST /api/v1/ai/copilot/proposals/<id>/approve": "Approve and create production event",
            },
        },
    })


# ═══════════════════════════════════════════════════════════════════════════
# AI EVENT COPILOT (PROPOSAL & HUMAN-IN-THE-LOOP APPROVAL)
# ═══════════════════════════════════════════════════════════════════════════
# The admin's only (its button is on the admin dashboard): approving a proposal
# makes the event at once, and a SPOC's event goes through approval (UPG-284).

@api_v1_bp.route("/ai/copilot/propose", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin"])
def api_ai_copilot_propose():
    """Generate structured event proposal from natural language prompt."""
    from services_copilot import AICopilotService
    data = request.get_json(silent=True) or {}
    prompt = data.get("prompt", "").strip()
    if not prompt:
        return api_error("bad_request", "Field 'prompt' is required", status=400)

    db = _db()
    try:
        user_id = g.jwt_user.get("user_id") if hasattr(g, "jwt_user") else "system"
        proposal = AICopilotService.generate_event_proposal(
            prompt,
            organization_id=data.get("organization_id"),
            requested_by=user_id
        )
        if db is not None:
            AICopilotService.save_proposal(db, proposal, user_id)
        return api_success(proposal)
    except Exception as exc:
        logger.error("Error generating AI event proposal: %s", exc)
        return api_error("internal_error", str(exc), status=500)


@api_v1_bp.route("/ai/copilot/proposals/<proposal_id>", methods=["GET"])
@jwt_roles_required(["SuperAdmin", "Admin"])
def api_ai_copilot_get_proposal(proposal_id):
    """Fetch stored AI proposal by ID for review."""
    from services_copilot import AICopilotService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    proposal = AICopilotService.get_proposal(db, proposal_id)
    if not proposal:
        return api_error("not_found", f"Proposal {proposal_id} not found", status=404)
    return api_success(proposal)


@api_v1_bp.route("/ai/copilot/proposals/<proposal_id>/approve", methods=["POST"])
@jwt_roles_required(["SuperAdmin", "Admin"])
def api_ai_copilot_approve(proposal_id):
    """Approve and apply an AI-generated event proposal into a production event."""
    from services_copilot import AICopilotService
    db = _db()
    if db is None:
        return api_error("service_unavailable", "Database not available", status=503)

    reviewer_id = g.jwt_user.get("user_id") if hasattr(g, "jwt_user") else "admin"
    try:
        result = AICopilotService.approve_and_apply_proposal(db, proposal_id, reviewer_id)
        return api_success(result)
    except ValueError as exc:
        return api_error("not_found", str(exc), status=404)
    except Exception as exc:
        logger.error("Error approving AI proposal: %s", exc)
        return api_error("internal_error", str(exc), status=500)


