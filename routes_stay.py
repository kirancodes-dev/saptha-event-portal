"""routes_stay.py — the accommodation desk (UPG-181).

/spoc/event/<event_id>/stay                      requests, blocks and allotments (hospitality team)
/spoc/event/<event_id>/stay/settings             switch stays on and set the blocks (organiser, POST)
/spoc/event/<event_id>/stay/<reg_id>/allot       allot a block and room (POST)
/spoc/event/<event_id>/stay/<reg_id>/<action>    check_in, check_out, release (POST)
/spoc/event/<event_id>/stay.csv                  the list for the hostel office
"""
import csv
import io

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, session

from models import db
from utils import login_required, log_action
import services_stay as st

stay_bp = Blueprint('stay', __name__)


def _event(event_id, organiser=False):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if organiser:
        from services_permission import can
        if session.get('role') not in st.ADMIN_ROLES and not can(session, 'edit_event', ev, db=db):
            abort(403)
    elif not st.is_desk(db, ev, session):
        abort(403)
    return ev


@stay_bp.route('/spoc/event/<event_id>/stay')
@login_required
def desk(event_id):
    ev = _event(event_id)
    reqs = st.requests_for(db, event_id)
    taken = {b['id']: st.used(db, event_id, b['id']) for b in st.blocks(ev)}
    from services_permission import can
    organiser = session.get('role') in st.ADMIN_ROLES or can(session, 'edit_event', ev, db=db)
    return render_template('stay/desk.html', ev=ev, acc=st.settings(ev), blocks=st.blocks(ev), taken=taken,
                           requests=reqs, organiser=organiser, genders=st.GENDERS)


@stay_bp.route('/spoc/event/<event_id>/stay/settings', methods=['POST'])
@login_required
def save(event_id):
    ev = _event(event_id, organiser=True)
    try:
        st.save_settings(db, event_id, ev, request.form)
        log_action(db, 'STAY_SETTINGS', f"Accommodation settings for {event_id} saved by {session.get('user_id')}")
        flash('Accommodation settings saved.', 'success')
    except st.StayError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/spoc/event/{event_id}/stay')


@stay_bp.route('/spoc/event/<event_id>/stay/<reg_id>/allot', methods=['POST'])
@login_required
def allot(event_id, reg_id):
    ev = _event(event_id)
    try:
        stay = st.allot(db, ev, reg_id, request.form.get('block_id'), request.form.get('room'),
                        by=session.get('user_id', ''))
        log_action(db, 'STAY_ALLOTTED', f"{reg_id} allotted {stay['block_name']} {stay['room']} by {session.get('user_id')}")
        flash('Room allotted.', 'success')
    except st.StayError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/spoc/event/{event_id}/stay')


@stay_bp.route('/spoc/event/<event_id>/stay/<reg_id>/<action>', methods=['POST'])
@login_required
def mark(event_id, reg_id, action):
    if action not in ('check_in', 'check_out', 'release'):
        abort(404)
    ev = _event(event_id)
    try:
        st.mark(db, ev, reg_id, action, by=session.get('user_id', ''))
        flash('Saved.', 'success')
    except st.StayError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/spoc/event/{event_id}/stay')


@stay_bp.route('/spoc/event/<event_id>/stay.csv')
@login_required
def export(event_id):
    _event(event_id)
    out = io.StringIO()
    from services_export import safe_rows
    csv.writer(out).writerows(safe_rows(st.csv_rows(db, event_id)))
    log_action(db, 'STAY_EXPORTED', f"Accommodation list for {event_id} exported by {session.get('user_id')}")
    return Response(out.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename=stays-{event_id}.csv'})
