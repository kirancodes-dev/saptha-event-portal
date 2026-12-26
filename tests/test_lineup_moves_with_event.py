"""
tests/test_lineup_moves_with_event.py — UPG-699: the running order's own day
moves with the event, from any of the three edit forms. The public line-up kept
showing the day the event was first planned for.
"""
import re

import pytest

import services_cultural as sc
from services_registration_state import day_text
from tests.test_event_creation import _create, _day, _event_id, _form, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _unique

FIRST, SECOND = 10, 11   # a two-day event, days from today
SLOTS = ['11:00', '11:12', '11:24']


@pytest.fixture
def contest(spoc):  # noqa: F811
    s = spoc

    def make(kind='cultural_competition', day=SECOND):
        extra = {'detail_cultural_show__performers': 'Raga Trio\nKathak by Leela\nThe Hostel Band'} if kind == 'cultural_show' else {}
        form = _form(kind, _unique('Solo Singing'), date=_day(FIRST), end_date=_day(SECOND), **extra)
        event_id = _event_id(_create(s['client'], form))
        ref = s['db'].collection('events').document(event_id)
        ref.update({'status': 'registration_open', 'visibility': 'public'})
        if kind == 'cultural_show':
            people = sc.typed_performers(ref.get().to_dict())
        else:
            people = [{'id': f'r{i}', 'name': name} for i, name in enumerate(('Asha', 'Bilal', 'Chitra'))]
        ref.update({'stage': sc.build(people, 'registration', date=_day(day), start='11:00', minutes=10, changeover=2)})
        return event_id, form

    def lineup(event_id):
        page = s['app'].test_client().get(f'/cultural/lineup/{event_id}').get_data(as_text=True)
        times = re.findall(r'\b11:\d\d\b', re.sub(r'<(script|style).*?</\1>', '', page, flags=re.S))
        return page, sorted(set(times))   # the next act's time is on the page twice
    return dict(s, make=make, lineup=lineup, stage=lambda i: s['db'].collection('events').document(i).get().to_dict()['stage'])


def _move(c, event_id, form, which, days):
    first, last = _day(FIRST + days), _day(SECOND + days)
    if which == 'short form':
        return c['client'].post(f'/spoc/edit_event/{event_id}', data={'title': form['title'], 'date': first, 'time': '10:00'})
    if which == 'coordinator form':
        return c['client'].post(f'/coordinator/edit_event/{event_id}',
                                data={'title': form['title'], 'date': first, 'venue': 'Main auditorium'})
    return c['client'].post(f'/spoc/event/{event_id}/setup',
                            data={**form, 'date': first, 'end_date': last, 'reg_deadline': first})


@pytest.mark.parametrize('which', ['short form', 'coordinator form', 'create steps'])
@pytest.mark.parametrize('kind', ['cultural_competition', 'cultural_show'])
def test_the_lineup_moves_two_days_with_the_event(contest, kind, which):
    c = contest
    event_id, form = c['make'](kind)
    page, times = c['lineup'](event_id)
    assert day_text(_day(SECOND)) in page and times == SLOTS
    assert _move(c, event_id, form, which, 2).status_code == 302
    page, times = c['lineup'](event_id)
    assert day_text(_day(SECOND + 2)) in page and day_text(_day(SECOND)) not in page
    assert times == SLOTS


@pytest.mark.parametrize('which', ['short form', 'coordinator form', 'create steps'])
def test_an_edit_that_keeps_the_day_leaves_the_lineup(contest, which):
    c = contest
    event_id, form = c['make']()
    before = c['stage'](event_id)
    assert _move(c, event_id, dict(form, title='A new name'), which, 0).status_code == 302
    assert c['stage'](event_id) == before


def test_only_a_known_day_moves():
    stage = {'date': '2026-12-29', 'acts': [{'id': 'a'}]}
    moved = sc.moved_stage({'date': '2026-12-28', 'stage': stage}, {'date': '2026-12-30'})
    assert moved == {'stage': dict(stage, date='2026-12-31')} and stage['date'] == '2026-12-29'
    for event, updates in (({'date': '2026-12-28'}, {'date': '2026-12-30'}),                             # no running order
                           ({'date': '2026-12-28', 'stage': dict(stage, date='')}, {'date': '2026-12-30'}),  # follows the event
                           ({'date': 'TBA', 'stage': stage}, {'date': '2026-12-30'}),
                           ({'date': '2026-12-28', 'stage': stage}, {'title': 'New name'})):
        assert sc.moved_stage(event, updates) == {}
