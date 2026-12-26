"""
tests/test_moving_an_event_moves_its_room.py — UPG-651: a new day, time or room
takes the event's booking with it, from any of the three edit forms.
"""
import datetime

import pytest

from services_registration_state import IST, india_time
from services_transfer import event_start
from tests.test_event_creation import spoc  # noqa: F401
from tests.test_start_times_in_india_time import _booked, _tidy


def _day(day, add):
    return (datetime.date.fromisoformat(day) + datetime.timedelta(days=add)).isoformat()


def _event(db, event_id):
    return db.collection('events').document(event_id).get().to_dict()


def _holds(db, event_id):
    """The event's live bookings: (room, start, end, status) in India time."""
    rows = [b.to_dict() for b in db.collection('venue_bookings').where('event_id', '==', event_id).stream()]
    return [(b['room_id'], india_time(b['start_time'])[:16], india_time(b['end_time'])[:16], b['status'])
            for b in rows if b['status'] != 'cancelled']


@pytest.fixture
def booked(spoc):  # noqa: F811
    event_id, room, title, day, form = _booked(spoc)
    yield {**spoc, 'id': event_id, 'room': room, 'title': title, 'day': day, 'form': form}
    _tidy(spoc, event_id, room)


def _short(d, **change):
    return d['client'].post(f"/spoc/edit_event/{d['id']}", data={'title': d['title'], 'date': d['day'], 'time': '09:30', **change})


@pytest.mark.parametrize('which', ['short form', 'coordinator form', 'create steps'])
def test_the_booking_goes_with_the_event(booked, which):
    d, db, new = booked, booked['db'], _day(booked['day'], 5)
    assert _holds(db, d['id']) == [(d['room'], f"{d['day']}T09:30", f"{d['day']}T12:30", 'tentative')]
    clock = '11:00'
    if which == 'short form':
        assert _short(d, date=new, time=clock).status_code == 302
    elif which == 'create steps':
        form = {**d['form'], 'date': new, 'end_date': new, 'reg_deadline': new, 'time': clock, 'end_time': '14:00'}
        assert d['client'].post(f"/spoc/event/{d['id']}/setup", data=form).status_code == 302
    else:                                                     # it asks for the day only
        clock = '09:30'
        d['client'].post(f"/coordinator/edit_event/{d['id']}", data={'title': d['title'], 'date': new, 'venue': 'Lab 9'})
    end = f'{int(clock[:2]) + 3}:{clock[3:]}'
    assert _holds(db, d['id']) == [(d['room'], f'{new}T{clock}', f'{new}T{end}', 'tentative')]
    event = _event(db, d['id'])
    assert event_start(event) == datetime.datetime.fromisoformat(f'{new}T{clock}').replace(tzinfo=IST)
    assert event['end_date'] == new
    assert {india_time(event[k])[:16] for k in ('start_datetime', 'startDatetime') if event.get(k)} == {f'{new}T{clock}'}


def test_a_taken_room_saves_nothing_and_names_who_has_it(booked, spoc):  # noqa: F811
    d, db, new = booked, booked['db'], _day(booked['day'], 5)
    other = db.collection('events').document()
    other.set({'title': 'Robotics Expo', 'date': new, 'status': 'published', 'organizer': {'spoc_email': 'x@test.edu'}})
    hold = db.collection('venue_bookings').document(f"vb-{d['room']}")
    hold.set({'room_id': d['room'], 'event_id': other.id, 'start_time': f'{new} 10:00', 'end_time': f'{new} 12:00',
              'status': 'confirmed'})
    try:
        before, held = _event(db, d['id']), _holds(db, d['id'])
        page = d['client'].post(f"/spoc/edit_event/{d['id']}", follow_redirects=True,
                                data={'title': 'New name', 'date': new, 'time': '11:00'}).get_data(as_text=True)
        assert 'Robotics Expo' in page
        d['client'].post(f"/coordinator/edit_event/{d['id']}", data={'title': 'New name', 'date': new, 'venue': 'Lab 9'})
        assert (_event(db, d['id']), _holds(db, d['id'])) == (before, held)
        # half past twelve is free
        assert _short(d, date=new, time='12:30').status_code == 302
        assert _holds(db, d['id'])[0][1] == f'{new}T12:30'
    finally:
        hold.delete()
        other.delete()


def test_an_edit_that_moves_nothing_and_an_event_without_a_room(booked):
    d, db = booked, booked['db']
    before, held = _event(db, d['id']), _holds(db, d['id'])
    assert _short(d, title='Renamed').status_code == 302
    after = _event(db, d['id'])
    assert after['title'] == 'Renamed' and _holds(db, d['id']) == held
    assert [after[k] for k in ('date', 'time', 'start_datetime', 'end_datetime')] == [
        before[k] for k in ('date', 'time', 'start_datetime', 'end_datetime')]

    # The room taken away in the create steps is free again; the event still moves
    new = _day(d['day'], 3)
    form = {k: v for k, v in d['form'].items() if k != 'room_id'}
    assert d['client'].post(f"/spoc/event/{d['id']}/setup", data=form).status_code == 302
    assert _holds(db, d['id']) == []
    assert _short(d, date=new, time='15:00').status_code == 302
    event = _event(db, d['id'])
    assert (event['date'], event['time'], india_time(event['start_datetime'])[:16]) == (new, '15:00', f'{new}T15:00')
    assert _holds(db, d['id']) == []

    # A room chosen for a running event is held for it at once
    db.collection('events').document(d['id']).update({'status': 'registration_open'})
    assert _short(d, date=new, time='15:00', room_id=d['room']).status_code == 302
    assert [(h[0], h[1], h[3]) for h in _holds(db, d['id'])] == [(d['room'], f'{new}T15:00', 'confirmed')]


def test_a_booking_that_cannot_move_is_said_not_hidden(booked, monkeypatch):
    import services_venue

    def broken(*_args):
        raise RuntimeError('no answer')
    monkeypatch.setattr(services_venue, '_move_booking', broken)
    d, new = booked, _day(booked['day'], 5)
    page = d['client'].post(f"/spoc/edit_event/{d['id']}", follow_redirects=True,
                            data={'title': d['title'], 'date': new, 'time': '11:00'}).get_data(as_text=True)
    assert "its room couldn&#39;t be booked" in page or "its room couldn't be booked" in page
    assert _event(booked['db'], d['id'])['date'] == new
