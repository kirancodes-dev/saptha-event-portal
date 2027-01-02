"""routes_volunteer.py — volunteer sign-up and shift rota (UPG-167).

/volunteer                          open shifts students can apply for, and their own
/volunteer/apply/<shift_id>         apply for a shift
/spoc/event/<event_id>/volunteers   the organiser's shifts and applications
  .../shift                         add a shift
  .../shift/<shift_id>/delete       remove a shift
  .../app/<app_id>/<action>         approve, reject, attended, not_attended
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session

from models import db
from utils import login_required, log_action
import services_staff
import services_volunteer as sv

volunteer_bp = Blueprint('volunteer', __name__)

# Whom the scanner's page lets in, on their events
SCANS = {'Student', 'Participant', 'Volunteer', 'EventCoordinator', 'Coordinator'}
ADMIN_ROLES = ('SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin')


def _organiser_event(event_id):
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if session.get('role') not in ADMIN_ROLES and not can(session, 'edit_event', ev, db=db):
        abort(403)
    return ev


def _open_shifts():
    from services_event_types import is_listed
    out = []
    events = {}
    for d in db.collection(sv.SHIFTS).stream():
        shift = dict(d.to_dict() or {}, id=d.id)
        eid = shift.get('event_id')
        if eid not in events:
            e = db.collection('events').document(str(eid)).get()
            events[eid] = dict(e.to_dict() or {}, id=e.id) if e.exists else None
        ev = events[eid]
        if not ev or str(ev.get('status') or '').lower() == 'completed':
            continue
        when = sv.shift_words(shift.get('start'), shift.get('end'))
        if when and when['key'] == 'over':   # applying was refused anyway (UPG-843)
            continue
        if not is_listed(ev, viewer_dept=str(session.get('department') or session.get('category') or ''),
                         is_admin=session.get('role') in ADMIN_ROLES):
            continue
        out.append({'shift': shift, 'ev': ev, 'when': when})
    taken = {}
    for row in out:
        sid = row['shift']['id']
        if sid not in taken:
            taken[sid] = sv._approved_count(db, sid)
        row['open'] = max(0, int(row['shift'].get('slots') or 0) - taken[sid])
        row['hours'] = sv._hours(row['shift'])
    return sorted([r for r in out if r['open'] > 0], key=lambda r: str(r['shift'].get('start')))


@volunteer_bp.route('/volunteer')
@login_required
def opportunities():
    me = session.get('user_id')
    mine = sv.my_applications(db, me)
    applied = {a.get('shift_id') for a in mine if a.get('status') in ('pending', 'approved')}
    # A confirmed shift says when scanning opens, and has the way to it while it is on (UPG-843)
    scans = {session.get('role')} & SCANS or set(services_staff.of_session(session)) & SCANS
    for a in mine:
        a['when'] = sv.shift_words(a['shift'].get('start'), a['shift'].get('end'))
        a['scans'] = bool(scans) and a.get('status') == 'approved' and sv.rota_entry(a['event'], me) is not None
    return render_template('volunteer/opportunities.html', rows=_open_shifts(), mine=mine, applied=applied)


@volunteer_bp.route('/volunteer/apply/<shift_id>', methods=['POST'])
@login_required
def apply(shift_id):
    try:
        a = sv.apply(db, shift_id, session.get('user_id'), session.get('name', ''), request.form.get('note', ''))
        log_action(db, 'VOLUNTEER_APPLIED', f"{session.get('user_id')} applied for shift {shift_id} ({a['event_id']})")
        flash('Applied. The organiser will approve or decline your request.', 'success')
    except sv.VolunteerError as exc:
        flash(str(exc), 'warning')
    return redirect('/volunteer')


@volunteer_bp.route('/spoc/event/<event_id>/volunteers')
@login_required
def event_volunteers(event_id):
    ev = _organiser_event(event_id)
    shifts = sv.shifts_for(db, event_id)
    by_shift = {s['id']: s for s in shifts}
    apps = sv.applications_for(db, event_id)
    for a in apps:
        a['shift'] = by_shift.get(a.get('shift_id'), {})
    return render_template('volunteer/event.html', ev=ev, shifts=shifts, apps=apps)


@volunteer_bp.route('/spoc/event/<event_id>/volunteers/shift', methods=['POST'])
@login_required
def add_shift(event_id):
    _organiser_event(event_id)
    f = request.form
    try:
        s = sv.add_shift(db, event_id, f.get('role'), f.get('place'), f.get('start'), f.get('end'), f.get('slots'),
                         by=session.get('user_id', ''))
        log_action(db, 'VOLUNTEER_SHIFT_ADDED', f"{session.get('user_id')} added shift {s['id']} to {event_id}")
        flash('Shift added.', 'success')
    except sv.VolunteerError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/spoc/event/{event_id}/volunteers')


@volunteer_bp.route('/spoc/event/<event_id>/volunteers/shift/<shift_id>/delete', methods=['POST'])
@login_required
def delete_shift(event_id, shift_id):
    _organiser_event(event_id)
    shift = sv._doc(db, sv.SHIFTS, shift_id)
    if not shift or shift.get('event_id') != event_id:
        abort(404)
    sv.delete_shift(db, shift_id)
    log_action(db, 'VOLUNTEER_SHIFT_DELETED', f"{session.get('user_id')} removed shift {shift_id} from {event_id}")
    flash('Shift removed.', 'info')
    return redirect(f'/spoc/event/{event_id}/volunteers')


@volunteer_bp.route('/spoc/event/<event_id>/volunteers/app/<app_id>/<action>', methods=['POST'])
@login_required
def decide(event_id, app_id, action):
    _organiser_event(event_id)
    a = sv._doc(db, sv.APPLICATIONS, app_id)
    if not a or a.get('event_id') != event_id:
        abort(404)
    by = session.get('user_id', '')
    try:
        if action == 'approve':
            sv.approve(db, app_id, by)
        elif action == 'reject':
            sv.reject(db, app_id, by)
        elif action in ('attended', 'not_attended'):
            sv.mark_attended(db, app_id, action == 'attended', by)
        else:
            abort(404)
        log_action(db, 'VOLUNTEER_' + action.upper(), f"{by}: {a.get('email')} for shift {a.get('shift_id')}")
        flash('Saved.', 'success')
    except sv.VolunteerError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/spoc/event/{event_id}/volunteers')
