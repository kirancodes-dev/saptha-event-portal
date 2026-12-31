"""
routes_participant.py  —  Student Dashboard & Actions
======================================================
Fixes & additions in this version
  - All .where() → filter=FieldFilter()
  - /participant/dashboard   enriched: countdown days, score badge,
    certificate eligibility flag, feedback submitted flag
  - /participant/leaderboard/<event_id>  — public live leaderboard
  - /participant/feedback/<reg_id>       — submit feedback (moved here from feedback_bp)
"""
import datetime
import json

from flask import (Blueprint, Response, abort, current_app, flash, jsonify, redirect, render_template,
                   request, session)
try:
    from google.cloud import firestore
except ImportError:
    firestore = None
try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None

class DynamicDBProxy:
    def __getattr__(self, name):
        try:
            import app as app_module
            if hasattr(app_module, 'db') and app_module.db is not None:
                return getattr(app_module.db, name)
        except Exception:
            pass
        try:
            from models import db as models_db
            return getattr(models_db, name)
        except Exception:
            raise AttributeError(f"No DB available for attribute '{name}'")

db = DynamicDBProxy()
import services_gemini
from services_activity import when_text
from services_registration_state import own_team
from services_workflow import acts_as, is_event_day_status
from utils import (login_required, role_required, log_action, venue_label)

participant_bp = Blueprint('participant', __name__, url_prefix='/participant')


def _ff(f, op, v):
    return FieldFilter(f, op, v)


@participant_bp.app_template_global('my_entry')
def my_entry(event_id) -> "dict | None":
    """The signed-in person's own place in this event, as lead or member, and
    the page to open for it; None without one or once it is cancelled (UPG-841)."""
    me = str(session.get('user_id') or '').strip().lower()
    if not me or not event_id:
        return None
    from services_own_entry import is_in, payment_due
    from services_registration_edit import cancelled
    from services_registration_state import taking_part, unpaid
    try:
        finder = getattr(db, 'registrations_with_people', None)   # looked up by email, not every row (UPG-523)
        docs = finder(event_id, [me]) if callable(finder) else \
            db.collection('registrations').where('event_id', '==', event_id).stream()
        mine = [(d.id, r) for d in docs for r in [d.to_dict() or {}] if is_in(r, me) and not cancelled(r)]
        mine.sort(key=lambda pair: not taking_part(pair[1]))
        if not mine:
            return None
        reg_id, reg = mine[0]
        if taking_part(reg):
            return {'state': 'in', 'href': f'/ticket/{reg_id}', 'note': ''}
        due = payment_due(db, event_id, me) if unpaid(reg) else None
        if due and due[1].startswith('/payment/'):
            return {'state': 'pay', 'href': due[1], 'note': due[0]}
        return {'state': 'waiting', 'href': '/participant/dashboard', 'note': due[0] if due else "Your place isn't confirmed yet."}
    except Exception:
        current_app.logger.warning("Could not look up the visitor's place in event %s", event_id, exc_info=True)
        return None


@participant_bp.app_template_global('fee_unit')
def fee_unit(event) -> str:
    """' per team' beside a team event's fee: it is asked once for the whole
    team, however many they are (UPG-841). Ticket types say it themselves."""
    event = event or {}
    kind = event.get('participation_type') or ('Team' if event.get('is_team_event') else '')
    return ' per team' if kind == 'Team' and not event.get('ticket_types') else ''


@participant_bp.app_template_global('results_open')
def results_open(event) -> bool:
    """The event's results are out, and its results page opens (UPG-841)."""
    from services_results import _visible
    return _visible(event or {})


def _category_key(category) -> str:
    """A dashboard tab key for an event category: 'Technical' -> 'cat-technical' (UPG-104)."""
    slug = ''.join(ch if ch.isalnum() else '-' for ch in str(category or 'General').strip().lower()).strip('-')
    return f"cat-{slug or 'general'}"


def _ist_today() -> datetime.date:
    """Today in India: the server's clock is UTC, a day behind until 05:30 IST (UPG-335)."""
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).date()


def _days_until(date_str: str) -> "int | None":
    """Returns days until event date, or None if unparseable."""
    try:
        event_date = datetime.datetime.strptime(date_str[:10], '%Y-%m-%d').date()
        delta      = (event_date - _ist_today()).days
        return delta
    except Exception:
        return None


def _days_left(evt: dict) -> "int | None":
    """Days until the event's last day (its end date, else its date), or None
    if it has no date: a two-day hackathon is still on on its second day (UPG-335)."""
    days = [d for d in (_days_until(str(evt.get(k) or '')) for k in ('date', 'end_date', 'end_datetime'))
            if d is not None]
    return max(days) if days else None


# =========================================================
# 1. STUDENT DASHBOARD  (fully enriched)
# =========================================================
def _store():
    """The database object itself, not the proxy (for the SQL-only lookup)."""
    if not isinstance(db, DynamicDBProxy):
        return db
    try:
        import app as app_module
        if getattr(app_module, 'db', None) is not None:
            return app_module.db
    except Exception:
        pass
    from models import db as models_db
    return models_db


def _mine(m, email):
    return isinstance(m, dict) and str(m.get('email') or '').strip().lower() == email


def member_registrations(email):
    """(doc_id, data) for each registration this person is listed on as a team
    member but doesn't lead (UPG-227). On the SQL layer the member rows are
    looked up by email, not every registration read."""
    email = str(email or '').strip().lower()
    if not email:
        return []
    from db_adapter import SQLFirestoreAdapter
    store = _store()
    if isinstance(store, SQLFirestoreAdapter):
        from sqlalchemy import func
        from sqlalchemy.orm import Session

        from db_pg import get_engine
        from models_pg import TeamMember
        with Session(get_engine()) as s:
            ids = {str(row[0]) for row in s.query(TeamMember.registration_id)
                   .filter(func.lower(func.trim(TeamMember.email)) == email).distinct()}
        import services_batch   # all of them in one read, not one each (UPG-825)
        docs = list(services_batch.documents(store, 'registrations', sorted(ids)).items())
    else:
        try:
            docs = [(d.id, d.to_dict() or {}) for d in store.collection('registrations').stream()
                    if getattr(d, 'exists', True)]
        except Exception:
            docs = []
    found = []
    for reg_id, data in docs:
        if str(data.get('lead_email') or '').strip().lower() == email:
            continue   # the lead's own, found by lead_email
        if any(_mine(m, email) for m in data.get('members') or []):
            found.append((reg_id, data))
    return found


@participant_bp.route('/dashboard')
@login_required
@role_required('Student')
def dashboard():
    user_email       = session.get('user_id')
    me               = str(user_email or '').strip().lower()
    active_tickets   = []
    completed_events = []

    led = [(reg.id, reg.to_dict()) for reg in (db.collection('registrations')
                                               .where(filter=_ff('lead_email', '==', user_email))
                                               .stream())]
    led_ids = {reg_id for reg_id, _ in led}
    # A team member sees their team's registration too (UPG-227)
    mine_all = led + member_registrations(me)
    import services_batch   # every event in one read, not one each (UPG-619)
    my_event_docs = services_batch.documents(db, 'events', [(r or {}).get('event_id') for _, r in mine_all])
    for reg_id, r in mine_all:
        r = dict(r or {})
        r['id'] = reg_id

        evt = my_event_docs.get(str(r.get('event_id') or ''))
        if evt is None:
            continue

        # Enrich registration with event info
        r['event_banner'] = evt.get('banner_url', '')
        r['event_date']   = evt.get('date', '')
        r['event_time']   = evt.get('time') or ''
        r['event_title']  = evt.get('title', r.get('event_title', ''))
        r['leaderboard_public'] = evt.get('leaderboard_public') is True   # the button shows once it's public (UPG-300)
        r['event_venue']  = venue_label(evt)   # UPG-111
        r['event_cat']    = evt.get('category', 'General')
        import services_event_steps
        from services_event_types import own_name   # a custom event's own name (UPG-584)
        r['kind_name'] = own_name(evt)
        # Where the student stands: the steps this event has, no others (UPG-585)
        r['line'] = services_event_steps.student_line(evt, r)
        r['stage_now'], r['stage_next'] = services_event_steps.here_and_next(r['line'])
        r['days_until']   = _days_until(evt.get('date', ''))

        # A team sees its place once the results are out, never a score or the judges' marks (UPG-336)
        r.pop('scores', None)
        r.pop('final_score', None)
        r['final_rank']   = r.get('final_rank') if evt.get('results_published') else None
        r['ai_summary']   = r.get('ai_summary')   # Gemini performance summary
        from services_rounds import status_for   # "Round 2 of 3" (UPG-149)
        r['round_status'] = status_for(evt, r)
        import services_hackathon   # the team lead's hackathon page (UPG-196)
        r['is_lead'] = reg_id in led_ids
        r['hackathon_page'] = (services_hackathon.is_hackathon(evt) and r['is_lead']
                               and not services_hackathon.submissions_off(evt))   # UPG-582
        import services_tech   # online test, challenges, submission page (UPG-611)
        r['tech_links'] = [link for link in services_tech.participant_links(dict(evt, id=r.get('event_id')), r['is_lead'])
                           if not (r['hackathon_page'] and link['href'].startswith('/hackathon/'))]
        import services_event_tools   # the player's own page, once it is made (UPG-344, UPG-708)
        import services_registration_state
        r['tournament_page'] = (services_registration_state.taking_part(r)
                                and services_event_tools.players_page(dict(evt, id=r.get('event_id'))))
        import services_cultural   # what a cultural act performs, and its place in the order (UPG-602)
        r['stage_entry'] = services_cultural.is_cultural(evt) and not services_cultural.is_show(evt)   # UPG-692
        # A member's own attendance where the gate recorded it, else the team's
        mine = None if r['is_lead'] else next((m for m in r.get('members') or [] if _mine(m, me)), None)
        r['my_attendance'] = str((mine or {}).get('attendance') or '').strip() or r.get('attendance')
        # What the organiser gave registered teams to read and download (UPG-239)
        import services_event_documents
        r['documents'] = services_event_documents.documents(evt)
        import services_rooms   # the final room, unless the SPOC sent it by email only (UPG-306)
        r['my_room'] = services_rooms.on_site(r)

        # Certificate eligible: attended + event completed or certified
        r['cert_eligible'] = (
            r['my_attendance'] == 'Present' and
            evt.get('status') in ('completed', 'certified')
        )

        # Feedback already submitted?
        r['feedback_done'] = bool(r.get('feedback'))

        # Upcoming: a live event dated today or later, not cancelled. A past
        # date or a cancelled registration goes to past events (UPG-104).
        r['is_cancelled'] = str(r.get('status') or '').strip().lower() in ('cancelled', 'refunded')
        import services_registration_edit   # the lead corrects the details (UPG-225)
        r['may_edit'] = r['is_lead'] and not services_registration_edit.lead_may_edit(r, evt)
        import services_team_confirm   # members confirm their email (UPG-207); a reminder below (UPG-257)
        r['confirm_on'] = services_team_confirm.enabled(evt)
        r['cat_key'] = _category_key(r['event_cat'])
        live = is_event_day_status(evt)      # a kind's own stages too (BLK-21)
        on_now = acts_as(evt.get('status')) == 'in_progress'
        # Active until the event's last day has passed, or while it's in progress (UPG-335)
        from services_registration_state import ticket_note, ticket_open
        r['qr_open'] = ticket_open(evt)   # on every day of the event (UPG-683)
        r['ticket'] = ticket_note(evt)    # and which day that starts (UPG-735)
        days_left = _days_left(evt)
        not_past = days_left is None or days_left >= 0 or on_now
        r['happening_now'] = live and not_past and r['days_until'] is not None and r['days_until'] <= 0 \
            and (r['days_until'] < 0 or on_now)
        if live and not_past and not r['is_cancelled']:
            active_tickets.append(r)
        else:
            completed_events.append(r)

    # Sort active by soonest date
    active_tickets.sort(key=lambda x: x.get('event_date', ''))
    completed_events.sort(key=lambda x: str(x.get('event_date') or ''), reverse=True)   # the latest first (UPG-841)

    # Upcoming events not yet registered for — exclude past events
    today = datetime.date.today().strftime('%Y-%m-%d')
    # one they cancelled is offered again (UPG-841)
    registered_event_ids = {r.get('event_id') for r in active_tickets + completed_events if not r.get('is_cancelled')}
    upcoming_events = []
    calendar_events = []

    # Events to discover: listed for this student and taking registrations, or
    # about to, by the same state every page shows (UPG-266). Workflow states
    # (registration_open, published, ...) count, not only the old `active`.
    import services_registration_state as registration_state
    from services_event_types import is_listed
    try:
        me = db.collection('users').document(session.get('user_id', '')).get()
        my_dept = ((me.to_dict() or {}).get('department') or '') if me.exists else ''
    except Exception:
        my_dept = ''
    active_future_events = db.collection('events').where('date', '>=', today).order_by('date').limit(200).stream()

    for e in active_future_events:
        d = e.to_dict()
        d['id'] = e.id
        if not is_listed(d, viewer_dept=my_dept):
            continue
        view = registration_state.for_event(db, e.id, d)
        if view['key'] not in ('open', 'waitlist', 'not_open'):
            continue
        if e.id not in registered_event_ids and len(upcoming_events) < 6:
            d_copy = dict(d)
            d_copy['days_until'] = _days_until(d.get('date', ''))
            d_copy['reg_state'] = view
            upcoming_events.append(d_copy)

        calendar_events.append({
            'title': d.get('title'),
            'start': d.get('date'),
            'color': '#f37021' if d.get('category') == 'Technical' else '#0d2d62'
        })

    # Announcements
    announcements = []
    try:
        for a in (db.collection('announcements')
                    .order_by('timestamp', direction=firestore.Query.DESCENDING)
                    .limit(5).stream()):
            ad = a.to_dict()
            announcements.append({
                'message':  ad.get('message', ''),
                'priority': ad.get('priority', 'info')
            })
    except Exception:
        pass

    # XP + badges + full profile for dashboard header
    user_xp = 0   # no made-up starting points (UPG-65)
    user_badges = []
    user_doc_data = {}
    try:
        uid = session.get('user_id', '')
        if uid:
            u = db.collection('users').document(uid).get()
            if u.exists:
                user_doc_data = u.to_dict() or {}
                user_xp     = int(user_doc_data.get('xp', 0) or user_doc_data.get('activity_points', 0) or 0)
                user_badges = user_doc_data.get('badges', []) or []
    except Exception:
        pass

    all_regs = active_tickets + completed_events
    attended_count = sum(1 for r in all_regs if r.get('my_attendance') == 'Present')
    cat_counts = {
        'technical': sum(1 for r in all_regs if r.get('event_cat') == 'Technical'),
        'cultural': sum(1 for r in all_regs if r.get('event_cat') == 'Cultural'),
        'sports': sum(1 for r in all_regs if r.get('event_cat') == 'Sports'),
        'other': sum(1 for r in all_regs if r.get('event_cat') not in ('Technical', 'Cultural', 'Sports')),
    }
    last_updated = when_text(datetime.datetime.now(datetime.timezone.utc))

    # The tabs come from the student's own registrations, with counts (UPG-104)
    by_cat = {}
    for r in all_regs:
        label, n = by_cat.get(r['cat_key'], (r['event_cat'] or 'General', 0))
        by_cat[r['cat_key']] = (label, n + 1)
    ticket_tabs = [('all', 'All', len(all_regs)), ('active', 'Upcoming', len(active_tickets)),
                   ('past', 'Past', len(completed_events))]
    ticket_tabs += [(key, label, n) for key, (label, n) in sorted(by_cat.items(), key=lambda kv: (-kv[1][1], kv[0]))]
    certificates = sum(1 for r in completed_events if r.get('cert_eligible'))
    if certificates:
        ticket_tabs.append(('certificates', 'Certificates', certificates))

    # The organiser's documents for their upcoming events, one block an event (UPG-239)
    event_documents, seen = [], set()
    for r in active_tickets:
        if r.get('documents') and r.get('event_id') not in seen:
            seen.add(r.get('event_id'))
            event_documents.append({'event_id': r.get('event_id'), 'event_title': r.get('event_title'),
                                    'team_name': r.get('team_name'), 'is_lead': r.get('is_lead'),
                                    'documents': r['documents']})

    # Waitlists still open for them: waiting, or accepted with a fee to pay (UPG-236)
    my_waitlist = [w for w in _my_waitlist(user_email) if w['state'] in ('waiting', 'pay')]

    # Teams they lead with teammates who haven't confirmed: maybe a wrong email (UPG-257)
    import services_team_confirm
    unconfirmed = []
    for r in active_tickets:
        if r.get('is_lead') and r.get('team_code') and r.get('confirm_on') and services_team_confirm.active(r):
            waiting = [m.get('name') or m.get('email') for m, st in services_team_confirm.summary(r)
                       if st['key'] != 'confirmed']
            if waiting:
                unconfirmed.append({'reg_id': r.get('reg_id') or r['id'], 'team_name': r.get('team_name') or '',
                                    'event_title': r.get('event_title') or '', 'names': waiting})

    return render_template(
        'participant/dashboard.html',
        active_tickets   = active_tickets,
        completed_events = completed_events,
        upcoming_events  = upcoming_events,
        calendar_events  = json.dumps(calendar_events),
        user_name        = session.get('name') or user_doc_data.get('name', 'Student'),
        user_email       = user_email,
        user_profile     = user_doc_data,
        announcements    = announcements,
        user_xp          = user_xp,
        user_badges      = user_badges,
        attended_count   = attended_count,
        total_regs_count = sum(1 for r in all_regs if not r.get('is_cancelled')),   # QA Q-44
        cat_counts       = cat_counts,
        last_updated     = last_updated,
        ticket_tabs      = ticket_tabs,
        my_waitlist      = my_waitlist,
        event_documents  = event_documents,
        unconfirmed      = unconfirmed,
    )


# =========================================================
# 2. CERTIFICATE VIEWER
# =========================================================
@participant_bp.route('/certificate/<reg_id>')
@login_required
@role_required('Student')
def view_certificate(reg_id):
    reg_doc = db.collection('registrations').document(reg_id).get()
    if not reg_doc.exists:
        flash("Registration not found.", "danger")
        return redirect('/participant/dashboard')

    reg_data = reg_doc.to_dict() or {}
    user_email = session.get('user_id')
    is_owner = (reg_data.get('lead_email') == user_email) or any(
        (m.get('email') or '').lower() == (user_email or '').lower()
        for m in reg_data.get('members', [])
    )
    if not is_owner:
        flash("Unauthorised access.", "danger")
        return redirect('/participant/dashboard')

    event_data = db.collection('events').document(reg_data['event_id']).get().to_dict() or {}
    event_status = (event_data.get('status') or '').lower()
    if event_status not in ('completed', 'certified'):
        flash("Certificates are only available once the event is completed.", "warning")
        return redirect('/participant/dashboard')

    # Their own attendance: a member marked absent has none, though the team came (UPG-340)
    mine = next((m for m in (reg_data.get('members') or []) if isinstance(m, dict)
                 and str(m.get('email') or '').strip().lower() == str(user_email or '').strip().lower()), {})
    if (mine.get('attendance') or reg_data.get('attendance')) != 'Present':
        flash("Certificates are only issued to students who attended.", "warning")
        return redirect('/participant/dashboard')

    rules = (event_data.get('workflow_config') or {}).get('rules', {})
    from routes_feedback import has_responded
    if rules.get('require_feedback_for_certificate') and not has_responded(
            reg_data.get('event_id', ''), reg_id, user_email or '', reg_data):
        flash("Please provide your feedback to receive your certificate.", "info")
        return redirect(f'/participant/feedback/{reg_id}')

    # The viewer's own certificate for this event (UPG-138), else an older one on the registration
    import services_certificates
    own = [c for c in services_certificates.for_person([user_email or ''])
           if str(c['event_id']) == str(reg_data.get('event_id')) and c['status'] == 'valid']
    own.sort(key=lambda c: c['cert_type'] not in services_certificates.ATTENDED_TYPES)
    # The viewer's own name: a team member's certificate is theirs, not the lead's
    me = str(user_email or '').strip().lower()
    holder = reg_data.get('lead_name')
    if str(reg_data.get('lead_email') or '').strip().lower() != me:
        member = next((m for m in (reg_data.get('members') or [])
                       if isinstance(m, dict) and str(m.get('email') or '').strip().lower() == me), None)
        holder = (member or {}).get('name') or session.get('name') or holder
    # An event with the SPOC's own design shows the certificate actually issued,
    # never the built-in page; before it's issued there is nothing to show (UPG-339)
    import services_certificate_design
    import services_certificate_studio
    own_design = services_certificate_design.get(event_data) is not None or services_certificate_studio.used(event_data)
    if own_design and not own:
        flash("Your certificate hasn't been issued yet. It will be under My certificates "
              "once the organiser issues it.", "info")
        return redirect('/participant/dashboard')
    return render_template('participant/certificate.html',
                            student_name=holder,
                            event=event_data,
                            issued_image=own_design,
                            certificate_number=own[0]['number'] if own else '',
                            certificate_id=reg_data.get('certificate_id'))


# =========================================================
# 3. LIVE LEADERBOARD (public JSON — no login needed)
# =========================================================
@participant_bp.route('/leaderboard/<event_id>')
def leaderboard(event_id):
    """
    Public JSON leaderboard — participants open this on the projector.
    GET /participant/leaderboard/<event_id>
    """
    # One ranking for every board (UPG-84)
    import services_leaderboard
    doc = db.collection('events').document(event_id).get()
    event = (doc.to_dict() or {}) if doc.exists else {}
    event['id'] = event_id
    wants_html = request.headers.get('Accept', '').startswith('text/html')
    # Hidden until the organiser makes it public; the event's staff see it (UPG-300)
    if not services_leaderboard.may_see(event, db=db):
        if wants_html:
            return render_template('public/leaderboard.html', board=[], event=event, event_id=event_id,
                                   hidden=services_leaderboard.HIDDEN_MESSAGE)
        return jsonify({'status': 'hidden', 'message': services_leaderboard.HIDDEN_MESSAGE,
                        'data': [], 'total': 0}), 403
    board = [{'team_name': row['team_name'], 'lead_name': row['lead_name'], 'score': row['score'],
              'score_text': row['score_text'], 'penalty_text': row['penalty_text'], 'room': row['room'], 'round': row['round'],
              'judges_count': row['judges'], 'rank': row['rank'], 'tied': row['tied']}
             for row in services_leaderboard.for_event(db, event_id)]
    staff_only = not services_leaderboard.is_public(event)

    # Also render a nice HTML page for projector display
    if wants_html:
        import services_event_tools
        return render_template('public/leaderboard.html', board=board, event=event, event_id=event_id,
                               judged=services_event_tools.judged(event),
                               staff_only=staff_only)

    return jsonify({'status': 'ok', 'data': board, 'total': len(board), 'public': not staff_only})


# =========================================================
# 4. SUBMIT FEEDBACK (student rates event after attending)
# =========================================================
@participant_bp.route('/feedback/<reg_id>', methods=['GET', 'POST'])
@login_required
@role_required('Student')
def submit_feedback(reg_id):
    from flask import abort
    from routes_feedback import RESPONSES, has_responded, response_id
    reg_ref = db.collection('registrations').document(reg_id)
    reg     = reg_ref.get()
    me      = (session.get('user_id') or '').lower()
    if not reg.exists:
        abort(404)
    reg_data = reg.to_dict() or {}
    is_lead  = (reg_data.get('lead_email') or '').lower() == me
    member   = next((m for m in reg_data.get('members') or [] if (m.get('email') or '').lower() == me), None)
    if not (is_lead or member):
        abort(403)  # the lead or a team member, nobody else (UPG-05)

    # Feedback opens once the attendee checked in, and each person answers once
    if reg_data.get('attendance') != 'Present' or (member and member.get('attendance') == 'Absent'):
        flash("Feedback opens once you've been checked in at the event.", "info")
        return redirect('/participant/dashboard')
    event_id = str(reg_data.get('event_id', ''))
    if has_responded(event_id, reg_id, me, reg_data):
        flash("You've already sent your feedback for this event. Thank you!", "info")
        return redirect('/participant/dashboard')

    if request.method == 'POST':
        rating   = request.form.get('rating', '0')
        comments = request.form.get('comments', '').strip()
        tags     = request.form.getlist('tags')      # e.g. ['Well organised', 'Good venue']

        if not rating.isdigit() or not (1 <= int(rating) <= 5):
            flash("Please select a valid rating (1–5).", "warning")
            return redirect(f'/participant/feedback/{reg_id}')

        sentiment = "Neutral"
        try:
            rating_val = int(rating)
            if rating_val >= 4:
                sentiment = "Positive"
            elif rating_val <= 2:
                sentiment = "Negative"
        except ValueError:
            pass

        api_key = current_app.config.get('GEMINI_API_KEY', '')
        if api_key and comments:
            try:
                from google import genai
                client = genai.Client(api_key=api_key)
                prompt = (
                    f"Perform sentiment analysis on the following feedback comments: '{comments}'\n"
                    f"Classify the sentiment strictly as one of: 'Positive', 'Neutral', or 'Negative'.\n"
                    f"Respond ONLY with the sentiment label and nothing else."
                )
                response = services_gemini.ask(client, prompt)
                res_text = response.text.strip()
                if res_text in ('Positive', 'Neutral', 'Negative'):
                    sentiment = res_text
            except Exception as e:
                pass

        now = datetime.datetime.now(datetime.timezone.utc)
        response = {'rating': int(rating), 'comments': comments, 'tags': tags, 'sentiment': sentiment}
        name = reg_data.get('lead_name', '') if is_lead else (member or {}).get('name', '')
        db.collection(RESPONSES).document(response_id(event_id, reg_id, me)).set(dict(
            response, event_id=event_id, reg_id=reg_id, email=me, name=name,
            team=own_team(reg_data.get('team_name')), submitted_at=now.isoformat()))
        if is_lead:  # where the certificate rule and older reports look for it
            reg_ref.update({'feedback': dict(response, timestamp=now)})
        flash("Thank you for your feedback!", "success")
        return redirect('/participant/dashboard')

    event = db.collection('events').document(reg_data.get('event_id', '')).get().to_dict() or {}
    return render_template('participant/feedback_form.html',
                            reg=reg_data, reg_id=reg_id, event=event)


# =========================================================
# 5. PUBLIC REGISTRATION (legacy): retired (UPG-515, QA Q-10)
# =========================================================
@participant_bp.route('/public_register/<event_id>', methods=['POST'])
def public_register(event_id):
    """The old one-step form skipped team size, privacy consent and placement
    checks, and no page links to it any more. A post to it now registers
    nobody: it sends the person to the event's own form, which checks all of
    them (decided by the owner, 2026-12-17)."""
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        flash("Event not found.", "danger")
        return redirect('/')
    from routes_forms import registration_closed
    if registration_closed(event_doc.to_dict() or {}):
        flash("Registration is closed for this event.", "warning")
        return redirect(f'/event/{event_id}')
    log_action(db, "LEGACY_REGISTER_REDIRECTED", f"Old registration route used for {event_id}; sent to the form")
    flash("Please register on the event's form.", "info")
    return redirect(f'/forms/register/{event_id}')



# =========================================================
# 6. CANCEL REGISTRATION (triggers waitlist promotion)
# =========================================================
@participant_bp.route('/cancel/<reg_id>', methods=['POST'])
@login_required
@role_required('Student')
def cancel_registration(reg_id):
    reg_doc = db.collection('registrations').document(reg_id).get()
    if not reg_doc.exists:
        flash("Registration not found.", "danger")
        return redirect('/participant/dashboard')

    reg = reg_doc.to_dict()
    if reg.get('lead_email') != session.get('user_id'):
        flash("Unauthorised.", "danger")
        return redirect('/participant/dashboard')

    if not cancel_registration_record(reg_id, reg, session.get('user_id')):
        flash("This registration was already cancelled.", "info")
        return redirect('/participant/dashboard')
    flash("Your registration has been cancelled.", "info")
    return redirect('/participant/dashboard')


_CANCEL_LOCK = __import__('threading').Lock()


def _claim_cancel(reg_id):
    """True for exactly one caller that moves this registration to cancelled.
    On the SQL database it is one conditional UPDATE, so parallel requests on
    any worker can't both win; elsewhere a lock and a fresh read."""
    try:
        import db_adapter
        if isinstance(db, db_adapter.SQLFirestoreAdapter):
            from db_pg import get_session
            from models_pg import Registration, RegistrationStatus
            with get_session() as sql:
                changed = (sql.query(Registration)
                           .filter(Registration.id == db_adapter.to_uuid(reg_id),
                                   Registration.status != RegistrationStatus.cancelled)
                           .update({Registration.status: RegistrationStatus.cancelled},
                                   synchronize_session=False))
                sql.commit()
            return changed == 1
    except Exception:
        current_app.logger.warning("Conditional cancel failed for %s; using a fresh read", reg_id, exc_info=True)
    with _CANCEL_LOCK:
        doc = db.collection('registrations').document(reg_id).get()
        if not doc.exists or str((doc.to_dict() or {}).get('status') or '').lower() == 'cancelled':
            return False
        db.collection('registrations').document(reg_id).update({'status': 'Cancelled'})
        return True


def cancel_registration_record(reg_id, reg, actor, reason=''):
    """Cancel one registration: free its seat and promote the waitlist. The
    participant's own cancel and the emailed cancel link share it (UPG-97).
    Returns False, and changes nothing, when the registration was already
    cancelled: a double click or a second tab must not free a second seat."""
    event_id = reg.get('event_id', '')
    if not _claim_cancel(reg_id):
        return False

    # Mark as cancelled
    updates = {'status': 'Cancelled'}
    if reason:
        updates['cancel_reason'] = reason
    db.collection('registrations').document(reg_id).update(updates)

    # Atomic decrement — floor at 0 handled server-side via max check after read
    db.collection('events').document(event_id).update({
        'registration_count': firestore.Increment(-1)
    })

    # Its ticket type's seat is free again (UPG-155)
    if reg.get('ticket_type_id'):
        try:
            import services_ticket_types
            services_ticket_types.give_back_seat(event_id, reg['ticket_type_id'])
        except Exception:
            current_app.logger.warning("Could not free the ticket-type seat of %s", reg_id, exc_info=True)

    # Trigger waitlist promotion
    try:
        from tasks.waitlist_tasks import promote_from_waitlist
        try:
            promote_from_waitlist.delay(event_id)
        except Exception:
            promote_from_waitlist.apply(args=[event_id])
    except Exception:
        pass

    log_action(db, "REGISTRATION_CANCELLED", f"{actor} cancelled {reg_id}" + (f": {reason}" if reason else ''))
    return True


# =========================================================
# 6b. CORRECT A REGISTRATION'S DETAILS (UPG-225)
# =========================================================
@participant_bp.route('/registration/<reg_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_registration(reg_id):
    """The team lead corrects their own registration, until the team is
    checked in or the event is over."""
    import services_registration_edit as edit
    doc = db.collection('registrations').document(reg_id).get()
    reg = (doc.to_dict() or {}) if doc.exists else {}
    me = str(session.get('user_id') or '').strip().lower()
    if not reg or str(reg.get('lead_email') or '').strip().lower() != me:
        flash("Only the team lead can change this registration's details.", "warning")
        return redirect('/participant/dashboard')
    event_id = str(reg.get('event_id') or '')
    ev = db.collection('events').document(event_id).get()
    event = dict((ev.to_dict() or {}) if ev.exists else {}, id=event_id)
    back = f'/teams/{reg_id}' if reg.get('team_code') else '/participant/dashboard'
    why_not = edit.lead_may_edit(reg, event)
    if why_not:
        flash(why_not, "warning")
        return redirect(back)
    return registration_edit_page(reg_id, reg, event, organiser=False, back=back)


def registration_edit_page(reg_id, reg, event, organiser, back, member_email_action='', lead_email_action=''):
    """The edit page for the lead and the organiser (UPG-225): GET shows the
    details, POST saves what changed, or shows each problem beside its field."""
    import services_registration_edit as edit
    if request.method == 'POST':
        result = edit.apply(db, reg_id, event['id'], event, request.form, session.get('user_id', ''), organiser)
        if not result['errors']:
            if result['changed']:
                flash(edit.message(result, organiser),
                      'warning' if result['certificates'] or result['gone'] else 'success')
            else:
                flash("Nothing was changed.", "info")
            return redirect(back)
        flash("Some details need correcting; nothing was saved.", "danger")
        page, values, errors = result['page'], result['values'], result['errors']
    else:
        page = edit.build(db, event['id'], event, reg)
        values, errors = page['values'], {}
    return render_template('registration_edit.html', reg=reg, reg_id=reg_id, event=event, page=page,
                           values=values, errors=errors, organiser=organiser, back=back,
                           member_email_action=member_email_action, lead_email_action=lead_email_action)


@participant_bp.route('/event/<event_id>/document/<doc_id>')
@login_required
def event_document(event_id, doc_id):
    """An organiser's PDF (UPG-239): for everyone on a registration for the
    event that isn't cancelled (the lead and the members), and its staff."""
    import services_event_documents as docs
    from services_permission import can
    from utils_storage import StorageError, get_private
    ev = db.collection('events').document(event_id).get()
    if not ev.exists:
        abort(404)
    event = dict(ev.to_dict() or {}, id=event_id)
    doc = docs.find(event, doc_id)
    if not doc or not doc.get('pdf_key'):
        abort(404)
    me = str(session.get('user_id') or '').strip().lower()
    if not can(session, 'manage_registrations', event, db=db):
        led = [(s.id, s.to_dict() or {}) for s in db.collection('registrations')
               .where(filter=_ff('lead_email', '==', me)).stream()]
        if not any(str(r.get('event_id') or '') == str(event_id)
                   and str(r.get('status') or '').strip().lower() not in ('cancelled', 'refunded')
                   for _, r in led + member_registrations(me)):
            abort(403)
    try:
        raw = get_private(doc['pdf_key'])
    except StorageError:
        abort(404)
    name = docs.safe_name(doc.get('pdf_name'))
    return Response(raw, mimetype='application/pdf', headers={
        'Content-Disposition': f'attachment; filename="{name}"',
        'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, no-store'})


def _my_waitlist(email) -> list:
    """services_waitlist.standing for this person; [] if it can't be read, so
    the page still opens (UPG-236)."""
    try:
        import services_waitlist
        return services_waitlist.standing(db, email)
    except Exception:
        current_app.logger.warning("Could not read the waitlist standing of %s", email, exc_info=True)
        return []


# =========================================================
# 7. WAITLIST STATUS (JSON — for dashboard badge)
# =========================================================
@participant_bp.route('/waitlist_status')
@login_required
@role_required('Student')
def waitlist_status():
    email = session.get('user_id')
    entries = list(
        db.collection('waitlists')
          .where(filter=_ff('email', '==', email))
          .where(filter=_ff('status', '==', 'waiting'))
          .stream()
    )
    from services_waitlist import place_in_line
    result = []
    for e in entries:
        d = e.to_dict()
        event_id = d.get('event_id', '')
        event_title = d.get('event_title', '')
        if event_id:
            event_doc = db.collection('events').document(event_id).get()
            if event_doc.exists:
                event_title = event_doc.to_dict().get('title', event_title)
        result.append({
            'event_title': event_title,
            'event_id':    event_id,
            'position':    place_in_line(db, event_id, d.get('user_email') or d.get('email', '')) or '?',   # UPG-114
        })
    return jsonify(result)


# =========================================================
# 8. PARTICIPANT BADGE CARD
# =========================================================
@participant_bp.route('/badge/<reg_id>')
@login_required
@role_required('Student')
def badge_card(reg_id):
    reg_doc = db.collection('registrations').document(reg_id).get()
    if not reg_doc.exists:
        flash("Registration not found.", "danger")
        return redirect('/participant/dashboard')

    reg = reg_doc.to_dict() or {}
    user_email = session.get('user_id')
    is_owner = (reg.get('lead_email') == user_email) or any(
        (m.get('email') or '').lower() == (user_email or '').lower()
        for m in reg.get('members', [])
    )
    if not is_owner:
        flash("Unauthorised.", "danger")
        return redirect('/participant/dashboard')

    event = db.collection('events').document(reg['event_id']).get().to_dict() or {}
    return render_template('participant/badge.html', reg=reg, event=event, reg_id=reg_id)


# =========================================================
# 9. MY EVENTS (Upcoming, Registered, Waitlisted, Attended, Certificates, Cancelled)
# =========================================================
@participant_bp.route('/my_events')
@login_required
def my_events():
    user_email = (session.get('user_id') or '').strip().lower()

    upcoming = []
    registered = []
    waitlisted = []
    attended = []
    certificates = []
    cancelled = []

    try:
        # Find registrations for user
        regs = list(db.collection('registrations').where('lead_email', '==', user_email).stream())
        if not regs:
            regs = list(db.collection('registrations').where('student_email', '==', user_email).stream())
        pairs = [(reg.id, reg.to_dict() or {}) for reg in regs]
        seen = {reg_id for reg_id, _ in pairs}
        # A team member's team registrations too (UPG-227)
        pairs += [(reg_id, data) for reg_id, data in member_registrations(user_email) if reg_id not in seen]

        # Their events, tickets and check-ins in one read each, not one per registration (UPG-619)
        import services_batch
        event_docs = services_batch.documents(db, 'events', [data.get('event_id') for _, data in pairs])
        own_tickets = services_batch.documents(db, 'tickets', [data.get('ticket_id') for _, data in pairs])
        reg_tickets = services_batch.by_field(db, 'tickets', 'registration_id', [i for i, _ in pairs])
        reg_checkins = services_batch.by_field(db, 'checkins', 'registration_id', [i for i, _ in pairs])
        my_checkins = {str(c.get('event_id')) for _, c in services_batch.by_field(
            db, 'checkins', 'attendee_email', [user_email]).get(user_email, [])}

        for reg_id, data in pairs:
            r = dict(data)
            r['id'] = reg_id
            r['registration_id'] = reg_id
            # A member's own attendance, where the gate recorded it, decides for them
            mine = next((m for m in r.get('members') or [] if _mine(m, user_email)), None) \
                if str(r.get('lead_email') or '').strip().lower() != user_email else None
            own = str((mine or {}).get('attendance') or '').strip()

            # Fetch event
            ev_id = str(r.get('event_id', ''))
            evt = dict(event_docs.get(ev_id) or {})
            evt['id'] = ev_id

            # Enrich registration object
            r['event_title'] = evt.get('title') or r.get('event_title', 'Campus Event')
            r['event_venue'] = venue_label(evt)   # UPG-111
            r['event_date'] = evt.get('date') or ''
            r['event_time'] = evt.get('time') or ''
            r['event_start'] = evt.get('start_datetime') or evt.get('date') or ''
            r['event_category'] = evt.get('category') or 'General'
            r['event_status'] = evt.get('status') or 'active'
            r['banner_url'] = evt.get('banner_url') or evt.get('poster_url') or ''
            r['slug'] = evt.get('slug') or ev_id
            r['_event'] = evt

            # Fetch ticket if any
            ticket = own_tickets.get(str(r.get('ticket_id') or ''))
            if not ticket and ev_id:
                ticket = next((t for _, t in reg_tickets.get(reg_id, [])), None)
            r['ticket'] = ticket
            r['ticket_code'] = ticket.get('ticket_code') if ticket else r.get('ticket_code')

            # Check check-in status
            is_checked_in = (
                r.get('attendance') == 'Present' or
                r.get('status') == 'checked_in' or
                bool(r.get('checked_in')) or
                bool(r.get('checkin_time')) or
                bool(ticket and ticket.get('checked_in_at'))
            )
            if own:
                is_checked_in = own == 'Present'
            elif not is_checked_in:
                is_checked_in = bool(reg_checkins.get(reg_id)) or bool(ev_id and ev_id in my_checkins)
            r['is_checked_in'] = is_checked_in

            # Check certificate status
            has_certificate = (
                r.get('certificate_issued') is True or
                bool(r.get('certificate_url')) or
                (is_checked_in and evt.get('status') in ('completed', 'certified'))
            )
            r['has_certificate'] = has_certificate

            # Google calendar URL & .ics
            from services_venue import get_google_calendar_url
            r['google_calendar_url'] = get_google_calendar_url(evt)
            r['ics_url'] = f"/events/{r['slug']}/calendar.ics"

            # Categorize into tabs
            reg_status = (r.get('status') or 'confirmed').strip().lower()
            ev_status = (evt.get('status') or 'active').strip().lower()

            # 1. Cancelled
            if reg_status == 'cancelled' or ev_status == 'cancelled':
                cancelled.append(r)
                continue

            # 2. Waitlisted
            if reg_status in ('waitlist', 'waitlisted'):
                waitlisted.append(r)
                continue

            # 3. Attended
            if is_checked_in:
                attended.append(r)

            # 4. Certificates
            if has_certificate:
                certificates.append(r)

            # 5. Registered (all active registrations)
            registered.append(r)

            # 6. Upcoming, until the event's last day is over in India, as on the dashboard (UPG-774)
            days_left = _days_left(evt)
            if days_left is None or days_left >= 0:
                upcoming.append(r)

        # Also retrieve standalone certificates from certificates collection
        try:
            certs_stream = db.collection('certificates').where('recipient_email', '==', user_email).stream()
            existing_cert_ids = {c.get('id') for c in certificates if c.get('id')}
            for cdoc in certs_stream:
                cd = cdoc.to_dict()
                cd['id'] = cdoc.id
                if cd['id'] not in existing_cert_ids:
                    certificates.append(cd)
                    existing_cert_ids.add(cd['id'])
        except Exception:
            pass

        # The soonest first, one without a date last; on the other tabs the newest first (UPG-774)
        upcoming.sort(key=lambda r: str(r.get('event_date') or '9999'))
        for tab in (registered, waitlisted, attended, certificates, cancelled):
            tab.sort(key=lambda r: str(r.get('event_date') or ''), reverse=True)

    except Exception as exc:
        current_app.logger.error("Error loading my_events: %s", exc)

    # Where they stand on each waitlist they or their team joined (UPG-236)
    my_waitlist = _my_waitlist(user_email)

    is_json = (
        request.path.endswith('/api/my_events') or
        request.args.get('format') == 'json' or
        request.headers.get('Accept') == 'application/json'
    )
    if is_json:
        from services_event_visibility import own_facts   # BLK-20
        certs = [own_facts(c, c.get('_event'), user_email) if '_event' in c else c for c in certificates]
        upcoming, registered, waitlisted, attended, cancelled = (
            [own_facts(r, r.get('_event'), user_email) for r in tab]
            for tab in (upcoming, registered, waitlisted, attended, cancelled))
        return jsonify({
            'upcoming': upcoming,
            'registered': registered,
            'waitlisted': waitlisted,
            'waitlist': my_waitlist,
            'attended': attended,
            'certificates': certs,
            'cancelled': cancelled,
        })

    from utils_email import _base_url
    return render_template(
        'participant/my_events.html',
        portal_address=_base_url(),       # the whole address of the calendar link, to paste elsewhere
        my_waitlist=my_waitlist,
        upcoming=upcoming,
        registered=registered,
        waitlisted=waitlisted,
        attended=attended,
        certificates=certificates,
        cancelled=cancelled,
        active_tab=request.args.get('tab', 'upcoming'),
    )


@participant_bp.route('/api/my_events')
@login_required
def api_my_events():
    return my_events()


# =========================================================
# 11. PARTICIPATION LEDGER (ACTIVITY POINTS & HOURS - UPG-11)
# =========================================================
@participant_bp.route('/ledger')
@participant_bp.route('/activity_points')
@participant_bp.route('/api/ledger')
@login_required
def participation_ledger():
    user_email = (session.get('user_id') or '').strip().lower()
    # The same figures the transcript prints (services_ledger.ledger_for, UPG-179)
    from services_ledger import ledger_for
    ledger = ledger_for(db, user_email)
    entries, volunteer_rows = ledger['entries'], ledger['volunteer_shifts']
    total_points, total_hours = ledger['total_points'], ledger['total_hours']

    is_json = (
        request.path.endswith('/api/ledger') or
        request.args.get('format') == 'json' or
        request.headers.get('Accept') == 'application/json' or
        request.is_json
    )
    if is_json:
        return jsonify({
            'user_email': user_email,
            'total_points': total_points,
            'total_hours': total_hours,
            'entries': entries,
            'volunteer_shifts': volunteer_rows,
        })

    user_doc = db.collection('users').document(user_email).get()
    user_data = (user_doc.to_dict() or {}) if user_doc.exists else {}

    return render_template(
        'participant/ledger.html',
        user_email=user_email,
        user_data=user_data,
        total_points=total_points,
        total_hours=total_hours,
        entries=entries,
        volunteer_rows=volunteer_rows,
        current_page='ledger',
    )



# ── My agenda: starred sessions (UPG-159) ──────────────────────────────────

def _agenda_event_or_404(event_id):
    """The event, if the signed-in user may see it: it's listed for them, or
    they registered for it."""
    from services_event_types import is_listed
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = dict(doc.to_dict() or {}, id=event_id)
    email = (session.get('user_id') or '').lower()
    user = db.collection('users').document(email).get()
    dept = ((user.to_dict() or {}).get('department') or '') if user.exists else ''
    if not is_listed(event, viewer_dept=dept):
        mine = db.collection('registrations').where('event_id', '==', event_id) \
                 .where('lead_email', '==', email).limit(1).stream()
        if not list(mine):
            abort(404)
    return event


@participant_bp.route('/agenda/<event_id>')
@login_required
def my_agenda(event_id):
    import services_sessions
    event = _agenda_event_or_404(event_id)
    sessions = services_sessions.sessions_for(event)
    starred = services_sessions.starred(session.get('user_id'), event_id)
    return render_template('participant/my_agenda.html', event=event,
                           mine=[s for s in sessions if s['id'] in starred],
                           others=[s for s in sessions if s['id'] not in starred])


@participant_bp.route('/agenda/<event_id>/star', methods=['POST'])
@login_required
def star_session(event_id):
    import services_sessions
    event = _agenda_event_or_404(event_id)
    sess = services_sessions.find(event, request.form.get('session_id'))
    if sess is None:
        abort(404)
    services_sessions.star(session.get('user_id'), event_id, sess['id'], on=request.form.get('on') != '0')
    return redirect(f'/participant/agenda/{event_id}')


@participant_bp.route('/agenda/<event_id>.ics')
@login_required
def my_agenda_ics(event_id):
    import services_sessions
    from flask import Response
    event = _agenda_event_or_404(event_id)
    starred = services_sessions.starred(session.get('user_id'), event_id)
    body = services_sessions.ics(event_id, event, [s for s in services_sessions.sessions_for(event) if s['id'] in starred])
    return Response(body, mimetype='text/calendar',
                    headers={'Content-Disposition': f'attachment; filename=my-agenda-{event_id}.ics'})


# ── Transfer a ticket (UPG-161) ────────────────────────────────────────────

@participant_bp.route('/transfer/<reg_id>', methods=['GET', 'POST'])
@login_required
def transfer_ticket(reg_id):
    import services_transfer as transfers
    reg_doc = db.collection('registrations').document(reg_id).get()
    if not reg_doc.exists:
        abort(404)
    reg = reg_doc.to_dict() or {}
    me = (session.get('user_id') or '').strip().lower()
    people = {(reg.get('lead_email') or '').lower()} | {(m.get('email') or '').lower() for m in reg.get('members') or []}
    if me not in people:
        abort(403)
    event_id = str(reg.get('event_id') or '')
    ev_doc = db.collection('events').document(event_id).get()
    event = dict(ev_doc.to_dict() or {}, id=event_id) if ev_doc.exists else {}
    allowed, reason = transfers.open_for(event, reg, me)

    if request.method == 'POST':
        if not allowed:
            flash(reason, 'danger')
            return redirect(f'/participant/transfer/{reg_id}'), 303
        if request.form.get('confirm') != 'yes':
            flash("Tick the box to confirm: your ticket stops working once it's transferred.", 'danger')
            return redirect(f'/participant/transfer/{reg_id}'), 303
        try:
            recipient = transfers.check_recipient(db, event_id, event, reg, request.form.get('email', ''))
        except transfers.TransferRefused as exc:
            flash(str(exc), 'danger')
            return redirect(f'/participant/transfer/{reg_id}'), 303
        new = transfers.transfer(db, reg_id, reg, event, recipient, me)
        transfers.notify(reg_id, event, me, reg.get('lead_name', ''), new['lead_email'], new['lead_name'])
        flash(f"Done: your ticket now belongs to {new['lead_name']}. We've emailed you both.", 'success')
        return redirect('/participant/dashboard')

    limit = transfers.cutoff(event)
    return render_template('participant/transfer.html', reg=reg, reg_id=reg_id, event=event,
                           allowed=allowed, reason=reason,
                           closes=limit.strftime('%d %b %Y, %H:%M') if limit else '')
