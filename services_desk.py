"""
services_desk.py: the walk-in desk (UPG-221).

A walk-in is registered on the event's own form, as online: its questions, its
team and members, its ticket types, its seats and the privacy consent, which
the person gives at the desk. Two things differ: whoever is at the desk takes
the fee in cash or by UPI, and the person is let in straight away, by the same
check-in the gate's scanner uses.
"""
import logging

logger = logging.getLogger(__name__)

SOURCE = 'walk_in'
PAYMENT_MODES = ('Cash', 'UPI')
CHOOSE_PAYMENT = 'Choose how the fee was paid: cash or UPI.'


def takes_walk_ins(event) -> bool:
    """The desk is for events whose status lets them run on their day."""
    from services_workflow import is_event_day_status
    return is_event_day_status(event)


def full(db, event_id: str, event: dict) -> str:
    """Why nobody more can be registered at the desk, '' while a seat is free.
    The desk counts seats as the online form does, and doesn't pass the line."""
    from services_waitlist import joins_waitlist
    from utils import safe_int
    limit = safe_int((event.get('limits') or {}).get('max_participants', 0)) or safe_int(event.get('capacity', 0))
    taken = safe_int(event.get('registration_count', 0))
    if not joins_waitlist(db, event_id, event, taken, limit):
        return ''
    if taken >= limit:
        return (f"Every seat is taken ({taken} of {limit}), so nobody more can be registered here. The SPOC can "
                "raise the seat limit, or add a team past it from the registrations page.")
    return ("The free seats are kept for the people on the waitlist, so nobody can be registered here. The SPOC "
            "accepts people from the waitlist on the registrations page.")


def payment(fee: float, mode: str) -> dict:
    """What the registration says about money: the fee this person owes, taken
    at the desk; nothing for a free one."""
    if fee > 0:
        return {'payment_status': 'Paid', 'amount_paid': fee, 'payment_mode': mode}
    return {'payment_status': 'Free', 'amount_paid': 0}


def let_in(reg_id: str, actor) -> tuple:
    """Check the walk-in in by the gate's own check-in: (went well, how it went)."""
    from routes_ticket import check_in
    body, _ = check_in(reg_id, actor, source='desk')
    if body.get('success'):
        return True, 'Checked in.'
    return False, f"Not checked in: {body.get('message') or 'the gate refused the ticket.'}"


def email_ticket(event: dict, reg_id: str, email: str, name: str) -> bool:
    """The ticket with the QR code the scanners accept (the desk used to send a
    code holding the registration number, which they refuse). Nothing for an
    event that keeps tickets on its portal page (UPG-195)."""
    import services_hackathon
    if not services_hackathon.email_allowed(event, 'ticket'):
        return False
    from services_registration_state import later_last_day
    from tasks.email_tasks import ticket_qr_png
    from utils import venue_label
    from utils_email import send_ticket_email
    try:
        return bool(send_ticket_email(email, name, event.get('title', 'Event'), reg_id, qr_bytes=ticket_qr_png(reg_id),
                                      event_date=event.get('date', ''), venue=venue_label(event),
                                      last_day=later_last_day(event)))
    except Exception:   # they are registered and in; the ticket is on their page too
        logger.warning('The desk could not email the ticket of %s', reg_id, exc_info=True)
        return False


def needs_the_form(event: dict, schema: dict) -> bool:
    """Whether this event asks more than a name, email, phone and USN: a team,
    another question that must be answered, or a ticket type to choose."""
    import services_ticket_types
    from routes_forms import LAYOUT_TYPES, team_limits
    basics = {'full_name', 'name', 'email', 'phone', 'usn', 'team_name'}
    return (team_limits(event)[1] > 1 or bool(services_ticket_types.types_for(event))
            or any(f.get('required') and f.get('id') not in basics and f.get('type') not in LAYOUT_TYPES
                   for f in schema.get('fields') or []))
