"""
tests/test_walk_in_desk.py — UPG-221 on the real database layer.

The walk-in desk registers someone on the event's own form: its questions, its
team and members, its seats, its fee and the privacy consent. The person is
let in by the same check-in the gate uses, and the emailed QR code is one the
scanner accepts.
"""
import datetime

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user

TODAY = datetime.date.today().isoformat()


@pytest.fixture
def desk(real_app, monkeypatch):
    flask_app, db = real_app
    import utils_email
    mail, tickets = [], []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html, *a, **k:
                        mail.append({'to': to, 'subject': subject, 'html': html}) or True)
    monkeypatch.setattr(utils_email, 'send_ticket_email', lambda to, name, title, reg_id, **k:
                        tickets.append(dict(k, to=to, name=name, reg_id=reg_id)) or True)
    spoc = f"{_unique('dspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    helper = f"{_unique('dhelp')}@test.edu"
    _user(db, helper, 'EventCoordinator')
    client = _login(flask_app, helper, 'EventCoordinator')
    made = []

    def event(team=False, fee=0, **fields):
        event_id = _create_event(owner, db, _unique('Desk Day'), TODAY, fee=fee, team=team)
        db.collection('events').document(event_id).update(
            dict({'coordinators': [helper], 'member_confirm': False}, **fields))
        made.append(event_id)
        return event_id

    def send(event_id, by=client, lead=None, **extra):
        lead = lead or f"{_unique('walk')}@test.edu"
        resp = by.post(f'/forms/submit/{event_id}', data=dict({
            'add': 'desk', 'privacy_consent': 'yes', 'full_name': 'Wanda Walk', 'email': lead,
            'phone': '9876501234', 'usn': '1sn22cs555'}, **extra))
        return resp, lead

    def regs(event_id, lead):
        return [d.to_dict() for d in db.collection('registrations').where('event_id', '==', event_id).stream()
                if d.to_dict().get('lead_email') == lead]

    def count(event_id):
        return int(db.collection('events').document(event_id).get().to_dict().get('registration_count') or 0)

    yield {'app': flask_app, 'db': db, 'client': client, 'helper': helper, 'event': event, 'send': send,
           'regs': regs, 'count': count, 'mail': mail, 'tickets': tickets}
    for event_id in made:
        db.collection('events').document(event_id).delete()


def _says(client):
    with client.session_transaction() as sess:
        return ' '.join(m for _, m in sess.pop('_flashes', []))


def test_the_desk_lists_todays_events_first_and_opens_each_ones_own_form(desk):
    later = desk['event'](date=(datetime.date.today() + datetime.timedelta(days=5)).isoformat())
    today = desk['event']()
    page = desk['client'].get(f'/coordinator/on_spot?event={today}').get_data(as_text=True)
    assert page.index(f'data-desk-event="{today}"') < page.index('data-desk-later') < page.index(f'data-desk-event="{later}"')
    assert f'href="/forms/register/{today}?add=desk"' in page
    assert 'Register the next person' in page                      # the one just used is marked
    form = desk['client'].get(f'/forms/register/{today}?add=desk').get_data(as_text=True)
    assert 'data-desk-note' in form and 'name="add" value="desk"' in form and 'Register and check in' in form
    assert 'href="/coordinator/on_spot"' in form                   # Back goes to the desk
    assert 'data-section="desk-payment"' not in form               # free: nothing about money
    assert 'data-add-team-note' not in form
    assert 'Exactly as they should appear on their ticket' in form and 'the ticket is emailed to them' in form
    assert 'Send me updates' not in form and 'emailed to you' not in form   # it speaks to whoever is at the desk


def test_an_event_of_several_days_is_on_today_on_each_of_its_days(desk):
    day = datetime.date.today()
    event_id = desk['event'](date=(day - datetime.timedelta(days=1)).isoformat(),
                             end_date=(day + datetime.timedelta(days=1)).isoformat())
    page = desk['client'].get('/coordinator/on_spot').get_data(as_text=True)
    row = page[page.index(f'data-desk-event="{event_id}"'):][:600]
    assert 'Today' in row


def test_a_team_with_the_events_own_questions_is_registered_counted_and_let_in(desk):
    event_id = desk['event'](team=True)
    desk['db'].collection('event_forms').document(event_id).set({'event_id': event_id, 'fields': [
        {'id': 'full_name', 'type': 'text', 'label': 'Full Name', 'required': True},
        {'id': 'email', 'type': 'email', 'label': 'Email', 'required': True},
        {'id': 'tshirt', 'type': 'text', 'label': 'T-shirt size', 'required': True}]})
    form = desk['client'].get(f'/forms/register/{event_id}?add=desk').get_data(as_text=True)
    assert 'T-shirt size' in form and 'member_1_name' in form

    mate = f"{_unique('dmate')}@test.edu"
    team = {'team_name': 'Door Crashers', 'member_1_name': 'Milo Mate', 'member_1_email': mate}
    resp, lead = desk['send'](event_id, **team)                    # the question isn't answered
    assert f'/forms/register/{event_id}?add=desk' in resp.headers['Location']
    assert desk['regs'](event_id, lead) == [] and desk['count'](event_id) == 0

    _says(desk['client'])
    resp, lead = desk['send'](event_id, tshirt='M', **team)
    assert resp.headers['Location'].endswith(f'/coordinator/on_spot?event={event_id}')
    [reg] = desk['regs'](event_id, lead)
    assert reg['status'] == 'Confirmed' and reg['team_name'] == 'Door Crashers' and reg['source'] == 'walk_in'
    assert [m['email'] for m in reg['members']] == [lead, mate]
    assert reg['form_answers']['tshirt'] == 'M' and reg['privacy_consent'] and reg['added_by'] == desk['helper']
    assert reg['payment_status'] == 'Free'
    assert reg['attendance'] == 'Present' and reg['attendance_days'] == [TODAY]
    assert desk['count'](event_id) == 1
    assert 'Door Crashers is registered' in (said := _says(desk['client'])) and 'Checked in.' in said


def test_a_paid_event_takes_its_own_fee_in_cash_or_by_upi(desk):
    event_id = desk['event'](fee=150)
    form = desk['client'].get(f'/forms/register/{event_id}?add=desk').get_data(as_text=True)
    assert 'data-section="desk-payment"' in form and 'name="payment_mode"' in form
    assert 'data-add-team-paid' not in form                        # the desk may take the fee

    resp, lead = desk['send'](event_id)
    assert f'/forms/register/{event_id}?add=desk' in resp.headers['Location']
    assert 'cash or UPI' in _says(desk['client']) and desk['regs'](event_id, lead) == []
    again = desk['client'].get(f'/forms/register/{event_id}?add=desk').get_data(as_text=True)
    assert 'id="payment_mode-error"' in again and f'value="{lead}"' in again     # what was typed is kept

    resp, lead = desk['send'](event_id, payment_mode='UPI')
    [reg] = desk['regs'](event_id, lead)
    assert (reg['payment_status'], float(reg['amount_paid']), reg['payment_mode']) == ('Paid', 150.0, 'UPI')
    assert reg['status'] == 'Confirmed' and reg['attendance'] == 'Present'
    assert '150 received by UPI' in _says(desk['client'])


def test_a_full_event_and_one_with_a_line_register_nobody(desk):
    full = desk['event'](limits={'max_participants': 1}, registration_count=1)
    assert 'No free seat' in desk['client'].get('/coordinator/on_spot').get_data(as_text=True)
    assert 'data-desk-full' in desk['client'].get(f'/forms/register/{full}?add=desk').get_data(as_text=True)
    resp, lead = desk['send'](full)
    assert 'Every seat is taken' in _says(desk['client'])
    assert desk['regs'](full, lead) == [] and desk['count'](full) == 1

    line = desk['event'](limits={'max_participants': 5}, waitlist_auto=False)
    wl_id = _unique('wl')
    desk['db'].collection('waitlists').document(wl_id).set({
        'event_id': line, 'email': f"{wl_id}@test.edu", 'status': 'waiting', 'joined_at': f'{TODAY} 08:00:00'})
    resp, lead = desk['send'](line)
    assert 'waitlist' in _says(desk['client']) and desk['regs'](line, lead) == []


def test_consent_is_still_asked_and_nobody_is_registered_twice(desk):
    event_id = desk['event']()
    resp, lead = desk['send'](event_id, privacy_consent='')
    assert desk['regs'](event_id, lead) == []
    _, lead = desk['send'](event_id)
    desk['send'](event_id, lead=lead)
    assert len(desk['regs'](event_id, lead)) == 1 and desk['count'](event_id) == 1


def test_the_emailed_qr_code_is_one_the_scanner_accepts(desk, monkeypatch):
    import utils_qr
    made = []
    real = utils_qr.generate_qr_base64
    monkeypatch.setattr(utils_qr, 'generate_qr_base64', lambda text, *a, **k: made.append(text) or real(text, *a, **k))
    event_id = desk['event']()
    _, lead = desk['send'](event_id)
    [reg] = desk['regs'](event_id, lead)
    [ticket] = [t for t in desk['tickets'] if t['to'] == lead]
    assert ticket['reg_id'] == reg['reg_id'] and ticket['qr_bytes'][:4] == b'\x89PNG'
    [code] = [m for m in made if '/ticket/verify/' in m][-1:]
    seen = desk['client'].post('/ticket/api/checkin', json={'token': code, 'event_id': event_id})
    assert seen.get_json()['status'] == 'already_in', seen.get_json()          # known, and in since the desk
    assert any('/set_password/' in m['html'] for m in desk['mail'] if m['to'] == lead)   # a new account's link


def test_a_team_the_spoc_did_not_select_is_registered_but_not_let_in(desk):
    import services_entry
    event_id = desk['event'](**{services_entry.SWITCH: True})
    _, lead = desk['send'](event_id)
    [reg] = desk['regs'](event_id, lead)
    said = _says(desk['client'])
    assert reg['status'] == 'Confirmed' and reg['attendance'] != 'Present' and not reg.get('attendance_days')
    assert 'Not checked in' in said and services_entry.REFUSED in said


def test_only_staff_of_the_event_and_only_once_it_is_published(desk):
    event_id = desk['event']()
    other = f"{_unique('dother')}@test.edu"
    _user(desk['db'], other, 'EventCoordinator')
    outsider = _login(desk['app'], other, 'EventCoordinator')
    student = f"{_unique('dstud')}@test.edu"
    _user(desk['db'], student, 'Student')
    for client in (outsider, _login(desk['app'], student, 'Student'), desk['app'].test_client()):
        assert client.get(f'/forms/register/{event_id}?add=desk').status_code == 403
        resp, lead = desk['send'](event_id, by=client)
        assert resp.status_code == 403 and desk['regs'](event_id, lead) == []
    for status in ('draft', 'cancelled'):
        off = desk['event'](status=status)
        assert desk['client'].get(f'/forms/register/{off}?add=desk').status_code == 403
        assert desk['send'](off)[0].status_code == 403


def test_the_older_quick_address_follows_the_same_rules(desk):
    simple = desk['event'](fee=80)
    walk = f"{_unique('quick')}@test.edu"
    quick = {'event_id': simple, 'email': walk, 'name': 'Quinn Quick', 'usn': '1sn22cs777', 'phone': '9876500000'}
    desk['client'].post('/coordinator/process_walkin', data=quick)
    assert desk['regs'](simple, walk) == [] and 'cash or UPI' in _says(desk['client'])
    desk['client'].post('/coordinator/process_walkin', data=dict(quick, payment_mode='Cash'))
    said = _says(desk['client'])
    [reg] = desk['regs'](simple, walk)
    assert float(reg['amount_paid']) == 80.0 and reg['payment_mode'] == 'Cash' and reg['attendance'] == 'Present', said
    assert reg['attendance_days'] == [TODAY] and desk['count'](simple) == 1
    team = desk['event'](team=True)
    resp = desk['client'].post('/coordinator/process_walkin', data=dict(quick, event_id=team))
    assert resp.headers['Location'].endswith(f'/forms/register/{team}?add=desk')   # a team needs the form
    assert desk['regs'](team, walk) == []
