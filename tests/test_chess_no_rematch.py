"""
tests/test_chess_no_rematch.py — UPG-707: however many rounds the page allows,
nobody plays the same opponent twice. Up to half the players it is a Swiss; with
more rounds the pairings come from a schedule in which everyone meets everyone.
"""
import random
import re

import pytest

import services_chess as chess
from tests.test_athletics_chess import _ev, meet_event  # noqa: F401  (an event of ten players, and its people's logins)


def _play_round(c, rng):
    """The last round's results: the higher seed usually wins, some games are drawn."""
    seed = {p['id']: p['seed'] for p in c['players']}
    for g in c['rounds'][-1]['pairings']:
        if g['black'] is not None:
            better = '1-0' if seed[g['white']] < seed[g['black']] else '0-1'
            result = rng.choices([better, '½-½', '0-1' if better == '1-0' else '1-0'], [6, 2, 2])[0]
            c = chess.record(c, len(c['rounds']), g['board'], result)
    return c


def _whole(n, rounds, seed):
    c, rng = chess.setup([{'id': f'p{i}', 'name': f'P{i}', 'team': ''} for i in range(n)], rounds), random.Random(seed)
    for _ in range(rounds):
        c = _play_round(chess.pair_next(c), rng)
    return c


@pytest.mark.parametrize('n', range(2, 13))
def test_nobody_meets_twice_whatever_the_number_of_rounds(n):
    for rounds in range(1, chess.max_rounds(n) + 1):
        for seed in range(8):
            c = _whole(n, rounds, seed)
            pairs = [frozenset((g['white'], g['black'])) for r in c['rounds'] for g in r['pairings']]
            assert len(pairs) == len(set(pairs)), f'{n} players, {rounds} rounds, results {seed}'      # nor two byes
            for r in c['rounds']:
                playing = [x for g in r['pairings'] for x in (g['white'], g['black']) if x]
                assert sorted(playing) == sorted(p['id'] for p in c['players'])                    # everyone, once
            assert chess.finished(c)


def test_with_many_rounds_the_leaders_still_meet_soon():
    """8 players, 7 rounds: after a round the pairs are the closest on points there are."""
    c = _whole(8, 7, 3)
    c['rounds'] = c['rounds'][:1]
    score = {r['id']: r['points'] for r in chess.standings(c)}
    second = chess.pair_next(c)['rounds'][1]['pairings']
    assert sum(abs(score[g['white']] - score[g['black']]) for g in second) <= 1
    assert score[second[0]['white']] == score[second[0]['black']] == max(score.values())      # on the top board


def test_a_tournament_begun_before_says_when_players_meet_again(meet_event):  # noqa: F811
    """One paired the old way, further along than any schedule can save: three of
    the 6 players have met the other three, so a round 4 has to repeat a game."""
    d, eid = meet_event, meet_event['event_id']
    ids = 'abcdef'
    past = [('ad', 'be', 'cf'), ('ae', 'bf', 'cd'), ('af', 'bd', 'ce')]       # a, b, c have met d, e, f and only them
    c = {'players': [{'id': x, 'name': x.upper(), 'team': '', 'seed': i} for i, x in enumerate(ids, 1)],
         'rounds_planned': 5, 'rounds': [
             {'no': no, 'pairings': [{'board': b, 'white': w, 'black': k, 'result': '1-0'}
                                     for b, (w, k) in enumerate(games, 1)]} for no, games in enumerate(past, 1)]}
    d['db'].collection('events').document(eid).update({'chess': c})
    assert 'some players may meet a second time' in d['coord'].get(f'/chess/{eid}').get_data(as_text=True)
    page = d['coord'].post(f'/chess/{eid}/pair', follow_redirects=True).get_data(as_text=True)
    assert 'Round 4 is paired. There was no way left without a second meeting' in page
    assert len(_ev(d)['chess']['rounds']) == 4


def _all_drawn(d):
    games = _ev(d)['chess']['rounds'][-1]['pairings']
    d['coord'].post(f"/chess/{d['event_id']}/result",
                    data={'round': '1', **{f"board_{g['board']}": '½-½' for g in games}})


def test_the_page_promises_no_second_meeting_when_it_can(meet_event):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    for rounds in ('4', '9'):
        d['owner'].post(f'/chess/{eid}/setup', data={'rounds': rounds, 'confirm_replace': 'yes'})
        d['coord'].post(f'/chess/{eid}/pair')
        _all_drawn(d)
        page = d['coord'].get(f'/chess/{eid}').get_data(as_text=True)
        assert 'nobody plays the same opponent twice' in page
        assert 'second' not in re.sub(r'<[^>]+>', ' ', page)
