"""
tests/test_fest_has_no_registration.py — UPG-685 on the real database layer: a
fest is never registered for; people register for the events in it. Its console
offered "Open registration" as the next step, and once that was pressed the
fest's own address took registrations, which led to a ticket for nothing.
"""
import datetime

import pytest

import services_event_steps as steps
import services_registration_state as rs
from tests.test_event_creation import _event_id, _create, _fest, _form, _day, _get, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _unique

TODAY = datetime.date(2031, 3, 10)


def _console(client):
    resp = client.get('/spoc/dashboard')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


@pytest.mark.parametrize('status', ['published', 'active', 'registration_open', 'registration_closed', 'in_progress'])
def test_a_fest_points_to_its_programme_whatever_stage_it_is_at(status):
    fest = {'id': 'f1', 'is_fest': True, 'status': status, 'date': '2031-03-09', 'end_date': '2031-03-12'}
    view = rs.state(fest, on=TODAY)
    assert view['key'] == 'programme' and not view['registerable'] and not view['action']


def test_a_fest_that_is_a_draft_cancelled_or_over_still_says_so():
    fest = {'id': 'f1', 'is_fest': True, 'date': '2031-03-09', 'end_date': '2031-03-12'}
    assert rs.state(dict(fest, status='draft'), on=TODAY)['key'] == 'unpublished'
    assert rs.state(dict(fest, status='cancelled'), on=TODAY)['key'] == 'cancelled'
    assert rs.state(dict(fest, status='completed'), on=TODAY)['key'] == 'ended'
    assert rs.state(dict(fest, status='registration_open'), on=datetime.date(2031, 3, 13))['key'] == 'ended'


def test_nobody_can_register_for_the_fest_itself(spoc):  # noqa: F811
    s = spoc
    fest = _fest(s)
    s['db'].collection('events').document(fest).update({'status': 'registration_open'})
    visitor = s['app'].test_client()
    page = visitor.get(f'/forms/register/{fest}').get_data(as_text=True)
    assert 'register for each event in its programme' in page and 'name="full_name"' not in page
    visitor.post(f'/forms/submit/{fest}', data={
        'privacy_consent': 'yes', 'full_name': 'Asha Rao', 'email': f"{_unique('fest')}@test.edu",
        'phone': '9876543210', 'usn': '1SN22CS300'})
    assert not list(s['db'].collection('registrations').where('event_id', '==', fest).stream())


def test_the_console_does_not_offer_to_open_a_fests_registration(spoc):  # noqa: F811
    s = spoc
    fest = _fest(s)
    s['client'].post(f'/spoc/event/{fest}/publish')
    assert _get(s['db'], fest)['status'] == 'published'
    first = steps.next_steps(fest, _get(s['db'], fest), 'draft')[0]
    assert not [x for x in steps.next_steps(fest, dict(_get(s['db'], fest), status='draft'), 'draft')
                if x[1].startswith('/forms/builder/')]
    assert first[0] == 'Events in this fest' and first[1] == f'/spoc/event/{fest}/review'
    console = _console(s['client'])
    assert 'Open registration' not in console and 'not for the fest' in console

    # One of its events still opens its own registration
    inside = _event_id(_create(s['client'], _form('quiz', _unique('Fest Quiz'), parent_event_id=fest,
                                                  date=_day(13), end_date=_day(13), reg_deadline=_day(11))))
    s['db'].collection('events').document(inside).update({'status': 'published'})
    assert steps.next_steps(inside, _get(s['db'], inside), 'draft')[0][0] == 'Open registration'
    assert 'Open registration' in _console(s['client'])

    # The move itself stays, in words that fit: it is the fest's only way on to its finish
    for state in ('registration_open', 'in_progress', 'completed'):
        s['client'].post(f'/spoc/event/{fest}/transition', data={'target_state': state})
        assert _get(s['db'], fest)['status'] == state
