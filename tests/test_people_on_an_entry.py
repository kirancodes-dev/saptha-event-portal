"""
tests/test_people_on_an_entry.py — UPG-697 on the real database layer: the
stage manager and the results page count the people on an entry the same way,
with the lead counted once. Both added one for a lead who is already in the
member list, so a duo was "3 performers" and "3 people".
"""
import re

import pytest

from services_registration_state import people_count
from tests.test_event_creation import _create, _day, _event_id, _form, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _unique

LEAD = {'name': 'Asha Rao', 'email': 'asha@test.edu', 'role': 'Lead'}
OTHERS = [{'name': n, 'email': f'{n.lower()}@test.edu', 'role': 'Member'} for n in ('Bina', 'Chirag', 'Divya')]


def _entry(members, **fields):
    return dict({'lead_name': 'Asha Rao', 'lead_email': 'asha@test.edu', 'members': members}, **fields)


@pytest.mark.parametrize('entry, people', [
    (_entry([LEAD]), 1), (_entry([]), 1), (_entry(None), 1),
    (_entry([LEAD, OTHERS[0]]), 2), (_entry([LEAD] + OTHERS), 4),
    (_entry(OTHERS), 4),                                                      # an old entry: the lead isn't listed
    (_entry([dict(LEAD, role='', email='ASHA@test.edu')] + OTHERS), 4),       # listed, with no role
    (_entry([{'name': 'asha rao'}, {'name': 'Bina'}]), 2),                    # names only
    (_entry([{'name': 'Bina'}, {'name': 'Chirag'}], lead_email=''), 3)],
    ids=['solo', 'nobody listed', 'no list', 'duo', 'team of 4', 'old: lead not listed', 'lead without a role',
         'names only', 'no emails at all'])
def test_the_lead_is_counted_once(entry, people):
    assert people_count(entry) == people


def test_the_stage_and_the_results_say_how_many_there_are(spoc):  # noqa: F811
    s = spoc
    event_id = _event_id(_create(s['client'], _form('cultural_competition', _unique('Dance'), date=_day(0),
                                                    end_date=_day(0), reg_deadline=_day(0))))
    entries = {'Solo Star': [LEAD], 'Duo Dhwani': [LEAD, OTHERS[0]], 'Team Tandav': [LEAD] + OTHERS, 'Old Entry': OTHERS}
    for i, (team, members) in enumerate(entries.items()):
        lead = f'asha{i}@test.edu'                                            # one entry a lead
        s['db'].collection('registrations').document(_unique('REG')).set(_entry(
            [dict(m, email=lead) if m is LEAD else m for m in members], lead_email=lead, event_id=event_id,
            team_name=team, status='confirmed', registered_at=f'2026-10-01 10:00:{i:02d}',
            attendance='Present', scores={'j1': {'total': 40 - i}}))
    s['db'].collection('events').document(event_id).update({'status': 'in_progress'})
    s['client'].post(f'/cultural/{event_id}/order', data={'method': 'registration'})

    def counts(path, word):
        page = s['client'].get(path).get_data(as_text=True)
        page = page[page.index('<tbody>'):]
        rows = {team: next(r for r in page.split('<tr')[1:] if team in r) for team in entries}
        return {team: [int(n) for n in re.findall(rf'(\d+) {word}', row)] for team, row in rows.items()}
    right = {'Solo Star': [], 'Duo Dhwani': [2], 'Team Tandav': [4], 'Old Entry': [4]}       # one person needs no count
    assert counts(f'/cultural/{event_id}', 'performer') == right
    assert counts(f'/spoc/results/{event_id}', '(?:people|person)') == right
