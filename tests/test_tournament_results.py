"""
tests/test_tournament_results.py: a finished sports tournament feeds the
event's results (QA Q-12). The knockout's champion, runner-up and third
place are ranked 1, 2 and 3 on every board, publishing writes their places,
and position certificates follow; a tournament still being played ranks no one.
"""
import uuid

import services_leaderboard
import services_sports as sp
from tests.test_integration_flow import _create_event, _login, _unique, _user

WIN = [{'home': 25, 'away': 10}, {'home': 25, 'away': 12}]


def _setup(real_app):
    flask_app, db = real_app
    owner = f"{_unique('vbspoc')}@test.edu"
    _user(db, owner, 'ClubSPOC')
    client = _login(flask_app, owner, 'ClubSPOC')
    event_id = _create_event(client, db, _unique('Volley Cup'), '2030-06-01', fee=0, team=True)
    teams = []
    for name in ('Aces', 'Blockers', 'Diggers', 'Spikers'):
        rid = str(uuid.uuid4())
        db.collection('registrations').document(rid).set({
            'event_id': event_id, 'team_name': name, 'lead_name': f'{name} lead',
            'lead_email': f"{_unique(name.lower())}@test.edu", 'status': 'Confirmed'})
        teams.append({'id': rid, 'name': name})
    t = sp.generate(teams, 'knockout', sport='volleyball', third_place=True)
    return flask_app, db, client, event_id, t


def _play_all(t):
    for _ in range(4):
        for m in t['matches']:
            if m.get('home') and m.get('away') and m.get('status') not in ('played', 'bye'):
                t = sp.record_result(t, m['id'], 0, 0, sets=WIN)
    return t


def test_a_finished_knockout_ranks_its_podium_and_publishing_writes_places(real_app):
    flask_app, db, client, event_id, t = _setup(real_app)
    db.collection('events').document(event_id).update({'tournament': t})
    assert all(r['rank'] is None for r in services_leaderboard.for_event(db, event_id, include_unscored=True))

    t = _play_all(t)
    places = sp.podium(t)
    assert places['first'] and places['second'] and places['third']
    db.collection('events').document(event_id).update({'tournament': t})

    rows = services_leaderboard.for_event(db, event_id)
    ranked = {r['id']: r['rank'] for r in rows if r['rank'] is not None}
    assert ranked == {places['first']: 1, places['second']: 2, places['third']: 3}
    assert rows[0]['score_text'] == 'Winner'

    resp = client.post(f'/spoc/publish_results/{event_id}')
    assert resp.status_code == 302
    for key, place in (('first', 1), ('second', 2), ('third', 3)):
        reg = db.collection('registrations').document(places[key]).get().to_dict()
        assert reg.get('final_rank') == place
    assert client.get(f'/spoc/results/{event_id}').status_code == 200


def _ko(n=4):
    teams = [{'id': f't{i}', 'name': f'Team {i}'} for i in range(1, n + 1)]
    return sp.generate(teams, 'knockout', sport='volleyball', third_place=True)


def test_a_knockout_result_taken_back_to_live_leaves_the_next_match(real_app):
    t = _ko()
    first = [m for m in t['matches'] if m.get('home') and m.get('away')]
    m1 = first[0]
    t = sp.record_result(t, m1['id'], 0, 0, sets=WIN)
    nxt = next(m for m in t['matches'] if m['id'] == m1['next'])
    assert nxt[m1['next_side']] == m1['home']
    t = sp.record_result(t, m1['id'], 0, 0, sets=[{'home': 10, 'away': 8}], live=True)
    nxt = next(m for m in t['matches'] if m['id'] == m1['next'])
    assert nxt[m1['next_side']] is None
    assert next(m for m in t['matches'] if m['id'] == m1['id'])['winner'] is None


def test_a_knockout_result_cant_go_back_to_live_once_the_next_match_started(real_app):
    import pytest
    t = _played_semis()
    semi = next(m for m in t['matches'] if m.get('next') and m.get('status') == 'played')
    t = sp.score_point(t, semi['next'], 'home')            # the final has started
    with pytest.raises(sp.TournamentError):
        sp.record_result(t, semi['id'], 0, 0, sets=[{'home': 10, 'away': 8}], live=True)


def _played_semis():
    t = _ko()
    for m in [m for m in t['matches'] if m.get('home') and m.get('away')]:
        t = sp.record_result(t, m['id'], 0, 0, sets=WIN)
    return t
