"""
tests/test_volunteer_login.py — UPG-120: a volunteer can log in. Their account's
role is "Volunteer", which the login form didn't offer, so every attempt failed
the role check; the form now has the option, and a volunteer lands on the
scanner page, which lists and opens only the events they're staff on.
"""
import datetime

from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user


def test_the_login_form_offers_volunteer(real_app):
    # UPG-120 added "Volunteer" to the menu, UPG-204 took it off, and volunteers
    # then had no role to pick, so every login failed the role check. UPG-617
    # puts it back.
    flask_app, _ = real_app
    page = flask_app.test_client().get('/login').get_data(as_text=True)
    for role in ('Student', 'EventCoordinator', 'ClubSPOC', 'Judge', 'SuperAdmin', 'Volunteer'):
        assert f'<option value="{role}">' in page, role


def test_a_volunteer_signs_in_with_the_menu_option_and_reaches_their_dashboard(real_app):
    # The whole path a volunteer takes: open the login page, pick the role the
    # menu offers, sign in, land on the scanner dashboard
    import re
    flask_app, db = real_app
    email = f"{_unique('volform')}@test.edu"
    _user(db, email, 'Volunteer', name='Vani Volunteer')
    client = flask_app.test_client()
    page = client.get('/login').get_data(as_text=True)
    select = re.search(r'<select name="role" id="roleSelect".*?</select>', page, re.S).group(0)
    offered = re.findall(r'<option value="(\w+)"', select)
    assert 'Volunteer' in offered
    token = re.search(r'name="csrf_token" value="([^"]+)"', page)
    form = {'role': 'Volunteer', 'email': email, 'password': PASSWORD}
    if token:
        form['csrf_token'] = token.group(1)
    resp = client.post('/login', data=form, follow_redirects=True)
    assert resp.status_code == 200
    assert resp.request.path == '/coordinator/scanner'
    assert 'Wrong role selected' not in resp.get_data(as_text=True)
    assert 'This account signs in as' not in resp.get_data(as_text=True)      # the words since UPG-852


def test_a_volunteer_logs_in_and_lands_on_the_scanner(real_app):
    flask_app, db = real_app
    email = f"{_unique('vol')}@test.edu"
    _user(db, email, 'Volunteer', name='Val Volunteer')
    client = flask_app.test_client()
    resp = client.post('/login', data={'role': 'Volunteer', 'email': email, 'password': PASSWORD})
    assert resp.status_code == 302 and resp.headers['Location'] == '/coordinator/scanner'
    with client.session_transaction() as sess:
        assert sess.get('user_id') == email and sess.get('role') == 'Volunteer'
    assert client.get('/coordinator/scanner').status_code == 200


def test_a_volunteer_cant_log_in_as_another_role(real_app):
    flask_app, db = real_app
    email = f"{_unique('vol2')}@test.edu"
    _user(db, email, 'Volunteer')
    resp = flask_app.test_client().post('/login', data={'role': 'EventCoordinator', 'email': email, 'password': PASSWORD})
    assert resp.headers['Location'] == '/login'


def test_a_volunteer_scans_only_the_events_they_are_staff_on(real_app):
    flask_app, db = real_app
    vol, spoc = f"{_unique('vol3')}@test.edu", f"{_unique('volspoc')}@test.edu"
    _user(db, vol, 'Volunteer')
    _user(db, spoc, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    today = datetime.date.today().isoformat()
    mine = _create_event(owner, db, _unique('Volunteer Day'), today, team=False)
    other = _create_event(owner, db, _unique('Not Mine'), today, team=False)
    for event_id, staff in ((mine, [{'name': 'Val', 'email': vol, 'role': 'Volunteer'}]), (other, [])):
        db.collection('events').document(event_id).update({'status': 'in_progress', 'staff': staff})
    client = _login(flask_app, vol, 'Volunteer')
    listing = client.get('/coordinator/scanner').get_data(as_text=True)
    titles = {e: db.collection('events').document(e).get().to_dict()['title'] for e in (mine, other)}
    assert titles[mine] in listing and titles[other] not in listing
    assert client.get(f'/coordinator/scan/{mine}').status_code == 200
    refused = client.get(f'/coordinator/scan/{other}')
    assert refused.status_code == 302 and refused.headers['Location'] == '/coordinator/scanner'
