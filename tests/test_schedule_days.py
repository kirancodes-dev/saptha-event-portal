"""
tests/test_schedule_days.py — UPG-285: on an event longer than a day a
schedule item can have a day. Rooms and people are checked day by day, every
page shows the schedule under its days, and "My agenda", its calendar file and
session check-in say the right day. A schedule without days is as it was.
"""
import csv
import datetime
import io
import re
import uuid

import pytest

import services_runsheet as runsheet
import services_sessions
from tests import test_checkin_unified as _gate
from tests.test_integration_flow import _create_event, _unique
from tests.test_runsheet import _agenda, _announcements, _form, _ids, _item
from tests.test_sessions import _session_scan

gate = _gate.gate
ONE = datetime.date.today()
TWO = ONE + datetime.timedelta(days=1)


def _label(number):
    day = ONE + datetime.timedelta(days=number - 1)
    return f"Day {number}, {day.day} {day.strftime('%b %Y')}"


def _fields(rows, **extra):
    return dict(_form(rows, **extra), **{'day[]': [str(r.get('day', '')) for r in rows]})


def _post(d, rows, **extra):
    return d['owner'].post(f"/spoc/agenda/{d['event_id']}", data=_fields(rows, **extra), follow_redirects=True)


def _update(d, **fields):
    d['db'].collection('events').document(d['event_id']).update(fields)


@pytest.fixture
def fest(gate):
    """The gate's event, today and tomorrow."""
    d = gate
    _update(d, end_date=TWO.isoformat(), end_datetime=f'{TWO.isoformat()}T17:00:00')
    return d


ROWS = [{'day': 2, 'time': '09:00', 'end': '10:00', 'title': 'Group dance', 'room': 'Main stage'},
        {'day': 1, 'time': '14:00', 'end': '15:00', 'title': 'Solo singing', 'room': 'Main stage', 'owner': 'Priya'},
        {'day': 1, 'time': '09:00', 'end': '10:00', 'title': 'Opening words', 'room': 'Main stage'}]


# ── Criterion 1 ─────────────────────────────────────────────────────────────

def test_one_room_at_one_time_is_refused_on_one_day_and_fine_on_two(fest):
    d = fest
    twice = [{'day': 1, 'time': '10:00', 'end': '11:00', 'title': 'Solo dance', 'room': 'Main stage', 'owner': 'Asha'},
             {'day': 1, 'time': '10:30', 'end': '11:30', 'title': 'Quiz', 'room': 'main stage', 'owner': 'Asha'}]
    page = _post(d, twice)
    text = page.get_data(as_text=True)
    assert page.status_code == 400 and 'The schedule was not saved.' in text and _agenda(d) == []
    assert 'is needed twice at the same time' in text and 'If they are on different days' not in text
    assert text.count('<option value="1" selected>') == 2                     # nothing chosen is lost

    text = _post(d, [twice[0], dict(twice[1], day=2)]).get_data(as_text=True)
    assert 'Schedule saved!' in text and 'Check this:' not in text            # nor is Asha in two places
    assert [i['day'] for i in _agenda(d)] == [1, 2]


def test_items_are_compared_by_their_days_and_without_a_day_as_before():
    a = dict(_item('a', '10:00', '11:00', 'Hall A'), day=1)
    b = dict(_item('b', '10:30', '11:30', 'Hall A'), day=1)
    asha = {'a': {'owner': 'Asha'}, 'b': {'owner': 'Asha'}}
    problems, warnings = runsheet.check([a, b], asha, one_day=False)
    assert [p['ids'] for p in problems] == [['a', 'b']] and 'responsible for two items' in warnings[0]['message']
    assert runsheet.check([a, dict(b, day=2)], asha, one_day=False) == ([], [])
    # one of them without a day: it may be the same day, so both are warnings
    loose = {k: v for k, v in b.items() if k != 'day'}
    problems, warnings = runsheet.check([a, loose], asha, one_day=False)
    assert problems == [] and len(warnings) == 2 and 'If they are on different days, ignore this.' in warnings[0]['message']


def test_a_day_must_be_one_of_the_events_and_a_one_day_event_has_none(gate):
    d = gate
    builder = d['owner'].get(f"/spoc/agenda/{d['event_id']}").get_data(as_text=True)
    assert 'name="day[]"' not in builder                                       # one day: not asked
    _post(d, [{'day': 2, 'time': '09:00', 'title': 'Talk'}])
    assert 'day' not in _agenda(d)[0]

    _update(d, end_date=TWO.isoformat())
    builder = d['owner'].get(f"/spoc/agenda/{d['event_id']}").get_data(as_text=True)
    assert builder.count('name="day[]"') == 2 and f'<option value="2">{_label(2)}</option>' in builder
    before = _agenda(d)
    page = _post(d, [{'day': 3, 'time': '09:00', 'title': 'Talk'}])
    assert page.status_code == 400 and 'is on day 3, and the event has 2 days' in page.get_data(as_text=True)
    assert _agenda(d) == before
    assert _post(d, [{'day': 2, 'time': '09:00', 'title': 'Talk'}]).status_code == 200

    # the event is cut to a day: no page says a day that is no longer there
    _update(d, end_date=ONE.isoformat())
    for client, path in ((d['student'], f"/event/{d['event_id']}"), (d['staff'], f"/coordinator/runsheet/{d['event_id']}")):
        text = client.get(path).get_data(as_text=True)
        assert 'Talk' in text and 'data-schedule-day' not in text


# ── Criterion 2: every schedule page is under its days ──────────────────────

def _headings(text):
    return re.findall(r'data-schedule-day>([^<]+)<', text)


def _in_order(text, *wanted):
    at = [text.index(w) for w in wanted]
    return at == sorted(at)


def test_every_schedule_page_shows_the_items_under_their_days(fest):
    d = fest
    assert 'Schedule saved!' in _post(d, ROWS).get_data(as_text=True)
    pages = {'public': (d['app'].test_client(), f"/event/{d['event_id']}"),
             'staff': (d['staff'], f"/coordinator/runsheet/{d['event_id']}"),
             'mine': (d['student'], f"/participant/agenda/{d['event_id']}"),
             'clashes': (d['owner'], f"/spoc/schedule/optimize/{d['event_id']}")}
    texts = {name: client.get(path).get_data(as_text=True) for name, (client, path) in pages.items()}
    for name, text in texts.items():
        assert _headings(text) == [_label(1), _label(2)], name
        assert _in_order(text, _label(1), 'Solo singing', _label(2), 'Group dance'), name
        assert 'times, not days' not in text, name
    assert _in_order(texts['staff'], 'Opening words', 'Solo singing', 'Group dance')      # by time within its day
    assert re.search(r'<li>%s, 14:00' % re.escape(_label(1)), texts['staff'])       # who is responsible, and which day

    # one without a day comes last, under its own heading
    loose = [dict(r, sid=_ids(d)[r['title']]) for r in ROWS] + [{'time': '08:00', 'title': 'Registration desk'}]
    _post(d, loose)
    text = d['app'].test_client().get(f"/event/{d['event_id']}").get_data(as_text=True)
    assert _headings(text) == [_label(1), _label(2), 'No day given'] and _in_order(text, 'Group dance', 'Registration desk')


def test_a_schedule_without_days_is_shown_as_it_was(fest):
    d = fest
    _post(d, [{k: v for k, v in r.items() if k != 'day'} for r in ROWS])
    assert all('day' not in i for i in _agenda(d))
    text = d['app'].test_client().get(f"/event/{d['event_id']}").get_data(as_text=True)
    assert _headings(text) == [] and _in_order(text, 'Group dance', 'Solo singing', 'Opening words')      # as it was typed
    text = d['staff'].get(f"/coordinator/runsheet/{d['event_id']}").get_data(as_text=True)
    assert _headings(text) == [] and _in_order(text, 'Group dance', 'Opening words', 'Solo singing')      # by time
    session = services_sessions.sessions_for(dict(d['db'].collection('events').document(d['event_id']).get().to_dict()))[0]
    assert services_sessions.label(session) == '09:00 Group dance'


# ── Criterion 3: My agenda, session check-in and the export say the day ─────

def test_the_calendar_file_puts_a_session_on_its_day_and_moves_with_the_event(fest):
    d = fest
    _post(d, ROWS[:1] + [{'time': '16:00', 'title': 'No day'}])
    for sid in _ids(d).values():
        d['student'].post(f"/participant/agenda/{d['event_id']}/star", data={'session_id': sid, 'on': '1'})

    def starts():
        text = d['student'].get(f"/participant/agenda/{d['event_id']}.ics").get_data(as_text=True)
        return re.findall(r'DTSTART:(\d{8})T', text)
    assert starts() == [TWO.strftime('%Y%m%d'), ONE.strftime('%Y%m%d')]       # without a day: the first, as before
    week = datetime.timedelta(days=7)
    _update(d, date=(ONE + week).isoformat(), end_date=(TWO + week).isoformat())
    assert starts() == [(TWO + week).strftime('%Y%m%d'), (ONE + week).strftime('%Y%m%d')]


def test_the_scanner_and_the_export_tell_two_sessions_of_one_name_apart_by_day(fest):
    d = fest
    _post(d, [{'day': n, 'time': '09:00', 'title': 'Rehearsal', 'room': 'Main stage'} for n in (1, 2)])
    first, second = services_sessions.sessions_for(d['db'].collection('events').document(d['event_id']).get().to_dict())
    for client, path in ((d['owner'], f"/spoc/scan/{d['event_id']}"), (d['staff'], f"/coordinator/scan/{d['event_id']}")):
        text = client.get(path).get_data(as_text=True)
        for session, number in ((first, 1), (second, 2)):
            assert re.search(rf'value="{session["id"]}">Session: {re.escape(_label(number))}, 09:00 Rehearsal', text), path

    reg_id, token = _gate._registration(d, lead_name='Asha Dancer')
    said = _session_scan(d['staff'], token, d['event_id'], second['id']).get_json()
    assert said['status'] == 'success' and said['session'] == f'{_label(2)}, 09:00 Rehearsal'
    assert services_sessions.attended(d['event_id']) == {reg_id: {second['id']}}
    rows = list(csv.reader(io.StringIO(d['owner'].get(f"/spoc/export_csv/{d['event_id']}").get_data(as_text=True))))
    head = next(r for r in rows if any(c.startswith('Session:') for c in r))
    assert [c for c in head if c.startswith('Session:')] == [f'Session: {_label(n)}, 09:00 Rehearsal' for n in (1, 2)]


# ── Criterion 4: a changed day is told; another event's room, day by day ────

def test_participants_are_told_when_an_item_moves_to_another_day(fest):
    d = fest
    _post(d, ROWS)
    rows = [dict(r, sid=_ids(d)[r['title']]) for r in ROWS]
    rows[1] = dict(rows[1], day=2)
    _post(d, rows, announce='1')
    assert [a['message'] for a in _announcements(d)] == [
        f'Schedule change: “Solo singing” is now on {_label(2)}, at 14:00 (was {_label(1)}).']
    _post(d, rows + [{'day': 2, 'time': '16:00', 'title': 'Prizes', 'room': 'Lawn'}], announce='1')
    assert any(f'New: “Prizes” on {_label(2)}, at 16:00 in Lawn.' in a['message'] for a in _announcements(d))


def test_a_room_another_event_uses_is_warned_about_on_that_day_only(fest):
    d = fest
    first = datetime.date(2060, 1, 1) + datetime.timedelta(days=uuid.uuid4().int % 9000)       # a day no other test is on
    second = first + datetime.timedelta(days=1)
    _update(d, date=first.isoformat(), end_date=second.isoformat())
    other = _create_event(d['owner'], d['db'], _unique('Next Door'), second.isoformat(), team=False)   # Hall A at 10:00
    here = {'time': '10:00', 'end': '11:00', 'title': 'Drama', 'room': 'Hall A'}
    assert 'is also used by' not in _post(d, [dict(here, day=1)]).get_data(as_text=True)
    assert 'is also used by' not in _post(d, [here]).get_data(as_text=True)       # no day: not known, so not said
    text = _post(d, [dict(here, day=2)]).get_data(as_text=True)
    assert re.search(r'Hall A is also used by .*Next Door.* at 10:00', text)
    # and the other way round: a one-day event is told about a longer event's item that day
    event = d['db'].collection('events').document(other).get().to_dict()
    said = runsheet.elsewhere(d['db'], other, event, [_item('x', '10:30', '11:30', 'Hall A')])
    assert len(said) == 1 and 'Hall A is also used by' in said[0]['message']


def test_the_clash_page_suggests_a_free_time_on_the_same_day(fest):
    d = fest
    _update(d, agenda=[dict(_item('a', '10:00', '11:00', 'Hall'), day=1), dict(_item('b', '10:00', '11:00', 'Hall'), day=1),
                       dict(_item('c', '11:00', '12:00', 'Hall'), day=2)])
    text = d['owner'].get(f"/spoc/schedule/optimize/{d['event_id']}").get_data(as_text=True)
    assert 'data-clashes>1<' in text and 'Hall is free 11:00–12:00' in text        # day 2's item doesn't fill day 1


# ── The builder ─────────────────────────────────────────────────────────────

def test_a_new_row_starts_on_the_day_of_the_row_above(fest):
    from tests.headless import ORIGIN, _serve_static, chromium
    d = fest
    _post(d, ROWS)
    path = f"/spoc/agenda/{d['event_id']}"
    html = d['owner'].get(path).get_data(as_text=True)
    p, browser = chromium()
    try:
        page = browser.new_page(viewport={'width': 375, 'height': 812})
        page.route('**/*', lambda r: r.fulfill(status=200, body=html, content_type='text/html; charset=utf-8')
                   if r.request.url == ORIGIN + path else _serve_static(r))
        page.goto(ORIGIN + path)
        days = page.locator('#rows-container select[name="day[]"]')
        assert [days.nth(i).input_value() for i in range(days.count())] == ['1', '1', '2']      # in day order
        page.get_by_role('button', name='Add item').click()
        assert days.count() == 4 and days.nth(3).input_value() == '2'
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    finally:
        browser.close()
        p.stop()
