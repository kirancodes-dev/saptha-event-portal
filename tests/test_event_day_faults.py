"""
tests/test_event_day_faults.py — faults of the event's day found while every
open item was checked against the code (Dec 2026).

UPG-215: a cancelled registration can't be marked present by any path.
UPG-379: every way of checking in records the day, so someone who came both
days of a two-day event gets the certificate.
UPG-375: the coordinator's page keeps an event until its last day is over.
UPG-276: the calendar file follows who may see the event.
UPG-660: calendar links and files carry the event's own time.
UPG-200: a blast email's name and message are text, never markup.
UPG-311: saving the edit form keeps each criterion's marks.
UPG-188: a waitlist promotion is priced for the person's own group.
UPG-290: tickets are never signed with a key written in the code.
UPG-524: a whole campus can register from one address; one person is held back.
"""
import datetime
import re
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

import services_entry
import services_registration_state as registration_state
from tests.test_checkin_security_real_db import _venue_code
from tests.test_entry_selection import _flashes, gate  # noqa: F401
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')

ROOT = Path(__file__).resolve().parent.parent


def _day(offset):
    return (registration_state.today() + datetime.timedelta(days=offset)).isoformat()


def _set(db, table, doc_id, **fields):
    db.collection(table).document(doc_id).update(fields)


def _self_checkin(g, team, event_id):
    code = _venue_code({'app': g['app']}, event_id)
    resp = team['client'].post(f'/checkin/{event_id}/submit', data={'code': code})
    said = _flashes(team['client'])
    with team['client'].session_transaction() as sess:
        sess.pop('_flashes', None)
    return resp, said


def _admin(g):
    email = f"{_unique('admin')}@test.edu"
    _user(g['db'], email, 'SuperAdmin')
    return _login(g['app'], email, 'SuperAdmin')


# ── UPG-215: a cancelled registration can't come in ─────────────────────────

def test_a_cancelled_registration_is_marked_present_by_no_path(gate):  # noqa: F811
    g = gate
    eid = g['event']()
    team = g['register'](eid, _unique('Alpha'))
    _set(g['db'], 'events', eid, status='active', date=_day(0), allow_self_checkin=True)
    _set(g['db'], 'registrations', team['id'], status='Cancelled')
    admin = _admin(g)

    _, said = _self_checkin(g, team, eid)
    assert 'This registration was cancelled.' in said and services_entry.SEE_DESK in said
    tick = g['owner'].post('/coordinator/mark_attendance_granular',
                           json={'reg_id': team['id'], 'present_usns': [team['usn']]})
    assert tick.status_code == 409 and tick.get_json() == {
        'status': 'cancelled', 'message': 'This registration was cancelled; no entry.'}
    admin.post(f"/admin/registrations/{team['id']}/attendance", data={'attendance': 'Present'})
    assert 'cancelled' in _flashes(admin).lower()
    reg = g['reg'](team)
    assert reg.get('attendance') != 'Present' and not reg.get('attendance_days')
    # Marked absent still works
    absent = g['owner'].post('/coordinator/mark_attendance_granular',
                             json={'reg_id': team['id'], 'present_usns': []})
    assert absent.get_json()['status'] == 'success' and g['reg'](team)['attendance'] == 'Absent'


@pytest.mark.parametrize('path', ['self', 'tick', 'admin'])
def test_an_active_registration_still_comes_in_by_each_path(gate, path):  # noqa: F811
    g = gate
    eid = g['event']()
    team = g['register'](eid, _unique('Bravo'))
    _set(g['db'], 'events', eid, status='active', date=_day(0), allow_self_checkin=True)
    if path == 'self':
        _self_checkin(g, team, eid)
    elif path == 'tick':
        g['owner'].post('/coordinator/mark_attendance_granular',
                        json={'reg_id': team['id'], 'present_usns': [team['usn']]})
    else:
        _admin(g).post(f"/admin/registrations/{team['id']}/attendance", data={'attendance': 'Present'})
    assert g['reg'](team)['attendance'] == 'Present'


@pytest.mark.parametrize('fields, why', [
    ({'status': 'Refunded'}, 'This registration was refunded.'),
    ({'status': 'waitlisted'}, "Your registration isn't confirmed yet."),
    ({'status': 'pending_payment', 'payment_status': 'pending'}, "Your registration isn't confirmed yet."),
])
def test_self_check_in_refuses_what_the_scanner_refuses(gate, fields, why):  # noqa: F811
    g = gate
    eid = g['event']()
    team = g['register'](eid, _unique('Charlie'))
    _set(g['db'], 'events', eid, status='active', date=_day(0), allow_self_checkin=True)
    _set(g['db'], 'registrations', team['id'], **fields)
    _, said = _self_checkin(g, team, eid)
    assert why in said and services_entry.SEE_DESK in said
    assert g['reg'](team).get('attendance') != 'Present'
    assert any(x.to_dict().get('action') == 'CHECKIN_REFUSED' and team['id'] in x.to_dict().get('details', '')
               for x in g['db'].collection('audit_log').stream())


def test_someone_who_cancelled_and_registered_again_comes_in_on_the_new_one(gate):  # noqa: F811
    g = gate
    eid = g['event']()
    team = g['register'](eid, _unique('Delta'))
    _set(g['db'], 'events', eid, status='active', date=_day(0), allow_self_checkin=True)
    old = g['reg'](team)
    old_id = str(uuid.uuid4())
    g['db'].collection('registrations').document(old_id).set(dict(old, id=old_id, reg_id=old_id, status='Cancelled'))
    _self_checkin(g, team, eid)
    assert g['reg'](team)['attendance'] == 'Present'
    assert g['db'].collection('registrations').document(old_id).get().to_dict().get('attendance') != 'Present'


# ── UPG-379: every check-in records the day ─────────────────────────────────

def _spoc_scan(g, team, event_id):
    return g['owner'].post(f"/spoc/api/checkin/{event_id}/{team['id']}", json={'round': 1})


def test_the_spocs_scanner_refuses_a_cancelled_team_and_one_off_the_list(gate):  # noqa: F811
    g = gate
    eid = g['event']()
    a, b = g['register'](eid, _unique('Alpha')), g['register'](eid, _unique('Bravo'))
    _set(g['db'], 'events', eid, status='active', date=_day(0))
    _set(g['db'], 'registrations', a['id'], status='Cancelled')
    assert _spoc_scan(g, a, eid).status_code in (403, 409)
    g['entry'](eid, 'switch', on='1')
    refused = _spoc_scan(g, b, eid)
    assert refused.status_code == 409 and refused.get_json()['status'] == 'not_selected'
    assert all(g['reg'](t).get('attendance') != 'Present' for t in (a, b))


@pytest.mark.parametrize('how', ['spoc scanner', 'self check-in', 'coordinator tick'])
def test_coming_on_both_days_of_a_two_day_event_records_both_and_earns_the_certificate(
        gate, monkeypatch, how):  # noqa: F811
    import services_certificates
    g = gate
    eid = g['event']()
    team = g['register'](eid, _unique('Echo'))
    first = registration_state.today()
    second = first + datetime.timedelta(days=1)
    _set(g['db'], 'events', eid, status='active', event_type='Seminar', allow_self_checkin=True,
         date=first.isoformat(), end_date=second.isoformat())

    def come():
        if how == 'spoc scanner':
            return _spoc_scan(g, team, eid)
        if how == 'self check-in':
            return _self_checkin(g, team, eid)[0]
        return g['owner'].post('/coordinator/mark_attendance_granular',
                               json={'reg_id': team['id'], 'present_usns': [team['usn']]})

    event = g['db'].collection('events').document(eid).get().to_dict()
    come()
    assert g['reg'](team)['attendance_days'] == [first.isoformat()]
    come()                                              # twice on one day is one day
    assert g['reg'](team)['attendance_days'] == [first.isoformat()]
    one_day = services_certificates.attended_enough(g['reg'](team), event)
    monkeypatch.setattr(registration_state, 'today', lambda: second)
    answer = come()
    assert g['reg'](team)['attendance_days'] == [first.isoformat(), second.isoformat()]
    if how == 'spoc scanner':
        assert answer.get_json()['status'] == 'success' and 'day 2' in answer.get_json()['message']
        assert come().get_json()['status'] == 'already_in'
    assert (one_day, services_certificates.attended_enough(g['reg'](team), event)) == (False, True)


# ── UPG-375: the coordinator's page keeps an event through its last day ─────

def test_the_coordinators_page_keeps_an_event_until_its_last_day_is_over(gate):  # noqa: F811
    g = gate
    on, over = g['event'](), g['event']()
    title_on, title_over = _unique('Two days on'), _unique('Two days over')
    _set(g['db'], 'events', on, title=title_on, date=_day(-1), end_date=_day(0), status='active')
    _set(g['db'], 'events', over, title=title_over, date=_day(-2), end_date=_day(-1), status='active')
    team = g['register']
    _set(g['db'], 'events', on, reg_deadline=_day(3), deadline=_day(3), date=_day(0))
    team(on, _unique('Foxtrot'))
    _set(g['db'], 'events', on, date=_day(-1))
    g['db'].collection('registrations').document(str(uuid.uuid4())).set(
        {'event_id': over, 'lead_name': 'Gone', 'lead_email': 'gone@test.edu', 'status': 'Confirmed'})

    coord = f"{_unique('coord')}@test.edu"
    _user(g['db'], coord, 'EventCoordinator')
    for eid in (on, over):
        _set(g['db'], 'events', eid, staff=[{'name': 'Co', 'email': coord, 'role': 'EventCoordinator'}])
    page = _login(g['app'], coord, 'EventCoordinator').get('/coordinator/dashboard').get_data(as_text=True)
    assert title_on in page and title_over not in page
    # Its figures count the events it lists: one registration, not two
    figure = re.search(r'data-figure="registrations"[^>]*>\s*([\d,]+)', page) or \
        re.search(r'>\s*([\d,]+)\s*</[^>]+>\s*<[^>]+>\s*(?:Total )?[Rr]egistrations', page)
    assert figure and figure.group(1) == '1', page[page.find('egistrations') - 300:page.find('egistrations') + 50]


# ── UPG-276: the calendar file follows who may see the event ────────────────

def test_the_calendar_file_is_only_for_those_who_may_see_the_event(gate):  # noqa: F811
    g = gate
    eid = g['event'](status='active')
    url = f'/events/{eid}/calendar.ics'
    anon = g['app'].test_client()
    assert anon.get(url).status_code == 200 and b'BEGIN:VCALENDAR' in anon.get(url).data
    assert f'{url}"' in anon.get(f'/event/{eid}').get_data(as_text=True)

    _set(g['db'], 'events', eid, status='draft')
    assert anon.get(url).status_code == 404
    assert g['owner'].get(url).status_code == 200                       # its own SPOC
    _set(g['db'], 'events', eid, status='cancelled')
    hidden = anon.get(f'/event/{eid}').status_code != 200
    assert (anon.get(url).status_code == 404) is hidden                # the file follows the page

    _set(g['db'], 'events', eid, status='active', visibility='department', department='CSE')
    inside, outside = (f"{_unique(k)}@test.edu" for k in ('cse', 'mech'))
    _user(g['db'], inside, 'Student')
    _user(g['db'], outside, 'Student')
    _set(g['db'], 'users', inside, department='CSE')
    _set(g['db'], 'users', outside, department='MECH')
    assert anon.get(url).status_code == 404
    assert _login(g['app'], outside, 'Student').get(url).status_code == 404
    assert _login(g['app'], inside, 'Student').get(url).status_code == 200
    assert g['owner'].get(url).status_code == 200


# ── UPG-660: calendars carry the event's own time ───────────────────────────

def test_calendar_links_carry_the_events_own_time(gate):  # noqa: F811
    g = gate
    eid = g['event'](status='active')                                   # created for 10:00
    day = g['db'].collection('events').document(eid).get().to_dict()['date'].replace('-', '')
    page = g['app'].test_client().get(f'/event/{eid}').get_data(as_text=True)
    link = re.search(r'href="(https://calendar\.google\.com/[^"]+)"', page).group(1).replace('&amp;', '&')
    start = parse_qs(urlparse(link).query)['dates'][0].split('/')[0]
    assert start == f'{day}T043000Z'                                    # 10:00 in India
    ics = g['app'].test_client().get(f'/events/{eid}/calendar.ics').get_data(as_text=True)
    assert f'DTSTART:{day}T043000Z' in ics


def test_an_event_with_only_a_day_and_a_time_is_placed_at_that_time():
    from services_venue import calendar_times, generate_calendar_feed_ics
    event = {'title': 'Old', 'date': '2027-01-15', 'time': '14:30'}
    start, end = calendar_times(event)
    assert (start.isoformat(), end.isoformat()) == ('2027-01-15T09:00:00+00:00', '2027-01-15T11:00:00+00:00')
    start, end = calendar_times(dict(event, end_date='2027-01-16', end_time='17:00'))
    assert end.isoformat() == '2027-01-16T11:30:00+00:00'
    assert calendar_times({'date': '2027-01-15', 'time': 'after lunch'})[0].isoformat() == '2027-01-14T18:30:00+00:00'
    assert 'DTSTART:20270115T090000Z' in generate_calendar_feed_ics([event])


# ── UPG-200: a blast email is text ──────────────────────────────────────────

def test_a_blast_email_escapes_the_name_and_the_message(gate, monkeypatch):  # noqa: F811
    import utils_email
    g = gate
    eid = g['event']()
    team = g['register'](eid, _unique('Golf'))
    _set(g['db'], 'registrations', team['id'], lead_name='<b>x</b>', status='Confirmed')
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html, *a, **k: sent.append(html) or True)
    body = 'First line\nSecond <script>alert(1)</script> line'
    preview = g['owner'].post(f'/spoc/blast_preview/{eid}', json={'subject': 'Hi <i>all</i>', 'body': body})
    g['owner'].post(f'/spoc/blast_email/{eid}', data={'subject': 'Hi <i>all</i>', 'body': body, 'audience': 'all'})
    assert len(sent) == 1
    for html in (sent[0], preview.get_json()['html']):
        assert '<script>alert' not in html and '&lt;script&gt;alert(1)&lt;/script&gt;' in html
        assert '<i>all</i>' not in html
        assert 'First line\nSecond' in html and 'white-space:pre-wrap' in html      # line breaks kept
    assert '&lt;b&gt;x&lt;/b&gt;' in sent[0] and '<b>x</b>' not in sent[0]


# ── UPG-311: editing keeps each criterion's marks ───────────────────────────

CRITERIA = [{'name': 'Innovation', 'max': 40, 'weight': 2, 'description': 'New?'},
            {'name': 'Design, look and feel', 'max': 25}, 'Impact']


@pytest.mark.parametrize('who', ['coordinator', 'admin'])
def test_saving_the_edit_form_keeps_each_criterions_marks(gate, who):  # noqa: F811
    g = gate
    eid = g['event']()
    _set(g['db'], 'events', eid, judging_criteria=CRITERIA)
    client = _admin(g) if who == 'admin' else g['owner']
    page = client.get('/admin/dashboard?q=' + eid if who == 'admin' else '/coordinator/dashboard')
    if who == 'coordinator':
        assert 'value="Innovation, Design, look and feel, Impact"' in page.get_data(as_text=True)
    event = g['db'].collection('events').document(eid).get().to_dict()

    def save(text):
        client.post(f'/coordinator/edit_event/{eid}', data={
            'title': event['title'], 'date': event['date'], 'deadline': event.get('deadline') or event['date'],
            'venue': event['venue'], 'overview': 'A new overview', 'rules': 'r', 'criteria': text, 'is_team': 'on'})
        return g['db'].collection('events').document(eid).get().to_dict()

    after = save('Innovation, Design, look and feel, Impact')
    assert after['overview'] == 'A new overview' and after['judging_criteria'] == CRITERIA
    after = save('Impact, Innovation, Teamwork')                        # moved, one taken out, one new
    assert after['judging_criteria'] == ['Impact', CRITERIA[0], 'Teamwork']


def test_criteria_text_goes_there_and_back():
    from services_criteria import from_text, names_text, stored
    assert names_text(CRITERIA) == 'Innovation, Design, look and feel, Impact'
    assert from_text(names_text(CRITERIA), CRITERIA) == CRITERIA
    assert from_text('', CRITERIA) == ['Overall Score'] and stored(None) == []
    assert stored('[{"name": "A", "max": 5}]') == [{'name': 'A', 'max': 5}] and stored('A, B') == ['A', 'B']


# ── UPG-188: a promotion is priced for the person's own group ───────────────

def test_a_promotion_is_paid_only_when_the_persons_group_pays():
    from routes_waitlist import promotion_terms
    ev = {'title': 'T', 'entry_fee': 0, 'fees': {'regular': 0, 'faculty': 500, 'external': 200}}
    paid = {kind: promotion_terms(ev, 'R1', {'participant_type': kind}) for kind in ('student', 'faculty')}
    assert paid['faculty']['is_paid'] is True and paid['faculty']['status'] != 'Confirmed'
    assert paid['student']['is_paid'] is False and paid['student']['status'] == 'Confirmed'
    # One fee for everyone, and the older field, as before
    assert promotion_terms({'title': 'T', 'entry_fee': 50}, 'R1')['is_paid'] is True
    assert promotion_terms({'title': 'T', 'fee': 50}, 'R1')['is_paid'] is True
    assert promotion_terms({'title': 'T'}, 'R1')['is_paid'] is False


# ── UPG-290 and UPG-283 ─────────────────────────────────────────────────────

def test_tickets_are_signed_only_with_a_key_that_is_set(monkeypatch):
    from services_ticket import TicketService
    monkeypatch.delenv('SECRET_KEY', raising=False)
    monkeypatch.delenv('JWT_SECRET_KEY', raising=False)
    sign = next(getattr(TicketService, n) for n in dir(TicketService) if 'generate' in n and 'token' in n)
    verify = next(getattr(TicketService, n) for n in dir(TicketService) if 'verify' in n and 'token' in n)
    args = dict(ticket_id='T1', registration_id='R1', event_id='E1', tier='GENERAL', lead_name='Asha')
    with pytest.raises(RuntimeError, match='SECRET_KEY must be set'):
        sign(**args)
    monkeypatch.setenv('SECRET_KEY', 'a-key-only-for-this-test')
    token = sign(**args)
    assert verify(token)[0] is True
    monkeypatch.setenv('SECRET_KEY', 'another-key-for-this-test')
    assert verify(token)[0] is False


def test_the_unused_closed_statuses_are_gone():
    left = [p.name for p in ROOT.glob('*.py') if 'CLOSED_STATUSES' in p.read_text(encoding='utf-8')]
    assert left == []


# ── UPG-524: the form's limits ──────────────────────────────────────────────

@pytest.fixture
def limited(gate, monkeypatch):  # noqa: F811
    """The app with its limits on, as in production, starting from none used."""
    from extensions import limiter
    monkeypatch.setattr(limiter, 'enabled', True, raising=False)
    limiter.reset()
    yield gate
    limiter.reset()


def _form(i, **extra):
    return dict({'privacy_consent': 'yes', 'full_name': f'Student {i}', 'email': f'{_unique(f"s{i}")}@test.edu',
                 'phone': '9876543210', 'usn': f'1SN22CS{i:03d}'}, **extra)


def test_a_whole_campus_registers_from_one_address(limited):
    g = limited
    eid = _create_event(g['owner'], g['db'], _unique('Campus Fest'), _day(9), team=False)
    _set(g['db'], 'events', eid, status='registration_open', limits={'max_participants': 1000})
    codes = []
    for i in range(250):
        client = g['app'].test_client()
        email = f"{_unique(f's{i}')}@test.edu"
        with client.session_transaction() as sess:
            sess.update({'user_id': email, 'role': 'Student', 'name': f'Student {i}', 'logged_in': True})
        codes.append(client.post(f'/forms/submit/{eid}', data=_form(i, email=email)).status_code)
    assert codes.count(429) == 0 and set(codes) == {302}
    regs = list(g['db'].collection('registrations').where('event_id', '==', eid).stream())
    assert len(regs) == 250


def test_one_email_can_send_the_form_five_times_a_minute(limited):
    g = limited
    eid = _create_event(g['owner'], g['db'], _unique('Quiz'), _day(9), team=False)
    _set(g['db'], 'events', eid, status='registration_open')
    email = f"{_unique('again')}@test.edu"
    _user(g['db'], email, 'Student')
    client = _login(g['app'], email, 'Student')
    codes = [client.post(f'/forms/submit/{eid}', data=_form(1, email=email.upper() if i % 2 else email)).status_code
             for i in range(6)]
    assert 429 not in codes[:5] and codes[5] == 429
    # Someone else at the same address isn't held back
    other = f"{_unique('other')}@test.edu"
    _user(g['db'], other, 'Student')
    assert _login(g['app'], other, 'Student').post(
        f'/forms/submit/{eid}', data=_form(2, email=other)).status_code == 302


def test_the_limits_can_be_changed_without_a_new_version(monkeypatch):
    import routes_forms
    assert (routes_forms.page_limit(), routes_forms.address_limit(), routes_forms.email_limit()) == \
        ('10000 per hour', '3000 per hour', '5 per minute')
    monkeypatch.setenv('REGISTRATION_ADDRESS_LIMIT', '9 per hour')
    monkeypatch.setenv('REGISTRATION_EMAIL_LIMIT', '2 per minute')
    monkeypatch.setenv('REGISTRATION_PAGE_LIMIT', '7 per hour')
    assert (routes_forms.page_limit(), routes_forms.address_limit(), routes_forms.email_limit()) == \
        ('7 per hour', '9 per hour', '2 per minute')
    text = (ROOT / '.env.example').read_text(encoding='utf-8') + (ROOT / 'docs/DEPLOY.md').read_text(encoding='utf-8')
    for name in ('REGISTRATION_PAGE_LIMIT', 'REGISTRATION_ADDRESS_LIMIT', 'REGISTRATION_EMAIL_LIMIT'):
        assert text.count(name) >= 2, name
