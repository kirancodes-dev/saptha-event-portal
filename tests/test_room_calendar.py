"""UPG-507: a week grid of rooms against days, from the venue bookings."""
import datetime

from tests.test_integration_flow import _user, _login, _unique

import services_room_calendar as rc
from services_venue import create_or_update_venue_booking


def _room(db, name, **extra):
    campus, building, room = _unique('campus'), _unique('bldg'), _unique('room')
    db.collection('campuses').document(campus).set({'name': 'Test Campus', 'slug': campus})
    db.collection('buildings').document(building).set({'campus_id': campus, 'name': 'Block T', 'code': building})
    db.collection('rooms').document(room).set(dict({'building_id': building, 'name': f'{name} {room}'}, **extra))
    return room


def test_week_starts_on_monday():
    assert rc.week_start('2031-07-10') == datetime.date(2031, 7, 7)   # a Thursday
    assert rc.week_start('2031-07-07') == datetime.date(2031, 7, 7)
    assert rc.week_start('not-a-date', today=datetime.date(2031, 1, 1)) == datetime.date(2030, 12, 30)   # 1 Jan 2031 is a Wednesday


def test_grid_places_bookings_on_their_days(real_app):
    flask_app, db = real_app
    room = _room(db, 'Seminar', capacity=80)
    eid = _unique('ev')
    db.collection('events').document(eid).set({'id': eid, 'title': 'Robo Wars', 'status': 'draft', 'date': '2031-07-09'})
    create_or_update_venue_booking(db, room_id=room, start_time='2031-07-09 10:00', end_time='2031-07-09 13:00',
                                   event_id=eid, force=True)
    create_or_update_venue_booking(db, room_id=room, start_time='2031-07-11 15:00', end_time='2031-07-12 11:00',
                                   status='tentative', notes='Workshop hold', force=True)
    create_or_update_venue_booking(db, room_id=room, start_time='2031-07-08 09:00', end_time='2031-07-08 10:00',
                                   status='cancelled', force=True)
    data = rc.week(db, rc.week_start('2031-07-09'))
    row = next(r for r in data['rooms'] if r['room']['id'] == room)
    by_day = [[b['title'] for b in cell] for cell in row['cells']]
    assert by_day[2] == ['Robo Wars']                      # Wednesday
    assert row['cells'][2][0]['from'] == '10:00 AM'
    assert by_day[4] == ['Workshop hold'] and by_day[5] == ['Workshop hold']   # runs overnight
    assert row['cells'][5][0]['from'] == 'Earlier'
    assert by_day[1] == []                                 # the cancelled one is free


def test_page_for_admins_only(real_app):
    flask_app, db = real_app
    admin, spoc = f"{_unique('adm')}@test.edu", f"{_unique('spoc')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    _user(db, spoc, 'ClubSPOC')
    room = _room(db, 'Hall')
    a = _login(flask_app, admin, 'SuperAdmin')
    resp = a.get('/admin/venues/calendar?week=2031-07-09')
    assert resp.status_code == 200 and b'id="room-calendar"' in resp.data and room.encode() in resp.data
    assert b'week=2031-07-14' in resp.data and b'week=2031-06-30' in resp.data
    assert _login(flask_app, spoc, 'ClubSPOC').get('/admin/venues/calendar').status_code in (302, 403)
