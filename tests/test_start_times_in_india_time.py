"""
tests/test_start_times_in_india_time.py — UPG-648: a booked room keeps the
event's start in UTC. People still read 09:30, the transfer cut-off counts from
09:30, and only a real change of time tells the registered people.
"""
import datetime
import re

from services_automation import NotificationAutomationEngine
from services_registration_state import IST, day_text, event_when
from services_transfer import cutoff, event_start
from tests.test_event_creation import _create, _event_id, _form, spoc  # noqa: F401
from tests.test_integration_flow import _unique


def _booked(spoc, clock='09:30'):  # noqa: F811
    db = spoc['db']
    campus, block, room, title = _unique('campus'), _unique('block'), _unique('room'), _unique('Room Workshop')
    db.collection('campuses').document(campus).set({'name': 'Time Campus', 'slug': campus})
    db.collection('buildings').document(block).set({'campus_id': campus, 'name': 'Block T', 'code': block})
    db.collection('rooms').document(room).set({'building_id': block, 'name': 'Lab 9', 'capacity': 60})
    day = (datetime.date.today() + datetime.timedelta(days=20)).isoformat()
    form = _form('workshop', title, date=day, time=clock, end_date=day, end_time='12:30', reg_deadline=day, room_id=room)
    event_id = _event_id(_create(spoc['client'], form))
    db.collection('events').document(event_id).update({'status': 'registration_open', 'visibility': 'public'})
    return event_id, room, title, day, form


def _tidy(spoc, event_id, room):  # noqa: F811
    db = spoc['db']
    for name in ('registrations', 'venue_bookings'):
        for d in db.collection(name).where('event_id', '==', event_id).stream():
            db.collection(name).document(d.id).delete()
    db.collection('events').document(event_id).delete()
    db.collection('rooms').document(room).delete()


def test_every_place_reads_half_past_nine(spoc, monkeypatch):  # noqa: F811
    db = spoc['db']
    event_id, room, title, day, _ = _booked(spoc)
    try:
        event = db.collection('events').document(event_id).get().to_dict()
        assert event['start_datetime'].endswith('T04:00:00+00:00')      # as the booking keeps it
        when = f'{day_text(day)}, 09:30'
        assert event_when(event) == day_text(event['start_datetime']) == when

        page = spoc['app'].test_client().get(f'/events?q={title}').get_data(as_text=True)
        words = re.sub(r'\s+', ' ', re.sub(r'<script.*?</script>|<[^>]+>', ' ', page, flags=re.S))
        assert when in words and '04:00' not in words

        start = datetime.datetime.fromisoformat(f'{day}T09:30:00').replace(tzinfo=IST)
        assert event_start(event) == start
        assert cutoff({**event, 'transfer_cutoff_hours': 24}) == start - datetime.timedelta(hours=24)

        db.collection('registrations').document(_unique('REG')).set({
            'event_id': event_id, 'lead_email': f"{_unique('r')}@test.edu", 'lead_name': 'R', 'status': 'Confirmed'})
        sent = []
        monkeypatch.setattr(NotificationAutomationEngine, 'dispatch_trigger',
                            staticmethod(lambda _db, **kw: sent.append(kw) or {}))
        NotificationAutomationEngine.broadcast_event_trigger(db, event_id=event_id, trigger_name='on_event_reminder')
        assert [kw['context']['start_time'] for kw in sent] == [when]
    finally:
        _tidy(spoc, event_id, room)


def test_only_a_real_change_of_time_tells_people(spoc, monkeypatch):  # noqa: F811
    db = spoc['db']
    event_id, room, _, day, form = _booked(spoc)
    try:
        db.collection('registrations').document(_unique('REG')).set({
            'event_id': event_id, 'lead_email': f"{_unique('r')}@test.edu", 'lead_name': 'R', 'status': 'Confirmed'})
        sent = []
        monkeypatch.setattr(NotificationAutomationEngine, 'dispatch_trigger',
                            staticmethod(lambda _db, **kw: sent.append(kw) or {}))
        assert spoc['client'].post(f'/spoc/event/{event_id}/setup', data=form).status_code == 302
        assert sent == []
        assert spoc['client'].post(f'/spoc/event/{event_id}/setup', data={**form, 'time': '11:00'}).status_code == 302
        [notice] = sent
        assert f'{day_text(day)}, 11:00' in notice['custom_rule']['message']
    finally:
        _tidy(spoc, event_id, room)
