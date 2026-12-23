"""
services_chess.py — a Swiss-system chess tournament for individual players
(UPG-616), the way most college chess events run: every player plays every
round, never the same opponent twice, and meets players on the same score.

Kept on its event as `chess`:

    {'players': [{'id': registration id, 'name', 'team', 'seed',
                  'left': rounds paired when they withdrew (not there while they play)}, …],
     'rounds_planned': 5,
     'rounds': [{'no': 1, 'pairings': [{'board': 1, 'white': id, 'black': id | None (a bye),
                                        'result': '' | '1-0' | '0-1' | '½-½'}]}]}

* Round 1 pairs the top half against the bottom half by seed (1 v 5, 2 v 6, …).
* Later rounds sort players by score, then seed, and pair each with the
  highest-placed player they haven't met, giving White to whoever has had it
  less. An odd player out gets a bye (a point), at most once each.
* With more rounds than half the players that can run out of new opponents, so
  the rounds then come from a schedule in which everyone meets everyone once:
  each time the one whose pairs are closest on score (UPG-707).
* A player who withdraws keeps their points and isn't paired again, unless they
  come back; whoever the schedule had for them gets the bye (UPG-744).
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


def playing(chess: dict) -> list:
    """The players who haven't withdrawn."""
    return [p for p in chess['players'] if 'left' not in p]


def never_came(chess: dict, player: dict) -> bool:
    """Withdrawn before a single round: not in the standings, and no place."""
    return 'left' in player and not any(player['id'] in (g['white'], g.get('black'))
                                        for rnd in chess['rounds'] for g in rnd['pairings'])


def withdraw(chess: dict, pid, back: bool = False) -> dict:
    """Take a player out of the rounds still to be paired, or let them back in (UPG-744)."""
    import copy
    chess = copy.deepcopy(chess)
    player = next((p for p in chess.get('players') or [] if p['id'] == pid), None)
    if player is None:
        raise ChessError("No such player.")
    if back:
        player.pop('left', None)
    else:
        player.setdefault('left', len(chess['rounds']))
    return chess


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
    if len(playing(chess)) < 2:
        raise ChessError("Fewer than two players are left, so there is nobody to pair.")
    seed = {p['id']: p['seed'] for p in playing(chess)}
    score, opponents, whites, blacks, byes = _history(chess)
    order = sorted(seed, key=lambda x: (-score[x], seed[x]))
    games = []
    if not chess['rounds']:
        pairs, bye = _first_round(order)
        free = [bye] if bye else []
    else:
        left = _still_to_meet(chess) if _many_rounds(chess) else []
        pairs, free = _closest(left, order, score) if left else _swiss(order, opponents, byes)
    for i, (a, b) in enumerate(pairs):
        # White to whoever has had it less; the higher seed when even, alternating by board in round 1
        if whites[a] - blacks[a] != whites[b] - blacks[b]:
            w, bl = (a, b) if whites[a] - blacks[a] < whites[b] - blacks[b] else (b, a)
        else:
            w, bl = (a, b) if (i % 2 == 0) == (len(chess['rounds']) % 2 == 0) else (b, a)
        games.append({'board': i + 1, 'white': w, 'black': bl, 'result': ''})
    for bye in free:
        games.append({'board': len(games) + 1, 'white': bye, 'black': None, 'result': 'bye'})
    chess['rounds'].append({'no': len(chess['rounds']) + 1, 'pairings': games})
    return chess


def _first_round(order: list) -> tuple:
    """(the top half against the bottom half, the last player's bye when they're odd)."""
    bye = order[-1] if len(order) % 2 else None
    half = len(order) // 2
    return list(zip(order[:half], order[half:half * 2])), bye


def _swiss(order: list, opponents: dict, byes: set) -> tuple:
    """(pairs, [bye]): the bye goes to the lowest-placed player who hasn't had one
    and leaves the others someone new to meet. Nobody meets twice while there is
    a way: always, up to half as many rounds as players."""
    free = [x for x in reversed(order) if x not in byes] or order[-1:]
    for bye in free if len(order) % 2 else [None]:
        rest = [x for x in order if x != bye]
        pairs = _pair(rest, opponents)
        if pairs is not None:
            return pairs, [bye] if bye else []
    bye = free[0] if len(order) % 2 else None
    return _pair([x for x in order if x != bye], {}), [bye] if bye else []


def _many_rounds(chess: dict) -> bool:
    """More rounds than a Swiss is sure to pair without a second meeting."""
    return chess['rounds_planned'] > (len(_came(chess)) + 1) // 2


def _came(chess: dict) -> list:
    return [p for p in chess['players'] if not never_came(chess, p)]


def _still_to_meet(chess: dict) -> list:
    """The rounds not played yet of the schedule in which everyone meets everyone
    once, round 1 the usual one; a player paired with None, or with somebody who
    has withdrawn, has the bye. [] when the rounds so far didn't come from it
    (begun before UPG-707), or nobody still playing meets anybody in it."""
    pairs, bye = _first_round([p['id'] for p in sorted(_came(chess), key=lambda p: p['seed'])])
    first = ([(bye, None)] if bye else []) + pairs
    # The circle: one seat stays, the others move round it by one each round
    m, n = len(first), len(first) * 2 - 1
    seat = {}
    for i, (a, b) in enumerate(first):
        seat[i or n], seat[(n - i) % n] = a, b
    rounds = [[(seat[n], seat[k])] + [(seat[(k + i) % n], seat[(k - i) % n]) for i in range(1, m)] for k in range(n)]
    for rnd in chess['rounds']:
        met = {frozenset((g['white'], g['black'])) for g in rnd['pairings'] if g.get('black')}
        same = next((r for r in rounds if met and met <= set(map(frozenset, r))), None)
        if same is None:
            return []
        rounds.remove(same)
    # Somebody has left: whoever would have met them has the bye instead
    here = {p['id'] for p in playing(chess)}
    rounds = [[tuple(x if x in here else None for x in pair) for pair in r if here & set(pair)] for r in rounds]
    return [r for r in rounds if any(None not in pair for pair in r)]


def _closest(rounds: list, order: list, score: dict) -> tuple:
    """(pairs, byes) of the round with the fewest byes whose players are closest
    on score, the leaders on the top board; a bye best goes to a player at the bottom."""
    points = {**score, None: min(score[x] for x in order)}
    best = min(rounds, key=lambda r: (sum(None in p for p in r), sum((points[a] - points[b]) ** 2 for a, b in r)))
    place = {x: i for i, x in enumerate(order)}
    pairs = sorted((sorted(p, key=place.get) for p in best if None not in p), key=lambda p: place[p[0]])
    return pairs, sorted((x for p in best if None in p for x in p if x), key=place.get)


def may_meet_again(chess: dict) -> bool:
    """A tournament begun before UPG-707 whose rounds can run out of new opponents."""
    if not chess.get('rounds'):
        return False
    if _many_rounds(chess):
        return not _still_to_meet(chess)
    # Somebody has left: a Swiss needs twice as many players as rounds to be sure
    return chess['rounds_planned'] > (len(playing(chess)) + 1) // 2


def met_before(chess: dict) -> bool:
    """Someone in the last round meets an opponent for the second time."""
    *before, last = [{frozenset((g['white'], g['black'])) for g in r['pairings'] if g.get('black')}
                     for r in chess['rounds']]
    return any(last & r for r in before)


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
    if not result and int(round_no) < len(chess['rounds']):
        raise ChessError("A later round has been paired from this result: correct it to another one.")
    game['result'] = result          # the rounds already paired stay as they are (UPG-744)
    return chess


def standings(chess: dict) -> list:
    """[{'id', 'name', 'team', 'seed', 'points', 'buchholz', 'sb', 'played', 'won', 'drawn', 'lost', 'place'}] best first."""
    score, opponents, _w, _b, _byes = _history(chess)
    rows = []
    for p in _came(chess):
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
    def level(r):
        return -r['points'], -r['buchholz'], -r['sb']
    rows.sort(key=lambda r: (*level(r), r['seed']))
    for i, row in enumerate(rows):          # level on all three: they share the place (UPG-742)
        row['place'] = rows[i - 1]['place'] if i and level(rows[i - 1]) == level(row) else i + 1
    return rows


def finished(chess: dict) -> bool:
    """Every planned round is played, or fewer than two players are left to play on."""
    rounds = chess.get('rounds') or []
    return bool(rounds) and round_done(rounds[-1]) and (len(rounds) >= chess.get('rounds_planned', 0)
                                                        or len(playing(chess)) < 2)


def places(chess: dict) -> dict:
    """Player id -> place, once the last round is played; {} before that."""
    return {row['id']: row['place'] for row in standings(chess)} if chess and finished(chess) else {}


def show_points(x: float) -> str:
    whole = int(x)
    return f"{whole}½" if x - whole else str(whole)
