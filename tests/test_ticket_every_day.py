"""
tests/test_ticket_every_day.py — UPG-683 on the real database layer: the entry
QR is on the student's ticket, on their dashboard and at its own address from
the day before the event until the event's last day, in India's date. It used to
lock again after the first day, so on day two of a three-day contest the ticket
said it would be "unlocked here 1 day before the event".
"""
import datetime

import pytest

import services_registration_state as registration_state
from tests import test_registration_edit as _edit
from tests.test_wallet_passes import wallet_keys  # noqa: F401  (fixture)

team = _edit.team   # the lead Lena, members Hima and Alif (UPG-225's fixture)


def _day(n):
    return (registration_state.today() + datetime.timedelta(days=n)).isoformat()


def _dates(t, first, last=None):
    fields = {'date': _day(first), 'end_date': _day(last) if last is not None else '', 'status': 'registration_closed',
              'start_datetime': f'{_day(first)}T09:00:00',
              'end_datetime': f'{_day(first if last is None else last)}T17:00:00'}
    t['db'].collection('events').document(t['event_id']).update(fields)


def _open(t):
    """Is the entry QR shown on the ticket, at its own address and on the dashboard?"""
    client, reg_id = t['lead_client'], t['reg_id']
    page = client.get(f'/ticket/{reg_id}').get_data(as_text=True)
    on_ticket = 'Scan at venue entry' in page
    assert on_ticket is not ('data-qr-closed' in page)      # the note in its place says when it opens
    image = client.get(f'/ticket/qr/{reg_id}').status_code
    assert image in (200, 403)
    dashboard = client.get('/participant/dashboard').get_data(as_text=True)
    return on_ticket, image == 200, f'src="/ticket/qr/{reg_id}"' in dashboard


@pytest.mark.parametrize('first, last', [(-1, 1), (-2, 0)], ids=['second of three days', 'last day'])
def test_the_qr_stays_open_on_every_day_of_the_event(team, first, last):
    _dates(team, first, last)
    assert _open(team) == (True, True, True)


def test_it_opens_the_day_before_and_not_sooner(team):
    _dates(team, 1, 3)
    assert _open(team) == (True, True, True)
    _dates(team, 2, 4)
    assert _open(team) == (False, False, False)


def test_it_closes_once_the_last_day_is_over(team):
    _dates(team, -3, -1)
    assert _open(team) == (False, False, False)
    _dates(team, -1)                                   # a one-day event that was yesterday
    assert _open(team) == (False, False, False)


def test_a_wallet_pass_can_be_added_on_the_second_day(team, wallet_keys):  # noqa: F811
    _dates(team, -1, 1)
    assert team['lead_client'].get(f"/ticket/{team['reg_id']}/wallet/apple.pkpass").status_code == 200
    _dates(team, 2, 3)
    assert team['lead_client'].get(f"/ticket/{team['reg_id']}/wallet/apple.pkpass").status_code == 403


def test_the_day_is_indias(monkeypatch):
    """At 01:00 in India on the 20th the server's clock, in UTC, still says the 19th."""
    event = {'date': '2026-11-21', 'end_date': '2026-11-22'}
    monkeypatch.setattr(registration_state, 'today', lambda: datetime.date(2026, 11, 20))
    assert registration_state.ticket_open(event)
    monkeypatch.setattr(registration_state, 'today', lambda: datetime.date(2026, 11, 19))
    assert not registration_state.ticket_open(event)
    assert registration_state.ticket_open({}) and registration_state.ticket_open({'date': 'to be decided'})


@pytest.mark.parametrize('status', ['cancelled', 'refunded', 'Cancelled'])
def test_a_cancelled_entry_has_no_qr_at_its_own_address_either(team, status):
    """UPG-723: the ticket page hid the QR of a cancelled entry, its picture's address still gave it."""
    _dates(team, 0)
    path = f"/ticket/qr/{team['reg_id']}"
    readers = (team['lead_client'], team['spoc'])            # the student, and the organiser who may preview any ticket
    assert [c.get(path).status_code for c in readers] == [200, 200]
    team['db'].collection('registrations').document(team['reg_id']).update({'status': status})
    assert [c.get(path).status_code for c in readers] == [403, 403]
