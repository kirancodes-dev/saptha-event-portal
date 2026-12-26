"""
tests/test_admin_event_table_tools.py — UPG-747: a row of the admin's event
table has only the buttons its kind of event uses (the coordinator's card has
since UPG-709), and Publish asks before it ends an event nobody has marked.
"""
import re

import pytest

import services_event_tools as event_tools
from services_event_types import TYPES

WINDOWS = ('allocateModal', 'eliminateModal', 'publishModal')
TITLES = ('Allocate Rooms', 'Next Round', 'Publish Results')


@pytest.fixture
def table(admin_client, mock_db):
    def put(kind, **more):
        spec = TYPES[kind]
        event = dict(title=f'One {kind}', event_type=kind, category=spec['category'], is_fest=spec['fest'],
                     status='registration_open', date='2027-03-10', venue='Hall', spoc_id='spoc@test.edu')
        event.update(event_tools.updates(event_tools.default_tools(spec)), **more)
        mock_db.collection('events').document(kind).set(event)

    def row(kind):
        """The row of the event and its windows: (titles of its buttons, its windows, the page)."""
        page = admin_client.get('/admin/dashboard').get_data(as_text=True)
        tr = next(r for r in re.findall(r'<tr data-title=.*?</tr>', page, re.S) if f'One {kind}' in r)
        return ([t for t in TITLES if f'title="{t}"' in tr],
                [w for w in WINDOWS if f'id="{w}{kind}"' in page], page)
    return {'put': put, 'row': row, 'client': admin_client, 'db': mock_db}


def test_a_workshop_has_none_of_the_three_and_a_hackathon_all(table):
    table['put']('workshop')
    table['put']('hackathon')
    titles, windows, page = table['row']('workshop')
    assert (titles, windows) == ([], [])
    assert table['row']('hackathon')[:2] == (list(TITLES), list(WINDOWS))
    for kind in ('workshop', 'hackathon'):       # what every event has stays
        assert f'data-bs-target="#editEventModal{kind}"' in page and f'data-bs-target="#assignStaffModal{kind}"' in page


@pytest.mark.parametrize('kind', TYPES)
def test_every_kind_has_the_buttons_of_its_own_tools(table, kind):
    table['put'](kind)
    tools = event_tools.DEFAULT_TOOLS.get(kind, ())
    uses = [t for t, there in zip(TITLES, ('judging' in tools and kind != 'fest', 'rounds' in tools,
                                           event_tools.competing(tools))) if there]
    titles, windows, page = table['row'](kind)
    assert titles == uses and windows == [w for t, w in zip(TITLES, WINDOWS) if t in uses]
    assert page.count('<div') == page.count('</div>')      # a window left out leaves nothing open


def test_an_event_of_no_known_kind_keeps_all_three(table):
    table['db'].collection('events').document('old').set({
        'title': 'One old', 'status': 'active', 'date': '2027-03-10', 'category': 'Technical'})
    assert table['row']('old')[0] == list(TITLES)


def test_publishing_with_nobody_marked_needs_the_tick(table):
    table['put']('hackathon', status='in_progress')
    db, client = table['db'], table['client']
    db.collection('registrations').document('r1').set({
        'event_id': 'hackathon', 'team_name': 'Alpha', 'lead_name': 'Asha', 'lead_email': 'asha@test.edu',
        'status': 'Confirmed', 'attendance': 'Present'})

    def window():
        page = table['row']('hackathon')[2]
        return page[page.index('id="publishModalhackathon"'):page.index('id="editEventModalhackathon"')]
    assert 'name="no_marks"' in window() and re.search(r'name="no_marks"[^>]*required', window())

    def status():
        return db.collection('events').document('hackathon').get().to_dict()['status']
    client.post('/coordinator/publish_results/hackathon')
    assert status() == 'in_progress'                       # not without the tick
    client.post('/coordinator/publish_results/hackathon', data={'no_marks': 'yes'})
    assert status() == 'completed'


def test_once_someone_is_marked_nothing_is_asked(table):
    table['put']('hackathon', status='in_progress')
    table['db'].collection('registrations').document('r1').set({
        'event_id': 'hackathon', 'team_name': 'Alpha', 'lead_name': 'Asha', 'lead_email': 'asha@test.edu',
        'status': 'Confirmed', 'attendance': 'Present', 'scores': {'j@test.edu': {'total': 8}}})
    assert 'name="no_marks"' not in table['row']('hackathon')[2]
