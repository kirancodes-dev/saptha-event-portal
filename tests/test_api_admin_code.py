"""
tests/test_api_admin_code.py — UPG-512 (decision D-15) on the real database
layer: an admin's API login takes a password and then a code emailed to the
account; other roles log in as before. Also UPG-522 for the API: a self
sign-up gets no token until it confirms its email.
"""
import re

import pytest

import utils_email
from tests.test_integration_flow import PASSWORD, _unique, _user


@pytest.fixture
def mails(monkeypatch):
    sent = []
    monkeypatch.setattr(utils_email, '_send',
                        lambda to, subject, html, *a, **k: sent.append({'to': to, 'html': html}) or True)
    return sent


def _code(mails):
    return re.search(r'>(\d{6})<', mails[-1]['html']).group(1)


def _start(client, email, role='SuperAdmin'):
    return client.post('/api/v1/auth/login', json={'email': email, 'password': PASSWORD, 'role': role})


def test_a_super_admin_needs_the_emailed_code(real_app, mails):
    flask_app, db = real_app
    admin = f"{_unique('apiadmin')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    c = flask_app.test_client()
    first = _start(c, admin).get_json()['data']
    assert first['needs_code'] is True and 'tokens' not in first
    assert [m['to'] for m in mails] == [admin]
    assert _code(mails) not in str(db.collection('users').document(admin).get().to_dict())  # stored hashed
    done = c.post('/api/v1/auth/login/code', json={'challenge': first['challenge'], 'code': _code(mails)})
    assert done.status_code == 200 and done.get_json()['data']['tokens']['access_token']
    # A code works once
    again = c.post('/api/v1/auth/login/code', json={'challenge': first['challenge'], 'code': _code(mails)})
    assert again.status_code == 401


def test_wrong_codes_stop_after_five_tries_and_only_the_newest_code_works(real_app, mails):
    flask_app, db = real_app
    admin = f"{_unique('apiadmin')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    c = flask_app.test_client()
    old = _start(c, admin).get_json()['data']['challenge']
    old_code = _code(mails)
    new = _start(c, admin).get_json()['data']['challenge']
    assert c.post('/api/v1/auth/login/code', json={'challenge': old, 'code': old_code}).status_code == 401
    wrong = '000000' if _code(mails) != '000000' else '111111'
    errors = [c.post('/api/v1/auth/login/code', json={'challenge': new, 'code': wrong}).get_json()['error']
              for _ in range(5)]
    assert errors == ['wrong_code'] * 4 + ['too_many_tries']
    # Even the right code is refused now
    right = c.post('/api/v1/auth/login/code', json={'challenge': new, 'code': _code(mails)})
    assert right.status_code == 401 and right.get_json()['error'] == 'too_many_tries'
    # A made-up challenge goes nowhere
    assert c.post('/api/v1/auth/login/code', json={'challenge': 'x', 'code': '123456'}).status_code == 401


def test_other_roles_log_in_with_a_password_as_before(real_app, mails):
    flask_app, db = real_app
    student = f"{_unique('apistu')}@test.edu"
    _user(db, student, 'Student')
    resp = _start(flask_app.test_client(), student, 'Student')
    assert resp.status_code == 200 and resp.get_json()['data']['tokens']['access_token'] and mails == []
    # ... and a student can't use the code step to get tokens
    assert flask_app.test_client().post('/api/v1/auth/login/code',
                                        json={'challenge': '', 'code': ''}).status_code == 401


def test_api_sign_up_waits_for_the_email_link(real_app, mails):
    flask_app, db = real_app
    email = f"{_unique('apisignup')}@test.edu"
    c = flask_app.test_client()
    resp = c.post('/api/v1/auth/register', json={'email': email, 'password': 'Brand-new-pass-42', 'name': 'New'})
    body = resp.get_json()['data']
    assert resp.status_code == 201 and 'tokens' not in body and body['email_check'] == 'sent'
    assert [m['to'] for m in mails] == [email]
    login = c.post('/api/v1/auth/login', json={'email': email, 'password': 'Brand-new-pass-42', 'role': 'Student'})
    assert login.status_code == 403 and login.get_json()['error'] == 'email_check_pending'
    link = re.search(r'/verify_email/[^"<\s]+', mails[-1]['html']).group(0)
    c.get(link)
    login = c.post('/api/v1/auth/login', json={'email': email, 'password': 'Brand-new-pass-42', 'role': 'Student'})
    assert login.status_code == 200 and login.get_json()['data']['tokens']['access_token']
