"""
tests/test_student_staff.py — UPG-630: a student who helps at an event stays a
student. Their account keeps its role, tickets, teams and certificates; the
event's own staff list opens that event's staff pages beside them, and nothing
of another event.
"""
import datetime

import pytest

import services_staff
import utils_email
from services_menu import localised, menu_for
from services_permission import can
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user

STAFF = ('Volunteer', 'EventCoordinator', 'Judge')


@pytest.fixture
def campus(real_app, monkeypatch):
    """Two SPOCs with an event each; a student with a ticket, a team and a
    certificate at a third event."""
    flask_app, db = real_app
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html, *a, **k: sent.append(
        {'to': to, 'subject': subject, 'html': html}) or True)
    people, events, docs = [], [], []

    def person(role, name='Test User'):
        email = f"{_unique('help')}@test.edu"
        _user(db, email, role, name)
        people.append(email)
        return email

    today = datetime.date.today().isoformat()
    spoc, other_spoc = person('ClubSPOC'), person('ClubSPOC')
    owner, stranger = _login(flask_app, spoc, 'ClubSPOC'), _login(flask_app, other_spoc, 'ClubSPOC')

    def event(client, name, **extra):
        event_id = _create_event(client, db, _unique(name), today, team=False)
        db.collection('events').document(event_id).update(dict({'status': 'in_progress'}, **extra))
        events.append(event_id)
        return event_id

    def reg(event_id, email, name='Asha Student', **extra):
        reg_id = _unique('REG')
        db.collection('registrations').document(reg_id).set(dict({
            'event_id': event_id, 'reg_id': reg_id, 'lead_name': name, 'lead_email': email, 'lead_usn': '1SN22CS007',
            'team_name': _unique('Team'), 'payment_status': 'Free', 'status': 'Confirmed', 'attendance': 'Pending',
            'members': [{'name': name, 'usn': '1SN22CS007', 'email': email}]}, **extra))
        docs.append(('registrations', reg_id))
        return reg_id

    mine = event(owner, 'Helped')
    theirs = event(stranger, 'Secretevent', visibility='private')
    joined = event(stranger, 'Joined')
    student = person('Student', 'Asha Student')
    ticket = reg(joined, student)
    yield {'app': flask_app, 'db': db, 'person': person, 'event': event, 'reg': reg, 'sent': sent, 'owner': owner,
           'stranger': stranger, 'mine': mine, 'theirs': theirs, 'joined': joined, 'student': student, 'ticket': ticket}
    for collection, doc_id in docs:
        db.collection(collection).document(doc_id).delete()
    for event_id in events:
        db.collection('events').document(event_id).delete()
    for email in people:
        db.collection('users').document(email).delete()


def _account(c, email=None):
    user = c['db'].collection('users').document(email or c['student']).get().to_dict() or {}
    return getattr(user.get('role'), 'value', user.get('role')), user.get('staff_roles') or []


def _title(c, event_id):
    return c['db'].collection('events').document(event_id).get().to_dict()['title']


def _add(c, role, event_id=None, client=None):
    """As the SPOC does: a coordinator from the console, the others from the staff form."""
    client, event_id = client or c['owner'], event_id or c['mine']
    if role == 'EventCoordinator':
        return client.post(f'/spoc/assign_coordinator/{event_id}', data={'coordinator_email': c['student']})
    return client.post(f'/coordinator/assign_staff/{event_id}',
                       data={'name': 'Asha Student', 'email': c['student'], 'role': role})


def _keeps_the_students_pages(c, client):
    assert client.get('/participant/dashboard').status_code == 200
    assert _title(c, c['joined']) in client.get('/participant/my_events').get_data(as_text=True)
    page = client.get(f"/ticket/{c['ticket']}")
    assert page.status_code == 200 and _title(c, c['joined']) in page.get_data(as_text=True)
    assert client.get('/certificates/mine').status_code == 200
    assert client.get('/participant/transcript').status_code == 200


# ── 1. Still a student ──────────────────────────────────────────────────────

@pytest.mark.parametrize('role', STAFF)
def test_a_student_added_to_the_staff_keeps_their_tickets_teams_and_certificates(campus, role):
    c = campus
    _add(c, role)
    assert _account(c) == ('Student', [role])
    client = _login(c['app'], c['student'], 'Student')
    _keeps_the_students_pages(c, client)
    assert client.post('/logout').status_code in (200, 302)


def test_all_three_at_once_and_the_email_says_how_to_sign_in(campus):
    c = campus
    for role in STAFF:
        _add(c, role)
    assert _account(c) == ('Student', sorted(STAFF))
    mail = [m for m in c['sent'] if m['to'] == c['student'] and 'Appointed' in m['subject']]
    assert len(mail) == 3 and all('Sign in with your student account' in m['html'] for m in mail)
    _keeps_the_students_pages(c, _login(c['app'], c['student'], 'Student'))


@pytest.mark.parametrize('role, home', [('EventCoordinator', '/coordinator/scanner'), ('Judge', '/judge/dashboard'),
                                        ('Volunteer', '/coordinator/scanner')])
def test_they_may_pick_either_role_at_sign_in(campus, role, home):
    c = campus
    refused = c['app'].test_client().post('/login', data={'role': role, 'email': c['student'], 'password': PASSWORD})
    assert refused.headers['Location'] == '/login'   # not on any staff yet
    _add(c, role)
    client = c['app'].test_client()
    resp = client.post('/login', data={'role': role, 'email': c['student'], 'password': PASSWORD})
    assert resp.headers['Location'] == home and client.get(home).status_code == 200
    _keeps_the_students_pages(c, client)
    wrong = c['app'].test_client().post('/login', data={'role': 'ClubSPOC', 'email': c['student'], 'password': PASSWORD})
    assert wrong.headers['Location'] == '/login'


def test_a_student_already_signed_in_gets_the_pages_without_signing_in_again(campus):
    c = campus
    client = _login(c['app'], c['student'], 'Student')
    assert client.get('/judge/dashboard').status_code == 302
    assert 'Events you help run' not in client.get('/participant/dashboard').get_data(as_text=True)
    _add(c, 'Judge')
    menu = client.get('/participant/dashboard').get_data(as_text=True)
    assert 'Events you help run' in menu and 'href="/judge/dashboard"' in menu and '/coordinator/scanner' not in menu
    assert client.get('/judge/dashboard').status_code == 200


def test_the_wizard_names_a_student_coordinator_too(campus):
    c = campus
    c['db'].collection('events').document(c['mine']).update({'coordinators': []})
    title = _unique('Wizard')
    base = {'title': title, 'category': 'Technical', 'description': 'd', 'date': datetime.date.today().isoformat(),
            'time': '10:00', 'reg_deadline': datetime.date.today().isoformat(), 'venue': 'Hall A',
            'participation_type': 'Individual', 'team_min': '1', 'team_max': '1', 'max_participants': '50',
            'reg_fee': '0', 'visibility': 'public', 'coordinators': c['student']}
    c['owner'].post('/spoc/create_event', data=base)
    event_id = list(c['db'].collection('events').where('title', '==', title).stream())[0].id
    try:
        assert _account(c) == ('Student', ['EventCoordinator'])
        saved = c['owner'].post(f'/spoc/event/{event_id}/setup', data=dict(base, coordinators=''))
        assert saved.status_code == 302 and '/review' in saved.headers['Location']
        assert _account(c) == ('Student', [])
    finally:
        c['db'].collection('events').document(event_id).delete()


# ── 2. That event only ──────────────────────────────────────────────────────

def _look(client, path):
    """(status, words) of a page. A live-update address never ends, so only its
    first update is read."""
    resp = client.get(path)
    try:
        if resp.mimetype == 'text/event-stream':
            return resp.status_code, next(iter(resp.iter_encoded()), b'').decode()
        return resp.status_code, resp.get_data().decode('utf-8', 'replace')   # some are pictures or files
    finally:
        resp.close()


def _helper(c):
    for role in STAFF:
        _add(c, role)
    return _login(c['app'], c['student'], 'Student')


def test_they_open_that_events_staff_pages_and_do_its_work(campus):
    c = campus
    reg_id = c['reg'](c['mine'], f"{_unique('guest')}@test.edu", 'Ravi Guest')
    client = _helper(c)
    mine = _title(c, c['mine'])
    for page in ('/coordinator/dashboard', '/coordinator/scanner', '/coordinator/on_spot', '/judge/dashboard'):
        html = client.get(page).get_data(as_text=True)
        assert mine in html and _title(c, c['theirs']) not in html, page
    for page in (f"/coordinator/registrations/{c['mine']}", f"/coordinator/scan/{c['mine']}",
                 f"/coordinator/runsheet/{c['mine']}", f"/judge/event/{c['mine']}"):
        assert client.get(page).status_code == 200, page
    resp = client.post('/coordinator/mark_attendance_granular', json={'reg_id': reg_id, 'present_usns': ['1SN22CS007']})
    assert resp.status_code == 200 and resp.get_json()['status'] == 'success'
    assert client.get(f'/judge/score/{reg_id}').status_code in (200, 404)   # the address differs by kind; never "refused"


def test_no_page_of_another_event_opens(campus):
    """Every address that takes an event, tried as the helper and as a plain
    student: the helper gets nothing more than any student does."""
    c = campus
    helper, plain = _helper(c), _login(c['app'], c['person']('Student'), 'Student')
    secret = _title(c, c['theirs'])
    tried, opened = 0, []
    for rule in c['app'].url_map.iter_rules():
        if 'GET' not in rule.methods or rule.arguments != {'event_id'}:
            continue
        path = rule.rule.replace('<event_id>', c['theirs']).replace('<string:event_id>', c['theirs'])
        assert '<' not in path, path
        (got, words), (normal, normal_words) = _look(helper, path), _look(plain, path)
        tried += 1
        if got == 200 and normal != 200:
            opened.append((path, normal))
        elif secret in words and secret not in normal_words:
            opened.append((path, 'shows its name'))
    assert tried > 60 and not opened


def test_no_list_shows_another_event(campus):
    c = campus
    helper, plain = _helper(c), _login(c['app'], c['person']('Student'), 'Student')
    secret, more = _title(c, c['theirs']), []
    for rule in c['app'].url_map.iter_rules():
        # The announcements stream needs no sign-in and says nothing until there is one
        if 'GET' not in rule.methods or rule.arguments or rule.rule in ('/logout', '/live/announcements/stream'):
            continue
        got, words = _look(helper, rule.rule)
        if got == 200 and _look(plain, rule.rule)[0] != 200:
            more.append(rule.rule)
            assert secret not in words, rule.rule
    assert {'/coordinator/dashboard', '/judge/dashboard', '/coordinator/on_spot'} <= set(more)
    assert not [p for p in more if p.startswith(('/admin', '/spoc'))]


def test_they_change_nothing_at_another_event(campus):
    c = campus
    reg_id = c['reg'](c['theirs'], f"{_unique('guest')}@test.edu")
    client = _helper(c)
    client.post('/coordinator/mark_attendance_granular', json={'reg_id': reg_id, 'present_usns': ['1SN22CS007']})
    client.post('/coordinator/process_walkin', data={'event_id': c['theirs'], 'email': f"{_unique('w')}@test.edu", 'name': 'W'})
    assert client.post(f"/coordinator/assign_staff/{c['theirs']}",
                       data={'name': 'X', 'email': c['student'], 'role': 'Judge'}).status_code == 403
    assert c['db'].collection('registrations').document(reg_id).get().to_dict()['attendance'] == 'Pending'
    assert len(list(c['db'].collection('registrations').where('event_id', '==', c['theirs']).stream())) == 1


def test_a_scanned_ticket_admits_only_at_the_event_they_help(campus):
    """The scanner's own address, for a ticket of each event."""
    from routes_ticket import generate_ticket_token
    c = campus
    client = _helper(c)
    answers = {}
    for name in ('mine', 'theirs'):
        reg_id = c['reg'](c[name], f"{_unique('guest')}@test.edu", 'Ravi Guest')
        with c['app'].app_context():
            token = generate_ticket_token(reg_id, c[name], 'Ravi Guest')
        answers[name] = client.post(f'/ticket/api/verify/{token}')
        came = c['db'].collection('registrations').document(reg_id).get().to_dict()['attendance']
        assert came == ('Present' if name == 'mine' else 'Pending')
    assert answers['mine'].status_code == 200 and answers['theirs'].status_code == 403


def test_each_role_gives_only_its_own_rights(campus):
    c = campus
    who = {'user_id': c['student'], 'role': 'Student'}
    want = {'Volunteer': {'check_in'}, 'Judge': {'score'},
            'EventCoordinator': {'check_in', 'manage_registrations', 'export_data', 'view_analytics'}}
    for role, rights in want.items():
        event = {'id': 'e', 'staff': [{'email': c['student'], 'role': role}]}
        got = {p for p in ('check_in', 'score', 'manage_registrations', 'export_data', 'view_analytics', 'edit_event',
                           'publish_results', 'issue_certificates', 'approve_event') if can(who, p, event, db=c['db'])}
        assert got == rights, role
        assert not can(who, 'check_in', {'id': 'f', 'staff': [{'email': 'x@test.edu', 'role': role}]}, db=c['db'])
    assert not can(who, 'check_in', None, db=c['db'])   # and no event at all, without a staff role


def test_the_api_follows_the_same_rule(campus):
    c = campus
    reg_id = c['reg'](c['mine'], f"{_unique('guest')}@test.edu", attendance='Present')
    api = c['app'].test_client()
    body = {'email': c['student'], 'password': PASSWORD, 'role': 'Judge'}
    assert api.post('/api/v1/auth/login', json=body).status_code == 403
    for role in STAFF:
        _add(c, role)
    data = api.post('/api/v1/auth/login', json=body).get_json()['data']
    assert data['user']['role'] == 'Student' and data['user']['staff_roles'] == sorted(STAFF)
    head = {'Authorization': f"Bearer {data['tokens']['access_token']}"}
    assert api.get(f"/api/v1/events/{c['mine']}/ticket-manifest", headers=head).status_code == 200
    assert api.get(f"/api/v1/events/{c['theirs']}/ticket-manifest", headers=head).status_code == 403
    score = {'registration_id': reg_id, 'raw_scores': {'Overall Score': 8}}
    assert api.post(f"/api/v1/events/{c['mine']}/scores", headers=head, json=score).status_code == 201
    assert api.post(f"/api/v1/events/{c['theirs']}/scores", headers=head, json=score).status_code == 403
    assert api.post('/api/v1/events', headers=head, json={'title': 'Mine now'}).status_code == 403   # no event of their own
    assert api.put(f"/api/v1/events/{c['mine']}", headers=head, json={'title': 'Renamed'}).status_code == 403


# ── 3. Off the staff again ──────────────────────────────────────────────────

def test_taken_off_the_staff_they_are_a_plain_student_again(campus):
    c = campus
    client = _helper(c)
    assert client.get('/coordinator/dashboard').status_code == 200
    c['owner'].post(f"/spoc/remove_staff/{c['mine']}", data={'email': c['student']})
    assert _account(c) == ('Student', [])
    for page in ('/coordinator/dashboard', '/judge/dashboard', '/coordinator/on_spot'):
        assert client.get(page).status_code == 302, page
    assert 'Events you help run' not in client.get('/participant/dashboard').get_data(as_text=True)
    _keeps_the_students_pages(c, client)


def test_leaving_one_event_keeps_the_others(campus):
    c = campus
    _add(c, 'Judge')
    _add(c, 'Volunteer', event_id=c['theirs'], client=c['stranger'])
    assert _account(c) == ('Student', ['Judge', 'Volunteer'])
    c['owner'].post(f"/spoc/remove_staff/{c['mine']}", data={'email': c['student']})
    assert _account(c) == ('Student', ['Volunteer'])


@pytest.mark.parametrize('path', ['/spoc/delete_event/', '/coordinator/delete_event/'])
def test_a_deleted_event_ends_it_too(campus, path):
    c = campus
    event_id = c['event'](c['owner'], 'Deleted')
    _add(c, 'Judge', event_id=event_id)
    assert _account(c) == ('Student', ['Judge'])
    c['owner'].post(path + event_id)
    assert not c['db'].collection('events').document(event_id).get().exists
    assert _account(c) == ('Student', [])


@pytest.mark.parametrize('role', ['EventCoordinator', 'Judge', 'ClubSPOC'])
def test_an_account_that_was_never_a_student_is_unchanged(campus, role):
    c = campus
    email = c['person'](role)
    c['owner'].post(f"/coordinator/assign_staff/{c['mine']}", data={'name': 'S', 'email': email, 'role': 'Volunteer'})
    assert _account(c, email) == (role, ['Volunteer'])   # beside their own (UPG-632)
    c['owner'].post(f"/spoc/remove_staff/{c['mine']}", data={'email': email})
    assert _account(c, email) == (role, [])
    assert not any('student account' in m['html'] for m in c['sent'] if m['to'] == email)


def test_someone_new_gets_an_account_with_the_staff_role(campus):
    c = campus
    email = f"{_unique('new')}@test.edu"
    c['owner'].post(f"/coordinator/assign_staff/{c['mine']}", data={'name': 'New', 'email': email, 'role': 'Judge'})
    try:
        assert _account(c, email) == ('Judge', [])
    finally:
        c['db'].collection('users').document(email).delete()


def test_an_admin_gives_a_changed_account_its_student_role_back(campus):
    """An account an earlier version turned into a judge: set back to Student,
    it has the tickets again and still judges the event."""
    c = campus
    _add(c, 'Judge')
    c['db'].collection('users').document(c['student']).update({'role': 'Judge', 'staff_roles': []})
    admin = _login(c['app'], c['person']('SuperAdmin'), 'SuperAdmin')
    admin.post(f"/admin/users/{c['student']}", data={'action': 'save', 'name': 'Asha Student', 'role': 'Student'})
    assert _account(c) == ('Student', ['Judge'])
    client = _login(c['app'], c['student'], 'Student')
    _keeps_the_students_pages(c, client)
    assert client.get(f"/judge/event/{c['mine']}").status_code == 200


# ── A shift volunteer is as before (UPG-167) ────────────────────────────────

def test_a_shift_opens_check_in_only_while_it_runs():
    now = datetime.datetime.now()

    def event(start, end):
        return {'staff': [{'email': 's@test.edu', 'role': 'Volunteer', 'source': 'volunteer_rota', 'shift_windows': [
            {'start': (now + datetime.timedelta(hours=start)).isoformat(),
             'end': (now + datetime.timedelta(hours=end)).isoformat()}]}]}
    assert services_staff.allows('check_in', event(-1, 1), 'S@test.edu')
    assert not services_staff.allows('check_in', event(5, 6), 's@test.edu')
    assert not services_staff.allows('manage_registrations', event(-1, 1), 's@test.edu')
    assert services_staff.standing_roles(event(-1, 1), 's@test.edu') == set()


def test_the_extra_menu_is_translated_and_only_what_they_help_with():
    assert menu_for('Student', True, []) == menu_for('Student', True)
    assert menu_for('ClubSPOC', True, []) == menu_for('ClubSPOC', True)
    section = menu_for('Student', True, ['Volunteer'])[1]
    assert section['title'] == 'Events you help run' and [i['href'] for i in section['items']] == ['/coordinator/scanner']
    en = menu_for('Student', True, list(STAFF))
    for locale in ('kn', 'hi'):
        for a, b in zip(en, localised(en, locale)):
            assert a['title'] != b['title']
            assert all(x['label'] != y['label'] and x['detail'] != y['detail'] for x, y in zip(a['items'], b['items']))
