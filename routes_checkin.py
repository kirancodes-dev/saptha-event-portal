"""
routes_checkin.py — Secure Check-in Engine (Self check-in & Kiosk)
=================================================================
Roles & Permissions:
- Kiosk search and confirm: Requires staff login (COORD_ROLES) and event management permission.
- Venue QR code: Generates a short-lived (10-minute) cryptographically signed token.
- Self check-in submit: Requires logged-in participant owning the registration + valid signed venue code.
- Kiosk search: Requires event_id, queries only that event, caps at 20, returns NO emails or phone numbers.
"""
import datetime
import logging
from flask import (Blueprint, flash, jsonify, redirect, render_template,
                   request, session, current_app, Response, abort)
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None

from models import db
from services_registration_state import own_team
from services_workflow import is_event_day_status
from utils import log_action, login_required, role_required

logger = logging.getLogger(__name__)

checkin_bp = Blueprint('checkin', __name__, url_prefix='/checkin')

COORD_ROLES = ['ClubSPOC', 'Coordinator', 'EventCoordinator', 'SuperAdmin', 'Super Admin', 'Admin']


def _db():
    try:
        from app import db as app_db
        if app_db is not None:
            return app_db
    except Exception:
        pass
    return db


def _get_venue_serializer():
    secret = current_app.config.get('SECRET_KEY')
    if not secret:
        raise RuntimeError("SECRET_KEY must be configured in Flask application.")
    return URLSafeTimedSerializer(secret, salt='venue-qr-checkin-salt')


def _can_manage_event(user_email: str, user_role: str, event_data: dict, user_category: str = 'General') -> bool:
    if not user_email:
        return False
    from services_permission import can
    user_dict = {
        'user_id': user_email,
        'email': user_email,
        'role': user_role,
        'category': user_category,
    }
    if event_data:
        evt_dict = dict(event_data)
        return can(user_dict, 'check_in', evt_dict, db=_db())
    return can(user_dict, 'check_in', None, db=_db())


# ── 1. Venue QR landing page ──────────────────────────────────────────
@checkin_bp.route('/<event_id>')
def self_checkin_page(event_id):
    event_doc = _db().collection('events').document(event_id).get()
    if not event_doc.exists:
        return render_template('404.html'), 404

    event = event_doc.to_dict()
    event['id'] = event_id

    if not event.get('allow_self_checkin'):
        return render_template('public/checkin_disabled.html', event=event)

    if not is_event_day_status(event):
        return render_template('public/checkin_closed.html', event=event)

    code = request.args.get('code', '').strip()
    pre_email = session.get('user_id') if session.get('role') == 'Student' else ''
    return render_template('public/self_checkin.html', event=event, pre_email=pre_email, code=code)


# ── 2. Submit self check-in ───────────────────────────────────────────
@checkin_bp.route('/<event_id>/submit', methods=['POST'])
@login_required
def submit_self_checkin(event_id):
    # Require logged-in participant
    user_email = session.get('user_id', '').lower().strip()
    if not user_email:
        flash("Please log in to check in to this event.", "warning")
        return redirect('/login')

    event_doc = _db().collection('events').document(event_id).get()
    if not event_doc.exists:
        return jsonify({'error': 'Event not found'}), 404

    event = event_doc.to_dict()
    if not event.get('allow_self_checkin'):
        return jsonify({'error': 'Self check-in is not enabled for this event'}), 403
    if not is_event_day_status(event):
        return jsonify({'error': 'This event is not running'}), 400

    # Validate short-lived venue code
    code = (request.form.get('code') or request.args.get('code') or '').strip()
    if not code:
        flash("Invalid or missing venue QR code. Please scan the current venue QR code at the desk.", "danger")
        return redirect(f'/checkin/{event_id}')

    serializer = _get_venue_serializer()
    try:
        payload = serializer.loads(code, max_age=600)  # ~10 minutes
        if str(payload.get('event_id')) != str(event_id):
            flash("Venue QR code is for a different event.", "danger")
            return redirect(f'/checkin/{event_id}')
    except SignatureExpired:
        flash("Venue QR code has expired. Please rescan the live venue screen.", "danger")
        return redirect(f'/checkin/{event_id}')
    except (BadSignature, Exception):
        flash("Invalid venue QR code. Tampering detected.", "danger")
        return redirect(f'/checkin/{event_id}')

    # Find registration belonging to the logged-in user: one they lead, else one
    # they're a member of; a live one before one that was cancelled (UPG-215)
    import services_entry
    regs = list(
        _db().collection('registrations')
          .where(filter=FieldFilter('event_id', '==', event_id))
          .where(filter=FieldFilter('lead_email', '==', user_email))
          .stream()
    )
    if not any(not services_entry.inactive(r.to_dict()) for r in regs):
        all_regs = _db().collection('registrations').where(filter=FieldFilter('event_id', '==', event_id)).stream()
        regs += [r for r in all_regs
                 if any((m.get('email') or '').lower() == user_email
                        for m in (r.to_dict() or {}).get('members') or [] if isinstance(m, dict))]
    regs.sort(key=lambda r: services_entry.inactive(r.to_dict()))

    if not regs:
        flash("No registration found under your account for this event.", "danger")
        return redirect(f'/checkin/{event_id}')

    reg_doc  = regs[0]
    reg      = reg_doc.to_dict()
    reg_id   = reg_doc.id

    # The scanner's own refusals (UPG-215): cancelled, not confirmed, not paid
    from routes_ticket import payment_allows_entry
    why = ''
    if services_entry.inactive(reg):
        why = f"This registration was {str(reg.get('status')).strip().lower()}."
    elif str(reg.get('status') or '').strip().lower() in ('waitlisted', 'pending', 'pending_payment'):
        why = "Your registration isn't confirmed yet."
    elif reg.get('attendance') != 'Present' and not payment_allows_entry(reg, event):
        why = "Your payment isn't complete yet."
    if why:
        log_action(_db(), "CHECKIN_REFUSED", f"Reg {reg_id}: {why} (self check-in)")
        flash(f"{why} {services_entry.SEE_DESK}", "warning")
        return redirect(f'/checkin/{event_id}')

    days = services_entry.days_with_today(event, reg)
    if reg.get('attendance') == 'Present':
        if days != sorted(reg.get('attendance_days') or []):   # another day of the event (UPG-379)
            _db().collection('registrations').document(reg_id).update({'attendance_days': days})
        return render_template('public/checkin_already.html',
                               event=event, name=reg.get('lead_name', ''))

    # The SPOC's entry list (UPG-214): no reason given to the student
    if not services_entry.may_enter(event, reg):
        services_entry.note_refused(_db(), reg_id, reg)
        log_action(_db(), "CHECKIN_REFUSED", f"Reg {reg_id}: not on the entry list (self check-in)")
        flash(services_entry.SEE_DESK, "warning")
        return redirect(f'/checkin/{event_id}')

    checkin_time = datetime.datetime.now().strftime("%H:%M:%S")
    _db().collection('registrations').document(reg_id).update({
        'attendance':        'Present',
        'checkin_time':      checkin_time,
        'attendance_days':   days,
        'self_checkin':      True,
    })

    # Award +150 XP for self check-in
    try:
        from routes_gamification import award_xp
        award_xp(user_email, 150)
    except Exception:
        pass

    return render_template('public/checkin_success.html',
                           event=event,
                           name=reg.get('lead_name', ''),
                           team=own_team(reg.get('team_name')),
                           checkin_time=checkin_time)


# ── 3. SPOC: toggle self-checkin on/off ────────────────────────────────
@checkin_bp.route('/toggle/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def toggle_self_checkin(event_id):
    user_email = session.get('user_id')
    user_role  = session.get('role', '')
    user_cat   = session.get('category', 'General')

    event_doc = _db().collection('events').document(event_id).get()
    if not event_doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    event_data = event_doc.to_dict() or {}
    if not _can_manage_event(user_email, user_role, event_data, user_cat):
        abort(403)

    current = event_data.get('allow_self_checkin', False)
    _db().collection('events').document(event_id).update({'allow_self_checkin': not current})
    state = 'enabled' if not current else 'disabled'
    flash(f"Self check-in {state} for this event.", "success")
    return redirect('/spoc/dashboard')


# ── 4. SPOC: get venue QR PNG ─────────────────────────────────────────
@checkin_bp.route('/venue_qr/<event_id>')
@login_required
@role_required(COORD_ROLES)
def venue_qr(event_id):
    """Return a short-lived (~10 min) QR code PNG for the venue self-checkin URL."""
    user_email = session.get('user_id')
    user_role  = session.get('role', '')
    user_cat   = session.get('category', 'General')

    event_doc = _db().collection('events').document(event_id).get()
    if not event_doc.exists:
        return jsonify({'error': 'Event not found'}), 404

    event_data = event_doc.to_dict() or {}
    if not _can_manage_event(user_email, user_role, event_data, user_cat):
        return jsonify({'error': 'Forbidden'}), 403

    import io
    try:
        import qrcode
    except ImportError:
        return jsonify({'error': 'qrcode library not installed'}), 500

    # Generate ~10-minute signed token
    serializer = _get_venue_serializer()
    venue_code = serializer.dumps({'event_id': str(event_id)})

    from utils_email import _base_url  # BASE_URL, never the request's host (BLK-16)
    url = f"{_base_url()}/checkin/{event_id}?code={venue_code}"
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return Response(buf.read(), mimetype='image/png')


# ── 5. Live Self-Serve Check-in Kiosk Interface ────────────────────────
@checkin_bp.route('/kiosk')
@login_required
@role_required(COORD_ROLES)
def kiosk_page():
    user_email = session.get('user_id')
    user_role  = session.get('role', '')
    user_cat   = session.get('category', 'General')
    event_id   = request.args.get('event_id', '').strip()

    all_events = _db().collection('events').stream()
    managed_events = []
    for edoc in all_events:
        edata = edoc.to_dict() or {}
        edata['id'] = edoc.id
        if _can_manage_event(user_email, user_role, edata, user_cat):
            managed_events.append(edata)

    return render_template('public/kiosk.html', events=managed_events, selected_event_id=event_id)


@checkin_bp.route('/kiosk/search', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def kiosk_search():
    user_email = session.get('user_id')
    user_role  = session.get('role', '')
    user_cat   = session.get('category', 'General')

    data = request.get_json(silent=True) or {}
    event_id = (data.get('event_id') or request.args.get('event_id') or '').strip()
    if not event_id:
        return jsonify({'success': False, 'error': 'event_id is required'}), 400

    event_doc = _db().collection('events').document(event_id).get()
    if not event_doc.exists:
        return jsonify({'success': False, 'error': 'Event not found'}), 404

    event_data = event_doc.to_dict() or {}
    if not _can_manage_event(user_email, user_role, event_data, user_cat):
        return jsonify({'success': False, 'error': 'Forbidden'}), 403

    query = (data.get('query') or '').strip()
    if not query:
        return jsonify({'success': True, 'results': []})

    query_lower = query.lower()
    event_title = event_data.get('title', 'Event')
    results = []
    seen_ids = set()

    from routes_ticket import _ist_today
    today = _ist_today()
    no_usn = {}     # {the lead's email: their result}, only to look up the department

    def add_to_results(doc_id, reg_data):
        if doc_id in seen_ids or len(results) >= 20:
            return
        # ONLY return reg id, name, USN or department, team name, attendance
        # status, whether they are in today, event_title.
        # NEVER return lead_email, member emails, or phone numbers.
        lead = str(reg_data.get('lead_email') or '').strip().lower()
        people = [m for m in reg_data.get('members') or [] if isinstance(m, dict)]
        usn = str(reg_data.get('usn') or next((m.get('usn') for m in people if m.get('usn') and (
            m.get('role') == 'Lead' or str(m.get('email') or '').strip().lower() == lead)), '') or '').strip().upper()
        days = reg_data.get('attendance_days') or []
        results.append({
            'reg_id': str(doc_id),
            'event_title': event_title,
            'lead_name': reg_data.get('lead_name', ''),
            'team_name': own_team(reg_data.get('team_name')),
            'attendance': reg_data.get('attendance', 'Pending'),
            # Two people share a name; and who came yesterday still checks in today (UPG-863)
            'told_apart': usn,
            'in_today': str(reg_data.get('attendance') or '').strip().lower() == 'present' and (not days or today in days),
        })
        if lead and not usn:
            no_usn[lead] = results[-1]
        seen_ids.add(doc_id)

    # 1. Exact Reg ID Lookup (within this event only)
    try:
        reg_doc = _db().collection('registrations').document(query).get()
        if reg_doc.exists:
            r_dict = reg_doc.to_dict()
            if str(r_dict.get('event_id')) == str(event_id):
                add_to_results(reg_doc.id, r_dict)
    except Exception:
        pass

    # 2. Query only this event
    try:
        regs = _db().collection('registrations').where(filter=FieldFilter('event_id', '==', str(event_id))).stream()
        for r in regs:
            if len(results) >= 20:
                break
            reg = r.to_dict()
            if str(reg.get('event_id')) != str(event_id):
                continue
            lead_name = (reg.get('lead_name') or '').lower()
            team_name = (reg.get('team_name') or '').lower()

            if query_lower in lead_name or query_lower in team_name or query_lower == str(r.id).lower():
                add_to_results(r.id, reg)
                continue

            for m in reg.get('members', []):
                m_name = (m.get('name') or '').lower()
                m_usn  = (m.get('usn') or '').lower()
                if query_lower in m_name or query_lower == m_usn:
                    add_to_results(r.id, reg)
                    break
    except Exception as exc:
        logger.error("Error searching registrations in kiosk: %s", exc)

    import services_batch
    for email, person in services_batch.documents(_db(), 'users', no_usn).items():
        no_usn[email]['told_apart'] = str(person.get('usn') or person.get('department') or '').strip()

    return jsonify({'success': True, 'results': results})


@checkin_bp.route('/kiosk/confirm/<reg_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def kiosk_confirm(reg_id):
    """Check in the registration staff picked after a name search, through the
    same check-in as every scanner (UPG-02): the event must exist, the user
    needs check_in on it, payment must allow entry, and a repeat changes nothing."""
    from routes_ticket import check_in
    body, http = check_in(reg_id, session, source='kiosk search')
    if not body['success']:
        body['error'] = body['message']
    return jsonify(body), http
