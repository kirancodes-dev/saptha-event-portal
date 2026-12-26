"""
UPG-664: the board of a hackathon's projects (/hackathon/pipeline) opens when
there are projects on it. The event's staff see them all with their marks; a
team sees its own, and everybody's once the results are out, never the marks.
"""
import datetime
import re
import uuid

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')


@pytest.fixture
def board(real_app):
    app, db = real_app
    n = _unique('b').split('-')[1]
    owner = f'owner-{n}@test.edu'
    _user(db, owner, 'ClubSPOC')
    spoc = _login(app, owner, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
    event_id = _create_event(spoc, db, _unique('Hack'), day)
    db.collection('events').document(event_id).update({'event_type': 'hackathon'})
    clients, subs = {'spoc': spoc, 'anon': app.test_client()}, {}
    for team, title in (('Rivals', 'Secret Rival Idea'), ('Makers', 'Smart Campus')):
        lead = f'{team.lower()}-{n}@test.edu'
        _user(db, lead, 'Student')
        reg_id, subs[team] = str(uuid.uuid4()), str(uuid.uuid4())
        db.collection('registrations').document(reg_id).set({
            'event_id': event_id, 'team_name': team, 'lead_name': team, 'lead_email': lead, 'status': 'confirmed',
            'members': [{'role': 'Lead', 'name': team, 'email': lead}]})
        db.collection('project_submissions').document(subs[team]).set({
            'event_id': event_id, 'registration_id': reg_id, 'team_name': team, 'project_title': title,
            'total_score': 7.5, 'solution_overview': 'words ' * 40})
        clients[team] = _login(app, lead, 'Student')
    return {'db': db, 'id': event_id, 'c': clients, 'subs': subs, 'url': f'/hackathon/pipeline/{event_id}'}


def _open(b, who):
    resp = b['c'][who].get(b['url'])
    assert resp.status_code == 200, who
    return resp.get_data(as_text=True)


def test_staff_see_every_project_with_its_marks_and_a_link(board):
    html = _open(board, 'spoc')
    assert 'Smart Campus' in html and 'Secret Rival Idea' in html and '7.5 / 10' in html
    for sub in board['subs'].values():
        assert f'/hackathon/project/{sub}' in html
    assert 'aria-label="Stage of Smart Campus"' in html
    # the stage list keeps the room its arrow needs, and each heading can be read on its background
    stages = re.findall(r'<select[^>]*class="([^"]*)"', html)
    assert len(stages) == 2 and not any(re.search(r'\b(px|pe|p)-\d', c) for c in stages)
    assert not re.search(r'card-header bg-(primary|success)', html)


def test_a_team_sees_its_own_project_until_the_results_are_out(board):
    mine = _open(board, 'Makers')
    assert 'Smart Campus' in mine and 'Secret Rival Idea' not in mine
    assert 'once the results are out' in mine and '7.5' not in mine and 'Move Stage' not in mine
    nobody = _open(board, 'anon')
    assert 'Smart Campus' not in nobody and 'Secret Rival Idea' not in nobody

    board['db'].collection('events').document(board['id']).update({'results_published': True})
    for who in ('Makers', 'anon'):
        html = _open(board, who)
        assert 'Smart Campus' in html and 'Secret Rival Idea' in html, who
        assert '7.5' not in html and 'once the results are out' not in html, who


def test_a_projects_page_shows_its_marks_only_to_who_gives_them(board):
    url = f"/hackathon/project/{board['subs']['Makers']}"
    for who in ('Makers', 'anon'):
        html = board['c'][who].get(url).get_data(as_text=True)
        assert 'Smart Campus' in html and '7.5' not in html and "organisers give the marks" in html, who
    assert '7.5 / 10' in board['c']['spoc'].get(url).get_data(as_text=True)


def test_an_unpublished_events_board_isnt_there(board):
    board['db'].collection('events').document(board['id']).update({'status': 'draft'})
    assert board['c']['anon'].get(board['url']).status_code == 404
    assert board['c']['spoc'].get(board['url']).status_code == 200
