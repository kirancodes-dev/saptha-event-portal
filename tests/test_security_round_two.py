"""
tests/test_security_round_two.py — the findings of the security check (UPG-851)
built one by one: UPG-869 to UPG-883, on the real database layer.
"""
import os
import uuid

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


# ── UPG-872: no script makes an account with a password written in the code ─

def _init_zoho(tmp_path, *args, **env):
    import subprocess
    import sys
    made = tmp_path / 'made.db'
    run = subprocess.run([sys.executable, 'init_zoho_db.py', *args], capture_output=True, text=True, timeout=120,
                         env=dict(os.environ, **{'DATABASE_URL': f'sqlite:///{made}', 'FLASK_ENV': 'development',
                                                 'CLOUD_SQL_INSTANCE': '', 'SUPER_ADMIN_EMAIL': 'boss@round.test',
                                                 'SUPER_ADMIN_PASS': '', **env}))
    return run, made


def test_the_zoho_script_makes_no_admin_without_a_password(tmp_path):
    import sqlite3
    from werkzeug.security import check_password_hash
    for password in ('', 'short1'):
        run, made = _init_zoho(tmp_path, SUPER_ADMIN_PASS=password)
        assert run.returncode == 1 and 'SUPER_ADMIN_PASS' in run.stderr and not made.exists()
    run, made = _init_zoho(tmp_path, SUPER_ADMIN_PASS=PASSWORD)
    assert run.returncode == 0, run.stderr[-800:]
    with sqlite3.connect(made) as conn:
        [(kept,)] = conn.execute('SELECT "passwordHash" FROM users WHERE id = ?', ('boss@round.test',))
    assert check_password_hash(kept, PASSWORD)


def test_the_zoho_script_refuses_a_production_database_named_on_the_command_line(tmp_path):
    run, made = _init_zoho(tmp_path, 'postgresql://user@prod-host.example/db', SUPER_ADMIN_PASS=PASSWORD)
    assert run.returncode == 3 and 'prod-host.example' in run.stderr and not made.exists()


def test_no_password_setting_falls_back_to_one_in_the_code():
    """environ.get('SOME_PASSWORD', 'a value') in any file that runs with the portal or sets it up."""
    import ast
    import glob
    found = []
    for path in glob.glob('*.py') + glob.glob('seeds/*.py') + glob.glob('deploy/**/*.py', recursive=True):
        with open(path, encoding='utf-8') as f:
            tree = ast.parse(f.read())
        for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call) and len(n.args) == 2):
            name, given = call.args
            if (getattr(call.func, 'attr', getattr(call.func, 'id', '')) in ('get', 'getenv', '_env')
                    and isinstance(name, ast.Constant) and isinstance(name.value, str) and 'PASS' in name.value.upper()
                    and isinstance(given, ast.Constant) and isinstance(given.value, str) and given.value):
                found.append(f'{path}:{call.lineno} {name.value}')
    assert found == []
