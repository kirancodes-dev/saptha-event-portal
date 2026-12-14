"""
services_chess.py — a Swiss-system chess tournament for individual players
(UPG-299), the way most college chess events run: every player plays every
round, never the same opponent twice, and meets players on the same score.

Kept on its event as `chess`:

    {'players': [{'id': registration id, 'name', 'team', 'seed'}, …],
     'rounds_planned': 5,
     'rounds': [{'no': 1, 'pairings': [{'board': 1, 'white': id, 'black': id | None (a bye),
                                        'result': '' | '1-0' | '0-1' | '½-½'}]}]}

* Round 1 pairs the top half against the bottom half by seed (1 v 5, 2 v 6, …).
* Later rounds sort players by score, then seed, and pair each with the
  highest-placed player they haven't met, giving White to whoever has had it
  less. An odd player out gets a bye (a point), at most once each.
* A win is 1, a draw ½, a loss 0. Ties on points are broken by Buchholz (the
  sum of the opponents' scores), then Sonneborn-Berger (the scores of the
  players beaten plus half those drawn with), then seed.
* The number of rounds suggested is enough to find a clear winner:
  ceil(log2(players)), between 3 and 9.
"""
from __future__ import annotations

import math

RESULTS = ('1-0', '0-1', '½-½')
_ALT = {'1/2-1/2': '½-½', '0.5-0.5': '½-½', 'draw': '½-½', '=': '½-½'}


class ChessError(ValueError):
    pass


def max_rounds(n: int) -> int:
    """Most rounds n players can play without a rematch (an odd count adds a bye round)."""
    return max(1, n - 1 + n % 2)


def suggested_rounds(n: int) -> int:
    """log2(n), at least 3 and at most 9, but never more than max_rounds(n): two
    players get 1 round, three or four get 3."""
    return min(max_rounds(max(n, 2)), max(3, min(9, math.ceil(math.log2(max(n, 2))))))


def setup(people: list, rounds: int = 0) -> dict:
    """A tournament for [{'id', 'name', 'team'}] in seed order (rating, or registration order)."""
    if len(people) < 2:
        raise ChessError("A chess tournament needs at least 2 players.")
    players = [dict(p, seed=i + 1) for i, p in enumerate(people)]
    rounds = int(rounds or 0) or suggested_rounds(len(players))
    if not 1 <= rounds <= max_rounds(len(players)):
        raise ChessError(f"With {len(players)} players there can be 1 to {max_rounds(len(players))} rounds.")
    return {'players': players, 'rounds_planned': rounds, 'rounds': []}


def _norm(result: str) -> str:
    r = str(result or '').strip()
    return _ALT.get(r.lower(), r)


def points_of(pairing: dict, pid) -> float:
    r = pairing.get('result')
    if pairing.get('black') is None:
        return 1.0 if pairing['white'] == pid else 0.0
    if not r:
        return 0.0
    if r == '½-½':
        return 0.5
    if pid == pairing['white']:
        return 1.0 if r == '1-0' else 0.0
    return 1.0 if r == '0-1' else 0.0


def _history(chess: dict):
    score, opponents, whites, blacks, byes = {}, {}, {}, {}, set()
    for p in chess['players']:
        score[p['id']], opponents[p['id']], whites[p['id']], blacks[p['id']] = 0.0, [], 0, 0
    for rnd in chess['rounds']:
        for g in rnd['pairings']:
            w, b = g['white'], g.get('black')
            if b is None:
                byes.add(w)
                score[w] += points_of(g, w)
                continue
            opponents[w].append(b)
            opponents[b].append(w)
            whites[w] += 1
            blacks[b] += 1
            score[w] += points_of(g, w)
            score[b] += points_of(g, b)
    return score, opponents, whites, blacks, byes


def round_done(rnd: dict) -> bool:
    return all(g.get('black') is None or g.get('result') in RESULTS for g in rnd['pairings'])


def pair_next(chess: dict) -> dict:
    """Add the next round's pairings."""
    import copy
    chess = copy.deepcopy(chess)
    if chess['rounds'] and not round_done(chess['rounds'][-1]):
        raise ChessError("Enter every result of this round first.")
    if len(chess['rounds']) >= chess['rounds_planned']:
        raise ChessError("Every planned round has been played.")
    seed = {p['id']: p['seed'] for p in chess['players']}
    score, opponents, whites, blacks, byes = _history(chess)
    order = sorted(seed, key=lambda x: (-score[x], seed[x]))
    games, bye = [], None
    if len(order) % 2:
        # the bye goes to the lowest-placed player who hasn't had one
        for x in reversed(order):
            if x not in byes:
                bye = x
                break
        bye = bye or order[-1]
        order.remove(bye)
    if not chess['rounds']:
        half = len(order) // 2
        pairs = list(zip(order[:half], order[half:]))
    else:
        pairs = _pair(order, opponents) or _pair(order, {k: [] for k in order})
    for i, (a, b) in enumerate(pairs):
        # White to whoever has had it less; the higher seed when even, alternating by board in round 1
        if whites[a] - blacks[a] != whites[b] - blacks[b]:
            w, bl = (a, b) if whites[a] - blacks[a] < whites[b] - blacks[b] else (b, a)
        else:
            w, bl = (a, b) if (i % 2 == 0) == (len(chess['rounds']) % 2 == 0) else (b, a)
        games.append({'board': i + 1, 'white': w, 'black': bl, 'result': ''})
    if bye:
        games.append({'board': len(games) + 1, 'white': bye, 'black': None, 'result': 'bye'})
    chess['rounds'].append({'no': len(chess['rounds']) + 1, 'pairings': games})
    return chess


def _pair(order: list, opponents: dict):
    """Pairs top-down, each with the highest-placed player not yet met (backtracking)."""
    if not order:
        return []
    first, rest = order[0], order[1:]
    for i, cand in enumerate(rest):
        if cand in opponents.get(first, []):
            continue
        tail = _pair(rest[:i] + rest[i + 1:], opponents)
        if tail is not None:
            return [(first, cand)] + tail
    return None


def record(chess: dict, round_no: int, board: int, result: str) -> dict:
    import copy
    chess = copy.deepcopy(chess)
    result = _norm(result)
    if result not in RESULTS and result != '':
        raise ChessError("A result is 1-0, 0-1 or ½-½.")
    try:
        rnd = chess['rounds'][int(round_no) - 1]
        game = next(g for g in rnd['pairings'] if g['board'] == int(board))
    except (IndexError, StopIteration, ValueError):
        raise ChessError("No such game.") from None
    if game.get('black') is None:
        raise ChessError("A bye has no result to enter.")
    if int(round_no) < len(chess['rounds']):
        raise ChessError("A later round has been paired from this result; it can't change now.")
    game['result'] = result
    return chess


def standings(chess: dict) -> list:
    """[{'id', 'name', 'team', 'seed', 'points', 'buchholz', 'sb', 'played', 'won', 'drawn', 'lost'}] best first."""
    score, opponents, _w, _b, _byes = _history(chess)
    rows = []
    for p in chess['players']:
        pid = p['id']
        row = dict(p, points=score[pid], buchholz=sum(score[o] for o in opponents[pid]), sb=0.0,
                   played=0, won=0, drawn=0, lost=0)
        for rnd in chess['rounds']:
            for g in rnd['pairings']:
                if pid not in (g['white'], g.get('black')) or g.get('black') is None or not g.get('result'):
                    continue
                opp = g['black'] if g['white'] == pid else g['white']
                pts = points_of(g, pid)
                row['played'] += 1
                if pts == 1:
                    row['won'] += 1
                    row['sb'] += score[opp]
                elif pts == 0.5:
                    row['drawn'] += 1
                    row['sb'] += score[opp] / 2
                else:
                    row['lost'] += 1
        rows.append(row)
    rows.sort(key=lambda r: (-r['points'], -r['buchholz'], -r['sb'], r['seed']))
    return rows


def finished(chess: dict) -> bool:
    return (len(chess.get('rounds') or []) >= chess.get('rounds_planned', 0) and bool(chess.get('rounds'))
            and round_done(chess['rounds'][-1]))


def show_points(x: float) -> str:
    whole = int(x)
    return f"{whole}½" if x - whole else str(whole)
