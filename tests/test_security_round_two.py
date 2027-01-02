"""
tests/test_security_round_two.py — the findings of the security check (UPG-851)
built one by one: UPG-869 to UPG-883, on the real database layer.
"""
import uuid

import pytest

from tests.test_low_email_auth import low  # noqa: F401  (fixture: emails are kept, not sent)
from tests.test_security_round import PASSWORD, an_event, a_registration, bearer, person, signed_in  # noqa: F401


def _address(word='new'):
    return f'{word}-{uuid.uuid4().hex[:10]}@round.test'


# ── UPG-869: sign-ups leave emails for tickets and passwords ───────────────

def _sign_up(flask_app, **more):
    """A new account from the sign-up page; returns (its email, its browser)."""
    client, email = flask_app.test_client(), _address()
    client.post('/register', data={'name': 'New Student', 'usn': '', 'email': email, 'phone': '', 'password': PASSWORD,
                                   'privacy_consent': 'yes', **more})
    return email, client


def test_sign_ups_leave_emails_for_tickets_and_passwords(low, monkeypatch):  # noqa: F811
    import services_email_quota as quota
    import utils_email
    flask_app, db, sent = low['app'], low['db'], low['sent']
    monkeypatch.setattr(quota, 'today', lambda: '2998-02-03')             # a day of its own
    monkeypatch.setitem(flask_app.config, 'EMAIL_DAILY_LIMIT', 12)
    people = [_sign_up(flask_app) for _ in range(12)]                     # all from one network address
    links = [m['to'] for m in sent if 'Confirm your email' in m['subject']]
    assert links == [email for email, _ in people][:9]
    last, browser = people[-1]
    assert db.collection('users').document(last).get().to_dict()['email_check_not_sent'] is True
    db.collection('users').document(last).update({'email_check_sent_at': ''})
    assert 'tomorrow' in browser.post('/verify_email/resend', follow_redirects=True).get_data(as_text=True)
    with flask_app.app_context():
        for _ in range(3):                                                # the rest is for everybody else
            assert utils_email.send_password_reset_email(_address('old'), 'Old', 'https://round.test/x')
        assert not utils_email.send_password_reset_email(_address('old'), 'Old', 'https://round.test/x')
