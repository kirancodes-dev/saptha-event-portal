"""
tests/test_cricket_no_result.py — UPG-745: a league or group cricket match that
rain ends for good has no result: each side gets the points of a tie, the net
run rate stays, the league can finish, and every page says it in words.
"""
import pytest

import services_match_notices
import services_players
import services_sport_cricket as ck
import services_sports as sp
from tests.test_sports_live_cricket import _m, _teams
from tests.test_tournament_fixes import cup  # noqa: F401  (four teams, and the organisers' logins)


def _inn(t, *score):
    return ck.innings(t['rules'], *score)


def _league(fmt='league', n=3):
    return sp.generate(_teams(n), fmt, sport='cricket', points={'win': 4, 'draw': 2, 'loss': 0})


def _win(t, m, a=(100, 5, '10'), b=(80, 7, '10')):
    return ck.record(t, m['id'], 'home', _inn(t, *a), _inn(t, *b))


def test_no_result_shares_the_points_leaves_the_run_rate_alone_and_the_league_finishes():
    t = _league()
    first, second, third = t['matches']
    t = _win(_win(t, first), second)
    before = {r['id']: r for r in sp.standings(t)}
    assert not sp.league_done(t) and sp.table_key(t)['letters'][2] == ('D', 'tied')
    t = ck.no_result(t, third['id'])
    after = {r['id']: r for r in sp.standings(t)}
    for side in ('home', 'away'):
        a, b = after[third[side]], before[third[side]]
        assert (a['points'], a['played'], a['drawn']) == (b['points'] + 2, b['played'] + 1, 1)
        assert (a['nrr'], a['for'], a['against']) == (b['nrr'], b['for'], b['against'])
    assert sp.league_done(t) and sp.podium(t)['first']
    assert sp.table_key(t)['letters'][2] == ('D', 'tied or no result')


def test_a_match_being_scored_can_end_with_no_result_and_keeps_its_balls_to_be_seen():
    t = _league(n=2)
    mid = t['matches'][0]['id']
    t = ck.ball(ck.start(t, mid, 'home'), mid, 4)
    t = ck.no_result(t, mid)
    m = _m(t, mid)
    assert m['status'] == 'played' and m['winner'] is None and m['cricket']['home']['runs'] == 4
    assert all(r['for'] == 0 and r['nrr'] == 0 for r in sp.standings(t))
    with pytest.raises(sp.TournamentError):
        ck.ball(t, mid, 1)


def test_a_knockout_match_a_finished_one_and_another_sport_are_refused():
    t = sp.generate(_teams(2), 'knockout', sport='cricket')
    with pytest.raises(sp.TournamentError, match='needs a winner'):
        ck.no_result(t, t['matches'][0]['id'])
    t = _league()
    t = _win(t, t['matches'][0])
    with pytest.raises(sp.TournamentError, match='Clear it first'):
        ck.no_result(t, t['matches'][0]['id'])
    f = sp.generate(_teams(2), 'league', sport='football')
    with pytest.raises(sp.TournamentError):
        ck.no_result(f, f['matches'][0]['id'])


def test_it_can_become_a_real_result_or_be_cleared_and_everyone_is_told_in_words():
    t = _league(n=2)
    m = t['matches'][0]
    washed = ck.no_result(t, m['id'])
    names = sp.names(washed)
    assert sp.result_text(_m(washed, m['id']), names) == 'No result: points shared'
    assert services_players.result_for(_m(washed, m['id']), m['home'], None) == ('No result', 'points shared')
    told, notices = services_match_notices.news({'status': 'published'}, t, washed)
    assert {n['body'] for n in notices if n['kind'] == 'result'} == {'No result: points shared'}
    real = _win(washed, m)
    assert not _m(real, m['id']).get('no_result') and not _m(real, m['id']).get('walkover')
    assert _m(real, m['id'])['winner'] == m['home'] and 'won by 20 runs' in _m(real, m['id'])['cricket']['summary']
    assert sum(r['points'] for r in sp.standings(real)) == 4
    _told, notices = services_match_notices.news({'status': 'published'}, dict(washed, told=told), dict(real, told=told))
    assert all(n['title'].startswith('Corrected result') for n in notices) and len(notices) == 2
    again = _m(sp.clear_result(washed, m['id']), m['id'])
    assert again['status'] == 'scheduled' and not {'no_result', 'walkover', 'cricket'} & set(again)


def test_on_the_pages(cup):  # noqa: F811
    d = cup
    eid, _ids = d['event'](['Ants', 'Bees'])
    d['owner'].post(f'/tournament/{eid}/generate', data={'format': 'league', 'sport': 'cricket'})
    mid = d['db'].collection('events').document(eid).get().to_dict()['tournament']['matches'][0]['id']
    where = f'/tournament/{eid}/match/{mid}/cricket/no-result'
    assert where in d['owner'].get(f'/tournament/{eid}').get_data(as_text=True)
    scorer = f'/tournament/{eid}/match/{mid}/live'
    d['owner'].post(f'/tournament/{eid}/match/{mid}/cricket/start', data={'first': 'home'})
    assert where in d['owner'].get(scorer).get_data(as_text=True)
    page = d['coord'].post(where, follow_redirects=True).get_data(as_text=True)
    assert 'Match over: no result, the points are shared.' in page and 'No result: points shared' in page
    done = d['owner'].get(scorer).get_data(as_text=True)
    assert 'No result: points shared' in done and where not in done and 'Who bats first?' not in done
    anyone = d['app'].test_client()
    for path in (f'/tournament/fixtures/{eid}', f'/tournament/screen/{eid}'):
        shown = anyone.get(path)
        assert shown.status_code == 200 and 'No result: points shared' in shown.get_data(as_text=True), path
        assert '🏆 No result' not in shown.get_data(as_text=True)
    assert anyone.post(where).status_code in (302, 401, 403)
    assert d['db'].collection('events').document(eid).get().to_dict()['tournament']['matches'][0]['winner'] is None
