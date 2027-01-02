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


# ── UPG-871: a USN somebody else holds can't be taken ──────────────────────

def _usn():
    return f'1SN{uuid.uuid4().int % 90 + 10}CS{uuid.uuid4().hex[:6]}'.upper()


def _user(db, email):
    return db.collection('users').document(email).get().to_dict() or {}


def _confirm(flask_app, db, email):
    import services_email_check as check
    with flask_app.app_context():
        token = check.make_token(email, _user(db, email)['email_check_sent_at'])
    return flask_app.test_client().get(f'/verify_email/{token}', follow_redirects=True).get_data(as_text=True)


def test_a_usn_somebody_else_holds_can_not_be_taken(low):  # noqa: F811
    flask_app, db, usn = low['app'], low['db'], _usn()
    owner = person(db, usn=usn, name='Olivia Owner')
    # signing up: the form says what to do, not whose it is, and goes on without a USN
    email, browser = _sign_up(flask_app, usn=f' {usn.lower()} ')
    assert not _user(db, email)
    page = browser.get('/register').get_data(as_text=True)
    assert 'already uses this USN' in page and owner not in page and 'Olivia' not in page
    usn_box = page.split('id="usnInput"')[1].split('>')[0]
    assert 'required' not in usn_box and 'aria-invalid' in usn_box
    assert _user(db, _sign_up(flask_app, usn='')[0])['usn'] == ''
    # the profile page and the app
    other = person(db, usn=_usn(), name='Oscar Other')
    told = signed_in(flask_app, other, 'Student').post(
        '/profile/update', data={'name': 'New Name', 'phone': '', 'usn': usn}, follow_redirects=True).get_data(as_text=True)
    assert 'already uses this USN' in told and owner not in told
    with flask_app.app_context():
        answer = flask_app.test_client().put('/api/v1/users/me', json={'usn': usn}, headers=bearer(other, 'Student'))
    assert answer.status_code == 409 and answer.get_json()['error'] == 'usn_taken'
    assert _user(db, other)['usn'] != usn and _user(db, other)['name'] == 'Oscar Other'
    # one's own stays one's own, and a word that is no USN belongs to nobody
    own = signed_in(flask_app, owner, 'Student')
    own.post('/profile/update', data={'name': 'Olivia New', 'phone': '', 'usn': usn})
    assert _user(db, owner)['name'] == 'Olivia New'
    for email in (owner, other):
        db.collection('users').document(email).update({'usn': 'NA'})
    assert _user(db, _sign_up(flask_app, usn='na')[0])['usn'] == 'NA'


def test_an_unproved_sign_up_keeps_no_usn_from_its_owner(low):  # noqa: F811
    """Students may sign up before the roster is there; the roster's student has the USN in the end."""
    import services_roster as roster
    flask_app, db, usn, early = low['app'], low['db'], _usn(), _usn()
    first, _ = _sign_up(flask_app, usn=early)
    assert 'Email confirmed' in _confirm(flask_app, db, first) and _user(db, first)['usn'] == early
    stranger, _ = _sign_up(flask_app, usn=usn)                            # not confirmed
    assert _user(db, stranger)['usn'] == usn
    with flask_app.app_context():
        student = _address('roster')
        checked = roster.check(db, f'email,name,usn\n{student},Ravi Roster,{usn}\n{first},,{early}\n')
        assert [row['problems'] for row in checked['rows']] == [[], []]
        roster.apply(db, checked, 'admin@round.test')
    assert _user(db, student)['usn'] == usn
    assert 'taken off your profile' in _confirm(flask_app, db, stranger)
    assert _user(db, stranger)['usn'] == '' and _user(db, stranger)['email_verified'] is True
    assert _user(db, student)['usn'] == usn


# ── UPG-873: judge matching tells the AI no names and addresses ────────────

def _a_match(db):
    spoc = person(db, role='ClubSPOC')
    judges = [{'name': 'Judith Jacob', 'email': person(db, role='Judge', expertise='Robotics'), 'role': 'Judge'},
              {'name': 'Jonas Jain', 'email': person(db, role='Judge', expertise='Biology'), 'role': 'Judge'}]
    event = an_event(db, created_by=spoc, spoc_email=spoc, status='registration_open', staff=judges)
    entries = [
        {'team_name': 'The Rangers', 'lead_name': 'Lena Lead', 'form_answers': {
            'project_title': 'Rover by Lena Lead', 'domain': 'Robots',
            'abstract': 'Write to lena.private@round.test or +91 98765 43210 about T5 models'}},
        {'team_name': 'Individual', 'lead_name': 'Solo Sam'},
        {'team_name': 'Cell Savers', 'lead_name': 'Cara Cell', 'form_answers': {'project_title': 'Cells'}}]
    for entry in entries:
        a_registration(db, event, _address('lead'), status='confirmed', **entry)
    kept = {d.to_dict()['lead_name']: d.id for d in db.collection('registrations').where('event_id', '==', event).stream()}
    return spoc, event, judges, [kept[e['lead_name']] for e in entries]


def _people_in(text, judges):
    return [w for w in ('Judith', 'Jonas', 'Lena', 'Solo', 'Cara', 'Rangers', 'Savers', '@', '98765',
                        *(j['email'] for j in judges)) if w in text]


def test_judge_matching_sends_the_ai_codes_and_no_people(real_app, monkeypatch):
    import json

    import routes_ai_matching as matching
    import services_gemini
    import zoho_zia
    flask_app, db = real_app
    spoc, event, judges, regs = _a_match(db)
    asked = []

    def gemini(client, prompt, **_):
        asked.append(prompt)
        answer = {'matches': [
            {'judge': 'J1', 'assigned_teams': [{'team': 'Team-1', 'match_reason': 'J1 knows robots, as Team-1 needs', 'confidence': 90},
                                               {'team': 'Team-1', 'confidence': 90}, {'team': 'Team-99', 'confidence': 90}]},
            {'judge': 'J9', 'assigned_teams': [{'team': 'Team-2', 'confidence': 99}]}],
            'overall_reasoning': 'J1 got Team-1, which uses T5'}
        return type('Answer', (), {'text': '```json\n' + json.dumps(answer) + '\n```'})()
    monkeypatch.setattr(matching, '_ai_configured', lambda: True)
    monkeypatch.setattr(matching, '_gemini_client', lambda: None)
    monkeypatch.setattr(services_gemini, 'ask', gemini)
    monkeypatch.setattr(zoho_zia, 'call_quickml_llm', lambda **k: asked.append(k['prompt']))
    browser = signed_in(flask_app, spoc, 'ClubSPOC')
    answer = browser.post(f'/ai/match_judges/{event}')
    assert answer.status_code == 200, answer.get_json()
    plan = answer.get_json()['plan']
    assert len(asked) == 2 and [_people_in(text, judges) for text in asked] == [[], []]
    assert 'Robotics' in asked[1] and 'about T5 models' in asked[1] and not any(r in t for r in regs for t in asked)
    # the plan is as before: the judges' and teams' own names, each entry once
    first = next(t for m in plan['matches'] for t in m['assigned_teams'] if t['confidence'] == 90)
    names = dict(zip(regs, ('The Rangers', 'Solo Sam', 'Cell Savers')))
    assert all(names[t['reg_id']] == t['team_name'] for m in plan['matches'] for t in m['assigned_teams'])
    assert first['team_name'] in first['match_reason']
    assert plan['overall_reasoning'].endswith('which uses T5') and 'Judith Jacob' in first['match_reason']
    assert sorted(t['reg_id'] for m in plan['matches'] for t in m['assigned_teams']) == sorted(regs)
    assert {m['judge_email']: m['judge_name'] for m in plan['matches']} == {j['email']: j['name'] for j in judges}
    assert plan['unmatched_count'] == 2 and plan['avg_confidence'] == 90
    assert db.collection('events').document(event).get().to_dict()['ai_match_plan']['matches'] == plan['matches']
    # Zoho's answer, when it gives one, is read the same way, and Gemini isn't asked
    del asked[:]
    monkeypatch.setattr(zoho_zia, 'call_quickml_llm', lambda **k: json.dumps({'matches': [
        {'judge': 'J2', 'team': f'Team-{n}', 'reasoning': 'fits', 'confidence_score': 0.8} for n in (1, 2, 3)]}))
    plan = browser.post(f'/ai/match_judges/{event}').get_json()['plan']
    assert asked == [] and plan['avg_confidence'] == 80 and [m['judge_name'] for m in plan['matches']] == ['Jonas Jain']
    # nothing usable: said so, and the plan that is there stays
    monkeypatch.setattr(zoho_zia, 'call_quickml_llm', lambda **k: None)
    monkeypatch.setattr(services_gemini, 'ask', lambda *a, **k: type('Answer', (), {'text': '{"matches": []}'})())
    assert 'unreadable' in browser.post(f'/ai/match_judges/{event}').get_json()['message']
    assert db.collection('events').document(event).get().to_dict()['ai_match_plan']['avg_confidence'] == 80
