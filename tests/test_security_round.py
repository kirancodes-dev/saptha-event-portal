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
