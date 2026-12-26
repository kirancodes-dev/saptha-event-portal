"""
tests/test_api_leaderboards.py — UPG-679: once an organiser made a leaderboard
public, the API's older address gave anyone the whole registration of every
entry (email, phone, each judge's address and marks), and both addresses showed
every score given on the pages as 0, in no order.
"""
import datetime

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')
SECRETS = ('hidden-lead', 'hidden-judge', '9999912345', 'hidden-remark', 'hidden-answer')


@pytest.fixture
def board(real_app):
    app, db = real_app
    spoc = f"{_unique('apispoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    event_id = _create_event(_login(app, spoc, 'ClubSPOC'), db, _unique('Api board'), datetime.date.today().isoformat())
    db.collection('events').document(event_id).update({'status': 'in_progress', 'leaderboard_public': True})
    marks = {'Low': (50, 51), 'High': (80, 91), 'Same': (85.5, 85.5), 'Knockedout': (99, 99), 'Gone': (98, 98)}
    ids = {}
    for name, given in marks.items():
        ids[name] = _unique('REG')
        db.collection('registrations').document(ids[name]).set({
            'event_id': event_id, 'team_name': name, 'lead_name': f'{name} Lead', 'lead_phone': '9999912345',
            'lead_email': f'hidden-lead-{name.lower()}@test.edu', 'form_answers': {'q': 'hidden-answer'},
            'status': 'Cancelled' if name == 'Gone' else 'Confirmed', 'attendance': 'Present',
            'current_round': 2 if name == 'High' else 1, 'is_eliminated': name == 'Knockedout',
            'scores': {f'hidden-judge-{n}@test.edu': {'raw_total': m, 'total': m / 2, 'judge_name': 'hidden-judge',
                                                      'remarks': 'hidden-remark'} for n, m in enumerate(given)}})
    yield {'app': app, 'db': db, 'event': event_id, 'ids': ids}
    for reg_id in ids.values():
        db.collection('registrations').document(reg_id).delete()


def test_the_public_addresses_give_places_and_scores_and_nothing_private(board):
    visitor = board['app'].test_client()
    for url in (f"/api/v1/leaderboard/{board['event']}", f"/api/v1/events/{board['event']}/leaderboard"):
        resp = visitor.get(url)
        text = resp.get_data(as_text=True)
        assert resp.status_code == 200 and 'High' in text
        assert [s for s in SECRETS if s in text] == [], url
        assert [i for i in board['ids'].values() if i in text] == [], url      # no real registration id


def test_they_rank_as_the_public_board_does(board):
    visitor, event_id = board['app'].test_client(), board['event']
    page = visitor.get(f'/participant/leaderboard/{event_id}', headers={'Accept': 'application/json'}).get_json()['data']
    expected = [(r['team_name'], r['score'], r['rank'], r['judges_count']) for r in page]
    assert expected == [('High', 85.5, 1, 2), ('Same', 85.5, 1, 2), ('Low', 50.5, 3, 2)]
    old = visitor.get(f'/api/v1/leaderboard/{event_id}').get_json()['data']
    new = visitor.get(f'/api/v1/events/{event_id}/leaderboard').get_json()['data']
    assert [(r['team_name'], r['avg_score'], r['rank'], r['judge_count']) for r in old] == expected
    assert [(r['team_name'], r['composite_score'], r['rank'], r['judges_count']) for r in new['leaderboard']] == expected
    assert new['total_participants'] == 3
    second = visitor.get(f'/api/v1/events/{event_id}/leaderboard?round=2').get_json()['data']['leaderboard']
    assert [r['team_name'] for r in second] == ['High']


def test_the_engines_own_ranking_uses_the_same_average(board):
    """The API's event report and its certificates read this one."""
    from services_evaluation import EvaluationEngine
    with board['app'].app_context():
        rows = EvaluationEngine.generate_leaderboard(board['db'], board['event'])
    assert sorted((r['composite_score'], r['team_name']) for r in rows) == [(50.5, 'Low'), (85.5, 'High'), (85.5, 'Same')]
    assert rows[2]['team_name'] == 'Low'
