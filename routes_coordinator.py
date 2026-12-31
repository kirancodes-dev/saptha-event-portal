import datetime
import random
from flask import (Blueprint, Response, flash, jsonify,
                   redirect, render_template, request, session, url_for)
# google-cloud-firestore is a pinned requirement: the database adapter uses its
# sentinels (Query, ArrayUnion, DELETE_FIELD) and FieldFilter on every backend.
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter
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
from utils import (login_required, role_required, log_action, safe_int, create_registration, generate_reg_id,
                   AlreadyRegistered, venue_label)
from utils_email import (send_appointment_email, send_broadcast_email,
                         send_result_email)
from services_accounts import create_unverified_account, send_set_password_link
import services_registration_state as registration_state
from services_registration_state import day_text
import services_staff
import services_payment_state as payment_state
try:
    from utils_whatsapp import (send_room_assignment_whatsapp, send_result_whatsapp,
        send_elimination_whatsapp, send_broadcast_whatsapp,
        send_staff_appointment_whatsapp)
    _WA = True
except ImportError:
    _WA = False

coord_bp    = Blueprint('coordinator', __name__, url_prefix='/coordinator')
COORD_ROLES = ['ClubSPOC', 'UnitAdmin', 'EventOrganizer', 'EventCoordinator', 'Coordinator', 'SuperAdmin', 'Super Admin', 'UniversityAdmin']

def _wa(fn, *a, **kw):
    if _WA:
        try: return fn(*a, **kw)
        except Exception: pass
    return False

def _phone(reg):
    return (reg.get('lead_phone') or reg.get('phone') or
            (reg.get('members') or [{}])[0].get('phone', ''))

def _ff(f, op, v):
    return FieldFilter(f, op, v)


def _event_or_abort(event_id, permission):
    """Load an event and require `permission` on it for the session (BLK-04).

    Call outside the routes' try/except blocks so 403/404 aren't swallowed.
    """
    from flask import abort
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = doc.to_dict() or {}
    event['id'] = event_id
    if not can(session, permission, event, db=db):
        abort(403)
    return event


# Roles an organiser may give event staff. Anything else (e.g. SuperAdmin)
# would be a privilege escalation through the staff form (BLK-04).
STAFF_ROLES = ('Judge', 'EventCoordinator', 'Coordinator', 'Volunteer')


# 1. DASHBOARD
@coord_bp.route('/dashboard')
@login_required
@role_required(COORD_ROLES)
def dashboard():
    user_role = session.get('role', '')
    user_email = session.get('user_id')
    club_category = session.get('category', 'General')
    is_super = user_role in ('SuperAdmin', 'Super Admin') or club_category == 'All'
    try:
        all_events_ref = (db.collection('events')
                            .order_by('created_at', direction=firestore.Query.DESCENDING)
                            .stream())
        events = []; total_regs = 0; total_staff = 0
        from services_permission import can
        import services_batch   # one read for all the events' records, not one per event (UPG-619)
        import services_event_tools as event_tools
        from services_leaderboard import no_places
        roles_once = services_batch.remembering(db, 'role_assignments')
        for e in all_events_ref:
            d = e.to_dict(); d['id'] = e.id
            # Scoped check: only events the user is authorized to manage or view
            if not can(session, 'manage_registrations', d, db=roles_once) \
                    and not can(session, 'view_analytics', d, db=roles_once):
                continue
            if not is_super:
                # Hide an event once its last day is over, in India (UPG-375)
                if registration_state.checkin_window(d)['key'] == 'over':
                    continue
            events.append(d)
        regs_of = services_batch.by_field(db, 'registrations', 'event_id', [d['id'] for d in events])
        for d in events:
            total_staff += len(d.get('staff', []))
            regs = [r for _, r in regs_of[d['id']]]
            # Count the registrations themselves: the cached counter on the event
            # can be stale (seeded or never reconciled) (UPG-80)
            d['registration_count'] = len(regs)
            total_regs += len(regs)
            d['scored_teams'] = sum(
                1 for r in regs
                if not r.get('is_eliminated') and r.get('scores'))
            d['unplaced'] = no_places(d, regs)   # publishing asks first (UPG-710, UPG-742)
            # The form builder needs edit_event: show its button only to those who have it (UPG-68)
            d['can_edit_form'] = can(session, 'edit_event', d, db=roles_once)
            d['can_publish'] = can(session, 'publish_results', d, db=roles_once)   # rounds and results (UPG-714)
            # Only the tools this event uses (UPG-709)
            d['offers'] = event_tools.offered(d)
            d['competes'] = event_tools.competing(d['offers'])
            d['people'] = event_tools.takes_people(d, len(regs))
            d['match_page'] = event_tools.fixtures_page(d)
            window = registration_state.checkin_window(d)
            d['today'] = window['key'] == 'open' and bool(window['first'])   # on today, any of its days
            # Whom the scanner's own page lets in (UPG-843)
            d['scans'] = _runs_a_desk() and (user_role in ('SuperAdmin', 'Super Admin')
                                             or services_staff.on_staff(d, user_email, except_as=('Judge',))
                                             or user_email in (d.get('coordinators') or []))
    except Exception as exc:
        flash(f"Dashboard error: {exc}", "danger")
        events = []; total_regs = 0; total_staff = 0
    from utils_pagination import paginate_events, event_over
    # UPG-781: today's and the next events first, one without a date after them,
    # the finished ones last and newest first
    over = {d['id'] for d in events if d.get('status') == 'cancelled' or event_over(d)}
    events.sort(key=lambda d: str(d.get('date') or ''), reverse=True)
    events = (sorted((d for d in events if d['id'] not in over), key=lambda d: (str(d.get('date') or '9999'), str(d.get('time') or '99:99')))
              + [d for d in events if d['id'] in over])
    page = paginate_events(events)   # cards: 25 a page (UPG-19)
    today = registration_state.today().isoformat()
    for n, d in enumerate(page.items):   # on a phone the later cards open with one tap
        d['folded'] = not page.q and n > 1 and (d['id'] in over or str(d.get('date') or '9999') > today)
    return render_template('coordinator/dashboard.html',
        events=events, page=page,
        status_filter=(request.args.get('status') or '').strip().lower(),
        club_category=club_category,
        total_regs=total_regs, total_staff=total_staff,
        hides_finished=not is_super,   # the figures leave out events that are over (UPG-297 (f))
        user_name=session.get('name'))


SEARCH_FIELDS = ('lead_name', 'name', 'lead_email', 'student_email', 'lead_usn', 'usn', 'team_name', 'lead_phone',
                 'member_search')


# 2. VIEW REGISTRATIONS (all students for an event)
@coord_bp.route('/registrations/<event_id>')
@login_required
@role_required(COORD_ROLES)
def view_registrations(event_id):
    from flask import abort
    from services_permission import can
    try:
        event_doc = db.collection('events').document(event_id).get()
        if not event_doc.exists:
            flash("Event not found.", "danger")
            return redirect('/coordinator/dashboard')
        event = event_doc.to_dict(); event['id'] = event_id
        if not can(session, 'manage_registrations', event, db=db):
            abort(403)
        # A window whose time has passed ends now, if the hourly job hasn't ended it (UPG-252)
        import services_team_members as tm
        if event.get(tm.WINDOW) and not tm.window_open(event):
            tm.finish_window(db, event_id, event)
            event[tm.WINDOW] = ''
        regs_raw = (db.collection('registrations')
                      .where(filter=_ff('event_id', '==', event_id)).stream())
        registrations = sorted(
            [dict(r.to_dict(), id=r.id) for r in regs_raw],
            key=lambda x: str(x.get('registered_at', '')), reverse=True)
        # The SPOC's entry list (UPG-214): counts over every team, then the filters
        import services_entry
        entry_counts = services_entry.counts(db, event_id, event, regs=[(r['id'], r) for r in registrations])
        listed = dict(event, **{services_entry.SWITCH: True})
        # Filters that combine, and a sort (UPG-264); the quick links' entry, pay
        # and members (UPG-214, UPG-257, UPG-252) are the same arguments
        import services_registration_filters as reg_filters
        import services_reach
        picked = reg_filters.chosen(request.args)
        entry_filter, pay_filter = picked.get('entry', ''), picked.get('pay', '')
        members_filter = picked.get('members', '')
        shown = reg_filters.apply(
            registrations, picked, event,
            on_list=lambda r: None if services_entry.inactive(r) else bool(services_entry.may_enter(listed, r)),
            checked_in=checked_in)
        any_late = any(isinstance(m, dict) and m.get('late') for r in registrations for m in r.get('members') or [])
        from utils_pagination import paginate_items
        # The lead's USN is saved as lead_usn (UPG-226); members are found by name, USN or email
        for reg in shown:
            reg['member_search'] = ' '.join(
                str(m.get(k) or '') for m in reg.get('members') or [] if isinstance(m, dict)
                for k in ('name', 'usn', 'email'))
        page = paginate_items(shown, search_fields=(
            'lead_name', 'name', 'lead_email', 'student_email', 'lead_usn', 'usn', 'team_name', 'lead_phone',
            'member_search'))
        # The filtered list as a file and as a WhatsApp message (UPG-265)
        from utils_pagination import matches as _matches
        found = [r for r in shown if _matches(r, page.q, SEARCH_FIELDS)]
        import services_team_confirm as confirm
        share_text = reg_filters.whatsapp_text(found, event, picked, page.q, confirm.enabled(event))
        # Each lead's login email, for helping someone told to contact the organizer (UPG-152)
        from services_accounts import login_status
        # Everything the form asked, labelled, under each row (UPG-231)
        import services_export
        form_details = services_export.FormDetails(db, event_id)
        import services_batch   # the page's accounts in one read (UPG-619)

        def lead_of(reg):
            return str(reg.get('lead_email') or reg.get('student_email') or '').strip().lower()
        profiles = services_batch.documents(db, 'users', [lead_of(reg) for reg in page.items])
        for reg in page.items:
            profile = profiles.get(lead_of(reg))
            reg['login'] = login_status(profile)
            reg['details'] = form_details.of(reg, profile)
        # Each member's confirmation (UPG-207), and how many still wait
        import services_team_confirm as confirm
        from routes_forms import team_limits
        member_confirm = confirm.enabled(event)
        team_event = team_limits(event)[1] > 1
        waiting = {'waiting': 0, 'unsent': 0, 'held': 0}
        # "Added during window": when, and by whom (UPG-252)
        from services_hackathon import show as _show
        for reg in page.items:
            for m in reg.get('members') or []:
                if isinstance(m, dict) and m.get('late'):
                    m['late_text'] = f"Added {_show(m.get('added_at'), event)}" + (
                        f" by {m['added_by']}" if m.get('added_by') else '')
        if member_confirm:
            for reg in page.items:
                reg['member_status'] = confirm.summary(reg)
            for reg in registrations:
                for _, st in confirm.summary(reg) if confirm.active(reg) else []:
                    if st['key'] != 'confirmed':
                        waiting['waiting'] += 1
                        waiting['unsent'] += st['key'] != 'waiting'
                        waiting['held'] += st['key'] == 'held'
        # The hosting SPOC cancels a team until it is checked in (UPG-211)
        may_edit = can(session, 'edit_event', event, db=db)
        kept = kept_records(db, event_id) if may_edit else (set(), set())
        for reg in page.items:
            reg['checked_in'] = checked_in(reg)
            reg['cancelled'] = str(reg.get('status') or '').strip().lower() in ('cancelled', 'refunded')
            reg['on_list'] = services_entry.may_enter(listed, reg)
            # ...and deletes one that left no record elsewhere (UPG-229)
            reg['delete_block'] = delete_refusal(reg['id'], reg, *kept) if may_edit else ''
        # The people waiting for a seat, in line, with what they filled in (UPG-230)
        waitlist = waitlist_rows(db, event, form_details)
        # ...and a search of its own, so the SPOC finds one team in a long line (UPG-302)
        wq = (request.args.get('wq') or '').strip()
        waitlist_shown = [w for w in waitlist if waitlist_match(w, wq)]
        from services_waitlist import auto_moves_up as services_waitlist_auto   # UPG-243
        import services_event_documents
        # The window for teams to change after registration closes (UPG-250)
        import services_team_members as tm
        window = None
        if team_event and may_edit:
            from services_hackathon import local_input
            window = {'closes': tm.window_closes(event), 'why_not': tm.why_no_window(event),
                      'room': len(tm.teams_with_room(db, event_id, event)),
                      'default_until': local_input((tm._now() + datetime.timedelta(hours=1)).isoformat(), event)}
        return render_template('coordinator/registrations.html',
            event=event, registrations=page.items, page=page, total=len(registrations),
            member_confirm=member_confirm, waiting=waiting, team_event=team_event,
            may_edit=may_edit, may_switch=may_edit, may_cancel=may_edit, may_select=may_edit, may_accept=may_edit,
            entry=entry_counts, entry_filter=entry_filter, pay_filter=pay_filter, members_filter=members_filter,
            any_late=any_late,
            # The combined filters and sort (UPG-264)
            filter_choices=reg_filters.choices(
                member_confirm, team_event, any_late,
                # inside / outside (UPG-270): where outsiders may register, or already have
                takes_outside=services_reach.access_mode(event) != 'campus'
                or any(services_reach.is_outside(r) for r in registrations)), picked=picked,
            outside_count=sum(1 for r in registrations if services_reach.is_outside(r)
                              and str(r.get('status') or '').lower() not in reg_filters.CANCELLED),
            share_text=share_text, filtered_export=reg_filters.export_args(picked, page.q),
            waitlist=waitlist, seats=seats_left(event),
            waitlist_shown=waitlist_shown, wq=wq,
            waitlist_keep={k: v for k, v in request.args.items() if k != 'wq'},
            waitlist_auto=services_waitlist_auto(event),
            # Documents for registered teams (UPG-239)
            documents=services_event_documents.documents(event), may_edit_documents=may_edit,
            window=window,
            # The summary at the top (UPG-234)
            cancelled=sum(1 for r in registrations
                          if str(r.get('status') or '').strip().lower() in ('cancelled', 'refunded')))
    except Exception as exc:
        if getattr(exc, 'code', None) == 403:
            abort(403)
        flash(f"Error loading registrations: {exc}", "danger")
        return redirect('/coordinator/dashboard')


@coord_bp.route('/registrations/<event_id>/login_link', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def send_login_link(event_id):
    """The organizer emails a registrant's lead a new one-time set-password
    link (48 hours): the help behind "contact the hackathon organizer"
    (UPG-152). Counts against the daily email limit; participant accounts
    only."""
    from flask import abort
    from services_accounts import email_login_link, login_status
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        abort(404)
    event = dict(event_doc.to_dict() or {}, id=event_id)
    if not can(session, 'manage_registrations', event, db=db):
        abort(403)
    back = f'/coordinator/registrations/{event_id}'
    reg_doc = db.collection('registrations').document((request.form.get('reg_id') or '').strip()).get()
    reg = (reg_doc.to_dict() or {}) if reg_doc.exists else {}
    if str(reg.get('event_id') or '') != str(event_id):
        flash("That registration isn't for this event.", "danger")
        return redirect(back)
    lead = str(reg.get('lead_email') or reg.get('student_email') or '').strip().lower()
    user_doc = db.collection('users').document(lead).get() if lead else None
    user = (user_doc.to_dict() or {}) if user_doc is not None and user_doc.exists else None
    if not login_status(user)['can_send']:
        flash("A password link can be sent only to a participant's account.", "warning")
        return redirect(back)
    status = email_login_link(db, lead, (user or {}).get('name', ''), 'set_password',
                              reason="earlier, and the event's organizer has sent you a new link",
                              by=session.get('user_id', ''))
    if status == 'sent':
        flash(f"✅ A one-time password link (valid 48 hours) was emailed to {lead}.", "success")
    elif status == 'limit':
        flash("Today's email limit is reached, so nothing was sent. Try again tomorrow.", "danger")
        return redirect(back)
    else:
        flash(f"The email to {lead} couldn't be sent. Check the mail settings and try again.", "danger")
    # Every member of the team gets their own login too, not only the lead (UPG-261)
    import services_team_confirm as confirm
    counts = confirm.send_team(db, reg_doc.id, reg, event, by=session.get('user_id', ''))
    if any(counts.values()):
        flash(f"Team members: {counts['sent']} sent a link to confirm and set their password."
              + (f" {counts['limit']} held back by today's email limit." if counts['limit'] else '')
              + (f" {counts['failed']} couldn't be sent." if counts['failed'] else '')
              + (f" {counts['skipped']} already had {confirm.RESEND_LIMIT} links today." if counts['skipped'] else ''),
              "success" if counts['sent'] and not (counts['limit'] or counts['failed']) else "warning")
    return redirect(back)


@coord_bp.route('/registrations/<event_id>/member_links', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def send_member_links(event_id):
    """Send confirmation links to waiting members (UPG-207): each member not
    yet sent one (teams registered before member confirmation, or held back
    by the daily email limit) gets one; a second press sends nothing more."""
    from flask import abort
    import services_team_confirm as confirm
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        abort(404)
    event = dict(event_doc.to_dict() or {}, id=event_id)
    if not can(session, 'manage_registrations', event, db=db):
        abort(403)
    back = f'/coordinator/registrations/{event_id}'
    if not confirm.enabled(event):
        flash("Member confirmation is off for this event.", "warning")
        return redirect(back)
    counts = confirm.send_waiting(db, event_id, event, by=session.get('user_id', ''))
    if not any(counts.values()):
        flash("Every waiting member has already been sent a link.", "info")
    else:
        flash(f"Links sent to {counts['sent']} member{'' if counts['sent'] == 1 else 's'}."
              + (f" {counts['limit']} held back by today's email limit: press again tomorrow." if counts['limit'] else '')
              + (f" {counts['failed']} couldn't be sent." if counts['failed'] else ''),
              "success" if not (counts['limit'] or counts['failed']) else "warning")
    return redirect(back)


@coord_bp.route('/registrations/<event_id>/member_confirm', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def switch_member_confirm(event_id):
    """Turn member confirmation on or off for this event (UPG-207); off,
    members the lead lists get no email, as before."""
    from flask import abort
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        abort(404)
    event = dict(event_doc.to_dict() or {}, id=event_id)
    if not can(session, 'edit_event', event, db=db):
        abort(403)
    on = request.form.get('on') == '1'
    db.collection('events').document(event_id).update({'member_confirm': on})
    log_action(db, "TEAM_CONFIRM_SWITCH", f"{session.get('user_id', '')} turned member confirmation "
               f"{'on' if on else 'off'} for event {event_id}")
    flash("Team members will get a link to confirm their email." if on else
          "Member confirmation is off: team members the lead lists get no email.", "success")
    return redirect(f'/coordinator/registrations/{event_id}')


def _registration_of(event_id):
    """The event, for an organiser's action on one of its registrations:
    404 for no event, 403 without manage_registrations."""
    from flask import abort
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        abort(404)
    event = dict(event_doc.to_dict() or {}, id=event_id)
    if not can(session, 'manage_registrations', event, db=db):
        abort(403)
    return event


@coord_bp.route('/registrations/<event_id>/edit/<reg_id>', methods=['GET', 'POST'])
@login_required
@role_required(COORD_ROLES)
def edit_registration(event_id, reg_id):
    """The event's organisers correct a registration's details (UPG-225), also
    after check-in; never a cancelled one."""
    from services_permission import can
    import services_registration_edit as edit
    from routes_participant import registration_edit_page
    event = _registration_of(event_id)
    back = f'/coordinator/registrations/{event_id}'
    doc = db.collection('registrations').document(reg_id).get()
    reg = (doc.to_dict() or {}) if doc.exists else {}
    if str(reg.get('event_id') or '') != str(event_id):
        flash("That registration isn't for this event.", "danger")
        return redirect(back)
    if edit.cancelled(reg):
        flash("This registration is cancelled, so its details can't be changed.", "warning")
        return redirect(back)
    import services_lead_email   # the hosting SPOC corrects the lead's email (UPG-256)
    lead_email_action = (f'/coordinator/registrations/{event_id}/lead_email/{reg_id}'
                         if can(session, 'edit_event', event, db=db) and not services_lead_email.why_not(reg, event)
                         else '')
    return registration_edit_page(reg_id, reg, event, organiser=True, back=back,
                                  member_email_action=f'/coordinator/registrations/{event_id}/member_email',
                                  lead_email_action=lead_email_action)


@coord_bp.route('/registrations/<event_id>/lead_email/<reg_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def correct_lead_email(event_id, reg_id):
    """The hosting SPOC corrects a lead's mistyped email (UPG-256): the team
    moves to the new address, which gets the login."""
    import services_lead_email
    event = _hosted_event(event_id)
    page = f'/coordinator/registrations/{event_id}/edit/{reg_id}'
    doc = db.collection('registrations').document(reg_id).get()
    reg = (doc.to_dict() or {}) if doc.exists else {}
    if str(reg.get('event_id') or '') != str(event_id):
        flash("That registration isn't for this event.", "danger")
        return redirect(f'/coordinator/registrations/{event_id}')
    try:
        done = services_lead_email.correct(db, reg_id, reg, event, request.form.get('new_email') or '',
                                           by=session.get('user_id', ''))
    except services_lead_email.LeadEmailError as exc:
        flash(str(exc), 'warning')
        return redirect(page)
    flash(f"The lead's email is now {done['new']}. " + {
        'sent': "A link to set a password went there; the old address no longer has the team.",
        'sign-in': "That address already has an account: an email told them to sign in.",
        'limit': "Today's email limit is reached, so no login email went: use \"Send password link\" on the list tomorrow.",
    }.get(done['login'], "The login email couldn't be sent: use \"Send password link\" on the list.")
        + " The old ticket QR no longer works.", 'success' if done['login'] in ('sent', 'sign-in') else 'warning')
    return redirect(page)


@coord_bp.route('/registrations/<event_id>/member_email', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def correct_member_email(event_id):
    """The organiser corrects a waiting member's email (UPG-225), as the lead
    does on the team page (UPG-207), or adds one for a member who has none
    (UPG-262): the new address gets a link."""
    import services_registration_edit as edit
    import services_team_confirm as confirm
    event = _registration_of(event_id)
    reg_id = (request.form.get('reg_id') or '').strip()
    doc = db.collection('registrations').document(reg_id).get() if reg_id else None
    reg = (doc.to_dict() or {}) if doc is not None and doc.exists else {}
    if str(reg.get('event_id') or '') != str(event_id) or edit.cancelled(reg):
        flash("That registration isn't an active one of this event.", "danger")
        return redirect(f'/coordinator/registrations/{event_id}')
    page = f'/coordinator/registrations/{event_id}/edit/{reg_id}'
    old = (request.form.get('email') or '').strip()     # 'name:' and the name for a member with no email (UPG-262)
    new = (request.form.get('new_email') or '').strip().lower()
    try:
        outcome = confirm.correct_email(db, reg_id, reg, event, old, new, by=session.get('user_id', ''))
    except confirm.ConfirmError as exc:
        flash(str(exc), 'warning')
        return redirect(page)
    flash(f"Email {'added' if old.startswith('name:') else 'changed to'} {new}. "
          + ({'sent': "A link was sent there to confirm and set a password"
                      + ("." if old.startswith('name:') else "; the old one no longer works."),
              'limit': "Today's email limit is reached: send the link again tomorrow.",
              'saved': "Member confirmation is off for this event, so no link is sent."}
             .get(outcome, "The email couldn't be sent: send the link again later.")),
          'success' if outcome in ('sent', 'saved') else 'warning')
    return redirect(page)


def seats_left(event: dict) -> dict:
    """The event's seats as the form counts them (its registration count):
    limit (0 without one), taken, free, and how many over the limit the
    SPOC's accepts took it (UPG-235)."""
    limit = safe_int((event.get('limits') or {}).get('max_participants', 0)) or safe_int(event.get('capacity', 0))
    taken = safe_int(event.get('registration_count', 0))
    return {'limit': limit, 'taken': taken, 'free': max(limit - taken, 0) if limit else None,
            'over': max(taken - limit, 0) if limit else 0}


def seat_step(promoted: dict) -> str:
    """What's left for a person given a seat from the waitlist: pay, or
    nothing (their ticket is in the portal)."""
    from utils_email import _base_url
    base = _base_url()
    if promoted.get('status') == 'pending_payment':
        return ("One step is left: pay the fee to confirm your seat.\n"
                f"Pay here: {base}/payment/pay/{promoted['reg_id']}\n")
    return ("Your seat is confirmed. Your ticket (QR code) is in the portal:\n"
            f"{base}/participant/dashboard\n")


def accepted_message(event: dict, promoted: dict, how: str = 'accepted') -> tuple:
    """(subject, text) of the email and notice telling a person they're in
    from the waitlist: the organiser accepted them (UPG-235), or, with
    how='freed', a seat opened and they were first in line (UPG-240).
    Registered, and either confirmed or asked to pay to confirm."""
    reg = promoted.get('registration') or {}
    title = event.get('title') or 'the event'
    name = reg.get('lead_name') or 'there'
    team = reg.get('team_name') if reg.get('team_name') not in (None, '', 'Individual') else ''
    who = f"your team {team}'s" if team else 'your'
    paying = promoted.get('status') == 'pending_payment'
    if how == 'freed':
        subject = (f"A seat opened for {title}: pay to confirm" if paying
                   else f"You're in: a seat opened for {title}")
        news = (f"Good news: a seat opened for {title}, and {who} place on the waitlist was next, "
                "so you're registered.\n\n")
    else:
        subject = (f"Accepted from the waitlist: pay to confirm {title}" if paying
                   else f"Accepted: you're registered for {title}")
        news = f"Good news: the organiser of {title} accepted {who} request from the waitlist.\n\n"
    text = (f"Hi {name},\n\n"
            + news
            + f"{seat_step(promoted)}\n"
            f"Registration ID: {promoted['reg_id']}\n"
            + (f"Team: {team}\n" if team else '')
            + f"Date: {day_text(event.get('date')) or 'to be announced'}\n"
            f"Venue: {venue_label(event) or 'to be announced'}\n\n"
            "See you there!")
    return subject, text


def waitlist_rows(db, event: dict, form_details=None) -> list:
    """The event's waitlist for the SPOC's page (UPG-230): each person still
    waiting, first in line first, with their place, the registration they
    filled in (a waitlist joined from the event page has only name, email and
    phone), whether accepting them asks a fee (as the promotion decides) and
    the details labelled as the registrations' are (UPG-231)."""
    from services_waitlist import waiting
    from routes_waitlist import promotion_terms
    import services_export
    event_id = event['id']
    form_details = form_details or services_export.FormDetails(db, event_id)
    rows = []
    for place, (wl_id, wl) in enumerate(waiting(db, event_id), start=1):
        reg = wl.get('reg_data') if isinstance(wl.get('reg_data'), dict) else {}
        reg = dict(reg) if reg else {'lead_name': wl.get('name') or '',
                                     'lead_email': wl.get('user_email') or wl.get('email') or '',
                                     'lead_phone': wl.get('phone') or ''}
        rows.append({'id': wl_id, 'place': place, 'joined_at': str(wl.get('joined_at') or ''),
                     'paid': promotion_terms(event, wl_id, reg)['is_paid'], 'reg': reg,
                     'members': [m for m in reg.get('members') or [] if isinstance(m, dict)],
                     'details': form_details.of(reg)})
    return rows


WAITLIST_SEARCH_FIELDS = ('team_name', 'lead_name', 'name', 'lead_email', 'email', 'student_email',
                          'lead_usn', 'usn', 'lead_phone', 'phone')


def waitlist_match(row: dict, q: str) -> bool:
    """One waitlist row (from waitlist_rows) against the waitlist's search
    (UPG-302): any part of the team name, the lead's name, email, USN or
    phone, or a member's name, USN, email or phone, in any case."""
    from utils_pagination import matches
    reg = row.get('reg') or {}
    text = ' '.join([registration_state.own_team(reg.get(f)) if f == 'team_name' else str(reg.get(f) or '')
                     for f in WAITLIST_SEARCH_FIELDS]
                    + [str(m.get(k) or '') for m in row.get('members') or [] for k in ('name', 'usn', 'email', 'phone')])
    return matches({'text': text}, q, ('text',))


def _accept_entry(event: dict, wl_id: str, wl: dict, who: str, actor: str):
    """Register one waiting entry as accepted by the SPOC (UPG-230/235/240):
    a portal notice to each person on the team and ONE email to the lead.
    {'promoted', 'sent'}, or None when they were already registered."""
    from routes_waitlist import promote_entry
    event_id = event['id']
    promoted = promote_entry(db, event_id, wl_id, wl, announce=False)
    if not promoted:
        return None
    # They're told they were accepted (UPG-235): a portal notice to each person
    # on the team, and an email to the lead, also in a portal-mode hackathon,
    # because it's their registration email
    import services_hackathon as hk
    subject, text = accepted_message(event, promoted)
    reg = dict(promoted.get('registration') or {}, lead_email=promoted['user_email'])
    link = (f"/payment/pay/{promoted['reg_id']}" if promoted['status'] == 'pending_payment'
            else '/participant/dashboard')
    hk.notify(db, event, reg, subject, text, link=link, kind='waitlist_promoted')
    # One email: registered or pay, and a set-password link if they have no
    # password yet (UPG-240), also in a portal-mode hackathon
    import services_seat_email
    sent = services_seat_email.tell(db, event, promoted, how='accepted', by=actor)
    log_action(db, "WAITLIST_ACCEPTED",
               f"{actor} accepted {who} ({promoted['user_email']}) from the waitlist of event {event_id}"
               + ": "
               f"registration {promoted['reg_id']}, {promoted['status']}, "
               + ("emailed" if sent['status'] == 'sent' else "email not sent"))
    return {'promoted': promoted, 'sent': sent}


def _seat_count(event_id: str, event: dict) -> str:
    fresh = db.collection('events').document(event_id).get()
    seats = seats_left(dict(fresh.to_dict() or {}) if fresh.exists else event)
    return (f" The event now has {seats['taken']} registration{'' if seats['taken'] == 1 else 's'}"
            f" for {seats['limit']} seat{'' if seats['limit'] == 1 else 's'}"
            + (f" ({seats['over']} over the limit)." if seats['over'] else ".")) if seats['limit'] else ''


@coord_bp.route('/registrations/<event_id>/accept_waitlist', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def accept_waitlist(event_id):
    """The hosting SPOC accepts a person from the waitlist (UPG-230), whatever
    their place in line, also when no seat is free (the event then has more
    registrations than seats; the page says so before). They're registered as
    the automatic promotion registers the first in line: a paid event holds the
    seat for payment, a free one confirms it with a ticket; they're told."""
    from flask import abort
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        abort(404)
    event = dict(event_doc.to_dict() or {}, id=event_id)
    if not can(session, 'edit_event', event, db=db):
        abort(403)
    # Back to the waitlist, still searched as it was (UPG-302)
    from urllib.parse import urlencode
    wq = (request.form.get('wq') or '').strip()[:200]
    back = f'/coordinator/registrations/{event_id}' + (f"?{urlencode({'wq': wq})}" if wq else '') + '#waitlist'
    wl_id = (request.form.get('wl_id') or '').strip()
    wl_doc = db.collection('waitlists').document(wl_id).get() if wl_id else None
    wl = (wl_doc.to_dict() or {}) if wl_doc is not None and wl_doc.exists else {}
    if str(wl.get('event_id') or '') != str(event_id):
        flash("That person isn't on this event's waitlist.", "danger")
        return redirect(back)
    joined = wl.get('reg_data') if isinstance(wl.get('reg_data'), dict) else {}
    who = registration_state.own_team(joined.get('team_name')) or joined.get('lead_name') \
        or wl.get('name') or wl.get('user_email') or wl.get('email') or wl_id
    if str(wl.get('status') or '') != 'waiting':
        flash(f"{who} is no longer waiting, so nothing changed.", "info")
        return redirect(back)

    actor = session.get('user_id', '')
    done = _accept_entry(event, wl_id, wl, who, actor)
    if not done:
        flash(f"{who} is already registered for this event, so they were taken off the waitlist.", "info")
        return redirect(back)
    promoted, sent = done['promoted'], done['sent']
    emailed = sent['status'] == 'sent'
    paying = promoted['status'] == 'pending_payment'
    count = _seat_count(event_id, event)
    told = (f"An email telling them was sent to {promoted['user_email']}."
            + (" It has a link to set their password." if sent['password_link'] else '') if emailed
            else "They were told in the portal, but today's email limit is reached, so no email was sent; "
                 "please contact them." if sent['status'] == 'limit'
            else "They were told in the portal, but the email could not be sent; please contact them.")
    flash(f"{who} is accepted and registered"
          + (" and must pay the fee to confirm their seat. " if paying else ". ") + told + count, "success")
    # The top of the page, where the message is; a search stays on (UPG-302)
    return redirect(back.split('#')[0])


def _hosted_event(event_id):
    """The event, for the SPOC who may edit it (404 or 403 otherwise)."""
    from flask import abort
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = dict(doc.to_dict() or {}, id=event_id)
    if not can(session, 'edit_event', event, db=db):
        abort(403)
    return event


@coord_bp.route('/registrations/<event_id>/documents', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def add_document(event_id):
    """The hosting SPOC gives registered teams a document (UPG-239): a title,
    their own instructions and a PDF (an undertaking form, say), or one of the
    two. Each team lead is told in the portal."""
    import services_event_documents as docs
    event = _hosted_event(event_id)
    back = f'/coordinator/registrations/{event_id}#documents'
    upload = request.files.get('pdf')
    raw = upload.read(docs.PDF_MB * 1024 * 1024 + 1) if upload and upload.filename else b''
    actor = session.get('user_id', '')
    try:
        ok, message = docs.add(db, event_id, event, title=request.form.get('title') or '',
                               instructions=request.form.get('instructions') or '', pdf=raw,
                               pdf_name=(upload.filename or '') if upload else '', by=actor)
    except Exception:
        from flask import current_app
        current_app.logger.warning("Couldn't store a document for event %s", event_id, exc_info=True)
        ok, message = False, "The PDF couldn't be saved. Please try again."
    if ok:
        new = docs.documents(event)[-1]
        told = docs.notify_registered(db, event_id, event, new)
        log_action(db, "EVENT_DOCUMENT_ADDED",
                   f"{actor} added “{new['title']}” to event {event_id}"
                   + (f" with {new['pdf_name']}" if new.get('pdf_key') else '') + f"; {told} lead(s) told")
    flash(message, 'success' if ok else 'danger')
    return redirect(back)


@coord_bp.route('/registrations/<event_id>/documents/<doc_id>/remove', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def remove_document(event_id, doc_id):
    import services_event_documents as docs
    event = _hosted_event(event_id)
    ok, message = docs.remove(db, event_id, event, doc_id)
    if ok:
        log_action(db, "EVENT_DOCUMENT_REMOVED", f"{session.get('user_id', '')} removed document {doc_id} "
                                                 f"from event {event_id}")
    flash(message, 'success' if ok else 'warning')
    return redirect(f'/coordinator/registrations/{event_id}#documents')


@coord_bp.route('/registrations/<event_id>/waitlist_auto', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def waitlist_auto(event_id):
    """The hosting SPOC switches moving up from the waitlist on its own on or
    off for the event (UPG-243). Off: a freed seat stays free until the SPOC
    accepts someone, and new sign-ups join the waitlist while anyone waits."""
    import services_waitlist
    event = _hosted_event(event_id)
    on = request.form.get('auto') == 'on'
    db.collection('events').document(event_id).update({services_waitlist.AUTO: on})
    actor = session.get('user_id', '')
    log_action(db, "WAITLIST_AUTO_" + ("ON" if on else "OFF"), f"{actor}: event {event_id}")
    flash("Teams now move up from the waitlist on their own when a seat is freed." if on else
          "Teams now stay on the waitlist until you accept them; a freed seat waits for you. "
          "New sign-ups join the waitlist while anyone is waiting.", 'success')
    return redirect(f'/coordinator/registrations/{event_id}#waitlist')


@coord_bp.route('/registrations/<event_id>/delete_waitlist', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def delete_waitlist(event_id):
    """The hosting SPOC deletes one person or team from the waitlist, or the
    whole waitlist (`all`), after ticking to confirm (UPG-317). Only those
    still waiting go; nobody is told."""
    import services_waitlist
    from urllib.parse import urlencode
    _hosted_event(event_id)
    wq = (request.form.get('wq') or '').strip()[:200]
    back = f'/coordinator/registrations/{event_id}' + (f"?{urlencode({'wq': wq})}" if wq else '')
    everyone = request.form.get('all') == '1'
    wl_id = '' if everyone else (request.form.get('wl_id') or '').strip()
    if not everyone and not wl_id:
        flash("Choose who to delete from the waitlist; nothing was deleted.", "warning")
        return redirect(back + '#waitlist')
    if request.form.get('confirm') != 'yes':
        flash("Tick the box to confirm; nothing was deleted from the waitlist.", "warning")
        return redirect(back + '#waitlist')
    gone = services_waitlist.delete_waiting(db, event_id, wl_id)
    if not gone:
        flash("Nobody was deleted: they're no longer waiting." if wl_id else "Nobody is waiting, so nothing "
              "was deleted.", "info")
        return redirect(back + '#waitlist')
    actor = session.get('user_id', '')
    who = ', '.join(str(e.get('user_email') or e.get('email') or i) for i, e in gone)
    log_action(db, "WAITLIST_DELETED", f"{actor} deleted {len(gone)} from the waitlist of event {event_id}: {who}"[:1000])
    if everyone:
        flash(f"The waitlist is deleted: {len(gone)} waiting removed.", "success")
    else:
        e = gone[0][1]
        reg = e.get('reg_data') if isinstance(e.get('reg_data'), dict) else {}
        label = registration_state.own_team(reg.get('team_name')) or reg.get('lead_name') or e.get('name') or e.get('user_email') or 'They'
        flash(f"{label} deleted from the waitlist.", "success")
    return redirect(back + '#waitlist')


@coord_bp.route('/registrations/<event_id>/add_members_window', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def add_members_window(event_id):
    """The hosting SPOC opens the event, after registration closes, for a set
    time in which registered teams add and remove members (UPG-250), or
    closes it early."""
    import services_team_members as tm
    event = _hosted_event(event_id)
    actor = session.get('user_id', '')
    if request.form.get('action') == 'close':
        added = tm.close_window(db, event_id, event, by=actor)      # logs it and tells the SPOC (UPG-252)
        flash("Closed: teams can't change any more." + (
            f" {len(added)} member{'' if len(added) == 1 else 's'} added while it was open: "
            "the list is in your notifications." if added else ''), 'success')
        return redirect(f'/coordinator/registrations/{event_id}#add-members-window')
    try:
        done = tm.open_window(db, event_id, event, (request.form.get('length') or '').strip(),
                              request.form.get('until') or '', email=request.form.get('email') == 'yes',
                              by=actor)
    except tm.WindowError as exc:
        flash(str(exc), 'warning')
        return redirect(f'/coordinator/registrations/{event_id}#add-members-window')
    log_action(db, "ADD_MEMBERS_WINDOW_OPENED", f"{actor}: event {event_id} until {done['until']}")
    teams = done['teams']
    told = (f"{teams} team{'' if teams == 1 else 's'} with room {'was' if teams == 1 else 'were'} told in their portal"
            + (f", {done['emailed']} by email" if done['emailed'] else '') + '.') if teams else "No team has room right now."
    flash(f"Teams can add and remove members until {done['until']}. {told}", 'success')
    return redirect(f'/coordinator/registrations/{event_id}#add-members-window')


def checked_in(reg: dict) -> bool:
    """Has this team (or anyone on it) been checked in at the event?"""
    if str(reg.get('attendance') or '').strip().lower() == 'present' or reg.get('attendance_days'):
        return True
    return any(str((m or {}).get('attendance') or '').strip().lower() == 'present'
               for m in reg.get('members') or [] if isinstance(m, dict))


@coord_bp.route('/registrations/<event_id>/cancel_team', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def cancel_team(event_id):
    """The SPOC who hosts the event cancels a team's registration, with a
    reason, until the team is checked in (UPG-211): the seat is freed and the
    waitlist moves up (the participant's own cancel), the ticket is refused
    at every scanner, each person on the team gets a portal notice and the
    lead an email (not in a portal-mode hackathon)."""
    from flask import abort
    import services_hackathon as hk
    from routes_participant import cancel_registration_record
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        abort(404)
    event = dict(event_doc.to_dict() or {}, id=event_id)
    if not can(session, 'edit_event', event, db=db):
        abort(403)
    back = f'/coordinator/registrations/{event_id}'
    reg_id = (request.form.get('reg_id') or '').strip()
    reg_doc = db.collection('registrations').document(reg_id).get() if reg_id else None
    reg = (reg_doc.to_dict() or {}) if reg_doc is not None and reg_doc.exists else {}
    if str(reg.get('event_id') or '') != str(event_id):
        flash("That registration isn't for this event.", "danger")
        return redirect(back)
    team = registration_state.own_team(reg.get('team_name')) or reg.get('lead_name') or reg_id
    if str(reg.get('status') or '').strip().lower() in ('cancelled', 'refunded'):
        flash(f"{team} is already cancelled.", "info")
        return redirect(back)
    if checked_in(reg):
        flash(f"{team} has already been checked in, so it can't be cancelled.", "warning")
        return redirect(back)
    reason = (request.form.get('reason') or '').strip()[:300]
    if not reason:
        flash("Give a reason for cancelling the team; the team sees it.", "warning")
        return redirect(back)

    actor = session.get('user_id', '')
    cancel_registration_record(reg_id, reg, actor, reason)
    db.collection('registrations').document(reg_id).update({
        'cancelled_at': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'cancelled_by': actor})

    title = event.get('title') or 'the event'
    message = (f"The organiser cancelled the registration of {team} for {title}. Reason: {reason}\n"
               "Your ticket no longer works at the entrance. Contact the organiser if you think this is a mistake.")
    hk.notify(db, event, reg, f"Registration cancelled: {title}", message, link='/participant/dashboard',
              kind='cancellation')
    lead = str(reg.get('lead_email') or reg.get('student_email') or '').strip().lower()
    if lead and hk.email_allowed(event, 'cancellation'):
        try:
            from utils_email import send_email_notification
            send_email_notification(lead, f"Registration cancelled: {title}", message, title)
        except Exception:
            from flask import current_app
            current_app.logger.warning("Cancellation email to %s failed", lead, exc_info=True)

    paid = payment_state.is_paid(reg)
    flash(f"{team} is cancelled; its seat is free and its ticket no longer works."
          + (" It had paid: ask the admin to refund it from Payments." if paid else ''), "success")
    return redirect(back)


def kept_records(db, event_id: str):
    """(registrations with a certificate, registrations with hackathon work)
    for the event: records kept elsewhere that a delete would orphan."""
    certified, submitted = set(), set()
    try:
        import services_certificates
        certified = {str(c.get('reg_id')) for c in services_certificates.for_event(event_id, current_only=False)
                     if c.get('reg_id')}
    except Exception:
        pass
    try:
        submitted = {str((d.to_dict() or {}).get('registration_id') or '')
                     for d in db.collection('project_submissions').where('event_id', '==', event_id).stream()}
    except Exception:
        pass
    return certified, submitted


def delete_refusal(reg_id: str, reg: dict, certified=(), submitted=()) -> str:
    """Why this registration can't be deleted, or '' (UPG-229). Anything with a
    record elsewhere (a check-in, a payment, a certificate, hackathon work)
    is cancelled instead, so nothing points at a team that's gone."""
    if checked_in(reg):
        return "It was checked in, so it can't be deleted."
    if (payment_state.has_payment(reg)
            or str(reg.get('status') or '').strip().lower() == 'refunded'):
        return "It has a payment, so it can't be deleted; cancel it instead."
    if reg_id in certified:
        return "It has a certificate, so it can't be deleted."
    if reg_id in submitted:
        return "It has submitted hackathon work, so it can't be deleted; cancel it instead."
    return ''


@coord_bp.route('/registrations/<event_id>/delete_team', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def delete_team(event_id):
    """The hosting SPOC erases a team's registration for good (UPG-229): its
    members, answers, form responses copy, ticket and scores go with it. A
    team that isn't cancelled is cancelled first, so its seat is freed as
    UPG-211's cancel frees it. The people's accounts stay."""
    from flask import abort
    import services_hackathon as hk
    from routes_participant import cancel_registration_record
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        abort(404)
    event = dict(event_doc.to_dict() or {}, id=event_id)
    if not can(session, 'edit_event', event, db=db):
        abort(403)
    back = f'/coordinator/registrations/{event_id}'
    reg_id = (request.form.get('reg_id') or '').strip()
    reg_doc = db.collection('registrations').document(reg_id).get() if reg_id else None
    reg = (reg_doc.to_dict() or {}) if reg_doc is not None and reg_doc.exists else {}
    if str(reg.get('event_id') or '') != str(event_id):
        flash("That registration isn't for this event.", "danger")
        return redirect(back)
    team = registration_state.own_team(reg.get('team_name')) or reg.get('lead_name') or reg_id
    if request.form.get('confirm') != 'yes':
        flash(f"Tick the box to confirm deleting {team}; nothing was deleted.", "warning")
        return redirect(back)
    refusal = delete_refusal(reg_id, reg, *kept_records(db, event_id))
    if refusal:
        flash(f"{team} wasn't deleted. {refusal}", "warning")
        return redirect(back)

    actor = session.get('user_id', '')
    was_cancelled = str(reg.get('status') or '').strip().lower() in ('cancelled', 'refunded')
    if not was_cancelled:
        cancel_registration_record(reg_id, reg, actor, 'Deleted by the organiser')
    for collection, field in (('form_submissions', 'reg_id'), ('tickets', 'registration_id')):
        try:
            for doc in db.collection(collection).where(field, '==', reg_id).stream():
                db.collection(collection).document(doc.id).delete()
        except Exception:
            from flask import current_app
            current_app.logger.warning("Could not remove %s of %s", collection, reg_id, exc_info=True)
    db.collection('registrations').document(reg_id).delete()

    lead = str(reg.get('lead_email') or reg.get('student_email') or '').strip().lower()
    # Gone from this event, not from the portal: the accounts stay, and the
    # waitlist entry it came from no longer says "accepted" (UPG-245)
    try:
        for doc in db.collection('waitlists').where('event_id', '==', event_id).stream():
            entry = doc.to_dict() or {}
            if str(entry.get('status') or '') == 'promoted' and lead and lead in (
                    str(entry.get('user_email') or '').strip().lower(), str(entry.get('email') or '').strip().lower()):
                db.collection('waitlists').document(doc.id).update({'status': 'removed'})
    except Exception:
        from flask import current_app
        current_app.logger.warning("Could not close the waitlist entry of %s", reg_id, exc_info=True)
    people = {lead} | {str(m.get('email') or '').strip().lower()
                       for m in reg.get('members') or [] if isinstance(m, dict)}
    people.discard('')
    if not was_cancelled:
        title = event.get('title') or 'the event'
        hk.notify(db, event, reg, f"Registration removed: {title}",
                  f"The organiser removed the registration of {team} for {title}. "
                  "Your ticket no longer works. Contact the organiser if you think this is a mistake.",
                  link='/participant/dashboard', kind='cancellation')
    log_action(db, "REGISTRATION_DELETED",
               f"{actor} deleted {team} ({reg_id}) of event {event_id}: lead {lead or '-'}, {len(people)} people"
               + (", already cancelled" if was_cancelled else ''))
    flash(f"{team} is deleted for good" + ("" if was_cancelled else "; its seat is free") + ".", "success")
    return redirect(back)


@coord_bp.route('/registrations/<event_id>/entry', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def entry_selection(event_id):
    """The SPOC's entry list (UPG-214): switch it on or off with an optional
    hall limit, tick or untick teams (chosen rows, all, a CSV, or the
    shortlist). Nobody is told; the door turns away teams not on it."""
    from flask import abort
    import services_entry as entry
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        abort(404)
    event = dict(event_doc.to_dict() or {}, id=event_id)
    if not can(session, 'edit_event', event, db=db):
        abort(403)
    actor = session.get('user_id', '')
    back = f'/coordinator/registrations/{event_id}'
    action = (request.form.get('action') or '').strip()

    if action == 'switch':
        on = request.form.get('on') == '1'
        try:
            limit = max(int(request.form.get('limit') or 0), 0)
        except ValueError:
            limit = 0
        db.collection('events').document(event_id).update({entry.SWITCH: on, entry.LIMIT: limit})
        log_action(db, "ENTRY_SELECTION", f"Event {event_id}: entry list {'on' if on else 'off'}"
                                          f"{f', hall limit {limit}' if limit else ''} by {actor}")
        flash("Only the teams you select may enter. Nobody is told." if on
              else "The entry list is off: every registered team may enter.", "success")
        return redirect(back)

    regs = [(d.id, d.to_dict() or {}) for d in
            db.collection('registrations').where(filter=_ff('event_id', '==', event_id)).stream()]
    missed = []
    if action in ('select', 'unselect'):
        ids = {str(i) for i in request.form.getlist('reg_id')}
        chosen, value = [(rid, r) for rid, r in regs if rid in ids], action == 'select'
    elif action in ('select_all', 'unselect_all'):
        chosen, value = regs, action == 'select_all'
    elif action == 'csv':
        upload = request.files.get('file')
        text = upload.read(512 * 1024).decode('utf-8-sig', errors='replace') if upload else ''
        chosen, missed = entry.match_csv(text, regs)
        value = True
    elif action == 'shortlist':
        # The teams still in the competition; those out of it come off the list
        chosen, value = [(rid, r) for rid, r in regs if not r.get('is_eliminated')], True
        entry.set_selected(db, [(rid, r) for rid, r in regs if r.get('is_eliminated')], False, actor)
    else:
        flash("Choose what to do.", "warning")
        return redirect(back)
    if not chosen:
        flash("No teams chosen." + (f" Not found: {', '.join(missed[:10])}." if missed else ''), "warning")
        return redirect(back)

    done = entry.set_selected(db, chosen, value, actor)
    log_action(db, "ENTRY_SELECTION", f"Event {event_id}: {done['changed']} team(s) "
                                      f"{'selected' if value else 'unselected'} ({action}) by {actor}")
    notes = [f"{done['changed']} team{'' if done['changed'] == 1 else 's'} "
             f"{'selected' if value else 'taken off the entry list'}."]
    if done['kept_in']:
        notes.append(f"{done['kept_in']} already checked in, so kept on.")
    if done['eliminated']:
        notes.append(f"{done['eliminated']} out of the competition, so not selected.")
    if missed:
        notes.append(f"Not found in this event: {', '.join(missed[:10])}{' …' if len(missed) > 10 else ''}.")
    if done['paid_out']:
        notes.append(f"{done['paid_out']} of them paid: ask the admin to refund from Payments.")
    fresh = dict(db.collection('events').document(event_id).get().to_dict() or {}, id=event_id)
    c = entry.counts(db, event_id, fresh)
    if c['over']:
        notes.append(f"{c['selected']} selected is more than the hall's {c['limit']} seats.")
    if not c['on']:
        notes.append("The entry list is off, so this has no effect until you turn it on.")
    flash(' '.join(notes), "warning" if (c['over'] or missed or done['paid_out'] or not c['on']) else "success")
    return redirect(back)


# 3. CREATE EVENT: retired (UPG-78). This used to save a live event straight
# from the coordinator dashboard's old modal, skipping the event types,
# validation, draft and review. Events are made in the wizard now.
@coord_bp.route('/create_event', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def create_event():
    if session.get('role') in ('ClubSPOC', 'SuperAdmin', 'Super Admin'):
        flash("Events are created in the event wizard: it saves a draft you can review before publishing.", "info")
        return redirect('/spoc/create_event')
    flash("Event coordinators don't create events. Ask your club SPOC to create it; "
          "they can then add you to its staff.", "warning")
    return redirect('/coordinator/dashboard')


# 4. EDIT EVENT
def _edited_details(event, form):
    """What the person changed in the Edit form of either dashboard, and nothing
    else: a question left as it was shown, or one that form doesn't ask, stays
    as it is stored (UPG-682)."""
    import services_criteria
    from services_event_types import prize_places

    def plain(value):   # a text box sends its line breaks as \r\n
        return str(value if value is not None else '').replace('\r\n', '\n').strip()

    updates: dict = {}
    for field in ('title', 'date', 'deadline', 'venue', 'overview', 'rules'):
        if field in form and plain(form[field]) != plain(event.get(field)):
            updates[field] = plain(form[field])
    if 'overview' in updates:   # one text under two names: cut here, it was cut for good
        updates['description'] = updates['overview']
    if 'criteria' in form and plain(form['criteria']) != services_criteria.names_text(event.get('judging_criteria')):
        updates['judging_criteria'] = services_criteria.from_text(   # each keeps its marks (UPG-311)
            form['criteria'], event.get('judging_criteria'))
    prizes = prize_places(event.get('prizes'))
    typed = {place: plain(form[f'prize_{place[0]}']) for place in ('1st', '2nd', '3rd') if f'prize_{place[0]}' in form}
    if any(text != plain(prizes.get(place)) for place, text in typed.items()):
        updates['prizes'] = {place: text for place, text in {**prizes, **typed}.items() if text}
    fee = safe_int(form.get('entry_fee', 0))
    if 'entry_fee' in form and plain(form['entry_fee']) != plain(event.get('entry_fee')) and fee != (event.get('entry_fee') or 0):
        updates['entry_fee'] = fee
    if 'media_urls[]' in form:
        urls = [u.strip() for u in form.getlist('media_urls[]') if u.strip()]
        banner = event.get('banner_url')
        if urls != (event.get('media_urls') or ([banner] if banner else [])):
            updates.update(media_urls=urls, banner_url=urls[0] if urls else '')
    if 'is_team' in form or 'is_team_sent' in form:   # an unticked box sends nothing by itself
        team = form.get('is_team') == 'on'
        if team != bool(event.get('is_team_event')):
            updates['is_team_event'] = team
    return updates


@coord_bp.route('/edit_event/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def edit_event(event_id):
    from flask import abort
    from services_permission import can
    try:
        event_doc = db.collection('events').document(event_id).get()
        if not event_doc.exists:
            abort(404)
        event_data = event_doc.to_dict() or {}
        event_data['id'] = event_id
        if not can(session, 'edit_event', event_data, db=db):
            abort(403)
        updates = _edited_details(event_data, request.form)
        if not updates:
            flash("Nothing was changed.", "info")
            return redirect('/coordinator/dashboard')
        # A new day moves the stored start and end and the room with it (UPG-651)
        from services_venue import clash_after, move_booking, moved_times, notify_event_details_changed
        from services_cultural import moved_stage
        updates.update({**moved_times(event_data, updates), **moved_stage(event_data, updates)})   # and the running order (UPG-699)
        clash = clash_after(db, event_id, event_data, updates)
        if clash:
            flash(clash, "danger")
            return redirect('/coordinator/dashboard')
        db.collection('events').document(event_id).update(updates)
        if 'start_datetime' in updates:
            not_moved = move_booking(db, event_id, {**event_data, **updates})
            if not_moved:
                flash(not_moved, "warning")
        # Registrants hear about a new date or venue, once (UPG-31)
        notify_event_details_changed(db, event_id=event_id, previous_data=event_data,
                                     new_data={**event_data, **updates})
        log_action(db, "EVENT_EDITED", f"Event {event_id} by {session.get('user_id')}")
        flash("Event updated!", "success")
    except Exception as exc:
        flash(f"Update error: {exc}", "danger")
    return redirect('/coordinator/dashboard')


# 5. DELETE EVENT
@coord_bp.route('/delete_event/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def delete_event(event_id):
    event = _event_or_abort(event_id, 'edit_event')
    try:
        db.collection('events').document(event_id).delete()
        services_staff.refresh(db, *services_staff.people(event))   # UPG-630
        for r in (db.collection('registrations')
                    .where(filter=_ff('event_id', '==', event_id)).stream()):
            r.reference.delete()
        for s in (db.collection('form_submissions')
                    .where(filter=_ff('event_id', '==', event_id)).stream()):
            s.reference.delete()
        db.collection('event_forms').document(event_id).delete()
        log_action(db, "EVENT_DELETED", f"Event {event_id} by {session.get('user_id')}")
        flash("Event deleted.", "warning")
    except Exception as exc:
        flash(f"Delete error: {exc}", "danger")
    return redirect('/coordinator/dashboard')


# 6. ASSIGN STAFF
@coord_bp.route('/assign_staff/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def assign_staff(event_id):
    event = _event_or_abort(event_id, 'edit_event')
    try:
        name  = request.form.get('name', '').strip()
        email = request.form.get('email', '').lower().strip()
        role  = request.form.get('role', '')
        phone = request.form.get('phone', '').strip()
        if not name or not email or not role:
            flash("Name, email and role are required.", "warning")
            return redirect('/coordinator/dashboard')
        if role not in STAFF_ROLES:
            flash(f"Staff role must be one of: {', '.join(STAFF_ROLES)}.", "danger")
            return redirect('/coordinator/dashboard')
        event_title = event.get('title', 'Event')
        user_ref    = db.collection('users').document(email)
        if not user_ref.get().exists:
            # No password by email or WhatsApp: a one-time set-password link (UPG-33)
            create_unverified_account(db, email, name, phone, role=role,
                                      category=session.get('category', 'General'))
            send_set_password_link(db, email, name,
                                   reason=f"when you were appointed as {role} for {event_title}")
            _wa(send_staff_appointment_whatsapp, phone, name, role, event_title, email)
            flash(f"Account created for {name}. A link to set their password was emailed.", "success")
        else:
            # A student stays a student (UPG-630): the event's staff list opens its pages
            student = services_staff.is_student((user_ref.get().to_dict() or {}).get('role'))
            send_appointment_email(email, name, role, event_title, student=student)
            flash(f"{name} keeps their student account; this event's pages are in their menu." if student
                  else f"{name} already had an account.", "info")
        db.collection('events').document(event_id).update({
            'staff': firestore.ArrayUnion([{'name': name, 'email': email, 'role': role}])})
        services_staff.refresh(db, email)
        if role == 'Judge':
            import services_own_entry
            note = services_own_entry.note_for_spoc(db, event_id, email, name)   # UPG-633
            if note:
                flash(note, "warning")
        log_action(db, "STAFF_ASSIGNED", f"{name} ({role}) to event {event_id}")
        flash(f"{name} appointed as {role}!", "success")
    except Exception as exc:
        flash(f"Assignment error: {exc}", "danger")
    return redirect('/coordinator/dashboard')


# 7. ALLOCATE ROOMS
@coord_bp.route('/allocate_rooms/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def allocate_rooms(event_id):
    _event_or_abort(event_id, 'manage_registrations')
    try:
        room_names = request.form.getlist('room_name[]')
        capacities = [safe_int(c) for c in request.form.getlist('capacity[]')]
        event_data = db.collection('events').document(event_id).get().to_dict()
        judges     = [s for s in event_data.get('staff', []) if s.get('role') == 'Judge']
        if len(judges) < len(room_names):
            flash(f"Need {len(room_names)} judges but only {len(judges)} assigned.", "warning")
            return redirect('/coordinator/dashboard')
        random.shuffle(judges)
        regs = [r for r in (db.collection('registrations')
                              .where(filter=_ff('event_id', '==', event_id)).stream())
                if not r.to_dict().get('is_eliminated')]
        random.shuffle(regs)
        # Nobody marks their own entry (UPG-633) or one they said they know
        # (UPG-166): those go first, to a room with another judge
        import services_judge_conflicts
        import services_own_entry
        usns  = {j['email']: services_own_entry.usn_of(db, j['email']) for j in judges}
        in_it = {r.id: {e for e, usn in usns.items() if services_judge_conflicts.why_not(r.to_dict(), e, usn)} for r in regs}
        regs.sort(key=lambda r: not in_it[r.id])
        reg_index = 0
        for i, (room, cap) in enumerate(zip(room_names, capacities)):
            judge = judges[i]
            for _ in range(cap):
                reg = next((r for r in regs if judge['email'] not in in_it[r.id]), None)
                if reg is None: break
                regs.remove(reg)
                db.collection('registrations').document(reg.id).update({
                    'assigned_room': room.strip(),
                    'assigned_judge_email': judge['email'],
                    'assigned_judge_name': judge['name']})
                reg_index += 1
        left = [str(registration_state.own_team(r.to_dict().get('team_name')) or r.to_dict().get('lead_name') or r.id) for r in regs if in_it[r.id]]
        if left:
            flash(f"Not placed, because the judge with a free seat is in the entry or knows it: {', '.join(left)}.", "warning")
        log_action(db, "ROOMS_ALLOCATED",
                   f"{reg_index} teams in {len(room_names)} rooms for event {event_id}")
        flash(f"{reg_index} teams allocated across {len(room_names)} rooms!", "success")
    except Exception as exc:
        flash(f"Allocation error: {exc}", "danger")
    return redirect('/coordinator/dashboard')


# 8. TRIGGER REMINDERS
@coord_bp.route('/trigger_reminders/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def trigger_reminders(event_id):
    _event_or_abort(event_id, 'manage_registrations')
    try:
        event_data  = db.collection('events').document(event_id).get().to_dict()
        round_num   = event_data.get('active_round', 1)
        email_count = wa_count = 0
        for r in (db.collection('registrations')
                    .where(filter=_ff('event_id', '==', event_id)).stream()):
            d = r.to_dict()
            if d.get('is_eliminated') or not d.get('assigned_room'): continue
            import services_entry   # not on the SPOC's entry list (UPG-214)
            if services_entry.left_out(event_data, d): continue
            lead_email = d.get('lead_email', ''); lead_name = d.get('lead_name', 'Participant')
            room = d['assigned_room']
            judge = d.get('assigned_judge_name') or ''   # not every event has judges (UPG-740)
            phone = _phone(d)
            body = (f"ROUND {round_num} ALERT\n\nHello {lead_name},\n\n"
                    f"You are in Round {round_num} of '{event_data['title']}'.\n"
                    f"Room: {room}\n" + (f"Judge: {judge}\n" if judge else '') + "\nBest of luck!")
            import services_hackathon
            if services_hackathon.email_allowed(event_data, 'room'):
                send_broadcast_email([lead_email], f"Round {round_num} Details",
                                      body, event_data['title'])
                email_count += 1
            else:   # a portal notice instead (UPG-195)
                services_hackathon.notify(db, {**event_data, 'id': event_id}, d, f"Round {round_num} details",
                                          body, link=f"/hackathon/{event_id}")
            if phone and _wa(send_room_assignment_whatsapp, phone, lead_name,
                             f"{event_data['title']}, round {round_num}", room, judge):
                wa_count += 1
        flash(f"Round {round_num} alerts — {email_count} emails, {wa_count} WhatsApp.", "success")
    except Exception as exc:
        flash(f"Reminder error: {exc}", "danger")
    return redirect('/coordinator/dashboard')


# 9. PROMOTE ROUND / ELIMINATION
@coord_bp.route('/promote_round/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def promote_round(event_id):
    event_d = _event_or_abort(event_id, 'publish_results')
    try:
        # The SPOC panel's rule: the average judge score, history kept (UPG-149)
        import services_rounds
        result = services_rounds.advance(
            db, event_id=event_id, event=event_d, mode='cutoff',
            cutoff=request.form.get('cutoff_score'), expected_round=request.form.get('round'),
            eliminate_unscored=request.form.get('eliminate_unscored') == 'yes',
            actor=session.get('user_id', ''))
        if not result['ok']:
            flash(result['message'], "warning")
            return redirect('/coordinator/dashboard')
        for t in result['eliminated']:
            rd = t['reg']
            _wa(send_elimination_whatsapp, _phone(rd), rd.get('lead_name', ''),
                event_d.get('title', 'Event'), f"round {result['round'] - 1}")
        log_action(db, "ROUND_PROMOTED",
                   f"Event {event_id}: {len(result['advanced'])} promoted, {len(result['eliminated'])} "
                   f"eliminated. Cutoff={request.form.get('cutoff_score')}")
        flash(result['message'], "success")
    except Exception as exc:
        flash(f"Promotion error: {exc}", "danger")
    return redirect('/coordinator/dashboard')


# 10. BROADCAST
@coord_bp.route('/broadcast/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def broadcast_message(event_id):
    _event_or_abort(event_id, 'manage_registrations')
    try:
        subject   = request.form.get('subject', '').strip()
        message   = request.form.get('message', '').strip()
        event_doc = db.collection('events').document(event_id).get()
        if not event_doc.exists: return redirect('/coordinator/dashboard')
        event_title = event_doc.to_dict().get('title', 'Event')
        import services_entry   # teams not on the SPOC's entry list hear nothing more (UPG-214)
        regs        = [r for r in db.collection('registrations')
                       .where(filter=_ff('event_id', '==', event_id)).stream()
                       if not services_entry.left_out(event_doc.to_dict() or {}, r.to_dict() or {})
                       and not services_entry.inactive(r.to_dict() or {})]   # QA Q-22 (UPG-510)
        email_list  = list({r.to_dict().get('lead_email') for r in regs
                            if r.to_dict().get('lead_email')})
        phone_list  = list({_phone(r.to_dict()) for r in regs if _phone(r.to_dict())})
        import services_hackathon
        event_data = event_doc.to_dict() or {}
        if services_hackathon.email_allowed(event_data, 'broadcast'):
            send_broadcast_email(email_list, subject, message, event_title)
        else:   # an update on the hackathon page instead (UPG-195)
            services_hackathon.post_update(db, event_id, event_data, subject, message, kind='announcement',
                                           by=session.get('user_id', ''))
        wa_sent = 0
        if _WA:
            try:
                res = send_broadcast_whatsapp(phone_list, event_title, subject, message)
                wa_sent = res.get('sent', 0)
            except Exception: pass
        flash(f"Sent to {len(email_list)} emails, {wa_sent} WhatsApp.", "success")
    except Exception as exc:
        flash(f"Broadcast error: {exc}", "danger")
    return redirect('/coordinator/dashboard')


# 11. PUBLISH RESULTS
@coord_bp.route('/publish_results/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def publish_results(event_id):
    event = _event_or_abort(event_id, 'publish_results')
    import services_sports
    if services_sports.has_tournament(event):
        try:                                     # a tournament publishes its places (UPG-342)
            for note in services_sports.publish(db, event_id, session.get('user_id', '')):
                flash(note, 'success')
        except services_sports.TournamentError as exc:
            flash(str(exc), 'warning')
        return redirect('/coordinator/dashboard')
    import services_leaderboard
    waits = services_leaderboard.needs_tick(db, event_id, request.form)
    if waits:                                    # back to this event's card, which has the tick (UPG-710)
        flash(waits, 'warning')
        return redirect(url_for('coordinator.dashboard', q=event.get('title') or ''))
    try:
        event_ref   = db.collection('events').document(event_id)
        event_data  = event_ref.get().to_dict() or {}
        event_title = event_data.get('title', 'Event')
        # The shared ranking (UPG-84): the same scores and places as every board.
        # Scores keep their decimals; equal scores share a place.
        from services_leaderboard import for_event
        regs = {}
        for r in (db.collection('registrations')
                    .where(filter=_ff('event_id', '==', event_id)).stream()):
            regs[r.id] = r.to_dict() or {}
        ranked = for_event(db, event_id)
        leaderboard = [{'team_name': row['team_name'], 'lead_name': row['lead_name'],
                        'email': row['lead_email'], 'phone': _phone(regs.get(row['id'], {})),
                        'score': row.get('score_text') or row['score'],   # "8.5", or a tournament's "Winner"
                        'penalty_text': row['penalty_text'], 'rank': row['rank']} for row in ranked]

        # Write final_rank + final_score to every scored registration
        for row in ranked:
            db.collection('registrations').document(row['id']).update({
                'final_score': row['score'],
                'final_rank':  row['rank'],
            })

        winners = [w for w in leaderboard if w['rank'] is not None and w['rank'] <= 3]
        import services_hackathon
        portal = services_hackathon.portal_only(event_data)   # one result email per team lead (UPG-194)
        for winner in winners:
            score = f"{winner['score']} ({winner['penalty_text']})" if winner['penalty_text'] else winner['score']   # UPG-712
            if not portal:
                send_result_email(str(winner['email']), str(winner['lead_name']), event_title, winner['rank'], score)
            if winner.get('phone'):
                _wa(send_result_whatsapp, winner['phone'], winner['lead_name'],
                    event_title, winner['rank'], None if portal else score)   # a hackathon team gets its place only (UPG-336)

        event_ref.update({'status': 'completed', 'winners': winners, 'results_published': True,   # as the SPOC's (UPG-139)
                          'completed_at': datetime.datetime.now(datetime.timezone.utc)})
        from routes_spoc import _push_results   # results by push too (UPG-157)
        _push_results(event_id)
        if portal:
            import services_hackathon_eval
            flash(services_hackathon_eval.publish_results(
                db, event_id, {**event_data, 'id': event_id}, session.get('user_id', ''))['message'], 'info')

        # Kick off AI summaries in background (best-effort — won't block publish)
        try:
            from flask import current_app
            import threading
            # The thread has no request: take the app and the coordinator's
            # details now, not through the request-bound proxies (UPG-203)
            app = current_app._get_current_object()  # type: ignore[attr-defined]
            who = {'user_id': session.get('user_id'), 'role': session.get('role'),
                   'name': session.get('name'), 'category': session.get('category', 'General')}

            def _bg_summaries():
                try:
                    with app.app_context():
                        from routes_ai_matching import generate_summaries as _gen
                        with app.test_request_context(f'/ai/generate_summaries/{event_id}', method='POST'):
                            from flask import session as _s
                            _s.update(who)
                            _gen(event_id)
                except Exception:
                    import logging as _log
                    _log.getLogger(__name__).exception('Background summary generation failed for %s', event_id)
            threading.Thread(target=_bg_summaries, daemon=True, name=f'summaries-{event_id}').start()
        except Exception as exc:
            import logging as _log
            _log.getLogger(__name__).warning('Background summary generation failed: %s', exc)

        log_action(db, "RESULTS_PUBLISHED", f"Event {event_id} by {session.get('user_id')}")
        flash("Results published! Top 3 notified. AI summaries generating in background." if ranked
              else "Results published without a ranking.", "success")
        from services_certificate_runs import on_results_published   # position certificates (UPG-124)
        note = on_results_published(db, event_id, session.get('user_id', ''))
        if note:
            flash(note, 'info')
    except Exception as exc:
        flash(f"Publish error: {exc}", "danger")
    return redirect('/coordinator/dashboard')


# 12–13. EXPORTS: the shared export service (UPG-03); 403 without export_data
@coord_bp.route('/export_registrations/<event_id>')
@login_required
def export_registrations(event_id):
    import services_export
    from routes_spoc import _export_name
    event = _event_or_abort(event_id, 'export_data')
    columns, rows = services_export.registration_table(db, event_id)   # read once: columns follow the data (UPG-222)
    return Response(services_export.to_csv(rows, columns), mimetype='text/csv',
                    headers={"Content-Disposition": f"attachment; filename={_export_name(event, 'Registrations.csv')}"})


@coord_bp.route('/registrations/<event_id>/export_filtered')
@login_required
def export_filtered(event_id):
    """The registrations list as filtered and searched on the page, every
    detail plus "What to fix" (UPG-265)."""
    import services_entry
    import services_export
    import services_registration_filters as reg_filters
    import services_team_confirm as confirm
    from routes_spoc import _export_name
    from utils_pagination import matches
    event = _event_or_abort(event_id, 'export_data')
    event['id'] = event_id
    regs = [dict(d.to_dict() or {}, id=d.id) for d in
            db.collection('registrations').where(filter=_ff('event_id', '==', event_id)).stream()]
    listed = dict(event, **{services_entry.SWITCH: True})
    picked = reg_filters.chosen(request.args)
    shown = reg_filters.apply(
        regs, picked, event,
        on_list=lambda r: None if services_entry.inactive(r) else bool(services_entry.may_enter(listed, r)),
        checked_in=checked_in)
    q = (request.args.get('q') or '').strip()
    for reg in shown:
        reg['member_search'] = ' '.join(str(m.get(k) or '') for m in reg.get('members') or [] if isinstance(m, dict)
                                        for k in ('name', 'usn', 'email'))
    shown = [r for r in shown if matches(r, q, SEARCH_FIELDS)]
    member_confirm = confirm.enabled(event)
    only = {r['id']: '; '.join(reg_filters.problems(r, event, member_confirm)) for r in shown}
    columns, rows = services_export.registration_table(db, event_id, only=only)
    return Response(services_export.to_csv(rows, columns), mimetype='text/csv',
                    headers={"Content-Disposition":
                             f"attachment; filename={_export_name(event, 'Registrations-filtered.csv')}"})


@coord_bp.route('/export_excel/<event_id>')
@login_required
def export_excel(event_id):
    import services_export
    from routes_spoc import XLSX_MIMETYPE, _export_name
    event = _event_or_abort(event_id, 'export_data')
    return Response(services_export.registrations_xlsx(db, event_id), mimetype=XLSX_MIMETYPE,
                    headers={"Content-Disposition": f"attachment; filename={_export_name(event, 'Registrations.xlsx')}"})


# 14. WALK-IN / ON-SPOT
def _runs_a_desk() -> bool:
    """Whether this person's roles include registering walk-ins; each event is still checked."""
    held = {session.get('role', '')} | set(services_staff.of_session(session))
    return bool(held & {'EventCoordinator', 'Coordinator', 'SuperAdmin', 'Super Admin', 'UniversityAdmin'})


def _coordinators_of(event) -> list:
    """The names of the event's coordinators, each once."""
    people = [str(m.get('name') or '').strip() for m in event.get('staff') or []
              if isinstance(m, dict) and m.get('role') in ('EventCoordinator', 'Coordinator')]
    return [p for p in dict.fromkeys(people) if p]


def _who_runs_the_desk(db):
    """For a helper who may not register walk-ins: their events still to end, and
    the coordinators who do it there (UPG-784). Names only."""
    from services_workflow import EVENT_DAY_STATUSES
    me, rows = session.get('user_id', ''), []
    for e in db.collection('events').where(filter=_ff('status', 'in', list(EVENT_DAY_STATUSES))).stream():
        event = e.to_dict() or {}
        window = registration_state.checkin_window(event)
        if window['key'] == 'over' or not services_staff.on_staff(event, me, except_as=('Judge',)):
            continue
        rows.append({'title': event.get('title') or 'Untitled', 'date': str(event.get('date') or ''),
                     'now': window['key'] == 'open', 'people': _coordinators_of(event)})
    return sorted(rows, key=lambda r: (not r['now'], r['date'], r['title'].lower()))


@coord_bp.route('/on_spot')
@login_required
@role_required(['EventCoordinator', 'Volunteer', 'SuperAdmin', 'Super Admin'])   # a volunteer reads who to ask (UPG-784)
def on_spot_form():
    """The walk-in desk: choose the event, and its own registration form opens (UPG-221)."""
    from services_workflow import EVENT_DAY_STATUSES
    from services_permission import can
    import services_batch
    import services_desk
    roles_once = services_batch.remembering(db, 'role_assignments')
    # Only the events they may register a walk-in at, as the form's own check (UPG-630)
    events = [{'id': e.id, 'title': e.to_dict().get('title'), 'date': e.to_dict().get('date'),
               'now': registration_state.checkin_window(e.to_dict() or {})['key'] == 'open',   # on today, any of its days
               'full': services_desk.full(db, e.id, e.to_dict() or {})}
              for e in (db.collection('events')
                          .where(filter=_ff('status', 'in', list(EVENT_DAY_STATUSES))).stream())
              if can(session, 'manage_registrations', dict(e.to_dict() or {}, id=e.id), db=roles_once)]
    events.sort(key=lambda e: (not e['now'], str(e['date'] or ''), str(e['title'] or '').lower()))
    return render_template('coordinator/on_spot.html', events=events, chosen=request.args.get('event', ''),
                           ask=[] if events else _who_runs_the_desk(db),
                           helper=not _runs_a_desk())


@coord_bp.route('/process_walkin', methods=['POST'])
@login_required
@role_required(['EventCoordinator', 'SuperAdmin', 'Super Admin'])
def process_walkin():
    """A walk-in given by name, email, phone and USN alone, as the desk's page
    sent it before UPG-221. It counts the seat, takes the event's own fee and
    checks the person in as the form does; an event that asks more is sent to
    its form."""
    try:
        event_id = request.form.get('event_id', '')
        email    = request.form.get('email', '').lower().strip()
        name     = request.form.get('name', '').strip()
        usn      = request.form.get('usn', '').upper().strip()
        phone    = request.form.get('phone', '').strip()
        if not event_id or not email or not name:
            flash("Event, name and email are required.", "warning")
            return redirect('/coordinator/on_spot')
        from services_permission import can
        walkin_event = db.collection('events').document(event_id).get()
        event_doc = dict(walkin_event.to_dict() or {}, id=event_id) if walkin_event.exists else {}
        if not event_doc or not can(session, 'manage_registrations', event_doc, db=db):
            flash("You can only register walk-ins for events you're assigned to.", "danger")
            return redirect('/coordinator/on_spot')
        import services_desk
        from routes_forms import ADD_DESK, on_a_team_for, registration_schema
        from services_participants import allowed_types
        from services_payments import registration_fee
        if not services_desk.takes_walk_ins(event_doc) or services_desk.full(db, event_id, event_doc):
            flash(services_desk.full(db, event_id, event_doc) or "This event isn't taking walk-ins.", "danger")
            return redirect('/coordinator/on_spot')
        if services_desk.needs_the_form(event_doc, registration_schema(event_id, event_doc)):
            flash("This event asks for more than a name and email: fill in its form.", "info")
            return redirect(f'/forms/register/{event_id}?add={ADD_DESK}')
        fee = registration_fee(event_doc, allowed_types(event_doc)[0], '', 1)
        mode = request.form.get('payment_mode', '')
        if fee > 0 and mode not in services_desk.PAYMENT_MODES:
            flash(services_desk.CHOOSE_PAYMENT, "danger")
            return redirect('/coordinator/on_spot')
        event_title = event_doc.get('title', 'Event')
        if on_a_team_for(event_id, [email]):
            flash(f"{email} is already registered for {event_title}; check them in from the scanner instead.", "info")
            return redirect('/coordinator/on_spot')
        # A new walk-in gets an account they open with an emailed one-time
        # set-password link; no password is ever sent (UPG-33)
        is_new = not db.collection('users').document(email).get().exists
        if is_new:
            create_unverified_account(db, email, name, phone, usn=usn)

        reg_id = generate_reg_id()   # UPG-95
        try:
            create_registration(db, reg_id, {
                'reg_id': reg_id, 'event_id': event_id, 'event_title': event_title,
                'lead_name': name, 'lead_email': email, 'lead_usn': usn, 'lead_phone': phone,
                'team_name': 'Individual', 'member_count': 1,
                'members': [{'role': 'Lead', 'name': name, 'email': email, 'usn': usn, 'phone': phone}],
                'status': 'Confirmed', **services_desk.payment(fee, mode),
                'registered_at': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'attendance': 'Pending', 'is_eliminated': False, 'current_round': event_doc.get('active_round', 1),
                'added_by': str(session.get('user_id') or '').strip().lower(),
                'source': services_desk.SOURCE})   # a desk sign-up, not an online form (UPG-145)
        except AlreadyRegistered:   # the database keeps one active registration per person (UPG-115)
            flash(f"{email} is already registered for {event_title}; check them in from the scanner instead.", "info")
            return redirect('/coordinator/on_spot')
        db.collection('events').document(event_id).update({'registration_count': firestore.Increment(1)})
        is_in, came_in = services_desk.let_in(reg_id, session)
        services_desk.email_ticket(event_doc, reg_id, email, name)
        if is_new:
            send_set_password_link(db, email, name,
                                   reason=f"when you registered at the desk for {event_title}")
        log_action(db, "WALKIN_REGISTERED", f"Walk-in {email} for event {event_id}")
        flash(f"{name} is registered ({reg_id}). {came_in}", "success" if is_in else "warning")
    except Exception as exc:
        flash(f"Walk-in error: {exc}", "danger")
    return redirect('/coordinator/on_spot')


# 15. QR SCANNER
@coord_bp.route('/scanner')
@login_required
@role_required(['EventCoordinator', 'Volunteer', 'Student', 'SuperAdmin', 'Super Admin'])   # volunteers scan where assigned (UPG-120); students on a shift (UPG-167)
def scanner_selector():
    user_email = session.get('user_id', '')
    user_name  = session.get('name', user_email.split('@')[0].title())
    is_super   = session.get('role', '') in ('SuperAdmin', 'Super Admin')

    tomorrow = day_text((registration_state.today() + datetime.timedelta(days=1)).isoformat())

    import services_sports
    from services_permission import can
    from services_workflow import EVENT_DAY_STATUSES
    events = []
    for e in db.collection('events').where(filter=_ff('status', 'in', list(EVENT_DAY_STATUSES))).stream():
        d = e.to_dict()
        in_staff  = services_staff.on_staff(d, user_email, except_as=('Judge',))   # a judge doesn't scan (UPG-632)
        in_coords = user_email in d.get('coordinators', [])
        if not (is_super or in_staff or in_coords):
            continue
        window = registration_state.checkin_window(d)   # its first day to its last, in India (UPG-674)
        if window['key'] == 'over':
            continue
        events.append({
            'id':       e.id,
            'title':    d.get('title', 'Untitled'),
            'date':     str(d.get('date') or ''),
            'time':     d.get('time', ''),
            'venue':    venue_label(d),   # UPG-111
            'category': d.get('category', 'General'),
            'reg_count': int(d.get('registration_count', 0) or 0),
            'max_cap':   int((d.get('limits') or {}).get('max_participants', 0) or 0),
            'is_today':    window['key'] == 'open' and bool(window['first']),   # on today, any of its days
            'is_tomorrow': window['key'] == 'before' and window['first'] == tomorrow,
            # Matches to score, for whoever the matches page lets in (UPG-671)
            'matches': services_sports.has_tournament(d) and any(
                can(session, p, dict(d, id=e.id), db=db) for p in ('edit_event', 'manage_registrations')),
        })

    events.sort(key=lambda x: (x['date'], str(x['time'] or '99:99')))   # in the order of the day (UPG-843)
    today_events    = [e for e in events if e['is_today']]
    tomorrow_events = [e for e in events if e['is_tomorrow']]
    upcoming_events = [e for e in events if not e['is_today'] and not e['is_tomorrow']]

    return render_template('coordinator/scanner_selector.html',
        user_name=user_name,
        today_events=today_events,
        tomorrow_events=tomorrow_events,
        upcoming_events=upcoming_events,
        total_assigned=len(events),
        runs_a_desk=_runs_a_desk(),
        may_ask='Volunteer' in [session.get('role')] + services_staff.of_session(session),
    )


@coord_bp.route('/scan/<event_id>')
@login_required
@role_required(['EventCoordinator', 'Volunteer', 'Student', 'SuperAdmin', 'Super Admin'])   # volunteers scan where assigned (UPG-120); students on a shift (UPG-167)
def scan_page(event_id):
    import services_sessions
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        return redirect('/coordinator/scanner')
    d = doc.to_dict()
    user_email = session.get('user_id', '')
    is_super   = session.get('role', '') in ('SuperAdmin', 'Super Admin')
    in_staff  = services_staff.on_staff(d, user_email, except_as=('Judge',))   # a judge doesn't scan (UPG-632)
    in_coords = user_email in d.get('coordinators', [])
    if not is_super and not in_staff and not in_coords:
        flash("You are not assigned to scan for this event.", "danger")
        return redirect('/coordinator/scanner')
    today_str      = datetime.datetime.now().strftime('%Y-%m-%d')
    event_date_str = str(d.get('date', ''))[:10]
    import services_registration_state
    window = services_registration_state.checkin_window(d)   # first day to last, in India (UPG-378)
    scanning_open  = window['key'] == 'open'
    # Outside their shift a rota volunteer's scans are all refused (BLK-18): the page
    # says when the shift is, before a queue forms (UPG-843)
    import services_volunteer
    from services_permission import can
    shift = None
    if scanning_open and not can(session, 'check_in', dict(d, id=event_id), db=db):
        shift = services_volunteer.nearest_shift(d, user_email)
    return render_template('coordinator/scan.html', checkin=window, shift=shift,
                            by_name=_runs_a_desk(),   # those the kiosk's search lets in
                            ask=_coordinators_of(d),
                            event_id=event_id,
                            event_title=d.get('title'),
                            event_date=event_date_str,
                            today=today_str,
                            scanning_open=scanning_open,
                            sessions=services_sessions.sessions_for(d))   # session mode (UPG-159)


# ── The run sheet (UPG-272) ────────────────────────────────────────────────

RUNSHEET_ROLES = COORD_ROLES + ['Volunteer']


@coord_bp.route('/runsheet/<event_id>')
@login_required
@role_required(RUNSHEET_ROLES)
def runsheet_page(event_id):
    """The day's schedule for the event's staff: what, when, where, who is
    responsible and how far along it is."""
    import services_runsheet as runsheet
    from services_permission import can
    event = _event_or_abort(event_id, 'check_in')
    sheet = runsheet.rows(event, runsheet.staff_fields(db, event_id))
    # "you": the owner typed is this person's name, email, or their name on the event's staff list
    email = str(session.get('user_id') or '').strip().casefold()
    me = {str(session.get('name') or '').strip().casefold(), email} | {
        str(m.get('name') or '').strip().casefold() for m in event.get('staff') or []
        if isinstance(m, dict) and str(m.get('email') or '').strip().casefold() == email}
    me.discard('')
    may_edit = can(session, 'edit_event', event, db=db)
    return render_template('coordinator/runsheet.html', event=event, sheet=sheet,
                           groups=runsheet.by_owner(sheet), me=me, may_edit=may_edit,
                           staff_statuses=[(k, runsheet.STATUS_LABELS[k]) for k in runsheet.STAFF_STATUSES],
                           public_statuses=[(k, runsheet.STATUS_LABELS[k]) for k in runsheet.PUBLIC_STATUSES],
                           no_days=runsheet.multi_day(event) and any(not i.get('day') for i in sheet))


@coord_bp.route('/runsheet/<event_id>/status', methods=['POST'])
@login_required
@role_required(RUNSHEET_ROLES)
def runsheet_status(event_id):
    """Move one item along. The event's staff mark it ready, running or done;
    delaying or cancelling it, which participants see, is the organiser's."""
    import services_runsheet as runsheet
    from flask import abort
    from services_permission import can
    from services_sessions import dated
    event = _event_or_abort(event_id, 'check_in')
    status = request.form.get('status', '')
    item_id = request.form.get('item', '')
    back = f'/coordinator/runsheet/{event_id}'
    if status not in runsheet.STATUS_LABELS:
        flash("Choose a status from the list.", "danger")
        return redirect(back)
    current = next((i for i in event.get('agenda') or []
                    if isinstance(i, dict) and str(i.get('id') or '') == item_id), None)
    if current is None:
        flash("That item is no longer on the schedule. The run sheet below is the current one.", "warning")
        return redirect(back)
    seen_by_participants = status in runsheet.PUBLIC_STATUSES or runsheet.status_of(current) in runsheet.PUBLIC_STATUSES
    if seen_by_participants and not can(session, 'edit_event', event, db=db):
        abort(403)
    actor = session.get('user_id', '')
    after = [dict(i, status=status) if i is current else i for i in event.get('agenda') or []]
    sentences = runsheet.changes(dated(event), dated(event, after))
    runsheet.set_status(db, event_id, event, item_id, status, actor)
    flash(f"\u201c{current.get('title', '')}\u201d is now: {runsheet.STATUS_LABELS[status]}.", "success")
    if sentences and request.form.get('announce') == '1':
        told = runsheet.announce(db, event_id, event, sentences, actor)
        flash(f"Posted to the event's announcements and sent to {told} registered "
              f"{'person' if told == 1 else 'people'} as a notification: " + ' '.join(sentences), "info")
    elif sentences:
        flash("Participants were not told (the box was not ticked). The public schedule shows the mark.", "info")
    return redirect(back)


@coord_bp.route('/scan-hud/<event_id>')
@login_required
@role_required(['EventCoordinator', 'SuperAdmin', 'Super Admin', 'ClubSPOC'])
def scan_hud_page(event_id):
    """Full-screen Dedicated Coordinator Scan HUD with haptic/audio feedback and offline sync."""
    target_db = db
    try:
        from app import db as app_db
        if app_db is not None:
            target_db = app_db
    except Exception:
        pass

    doc = target_db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "warning")
        return redirect('/coordinator/scanner')
    d = doc.to_dict()
    d['id'] = event_id
    from services_permission import can
    if not can(session, 'check_in', d, db=target_db):
        flash("You're not assigned to check in at this event.", "warning")
        return redirect('/coordinator/scanner')
    import services_entry   # the SPOC's entry list (UPG-214)
    return render_template('coordinator/scan_hud.html', event=d, event_id=event_id,
                           entry=services_entry.counts(target_db, event_id, d))


@coord_bp.route('/scan-hud/<event_id>/entry.json')
@login_required
@role_required(['EventCoordinator', 'SuperAdmin', 'Super Admin', 'ClubSPOC'])
def scan_hud_entry(event_id):
    """The entry list for the scanner (UPG-214): the counts, and the tickets
    to turn away, kept on the phone for scans made without a connection."""
    from flask import abort
    import services_entry
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = dict(doc.to_dict() or {}, id=event_id)
    if not can(session, 'check_in', event, db=db):
        abort(403)
    regs = [(r.id, r.to_dict() or {}) for r in
            db.collection('registrations').where(filter=_ff('event_id', '==', event_id)).stream()]
    return jsonify(dict(services_entry.counts(db, event_id, event, regs=regs),
                        blocked=services_entry.blocked_ids(db, event_id, event, regs=regs)))


def _registration_for_staff(reg_id, permission='check_in'):
    """Return (reg, event) if the session may act on this registration's event."""
    from services_permission import can
    reg_doc = db.collection('registrations').document(reg_id).get()
    if not reg_doc.exists:
        return None, None
    reg = reg_doc.to_dict() or {}
    ev_doc = db.collection('events').document(str(reg.get('event_id', ''))).get()
    event = dict(ev_doc.to_dict() or {}, id=reg.get('event_id')) if ev_doc.exists else None
    if event is None or not can(session, permission, event, db=db):
        return reg, None
    return reg, event


@coord_bp.route('/get_ticket/<reg_id>')
@login_required
def get_ticket(reg_id):
    """What the coordinator scanner shows: names, team, room, attendance.

    Only staff who can check in at this event; never emails, phones or
    form answers (BLK-04).
    """
    reg, event = _registration_for_staff(reg_id)
    if reg is None:
        return jsonify({'status': 'error', 'message': 'INVALID TICKET'})
    if event is None:
        return jsonify({'status': 'error', 'message': 'Not authorised for this event'}), 403
    data = {k: reg.get(k) for k in ('reg_id', 'lead_name', 'lead_usn', 'team_name', 'assigned_room',
                                    'allocated_room', 'attendance', 'payment_status', 'event_title')}
    data['reg_id'] = data['reg_id'] or reg_id
    data['team_name'] = registration_state.own_team(data['team_name'])
    data['members'] = [{'name': m.get('name', ''), 'usn': m.get('usn', ''), 'attendance': m.get('attendance', '')}
                       for m in (reg.get('members') or [])]
    return jsonify({'status': 'success', 'data': data})


@coord_bp.route('/mark_attendance_granular', methods=['POST'])
@login_required
def mark_attendance_granular():
    try:
        data         = request.json or {}
        reg_id       = data.get('reg_id')
        present_usns = data.get('present_usns', [])
        if not reg_id:
            return jsonify({'status': 'error', 'message': 'Missing reg_id'})
        reg_data, event = _registration_for_staff(reg_id)
        if not reg_data:
            return jsonify({'status': 'error', 'message': 'Registration not found'})
        if event is None:
            return jsonify({'status': 'error', 'message': 'Not authorised for this event'}), 403
        reg_ref  = db.collection('registrations').document(reg_id)
        from routes_ticket import payment_allows_entry   # the scanner's own rule (UPG-642)
        if payment_state.status(reg_data) == 'pending' or not payment_allows_entry(reg_data, event):
            return jsonify({'status': 'error', 'message': 'PAYMENT PENDING!'})
        members = [dict(m) if isinstance(m, dict) else m for m in reg_data.get('members') or []]
        present = data.get('present')
        if isinstance(present, list):
            # The scanner sends each person's place in the team (UPG-318), so
            # someone with no USN, the lead often, is saved as ticked
            from routes_ticket import LEAD_KEY
            keys = {str(k) for k in present}
            places = {str(i) for i, m in enumerate(members) if isinstance(m, dict)}
            here = {i for i in places if i in keys}
            count = len(keys & (places | {LEAD_KEY}))
        else:
            here = {str(i) for i, m in enumerate(members) if isinstance(m, dict) and m.get('usn') in present_usns}
            count = len(present_usns)
        import services_entry   # the SPOC's entry list (UPG-214)
        if count and services_entry.inactive(reg_data):   # a cancelled team can only be marked absent (UPG-215)
            return jsonify({'status': 'cancelled', 'message': services_entry.refusal(reg_data)}), 409
        if count and not services_entry.may_enter(event, reg_data):
            return jsonify({'status': 'not_selected', 'message': services_entry.REFUSED}), 409
        for i, m in enumerate(members):
            if isinstance(m, dict):
                m['attendance'] = 'Present' if str(i) in here else 'Absent'
        # Keep the first check-in time: the scan already recorded it (UPG-02)
        reg_ref.update({'members': members,
                        'attendance': 'Present' if count else 'Absent',
                        'attendance_days': (services_entry.days_with_today(event, reg_data) if count
                                            else reg_data.get('attendance_days') or []),
                        'checkin_time': reg_data.get('checkin_time') or datetime.datetime.now().strftime("%H:%M:%S")})
        log_action(db, "ATTENDANCE_MARKED",
                   f"Reg {reg_id}: {count} members marked present")
        return jsonify({'status': 'success',
                        'message': f"{count} {'member' if count == 1 else 'members'} marked present."})
    except Exception as exc:
        return jsonify({'status': 'error', 'message': str(exc)})


# 16. CERTIFICATE
@coord_bp.route('/certificate/<reg_id>/<usn>')
@login_required
def generate_certificate(reg_id, usn):
    reg_doc = db.collection('registrations').document(reg_id).get()
    if not reg_doc.exists: return "Registration not found.", 404
    data = reg_doc.to_dict()
    # BLK-04: the registrant (lead or a member) or staff who issue certificates
    viewer = (session.get('user_id') or '').lower()
    is_registrant = viewer and (
        (data.get('lead_email') or '').lower() == viewer or
        any((m.get('email') or '').lower() == viewer for m in data.get('members', [])))
    if not is_registrant and _registration_for_staff(reg_id, 'issue_certificates')[1] is None:
        return "Not authorised.", 403
    student_name = None
    if data.get('lead_usn') == usn:
        if data.get('attendance') != 'Present':
            return "Certificate denied: marked Absent.", 403
        student_name = data.get('lead_name')
    else:
        for m in data.get('members', []):
            if m.get('usn') == usn:
                if m.get('attendance') != 'Present':
                    return "Certificate denied: marked Absent.", 403
                student_name = m.get('name')
                break
    if not student_name:
        return "Student not found in this registration.", 404
    # Their certificate from the new store, if issued: its public page (UPG-126)
    import services_certificates
    from db_adapter import to_uuid
    ids = {str(reg_id), str(to_uuid(reg_id))}            # the SQL layer keys registrations by UUID
    issued = [c for c in services_certificates.for_event(data['event_id'])
              if str(c.get('reg_id')) in ids and c.get('name') == student_name]
    if issued:
        issued.sort(key=lambda c: c['cert_type'] not in services_certificates.ATTENDED_TYPES)
        return redirect(f"/verify/{issued[0]['number']}")
    event_data = db.collection('events').document(data['event_id']).get().to_dict()
    return render_template('participant/certificate.html',
                            student_name=student_name, event=event_data)
