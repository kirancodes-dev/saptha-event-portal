"""
tests/test_security_round.py — UPG-851: the security, privacy and API check
before deploying. Each test fails on the code before its fix.
"""
import uuid

import pytest
from werkzeug.security import generate_password_hash

PASSWORD = 'Right-Horse-7!'


def person(db, role='Student', **extra):
    """An account with PASSWORD; returns its email."""
    email = f'{role.lower()}-{uuid.uuid4().hex[:10]}@round.test'
    db.collection('users').document(email).set({
        'email': email, 'name': 'Round Person', 'role': role, 'category': 'General', 'is_active': True,
        'needs_password_reset': False, 'email_verified': True,
        'password': generate_password_hash(PASSWORD, method='pbkdf2:sha256:1000'), **extra})
    return email


def signed_in(flask_app, email, role='Student'):
    client = flask_app.test_client()
    with client.session_transaction() as s:
        s.update(user_id=email, role=role, name='Round Person', category='General')
    return client


# ── A link may not lead off the site (tab, CR, LF) ─────────────────────────

AWAY = ['/\t/evil.example', '/\n/evil.example', '/\r/evil.example', '\t//evil.example', '/\x00/evil.example',
        '//evil.example', '/\\evil.example', 'https://evil.example/']


def stays(resp, default):
    """A redirect to `default`, never to the other site (and never a 500)."""
    assert resp.status_code == 302, resp.status_code
    assert resp.headers['Location'] == default


@pytest.mark.parametrize('target', AWAY)
def test_is_safe_next_refuses_another_site(target):
    from services_accounts import is_safe_next
    assert is_safe_next(target) is False


@pytest.mark.parametrize('target', ['/', '/participant/dashboard', '/events?q=a%09b&type=x', '/event/1#top',
                                    '/results/ಕನ್ನಡ'])
def test_is_safe_next_keeps_our_own_pages(target):
    from services_accounts import is_safe_next
    assert is_safe_next(target) is True


@pytest.mark.parametrize('target', AWAY[:4])
def test_sign_in_stays_on_the_site(real_app, target):
    flask_app, db = real_app
    email = person(db)
    resp = flask_app.test_client().post('/login', query_string={'next': target},
                                        data={'role': 'Student', 'email': email, 'password': PASSWORD})
    stays(resp, '/participant/dashboard')
    # ... and when they are signed in already
    stays(signed_in(flask_app, email).get('/login', query_string={'next': target}), '/participant/dashboard')


@pytest.mark.parametrize('target', AWAY[:3])
def test_sign_up_and_the_email_check_stay_on_the_site(real_app, target, monkeypatch):
    flask_app, db = real_app
    client = flask_app.test_client()
    resp = client.post('/register', data={'next': target, 'name': '', 'email': '', 'password': ''})
    stays(resp, '/register')
    # A link signed before this fix may still hold such an address
    import services_email_check
    email = person(db, email_check_pending=True, email_check_sent_at='2027-01-01T00:00:00+00:00')
    with flask_app.app_context():
        token = services_email_check.make_token(email, '2027-01-01T00:00:00+00:00', target)
    stays(flask_app.test_client().get(f'/verify_email/{token}'), '/login')
    stays(signed_in(flask_app, email).get(f'/verify_email/{token}'), '/participant/dashboard')


@pytest.mark.parametrize('target', AWAY[:3])
def test_changing_the_language_stays_on_the_site(real_app, target):
    flask_app, _ = real_app
    stays(flask_app.test_client().get('/lang/kn', query_string={'next': target}), '/')


@pytest.mark.parametrize('target', AWAY[:3])
def test_website_feedback_stays_on_the_site(real_app, target):
    flask_app, db = real_app
    client = signed_in(flask_app, person(db))
    stays(client.get('/website-feedback', query_string={'next': target}), '/participant/dashboard')


@pytest.mark.parametrize('target', AWAY[:3])
def test_admin_pages_go_back_to_the_site(real_app, target, monkeypatch):
    flask_app, db = real_app
    admin = signed_in(flask_app, person(db, 'SuperAdmin'), 'SuperAdmin')
    event_id = uuid.uuid4().hex
    db.collection('events').document(event_id).set({'title': 'Round', 'status': 'draft'})
    resp = admin.post(f'/admin/events/{event_id}/owner', data={'next': target, 'owner': 'nobody@round.test'})
    assert resp.status_code == 302 and 'evil' not in resp.headers['Location']
    import routes_approvals
    monkeypatch.setattr(routes_approvals, '_decide', lambda *a: 'next')
    stays(admin.post(f'/approvals/{event_id}/approve', data={'next': target}), '/approvals')
    import services_naac
    monkeypatch.setattr(services_naac, 'remind', lambda *a: True)
    resp = admin.post(f'/naac/events/{event_id}/remind', data={'next': target})
    assert resp.status_code == 302 and resp.headers['Location'] == '/naac/'


@pytest.mark.parametrize('target', AWAY)
def test_back_links_stay_on_the_site(real_app, target):
    flask_app, _ = real_app
    import routes_forms
    import utils_links
    with flask_app.test_request_context('/x', query_string={'next': target}):
        assert utils_links.back_path('/home') == '/home'
        assert routes_forms._builder_back_url('e1') == '/coordinator/dashboard'
    with flask_app.test_request_context('/x', query_string={'next': '/events?type=quiz'}):
        assert utils_links.back_path('/home') == '/events?type=quiz'
        assert routes_forms._builder_back_url('e1') == '/events?type=quiz'


# ── What the API and the public pages tell people ──────────────────────────

def an_event(db, **extra):
    """A free, open event for one person; returns its id."""
    import datetime
    event_id = str(uuid.uuid4())
    day = (datetime.date.today() + datetime.timedelta(days=10)).isoformat()
    db.collection('events').document(event_id).set({
        'id': event_id, 'title': f'Round {event_id}', 'category': 'Technical', 'status': 'active', 'date': day,
        'end_date': day, 'deadline': day, 'visibility': 'Public', 'spoc_id': 'owner@round.test', 'entry_fee': 0,
        'registration_count': 0, **extra})
    return event_id


def a_registration(db, event_id, email, **extra):
    reg_id = f'REG-{uuid.uuid4().hex[:10]}'
    db.collection('registrations').document(reg_id).set({
        'reg_id': reg_id, 'event_id': event_id, 'lead_email': email, 'lead_name': 'Round Person',
        'status': 'Confirmed', 'payment_status': 'Free', 'attendance': 'Pending', 'members': [], **extra})
    return reg_id


def bearer(email, role='Student'):
    from app import app
    from auth_jwt import create_tokens
    with app.app_context():
        return {'Authorization': f"Bearer {create_tokens(user_email=email, role=role)['access_token']}"}


def test_the_points_leaderboard_gives_nobody_a_students_email(real_app):
    flask_app, db = real_app
    email = person(db, xp=10_000_000, department='CSE')
    visitor = flask_app.test_client().get('/gamification/api/leaderboard')
    assert email not in visitor.get_data(as_text=True)
    assert visitor.status_code in (302, 401)
    answer = signed_in(flask_app, person(db)).get('/gamification/api/leaderboard')
    assert answer.status_code == 200 and answer.get_json()['students'][0]['xp'] == 10_000_000
    assert email not in answer.get_data(as_text=True)


def test_the_api_list_names_no_private_event(real_app):
    flask_app, db = real_app
    tag = uuid.uuid4().hex
    ids = {kind: an_event(db, title=f'{tag} {kind}', visibility=kind, department='CSE')
           for kind in ('Public', 'Private', 'Department')}

    def listed(**kw):
        rows = flask_app.test_client().get('/api/v1/events', query_string={'search': tag, 'status': ''}, **kw)
        return {r['id'] for r in rows.get_json()['data']}
    assert listed() == {ids['Public']}
    assert listed(headers=bearer(person(db, department='CSE'))) == {ids['Public'], ids['Department']}
    assert listed(headers=bearer(person(db, department='ECE'))) == {ids['Public']}
    assert listed(headers=bearer('owner@round.test', 'ClubSPOC')) == set(ids.values())
    assert listed(headers=bearer(person(db, 'SuperAdmin'), 'SuperAdmin')) == set(ids.values())


@pytest.mark.parametrize('event, code', [
    ({'entry_fee': 300}, 'payment_required'),
    ({'fees': {'regular': 300}}, 'payment_required'),
    ({'deadline': '2020-01-01'}, 'event_closed'),
    ({'limits': {'max_participants': 1}, 'registration_count': 1}, 'event_closed'),
    ({'is_team_event': True, 'limits': {'team_min': 2, 'team_max': 4}}, 'form_required'),
])
def test_the_api_gives_no_place_the_form_would_not(real_app, event, code):
    flask_app, db = real_app
    event_id, email = an_event(db, **event), person(db)
    answer = flask_app.test_client().post(f'/api/v1/events/{event_id}/register', headers=bearer(email), json={})
    assert answer.status_code == 400 and answer.get_json()['error'] == code, answer.get_json()
    assert not list(db.collection('registrations').where('event_id', '==', event_id).stream())


def test_the_api_still_registers_for_a_free_event(real_app):
    flask_app, db = real_app
    event_id, email = an_event(db), person(db)
    answer = flask_app.test_client().post(f'/api/v1/events/{event_id}/register', headers=bearer(email), json={})
    assert answer.status_code == 201, answer.get_json()


def test_the_email_report_address_says_nothing_about_who_registered(real_app, monkeypatch):
    flask_app, db = real_app
    monkeypatch.delenv('EMAIL_WEBHOOK_SECRET', raising=False)
    email = person(db)
    reg_id = a_registration(db, an_event(db), email)
    client = flask_app.test_client()
    known = client.post('/api/v1/webhooks/email', json={'event': 'delivered', 'email': email})
    other = client.post('/api/v1/webhooks/email', json={'event': 'delivered', 'email': 'nobody@round.test'})
    assert known.status_code == other.status_code == 200 and known.get_json() == other.get_json()
    monkeypatch.setenv('EMAIL_WEBHOOK_SECRET', 'the-provider-key')
    status = lambda: db.collection('registrations').document(reg_id).get().to_dict()['delivery_status']
    assert client.post('/api/v1/webhooks/email', json={'event': 'hard_bounce', 'email': email}).status_code == 403
    assert status() == 'Delivered'
    assert client.post('/api/v1/webhooks/email?key=the-provider-key',
                       json={'event': 'hard_bounce', 'email': email}).status_code == 200
    assert status() == 'Bounced'


def test_an_events_history_is_for_its_staff(real_app):
    flask_app, db = real_app
    event_id, lead = an_event(db), person(db)
    reg_id = a_registration(db, event_id, lead)
    for kind, of in (('event', event_id), ('registration', reg_id)):
        db.collection('workflow_audit_logs').document(uuid.uuid4().hex).set({
            'entity_type': kind, 'entity_id': of, 'from_state': 'a', 'to_state': 'b', 'timestamp': '2027-01-01',
            'actor_id': 'staff@round.test', 'reason': 'a private reason'})
    client = flask_app.test_client()
    ask = lambda kind, of, who: client.get(f'/api/v1/workflow/history/{kind}/{of}', headers=who)
    stranger, owner = bearer(person(db)), bearer('owner@round.test', 'ClubSPOC')
    for kind, of in (('event', event_id), ('registration', reg_id)):
        for who in (stranger, bearer('other@round.test', 'ClubSPOC')):
            refused = ask(kind, of, who)
            assert refused.status_code == 404 and 'staff@round.test' not in refused.get_data(as_text=True)
        assert ask(kind, of, owner).get_json()['data']['history'][0]['reason'] == 'a private reason'
    mine = ask('registration', reg_id, bearer(lead))
    assert mine.get_json()['data']['history'][0]['to_state'] == 'b'
    assert 'staff@round.test' not in mine.get_data(as_text=True) and 'private' not in mine.get_data(as_text=True)


def test_a_public_portfolio_keeps_private_events_and_early_results(real_app):
    flask_app, db = real_app
    usn = f'1RT{uuid.uuid4().hex[:7]}'.upper()
    email = person(db, usn=usn)
    titles = {}
    for name, event, reg in (
            ('open', {}, {}), ('private', {'visibility': 'Private'}, {}), ('cancelled', {}, {'status': 'Cancelled'}),
            ('early', {}, {'final_rank': 1, 'final_score': 91.25, 'attendance': 'Present'}),
            ('out', {'results_published': True}, {'final_rank': 2, 'final_score': 82.5, 'attendance': 'Present'})):
        titles[name] = f'{name} {uuid.uuid4().hex[:8]}'
        a_registration(db, an_event(db, title=titles[name], **event), email, **reg)
    page = flask_app.test_client().get(f'/u/{usn}').get_data(as_text=True)
    assert titles['open'] in page and titles['private'] not in page and titles['cancelled'] not in page
    assert '82.5' in page and '91.25' not in page and '1st Place' not in page


def test_personal_lists_are_kept_by_no_browser(real_app):
    flask_app, db = real_app
    me = signed_in(flask_app, person(db))
    assert me.get('/participant/api/my_events').headers['Cache-Control'] == 'private, no-store'
    assert 'no-store' not in flask_app.test_client().get('/robots.txt').headers.get('Cache-Control', '')


# ── A name can't run as a formula in the organiser's spreadsheet ───────────

def test_no_answer_runs_in_a_spreadsheet(real_app):
    import csv
    import io
    flask_app, db = real_app
    owner = person(db, 'ClubSPOC')
    event_id = an_event(db, spoc_id=owner)
    bad = '=HYPERLINK("https://evil.example","x")'
    reg_id = a_registration(db, event_id, person(db), lead_name=bad, team_name=bad, stay={'status': 'asked', 'note': bad},
                   members=[{'role': 'Lead', 'name': bad, 'usn': bad, 'email': 'lead@round.test'}])
    db.collection('event_forms').document(event_id).set({'event_id': event_id, 'fields': [
        {'id': 'college', 'type': 'text', 'label': 'College'}]})
    db.collection('form_submissions').document(uuid.uuid4().hex).set({
        'event_id': event_id, 'reg_id': reg_id, 'name': bad, 'email': 'lead@round.test', 'answers': {'college': bad},
        'submitted_at': '2027-01-01'})
    client, seen = signed_in(flask_app, owner, 'ClubSPOC'), 0
    for url in (f'/forms/responses/export/{event_id}', f'/spoc/event/{event_id}/stay.csv',
                f'/spoc/event/{event_id}/od?format=csv'):
        answer = client.get(url)
        assert answer.status_code == 200, (url, answer.status_code)
        for row in csv.reader(io.StringIO(answer.get_data(as_text=True))):
            for cell in row:
                seen += 'evil.example' in cell
                assert not cell.startswith('='), (url, cell)
    assert seen >= 3


# ── Signing in, and staying signed in ──────────────────────────────────────

def login(client, email, role='Student', password=PASSWORD, **extra):
    return client.post('/login', data={'role': role, 'email': email, 'password': password, **extra})


def who(client):
    with client.session_transaction() as s:
        return s.get('user_id')


def with_2fa(db, role='ClubSPOC'):
    import pyotp
    secret = pyotp.random_base32()
    return person(db, role, totp_secret=secret, totp_enabled=True, totp_backup_codes=['0A1B2C3D']), pyotp.TOTP(secret)


def test_two_factor_is_asked_for_before_the_session_begins(real_app):
    flask_app, db = real_app
    email, app_code = with_2fa(db)
    client = flask_app.test_client()
    assert login(client, email, 'ClubSPOC').headers['Location'] == '/auth/2fa/verify'
    assert who(client) is None and client.get('/spoc/dashboard').status_code in (302, 401, 403)
    assert client.get('/auth/2fa/verify').status_code == 200
    wrong = f'{(int(app_code.now()) + 500_000) % 1_000_000:06d}'
    client.post('/auth/2fa/verify', data={'code': wrong})
    assert who(client) is None
    done = client.post('/auth/2fa/verify', data={'code': app_code.now()})
    assert who(client) == email and done.headers['Location'].startswith('/spoc')


def test_a_backup_code_works_once_and_a_page_asked_for_is_kept(real_app):
    flask_app, db = real_app
    email, _ = with_2fa(db)
    for turn, signed in ((1, email), (2, None)):
        client = flask_app.test_client()
        login(client, email, 'ClubSPOC', next='/profile/')
        answer = client.post('/auth/2fa/verify', data={'code': '0a1b2c3d'})
        assert who(client) == signed, turn
        if turn == 1:
            assert answer.headers['Location'] == '/profile/'


def test_two_factor_codes_cant_be_guessed_by_signing_in_again(real_app):
    flask_app, db = real_app
    email, app_code = with_2fa(db)
    wrong = f'{(int(app_code.now()) + 500_000) % 1_000_000:06d}'
    answers = []
    for _ in range(7):
        client = flask_app.test_client()
        if login(client, email, 'ClubSPOC').status_code == 429:
            answers.append(429)
            continue
        answers.append(client.post('/auth/2fa/verify', data={'code': wrong}).status_code)
    assert 429 in answers


def test_the_api_asks_for_the_two_factor_code_too(real_app):
    flask_app, db = real_app
    email, app_code = with_2fa(db)
    body = {'email': email, 'password': PASSWORD, 'role': 'ClubSPOC'}
    client = flask_app.test_client()
    refused = client.post('/api/v1/auth/login', json=body)
    assert refused.status_code == 401 and refused.get_json()['error'] == 'totp_required'
    assert client.post('/api/v1/auth/login', json=dict(body, totp=app_code.now())).status_code == 200


def test_the_session_id_changes_when_someone_signs_in(real_app, tmp_path):
    """The live portal's own session store: an id from before the sign-in opens nothing."""
    from flask import Flask, session

    from db_pg import init_db
    from routes_auth import new_session_id
    from session_store import SQLSessionInterface
    init_db()
    small = Flask('small')
    small.session_interface = SQLSessionInterface()

    @small.route('/before')
    def before():
        session['csrf_token'] = 'x'
        return 'ok'

    @small.route('/in')
    def sign_in():
        session['user_id'] = 'me@round.test'
        new_session_id()
        return 'ok'

    @small.route('/me')
    def me():
        return str(session.get('user_id'))
    client = small.test_client()
    client.get('/before')
    noted = client.get_cookie('session').value
    client.get('/in')
    assert client.get_cookie('session').value != noted
    assert client.get('/me').get_data(as_text=True) == 'me@round.test'
    other = small.test_client()
    other.set_cookie('session', noted)
    assert other.get('/me').get_data(as_text=True) == 'None'


def test_a_new_password_signs_the_other_browsers_out(real_app):
    flask_app, db = real_app
    email = person(db)
    here, there = flask_app.test_client(), flask_app.test_client()
    tokens = flask_app.test_client().post('/api/v1/auth/login', json={'email': email, 'password': PASSWORD})
    tokens = tokens.get_json()['data']['tokens']
    for client in (here, there):
        login(client, email)
        assert client.get('/profile/').status_code == 200
    here.post('/profile/security', data={'current_password': PASSWORD, 'new_password': 'Left-Horse-8!',
                                         'confirm_password': 'Left-Horse-8!'})
    assert here.get('/profile/').status_code == 200
    assert there.get('/profile/').status_code == 302 and who(there) is None
    client = flask_app.test_client()
    assert client.get('/api/v1/users/me', headers={
        'Authorization': f"Bearer {tokens['access_token']}"}).status_code == 401
    assert client.post('/api/v1/auth/refresh', json={'refresh_token': tokens['refresh_token']}).status_code == 401


def test_the_profile_page_takes_no_weak_password_and_no_guessing(real_app):
    flask_app, db = real_app
    email = person(db)
    client = flask_app.test_client()
    login(client, email)
    change = lambda now, new: client.post('/profile/security', data={
        'current_password': now, 'new_password': new, 'confirm_password': new})
    stored = lambda: db.collection('users').document(email).get().to_dict()['password']
    first = stored()
    change(PASSWORD, 'onlyletters')
    assert stored() == first
    for _ in range(6):
        change('a wrong guess', 'Left-Horse-8!')
    change(PASSWORD, 'Left-Horse-8!')
    assert stored() == first      # too many guesses: it waits


class _Answer:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def provider_says(monkeypatch, flask_app, provider, **person_there):
    """A browser comes back from Google or Microsoft, which says who it is."""
    import auth_oauth
    for name in ('GOOGLE', 'MICROSOFT'):
        monkeypatch.setitem(flask_app.config, f'OAUTH_{name}_CLIENT_ID', 'client-id')
        monkeypatch.setitem(flask_app.config, f'OAUTH_{name}_CLIENT_SECRET', 'client-secret')
    monkeypatch.setitem(flask_app.config, 'UNIVERSITY_EMAIL_DOMAIN', '')
    monkeypatch.setitem(flask_app.config, 'GOOGLE_ALLOWED_DOMAIN', '')
    monkeypatch.setattr(auth_oauth.requests, 'post', lambda *a, **k: _Answer({'access_token': 'x'}))
    monkeypatch.setattr(auth_oauth.requests, 'get', lambda *a, **k: _Answer(person_there))
    client = flask_app.test_client()
    client.get(f'/auth/{provider}')
    with client.session_transaction() as s:
        state = s['oauth_state']
    client.get(f'/auth/{provider}/callback?code=c&state={state}')
    return client


def test_signing_in_with_google_needs_a_sign_in_begun_here(real_app, monkeypatch):
    flask_app, db = real_app
    email = person(db)
    began = provider_says(monkeypatch, flask_app, 'google', email=email, name='A', email_verified=True)
    assert who(began) == email
    for path in ('/auth/google/callback?code=c', '/auth/microsoft/callback?code=c', '/auth/google/callback?code=c&state='):
        fresh = flask_app.test_client()
        fresh.get(path)
        assert who(fresh) is None, path


def test_an_address_the_provider_has_not_proved_opens_no_account(real_app, monkeypatch):
    flask_app, db = real_app
    email = person(db)
    assert who(provider_says(monkeypatch, flask_app, 'google', email=email, email_verified=False)) is None
    typed = provider_says(monkeypatch, flask_app, 'microsoft', mail=email,
                          userPrincipalName='someone@elsewhere.example', displayName='S')
    assert who(typed) != email
    assert who(provider_says(monkeypatch, flask_app, 'microsoft', userPrincipalName=email)) == email


def test_two_factor_is_asked_for_after_google_too(real_app, monkeypatch):
    flask_app, db = real_app
    email, app_code = with_2fa(db)
    client = provider_says(monkeypatch, flask_app, 'google', email=email, email_verified=True)
    assert who(client) is None
    client.post('/auth/2fa/verify', data={'code': app_code.now()})
    assert who(client) == email


# ── Small routes that trusted whoever asked ────────────────────────────────

def test_a_notification_is_changed_only_by_the_person_it_is_for(real_app):
    flask_app, db = real_app
    from routes_notifications_v2 import create_notification
    mine, other = person(db), person(db)
    create_notification(db, user_email=mine, notif_type='announcement', title='T', message='M', link='')
    note = next(d for d in db.collection('notifications_v2').stream() if d.to_dict()['user_email'] == mine)
    left = lambda: db.collection('notifications_v2').document(note.id).get()
    stranger = signed_in(flask_app, other, 'Student')
    stranger.post('/notifications/api/mark-read', json={'ids': [note.id]})
    assert left().to_dict()['is_read'] is False
    assert stranger.delete(f'/notifications/api/{note.id}').status_code == 404 and left().exists
    owner = signed_in(flask_app, mine, 'Student')
    assert owner.post('/notifications/api/mark-read', json={'ids': [note.id]}).get_json()['marked'] == 1
    assert left().to_dict()['is_read'] is True
    assert owner.delete(f'/notifications/api/{note.id}').status_code == 200 and not left().exists


def test_the_matchmaker_gives_nobody_an_email(real_app, monkeypatch):
    flask_app, db = real_app
    import routes_matchmaker
    other = person(db, 'Participant', name='Somebody Else')
    asked = []
    monkeypatch.setitem(flask_app.config, 'FEATURE_MATCHMAKER', True)   # off unless asked for (UPG-14)
    monkeypatch.setitem(flask_app.config, 'GEMINI_API_KEY', 'k')
    monkeypatch.setattr(routes_matchmaker.services_gemini, 'ask',
                        lambda client, prompt, *a, **k: asked.append(prompt) or _raise())
    answer = signed_in(flask_app, person(db), 'Student').post(
        '/participant/matchmaker/api/match', json={'skills': ['Python'], 'interests': ['AI']})
    page = answer.get_data(as_text=True)
    assert answer.status_code == 200 and 'Somebody Else' in page
    assert other not in page and '@round.test' not in page
    assert asked and '@' not in asked[0] and 'Somebody Else' not in asked[0]


def _raise():
    raise RuntimeError('no answer')


def test_the_concierge_is_told_only_of_public_events(real_app, monkeypatch):
    flask_app, db = real_app
    import routes_ai_features
    an_event(db, title='Open To All 851')
    an_event(db, title='Secret Meeting 851', visibility='Private')
    an_event(db, title='Unfinished Draft 851', status='draft')
    asked = []
    monkeypatch.setattr(routes_ai_features, '_gemini_client', lambda: object())
    monkeypatch.setattr(routes_ai_features.services_gemini, 'ask',
                        lambda client, prompt, *a, **k: asked.append(prompt) or _raise())
    answer = flask_app.test_client().post('/ai/chatbot_advanced', json={'message': 'What is on?'})
    assert 'Open To All 851' in asked[0]
    assert 'Secret Meeting 851' not in asked[0] and 'Unfinished Draft 851' not in asked[0]
    assert answer.status_code == 503 and 'no answer' not in answer.get_data(as_text=True)


def a_coupon(db, event_id, **extra):
    code = f'C{uuid.uuid4().hex[:8].upper()}'
    db.collection('coupons').document(str(uuid.uuid4())).set({
        'code': code, 'event_id': event_id, 'discount_type': 'percentage', 'discount_value': 50,
        'max_uses': 5, 'current_uses': 0, 'is_active': True, **extra})
    return code


def test_only_the_events_staff_count_a_coupon_use_by_hand(real_app):
    flask_app, db = real_app
    owner = person(db, 'ClubSPOC')
    event_id = an_event(db, created_by=owner, spoc_email=owner, entry_fee=100)
    code = a_coupon(db, event_id)
    used = lambda: next(d.to_dict()['current_uses'] for d in db.collection('coupons').stream()
                        if d.to_dict()['code'] == code)
    body = {'code': code, 'event_id': event_id}
    assert signed_in(flask_app, person(db), 'Student').post('/coupons/apply', json=body).status_code == 403
    assert used() == 0
    assert signed_in(flask_app, owner, 'ClubSPOC').post('/coupons/apply', json=body).status_code == 200
    assert used() == 1


def test_a_coupon_question_with_odd_values_is_answered(real_app):
    flask_app, db = real_app
    event_id = an_event(db, entry_fee=100)
    client = signed_in(flask_app, person(db), 'Student')
    for body in ({'code': 5, 'event_id': event_id, 'original_amount': 'many'}, {'code': ['x'], 'event_id': event_id}):
        assert client.post('/coupons/validate', json=body).status_code in (200, 400)


# ── How much one request may send ──────────────────────────────────────────

MB = 1024 * 1024


def send_file_of(client, size, path='/login'):
    import io
    return client.post(path, data={'email': 'x@round.test', 'f': (io.BytesIO(b'0' * size), 'f.bin')},
                       content_type='multipart/form-data').status_code


def test_nobody_can_send_more_than_the_server_can_hold(real_app, monkeypatch):
    flask_app, db = real_app
    stranger = flask_app.test_client()
    text = stranger.post('/api/v1/auth/login', data=b'{"email":"' + b'a' * (9 * MB) + b'"}', content_type='application/json')
    assert text.status_code == 413 and 'too big' in text.get_data(as_text=True)
    assert send_file_of(stranger, 13 * MB) == 413
    import app as portal
    monkeypatch.setattr(portal, 'MOST_FILES', 14 * MB)     # 100 MB live
    student = signed_in(flask_app, person(db), 'Student')
    assert send_file_of(student, 15 * MB, '/website-feedback') == 413
    assert send_file_of(student, 13 * MB, '/website-feedback') != 413


def test_everyday_uploads_still_fit(real_app):
    flask_app, db = real_app
    assert send_file_of(flask_app.test_client(), 5 * MB) != 413
    people = b'{"message":"' + b'a' * (6 * MB) + b'"}'
    assert flask_app.test_client().post('/api/v1/auth/login', data=people, content_type='application/json').status_code == 400


def test_no_link_that_opens_something_is_written_to_the_log(real_app):
    from log_redact import redact
    flask_app, _ = real_app
    for rule in flask_app.url_map.iter_rules():
        if '<token>' in rule.rule or '<ticket_code_or_id>' in rule.rule:
            path = rule.rule.replace('<token>', 'SeCrEt.42').replace('<ticket_code_or_id>', 'SeCrEt.42')
            assert 'SeCrEt' not in redact(f'GET {path} HTTP/1.1'), rule.rule
    assert redact('GET /calendar/feed.ics?token=SeCrEt&x=1 HTTP/1.1') == 'GET /calendar/feed.ics?token=[redacted]&x=1 HTTP/1.1'
    assert redact('token=SeCrEt') == 'token=[redacted]'      # gunicorn logs the part after "?" alone
    for plain in ('/verify/SNPSU-2026-000001', '/events?q=token', '/ticket/abc', '/spoc/dashboard?page=2'):
        assert redact(plain) == plain


def test_the_api_sign_up_has_the_pages_password_rule(real_app):
    flask_app, db = real_app
    email = f'{uuid.uuid4().hex[:8]}@round.test'
    answer = flask_app.test_client().post('/api/v1/auth/register', json={
        'email': email, 'password': 'onlyletters', 'name': 'A'})
    assert answer.status_code == 400 and answer.get_json()['error'] == 'weak_password'
    assert not db.collection('users').document(email).get().exists


# ── Names typed by students, on the staff's pages ──────────────────────────

def test_a_teams_name_is_only_text_in_the_events_report(real_app, monkeypatch):
    flask_app, db = real_app
    import routes_spoc
    owner = person(db, 'ClubSPOC')
    event_id = an_event(db, created_by=owner, spoc_id=owner)
    a_registration(db, event_id, person(db), team_name='<form action=//evil.example>Log in</form>',
                   attendance='Present', scores={'j@round.test': {'total': 8, 'scores': {}}})
    client = signed_in(flask_app, owner, 'ClubSPOC')
    page = client.get(f'/spoc/ai_report/{event_id}')
    assert page.status_code == 200 and 'evil.example' in page.get_data(as_text=True)
    assert '<form action=//evil.example>' not in page.get_data(as_text=True)
    clean = routes_spoc._paragraphs_only('<p>Well <strong>done</strong></p><img src=//evil.example/x><p onclick="x()">a</p>')
    assert clean.startswith('<p>Well <strong>done</strong></p>&lt;img') and '<p onclick' not in clean


def test_a_form_label_cant_end_the_builders_script(real_app):
    flask_app, db = real_app
    owner = person(db, 'ClubSPOC')
    event_id = an_event(db, created_by=owner, spoc_email=owner)
    db.collection('event_forms').document(event_id).set({'event_id': event_id, 'title': 'F', 'fields': [
        {'id': 'q', 'type': 'text', 'label': '</script><b id=evil851>', 'required': False}]})
    page = signed_in(flask_app, owner, 'ClubSPOC').get(f'/forms/builder/{event_id}')
    text = page.get_data(as_text=True)
    assert page.status_code == 200 and 'evil851' in text and '</script><b id=evil851>' not in text


# ── Marks and results ──────────────────────────────────────────────────────

def test_an_assessment_is_handed_in_once(real_app):
    flask_app, db = real_app
    me, event_id = person(db), an_event(db)
    a_registration(db, event_id, me)
    client = signed_in(flask_app, me)
    mine = lambda: [d.to_dict() for d in db.collection('exam_attempts').where('user_email', '==', me).stream()]
    client.post(f'/exams/submit/{event_id}', data={'ans_q1': 'never opened'})
    assert mine() == []
    client.get(f'/exams/{event_id}')
    client.post(f'/exams/submit/{event_id}', data={'ans_q1': 'first'})
    client.post(f'/exams/submit/{event_id}', data={'ans_q1': 'looked up later'})
    assert [a['answers']['ans_q1'] for a in mine()] == ['first'] and mine()[0]['status'] == 'submitted'


def test_the_profile_shows_no_rank_before_the_results_are_out(real_app):
    flask_app, db = real_app
    me, event_id = person(db), an_event(db)
    a_registration(db, event_id, me, final_rank=7, attendance='Present')
    client = signed_in(flask_app, me)
    page = lambda: client.get('/profile/').get_data(as_text=True)
    assert '#7' not in page()
    db.collection('events').document(event_id).update({'results_published': True})
    assert '#7' in page()


# ── Uploaded pictures ──────────────────────────────────────────────────────

def _uploads():
    import routes_profile
    import services_certificate_assets
    import services_gallery
    import services_signatories
    import services_sports
    return {'avatar': routes_profile._square_webp, 'team logo': services_sports.logo_webp,
            'gallery': services_gallery.reencode, 'certificate picture': services_certificate_assets.prepared,
            'signature': services_signatories._opened}


@pytest.mark.parametrize('place', ['avatar', 'team logo', 'gallery', 'certificate picture', 'signature'])
def test_an_upload_cant_pick_the_picture_decoder(place, monkeypatch):
    """A file says itself what it is, so an upload could reach any decoder the
    library has; only the kinds the portal takes are tried."""
    import io

    from PIL import Image
    Image.init()
    tried = []
    for kind, (factory, accept) in list(Image.OPEN.items()):
        if kind in ('JPEG', 'PNG', 'WEBP'):
            continue
        monkeypatch.setitem(Image.OPEN, kind, (factory, lambda prefix, kind=kind: tried.append(kind) or False))
    with pytest.raises(Exception, match='(?i)jpg|png'):
        _uploads()[place](b'BM' + b'\0' * 200)
    assert tried == []
    out = io.BytesIO()
    Image.new('RGB', (300, 300), 'white').save(out, 'PNG')
    try:
        assert _uploads()[place](out.getvalue())
    except Exception as exc:       # a blank signature is refused as blank, not as unreadable
        assert place == 'signature' and 'PNG' not in str(exc)


def test_the_assistant_isnt_told_who_is_asking(real_app, monkeypatch):
    flask_app, db = real_app
    import zoho_zia
    me, event_id = person(db), an_event(db)
    a_registration(db, event_id, me, event_title='My Event 851')
    asked = []
    monkeypatch.setattr(zoho_zia, 'ask_zia_chatbot', lambda question, prompt: asked.append(prompt) or 'Hello')
    signed_in(flask_app, me).post('/chatbot/ask', json={'message': 'Am I registered?'})
    assert 'My Event 851' in asked[0] and me not in asked[0]


# ── The API takes only what makes sense ────────────────────────────────────

def test_the_api_profile_follows_the_profile_pages_rules(real_app):
    flask_app, db = real_app
    me = person(db, name='Before')
    headers = bearer(me)
    send = lambda **body: flask_app.test_client().put('/api/v1/users/me', json=body, headers=headers).status_code
    for wrong in ({'name': ' '}, {'name': {'a': 1}}, {'college': 'x' * 201}, {'phone': '12'}, {'phone': ['9876543210']}):
        assert send(**wrong) == 400, wrong
    assert db.collection('users').document(me).get().to_dict()['name'] == 'Before'
    assert send(name=' After ', phone='9876543210') == 200
    assert db.collection('users').document(me).get().to_dict()['name'] == 'After'


@pytest.mark.parametrize('path, body', [
    ('/api/v1/finance/checkout-preview', {'unit_price': 'ten'}),
    ('/api/v1/finance/checkout-preview', {'unit_price': 10, 'tax_percentage': 'nan'}),
    ('/api/v1/finance/convert', {'amount': [1]})])
def test_the_public_calculators_say_what_is_wrong(real_app, path, body):
    flask_app, _ = real_app
    assert flask_app.test_client().post(path, json=body).status_code == 400


# ── Certificates by a registration's id ────────────────────────────────────

def _checks(flask_app, reg_id):
    client = flask_app.test_client()
    return [client.get(f'/verify/{reg_id}{part}') for part in ('', '/preview', '/download')]


@pytest.mark.parametrize('reg', [{'attendance': 'Absent'}, {'attendance': 'Pending'}, {},
                                 {'attendance': 'Present', 'status': 'Cancelled'}])
def test_somebody_who_did_not_come_has_no_certificate(real_app, reg):
    flask_app, db = real_app
    event_id = an_event(db, status='completed', results_published=True)
    reg_id = a_registration(db, event_id, person(db), **{'lead_name': 'Not There', **reg})
    page, preview, pdf = _checks(flask_app, reg_id)
    assert (page.status_code, preview.status_code, pdf.status_code) == (400, 404, 404)
    assert 'Not There' not in preview.get_data(as_text=True) and pdf.mimetype != 'application/pdf'


def test_a_certificate_shows_a_place_only_once_the_results_are_out(real_app):
    import certificate_pdf
    flask_app, db = real_app
    event_id = an_event(db, status='completed')
    reg_id = a_registration(db, event_id, person(db), lead_name='Came Along', attendance='Present', final_rank=1,
                            final_score=97.25)

    def seen():
        page, preview, pdf = _checks(flask_app, reg_id)
        assert (page.status_code, preview.status_code, pdf.status_code) == (200, 200, 200)
        words = ' '.join(certificate_pdf.text_of(pdf.data).split())
        assert 'Came Along' in words
        return page.get_data(as_text=True), preview.get_data(as_text=True), words
    page, preview, words = seen()
    assert '1st place winner' not in page and '97.25' not in page + preview
    assert 'Rank 1' not in preview and 'Certificate of Participation' in words
    db.collection('events').document(event_id).update({'results_published': True})
    page, preview, words = seen()
    assert '1st place winner' in page and 'Rank 1' in preview and 'Certificate of Participation' not in words


# ── A project's links are web addresses ────────────────────────────────────

def test_a_projects_links_are_web_addresses(real_app):
    flask_app, db = real_app
    event_id = an_event(db, event_type='hackathon', results_published=True)
    lead = person(db)
    a_registration(db, event_id, lead, lead_name='Lead', team_name='Linkers')
    client = signed_in(flask_app, lead)
    form = {'project_title': 'Links', 'solution_overview': 'An idea', 'github_url': 'https://github.com/a/b'}
    client.post(f'/hackathon/submit/{event_id}', data={**form, 'demo_url': 'javascript:alert(1)'})
    sent = lambda: [d for d in db.collection('project_submissions').where('event_id', '==', event_id).stream()]
    assert sent() == []
    client.post(f'/hackathon/submit/{event_id}', data=form)
    (project,) = sent()
    assert project.to_dict()['github_url'] == 'https://github.com/a/b'
    db.collection('project_submissions').document(project.id).update({'github_url': 'javascript:alert(2)'})  # an earlier one
    for path in (f'/hackathon/project/{project.id}', f'/hackathon/pipeline/{event_id}'):
        answer = client.get(path)
        assert answer.status_code == 200 and 'Links' in answer.get_data(as_text=True), path
        assert 'javascript:alert' not in answer.get_data(as_text=True), path


def test_a_certificate_taken_back_isnt_shown_at_the_registrations_address(real_app):
    import services_certificate_changes as changes
    import services_certificates as certs
    flask_app, db = real_app
    event_id, lead = an_event(db, status='completed', results_published=True), person(db)
    reg_id = a_registration(db, event_id, lead, lead_name='Taken Back', attendance='Present')
    cert = certs.claim(event_id, {'person_key': certs.person_key(lead), 'email': lead, 'name': 'Taken Back', 'reg_id': reg_id,
                                  'cert_type': 'participation'}, {'event_title': 'Round'})
    assert [a.status_code for a in _checks(flask_app, reg_id)] == [200, 200, 200]
    changes.revoke(db, cert['number'], 'owner@round.test', 'Issued by mistake')
    page, preview, pdf = _checks(flask_app, reg_id)
    assert page.status_code == 302 and page.headers['Location'].endswith(f"/verify/{cert['number']}")
    assert (preview.status_code, pdf.status_code) == (404, 404)


def test_nothing_is_sent_to_an_assistant_that_isnt_set_up(monkeypatch):
    import types
    import zoho_zia
    sent = []
    answer = types.SimpleNamespace(status_code=200, json=lambda: {'response': 'Hello'})
    monkeypatch.setattr(zoho_zia, 'requests', types.SimpleNamespace(post=lambda *a, **k: sent.append(k) or answer))
    monkeypatch.setattr(zoho_zia, 'ZOHO_AUTH_TOKEN', '')
    for name in ('ZOHO_AUTH_TOKEN', 'CATALYST_AUTH_TOKEN'):
        monkeypatch.delenv(name, raising=False)
    assert zoho_zia.ask_zia_chatbot('When is my event?', 'my registrations') == '' and sent == []
    monkeypatch.setenv('ZOHO_AUTH_TOKEN', 'set-for-this-test')
    assert zoho_zia.ask_zia_chatbot('When is my event?') == 'Hello' and len(sent) == 1
