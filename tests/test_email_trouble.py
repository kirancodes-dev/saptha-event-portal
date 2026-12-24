"""
tests/test_email_trouble.py — UPG-794. Every email service had refused its
password or key for two days before anybody noticed. The Super Admin's first
page now says so, "Forgot password" promises nobody an email meanwhile, and one
address that bounces or a full daily limit isn't mistaken for it.

The services' own answers are used: Gmail's sign-in and Brevo's web address are
replaced, never utils_email's functions.
"""
import os
import re
import smtplib
import urllib.error
import urllib.request
import uuid

import pytest

import services_email_quota as quota
import services_email_trouble as trouble
import utils_email
from routes_auth import RESET_REQUESTED_MESSAGE
from tests.test_integration_flow import _login, _unique, _user
from tests.test_low_email_auth import REAL_SEND, _flashes

BACKUP_KEY = 'BREVO_BACKUP_API_KEY'


class _Gmail:
    """smtplib.SMTP_SSL as Gmail answers it: `refuse` is the sign-in's answer, `bounce` the address's."""
    refuse = bounce = None
    sent = []

    def __init__(self, *a, **k):
        self.esmtp_features = {'auth': 'LOGIN PLAIN'}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def ehlo(self, *a):
        return 250, b'ok'

    def login(self, user, password):
        if _Gmail.refuse:
            raise smtplib.SMTPAuthenticationError(_Gmail.refuse, b'5.7.8 Username and Password not accepted')

    def send_message(self, msg):
        if _Gmail.bounce:
            raise smtplib.SMTPRecipientsRefused({msg['To']: (550, b'5.1.1 No such user')})
        _Gmail.sent.append(msg['To'])


@pytest.fixture
def mail(real_app, monkeypatch):
    """Gmail first and a backup Brevo account, both working, as on the live portal."""
    flask_app, db = real_app
    brevo = {'status': None, 'sent': []}

    class Answer:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=0):
        if brevo['status']:
            raise urllib.error.HTTPError(req.full_url, brevo['status'], 'refused', {}, None)
        brevo['sent'].append(req)
        return Answer()

    monkeypatch.setattr(utils_email, '_send', REAL_SEND)
    monkeypatch.setattr(smtplib, 'SMTP_SSL', _Gmail)
    monkeypatch.setattr(urllib.request, 'urlopen', urlopen)
    for name in ('BREVO_API_KEY', 'RESEND_API_KEY', 'MAIL_SERVER', 'MAIL_PORT'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('MAIL_USER', 'portal@example.com')
    monkeypatch.setenv('MAIL_PASS', uuid.uuid4().hex)            # made up when the test runs (UPG-93)
    monkeypatch.setenv(BACKUP_KEY, uuid.uuid4().hex)
    monkeypatch.setitem(flask_app.config, 'EMAIL_DAILY_LIMIT', 0)
    monkeypatch.setitem(flask_app.config, 'EMAIL_BACKUP_DAILY_LIMIT', 0)
    _Gmail.refuse, _Gmail.bounce = None, None
    _Gmail.sent.clear()
    forget = db.collection('settings').document('email_trouble')
    forget.delete()

    def send(to=None):
        with flask_app.app_context():
            return utils_email._send(to or f"{_unique('someone')}@test.edu", 'Hello', '<p>Hi</p>')

    def both_refuse():
        _Gmail.refuse, brevo['status'] = 535, 401

    admin_email = f"{_unique('chief')}@test.edu"
    _user(db, admin_email, 'SuperAdmin')
    yield {'app': flask_app, 'db': db, 'brevo': brevo, 'send': send, 'both_refuse': both_refuse,
           'admin': _login(flask_app, admin_email, 'SuperAdmin')}
    forget.delete()


def _first_page(mail):
    page = mail['admin'].get('/admin/dashboard')
    assert page.status_code == 200
    found = re.search(r'<section[^>]*aria-labelledby="email-trouble-h".*?</section>', page.get_data(as_text=True), re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', found.group(0))) if found else ''


def _forgot(mail, email):
    client = mail['app'].test_client()
    assert client.post('/forgot_password', data={'email': email}).status_code == 302
    return _flashes(client)


# ── 1. The Super Admin is told, and told when it is over ─────────────────────

def test_the_first_page_says_since_when_why_and_what_to_do_until_an_email_goes_out(mail):
    assert mail['send']() and _first_page(mail) == ''
    mail['both_refuse']()
    assert not mail['send']()
    kept = trouble.read(mail['db'])
    said = _first_page(mail)
    from services_activity import when_text
    assert f"Emails have not gone out since {when_text(kept['since'])}" in said
    assert 'Gmail refused the password, and the backup Brevo account refused its key' in said
    assert 'myaccount.google.com/apppasswords' in said and 'portal@example.com' in said
    assert 'sudo saptha set MAIL_PASS' in said and 'Send a test email' in said
    assert mail['app'].test_client().get('/').get_data(as_text=True).count('email-trouble-h') == 0

    # Refused again later: still since the first time. Neither secret is kept or shown
    assert not mail['send']()
    assert trouble.read(mail['db'])['since'] == kept['since']
    for secret in (os.environ['MAIL_PASS'], os.environ[BACKUP_KEY]):
        assert secret not in str(kept) and secret not in said

    _Gmail.refuse = None
    assert mail['send']()
    assert _first_page(mail) == '' and trouble.read(mail['db']) == {}


def test_the_test_email_takes_the_notice_away_through_the_backup_too(mail):
    mail['both_refuse']()
    assert mail['admin'].post('/diag/email').get_json()['sent'] is False
    assert _first_page(mail)
    assert 'email-trouble-h' in mail['admin'].get('/admin/system').get_data(as_text=True)
    mail['brevo']['status'] = None
    assert mail['admin'].post('/diag/email?via=backup').get_json()['sent'] is True
    assert _first_page(mail) == ''


@pytest.mark.parametrize('key', ['BREVO_API_KEY', 'RESEND_API_KEY'])
def test_the_other_main_services_name_their_own_key(mail, monkeypatch, key):
    import resend
    from resend.exceptions import InvalidApiKeyError

    def refuse(*a, **k):
        raise InvalidApiKeyError('API key is invalid', 'invalid_api_key', 403)
    monkeypatch.setattr(resend.Emails, 'send', refuse)
    for name in ('MAIL_USER', 'MAIL_PASS', BACKUP_KEY):
        monkeypatch.delenv(name)
    monkeypatch.setenv('MAIL_FROM', 'SapthaEvent <events@test.edu>')
    monkeypatch.setenv(key, uuid.uuid4().hex)
    mail['brevo']['status'] = 401
    assert not mail['send']()
    assert f'sudo saptha set {key}' in _first_page(mail)


# ── 2. "Forgot password" promises nothing, whoever asks ──────────────────────

def test_forgot_password_answers_every_address_alike_and_promises_no_email(mail, monkeypatch):
    known, unknown = f"{_unique('known')}@test.edu", f"{_unique('nobody')}@test.edu"
    _user(mail['db'], known, 'Participant')
    mail['both_refuse']()
    assert not mail['send']()
    answers = [_forgot(mail, known), _forgot(mail, unknown)]
    assert answers[0] == answers[1] and len(answers[0]) == 1
    said = answers[0][0]
    assert "Emails can't be sent right now" in said and "organiser" in said
    assert said != RESET_REQUESTED_MESSAGE and "sent a reset link" not in said
    assert 'login_link' not in mail['db'].collection('users').document(known).get().to_dict()

    # The support address is given when there is one
    import services_institution
    monkeypatch.setattr(services_institution, 'profile', lambda db: {'support_email': 'help@test.edu'})
    assert 'write to help@test.edu' in _forgot(mail, unknown)[0]

    # A new password was put in: it is tried again, before anything else was sent
    monkeypatch.setenv('MAIL_PASS', uuid.uuid4().hex)
    _Gmail.refuse = None
    assert _forgot(mail, known) == [RESET_REQUESTED_MESSAGE] and _Gmail.sent == [known]
    assert _first_page(mail) == ''


# ── 3. What isn't trouble ────────────────────────────────────────────────────

def test_one_address_that_bounces_raises_no_notice(mail):
    _Gmail.bounce, mail['brevo']['status'] = True, 400
    assert not mail['send']()
    assert _first_page(mail) == '' and not trouble.stopped(mail['db'])
    # Gmail's password is refused, but the backup only minds this one address
    _Gmail.bounce, _Gmail.refuse = None, 535
    assert not mail['send']()
    assert _first_page(mail) == ''


@pytest.mark.parametrize('code', [421, 454])
def test_gmail_asking_to_try_later_raises_no_notice(mail, monkeypatch, code):
    monkeypatch.delenv(BACKUP_KEY)
    _Gmail.refuse = code
    assert not mail['send']()
    assert _first_page(mail) == ''


def test_a_full_daily_limit_raises_no_notice(mail, monkeypatch):
    monkeypatch.setitem(mail['app'].config, 'EMAIL_DAILY_LIMIT', 1)
    monkeypatch.setitem(mail['app'].config, 'EMAIL_BACKUP_DAILY_LIMIT', 1)
    monkeypatch.setattr(quota, 'reserve', lambda n=1, account='main': False)
    monkeypatch.setattr(quota, 'has_room', lambda n=1, account='main': False)
    assert not mail['send']()
    assert _first_page(mail) == '' and not trouble.stopped(mail['db'])


def test_a_refused_password_with_the_backup_full_is_told_until_the_backup_has_room(mail, monkeypatch):
    room = {'backup': False}
    monkeypatch.setattr(quota, 'reserve', lambda n=1, account='main': room.get(account, True))
    monkeypatch.setattr(quota, 'has_room', lambda n=1, account='main': room.get(account, True))
    _Gmail.refuse = 535
    assert not mail['send']()
    assert 'Gmail refused the password.' in _first_page(mail)
    with mail['app'].app_context():
        assert trouble.stopped(mail['db'])
        room['backup'] = True          # the next day
        assert not trouble.stopped(mail['db'])


def test_a_database_that_fails_never_stops_an_email(mail, monkeypatch):
    def broken(db):
        raise RuntimeError('no database')
    monkeypatch.setattr(trouble, '_ref', broken)
    assert mail['send']()
    mail['both_refuse']()
    assert mail['send']() is False
    with mail['app'].app_context():
        assert not trouble.stopped(mail['db']) and trouble.notice(mail['db']) == {}
