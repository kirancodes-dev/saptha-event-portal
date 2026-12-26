"""
tests/test_staff_other_roles.py — UPG-632: a SPOC, coordinator, judge or
volunteer account named in another role at someone else's event does that work
there, beside their own pages, and gets nothing at any other event.
"""
import pytest

from services_menu import menu_for
from services_permission import can
from tests.test_integration_flow import PASSWORD, _login, _unique
from tests.test_student_staff import _account, _look, _title, campus  # noqa: F401  (campus is a fixture)

HOME = {'ClubSPOC': '/spoc/dashboard', 'EventCoordinator': '/coordinator/dashboard', 'Judge': '/judge/dashboard',
        'Volunteer': '/coordinator/scanner'}
ALL = ('check_in', 'score', 'manage_registrations', 'export_data', 'view_analytics', 'edit_event',
       'publish_results', 'issue_certificates', 'approve_event')
# account's own role, the role they are given at the event
PAIRS = [('ClubSPOC', 'Judge'), ('ClubSPOC', 'EventCoordinator'), ('EventCoordinator', 'Judge'),
         ('Judge', 'EventCoordinator'), ('Judge', 'Volunteer'), ('Volunteer', 'Judge')]


def _name(c, email, role):
    """As the SPOC does it, with the button for that role. "Add judge" takes no
    volunteer account (QA Q-21); the staff form does."""
    client, event_id = c['owner'], c['mine']
    if role == 'Judge' and _account(c, email)[0] != 'Volunteer':
        return client.post(f'/spoc/add_judge/{event_id}', data={'judge_name': 'Sam', 'judge_email': email})
    return client.post(f'/coordinator/assign_staff/{event_id}', data={'name': 'Sam', 'email': email, 'role': role})


def _does_the_work(c, client, role):
    reg_id = c['reg'](c['mine'], f"{_unique('guest')}@test.edu", 'Ravi Guest',
                      attendance='Present' if role == 'Judge' else 'Pending')
    if role == 'Judge':
        assert _title(c, c['mine']) in client.get('/judge/dashboard').get_data(as_text=True)
        assert client.get(f"/judge/event/{c['mine']}").status_code == 200
        client.post(f'/judge/submit_score/{reg_id}', data={'score_overall_score': '70'})
        assert c['db'].collection('registrations').document(reg_id).get().to_dict().get('scores')
        return
    assert _title(c, c['mine']) in client.get('/coordinator/scanner').get_data(as_text=True)
    done = client.post('/coordinator/mark_attendance_granular', json={'reg_id': reg_id, 'present_usns': ['1SN22CS007']})
    assert done.status_code == 200 and done.get_json()['status'] == 'success'
    if role == 'EventCoordinator':
        assert client.get(f"/coordinator/registrations/{c['mine']}").status_code == 200


# ── 1. They do the work, beside their own ───────────────────────────────────

@pytest.mark.parametrize('own, given', PAIRS)
def test_they_do_that_work_without_signing_in_again(campus, own, given):  # noqa: F811
    c = campus
    email = c['person'](own)
    client = _login(c['app'], email, own)
    assert client.get(HOME[own]).status_code == 200
    _name(c, email, given)
    assert _account(c, email) == (own, [given])
    _does_the_work(c, client, given)
    page = client.get(HOME[own])
    assert page.status_code == 200 and 'Events you help run' in page.get_data(as_text=True)


def test_a_coordinator_of_the_event_can_be_its_judge_too(campus):  # noqa: F811
    c = campus
    email = c['person']('EventCoordinator')
    _name(c, email, 'EventCoordinator')
    _name(c, email, 'Judge')
    _name(c, email, 'Judge')   # twice is once
    staff = c['db'].collection('events').document(c['mine']).get().to_dict()['staff']
    assert sorted(s['role'] for s in staff if s['email'] == email) == ['EventCoordinator', 'Judge']
    client = _login(c['app'], email, 'EventCoordinator')
    _does_the_work(c, client, 'EventCoordinator')
    _does_the_work(c, client, 'Judge')


def test_the_menu_adds_only_what_they_dont_have():
    def helping(role, staff_roles):
        return [i['href'] for s in menu_for(role, True, staff_roles) if s['title'] == 'Events you help run' for i in s['items']]
    assert helping('ClubSPOC', ['Judge']) == ['/judge/dashboard']
    assert '/judge/dashboard' not in helping('Judge', ['EventCoordinator'])
    assert '/coordinator/dashboard' in helping('Judge', ['EventCoordinator'])
    assert helping('EventCoordinator', ['Volunteer']) == []   # the scanner is in their menu already
    assert menu_for('SuperAdmin', True, []) == menu_for('SuperAdmin', True)


# ── 2. Nowhere else, and only that role ─────────────────────────────────────

@pytest.mark.parametrize('own, given', [('ClubSPOC', 'Judge'), ('ClubSPOC', 'EventCoordinator'),
                                        ('EventCoordinator', 'Judge'), ('Judge', 'EventCoordinator')])
def test_no_page_of_another_event_opens(campus, own, given):  # noqa: F811
    """Every address that takes an event: nothing more than the same account gets without the extra role."""
    c = campus
    email, other = c['person'](own), c['person'](own)
    _name(c, email, given)
    helper, plain = _login(c['app'], email, own), _login(c['app'], other, own)
    secret, tried, opened = _title(c, c['theirs']), 0, []
    for rule in c['app'].url_map.iter_rules():
        if 'GET' not in rule.methods or rule.arguments != {'event_id'}:
            continue
        path = rule.rule.replace('<event_id>', c['theirs']).replace('<string:event_id>', c['theirs'])
        (got, words), (normal, normal_words) = _look(helper, path), _look(plain, path)
        tried += 1
        if got == 200 and normal != 200 or secret in words and secret not in normal_words:
            opened.append((path, normal, got))
    assert tried > 60 and not opened


@pytest.mark.parametrize('own, given', PAIRS)
def test_only_that_roles_rights(campus, own, given):  # noqa: F811
    c = campus
    who = {'user_id': 'sam@test.edu', 'role': own, 'staff_roles': [given]}
    rights = {'Volunteer': {'check_in'}, 'Judge': {'score'},
              'EventCoordinator': {'check_in', 'manage_registrations', 'export_data', 'view_analytics'}}[given]
    event = {'id': 'e', 'created_by_email': 'x@test.edu', 'staff': [{'email': 'Sam@test.edu', 'role': given}]}
    assert {p for p in ALL if can(who, p, event, db=c['db'])} == rights
    elsewhere = dict(event, staff=[{'email': 'x@test.edu', 'role': given}])
    assert not [p for p in ALL if can(who, p, elsewhere, db=c['db'])]


def test_a_spoc_keeps_every_right_at_their_own_event(campus):  # noqa: F811
    c = campus
    with c['stranger'].session_transaction() as signed_in:
        spoc = signed_in['user_id']
    before = {p for p in ALL if can({'user_id': spoc, 'role': 'ClubSPOC'}, p, c['theirs'], db=c['db'])}
    _name(c, spoc, 'Judge')
    who = {'user_id': spoc, 'role': 'ClubSPOC', 'staff_roles': ['Judge']}
    assert {p for p in ALL if can(who, p, c['theirs'], db=c['db'])} == before and 'edit_event' in before
    assert c['stranger'].get('/spoc/dashboard').status_code == 200


def test_the_api_follows_the_same_rule(campus):  # noqa: F811
    c = campus
    email = c['person']('ClubSPOC')
    reg_id = c['reg'](c['mine'], f"{_unique('guest')}@test.edu", attendance='Present')
    _name(c, email, 'Judge')
    api = c['app'].test_client()
    data = api.post('/api/v1/auth/login', json={'email': email, 'password': PASSWORD, 'role': 'Judge'}).get_json()['data']
    assert data['user']['role'] == 'ClubSPOC' and data['user']['staff_roles'] == ['Judge']
    head = {'Authorization': f"Bearer {data['tokens']['access_token']}"}
    score = {'registration_id': reg_id, 'raw_scores': {'Overall Score': 8}}
    assert api.post(f"/api/v1/events/{c['mine']}/scores", headers=head, json=score).status_code == 201
    assert api.post(f"/api/v1/events/{c['theirs']}/scores", headers=head, json=score).status_code == 403


# ── 3. People added before this change, and taken off again ─────────────────

@pytest.mark.parametrize('picked', ['ClubSPOC', 'Judge'])
def test_someone_added_before_gets_the_pages_at_their_next_sign_in(campus, picked):  # noqa: F811
    c = campus
    email = c['person']('ClubSPOC')
    c['db'].collection('events').document(c['mine']).update({'staff': [{'name': 'Sam', 'email': email, 'role': 'Judge'}]})
    assert c['db'].collection('users').document(email).get().to_dict().get('staff_roles') is None
    wrong = c['app'].test_client().post('/login', data={'role': 'Judge', 'email': email, 'password': 'not it'})
    assert wrong.headers['Location'] == '/login'
    client = c['app'].test_client()
    landed = client.post('/login', data={'role': picked, 'email': email, 'password': PASSWORD}).headers['Location']
    assert landed == HOME[picked]
    _does_the_work(c, client, 'Judge')
    assert client.get('/spoc/dashboard').status_code == 200


def test_taken_off_the_staff_they_lose_the_pages(campus):  # noqa: F811
    c = campus
    email = c['person']('ClubSPOC')
    client = _login(c['app'], email, 'ClubSPOC')
    _name(c, email, 'Judge')
    assert client.get('/judge/dashboard').status_code == 200
    c['owner'].post(f"/spoc/remove_staff/{c['mine']}", data={'email': email})
    assert _account(c, email) == ('ClubSPOC', [])
    assert client.get('/judge/dashboard').status_code == 302
    page = client.get('/spoc/dashboard')
    assert page.status_code == 200 and 'Events you help run' not in page.get_data(as_text=True)
