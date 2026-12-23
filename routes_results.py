"""routes_results.py — /results and /results/<event_id> (UPG-501): winners of
finished events, for everyone who may see the event."""
from flask import Blueprint, abort, render_template, request, session

from models import db
import services_results

results_bp = Blueprint('results', __name__)

ADMIN_ROLES = ('SuperAdmin', 'Super Admin', 'Admin', 'UniversityAdmin')


def _viewer():
    dept = ''
    if session.get('user_id'):
        try:
            doc = db.collection('users').document(session['user_id']).get()
            dept = ((doc.to_dict() or {}).get('department') or '') if doc.exists else ''
        except Exception:
            dept = ''
    return dept, session.get('role') in ADMIN_ROLES


@results_bp.route('/results')
def results_index():
    dept, is_admin = _viewer()
    q = request.args.get('q', '')
    events = services_results.results_list(db, dept, is_admin, q)
    return render_template('results/index.html', events=events, q=q)


@results_bp.route('/results/<event_id>')
def results_event(event_id):
    dept, is_admin = _viewer()
    ev, rows = services_results.event_results(db, event_id, dept, is_admin)
    if ev is None:
        abort(404)
    from services_event_tools import public_pages
    page = next((p for p in public_pages(ev) if p['icon'] in ('fa-trophy', 'fa-stopwatch', 'fa-chess')), None)   # UPG-742
    return render_template('results/event.html', ev=ev, rows=rows, medals=[] if rows else services_results.medals(ev), page=page)
