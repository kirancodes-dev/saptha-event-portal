"""
tests/test_calendar_files_cover_every_day.py — UPG-746: the calendar file and the
emails of an event longer than a day cover it from its first day to its last,
and a one-day event's file is as it was.
"""
import datetime
import re

import pytest

import services_registration_state as state
import utils_email
from services_venue import calendar_times, generate_calendar_feed_ics, generate_event_ics
from tests.test_event_day_faults import _set, gate  # noqa: F401  (an event with its organisers)

LONG = {'id': 'e1', 'title': 'Hack', 'date': '2027-01-15', 'time': '09:30', 'end_date': '2027-01-17'}


def _times(ics):
    text = ics.decode() if isinstance(ics, bytes) else ics
    return tuple(re.search(rf'{key}:(\S+)', text).group(1) for key in ('DTSTART', 'DTEND'))


# ── Criterion 1: the files ───────────────────────────────────────────────────

def test_the_event_pages_file_runs_to_the_last_day():
    assert _times(generate_event_ics(LONG)) == ('20270115T040000Z', '20270117T060000Z')          # two hours, on the last day
    assert _times(generate_event_ics(dict(LONG, end_time='17:00'))) == ('20270115T040000Z', '20270117T113000Z')
    # stored with the time it was saved as its end (UPG-47), or with the first day's end
    for end in ('2026-12-01T10:00:00+05:30', '2027-01-15T17:00:00+05:30'):
        assert calendar_times(dict(LONG, end_datetime=end))[1].isoformat() == '2027-01-17T06:00:00+00:00'
    assert '20270117T060000Z' in generate_calendar_feed_ics([LONG])


def test_a_one_day_events_file_is_as_it_was():
    day = dict(LONG, end_date='')
    want = ('20270115T040000Z', '20270115T060000Z')
    for event in (day, dict(day, end_date='2027-01-15'), dict(day, end_date='not a day')):
        assert _times(generate_event_ics(event)) == want
    short = dict(LONG, end_date='2027-01-15', end_datetime='2027-01-15T10:30:00+05:30')
    assert _times(generate_event_ics(short)) == ('20270115T040000Z', '20270115T050000Z')          # its own hour, not two
    one = utils_email.generate_ics_content('Quiz', '2027-01-15', 'Hall')
    assert _times(one) == ('20270115T090000', '20270115T120000')
    for last in ('', '2027-01-15', '2027-01-10', 'soon'):
        assert _times(utils_email.generate_ics_content('Quiz', '2027-01-15', 'Hall', last)) == _times(one)


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(utils_email, '_send',
                        lambda to, subject, html, attachments=None, **k: out.append((html, attachments or [])) or True)
    return out


def _invite(attachments):
    return _times(next(a['data'] for a in attachments if a['name'] == 'invite.ics'))


def test_every_email_with_a_calendar_file_covers_all_the_days(sent):
    last = state.later_last_day(LONG)
    assert last == '2027-01-17' and state.later_last_day(dict(LONG, end_date='')) == ''
    utils_email.send_registration_confirmed_email('a@test.edu', 'Asha', 'Hack', event_date=LONG['date'], last_day=last,
                                                  ticket=state.ticket_note(LONG))
    utils_email.send_ticket_email('a@test.edu', 'Asha', 'Hack', 'R1', event_date=LONG['date'], last_day=last)
    utils_email.send_set_password_email('a@test.edu', 'Asha', 'https://x.test/set', registration={
        'event_title': 'Hack', 'event_date': LONG['date'], 'last_day': last})
    assert [_invite(files) for _, files in sent] == [('20270115T090000', '20270117T120000')] * 3


def test_the_calendar_file_of_a_real_event(gate):  # noqa: F811
    eid = gate['event'](status='active')
    first = datetime.date.fromisoformat(gate['db'].collection('events').document(eid).get().to_dict()['date'][:10])
    last = first + datetime.timedelta(days=2)
    url = f'/events/{eid}/calendar.ics'
    before = _times(gate['app'].test_client().get(url).get_data())
    assert before[1].startswith(first.strftime('%Y%m%d'))
    _set(gate['db'], 'events', eid, end_date=last.isoformat())
    start, end = _times(gate['app'].test_client().get(url).get_data())
    assert start == before[0] and end.startswith(last.strftime('%Y%m%d'))


# ── Criterion 2: the new account's email ─────────────────────────────────────

def test_a_new_accounts_email_names_the_first_and_the_last_day(sent):
    for last in ('2027-01-17', ''):
        utils_email.send_set_password_email('a@test.edu', 'Asha', 'https://x.test/set', registration={
            'event_title': 'Hack', 'event_date': LONG['date'], 'last_day': last})
    words = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)) for html, _ in sent]
    assert '15 Jan 2027 to 17 Jan 2027' in words[0]
    assert '15 Jan 2027' in words[1] and '15 Jan 2027 to' not in words[1]


def test_the_people_who_send_them_pass_the_last_day(gate, monkeypatch):  # noqa: F811
    """The desk's ticket and a team member's email, from the event as stored."""
    import services_desk
    eid = gate['event'](status='active')
    first = gate['db'].collection('events').document(eid).get().to_dict()['date'][:10]
    last = (datetime.date.fromisoformat(first) + datetime.timedelta(days=1)).isoformat()
    _set(gate['db'], 'events', eid, end_date=last)
    event = dict(gate['db'].collection('events').document(eid).get().to_dict(), id=eid)
    out = []
    monkeypatch.setattr(utils_email, 'send_ticket_email', lambda *a, **k: out.append(k) or True)
    monkeypatch.setattr('tasks.email_tasks.ticket_qr_png', lambda reg_id: b'')
    assert services_desk.email_ticket(event, 'R1', 'a@test.edu', 'Asha') and out[0]['last_day'] == last
