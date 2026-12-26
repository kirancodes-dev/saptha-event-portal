"""routes_clubs.py — club pages, members and office-bearers (UPG-182).

/clubs                                   every club
/clubs/<club_id>                         the club's page: about, office-bearers, events
/clubs/<club_id>/join                    ask to join (POST)
/clubs/<club_id>/manage                  the coordinator's page: requests, members, posts
/clubs/<club_id>/requests/<rid>/<action> approve or decline a request (POST)
/clubs/<club_id>/bearers                 name an office-bearer for this year (POST)
/clubs/<club_id>/members/remove          remove a member (POST)
/clubs/<club_id>/announce                tell every member something (POST)
/clubs/<club_id>/report                  the yearly activity report (coordinator, admins, IQAC)
"""
import datetime

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, session

from models import db
from utils import login_required, log_action
import services_clubs as sc

clubs_bp = Blueprint('clubs', __name__)

REPORT_ROLES = ('IQACCoordinator', 'DepartmentAdmin')   # the IQAC menu's roles (services_menu.IQAC_ROLES)


def _club(club_id):
    club = sc.get_club(db, club_id)
    if not club:
        abort(404)
    return club


def _lead_only(club_id):
    club = _club(club_id)
    if not session.get('user_id') or not sc.is_lead(db, club_id, session):
        abort(403)
    return club


@clubs_bp.route('/clubs')
def club_list():
    return render_template('clubs/list.html', clubs=sc.all_clubs(db))


@clubs_bp.route('/clubs/<club_id>')
def club_page(club_id):
    from services_event_types import is_listed
    club = _club(club_id)
    is_admin = session.get('role') in sc.ADMIN_ROLES
    dept = str(session.get('department') or session.get('category') or '')
    today = datetime.date.today().isoformat()
    events = [e for e in sc.events_of(db, club_id) if is_listed(e, viewer_dept=dept, is_admin=is_admin)
              or (str(e.get('status') or '').lower() == 'completed' and str(e.get('visibility') or 'Public') == 'Public')]
    email = session.get('user_id')
    return render_template(
        'clubs/page.html', club=club, bearers=sc.bearers(db, club_id),
        upcoming=[e for e in events if str(e.get('date') or '') >= today],
        past=[e for e in events if str(e.get('date') or '') < today][::-1],
        member=sc.is_member(db, club_id, email) if email else False,
        pending=sc.my_request(db, club_id, email) if email else None,
        lead=bool(email) and sc.is_lead(db, club_id, session))


@clubs_bp.route('/clubs/<club_id>/join', methods=['POST'])
@login_required
def join(club_id):
    _club(club_id)
    try:
        sc.request_join(db, club_id, session.get('user_id'), session.get('name', ''), request.form.get('note', ''))
        log_action(db, 'CLUB_JOIN_REQUESTED', f"{session.get('user_id')} asked to join club {club_id}")
        flash('Request sent. The club coordinator will approve or decline it.', 'success')
    except sc.ClubError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/clubs/{club_id}')


@clubs_bp.route('/clubs/<club_id>/manage')
@login_required
def manage(club_id):
    club = _lead_only(club_id)
    return render_template('clubs/manage.html', club=club, requests=sc.pending_requests(db, club_id),
                           members=sc.members(db, club_id), bearers=sc.bearers(db, club_id),
                           year=sc.academic_year())


@clubs_bp.route('/clubs/<club_id>/requests/<rid>/<action>', methods=['POST'])
@login_required
def decide(club_id, rid, action):
    _lead_only(club_id)
    if action not in ('approve', 'decline'):
        abort(404)
    try:
        status = sc.decide(db, club_id, rid, action == 'approve', by=session.get('user_id', ''))
        log_action(db, 'CLUB_JOIN_DECIDED', f"Join request {rid} for club {club_id} {status} by {session.get('user_id')}")
        flash('Member added.' if status == 'approved' else 'Request declined.', 'success')
    except sc.ClubError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/clubs/{club_id}/manage')


@clubs_bp.route('/clubs/<club_id>/bearers', methods=['POST'])
@login_required
def name_bearer(club_id):
    _lead_only(club_id)
    try:
        sc.set_bearer(db, club_id, request.form.get('email'), request.form.get('title'))
        flash('Office-bearer saved for this academic year.', 'success')
    except sc.ClubError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/clubs/{club_id}/manage')


@clubs_bp.route('/clubs/<club_id>/members/remove', methods=['POST'])
@login_required
def remove(club_id):
    _lead_only(club_id)
    email = str(request.form.get('email') or '').strip().lower()
    sc.remove_member(db, club_id, email)
    log_action(db, 'CLUB_MEMBER_REMOVED', f"{email} removed from club {club_id} by {session.get('user_id')}")
    flash('Member removed.', 'success')
    return redirect(f'/clubs/{club_id}/manage')


@clubs_bp.route('/clubs/<club_id>/announce', methods=['POST'])
@login_required
def announce(club_id):
    club = _lead_only(club_id)
    message = str(request.form.get('message') or '').strip()[:1000]
    if not message:
        flash('Write a message first.', 'warning')
        return redirect(f'/clubs/{club_id}/manage')
    from routes_notifications_v2 import create_notification
    people = sc.members(db, club_id)
    for m in people:
        create_notification(db, user_email=m['email'], notif_type='club_announcement',
                            title=f"{club.get('name', 'Your club')}", message=message, link=f'/clubs/{club_id}')
    log_action(db, 'CLUB_ANNOUNCED', f"Club {club_id} told {len(people)} members (by {session.get('user_id')})")
    flash(f'Sent to {len(people)} members.', 'success')
    return redirect(f'/clubs/{club_id}/manage')


@clubs_bp.route('/clubs/<club_id>/report')
@login_required
def club_report(club_id):
    club = _club(club_id)
    if not (sc.is_lead(db, club_id, session) or session.get('role') in REPORT_ROLES):
        abort(403)
    year = request.args.get('year') or sc.academic_year()
    if not (len(year) == 7 and year[:4].isdigit() and year[4] == '-'):
        year = sc.academic_year()
    data = sc.report(db, club_id, year)
    if request.args.get('format') == 'json':
        return jsonify(data)
    return render_template('clubs/report.html', club=club, report=data)
