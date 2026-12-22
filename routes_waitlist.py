"""
routes_waitlist.py — Waitlist System with Auto-Promotion for SapthaEvent

Manages event waitlists with automatic promotion when spots open up.
Sends email/push notifications on promotion.

Blueprint prefix: /waitlist
"""
import logging
import datetime
import uuid
from typing import Optional

from flask import Blueprint, request, session, jsonify
try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None

from utils import login_required, role_required, safe_int

logger = logging.getLogger(__name__)
waitlist_bp = Blueprint("waitlist", __name__, url_prefix="/waitlist")


def _db():
    from app import db
    return db


def _event_or_403(db, event_id: str, permission: str) -> dict:
    """The event, for someone with this permission on it; 404 or 403 otherwise."""
    from flask import abort
    from services_permission import can
    doc = db.collection("events").document(event_id).get()
    if not doc.exists:
        abort(404)
    event = dict(doc.to_dict() or {}, id=event_id)
    if not can(session, permission, event, db=db):
        abort(403)
    return event


@waitlist_bp.route("/join/<event_id>", methods=["POST"])
@login_required
def join_waitlist(event_id):
    """Join the waitlist for a full event."""
    db = _db()
    email = session["user_id"]
    data = request.get_json(silent=True) or {}

    # Check event exists and is full
    ev_doc = db.collection("events").document(event_id).get()
    if not ev_doc.exists:
        return jsonify({"error": "Event not found"}), 404

    ev = ev_doc.to_dict()
    from routes_forms import registration_closed
    if registration_closed(ev):              # the form's own rule (UPG-117), not only the old "active"
        return jsonify({"error": "Registration is closed for this event."}), 400

    # Check not already on waitlist
    existing = (
        db.collection("waitlists")
        .where(filter=FieldFilter("event_id", "==", event_id))
        .where(filter=FieldFilter("user_email", "==", email))
        .where(filter=FieldFilter("status", "==", "waiting"))
        .limit(1)
        .stream()
    )
    if any(True for _ in existing):
        return jsonify({"error": "Already on waitlist"}), 409

    # Check not already registered
    existing_reg = (
        db.collection("registrations")
        .where(filter=FieldFilter("event_id", "==", event_id))
        .where(filter=FieldFilter("lead_email", "==", email))
        .limit(1)
        .stream()
    )
    if any(True for _ in existing_reg):
        return jsonify({"error": "Already registered for this event"}), 409

    # Calculate position
    current_count = 0
    for _ in (
        db.collection("waitlists")
        .where(filter=FieldFilter("event_id", "==", event_id))
        .where(filter=FieldFilter("status", "==", "waiting"))
        .stream()
    ):
        current_count += 1

    wl_id = str(uuid.uuid4())
    wl_data = {
        "id": wl_id,
        "event_id": event_id,
        "email": email,
        "user_email": email,
        "name": data.get("name", session.get("name", "")),
        "phone": data.get("phone", ""),
        "position": current_count + 1,
        "status": "waiting",
        "joined_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    db.collection("waitlists").document(wl_id).set(wl_data)
    from services_waitlist import place_in_line
    place = place_in_line(db, event_id, email) or current_count + 1   # join order (UPG-114)

    # Notify user
    try:
        from routes_notifications_v2 import create_notification
        create_notification(
            db, user_email=email, notif_type="system_alert",
            title=f"Waitlisted for {ev.get('title', 'event')}",
            message=f"You are #{place} on the waitlist. We'll notify you if a spot opens.",
            link=f"/event/{event_id}",
        )
    except Exception:
        pass

    return jsonify({
        "message": "Added to waitlist",
        "position": place,
        "waitlist_id": wl_id,
    }), 201


@waitlist_bp.route("/status/<event_id>", methods=["GET"])
@login_required
def waitlist_status(event_id):
    """Check waitlist position."""
    db = _db()
    email = session["user_id"]

    for doc in (
        db.collection("waitlists")
        .where(filter=FieldFilter("event_id", "==", event_id))
        .where(filter=FieldFilter("user_email", "==", email))
        .where(filter=FieldFilter("status", "==", "waiting"))
        .limit(1)
        .stream()
    ):
        from services_waitlist import place_in_line
        return jsonify({"on_waitlist": True, "position": place_in_line(db, event_id, email), "id": doc.id})

    return jsonify({"on_waitlist": False})


@waitlist_bp.route("/leave/<event_id>", methods=["DELETE"])
@login_required
def leave_waitlist(event_id):
    """Leave the waitlist."""
    db = _db()
    email = session["user_id"]

    for doc in (
        db.collection("waitlists")
        .where(filter=FieldFilter("event_id", "==", event_id))
        .where(filter=FieldFilter("user_email", "==", email))
        .where(filter=FieldFilter("status", "==", "waiting"))
        .limit(1)
        .stream()
    ):
        db.collection("waitlists").document(doc.id).update({"status": "cancelled"})
        return jsonify({"message": "Removed from waitlist"})

    return jsonify({"error": "Not on waitlist"}), 404


@waitlist_bp.route("/promote/<event_id>", methods=["POST"])
@role_required(["ClubSPOC", "Admin", "Coordinator"])
def promote_next(event_id):
    """Manually promote the next person on the waitlist: the event's hosting
    SPOC only (UPG-232), as the registrations page's Accept."""
    db = _db()
    _event_or_403(db, event_id, "edit_event")
    result = auto_promote(db, event_id)
    if result:
        return jsonify({"message": f"Promoted: {result['user_email']}", "promoted": result})
    return jsonify({"message": "No one on the waitlist to promote"})


@waitlist_bp.route("/list/<event_id>", methods=["GET"])
@role_required(["ClubSPOC", "Admin", "Coordinator"])
def view_waitlist(event_id):
    """View the waitlist for an event: its organisers only (UPG-232), because
    it holds each person's contact details and form answers."""
    from services_waitlist import waiting
    db = _db()
    _event_or_403(db, event_id, "manage_registrations")
    # In join order, each with their place now (UPG-114), not the place they joined at
    waitlist = [dict(wl, id=wl_id, position=place)
                for place, (wl_id, wl) in enumerate(waiting(db, event_id), start=1)]
    return jsonify({"waitlist": waitlist, "total": len(waitlist)})


def promotion_terms(ev: dict, reg_id: str, reg_data: Optional[dict] = None) -> dict:
    """How a waitlist promotion is recorded and announced (BLK-03).

    A paid event's seat is held as pending_payment with a pay link and is
    confirmed only after a verified payment; a free event is confirmed.
    Used by auto_promote and tasks.waitlist_tasks.promote_from_waitlist.
    An event with ticket types is paid when the chosen type costs something
    (UPG-155), one with group fees when the person's group pays (UPG-188).
    """
    title = ev.get("title", "Event")
    # Priced as the registration form prices the same person: their ticket type,
    # else their group's fee, else the event's (UPG-188)
    import services_payments as payments
    asked = payments.priced_as(reg_data or {})
    priced = dict(ev, entry_fee=safe_int(ev.get("entry_fee", 0)) or safe_int(ev.get("fee", 0)))
    try:
        is_paid = payments.registration_fee(priced, asked["participant_type"], asked["ticket_type"],
                                            asked["member_count"]) > 0
    except payments.PaymentError:   # a ticket type the event no longer has
        is_paid = False
    pay_path = f"/payment/pay/{reg_id}"
    from utils_email import _base_url
    base_url = _base_url()
    if is_paid:
        return {
            "is_paid": True, "status": "pending_payment", "payment_status": "Pending",
            "notif_title": f"A spot opened: pay to confirm {title}",
            "notif_message": "A spot opened up for you. Pay the fee to confirm your registration.",
            "link": pay_path,
            "subject": f"A seat opened for {title}: pay to confirm",
            "email_line": f"Pay the fee to confirm your seat: {base_url}{pay_path}\n",
        }
    return {
        "is_paid": False, "status": "Confirmed", "payment_status": "Free",
        "notif_title": f"You're in! {title}",
        "notif_message": "A spot opened up and you've been promoted from the waitlist!",
        "link": f"/event/{ev.get('id', '')}" if ev.get("id") else "/participant/dashboard",
        "subject": f"Great news! Your waitlist spot for {title} is confirmed",
        "email_line": "Your registration is now confirmed.\n",
    }


def moves_up_on_its_own(db, event_id: str) -> bool:
    """Whether a freed seat goes to the first in line by itself. Not when the
    event's SPOC switched it off (UPG-243): then the seat waits for the SPOC's
    Accept. Checked by the cancel task, not by the SPOC's "promote next"."""
    from services_waitlist import auto_moves_up
    ev = db.collection("events").document(event_id).get()
    if ev.exists and not auto_moves_up(ev.to_dict() or {}):
        logger.info("Waitlist of event %s: a seat is free; waiting for the SPOC to accept", event_id)
        return False
    return True


def auto_promote(db, event_id: str):
    """Promote the next person on the waitlist.

    Called when a registration is cancelled (when the seat moves up on its
    own, `moves_up_on_its_own`) and by the SPOC's "promote next". Creates a
    registration for the promoted user and sends them a notification.
    """
    # The first in line by join order (UPG-112, UPG-114)
    from services_waitlist import waiting
    for wl_id, wl in waiting(db, event_id)[:1]:
        promoted = promote_entry(db, event_id, wl_id, wl)
        # Already registered another way: they don't need the seat; the next
        # person in line gets it (UPG-115)
        return promoted if promoted else auto_promote(db, event_id)
    return None


def promote_entry(db, event_id: str, wl_id: str, wl: dict, announce: bool = True):
    """Register this waitlist entry, as the first in line is (auto_promote),
    or as the SPOC chose it (UPG-230): a paid event holds the seat for
    payment, a free one is confirmed with a ticket; the person is told
    (with announce=False, the caller tells them). None, with the entry marked
    already_registered, when they already have a registration for the event."""
    email = wl.get("user_email") or wl.get("email", "")
    name = wl.get("name", "Participant")

    # Update waitlist status
    db.collection("waitlists").document(wl_id).update({
        "status": "promoted",
        "promoted_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    })

    # Create registration
    ev_doc = db.collection("events").document(event_id).get()
    ev = ev_doc.to_dict() if ev_doc.exists else {}

    reg_data = wl.get("reg_data") or {}
    reg_id = reg_data.get("reg_id") or str(uuid.uuid4())
    terms = promotion_terms(dict(ev, id=event_id), reg_id, reg_data)
    status, payment_status = terms["status"], terms["payment_status"]
    if reg_data:
        reg_data.update({
            "reg_id": reg_id,
            "status": status,
            "payment_status": payment_status,
            "attendance": "Pending",
            "source": "waitlist_promotion",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
    else:
        reg_data = {
            "reg_id": reg_id,
            "event_id": event_id,
            "event_title": ev.get("title", ""),
            "lead_name": name,
            "lead_email": email,
            "lead_phone": wl.get("phone", ""),
            "status": status,
            "payment_status": payment_status,
            "attendance": "Pending",
            "source": "waitlist_promotion",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
    try:
        db.collection("registrations").document(reg_id).set(reg_data)
    except Exception as exc:
        from utils import is_active_duplicate
        if not is_active_duplicate(exc):
            raise
        db.collection("waitlists").document(wl_id).update({"status": "already_registered"})
        return None

    # The promoted seat counts against its ticket type (UPG-155); the
    # event's own seat limit already let them in
    import services_ticket_types as tt
    promoted_ticket = tt.find(ev, reg_data.get("ticket_type_id", ""))
    if promoted_ticket is not None:
        tt.take_seat(event_id, dict(promoted_ticket, seats=0))

    # Free promotions are confirmed immediately, so issue the same signed
    # ticket that a normal registration receives.  Paid promotions remain
    # pending payment and receive their ticket after payment is verified.
    if status == "Confirmed":
        from services_ticket import TicketService
        TicketService.issue_ticket(
            db,
            event_id=event_id,
            registration_id=reg_id,
            user_email=reg_data.get("lead_email") or email,
            lead_name=reg_data.get("lead_name") or name,
            ticket_type=(reg_data.get("ticket_type_name") or reg_data.get("ticket_tier")
                         or reg_data.get("ticket_type")
                         or "General"),
        )

    # Each member the lead listed: a link to confirm and set a password, as a
    # registration from the form sends (UPG-209); a paid seat sends them once
    # it's paid (routes_payment._complete_registration)
    if status == "Confirmed":
        import services_team_confirm   # never raises: the lead or organiser can resend
        services_team_confirm.after_registration(db, reg_id, reg_data, dict(ev, id=event_id))

    # Increment count
    try:
        from google.cloud.firestore_v1 import Increment
    except Exception:
        google = None
    db.collection("events").document(event_id).update({
        "registration_count": Increment(1),
    })

    promoted = {
        "user_email": email,
        "registration_id": reg_id,
        "reg_id": reg_id,
        "status": status,
        "registration": reg_data,
    }
    # The person is told here, unless the caller tells them itself (the
    # SPOC's Accept, UPG-235): a portal notice to everyone on the team, and
    # ONE email to the one who joined — registered or pay, and a set-password
    # link when they have no password yet — also in a portal-mode hackathon,
    # and one reminder a day later if something is left to do (UPG-240)
    if announce:
        import services_hackathon
        team = dict(reg_data, lead_email=reg_data.get("lead_email") or email)
        try:
            services_hackathon.notify(db, dict(ev, id=event_id), team, terms["notif_title"],
                                      terms["notif_message"], link=terms["link"], kind="waitlist_promoted")
        except Exception:
            logger.warning("Waitlist promotion notice for %s failed", reg_id, exc_info=True)
        try:
            import services_seat_email
            services_seat_email.tell(db, dict(ev, id=event_id), promoted, how="freed")
        except Exception:
            logger.warning("Waitlist promotion email for %s failed", reg_id, exc_info=True)

    logger.info("Waitlist promotion: %s for event %s", email, event_id)
    return promoted
