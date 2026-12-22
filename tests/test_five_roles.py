"""
tests/test_five_roles.py — UPG-618: an admin gives only the five roles the
portal needs; accounts holding an older role keep working as they were.
"""
import re

import pytest

from tests.test_integration_flow import _login, _unique, _user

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
