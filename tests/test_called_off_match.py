"""
tests/test_called_off_match.py — UPG-706: a match both of whose teams have
withdrawn is called off. It counts for nobody, and the league, the group or the
knockout goes on without it.
"""
import pytest

import services_sports as sp
from tests.test_knockout_follows_groups import _enter, _ko, _post, _tour
from tests.test_sports_tournament import cup  # noqa: F401  (the event, its people and their logins)

GROUPS = {'A': ['Asters', 'Bees', 'Cobras'], 'B': ['Drakes', 'Eagles', 'Foxes']}


@pytest.fixture
def six(cup):  # noqa: F811
    """Two groups of three; Asters and Bees are being played, every other match is over."""
    d = dict(cup)
    d['event_id'], d['ids'] = cup['event']([n for names in GROUPS.values() for n in names])
    _post(d, '/generate', 'owner', sport='football', format='groups', groups='2', advance='1')
    t = _tour(d)
    group = t['groups']['A']
    d['a'], d['b'], d['c'] = group
    d['m'] = next(m for m in t['matches'] if {m['home'], m['away']} == {d['a'], d['b']})
    for m in t['matches']:
        if m['id'] != d['m']['id']:
            _enter(d, m, m['home'])
    _post(d, f"/match/{d['m']['id']}/result", home_score=1, away_score=0, live='yes')
    return d


def _match(d):
    return next(m for m in _tour(d)['matches'] if m['id'] == d['m']['id'])


def test_with_both_teams_withdrawn_the_match_is_called_off_and_the_knockout_can_be_drawn(six):
    d = six
    before = sp.standings(_tour(d), 'A')
    for team in (d['a'], d['b']):
        _post(d, f'/team/{team}/withdraw', 'owner')
    page = _post(d, f"/match/{d['m']['id']}/clear")                    # the score so far is taken back
    assert 'Both teams have withdrawn, so the match is called off.' in page
    m = _match(d)
    assert m['called_off'] and not m['winner'] and m['home_score'] is None
    assert sp.standings(_tour(d), 'A') == before                       # counts for nobody
    assert sp.group_stage_done(_tour(d))
    assert 'The knockout is drawn' in _post(d, '/knockout', 'owner') and len(_ko(_tour(d))) == 1
    # Said in words to the organiser, to everybody and on the big screen; never as a result
    names = sp.names(_tour(d))
    assert sp.result_text(m, names, False) == 'Called off: both teams withdrew'
    assert '>Called off<' in ''.join(_post(d, f"/match/{d['m']['id']}/clear").split('\n')).replace('  ', '')
    anyone = d['app'].test_client()
    assert 'Called off: both teams withdrew' in anyone.get(f"/tournament/fixtures/{d['event_id']}").get_data(as_text=True)
    assert 'Called off' not in anyone.get(f"/tournament/screen/{d['event_id']}/body").get_data(as_text=True)


def test_a_team_brought_back_can_play_the_match_that_was_called_off(six):
    d = six
    for team in (d['a'], d['b']):
        _post(d, f'/team/{team}/withdraw', 'owner')
    _post(d, f"/match/{d['m']['id']}/clear")
    for team in (d['a'], d['b']):
        _post(d, f'/team/{team}/reinstate', 'owner')
    _post(d, f"/match/{d['m']['id']}/clear")
    assert _match(d)['status'] == 'scheduled' and not _match(d).get('called_off')
    _enter(d, d['m'], d['a'])
    assert _match(d)['winner'] == d['a'] and not _match(d).get('called_off') and not _match(d).get('walkover')


def test_a_league_played_again_finishes_without_the_match_of_two_withdrawn_teams():
    teams = [{'id': x, 'name': x} for x in 'abcd']
    t = sp.generate(teams, 'league', {}, sport='football')
    for m in t['matches']:
        t = sp.record_result(t, m['id'], 1, 0)
    t = sp.withdraw(sp.withdraw(t, 'a'), 'b')
    table = sp.standings(t)
    t = sp.play_league_again(t)
    again = next(m for m in t['matches'] if m.get('leg') == 2 and {m['home'], m['away']} == {'a', 'b'})
    assert again['called_off'] and not again['winner']
    left = [m for m in t['matches'] if m['status'] == 'scheduled']
    assert [{m['home'], m['away']} for m in left] == [{'c', 'd'}]
    assert {r['id']: r['played'] for r in sp.standings(t)} == {
        r['id']: r['played'] + 2 for r in table}                       # a and b lose to c and d; not to each other


def test_in_a_knockout_the_team_waiting_for_the_called_off_match_goes_on():
    t = sp.generate([{'id': x, 'name': x} for x in 'abcd'], 'knockout', {}, sport='football', third_place=True)
    first, second = t['matches'][0], t['matches'][1]
    t['teams'] = [dict(x, withdrawn=x['id'] in (first['home'], first['away'])) for x in t['teams']]
    t = sp.record_result(t, second['id'], 2, 0)                        # drawn before anybody saw both had gone
    by = {m['id']: m for m in t['matches']}
    assert by[first['id']]['called_off'] and not by[first['id']]['winner']
    assert sp.champion(t) == second['home']                            # nobody to meet in the final
    assert sp.placings(t) == {second['home']: 1, second['away']: 3}
    # Taken back in order, everything is to be played again
    with pytest.raises(sp.TournamentError, match='already played'):
        sp.record_result(t, first['id'], 1, 0)
