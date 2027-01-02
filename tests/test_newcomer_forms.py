"""UPG-827 and UPG-828: a newcomer's mistake never costs what they typed, and the
sign-in and email pages say what really happened and lead back to the page asked for."""
import re

import pytest

import utils_email
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user

GOOD = 'NewPass#2026x'


@pytest.fixture
def event(real_app):
    """(app, db, make): make(team=True) publishes an event of 2 to 4 people, or for one person."""
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    organiser = _login(flask_app, spoc, 'ClubSPOC')
    return flask_app, db, lambda team=True: _create_event(organiser, db, _unique('Newcomer'), '2031-06-01', team=team)


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html, *a, **k: sent.append((to, subject, html)) or True)
    return sent


def _team(**changed):
    lead = f"{_unique('lead')}@test.edu"
    form = {'privacy_consent': 'yes', 'whatsapp_opt_in': 'yes', 'full_name': 'Meera Rao', 'email': lead,
            'phone': '9876543210', 'usn': '1SN24CS042', 'team_name': 'ByteCraft',
            'member_1_name': 'Ravi Kumar', 'member_1_email': f"{_unique('ravi')}@test.edu",
            'member_2_name': 'Sana Ali', 'member_2_email': f"{_unique('sana')}@test.edu"}
    form.update(changed)
    return {k: v for k, v in form.items() if v is not None}


def _value(page, name):
    tag = re.search(rf'<input[^>]*\bname="{name}"[^>]*>', page).group(0)
    found = re.search(r'\bvalue="([^"]*)"', tag)
    return found.group(1) if found else ''


def _ticked(page, name):
    return ' checked' in re.search(rf'<input[^>]*\bname="{name}"[^>]*>', page).group(0)


def _why(page, name):
    found = re.search(rf'id="{name}-error"[^>]*>([^<]*)<', page)
    return found.group(1) if found else ''


def _registrations(db, event_id):
    return [d for d in db.collection('registrations').where('event_id', '==', event_id).stream()]


# ── UPG-827: a form sent back keeps everything ───────────────────────────────

@pytest.mark.parametrize('change, beside', [
    ({'team_name': ''}, 'team_name'),
    ({'member_2_email': 'SAME'}, 'member_2_email'),        # the same address twice
    ({'member_2_name': ''}, 'member_2_name'),              # an email with no name was dropped without a word
    ({'privacy_consent': None}, 'privacy_consent'),
    ({'phone': '12'}, 'phone'),
], ids=['no team name', 'same email twice', 'email without a name', 'no consent', 'bad phone'])
def test_a_mistake_in_a_team_form_keeps_everything_typed(event, change, beside):
    flask_app, db, make = event
    eid = make()
    form = _team()
    if change.get('member_2_email') == 'SAME':
        change = {'member_2_email': form['member_1_email']}
    form = {k: v for k, v in {**form, **change}.items() if v is not None}
    visitor = flask_app.test_client()
    resp = visitor.post(f'/forms/submit/{eid}', data=form)
    assert resp.status_code == 302 and resp.headers['Location'] == f'/forms/register/{eid}'
    assert not _registrations(db, eid)
    page = visitor.get(f'/forms/register/{eid}').get_data(as_text=True)
    for name, typed in form.items():
        if name in ('privacy_consent', 'whatsapp_opt_in'):
            assert _ticked(page, name), name
        else:
            assert _value(page, name) == typed, name
    if 'privacy_consent' not in form:
        assert not _ticked(page, 'privacy_consent')       # never ticked for them
    assert _why(page, beside), beside
    # Corrected, it goes through
    assert visitor.post(f'/forms/submit/{eid}', data=_team()).headers['Location'] == '/registration/confirmed'
    assert len(_registrations(db, eid)) == 1


def test_a_member_already_on_another_team_keeps_the_form_too(event):
    flask_app, db, make = event
    eid = make()
    first = _team()
    assert flask_app.test_client().post(f'/forms/submit/{eid}', data=first).headers['Location'] == '/registration/confirmed'
    second = _team(member_2_email=first['member_1_email'])
    visitor = flask_app.test_client()
    assert visitor.post(f'/forms/submit/{eid}', data=second).headers['Location'] == f'/forms/register/{eid}'
    page = visitor.get(f'/forms/register/{eid}').get_data(as_text=True)
    assert _value(page, 'team_name') == 'ByteCraft' and _value(page, 'member_1_name') == 'Ravi Kumar'
    assert 'already on a team' in _why(page, 'member_2_email') and not _why(page, 'member_1_email')


def test_a_fault_of_ours_keeps_the_form_and_shows_no_inner_detail(event, monkeypatch):
    import routes_forms
    flask_app, db, make = event
    eid = make()

    def broken(*a, **k):
        raise RuntimeError('relation "registrations" does not exist')
    monkeypatch.setattr(routes_forms, 'create_registration', broken)
    visitor, form = flask_app.test_client(), _team()
    assert visitor.post(f'/forms/submit/{eid}', data=form).headers['Location'] == f'/forms/register/{eid}'
    page = visitor.get(f'/forms/register/{eid}').get_data(as_text=True)
    assert _value(page, 'member_2_name') == 'Sana Ali'
    assert "you weren&#39;t registered" in page and 'relation' not in page


def test_the_team_name_is_marked_required_in_every_team_form(event):
    import routes_forms
    flask_app, db, make = event
    eid = make()
    # A form saved before UPG-827 still says the name is optional
    db.collection('event_forms').document(eid).set({'event_id': eid, 'form_type': 'custom', 'fields': [
        {'id': 'full_name', 'type': 'text', 'label': 'Full Name', 'required': True, 'options': []},
        {'id': 'email', 'type': 'email', 'label': 'Email', 'required': True, 'options': []},
        {'id': 'team_name', 'type': 'text', 'label': 'Team Name', 'placeholder': 'Leave blank if solo',
         'required': False, 'options': []}]})
    page = flask_app.test_client().get(f'/forms/register/{eid}').get_data(as_text=True)
    assert 'Leave blank if solo' not in page
    assert re.search(r'<label for="team_name">Team Name<span class="req">', page)
    name = next(f for f in routes_forms._simple_schema_fallback(is_team=True)['fields'] if f['id'] == 'team_name')
    assert name['required'] and name['placeholder'] != 'Leave blank if solo'


def test_forms_sent_back_do_not_use_up_the_emails_few_a_minute(event):
    from extensions import limiter
    flask_app, db, make = event
    eid = make()
    limiter.enabled = True   # real_app switches it off, and puts it back
    limiter.reset()
    form = _team(team_name='')
    visitor = flask_app.test_client()
    for _ in range(8):
        assert visitor.post(f'/forms/submit/{eid}', data=form).status_code == 302
    form['team_name'] = 'ByteCraft'
    assert visitor.post(f'/forms/submit/{eid}', data=form).headers['Location'] == '/registration/confirmed'
    # Answers that say who is registered still count (D-24)
    codes = [visitor.post(f'/forms/submit/{eid}', data=form).status_code for _ in range(6)]
    assert codes[0] == 302 and codes[-1] == 429
    limiter.reset()


@pytest.mark.parametrize('change, beside, says', [
    ({'password': 'short'}, 'password', 'at least 8'),
    ({'password': 'longenough'}, 'password', 'number'),
    ({'privacy_consent': None}, 'privacy_consent', 'privacy notice'),
    ({'name': ''}, 'name', 'required'),
])
def test_sign_up_keeps_what_was_typed_but_never_the_password(real_app, change, beside, says):
    flask_app, db = real_app
    form = {'name': 'Asha K', 'usn': _unique('1SN24CS').upper(), 'email': f"{_unique('asha')}@test.edu", 'phone': '9876500010',
            'password': GOOD, 'privacy_consent': 'yes'}
    form = {k: v for k, v in {**form, **change}.items() if v is not None}
    visitor = flask_app.test_client()
    assert visitor.post('/register', data=form).headers['Location'] == '/register'
    page = visitor.get('/register').get_data(as_text=True)
    for name in ('name', 'usn', 'email', 'phone'):
        assert _value(page, name) == form[name], name
    assert _ticked(page, 'privacy_consent') is ('privacy_consent' in form)
    assert says in _why(page, beside)
    assert form['password'] not in page and not _value(page, 'password')
    assert not db.collection('users').document(form['email']).get().exists
    assert _value(visitor.get('/register').get_data(as_text=True), 'email') == ''   # once, not for the next person


def test_sign_up_says_the_password_rule_first(real_app):
    page = real_app[0].test_client().get('/register').get_data(as_text=True)
    assert 'At least 8 characters, with at least one number.' in page
    assert 'minlength="8"' in page and 'minlength="6"' not in page


def test_a_failed_sign_in_keeps_the_email_and_the_way_back(real_app):
    flask_app, db = real_app
    email = f"{_unique('stu')}@test.edu"
    _user(db, email, 'Student')
    visitor = flask_app.test_client()
    for password in ('wrong', ''):
        resp = visitor.post('/login', data={'role': 'Student', 'email': email, 'password': password,
                                            'next': '/participant/my_events?past=1'})
        assert resp.headers['Location'] == '/login?next=/participant/my_events%3Fpast%3D1'
        page = visitor.get(resp.headers['Location']).get_data(as_text=True)
        assert _value(page, 'email') == email and _value(page, 'next') == '/participant/my_events?past=1'
        assert not _value(page, 'password')
    resp = visitor.post('/login', data={'role': 'Student', 'email': email, 'password': PASSWORD,
                                        'next': '/participant/my_events?past=1'})
    assert resp.headers['Location'] == '/participant/my_events?past=1'


# ── UPG-828: honest messages, and back to the page asked for ─────────────────

def test_a_page_that_needs_signing_in_says_so_and_is_opened_after(real_app):
    flask_app, db = real_app
    email = f"{_unique('stu')}@test.edu"
    _user(db, email, 'Student')
    visitor = flask_app.test_client()
    resp = visitor.get('/participant/my_events?past=1')
    assert resp.headers['Location'] == '/login?next=/participant/my_events%3Fpast%3D1'
    page = visitor.get(resp.headers['Location']).get_data(as_text=True)
    assert 'Sign in to see this page' in page and 'Session expired' not in page
    assert _value(page, 'next') == '/participant/my_events?past=1'
    assert '/register?next=/participant/my_events%3Fpast%3D1' in page          # somebody with no account yet
    signed_in = visitor.post('/login', data={'role': 'Student', 'email': email, 'password': PASSWORD,
                                             'next': _value(page, 'next')})
    assert signed_in.headers['Location'] == '/participant/my_events?past=1'


def test_only_this_sites_pages_and_only_pages_being_opened_are_remembered(real_app):
    flask_app, _db = real_app
    visitor = flask_app.test_client()
    # Signing in leads to these anyway
    assert visitor.get('/participant/dashboard').headers['Location'] == '/login'
    # A form being sent isn't a page to open again
    sent = visitor.post('/participant/my_events')
    assert sent.status_code in (302, 405) and 'next' not in sent.headers.get('Location', '')
    for bad in ('//evil.example', 'https://evil.example', '/\\evil.example'):
        page = visitor.post('/login', data={'role': 'Student', 'email': 'a@b.test', 'password': 'x', 'next': bad})
        assert page.headers['Location'] == '/login', bad


def _sign_up(flask_app, email, **more):
    visitor = flask_app.test_client()
    resp = visitor.post('/register', data={'name': 'Asha K', 'email': email, 'password': GOOD, 'phone': '9876500010',
                                           'usn': _unique('1SN24CS').upper(), 'privacy_consent': 'yes', **more})
    return visitor, resp


def _link(outbox, email):
    html = [h for to, s, h in outbox if to == email and 'Confirm your email' in s][-1]
    return re.search(r'href="[^"]*(/verify_email/[^"]+)"', html).group(1)


def test_an_unconfirmed_student_is_told_before_filling_in_the_form(event, outbox):
    flask_app, db, make = event
    eid = make(team=False)
    email = f"{_unique('asha')}@test.edu"
    student, _ = _sign_up(flask_app, email)
    page = student.get(f'/forms/register/{eid}').get_data(as_text=True)
    assert 'data-confirm-first' in page and '<fieldset disabled' in page and 'id="submit-btn"' not in page
    assert student.get(_link(outbox, email)).headers['Location'] == '/participant/dashboard'   # its link led nowhere else
    page = student.get(f'/forms/register/{eid}').get_data(as_text=True)
    assert 'data-confirm-first' not in page and '<fieldset disabled' not in page and 'id="submit-btn"' in page


def test_confirming_the_email_leads_back_to_the_event(event, outbox):
    flask_app, db, make = event
    eid = make(team=False)
    form = f'/forms/register/{eid}'
    # In the same browser
    email = f"{_unique('asha')}@test.edu"
    student, resp = _sign_up(flask_app, email, next=form)
    assert resp.headers['Location'] == '/verify_email'
    assert student.get(_link(outbox, email)).headers['Location'] == form
    # On the phone, while the sign-up waits on the laptop
    email = f"{_unique('ravi')}@test.edu"
    laptop, _ = _sign_up(flask_app, email, next=form)
    phone = flask_app.test_client()
    resp = phone.get(_link(outbox, email))
    assert resp.headers['Location'] == f'/login?next={form}'
    assert _value(phone.get(resp.headers['Location']).get_data(as_text=True), 'email') == email
    assert laptop.get('/verify_email').headers['Location'] == form
    # A link that leads to another site is never followed
    import services_email_check
    with flask_app.test_request_context():
        db.collection('users').document(email).update({'email_check_pending': True, 'email_check_sent_at': 'x'})
        token = services_email_check.make_token(email, 'x', '//evil.example')
    assert flask_app.test_client().get(f'/verify_email/{token}').headers['Location'] == '/login'


def test_nobody_is_told_an_email_was_sent_when_it_was_not(real_app, monkeypatch):
    flask_app, db = real_app
    monkeypatch.setattr(utils_email, '_send', lambda *a, **k: False)
    email = f"{_unique('asha')}@test.edu"
    student, _ = _sign_up(flask_app, email)
    page = student.get('/participant/dashboard').get_data(as_text=True)
    assert 'data-not-sent' in page and 'We sent a link' not in page and "emailed a link" not in page
    assert "Your account is ready" in page
    # Once one goes, the page says so again
    monkeypatch.setattr(utils_email, '_send', lambda *a, **k: True)
    db.collection('users').document(email).update({'email_check_sent_at': '2020-01-01T00:00:00+00:00'})
    student.post('/verify_email/resend')
    page = student.get('/verify_email').get_data(as_text=True)
    assert 'We sent a link' in page and 'data-not-sent' not in page
