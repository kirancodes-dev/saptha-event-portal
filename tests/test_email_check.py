"""UPG-522 (QA Q-47, D-23): a self sign-up proves its email before it sees
anything tied to that address, such as certificates issued to it."""
import re

import pytest

import utils_email
from tests.test_integration_flow import _create_event, _login, _unique, _user

PASSWORD = 'NewPass#2026x'


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html, *a, **k: sent.append((to, subject, html)) or True)
    return sent


def _usn(email):
    """Everybody has a USN of their own (UPG-871)."""
    return '1sn24cs' + email.split('@')[0].rsplit('-', 1)[-1]


def _sign_up(flask_app, email):
    c = flask_app.test_client()
    r = c.post('/register', data={'name': 'Asha K', 'email': email, 'password': PASSWORD,
                                  'privacy_consent': 'yes', 'usn': _usn(email), 'phone': '9876500010'})
    assert r.headers['Location'] == '/participant/dashboard'
    return c


def _link(outbox, email):
    html = [h for to, s, h in outbox if to == email and 'Confirm your email' in s][-1]
    return re.search(r'href="[^"]*(/verify_email/[^"]+)"', html).group(1)


def test_sign_up_sends_a_link_and_waits_for_it(real_app, outbox):
    flask_app, db = real_app
    email = f"{_unique('asha')}@test.edu"
    # A certificate was issued to this address before anyone signed up with it
    db.collection('certificates').document(_unique('cert')).set(
        {'email': email, 'user_email': email, 'recipient_email': email, 'event_title': 'Robo Wars',
         'certificate_type': 'winner', 'name': 'The real Asha'})
    c = _sign_up(flask_app, email)
    user = db.collection('users').document(email).get().to_dict()
    assert user['email_check_pending'] is True and user['email_verified'] is False
    assert any(to == email for to, _s, _h in outbox)

    page = c.get('/participant/dashboard').get_data(as_text=True)
    assert 'data-email-check' in page and email in page
    for path in ('/certificates/mine', '/participant/transcript', '/profile/', '/participant/my_events'):
        resp = c.get(path)
        assert b'data-email-check' in resp.data or resp.status_code in (302, 404), path
        assert b'Robo Wars' not in resp.data and b'The real Asha' not in resp.data, path
    # The public pages and their own profile still work
    assert c.get('/events').status_code == 200
    assert c.post('/profile/update', data={'name': 'Asha K', 'phone': '9876500011',
                                           'usn': _usn(email)}).status_code == 302
    # The API refuses too
    assert c.get('/api/v1/users/me', headers={'Accept': 'application/json'}).status_code in (401, 403)


def test_registering_waits_for_the_link_then_works(real_app, outbox):
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    eid = _create_event(_login(flask_app, spoc, 'ClubSPOC'), db, _unique('Open quiz'), '2031-06-01', team=False)
    email = f"{_unique('asha')}@test.edu"
    c = _sign_up(flask_app, email)
    assert c.get(f'/forms/register/{eid}').status_code == 200        # reading the form is fine
    for path in (f'/forms/register/{eid}', f'/forms/submit/{eid}'):
        resp = c.post(path, data={'privacy_consent': 'yes', 'email': email, 'full_name': 'Asha K'})
        assert resp.status_code == 302 and resp.headers['Location'].endswith('/verify_email'), path
    assert not [d for d in db.collection('registrations').where('event_id', '==', eid).stream()]

    resp = c.get(_link(outbox, email))
    assert resp.status_code == 302 and '/verify_email' not in resp.headers['Location']
    user = db.collection('users').document(email).get().to_dict()
    assert user['email_check_pending'] is False and user['email_verified'] is True
    assert b'data-email-check' not in c.get('/participant/dashboard').data
    assert c.get('/certificates/mine').status_code == 200


def test_only_the_newest_link_works_and_resend_is_limited(real_app, outbox):
    flask_app, db = real_app
    email = f"{_unique('asha')}@test.edu"
    c = _sign_up(flask_app, email)
    first = _link(outbox, email)
    # Straight away: one a minute
    c.post('/verify_email/resend')
    assert len([1 for to, s, _h in outbox if to == email]) == 1
    db.collection('users').document(email).update({'email_check_sent_at': '2020-01-01T00:00:00+00:00'})
    c.post('/verify_email/resend')
    second = _link(outbox, email)
    assert first != second
    c.get(first)
    assert db.collection('users').document(email).get().to_dict()['email_check_pending'] is True
    c.get('/verify_email/not-a-real-token')
    assert db.collection('users').document(email).get().to_dict()['email_check_pending'] is True
    c.get(second)
    assert db.collection('users').document(email).get().to_dict()['email_check_pending'] is False


def test_link_tokens_stay_out_of_the_logs():
    from log_redact import redact
    assert redact('GET /verify_email/abc.def.ghi') == 'GET /verify_email/[redacted]'


def test_other_accounts_are_untouched(real_app):
    flask_app, db = real_app
    email = f"{_unique('stu')}@test.edu"
    _user(db, email, 'Student')                 # made by an organiser or import: no email check
    c = _login(flask_app, email, 'Student')
    assert b'data-email-check' not in c.get('/participant/dashboard').data
    assert c.get('/certificates/mine').status_code == 200
