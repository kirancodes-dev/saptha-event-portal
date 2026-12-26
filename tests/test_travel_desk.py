"""
tests/test_travel_desk.py — UPG-181: accommodation desk for outstation participants.

1. A request is stored with the registration and listed for the hospitality team only.
2. A full block refuses more allotments.
3. The ticket shows the allotted room after allotment.
"""
import datetime

import pytest

import services_stay as st
from tests.test_integration_flow import _create_event, _login, _unique, _user

SOON = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()


@pytest.fixture
def fest(real_app):
    flask_app, db = real_app
    spoc_email = f"{_unique('hspoc')}@test.edu"
    _user(db, spoc_email, 'ClubSPOC')
    spoc = _login(flask_app, spoc_email, 'ClubSPOC')
    event_id = _create_event(spoc, db, _unique('Outstation Fest'), SOON, fee=0, team=False)
    db.collection('events').document(event_id).update({'status': 'registration_open'})
    other_email = f"{_unique('ospoc')}@test.edu"
    _user(db, other_email, 'ClubSPOC')
    helper_email = f"{_unique('hosp')}@test.edu"
    _user(db, helper_email, 'Student')
    db.collection('events').document(event_id).update(
        {'staff': [{'email': helper_email, 'role': 'Hospitality', 'name': 'Desk'}]})
    spoc.post(f'/spoc/event/{event_id}/stay/settings', data={
        'enabled': 'on', 'check_in': SOON, 'check_out': SOON, 'note': 'Hostel rooms near the gate',
        'blocks': 'Girls hostel A, female, 1\nBoys hostel B, male, 5'})
    return {'app': flask_app, 'db': db, 'spoc': spoc, 'event_id': event_id,
            'other': _login(flask_app, other_email, 'ClubSPOC'), 'helper': _login(flask_app, helper_email, 'Student')}


def _register(d, gender, stay=True):
    email = f"{_unique('guest')}@test.edu"
    _user(d['db'], email, 'Student')
    client = _login(d['app'], email, 'Student')
    data = {'privacy_consent': 'yes', 'full_name': 'Out Station', 'email': email, 'phone': '9876543210',
            'usn': '1SN24CS200'}
    if stay:
        data.update(stay_needed='yes', stay_gender=gender, stay_note='Arriving the night before')
    resp = client.post(f"/forms/submit/{d['event_id']}", data=data)
    assert resp.status_code == 302
    (reg,) = [dict(x.to_dict(), id=x.id) for x in d['db'].collection('registrations')
              .where('event_id', '==', d['event_id']).stream() if x.to_dict().get('lead_email') == email]
    return reg, client


def _block(d, name):
    ev = d['db'].collection('events').document(d['event_id']).get().to_dict()
    return next(b for b in ev['accommodation']['blocks'] if b['name'] == name)


def test_a_request_is_stored_with_the_registration_and_shown_to_the_hospitality_team_only(fest):
    d = fest
    form = d['app'].test_client().get(f"/forms/register/{d['event_id']}").get_data(as_text=True)
    assert 'name="stay_needed"' in form and 'Hostel rooms near the gate' in form
    reg, guest = _register(d, 'female')
    assert reg['stay']['status'] == 'requested' and reg['stay']['gender'] == 'female'
    assert reg['stay']['note'] == 'Arriving the night before'
    plain, _ = _register(d, 'male', stay=False)
    assert 'stay' not in plain
    page = d['spoc'].get(f"/spoc/event/{d['event_id']}/stay")
    assert page.status_code == 200 and reg['lead_email'] in page.get_data(as_text=True)
    assert plain['lead_email'] not in page.get_data(as_text=True)
    assert reg['lead_email'] in d['helper'].get(f"/spoc/event/{d['event_id']}/stay").get_data(as_text=True)
    assert reg['lead_email'] in d['spoc'].get(f"/spoc/event/{d['event_id']}/stay.csv").get_data(as_text=True)
    # nobody else: the guest, another SPOC; and the helper can't change the settings
    for client in (guest, d['other']):
        assert client.get(f"/spoc/event/{d['event_id']}/stay").status_code == 403
        assert client.get(f"/spoc/event/{d['event_id']}/stay.csv").status_code == 403
    assert d['helper'].post(f"/spoc/event/{d['event_id']}/stay/settings", data={'blocks': ''}).status_code == 403
    # an event with no stay offered ignores the fields
    d['db'].collection('events').document(d['event_id']).update({'accommodation': {'enabled': False}})
    later, _ = _register(d, 'male')
    assert 'stay' not in later


def test_a_full_block_refuses_more_allotments(fest):
    d = fest
    girls = _block(d, 'Girls hostel A')
    first, _ = _register(d, 'female')
    second, _ = _register(d, 'female')
    boy, _ = _register(d, 'male')
    d['helper'].post(f"/spoc/event/{d['event_id']}/stay/{first['id']}/allot", data={'block_id': girls['id'], 'room': '101'})
    d['spoc'].post(f"/spoc/event/{d['event_id']}/stay/{second['id']}/allot", data={'block_id': girls['id'], 'room': '102'})
    get = lambda r: d['db'].collection('registrations').document(r['id']).get().to_dict()['stay']   # noqa: E731
    assert get(first)['status'] == 'allotted' and get(first)['room'] == '101'
    assert get(second)['status'] == 'requested'                         # the one bed is taken
    ev = dict(d['db'].collection('events').document(d['event_id']).get().to_dict(), id=d['event_id'])
    with pytest.raises(st.StayError):
        st.allot(d['db'], ev, second['id'], girls['id'], '103')
    with pytest.raises(st.StayError):                                    # blocks are by gender
        st.allot(d['db'], ev, boy['id'], girls['id'], '104')
    # releasing the bed frees it for the next one
    d['spoc'].post(f"/spoc/event/{d['event_id']}/stay/{first['id']}/release")
    d['spoc'].post(f"/spoc/event/{d['event_id']}/stay/{second['id']}/allot", data={'block_id': girls['id'], 'room': '102'})
    assert get(second)['status'] == 'allotted'
    assert d['other'].post(f"/spoc/event/{d['event_id']}/stay/{boy['id']}/allot",
                           data={'block_id': _block(d, 'Boys hostel B')['id']}).status_code == 403


def test_the_ticket_shows_the_allotted_room(fest):
    d = fest
    reg, guest = _register(d, 'male')
    ticket = guest.get(f"/ticket/{reg['id']}").get_data(as_text=True)
    assert 'Stay requested' in ticket and 'room 7' not in ticket
    d['spoc'].post(f"/spoc/event/{d['event_id']}/stay/{reg['id']}/allot",
                   data={'block_id': _block(d, 'Boys hostel B')['id'], 'room': '7'})
    ticket = guest.get(f"/ticket/{reg['id']}").get_data(as_text=True)
    assert 'Boys hostel B, room 7' in ticket
    d['spoc'].post(f"/spoc/event/{d['event_id']}/stay/{reg['id']}/check_in")
    assert d['db'].collection('registrations').document(reg['id']).get().to_dict()['stay']['status'] == 'checked_in'
    assert 'Boys hostel B, room 7' in guest.get(f"/ticket/{reg['id']}").get_data(as_text=True)
