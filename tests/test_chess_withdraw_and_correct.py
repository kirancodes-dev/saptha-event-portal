"""
tests/test_chess_withdraw_and_correct.py — UPG-744: a player who goes home isn't
paired again and keeps their points, one who never came has no place, either can
come back; and a wrong result of an earlier round can be corrected without
touching the rounds already paired.
"""
import copy
import random
import re

import pytest

import services_chess as chess
from tests.test_athletics_chess import _ev, meet_event  # noqa: F401  (an event of ten players, and its people's logins)
from tests.test_chess_no_rematch import _play_round


def _setup(n, rounds):
    return chess.setup([{'id': f'p{i}', 'name': f'P{i}', 'team': ''} for i in range(n)], rounds)


def _in(rnd):
    return [x for g in rnd['pairings'] for x in (g['white'], g['black']) if x]


def _pairs(rnd):
    return {frozenset((g['white'], g['black'])) for g in rnd['pairings'] if g['black']}


@pytest.mark.parametrize('n', range(3, 13))
def test_whoever_left_is_never_paired_and_nobody_meets_twice_unless_the_page_said_so(n):
    """Every number of rounds, with players leaving (and some coming back) at random."""
    for rounds in range(1, chess.max_rounds(n) + 1):
        for seed in range(6):
            rng, c = random.Random(seed), _setup(n, rounds)
            while not chess.finished(c):
                for p in list(c['players']):
                    if rng.random() < (.12 if 'left' not in p else .3) and (len(chess.playing(c)) > 2 or 'left' in p):
                        c = chess.withdraw(c, p['id'], back='left' in p)
                here, before = {p['id'] for p in chess.playing(c)}, [_pairs(r) for r in c['rounds']]
                promised = bool(c['rounds']) and not chess.may_meet_again(c)
                c = _play_round(chess.pair_next(c), rng)
                assert sorted(_in(c['rounds'][-1])) == sorted(here), (n, rounds, seed)       # everyone here, once
                assert [_pairs(r) for r in c['rounds'][:-1]] == before
                if promised:
                    assert not any(_pairs(c['rounds'][-1]) & r for r in before), (n, rounds, seed)


def test_a_player_who_leaves_keeps_their_points_and_place_and_can_come_back():
    c = _play_round(chess.pair_next(_setup(8, 4)), random.Random(1))
    top = chess.standings(c)[0]
    c = chess.withdraw(c, top['id'])
    c = _play_round(chess.pair_next(c), random.Random(1))
    row = next(r for r in chess.standings(c) if r['id'] == top['id'])
    assert row['points'] == top['points'] == 1 and row['left'] == 1 and row['place']
    assert top['id'] not in _in(c['rounds'][1])
    c = chess.pair_next(chess.withdraw(c, top['id'], back=True))
    assert top['id'] in _in(c['rounds'][2])
    with pytest.raises(chess.ChessError):
        chess.withdraw(c, 'nobody')


def test_a_player_who_never_came_is_in_no_round_no_table_and_has_no_place():
    c = chess.withdraw(_setup(5, 2), 'p1')
    for _ in range(2):
        c = _play_round(chess.pair_next(c), random.Random(2))
        assert len(_in(c['rounds'][-1])) == 4 and all(g['black'] for g in c['rounds'][-1]['pairings'])
    assert chess.finished(c) and 'p1' not in chess.places(c) and len(chess.standings(c)) == 4


def test_with_fewer_than_two_left_the_tournament_is_over_not_stuck():
    c = _play_round(chess.pair_next(_setup(4, 3)), random.Random(3))
    for pid in ('p0', 'p1', 'p2'):
        c = chess.withdraw(c, pid)
    assert chess.finished(c) and len(chess.places(c)) == 4
    with pytest.raises(chess.ChessError, match='nobody to pair'):
        chess.pair_next(c)


def test_a_corrected_earlier_result_changes_the_table_and_never_the_pairings():
    c = chess.pair_next(_play_round(chess.pair_next(_setup(6, 3)), random.Random(4)))
    game, paired = c['rounds'][0]['pairings'][0], copy.deepcopy(c['rounds'][1])
    other = '0-1' if game['result'] != '0-1' else '1-0'
    fixed = chess.record(c, 1, game['board'], other)
    assert fixed['rounds'][1] == paired
    points = {r['id']: r['points'] for r in chess.standings(fixed)}
    assert points[game['black' if other == '0-1' else 'white']] == 1
    with pytest.raises(chess.ChessError):
        chess.record(c, 1, game['board'], '')          # a round played on can't go back to "playing"


def test_through_the_page(meet_event):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    d['owner'].post(f'/chess/{eid}/setup', data={'rounds': '3'})
    d['coord'].post(f'/chess/{eid}/pair')
    games = _ev(d)['chess']['rounds'][0]['pairings']
    gone = games[0]['white']
    page = d['coord'].post(f'/chess/{eid}/player', data={'player': gone}, follow_redirects=True).get_data(as_text=True)
    assert 'has withdrawn' in page and 'the other player wins' in page and '(1 withdrawn)' in page
    d['coord'].post(f'/chess/{eid}/result', data={'round': '1', **{f"board_{g['board']}": '0-1' for g in games}})
    d['coord'].post(f'/chess/{eid}/pair')
    second = _ev(d)['chess']['rounds'][1]
    assert gone not in _in(second)
    page = d['coord'].get(f'/chess/{eid}').get_data(as_text=True)
    assert 'data-correct-round="1"' in page and 'data-correct-round="2"' not in page      # the round on is entered above
    page = d['coord'].post(f'/chess/{eid}/result', data={'round': '1', 'fix_board': games[1]['board'], 'fix_result': '1-0'},
                           follow_redirects=True).get_data(as_text=True)
    assert 'is corrected' in page
    now = _ev(d)['chess']
    assert now['rounds'][0]['pairings'][1]['result'] == '1-0' and now['rounds'][1] == second
    public = d['app'].test_client().get(f'/chess/standings/{eid}').get_data(as_text=True)
    assert len(re.findall('>Withdrew<', public)) == 1
    d['owner'].post(f'/chess/{eid}/player', data={'player': gone, 'back': '1'})
    assert len(chess.playing(_ev(d)['chess'])) == 10
    for who in ('other',):
        assert d[who].post(f'/chess/{eid}/player', data={'player': gone}).status_code == 403
