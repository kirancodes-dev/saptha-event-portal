"""
tests/test_five_roles.py — UPG-618: an admin gives only the five roles the
portal needs; accounts holding an older role keep working as they were.
"""
import datetime
import re

import pytest
from werkzeug.security import generate_password_hash

from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user

FIVE = {'SuperAdmin', 'ClubSPOC', 'EventCoordinator', 'Judge', 'Student'}
DROPPED = ('IQACCoordinator', 'DepartmentAdmin', 'Volunteer', 'EventOrganizer', 'TenantAdmin')


@pytest.fixture
def portal(real_app):
    flask_app, db = real_app
    made = []

    def person(role):
        email = f"{_unique('five')}@test.edu"
        _user(db, email, role)
        made.append(email)
        return email
    admin = person('SuperAdmin')
    yield {'app': flask_app, 'db': db, 'person': person, 'admin': _login(flask_app, admin, 'SuperAdmin')}
    for ra in list(db.collection('role_assignments').stream()):
        if (ra.to_dict() or {}).get('user_id') in made:
            db.collection('role_assignments').document(ra.id).delete()
    for email in made:
        db.collection('users').document(email).delete()


def _role(p, email):
    doc = p['db'].collection('users').document(email).get()
    role = (doc.to_dict() or {}).get('role') if doc.exists else None
    return getattr(role, 'value', role)


def _offered(html):
    select = re.search(r'<select[^>]*name="role"[^>]*>(.*?)</select>', html, re.S).group(1)
    return re.findall(r'<option value="([^"]*)"', select)


def test_every_role_list_offers_exactly_the_five(portal):
    p = portal
    student = p['person']('Student')
    for page in ('/admin/users', '/admin/org_units', f'/admin/users/{student}'):
        offered = _offered(p['admin'].get(page).get_data(as_text=True))
        assert len(offered) == 5 and set(offered) == FIVE, page


@pytest.mark.parametrize('role', DROPPED)
def test_a_dropped_role_cannot_be_given_anywhere(portal, role):
    p = portal
    new = f"{_unique('new')}@test.edu"
    p['admin'].post('/admin/users/add', data={'name': 'New', 'email': new, 'role': role})
    assert not p['db'].collection('users').document(new).get().exists
    judge = p['person']('Judge')
    p['admin'].post(f'/admin/users/{judge}', data={'name': 'J', 'role': role})
    p['admin'].post('/admin/roles/assign', data={'user_id': judge, 'role': role, 'scope_type': 'university'})
    assert _role(p, judge) == 'Judge'
    assert not list(p['db'].collection('role_assignments').where('user_id', '==', judge).stream())


def test_an_older_name_of_a_kept_role_is_stored_under_its_name_now(portal):
    p = portal
    email = p['person']('Student')
    p['admin'].post('/admin/roles/assign', data={'user_id': email, 'role': 'UnitAdmin', 'scope_type': 'unit',
                                                 'scope_id': 'cse'})
    given = [d.to_dict() for d in p['db'].collection('role_assignments').where('user_id', '==', email).stream()]
    assert [(getattr(g['role'], 'value', g['role']), g['scope_id']) for g in given] == [('ClubSPOC', 'cse')]
    assert _role(p, email) == 'ClubSPOC'


@pytest.mark.parametrize('role,home', [('IQACCoordinator', '/naac/'), ('DepartmentAdmin', '/naac/'),
                                       ('Volunteer', '/coordinator/scanner')])
def test_an_account_with_an_older_role_signs_in_as_before_and_keeps_it(portal, role, home):
    p = portal
    email = p['person'](role)
    client = _login(p['app'], email, role)
    assert client.get('/dashboard', follow_redirects=True).status_code == 200
    assert client.get(home).status_code == 200
    assert client.get('/admin/users').status_code != 200 and client.get('/spoc/dashboard').status_code != 200
    # The admin sees the old role as "keep"; saving other details leaves it alone
    page = p['admin'].get(f'/admin/users/{email}').get_data(as_text=True)
    assert f'{role} (keep)' in page
    p['admin'].post(f'/admin/users/{email}', data={'name': 'Same Person', 'role': ''})
    assert _role(p, email) == role


def test_the_admin_opens_every_page_a_dropped_role_could(portal):
    for page in ('/naac/', '/naac/report', '/coordinator/scanner', '/volunteer', '/approvals'):
        assert portal['admin'].get(page).status_code == 200, page


# ── Signing in with an older role ───────────────────────────────────────────

def _sign_in(p, email, picked, password=PASSWORD):
    client = p['app'].test_client()
    resp = client.post('/login', data={'role': picked, 'email': email, 'password': password},
                       environ_base={'REMOTE_ADDR': f'198.19.0.{abs(hash(email)) % 250 + 1}'})
    with client.session_transaction() as sess:
        return client, resp, sess.get('role')


@pytest.mark.parametrize('role,home', [('IQACCoordinator', '/naac/'), ('DepartmentAdmin', '/naac/'),
                                       ('EventOrganizer', '/spoc/dashboard')])
def test_an_older_role_signs_in_from_the_menu_and_gets_its_own_role_only(portal, role, home):
    from services_permission import PERMISSIONS, can
    p = portal
    email = p['person'](role)
    for picked in ('ClubSPOC', 'Student'):   # the menu doesn't have theirs
        client, resp, given = _sign_in(p, email, picked)
        assert resp.headers['Location'] == home and given == role
        assert client.get(home).status_code == 200
        assert client.get('/admin/users').status_code != 200
    # A wrong password still gets nowhere
    _, resp, given = _sign_in(p, email, 'ClubSPOC', password='not-the-password')
    assert resp.headers['Location'] == '/login' and given is None
    # Somebody else's event stays closed to them
    event = {'id': _unique('ev'), 'title': 'Not theirs', 'created_by': 'someone@else.edu', 'staff': []}
    with p['app'].app_context():
        assert not [x for x in PERMISSIONS if can({'user_id': email, 'role': role}, x, event, db=p['db'])]


def test_an_event_organiser_keeps_the_event_they_were_given_and_no_more(portal):
    from services_permission import PERMISSIONS, ROLE_PERMISSIONS, can
    p = portal
    email = p['person']('EventOrganizer')
    mine, other = {'id': _unique('ev'), 'staff': []}, {'id': _unique('ev'), 'staff': []}
    p['db'].collection('role_assignments').document(_unique('ra')).set({
        'user_id': email, 'role': 'EventOrganizer', 'scope_type': 'event', 'scope_id': mine['id']})
    who = {'user_id': email, 'role': 'EventOrganizer'}
    with p['app'].app_context():
        assert {x for x in PERMISSIONS if can(who, x, mine, db=p['db'])} == ROLE_PERMISSIONS['EventOrganizer']
        assert not [x for x in PERMISSIONS if can(who, x, other, db=p['db'])]
    assert 'score' not in ROLE_PERMISSIONS['EventOrganizer']


def test_one_of_the_five_still_has_to_pick_its_own_role(portal):
    p = portal
    email = p['person']('Student')
    for picked in ('ClubSPOC', 'EventCoordinator', 'Judge', 'Volunteer'):
        _, resp, given = _sign_in(p, email, picked)
        assert resp.headers['Location'] == '/login' and given is None, picked


# ── Who can do what ─────────────────────────────────────────────────────────

def test_the_page_says_who_can_do_what_from_the_portals_own_rules(portal):
    from services_permission import ROLE_MAP, ROLE_PERMISSIONS
    from services_roles import PERMISSION_LABELS
    p = portal
    html = p['admin'].get('/admin/roles').get_data(as_text=True)
    cards = dict(re.findall(r'data-role="(\w+)"(.*?)</section>', html, re.S))
    assert set(cards) == FIVE | {'Volunteer'}
    for role, card in cards.items():
        allowed = ROLE_PERMISSIONS[ROLE_MAP[role.lower()]]
        for key, label in PERMISSION_LABELS:
            shown = f'<li>{label.replace(chr(39), "&#39;")}</li>' in card
            assert shown == (key in allowed), (role, label)
    # Every permission the portal checks has its line
    assert {k for k, _ in PERMISSION_LABELS} == ROLE_PERMISSIONS['UniversityAdmin']
    assert '/admin/roles' in p['admin'].get('/admin/users').get_data(as_text=True)


def test_the_page_lists_accounts_on_an_older_role_so_they_can_be_moved(portal):
    p = portal
    email = p['person']('IQACCoordinator')
    assert email in p['admin'].get('/admin/roles').get_data(as_text=True)
    p['admin'].post(f'/admin/users/{email}', data={'name': 'Moved', 'role': 'ClubSPOC'})
    assert _role(p, email) == 'ClubSPOC'
    assert email not in p['admin'].get('/admin/roles').get_data(as_text=True)


def test_only_a_super_admin_opens_the_page(portal):
    p = portal
    for role in ('ClubSPOC', 'EventCoordinator', 'Judge', 'Student'):
        client = _login(p['app'], p['person'](role), role)
        assert client.get('/admin/roles').status_code != 200, role


# ── A volunteer a SPOC adds ─────────────────────────────────────────────────

def test_a_volunteer_added_by_a_spoc_signs_in_and_scans(portal):
    p = portal
    db = p['db']
    spoc = _login(p['app'], p['person']('ClubSPOC'), 'ClubSPOC')
    event_id = _create_event(spoc, db, _unique('Volunteer day'), datetime.date.today().isoformat(), team=False)
    reg_id = _unique('REG')
    db.collection('registrations').document(reg_id).set({
        'event_id': event_id, 'lead_name': 'Asha Attendee', 'lead_email': f"{_unique('asha')}@test.edu",
        'lead_usn': '1SN21CS001', 'payment_status': 'Free', 'attendance': 'Pending',
        'members': [{'name': 'Asha Attendee', 'usn': '1SN21CS001', 'email': 'asha@test.edu'}]})
    email = f"{_unique('vol')}@test.edu"
    try:
        spoc.post(f'/coordinator/assign_staff/{event_id}', data={'name': 'Val Volunteer', 'email': email,
                                                               'role': 'Volunteer', 'phone': ''})
        assert _role(p, email) == 'Volunteer'
        db.collection('users').document(email).update({   # they open the emailed link and set a password
            'password': generate_password_hash(PASSWORD), 'needs_password_reset': False})
        client, resp, given = _sign_in(p, email, 'Volunteer')
        assert resp.headers['Location'] == '/coordinator/scanner' and given == 'Volunteer'
        assert client.get('/coordinator/scanner').status_code == 200
        resp = client.post('/coordinator/mark_attendance_granular',
                           json={'reg_id': reg_id, 'present_usns': ['1SN21CS001']})
        assert resp.status_code == 200 and resp.get_json()['status'] == 'success'
        assert db.collection('registrations').document(reg_id).get().to_dict()['attendance'] == 'Present'
        assert client.get(f'/coordinator/registrations/{event_id}').status_code != 200
    finally:
        db.collection('users').document(email).delete()
        db.collection('registrations').document(reg_id).delete()
        db.collection('events').document(event_id).delete()
