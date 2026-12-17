"""
tests/test_logout_from_other_sites.py — UPG-521 (QA Q-40) on the real database
layer: a link or image on another site can't log someone out or make
/diag/email send mail. Logout from SapthaEvent's own pages works as before.
"""
import utils_email
from tests.test_email_backup import backup  # noqa: F401  (fixture)
from tests.test_integration_flow import _login, _unique, _user
from tests.test_low_email_auth import low  # noqa: F401  (fixture)

OTHER_SITE = {'Sec-Fetch-Site': 'cross-site', 'Referer': 'https://evil.example/page'}


def test_a_logout_link_on_another_site_asks_first(real_app):
    flask_app, db = real_app
    email = f"{_unique('logout')}@test.edu"
    _user(db, email, 'Student')
    client = _login(flask_app, email, 'Student')

    page = client.get('/logout', headers=OTHER_SITE)
    assert page.status_code == 200 and b'data-logout-confirm' in page.data
    with client.session_transaction() as s:
        assert s.get('user_id') == email                       # still signed in
    # A Referer from another site alone counts too
    assert b'data-logout-confirm' in client.get('/logout', headers={'Referer': 'https://evil.example/'}).data

    # The button on the confirm page logs out
    assert client.post('/logout').status_code == 302
    with client.session_transaction() as s:
        assert 'user_id' not in s


def test_logout_from_sapthaevent_still_works_in_one_click(real_app):
    flask_app, db = real_app
    for headers in ({}, {'Sec-Fetch-Site': 'same-origin', 'Referer': 'http://localhost/events'},
                    {'Sec-Fetch-Site': 'none'}):
        email = f"{_unique('logout')}@test.edu"
        _user(db, email, 'Student')
        client = _login(flask_app, email, 'Student')
        assert client.get('/logout', headers=headers).status_code == 302
        with client.session_transaction() as s:
            assert 'user_id' not in s
    # Signed out already: a link from anywhere just goes home
    assert flask_app.test_client().get('/logout', headers=OTHER_SITE).status_code == 302


def test_the_email_diagnostic_sends_nothing_from_another_site(backup, monkeypatch):  # noqa: F811
    flask_app, db = backup['app'], backup['db']
    admin = f"{_unique('diagadmin')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    client = flask_app.test_client()
    client.post('/login', data={'role': 'SuperAdmin', 'email': admin, 'password': 'Str0ng!Pass#1',
                                'secret_key': flask_app.config.get('MASTER_SECRET_KEY', '')})
    out = client.get('/diag/email?to=check@test.edu', headers=OTHER_SITE).get_json()
    assert out['sent'] is False and 'Not sent' in out['error'] and backup['sent'] == []
    # From SapthaEvent's own page, or by POST, it sends
    assert client.get('/diag/email?to=check@test.edu',
                      headers={'Sec-Fetch-Site': 'same-origin'}).get_json()['sent'] is True
    assert client.post('/diag/email?to=check2@test.edu').get_json()['sent'] is True
    assert [m['to'] for m in backup['sent']] == ['check@test.edu', 'check2@test.edu']
    # Others still get 403 either way
    assert flask_app.test_client().post('/diag/email?to=x@test.edu').status_code == 403
    assert utils_email.LAST_EMAIL_ERROR == ''
