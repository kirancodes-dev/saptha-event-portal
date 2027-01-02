"""routes_od.py — on-duty letters (UPG-506).

/participant/od                 the student's OD letters
/participant/od/<reg_id>        one printable letter
/spoc/event/<event_id>/od       the organiser's OD list (printable, ?format=csv)
"""
import csv
import io

from flask import Blueprint, Response, abort, render_template, request, session

from models import db
from utils import login_required
import services_od

od_bp = Blueprint('od', __name__)

ADMIN_ROLES = ('SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin')


def _profile(email):
    d = db.collection('users').document(email).get()
    return (d.to_dict() or {}) if d.exists else {}


@od_bp.route('/participant/od')
@login_required
def my_od():
    email = session.get('user_id')
    return render_template('od/mine.html', letters=services_od.my_letters(db, email))


@od_bp.route('/participant/od/<reg_id>')
@login_required
def od_letter(reg_id):
    email = session.get('user_id')
    entry = services_od.letter(db, email, reg_id)
    if not entry:
        abort(404)
    return render_template('od/letter.html', e=entry, profile=_profile(email))


@od_bp.route('/spoc/event/<event_id>/od')
@login_required
def event_od(event_id):
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if session.get('role') not in ADMIN_ROLES and not can(session, 'edit_event', ev, db=db):
        abort(403)
    rows = services_od.event_list(db, event_id)
    if request.args.get('format') == 'csv':
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(['Roll number', 'Name', 'Email', 'Team', 'Attendance'])
        from services_export import safe_rows
        w.writerows(safe_rows([r['usn'], r['name'], r['email'], r['team'], r['attendance'] or 'Not marked'] for r in rows))
        return Response(buf.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': f'attachment; filename=od-list-{event_id}.csv'})
    return render_template('od/event.html', ev=ev, rows=rows)
