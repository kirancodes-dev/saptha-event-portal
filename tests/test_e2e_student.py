"""
QA (student/visitor area): end-to-end flows on the real SQL database layer,
through the same routes the screens use. Run: python -m pytest -o addopts="" -q tests/test_e2e_student.py

Tests marked xfail(strict=True) assert the CORRECT behaviour for a bug found
in QA; they turn into failures (XPASS strict) once the bug is fixed, so the
marker can then be removed.
"""
import datetime
import re

import pytest

# The repo's conftest sets the throwaway DB and blank credentials before the
# app is imported; it isn't auto-loaded from this folder, so import it first.
from tests.test_integration_flow import _create_event, _login, _unique, _user


def _student(db, flask_app, name='Stu Dent'):
    email = f"{_unique('stu')}@test.edu"
    _user(db, email, 'Student', name=name)
    return email, _login(flask_app, email, 'Student')


def _spoc(db, flask_app):
    email = f"{_unique('spoc')}@test.edu"
    _user(db, email, 'ClubSPOC')
    return email, _login(flask_app, email, 'ClubSPOC')


def _future(days=10):
    return (datetime.date.today() + datetime.timedelta(days=days)).isoformat()


def _regs(db, event_id, email=None):
    out = []
    for d in db.collection('registrations').where('event_id', '==', event_id).stream():
        r = d.to_dict() or {}
        if email is None or r.get('lead_email') == email:
            out.append((d.id, r))
    return out


def _count(db, event_id):
    return int(db.collection('events').document(event_id).get().to_dict().get('registration_count') or 0)


def _register(client, event_id, email, name='Stu Dent', **extra):
    data = {'privacy_consent': 'yes', 'full_name': name, 'email': email, 'phone': '9876543210',
            'usn': '1SN24CS100'}
    data.update(extra)
    return client.post(f'/forms/submit/{event_id}', data=data)


def _flash(client):
    with client.session_transaction() as sess:
        return ' '.join(str(m) for _, m in sess.get('_flashes', []))


# ─────────────────────────────── passing flows ───────────────────────────────

def test_signup_login_profile_and_password_change(real_app):
    flask_app, db = real_app
    email = f"{_unique('new')}@test.edu"
    c = flask_app.test_client()
    # weak password and missing consent are refused
    assert c.post('/register', data={'name': 'New Kid', 'email': email, 'password': 'abc',
                                     'privacy_consent': 'yes'}).headers['Location'] == '/register'
    assert c.post('/register', data={'name': 'New Kid', 'email': email,
                                     'password': 'NewPass#2026x'}).headers['Location'] == '/register'
    assert not db.collection('users').document(email).get().exists
    r = c.post('/register', data={'name': 'New Kid', 'email': email.upper(), 'password': 'NewPass#2026x',
                                  'privacy_consent': 'yes', 'usn': '1sn24cs001', 'phone': '9876500001'})
    assert r.headers['Location'] == '/participant/dashboard'
    assert c.get('/participant/dashboard').status_code == 200
    user = db.collection('users').document(email).get().to_dict()
    assert user['name'] == 'New Kid' and user['usn'] == '1SN24CS001'

    c.get('/logout')
    assert c.get('/participant/dashboard').status_code == 302
    bad = c.post('/login', data={'role': 'Student', 'email': email, 'password': 'wrong'})
    assert bad.headers['Location'] == '/login'

    c = flask_app.test_client()
    ok = c.post('/login', data={'role': 'Student', 'email': email, 'password': 'NewPass#2026x'})
    assert ok.headers['Location'] == '/participant/dashboard'
    assert c.post('/profile/update', data={'name': 'Renamed Kid', 'phone': '9876500002',
                                           'usn': '1sn24cs002'}).status_code == 302
    user = db.collection('users').document(email).get().to_dict()
    assert (user['name'], user['phone'], user['usn']) == ('Renamed Kid', '9876500002', '1SN24CS002')
    assert c.post('/profile/security', data={'current_password': 'nope', 'new_password': 'Next#2026xx',
                                             'confirm_password': 'Next#2026xx'}).status_code == 302
    assert c.post('/profile/security', data={'current_password': 'NewPass#2026x', 'new_password': 'Next#2026xx',
                                             'confirm_password': 'Next#2026xx'}).status_code == 302
    c2 = flask_app.test_client()
    assert c2.post('/login', data={'role': 'Student', 'email': email,
                                   'password': 'Next#2026xx'}).headers['Location'] == '/participant/dashboard'


def test_public_pages_and_event_search(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    title = _unique('Searchable Workshop')
    event_id = _create_event(spoc, db, title, _future(), fee=0, team=False)
    anon = flask_app.test_client()
    for path in ('/', '/events', '/login', '/register', '/forgot_password', '/verify',
                 f'/event/{event_id}', f'/forms/register/{event_id}', f'/tournament/fixtures/{event_id}'):
        assert anon.get(path).status_code == 200, path
    assert title in anon.get('/events?q=' + title.split('-')[-1]).get_data(as_text=True)
    assert title not in anon.get('/events?q=zzzz-nothing-matches').get_data(as_text=True)
    assert anon.get('/event/no-such-event').status_code == 404
    assert anon.get('/participant/dashboard').status_code == 302


def test_solo_registration_ticket_and_cancel(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Solo Seminar'), _future(), fee=0, team=False)
    email, c = _student(db, flask_app)
    before = _count(db, event_id)

    # a logged-in student always registers as themselves, whatever email is typed
    r = _register(c, event_id, 'someone.else@test.edu', submission_id='sub-1')
    assert r.status_code == 302
    regs = _regs(db, event_id)
    assert [x[1]['lead_email'] for x in regs] == [email]
    assert _count(db, event_id) == before + 1
    # the same form sent twice registers once
    _register(c, event_id, email, submission_id='sub-1')
    _register(c, event_id, email, submission_id='sub-2')
    assert len(_regs(db, event_id)) == 1

    reg_id, reg = regs[0]
    assert reg['status'].lower() == 'confirmed'
    page = c.get(f'/ticket/{reg_id}')
    assert page.status_code == 200 and 'Stu Dent' in page.get_data(as_text=True)
    for path in ('/participant/dashboard', '/participant/my_events', '/certificates/mine', '/notifications/feed'):
        assert c.get(path).status_code == 200, path

    assert c.post(f'/participant/cancel/{reg_id}').status_code == 302
    assert db.collection('registrations').document(reg_id).get().to_dict()['status'].lower() == 'cancelled'
    assert _count(db, event_id) == before


def test_team_registration_size_rules_member_confirm_and_join(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Team Quiz'), _future(), fee=0, team=True)   # 2–4 people
    lead, c = _student(db, flask_app, name='Lead Person')
    member_email, member = _student(db, flask_app, name='Mem Ber')

    # too small, too big, duplicate email, no team name: all refused
    assert _register(c, event_id, lead, team_name='Solo').status_code == 302
    five = {f'member_{i}_name': f'M{i}' for i in range(1, 5)}
    five.update({f'member_{i}_email': f'm{i}@{_unique("x")}.test' for i in range(1, 5)})
    _register(c, event_id, lead, team_name='Too Big', **five)
    _register(c, event_id, lead, team_name='Dup', member_1_name='A', member_1_email=lead)
    _register(c, event_id, lead, team_name='', member_1_name='A', member_1_email='a@x.test')
    assert _regs(db, event_id) == []

    _register(c, event_id, lead, team_name='Byte Squad', member_1_name='Mem Ber', member_1_email=member_email)
    (reg_id, reg), = _regs(db, event_id)
    assert [m['email'] for m in reg['members']] == [lead, member_email]

    # the member confirms through the emailed link, signed in as themselves
    import services_team_confirm
    m = next(x for x in reg['members'] if x['email'] == member_email)
    with flask_app.test_request_context():
        token = services_team_confirm.make_token(reg_id, member_email, m['confirm_nonce'])
    assert member.get(f'/teams/confirm/{token}').headers['Location'] == f'/teams/{reg_id}'
    reg = db.collection('registrations').document(reg_id).get().to_dict()
    assert next(x for x in reg['members'] if x['email'] == member_email).get('confirmed_at')
    assert member.get(f'/teams/{reg_id}').status_code == 200
    assert member.get(f'/ticket/{reg_id}').status_code == 200

    # a third student joins by the team's code; a wrong code is refused
    joiner_email, joiner = _student(db, flask_app, name='Join Er')
    joiner.post('/teams/join', data={'join_code': 'ZZZZZZ'})
    code = reg.get('team_code')
    assert code and joiner.post('/teams/join', data={'join_code': code}).headers['Location'] == f'/teams/{reg_id}'
    reg = db.collection('registrations').document(reg_id).get().to_dict()
    assert joiner_email in [x['email'] for x in reg['members']]


def test_waitlist_when_full_and_promotion_on_cancel(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Tiny Workshop'), _future(), fee=0, team=False)
    ev = db.collection('events').document(event_id).get().to_dict()
    limits = dict(ev.get('limits') or {}, max_participants=1)
    db.collection('events').document(event_id).update({'limits': limits, 'max_participants': 1, 'capacity': 1})

    first, c1 = _student(db, flask_app, name='First One')
    second, c2 = _student(db, flask_app, name='Second One')
    _register(c1, event_id, first)
    _register(c2, event_id, second)
    assert [r['lead_email'] for _, r in _regs(db, event_id)] == [first]
    waiting = [d.to_dict() for d in db.collection('waitlists').where('event_id', '==', event_id).stream()]
    assert [w['email'] for w in waiting] == [second]
    assert c2.get(f'/waitlist/status/{event_id}').get_json()['on_waitlist'] is True

    (rid, _), = _regs(db, event_id, first)
    c1.post(f'/participant/cancel/{rid}')
    promoted = _regs(db, event_id, second)
    assert promoted and promoted[0][1]['status'].lower() == 'confirmed'


def test_paid_event_checkout_fails_gracefully_without_keys(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Paid Workshop'), _future(), fee=200, team=False)
    email, c = _student(db, flask_app)
    r = _register(c, event_id, email)
    assert r.headers['Location'] == f'/payment/checkout/{event_id}'
    assert c.get(f'/payment/checkout/{event_id}').status_code == 200
    order = c.post('/payment/create_order', json={'event_id': event_id})
    assert order.status_code == 503 and 'not configured' in order.get_json()['error']
    assert c.post('/payment/process', data={'event_id': event_id}).status_code == 403
    forged = c.post('/payment/verify', json={'razorpay_order_id': 'o', 'razorpay_payment_id': 'p',
                                             'razorpay_signature': 'bad'})
    assert forged.status_code >= 400
    assert _regs(db, event_id, email) == []


def test_guest_registration_without_login_and_set_password(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Open Talk'), _future(), fee=0, team=False)
    guest = flask_app.test_client()
    email = f"{_unique('guest')}@example.org"
    r = _register(guest, event_id, email, name='Guest Girl')
    assert r.headers['Location'] == '/registration/confirmed'
    assert guest.get('/participant/dashboard').status_code == 302        # never logged in
    assert len(_regs(db, event_id, email)) == 1
    user = db.collection('users').document(email).get().to_dict()
    assert user['needs_password_reset'] is True

    from services_accounts import make_set_password_token
    with flask_app.test_request_context():
        token = make_set_password_token(email, user['password'])
    r = guest.post(f'/set_password/{token}', data={'new_password': 'Guest#2026xx',
                                                   'confirm_password': 'Guest#2026xx'})
    assert r.status_code == 302
    c = flask_app.test_client()
    assert c.post('/login', data={'role': 'Student', 'email': email,
                                  'password': 'Guest#2026xx'}).headers['Location'] == '/participant/dashboard'


def test_feedback_then_certificate_for_a_completed_event(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    title = _unique('Done Seminar')
    event_id = _create_event(spoc, db, title, datetime.date.today().isoformat(), fee=0, team=False)
    email, c = _student(db, flask_app, name='Cert Holder')
    _register(c, event_id, email, name='Cert Holder')
    (rid, _), = _regs(db, event_id)
    # feedback opens only after check-in; certificates only after the event
    c.post(f'/participant/feedback/{rid}', data={'rating': '5'})
    assert not (db.collection('registrations').document(rid).get().to_dict().get('feedback'))
    db.collection('registrations').document(rid).update({'attendance': 'Present'})
    spoc.post(f'/spoc/event/{event_id}/transition', data={'target_state': 'completed'})
    assert db.collection('events').document(event_id).get().to_dict()['status'] == 'completed'

    c.post(f'/participant/feedback/{rid}', data={'rating': '9'})       # out of range: refused
    assert not db.collection('registrations').document(rid).get().to_dict().get('feedback')
    c.post(f'/participant/feedback/{rid}', data={'rating': '4', 'comments': 'Good'})
    c.post(f'/participant/feedback/{rid}', data={'rating': '1', 'comments': 'changed'})   # only once
    assert db.collection('registrations').document(rid).get().to_dict()['feedback']['rating'] == 4

    cert = c.get(f'/participant/certificate/{rid}')
    body = cert.get_data(as_text=True)
    assert cert.status_code == 200 and 'Cert Holder' in body and title in body


def test_student_cannot_reach_staff_pages_or_other_students_data(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Guarded'), _future(), fee=0, team=True)
    victim, vc = _student(db, flask_app, name='Victim Lead')
    _register(vc, event_id, victim, name='Victim Lead', team_name='Victims', member_1_name='Other', member_1_email='other@x.test')
    (rid, before), = _regs(db, event_id)
    _, attacker = _student(db, flask_app, name='Attacker')

    for path in (f'/ticket/{rid}', f'/ticket/qr/{rid}', f'/teams/{rid}', f'/participant/badge/{rid}',
                 f'/participant/registration/{rid}/edit', f'/participant/transfer/{rid}',
                 f'/participant/feedback/{rid}', f'/participant/certificate/{rid}'):
        assert attacker.get(path).status_code in (302, 403, 404), path
    for path in ('/spoc/dashboard', '/coordinator/dashboard', '/admin/dashboard', '/judge/dashboard',
                 f'/coordinator/registrations/{event_id}', f'/tournament/{event_id}',
                 f'/certificates/events/{event_id}', f'/feedback/view/{event_id}', f'/waitlist/list/{event_id}'):
        r = attacker.get(path)
        assert r.status_code in (302, 403, 404), path
        if r.status_code == 302:
            assert '/login' in r.headers['Location'] or 'dashboard' in r.headers['Location'], path
    for path, data in ((f'/participant/cancel/{rid}', {}),
                       (f'/participant/registration/{rid}/edit', {'lead_name': 'Hacked', 'team_name': 'Hacked'}),
                       (f'/teams/{rid}/remove', {'email': 'other@x.test'}),
                       (f'/teams/{rid}/members/add', {'name': 'Evil', 'email': 'evil@x.test'}),
                       (f'/teams/{rid}/regenerate', {}),
                       (f'/tournament/{event_id}/generate', {}),
                       (f'/certificates/events/{event_id}/issue', {})):
        attacker.post(path, data=data)
    after = db.collection('registrations').document(rid).get().to_dict()
    assert after['status'] == before['status'] and after['lead_name'] == 'Victim Lead'
    assert after['team_name'] == 'Victims' and after.get('team_code') == before.get('team_code')
    assert [m['email'] for m in after['members']] == [m['email'] for m in before['members']]


# ──────────────────────────── confirmed bugs (xfail) ──────────────────────────

@pytest.mark.xfail(strict=True, reason="BUG Q-05: cancelling twice frees two seats (registration_count decremented "
                                        "again for an already-cancelled registration)")
def test_cancelling_twice_frees_only_one_seat(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Double Cancel'), _future(), fee=0, team=False)
    email, c = _student(db, flask_app)
    _register(c, event_id, email)
    after_register = _count(db, event_id)
    (rid, _), = _regs(db, event_id)
    c.post(f'/participant/cancel/{rid}')
    c.post(f'/participant/cancel/{rid}')
    assert _count(db, event_id) == after_register - 1


@pytest.mark.xfail(strict=True, reason="BUG Q-20: a student who cancelled can never register again for the event")
def test_student_can_register_again_after_cancelling(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Second Chance'), _future(), fee=0, team=False)
    email, c = _student(db, flask_app)
    _register(c, event_id, email)
    (rid, _), = _regs(db, event_id)
    c.post(f'/participant/cancel/{rid}')
    assert "already registered" not in c.get(f'/forms/register/{event_id}').get_data(as_text=True)
    _register(c, event_id, email, submission_id='again')
    assert any(r['status'].lower() == 'confirmed' for _, r in _regs(db, event_id, email))


@pytest.mark.xfail(strict=True, reason="BUG Q-08: a member of one team can lead or be listed in another team "
                                        "for the same event via the registration form")
def test_a_student_is_on_one_team_per_event(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('One Team Each'), _future(), fee=0, team=True)
    lead, c = _student(db, flask_app)
    member, m = _student(db, flask_app)
    third, t = _student(db, flask_app)
    _register(c, event_id, lead, team_name='Team A', member_1_name='Mem', member_1_email=member)
    # the member now leads a second team, and a third lead lists them too
    _register(m, event_id, member, team_name='Team B', member_1_name='X', member_1_email=f"{_unique('x')}@x.test")
    _register(t, event_id, third, team_name='Team C', member_1_name='Mem', member_1_email=member)
    teams_with_member = [r for _, r in _regs(db, event_id)
                         if r.get('lead_email') == member or member in [x.get('email') for x in r['members']]]
    assert len(teams_with_member) == 1


@pytest.mark.xfail(strict=True, reason="BUG Q-09: a team member's certificate shows the team lead's name")
def test_team_members_certificate_has_their_own_name(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Team Cert'), datetime.date.today().isoformat(), fee=0, team=True)
    lead, c = _student(db, flask_app, name='Lead Name')
    member, m = _student(db, flask_app, name='Member Name')
    _register(c, event_id, lead, name='Lead Name', team_name='Certs', member_1_name='Member Name',
              member_1_email=member)
    (rid, _), = _regs(db, event_id)
    db.collection('registrations').document(rid).update({'attendance': 'Present'})
    spoc.post(f'/spoc/event/{event_id}/transition', data={'target_state': 'completed'})
    body = m.get(f'/participant/certificate/{rid}').get_data(as_text=True)
    assert 'Member Name' in body and 'Lead Name' not in body


@pytest.mark.xfail(strict=True, reason="BUG Q-10: legacy /participant/public_register skips team size, privacy "
                                        "consent and placement checks")
def test_legacy_public_register_applies_the_same_rules(real_app):
    flask_app, db = real_app
    _, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Legacy Team'), _future(), fee=0, team=True)   # 2–4 people
    anon = flask_app.test_client()
    email = f"{_unique('nocons')}@example.org"
    anon.post(f'/participant/public_register/{event_id}', data={'full_name': 'One Person', 'email': email,
                                                                'team_name': 'Lonely'})
    assert _regs(db, event_id, email) == []                      # one person isn't a team; no consent given
    assert not db.collection('users').document(email).get().exists


@pytest.mark.xfail(strict=True, reason="BUG Q-07: the ticket check page says 'Ticket Valid' for a cancelled registration")
def test_cancelled_ticket_is_not_shown_valid_at_the_door(real_app):
    flask_app, db = real_app
    spoc_email, spoc = _spoc(db, flask_app)
    event_id = _create_event(spoc, db, _unique('Door Check'), _future(), fee=0, team=False)
    email, c = _student(db, flask_app)
    _register(c, event_id, email)
    (rid, _), = _regs(db, event_id)
    c.post(f'/participant/cancel/{rid}')
    import routes_ticket
    reg = db.collection('registrations').document(rid).get().to_dict()
    with flask_app.test_request_context():
        token = routes_ticket.ticket_token_for(rid, reg)
    body = spoc.get(f'/ticket/verify/{token}').get_data(as_text=True)
    assert 'Ticket Valid' not in body and 'Mark attendance' not in body


@pytest.mark.xfail(strict=True, reason="BUG Q-23: the mobile bottom bar's Results tab links to /live/streams, a 404")
def test_mobile_results_tab_opens_a_page(real_app):
    flask_app, db = real_app
    _, c = _student(db, flask_app)
    page = c.get('/participant/dashboard').get_data(as_text=True)
    href = re.search(r'<a href="([^"]+)"[^>]*id="mn-results"', page).group(1)
    assert c.get(href).status_code == 200


@pytest.mark.xfail(strict=True, reason="BUG Q-34: profile update saves an empty name and an invalid phone")
def test_profile_update_rejects_empty_name(real_app):
    flask_app, db = real_app
    email, c = _student(db, flask_app, name='Has A Name')
    c.post('/profile/update', data={'name': '', 'phone': 'abc', 'usn': ''})
    user = db.collection('users').document(email).get().to_dict()
    assert user['name'] == 'Has A Name'
