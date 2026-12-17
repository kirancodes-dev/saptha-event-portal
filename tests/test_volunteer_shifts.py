"""
tests/test_volunteer_shifts.py — UPG-167: volunteer sign-up and shift rota.

1. A full shift refuses more volunteers.
2. An approved volunteer can check in only at their event, during their shift window.
3. Attended shifts credit hours to the ledger once.
4. A rejected applicant has no staff access.
"""
import datetime

import pytest

import services_volunteer as sv
from services_permission import can
from tests.test_checkin_unified import _registration, _scan
from tests.test_integration_flow import _create_event, _login, _unique, _user

TODAY = datetime.date.today().isoformat()


def _at(hours_from_now):
    return (datetime.datetime.now() + datetime.timedelta(hours=hours_from_now)).isoformat(timespec='minutes')


@pytest.fixture
def rota(real_app):
    flask_app, db = real_app
    spoc_email = f"{_unique('vspoc')}@test.edu"
    _user(db, spoc_email, 'ClubSPOC')
    spoc = _login(flask_app, spoc_email, 'ClubSPOC')
    event_id = _create_event(spoc, db, _unique('Fest Day'), TODAY, fee=0, team=False)
    db.collection('events').document(event_id).update({'status': 'registration_open'})
    students = []
    for _ in range(3):
        email = f"{_unique('vstu')}@test.edu"
        _user(db, email, 'Student')
        students.append((email, _login(flask_app, email, 'Student')))
    return {'app': flask_app, 'db': db, 'spoc': spoc, 'spoc_email': spoc_email, 'event_id': event_id,
            'students': students}


def _add_shift(d, start, end, slots):
    d['spoc'].post(f"/spoc/event/{d['event_id']}/volunteers/shift",
                   data={'role': 'Gate', 'place': 'Main gate', 'start': start, 'end': end, 'slots': str(slots)})
    shifts = sv.shifts_for(d['db'], d['event_id'])
    return shifts[-1]


def _apply(d, client, shift_id):
    client.post(f'/volunteer/apply/{shift_id}')


def _app_of(d, email, shift_id):
    return next(a for a in sv.applications_for(d['db'], d['event_id'])
                if a['email'] == email and a['shift_id'] == shift_id)


def _decide(d, app_id, action):
    return d['spoc'].post(f"/spoc/event/{d['event_id']}/volunteers/app/{app_id}/{action}")


def test_a_full_shift_refuses_more_volunteers(rota):
    d = rota
    shift = _add_shift(d, _at(1), _at(3), 1)
    (a_email, a), (b_email, b), _ = d['students']
    _apply(d, a, shift['id'])
    _decide(d, _app_of(d, a_email, shift['id'])['id'], 'approve')
    # the shift is full: B can't apply, and the shift isn't listed as open any more
    _apply(d, b, shift['id'])
    assert not any(x['email'] == b_email for x in sv.applications_for(d['db'], d['event_id']))
    assert shift['id'] not in b.get('/volunteer').get_data(as_text=True)
    # and an organiser can't approve past the limit either
    with pytest.raises(sv.VolunteerError):
        d['db'].collection(sv.APPLICATIONS).document('VA-LATE-' + shift['id']).set(
            {'event_id': d['event_id'], 'shift_id': shift['id'], 'email': b_email, 'status': 'pending'})
        sv.approve(d['db'], 'VA-LATE-' + shift['id'])
    assert sv.shifts_for(d['db'], d['event_id'])[-1]['approved'] == 1


def test_an_approved_volunteer_checks_in_only_at_their_event_during_their_shift(rota):
    d = rota
    now_shift = _add_shift(d, _at(-1), _at(2), 2)
    (email, client), _, _ = d['students']
    _apply(d, client, now_shift['id'])
    _decide(d, _app_of(d, email, now_shift['id'])['id'], 'approve')
    gate = {'app': d['app'], 'db': d['db'], 'event_id': d['event_id']}
    reg_id, token = _registration(gate)
    assert client.get(f"/coordinator/scan/{d['event_id']}").status_code == 200
    resp = _scan(client, token, d['event_id'])
    assert resp.status_code == 200, resp.get_json()
    assert d['db'].collection('registrations').document(reg_id).get().to_dict()['attendance'] == 'Present'

    # Another event: refused
    other_id = _create_event(d['spoc'], d['db'], _unique('Other Day'), TODAY, fee=0, team=False)
    d['db'].collection('events').document(other_id).update({'status': 'registration_open'})
    _, other_token = _registration(dict(gate, event_id=other_id))
    assert _scan(client, other_token, other_id).status_code == 403

    # Outside the shift window: refused
    ev = d['db'].collection('events').document(d['event_id']).get().to_dict()
    me = {'user_id': email, 'role': 'Student'}
    assert can(me, 'check_in', dict(ev, id=d['event_id']), db=d['db'])
    later = datetime.datetime.now() + datetime.timedelta(hours=5)
    assert not sv.in_shift(ev, email, now=later)
    for s in ev['staff']:
        if s.get('email') == email:
            s['shift_windows'] = [{'start': _at(4), 'end': _at(6)}]
    d['db'].collection('events').document(d['event_id']).update({'staff': ev['staff']})
    _, token2 = _registration(gate)
    assert _scan(client, token2, d['event_id']).status_code == 403


def test_attended_shifts_credit_hours_to_the_ledger_once(rota):
    d = rota
    start = (datetime.datetime.now() + datetime.timedelta(hours=1)).replace(second=0, microsecond=0)
    shift = _add_shift(d, start.isoformat(timespec='minutes'),
                       (start + datetime.timedelta(hours=3, minutes=30)).isoformat(timespec='minutes'), 3)
    (email, client), _, _ = d['students']
    _apply(d, client, shift['id'])
    app_id = _app_of(d, email, shift['id'])['id']
    _decide(d, app_id, 'approve')
    before = client.get('/participant/ledger?format=json').get_json()['total_hours']
    _decide(d, app_id, 'attended')
    _decide(d, app_id, 'attended')   # twice: still once
    ledger = client.get('/participant/ledger?format=json').get_json()
    assert ledger['total_hours'] == pytest.approx(before + 3.5)
    assert len(ledger['volunteer_shifts']) == 1 and ledger['volunteer_shifts'][0]['hours'] == 3.5
    assert 'Volunteer shifts' in client.get('/participant/ledger').get_data(as_text=True)


def test_a_rejected_applicant_has_no_staff_access(rota):
    d = rota
    shift = _add_shift(d, _at(-1), _at(2), 2)
    (email, client), (other_email, other), _ = d['students']
    _apply(d, client, shift['id'])
    _decide(d, _app_of(d, email, shift['id'])['id'], 'reject')
    ev = d['db'].collection('events').document(d['event_id']).get().to_dict()
    assert not any(s.get('email') == email for s in ev.get('staff') or [])
    assert not can({'user_id': email, 'role': 'Student'}, 'check_in', dict(ev, id=d['event_id']), db=d['db'])
    _, token = _registration({'app': d['app'], 'db': d['db'], 'event_id': d['event_id']})
    assert _scan(client, token, d['event_id']).status_code == 403
    assert client.get(f"/coordinator/scan/{d['event_id']}").status_code == 302
    # approved then removed: access goes too
    _apply(d, other, shift['id'])
    app_id = _app_of(d, other_email, shift['id'])['id']
    _decide(d, app_id, 'approve')
    _decide(d, app_id, 'reject')
    ev = d['db'].collection('events').document(d['event_id']).get().to_dict()
    assert not any(s.get('email') == other_email for s in ev.get('staff') or [])


def test_only_the_events_organiser_manages_its_volunteers(rota):
    d = rota
    (email, client), _, _ = d['students']
    assert client.get(f"/spoc/event/{d['event_id']}/volunteers").status_code in (302, 403)
    other = f"{_unique('ospoc')}@test.edu"
    _user(d['db'], other, 'ClubSPOC')
    assert _login(d['app'], other, 'ClubSPOC').get(f"/spoc/event/{d['event_id']}/volunteers").status_code == 403
    assert d['spoc'].get(f"/spoc/event/{d['event_id']}/volunteers").status_code == 200
