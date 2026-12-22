"""
UPG-518: the low QA bugs from saptha-event/qa/bugs.md, one test each.

Run: python -m pytest -o addopts="" -q tests/test_qa_low_bugs.py
"""
import datetime
import io

import pytest

import services_sport_rules as sr
from tests.test_e2e_admin import _admin, _setup_event
from tests.test_integration_flow import _unique, _user
from tests.test_teams import _emails, _reg, _register, _student, _team_regs, team_event  # noqa: F401,F811


# ── Q-36 / Q-37: scoring ────────────────────────────────────────────────────

def test_a_one_set_volleyball_match_is_played_to_25_not_15():
    rules = sr.rules_for('volleyball', {'best_of': 1})
    assert sr.target(rules, 0) == 25
    assert sr.set_winner(rules, 0, 15, 10) is None
    assert sr.set_winner(rules, 0, 25, 20) == 'home'
    # best of 3 keeps its 15-point decider
    three = sr.rules_for('volleyball', {'best_of': 3})
    assert sr.target(three, 2) == 15 and sr.target(three, 0) == 25


def test_undo_never_leaves_an_impossible_finished_set():
    rules = sr.rules_for('volleyball', {'best_of': 3})
    finished = [{'home': 25, 'away': 23}]
    with pytest.raises(sr.RulesError):
        sr.undo_point(rules, finished, 'away')            # would leave 25-22, still "won"
    assert sr.undo_point(rules, finished, 'home') == [{'home': 24, 'away': 23}]
    with pytest.raises(sr.RulesError):
        sr.undo_point(rules, [{'home': 25, 'away': 24}], 'away')   # 25-23 would be a won set
    assert sr.undo_point(rules, [{'home': 25, 'away': 24}], 'home') == [{'home': 24, 'away': 24}]
    assert sr.undo_point(rules, [{'home': 10, 'away': 4}], 'away') == [{'home': 10, 'away': 3}]


# ── Q-38: exports reach the audit log ───────────────────────────────────────

def test_a_csv_export_is_written_to_the_audit_log(real_app):
    flask_app, db = real_app
    admin, admin_c = _admin(flask_app, db)
    resp = admin_c.get('/admin/analytics/export/revenue')
    assert resp.status_code == 200
    logged = [d.to_dict() for d in db.collection('audit_log').where('action', '==', 'ANALYTICS_EXPORT').stream()]
    assert any(admin in (e.get('details') or '') for e in logged)


# ── Q-42: room capacity ─────────────────────────────────────────────────────

def test_room_capacity_must_be_a_positive_number(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    campus = _unique('campus').lower()
    admin_c.post('/admin/venues/campus/create', data={'name': campus})
    block = _unique('Block')
    admin_c.post('/admin/venues/building/create', data={'campus_id': campus, 'name': block})
    building = 'bldg_' + block.lower().replace(' ', '-')
    bad = _unique('Minus Hall')
    page = admin_c.post('/admin/venues/room/create', data={'building_id': building, 'name': bad, 'capacity': '-5'},
                        follow_redirects=True).get_data(as_text=True)
    assert 'whole number from 1' in page
    assert not [r for r in db.collection('rooms').stream() if (r.to_dict() or {}).get('name') == bad]
    good = _unique('Good Hall')
    admin_c.post('/admin/venues/room/create', data={'building_id': building, 'name': good, 'capacity': '40'})
    room_id = [r.id for r in db.collection('rooms').stream() if (r.to_dict() or {}).get('name') == good][0]
    admin_c.post(f'/admin/venues/room/{room_id}/edit', data={'capacity': '0'})
    assert db.collection('rooms').document(room_id).get().to_dict()['capacity'] == 40


# ── Q-43: no JWT in the address ─────────────────────────────────────────────

def test_the_api_takes_its_token_from_the_header_only(real_app):
    flask_app, db = real_app
    email = f"{_unique('tok')}@test.edu"
    _user(db, email, 'Student')
    from auth_jwt import create_access_token
    with flask_app.app_context():
        token = create_access_token(email, 'Student')
    client = flask_app.test_client()
    assert client.get('/api/v1/users/me', headers={'Authorization': f'Bearer {token}'}).status_code == 200
    assert client.get(f'/api/v1/users/me?token={token}').status_code == 401


# ── Q-44: totals leave out cancelled registrations ──────────────────────────

def test_profile_and_dashboard_totals_leave_out_cancelled_registrations(real_app):
    flask_app, db = real_app
    _, _, _, stu_c, _, reg_id = _setup_event(flask_app, db)
    assert '0/1' in stu_c.get('/participant/dashboard').get_data(as_text=True)
    db.collection('registrations').document(reg_id).update({'status': 'cancelled'})
    assert '0/0' in stu_c.get('/participant/dashboard').get_data(as_text=True)


# ── Q-46: the public live board ─────────────────────────────────────────────

def test_the_public_live_board_shows_scores_only(real_app):
    flask_app, db = real_app
    spoc, spoc_c, _, _, event_id, reg_id = _setup_event(flask_app, db)
    db.collection('registrations').document(reg_id).update({'attendance': 'Present'})
    public = flask_app.test_client()
    data = public.get(f'/live/data/{event_id}').get_json()
    assert data['board'] == [] and data['total'] == 1                 # nobody scored: no names
    staff = spoc_c.get(f'/live/data/{event_id}').get_json()
    assert [r['reg_id'] for r in staff['board']] == [reg_id]          # the organiser sees the team
    db.collection('registrations').document(reg_id).update(
        {'scores': {'j@test.edu': {'total': 7}}, 'judge_scores': {'j@test.edu': 7}})
    board = public.get(f'/live/data/{event_id}').get_json()['board']
    for row in board:
        assert row['reg_id'] != reg_id and 'members' not in row and 'attended' not in row
    # a draft event isn't on the public board at all
    db.collection('events').document(event_id).update({'status': 'draft'})
    assert public.get(f'/live/data/{event_id}').status_code == 404
    assert public.get(f'/live/{event_id}').status_code == 404
    assert spoc_c.get(f'/live/data/{event_id}').status_code == 200


# ── Q-39: role assignments ──────────────────────────────────────────────────

def test_a_role_must_be_a_real_one_and_revoking_gives_the_old_role_back(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    user = f"{_unique('ra')}@test.edu"
    _user(db, user, 'Student')
    admin_c.post('/admin/roles/assign', data={'user_id': user, 'role': 'Overlord', 'scope_type': 'university'})
    assert db.collection('users').document(user).get().to_dict()['role'] == 'Student'
    assert not list(db.collection('role_assignments').where('user_id', '==', user).stream())
    admin_c.post('/admin/roles/assign', data={'user_id': user, 'role': 'Judge', 'scope_type': 'university'})
    assert db.collection('users').document(user).get().to_dict()['role'] == 'Judge'
    [ra] = list(db.collection('role_assignments').where('user_id', '==', user).stream())
    admin_c.post(f'/admin/roles/revoke/{ra.id}')
    assert db.collection('users').document(user).get().to_dict()['role'] == 'Student'


# ── Q-41: the roster leaves staff alone ─────────────────────────────────────

def test_a_student_roster_does_not_rename_staff(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    staff = f"{_unique('staff')}@test.edu"
    _user(db, staff, 'ClubSPOC')
    db.collection('users').document(staff).update({'name': 'Dr. Real Name', 'usn': ''})
    body = f'email,name,usn,department\n{staff},Wrong Name,1SN22CS999,CSE\n'
    page = admin_c.post('/admin/users/import_csv', data={'file': (io.BytesIO(body.encode()), 'roster.csv')},
                        content_type='multipart/form-data', follow_redirects=True).get_data(as_text=True)
    user = db.collection('users').document(staff).get().to_dict()
    assert user['name'] == 'Dr. Real Name' and not user.get('usn') and user['role'] == 'ClubSPOC'
    assert 'staff account' in page


# ── Q-35: leaving a team after registration closes ──────────────────────────

def test_a_member_cannot_leave_after_registration_closes_and_the_lead_hears_when_they_do(team_event, monkeypatch):  # noqa: F811
    d = team_event
    sent = []
    import utils_email
    monkeypatch.setattr(utils_email, 'send_email_notification',
                        lambda to, subject, message, event_name='': sent.append((to, subject, message)) or True)
    lead, lead_client = _student(d, 'lead')
    _register(d, lead_client, lead, [('Mo Mate', f"{_unique('mate')}@test.edu", '1SN22CS101')])
    [(reg_id, reg)] = _team_regs(d)
    member, member_client = _student(d, 'member')
    member_client.post('/teams/join', data={'join_code': reg['team_code']})
    assert member in _emails(_reg(d, reg_id))

    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    d['db'].collection('events').document(d['event_id']).update({'reg_deadline': yesterday, 'deadline': yesterday,
                                                                 'status': 'registration_closed'})
    member_client.post(f'/teams/{reg_id}/leave')
    assert member in _emails(_reg(d, reg_id))

    week_ahead = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
    d['db'].collection('events').document(d['event_id']).update({'reg_deadline': week_ahead, 'deadline': week_ahead,
                                                                 'status': 'registration_open'})
    sent.clear()
    member_client.post(f'/teams/{reg_id}/leave')
    assert member not in _emails(_reg(d, reg_id))
    assert [t for t, _, _ in sent if t == lead] == [lead]
