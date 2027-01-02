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
