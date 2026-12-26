"""
routes_upi.py — UPI payments without a payment gateway (UPG-533).

  /payment/upi/settings/<event_id>    the organiser's UPI ID (edit_event)
  /payment/upi/qr/<event_id>.png      the QR for this payer's exact fee
  /payment/upi/pay/<event_id>         POST: the payer's UTR; their seat is held
  /payment/upi/review/<event_id>      the organiser matches UTRs (manage_registrations):
                                      upload a bank statement CSV, or verify/reject one

How verification works, and why a UTR alone never confirms a seat outside
demo mode, is in services_upi.
"""
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, session

import services_upi as upi
from models import db
from utils import login_required

upi_bp = Blueprint('upi', __name__, url_prefix='/payment/upi')


def _event(event_id: str) -> dict:
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=event_id)


def _event_for(event_id: str, permission: str) -> dict:
    from services_permission import can
    event = _event(event_id)
    if not can(session, permission, event, db=db):
        abort(403)
    return event


def _pending(event_id: str) -> dict:
    """This payer's pending registration for the event, with a reg_id kept in
    the session so the QR's note and the held seat agree."""
    reg = session.get('pending_reg_data') or {}
    if str(reg.get('event_id') or '') != str(event_id):
        abort(404)
    if not reg.get('reg_id'):
        from utils import generate_reg_id
        reg = dict(reg, reg_id=generate_reg_id())
        session['pending_reg_data'] = reg
    return reg


def _amount(event: dict, reg: dict, coupon: str = '') -> float:
    from services_payments import PaymentError, priced_as, server_price
    try:
        return server_price(db, event['id'], event, coupon.strip().upper(), **priced_as(reg))['amount_inr']
    except PaymentError as exc:
        raise upi.UpiError(str(exc))


def _note(reg: dict) -> str:
    return f"SapthaEvent {reg['reg_id']}"


# ── The organiser's UPI ID ──────────────────────────────────────────────────

@upi_bp.route('/settings/<event_id>', methods=['GET', 'POST'])
@login_required
def settings(event_id):
    event = _event_for(event_id, 'edit_event')
    if request.method == 'POST':
        try:
            clean = upi.clean_settings(request.form.get('vpa', ''), request.form.get('payee', ''))
        except upi.UpiError as exc:
            flash(str(exc), 'danger')
            return redirect(request.path)
        db.collection('events').document(event_id).update({'upi': clean})
        from utils import log_action
        log_action(db, 'UPI_SETTINGS_SAVED',
                   f"{session.get('user_id')}: event {event_id}, UPI {'on' if clean['vpa'] else 'off'}")
        flash("UPI ID saved. Paying participants now see its QR code at checkout." if clean['vpa']
              else "UPI payments are off for this event.", 'success')
        return redirect(request.path)
    return render_template('payment/upi_settings.html', event=event, event_id=event_id,
                           upi=event.get('upi') or {}, verifier=upi.verifier_name(),
                           demo=upi.demo_mode())


# ── The payer: QR and UTR ───────────────────────────────────────────────────

@upi_bp.route('/qr/<event_id>.png')
def qr(event_id):
    event = _event(event_id)
    conf = upi.settings(event)
    if not conf:
        abort(404)
    reg = _pending(event_id)
    try:
        amount = _amount(event, reg, request.args.get('coupon', ''))
    except upi.UpiError:
        abort(400)
    png = upi.qr_png(upi.pay_link(conf['vpa'], conf['payee'] or event.get('title', ''), amount, _note(reg)))
    return Response(png, mimetype='image/png', headers={'Cache-Control': 'private, no-store'})


def _hold(event_id: str, event: dict, reg: dict) -> str:
    """Hold their seat as pending_payment (counted against capacity, like a
    waitlist promotion). Returns '' or the reason it can't be held."""
    from routes_payment import _existing_registration
    from utils import AlreadyRegistered, RegistrationExists, create_registration, safe_int
    blocking, held = _existing_registration(event_id, reg.get('lead_email', ''), reg['reg_id'])
    if blocking is not None:
        return 'already_registered'
    if held is not None:
        held.reference.update({'payment_status': 'UPI paid, being verified'})
        return ''
    cap = (safe_int((event.get('limits') or {}).get('max_participants', 0))
           or safe_int(event.get('capacity', 0)))
    if cap and safe_int(event.get('registration_count', 0)) >= cap:
        return 'event_full'
    import services_ticket_types as tt
    ticket = tt.find(event, reg.get('ticket_type_id', ''))
    if ticket is not None and not tt.take_seat(event_id, ticket):
        return 'ticket_sold_out'
    data = dict(reg, status='pending_payment', payment_status='UPI paid, being verified',
                payment_method='UPI')
    try:
        create_registration(db, reg['reg_id'], data)
    except (AlreadyRegistered, RegistrationExists):
        if ticket is not None:
            tt.give_back_seat(event_id, ticket['id'])
        return 'already_registered'
    from google.cloud import firestore
    db.collection('events').document(event_id).update({'registration_count': firestore.Increment(1)})
    return ''


HOLD_ERRORS = {
    'already_registered': "You are already registered for this event.",
    'event_full': "The event filled up before your payment. Don't pay; if you already did, "
                  "contact the organiser for a refund.",
    'ticket_sold_out': "That ticket type sold out before your payment. Don't pay; if you already did, "
                       "contact the organiser for a refund.",
}


@upi_bp.route('/pay/<event_id>', methods=['POST'])
def pay(event_id):
    event = _event(event_id)
    conf = upi.settings(event)
    if not conf:
        abort(404)
    reg = _pending(event_id)
    coupon = request.form.get('coupon', '')
    back = f'/payment/checkout/{event_id}'
    try:
        amount = _amount(event, reg, coupon)
        upi.check_utr(db, request.form.get('utr', ''))
    except upi.UpiError as exc:
        flash(str(exc), 'danger')
        return redirect(back)
    problem = _hold(event_id, event, reg)
    if problem:
        flash(HOLD_ERRORS.get(problem, problem), 'warning')
        return redirect(f'/event/{event_id}')
    try:
        record = upi.submit(db, event_id, reg['reg_id'], reg.get('lead_email', ''), amount,
                            request.form.get('utr', ''), conf['vpa'])
    except upi.UpiError as exc:   # the same UTR arrived from another tab
        flash(str(exc), 'danger')
        return redirect(back)
    if coupon.strip():
        from routes_payment import _use_coupon
        _use_coupon(event_id, coupon.strip().upper())
    session.pop('pending_reg_data', None)
    if record.get('status') == upi.VERIFIED:
        from routes_payment import _after_payment_url
        return redirect(_after_payment_url({
            'reg_id': reg['reg_id'], 'email': reg.get('lead_email', ''),
            'event_title': event.get('title', ''), 'event_date': event.get('date', ''),
            'venue': event.get('venue', '')}))
    return render_template('payment/upi_submitted.html', event=event, event_id=event_id,
                           amount=amount, last4=record.get('utr_last4'), reg_id=reg['reg_id'])


# ── The organiser: matching UTRs ────────────────────────────────────────────

@upi_bp.route('/review/<event_id>', methods=['GET', 'POST'])
@login_required
def review(event_id):
    event = _event_for(event_id, 'manage_registrations')
    actor = session.get('user_id') or 'organiser'
    if request.method == 'POST':
        action = request.form.get('action', '')
        try:
            if action == 'statement':
                file = request.files.get('statement')
                if not file or not file.filename:
                    raise upi.UpiError("Choose the bank statement file (CSV) first.")
                counts = upi.match_statement(db, event_id, file.read(5 * 1024 * 1024 + 1), actor)
                flash(f"Statement checked: {counts['verified']} verified, {counts['wrong_amount']} with a "
                      f"different amount, {counts['not_found']} not on it yet.", 'success')
            elif action in ('verify', 'reject'):
                pid = request.form.get('payment_id', '')
                doc = db.collection(upi.COLLECTION).document(pid).get()
                if not doc.exists or (doc.to_dict() or {}).get('event_id') != event_id:
                    abort(404)
                upi.decide(db, pid, upi.VERIFIED if action == 'verify' else upi.REJECTED, actor, 'manual',
                           request.form.get('reason', ''))
                flash("Payment verified: their seat is confirmed and the ticket is on its way."
                      if action == 'verify' else "Payment marked as not received. Their seat stays held "
                      "so they can pay again.", 'success')
        except upi.UpiError as exc:
            flash(str(exc), 'danger')
        return redirect(request.path)
    rows = upi.for_event(db, event_id)
    from utils_pagination import paginate_items
    page = paginate_items(rows, ('utr', 'email', 'reg_id', 'status'))
    return render_template('payment/upi_review.html', event=event, event_id=event_id, page=page,
                           waiting=sum(1 for r in rows if r.get('status') == upi.SUBMITTED),
                           verifier=upi.verifier_name())
