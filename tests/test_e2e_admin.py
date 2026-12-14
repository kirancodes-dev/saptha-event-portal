"""
QA (admin agent): Super Admin flows, permission boundaries and the /api/v1 REST API,
on the real SQL adapter (the repo's `real_app` fixture).

Run: python -m pytest -o addopts="" -q tests/test_e2e_admin.py

Passing tests cover what works today. Each confirmed bug has a test that asserts the
CORRECT behaviour, marked xfail(strict=True) so it turns red the day the bug is fixed.
"""
import datetime

import pytest

from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user


# ── helpers ─────────────────────────────────────────────────────────────────

def _future(days=20):
    return (datetime.date.today() + datetime.timedelta(days=days)).isoformat()


def _setup_event(flask_app, db, fee=0):
    """A SPOC, an event they own (status active) and one registered student."""
    spoc = f"{_unique('spoc')}@test.edu"
    student = f"{_unique('stu')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    _user(db, student, 'Student')
    spoc_c = _login(flask_app, spoc, 'ClubSPOC')
    event_id = _create_event(spoc_c, db, _unique('QA Admin Event'), _future(), fee=fee, team=False)
    stu_c = _login(flask_app, student, 'Student')
    resp = stu_c.post(f'/forms/submit/{event_id}', data={
        'privacy_consent': 'yes', 'full_name': 'Stu Dent', 'email': student,
        'phone': '9876543210', 'usn': '1SN24CS100'})
    assert resp.status_code == 302
    regs = list(db.collection('registrations').where('event_id', '==', event_id).stream())
    assert len(regs) == 1
    return spoc, spoc_c, student, stu_c, event_id, regs[0].id


def _admin(flask_app, db):
    admin = f"{_unique('admin')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    return admin, _login(flask_app, admin, 'SuperAdmin')


def _api_token(client, email, role):
    resp = client.post('/api/v1/auth/login', json={'email': email, 'password': PASSWORD, 'role': role})
    return resp


def _bearer(tokens):
    return {'Authorization': 'Bearer ' + tokens['access_token']}


def _unit_event(spoc_c, db, title, unit):
    """An event in an org unit, so publishing it needs approval."""
    resp = spoc_c.post('/spoc/create_event', data={
        'title': title, 'category': 'Technical', 'description': 'd', 'rules': 'r',
        'date': _future(), 'time': '10:00', 'reg_deadline': _future(), 'venue': 'Hall A',
        'participation_type': 'Individual', 'team_min': '1', 'team_max': '1',
        'max_participants': '50', 'reg_fee': '0', 'visibility': 'public'})
    assert resp.status_code == 302
    ev = [d for d in db.collection('events').where('title', '==', title).stream()][0]
    db.collection('events').document(ev.id).update({'org_unit_id': unit})
    return ev.id


# ── flows that pass today ───────────────────────────────────────────────────

def test_admin_dashboard_counts_registrations_from_the_database(real_app):
    flask_app, db = real_app
    _, _, _, _, event_id, _ = _setup_event(flask_app, db)
    _, admin_c = _admin(flask_app, db)
    total = sum(1 for _ in db.collection('registrations').stream())
    body = admin_c.get('/admin/dashboard').get_data(as_text=True)
    assert f'{total:,}' in body or str(total) in body
    for page in ('/admin/analytics', '/admin/users', '/admin/events', '/admin/registrations',
                 '/admin/payments', '/admin/audit_log', '/admin/send_email', '/admin/venues',
                 '/admin/system', '/admin/org_units', '/naac/report', '/admin/analytics/export/events',
                 '/admin/analytics/export/payments', '/admin/export/activity_points'):
        assert admin_c.get(page).status_code == 200, page


def test_admin_approves_and_returns_unit_events(real_app):
    flask_app, db = real_app
    admin, admin_c = _admin(flask_app, db)
    unit = _unique('unit').lower()
    db.collection('org_units').document(unit).set({'id': unit, 'organization_id': 'default',
                                                  'parent_id': 'central', 'type': 'department',
                                                  'name': unit, 'slug': unit})
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    spoc_c = _login(flask_app, spoc, 'ClubSPOC')
    approve_id = _unit_event(spoc_c, db, _unique('Unit Event A'), unit)
    reject_id = _unit_event(spoc_c, db, _unique('Unit Event B'), unit)
    for eid in (approve_id, reject_id):
        spoc_c.post(f'/spoc/event/{eid}/publish')
        assert db.collection('events').document(eid).get().to_dict()['status'] == 'pending_approval'
    # A SPOC can't approve through the admin route
    spoc_c.post(f'/admin/events/approve/{approve_id}')
    assert db.collection('events').document(approve_id).get().to_dict()['status'] == 'pending_approval'
    # The admin sees both waiting and approves one, sends the other back to draft
    listing = admin_c.get('/admin/events?status=pending_approval').get_data(as_text=True)
    assert 'Unit Event A' in listing and 'Unit Event B' in listing
    assert admin_c.post(f'/admin/events/approve/{approve_id}').status_code == 302
    assert db.collection('events').document(approve_id).get().to_dict()['status'] == 'published'
    admin_c.post(f'/admin/events/{reject_id}/status', data={'target_state': 'draft'})
    assert db.collection('events').document(reject_id).get().to_dict()['status'] == 'draft'
    # The SPOC then opens registration on the approved one
    spoc_c.post(f'/spoc/event/{approve_id}/publish')
    assert db.collection('events').document(approve_id).get().to_dict()['status'] == 'registration_open'


def test_admin_creates_staff_and_deactivation_blocks_login_and_open_sessions(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    for role in ('ClubSPOC', 'EventCoordinator', 'Judge'):
        email = f"{_unique(role.lower())}@test.edu"
        resp = admin_c.post('/admin/users/add', data={'name': f'QA {role}', 'email': email, 'role': role,
                                                      'category': 'Technical'})
        assert resp.status_code == 302
        u = db.collection('users').document(email).get().to_dict()
        assert u['role'] == role and u['needs_password_reset'] is True
    # An unknown role is refused
    admin_c.post('/admin/users/add', data={'name': 'x', 'email': 'overlord@test.edu', 'role': 'Overlord'})
    assert not db.collection('users').document('overlord@test.edu').get().exists

    coord = f"{_unique('coord')}@test.edu"
    _user(db, coord, 'EventCoordinator')
    open_session = _login(flask_app, coord, 'EventCoordinator')
    assert open_session.get('/coordinator/dashboard').status_code == 200
    admin_c.post(f'/admin/users/{coord}', data={'action': 'deactivate'})
    assert db.collection('users').document(coord).get().to_dict()['is_active'] is False
    # The open session ends, and a new login is refused
    assert open_session.get('/coordinator/dashboard').status_code == 302
    again = flask_app.test_client()
    resp = again.post('/login', data={'role': 'EventCoordinator', 'email': coord, 'password': PASSWORD})
    assert resp.headers['Location'].endswith('/login')
    # Reactivate: logs in again
    admin_c.post(f'/admin/users/{coord}', data={'action': 'activate'})
    _login(flask_app, coord, 'EventCoordinator')


def test_no_other_role_reaches_admin_pages_or_admin_actions(real_app):
    flask_app, db = real_app
    spoc, spoc_c, student, stu_c, event_id, reg_id = _setup_event(flask_app, db)
    coord, judge, vol = (f"{_unique(p)}@test.edu" for p in ('coord', 'judge', 'vol'))
    _user(db, coord, 'EventCoordinator')
    _user(db, judge, 'Judge')
    _user(db, vol, 'Volunteer')
    clients = [stu_c, spoc_c, _login(flask_app, coord, 'EventCoordinator'),
               _login(flask_app, judge, 'Judge'), _login(flask_app, vol, 'Volunteer')]
    pages = ['/admin/dashboard', '/admin/users', '/admin/events', '/admin/registrations', '/admin/payments',
             '/admin/audit_log', '/admin/send_email', '/admin/venues', '/admin/system', '/admin/report',
             '/admin/analytics', '/admin/analytics/export/registrations', '/admin/org_units', '/reach/settings']
    for c in clients:
        for p in pages:
            assert c.get(p).status_code in (302, 403), p
        c.post('/admin/users/add', data={'name': 'e', 'email': 'evil@test.edu', 'role': 'SuperAdmin'})
        c.post(f'/admin/users/{student}', data={'action': 'save', 'role': 'SuperAdmin', 'name': 'x'})
        c.post(f'/admin/registrations/{reg_id}/cancel', data={'reason': 'x'})
        c.post(f'/admin/events/{event_id}/status', data={'target_state': 'cancelled'})
    assert not db.collection('users').document('evil@test.edu').get().exists
    assert db.collection('users').document(student).get().to_dict()['role'] == 'Student'
    assert db.collection('registrations').document(reg_id).get().to_dict()['status'] != 'cancelled'
    assert db.collection('events').document(event_id).get().to_dict()['status'] != 'cancelled'


def test_admin_cancels_a_registration_and_sets_attendance(real_app):
    flask_app, db = real_app
    _, _, student, _, event_id, reg_id = _setup_event(flask_app, db)
    _, admin_c = _admin(flask_app, db)
    admin_c.post(f'/admin/registrations/{reg_id}/cancel', data={'reason': ''})
    assert db.collection('registrations').document(reg_id).get().to_dict()['status'] != 'cancelled'
    admin_c.post(f'/admin/registrations/{reg_id}/attendance', data={'attendance': 'bogus'})
    assert db.collection('registrations').document(reg_id).get().to_dict().get('attendance') != 'bogus'
    admin_c.post(f'/admin/registrations/{reg_id}/attendance', data={'attendance': 'present'})
    assert db.collection('registrations').document(reg_id).get().to_dict()['attendance'] == 'Present'
    admin_c.post(f'/admin/registrations/{reg_id}/cancel', data={'reason': 'Duplicate'})
    reg = db.collection('registrations').document(reg_id).get().to_dict()
    assert reg['status'] == 'cancelled' and reg['cancel_reason'] == 'Duplicate'


def test_admin_post_forms_need_a_csrf_token(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    flask_app.config['WTF_CSRF_ENABLED'] = True
    try:
        resp = admin_c.post('/admin/users/add', data={'name': 'c', 'email': 'csrf@test.edu', 'role': 'Student'})
        assert resp.status_code in (302, 400)
        assert not db.collection('users').document('csrf@test.edu').get().exists
    finally:
        flask_app.config['WTF_CSRF_ENABLED'] = False


def test_api_student_sees_only_own_registrations_and_no_admin_endpoints(real_app):
    flask_app, db = real_app
    _, _, student, _, event_id, _ = _setup_event(flask_app, db)
    c = flask_app.test_client()
    tokens = _api_token(c, student, 'Student').get_json()['data']['tokens']
    mine = c.get('/api/v1/registrations', headers=_bearer(tokens)).get_json()['data']
    assert mine and {r.get('lead_email') for r in mine} == {student}
    me = c.get('/api/v1/users/me', headers=_bearer(tokens))
    assert me.status_code == 200 and 'pbkdf2' not in me.get_data(as_text=True)
    for p in ('/api/v1/orgs', '/api/v1/control-plane/overview', '/api/v1/security/incidents',
              f'/api/v1/events/{event_id}/payout-summary', f'/api/v1/events/{event_id}/ticket-manifest'):
        assert c.get(p, headers=_bearer(tokens)).status_code == 403, p
    assert c.post('/api/v1/auth/logout', headers=_bearer(tokens)).status_code == 200
    assert c.get('/api/v1/users/me', headers=_bearer(tokens)).status_code == 401


# ── confirmed bugs: these assert the correct behaviour ──────────────────────

@pytest.mark.xfail(strict=True, reason="BUG Q-14: a demoted SPOC keeps SPOC powers in an open session")
def test_role_change_takes_effect_on_open_sessions(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    spoc_c = _login(flask_app, spoc, 'ClubSPOC')
    admin_c.post(f'/admin/users/{spoc}', data={'action': 'save', 'name': 'x', 'role': 'Student'})
    assert spoc_c.get('/spoc/create_event').status_code != 200


@pytest.mark.xfail(strict=True, reason="BUG Q-14: a deleted account's open session keeps working")
def test_deleting_an_account_ends_its_open_session(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    coord = f"{_unique('coord')}@test.edu"
    _user(db, coord, 'EventCoordinator')
    open_session = _login(flask_app, coord, 'EventCoordinator')
    admin_c.post(f'/admin/delete_user/{coord}')
    assert not db.collection('users').document(coord).get().exists
    assert open_session.get('/coordinator/dashboard').status_code != 200


@pytest.mark.xfail(strict=True, reason="BUG Q-13: API login gives a JWT to a deactivated account")
def test_api_refuses_deactivated_accounts(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    judge = f"{_unique('judge')}@test.edu"
    _user(db, judge, 'Judge')
    admin_c.post(f'/admin/users/{judge}', data={'action': 'deactivate'})
    assert _api_token(flask_app.test_client(), judge, 'Judge').status_code in (401, 403)


@pytest.mark.xfail(strict=True, reason="BUG Q-26: API refresh token still works after logout")
def test_api_logout_also_ends_the_refresh_token(real_app):
    flask_app, db = real_app
    student = f"{_unique('stu')}@test.edu"
    _user(db, student, 'Student')
    c = flask_app.test_client()
    tokens = _api_token(c, student, 'Student').get_json()['data']['tokens']
    c.post('/api/v1/auth/logout', headers=_bearer(tokens))
    assert c.post('/api/v1/auth/refresh', json={'refresh_token': tokens['refresh_token']}).status_code == 401


@pytest.mark.xfail(strict=True, reason="BUG Q-02: any EventCoordinator downloads any event's ticket manifest via API")
def test_api_ticket_manifest_only_for_the_events_staff(real_app):
    flask_app, db = real_app
    _, _, _, _, event_id, _ = _setup_event(flask_app, db)
    coord = f"{_unique('coord')}@test.edu"
    _user(db, coord, 'EventCoordinator')   # not on this event's staff
    c = flask_app.test_client()
    tokens = _api_token(c, coord, 'EventCoordinator').get_json()['data']['tokens']
    assert c.get(f'/api/v1/events/{event_id}/ticket-manifest', headers=_bearer(tokens)).status_code == 403


@pytest.mark.xfail(strict=True, reason="BUG Q-03: any Judge scores any registration via POST /api/v1/events/<id>/scores")
def test_api_scores_only_from_the_events_judges(real_app):
    flask_app, db = real_app
    _, _, _, _, event_id, reg_id = _setup_event(flask_app, db)
    judge = f"{_unique('judge')}@test.edu"
    _user(db, judge, 'Judge')   # not appointed to this event
    c = flask_app.test_client()
    tokens = _api_token(c, judge, 'Judge').get_json()['data']['tokens']
    resp = c.post(f'/api/v1/events/{event_id}/scores', headers=_bearer(tokens),
                  json={'registration_id': reg_id, 'raw_scores': {'Innovation': 10}})
    assert resp.status_code == 403


@pytest.mark.xfail(strict=True, reason="BUG Q-01: any Volunteer/Judge cancels any registration via the API workflow")
def test_api_volunteer_cannot_cancel_other_registrations(real_app):
    flask_app, db = real_app
    _, _, _, _, _, reg_id = _setup_event(flask_app, db)
    vol = f"{_unique('vol')}@test.edu"
    _user(db, vol, 'Volunteer')
    c = flask_app.test_client()
    tokens = _api_token(c, vol, 'Volunteer').get_json()['data']['tokens']
    c.post(f'/api/v1/registrations/{reg_id}/workflow-transition', headers=_bearer(tokens),
           json={'target_state': 'cancelled', 'reason': 'qa'})
    assert db.collection('registrations').document(reg_id).get().to_dict()['status'] != 'cancelled'


@pytest.mark.xfail(strict=True, reason="BUG Q-25: anonymous GET /api/v1/events/<draft id> shows draft events")
def test_api_hides_draft_events_from_the_public(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    spoc_c = _login(flask_app, spoc, 'ClubSPOC')
    event_id = _create_event(spoc_c, db, _unique('Secret Draft'), _future(), team=False)
    db.collection('events').document(event_id).update({'status': 'draft'})
    assert flask_app.test_client().get(f'/api/v1/events/{event_id}').status_code == 404


@pytest.mark.xfail(strict=True, reason="BUG Q-04: an API score breakdown crashes results/exports (ZeroDivisionError, services_leaderboard.py:60)")
def test_api_score_does_not_break_results_and_exports(real_app):
    flask_app, db = real_app
    spoc, spoc_c, _, _, event_id, reg_id = _setup_event(flask_app, db)
    judge = f"{_unique('judge')}@test.edu"
    _user(db, judge, 'Judge')
    spoc_c.post(f'/spoc/add_judge/{event_id}', data={'judge_name': 'J', 'judge_email': judge, 'expertise': 'x'})
    # A rubric event, as the cultural templates create (weighted criteria)
    db.collection('events').document(event_id).update({'evaluation_config': {
        'type': 'rubric', 'scoring_scale': 10, 'criteria': [
            {'key': 'technique', 'name': 'Technique', 'max_score': 10, 'weight': 60},
            {'key': 'originality', 'name': 'Originality', 'max_score': 10, 'weight': 40}]}})
    c = flask_app.test_client()
    tokens = _api_token(c, judge, 'Judge').get_json()['data']['tokens']
    assert c.post(f'/api/v1/events/{event_id}/scores', headers=_bearer(tokens),
                  json={'registration_id': reg_id, 'raw_scores': {'Innovation': 8}}).status_code == 201
    _, admin_c = _admin(flask_app, db)
    assert spoc_c.get(f'/spoc/results/{event_id}').status_code == 200
    assert admin_c.get('/admin/analytics/export/registrations').status_code == 200


@pytest.mark.xfail(strict=True, reason="BUG Q-15: a SPOC creates coupons on another SPOC's event")
def test_spoc_cannot_create_coupons_for_another_spocs_event(real_app):
    flask_app, db = real_app
    _, _, _, _, event_id, _ = _setup_event(flask_app, db)
    db.collection('events').document(event_id).update({'entry_fee': 200, 'fees': {'regular': 200}})
    other = f"{_unique('spoc')}@test.edu"
    _user(db, other, 'ClubSPOC')
    other_c = _login(flask_app, other, 'ClubSPOC')
    resp = other_c.post('/coupons/create', json={'event_id': event_id, 'code': _unique('FREE').upper()[:12],
                                                 'discount_type': 'percentage', 'discount_value': 100})
    assert resp.status_code == 403


@pytest.mark.xfail(strict=True, reason="BUG Q-18: /admin/report totals come from the stale registration_count counter")
def test_a4_report_counts_real_registrations(real_app):
    flask_app, db = real_app
    _, _, _, _, event_id, _ = _setup_event(flask_app, db)
    db.collection('events').document(event_id).update({'registration_count': 0})   # stale counter
    _, admin_c = _admin(flask_app, db)
    import re
    report = admin_c.get('/admin/report').get_data(as_text=True)
    real = sum(1 for _ in db.collection('registrations').stream())
    shown = re.search(r'class="sum-val">\s*(\d+)\s*</div>\s*<div[^>]*>\s*Total Registrations', report)
    assert shown, 'Total Registrations figure not found'
    assert int(shown.group(1)) == real


@pytest.mark.xfail(strict=True, reason="BUG Q-19: creating a room with an existing room's name overwrites it")
def test_new_room_with_same_name_does_not_overwrite_existing_room(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    campus = _unique('campus').lower()
    admin_c.post('/admin/venues/campus/create', data={'name': campus})
    blocks = [_unique('Block A'), _unique('Block B')]
    for b in blocks:
        admin_c.post('/admin/venues/building/create', data={'campus_id': campus, 'name': b})
    ids = ['bldg_' + b.lower().replace(' ', '-') for b in blocks]
    assert all(db.collection('buildings').document(i).get().exists for i in ids)
    name = _unique('Lab')
    admin_c.post('/admin/venues/room/create', data={'building_id': ids[0], 'name': name, 'capacity': '60'})
    assert any((r.to_dict() or {}).get('name') == name for r in db.collection('rooms').stream())
    admin_c.post('/admin/venues/room/create', data={'building_id': ids[1], 'name': name, 'capacity': '20'})
    rooms = [r.to_dict() for r in db.collection('rooms').stream() if (r.to_dict() or {}).get('name') == name]
    assert len(rooms) == 2


@pytest.mark.xfail(strict=True, reason="BUG Q-16: a unit-scoped role assignment locks a SPOC out of their own central events")
def test_unit_role_assignment_keeps_spoc_access_to_own_events(real_app):
    flask_app, db = real_app
    spoc, spoc_c, _, _, event_id, _ = _setup_event(flask_app, db)
    assert spoc_c.get(f'/spoc/edit_event/{event_id}').status_code == 200
    _, admin_c = _admin(flask_app, db)
    unit = _unique('unit').lower()
    db.collection('org_units').document(unit).set({'id': unit, 'organization_id': 'default', 'parent_id': 'central',
                                                  'type': 'department', 'name': unit, 'slug': unit})
    admin_c.post('/admin/roles/assign', data={'user_id': spoc, 'role': 'ClubSPOC', 'scope_type': 'unit',
                                              'scope_id': unit})
    assert spoc_c.get(f'/spoc/edit_event/{event_id}').status_code == 200


@pytest.mark.xfail(strict=True, reason="BUG Q-17: /reach/settings 500s ('bool' object is not callable)")
def test_reach_settings_page_renders(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    assert admin_c.get('/reach/settings').status_code == 200
