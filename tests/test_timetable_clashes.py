"""tests/test_timetable_clashes.py — UPG-629: the timetable page shows what is
really in two places at once. Nothing on it is invented.
"""
import datetime
import re

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user

DAY = (datetime.date.today() + datetime.timedelta(days=21)).isoformat()


@pytest.fixture
def host(real_app):
    app, db = real_app
    spoc = f"{_unique('ttspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(app, spoc, 'ClubSPOC')
    made = []

    def event(title, **fields):
        event_id = _create_event(client, db, _unique(title), fields.pop('date', DAY), team=False)
        db.collection('events').document(event_id).update(dict({'visibility': 'Public'}, **fields))
        made.append(event_id)
        return event_id

    def register(event_id, *emails, status='Confirmed', members=()):
        for email in emails:
            db.collection('registrations').document(_unique('REG')).set({
                'event_id': event_id, 'lead_email': email, 'lead_name': 'Asha', 'status': status, 'attendance': 'Pending',
                'members': [{'name': 'M', 'email': m} for m in members]})
    yield {'db': db, 'event': event, 'register': register,
           'page': lambda event_id: client.get(f'/spoc/schedule/optimize/{event_id}').get_data(as_text=True)}
    for event_id in made:
        db.collection('events').document(event_id).delete()
    db.collection('users').document(spoc).delete()


def _figures(page):
    return tuple(re.search(rf'data-{name}>([^<]*)<', page).group(1) for name in ('clashes', 'clear', 'students'))


def _items(page):
    return dict(re.findall(r'data-item="([^"]+)">(.*?)(?=data-item=|<div class="card")', page, re.S))


def _item(sid, time, end, room, title=None):
    return {'id': sid, 'time': time, 'end': end, 'room': room, 'title': title or f'Item {sid}'}


# ── Criterion 1 ─────────────────────────────────────────────────────────────

def test_an_event_without_a_schedule_shows_none_and_nothing_invented(host):
    event_id = host['event']('Empty Day')
    page = host['page'](event_id)
    assert _figures(page) == ('0', '0 of 0', '0 of 0')
    assert 'This event has no schedule yet' in page and f'/spoc/agenda/{event_id}' in page
    for made_up in ('Keynote', 'RoboWars', 'Resolved', '94.4', 'participant clashes', 'email blasts', 'Main Auditorium'):
        assert made_up not in page, made_up


def test_a_schedule_without_clashes_says_so(host):
    event_id = host['event']('Clear Day', agenda=[
        _item('a', '09:30', '10:30', 'Hall A'), _item('b', '10:30', '11:30', 'Hall A'), _item('c', '09:30', '10:30', 'Hall B')])
    page = host['page'](event_id)
    assert _figures(page)[:2] == ('0', '3 of 3') and 'data-free' not in page


# ── Criterion 2 ─────────────────────────────────────────────────────────────

def test_a_room_needed_twice_is_shown_with_a_time_that_is_free_and_taking_it_clears_the_clash(host):
    agenda = [_item('a', '10:00', '11:00', 'Hall A'), _item('b', '10:30', '11:30', 'hall a'), _item('c', '11:00', '12:00', 'Hall A')]
    event_id = host['event']('Busy Hall', agenda=agenda)
    page = host['page'](event_id)
    assert _figures(page)[0] == '2'                            # a with b, and b with c
    items = _items(page)
    assert 'needed twice at the same time' in items['b'] and 'data-free' not in items['a']
    free = {sid: re.search(r'is free (\d\d:\d\d)–(\d\d:\d\d)', html) for sid, html in items.items()}
    moved = [dict(i, time=free[i['id']].group(1), end=free[i['id']].group(2)) if free[i['id']] else i for i in agenda]
    assert moved != agenda
    host['db'].collection('events').document(event_id).update({'agenda': moved})
    assert _figures(host['page'](event_id))[:2] == ('0', '3 of 3')


def test_a_room_another_event_uses_is_shown_and_the_free_time_keeps_clear_of_it(host):
    host['event']('Neighbour', status='registration_open', agenda=[_item('x', '14:00', '16:00', 'Seminar Hall')])
    event_id = host['event']('Guest', agenda=[_item('a', '15:00', '16:00', 'Seminar Hall')])
    items = _items(host['page'](event_id))
    assert 'is also used by' in items['a'] and 'Neighbour' in items['a']
    assert 'Seminar Hall is free 16:00–17:00' in items['a']


def test_no_time_is_suggested_when_the_day_is_full_or_the_event_is_longer_than_a_day(host):
    full = host['event']('Full', agenda=[_item('a', '08:00', '21:00', 'Hall'), _item('b', '10:00', '11:00', 'Hall')])
    page = host['page'](full)
    assert _figures(page)[0] == '1' and 'data-free' not in page
    later = (datetime.date.fromisoformat(DAY) + datetime.timedelta(days=1)).isoformat()
    longer = host['event']('Longer', end_date=later, agenda=[_item('a', '10:00', '11:00', 'Hall'), _item('b', '10:00', '11:00', 'Hall')])
    page = host['page'](longer)
    assert 'If they are on different days, ignore this' in page and 'data-free' not in page


# ── Criterion 3 ─────────────────────────────────────────────────────────────

def test_students_in_two_events_at_once_are_counted_once(host):
    a, b, c = (f"{_unique(n)}@test.edu" for n in ('asha', 'binu', 'chitra'))
    mine = host['event']('Mine', time='10:00', end_time='12:00', status='registration_open')
    same = host['event']('Same Time', time='11:00', end_time='13:00', status='registration_open')
    also = host['event']('Also Then', time='10:30', end_time='11:30', status='in_progress')
    after = host['event']('Afternoon', time='14:00', end_time='16:00', status='registration_open')
    draft = host['event']('Draft', time='10:00', end_time='12:00', status='draft')
    next_day = host['event']('Next Day', time='10:00', end_time='12:00', status='registration_open',
                             date=(datetime.date.fromisoformat(DAY) + datetime.timedelta(days=1)).isoformat())
    host['register'](mine, a, b, members=[c])
    host['register'](same, a.upper(), c)
    host['register'](also, a)
    host['register'](same, b, status='Cancelled')
    for other in (after, draft, next_day):
        host['register'](other, b)
    page = host['page'](mine)
    assert _figures(page)[2] == '2 of 3'                       # Asha (in both others, once) and Chitra
    shared = page.split('Events that share your students')[1]
    assert shared.count('data-shared-event') == 2 and 'Same Time' in shared and 'Also Then' in shared
    assert '2 people are registered for both' in shared and '1 person is registered for both' in shared


def test_a_private_events_name_is_not_told(host):
    email = f"{_unique('dev')}@test.edu"
    mine = host['event']('Open One', time='10:00', end_time='12:00', status='registration_open')
    secret = host['event']('Hidden Panel', time='10:00', end_time='12:00', status='registration_open', visibility='Private')
    host['register'](mine, email)
    host['register'](secret, email)
    host['page'](mine)                                          # the messages of the events just made show once
    page = host['page'](mine)
    assert _figures(page)[2] == '1 of 1' and 'Hidden Panel' not in page and "Another event that isn't public" in page.replace('&#39;', "'")
