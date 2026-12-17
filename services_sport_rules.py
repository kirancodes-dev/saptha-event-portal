"""
services_sport_rules.py — how each sport is scored (UPG-266, UPG-268).

A tournament (services_sports) keeps the sport it was generated for and that
sport's rules, so a result is checked the way the sport is played:

* 'sets' sports (volleyball, throwball, badminton, table tennis): a match is
  a best of 3 or 5 sets. A set is won by the first side to reach the set's
  target (25 in volleyball, 15 in the deciding set) with a lead of 2; when a
  cap is set (badminton: 30) the side reaching it wins even by 1. The match
  ends when one side has won the sets it needs, so no set is played after
  that. Volleyball's table follows FIVB match points: 3 for a 3-0/3-1 (or
  2-0) win, 2 for a win in the deciding set, 1 for a loss in the deciding
  set, 0 for any other loss; then sets ratio and points ratio.
* 'goals' sports (football, hockey, handball): one score each side; a league
  can end level, a knockout tie needs the winner chosen (penalties, golden
  goal).
* 'points' sports (basketball, kabaddi, kho-kho, chess, e-sports and any
  other): one score each side; `draws` says whether a league match may end
  level.

Everything here is pure: no database, so it's tested on its own.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


class RulesError(ValueError):
    pass


# key → profile. `roster` is (min, max) players on a team's list, `on_court`
# how many play at once, `liberos` how many liberos a list may name.
PROFILES: Dict[str, Dict[str, Any]] = {
    'volleyball':   dict(name='Volleyball', kind='sets', best_of=3, set_points=25, decider_points=15,
                         win_by=2, cap=None, points_system='fivb', roster=(6, 14), on_court=6, liberos=2,
                         unit='points'),
    'throwball':    dict(name='Throwball', kind='sets', best_of=3, set_points=25, decider_points=15,
                         win_by=2, cap=None, points_system='wins', roster=(7, 12), on_court=7, liberos=0,
                         unit='points'),
    'badminton':    dict(name='Badminton', kind='sets', best_of=3, set_points=21, decider_points=21,
                         win_by=2, cap=30, points_system='wins', roster=(1, 2), on_court=1, liberos=0,
                         unit='points'),
    'table_tennis': dict(name='Table tennis', kind='sets', best_of=5, set_points=11, decider_points=11,
                         win_by=2, cap=None, points_system='wins', roster=(1, 2), on_court=1, liberos=0,
                         unit='points'),
    # UPG-271
    'beach_volleyball': dict(name='Beach volleyball', kind='sets', best_of=3, set_points=21, decider_points=15,
                         win_by=2, cap=None, points_system='wins', roster=(2, 3), on_court=2, liberos=0,
                         unit='points'),
    'squash':       dict(name='Squash', kind='sets', best_of=5, set_points=11, decider_points=11,
                         win_by=2, cap=None, points_system='wins', roster=(1, 2), on_court=1, liberos=0,
                         unit='points'),
    'pickleball':   dict(name='Pickleball', kind='sets', best_of=3, set_points=11, decider_points=11,
                         win_by=2, cap=None, points_system='wins', roster=(1, 2), on_court=1, liberos=0,
                         unit='points'),
    'football':     dict(name='Football', kind='goals', draws=True, roster=(7, 18), on_court=11, unit='goals'),
    'hockey':       dict(name='Hockey', kind='goals', draws=True, roster=(11, 18), on_court=11, unit='goals'),
    'handball':     dict(name='Handball', kind='goals', draws=True, roster=(7, 16), on_court=7, unit='goals'),
    'basketball':   dict(name='Basketball', kind='points', draws=False, roster=(5, 12), on_court=5,
                         unit='points'),
    'kabaddi':      dict(name='Kabaddi', kind='points', draws=True, roster=(7, 12), on_court=7, unit='points'),
    'kho_kho':      dict(name='Kho-Kho', kind='points', draws=False, roster=(9, 15), on_court=9, unit='points'),
    'cricket':      dict(name='Cricket', kind='points', draws=True, roster=(11, 15), on_court=11, unit='runs',
                         scoring='cricket', overs=10, wickets=10),   # UPG-297: innings, margins, NRR
    'chess':        dict(name='Chess', kind='points', draws=True, roster=(1, 5), on_court=1, unit='points'),
    'carrom':       dict(name='Carrom', kind='points', draws=False, roster=(1, 2), on_court=1, unit='points'),
    'tennis':       dict(name='Tennis', kind='points', draws=False, roster=(1, 2), on_court=1, unit='games'),
    'esports':      dict(name='E-sports', kind='points', draws=True, roster=(1, 7), on_court=5, unit='points'),
    'futsal':       dict(name='Futsal', kind='goals', draws=True, roster=(5, 12), on_court=5, unit='goals'),
    'netball':      dict(name='Netball', kind='goals', draws=True, roster=(7, 12), on_court=7, unit='goals'),
    'ball_badminton': dict(name='Ball badminton', kind='points', draws=False, roster=(5, 10), on_court=5,
                         unit='points'),
    'tug_of_war':   dict(name='Tug of war', kind='points', draws=False, roster=(8, 10), on_court=8, unit='pulls'),
    'other':        dict(name='Other sport', kind='goals', draws=True, roster=(1, 30), on_court=1, unit='points'),
}

# The wizard's sport names (services_event_types.SPORTS) → profile keys
_ALIASES = {'table tennis': 'table_tennis', 'kho-kho': 'kho_kho', 'kho kho': 'kho_kho', 'tt': 'table_tennis',
            'e-sports': 'esports', 'soccer': 'football', 'beach volley': 'beach_volleyball'}

# UPG-296: what one tap adds on the live scorer of a goals or points sport
INCREMENTS = {'basketball': (1, 2, 3), 'kabaddi': (1, 2, 3), 'handball': (1,), 'netball': (1,),
              'kho_kho': (1, 2), 'ball_badminton': (1,), 'tennis': (1,), 'esports': (1,), 'carrom': (1, 2, 3)}


def increments(rules: Dict[str, Any]) -> Tuple[int, ...]:
    """The amounts one tap on the live scorer may add for this sport (+1 for a goal)."""
    return INCREMENTS.get(rules.get('sport') or '', (1,))


def is_cricket(rules: Dict[str, Any]) -> bool:
    return (rules or {}).get('scoring') == 'cricket'


FIVB_POINTS = {'win_full': 3, 'win_decider': 2, 'loss_decider': 1, 'loss_full': 0}


def sport_key(name: Optional[str]) -> str:
    """The profile key for a sport's name as the wizard or a form gives it."""
    k = str(name or '').strip().lower()
    k = _ALIASES.get(k, k).replace(' ', '_').replace('-', '_')
    return k if k in PROFILES else 'other'


def choices() -> List[Tuple[str, str]]:
    return [(k, p['name']) for k, p in PROFILES.items()]


def _int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def rules_for(sport: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The sport's rules with the organiser's choices applied and checked.
    A sets sport takes best_of (1, 3 or 5), set_points, decider_points, cap and
    points_system ('fivb' or 'wins')."""
    key = sport_key(sport)
    rules = dict(PROFILES[key], sport=key)
    rules['roster'] = list(rules['roster'])
    o = overrides or {}
    if rules['kind'] == 'sets':
        best_of = _int(o.get('best_of'), rules['best_of'])
        if best_of not in (1, 3, 5):
            raise RulesError("A match is the best of 1, 3 or 5 sets.")
        set_points = _int(o.get('set_points'), rules['set_points'])
        decider = _int(o.get('decider_points'), rules['decider_points'])
        if not set_points or not 5 <= set_points <= 50 or not decider or not 5 <= decider <= 50:
            raise RulesError("Points to win a set must be between 5 and 50.")
        cap = o.get('cap', rules['cap'])
        cap = _int(cap) if cap not in (None, '', 0, '0') else None
        if cap is not None and cap <= max(set_points, decider):
            raise RulesError("The cap must be above the points needed to win a set.")
        system = o.get('points_system') or rules['points_system']
        if system not in ('fivb', 'wins'):
            raise RulesError("Choose FIVB match points or points per win.")
        rules.update(best_of=best_of, set_points=set_points, decider_points=decider, cap=cap,
                     points_system=system)
    elif 'draws' in o:
        rules['draws'] = o['draws'] in (True, 'yes', 'on', '1', 1)
    if rules.get('scoring') == 'cricket':          # UPG-297: overs a side, wickets that end an innings
        overs = _int(o.get('overs'), rules['overs'])
        wickets = _int(o.get('wickets'), rules['wickets'])
        if not overs or not 1 <= overs <= 50:
            raise RulesError("An innings is 1 to 50 overs.")
        if not wickets or not 1 <= wickets <= 10:
            raise RulesError("An innings ends at 1 to 10 wickets.")
        rules.update(overs=overs, wickets=wickets)
    return rules


def sets_to_win(rules: Dict[str, Any]) -> int:
    return rules.get('best_of', 3) // 2 + 1


def target(rules: Dict[str, Any], set_index: int) -> int:
    """Points needed to win set number `set_index` (0-based); the last possible set is the decider.
    A one-set match has no decider: its only set is a normal set (QA Q-36)."""
    best_of = rules.get('best_of', 3)
    return rules['decider_points'] if best_of > 1 and set_index == best_of - 1 else rules['set_points']


def set_winner(rules: Dict[str, Any], set_index: int, home: int, away: int) -> Optional[str]:
    """'home' or 'away' once the set is won, None while it's still on."""
    t, cap, by = target(rules, set_index), rules.get('cap'), rules.get('win_by', 2)
    hi, lo = max(home, away), min(home, away)
    side = 'home' if home > away else 'away'
    if cap and hi >= cap and hi > lo:
        return side
    if hi >= t and hi - lo >= by:
        return side
    return None


def check_set(rules: Dict[str, Any], set_index: int, home: int, away: int) -> str:
    """The winner of a finished set, or RulesError saying what's wrong with the score."""
    n = set_index + 1
    if home < 0 or away < 0:
        raise RulesError(f"Set {n}: scores can't be negative.")
    win = set_winner(rules, set_index, home, away)
    if not win:
        raise RulesError(f"Set {n} ({home}-{away}) isn't finished: a set is won at {target(rules, set_index)} "
                         f"with a {rules.get('win_by', 2)}-point lead.")
    t, cap, by = target(rules, set_index), rules.get('cap'), rules.get('win_by', 2)
    hi, lo = max(home, away), min(home, away)
    if cap and hi > cap:
        raise RulesError(f"Set {n}: nobody can score past the cap of {cap}.")
    if cap and hi == cap and hi > t and lo < cap - by:
        # At the cap the set can only end from cap-1 all or a lead of `by` just before it: 30-29 or 30-28,
        # never 30-27 (29-27 had already won it). QA Q-32, UPG-513
        raise RulesError(f"Set {n} ({home}-{away}) would have ended earlier: it can only reach {cap} "
                         f"from {cap - by}-{cap - by} or later.")
    if hi > t and not (cap and hi == cap) and hi - lo != by:
        # Past the target the set ends the moment the lead reaches `by`
        raise RulesError(f"Set {n} ({home}-{away}) would have ended earlier: past {t} a set ends at a "
                         f"{by}-point lead.")
    return win


def parse_sets(text_pairs: List[Tuple[Any, Any]]) -> List[Dict[str, int]]:
    """[(home, away), …] from a form, blanks dropped, as [{'home', 'away'}]."""
    sets = []
    for h, a in text_pairs:
        if str(h if h is not None else '').strip() == '' and str(a if a is not None else '').strip() == '':
            continue
        hv, av = _int(h), _int(a)
        if hv is None or av is None:
            raise RulesError(f"Set {len(sets) + 1}: enter both scores as numbers.")
        sets.append({'home': hv, 'away': av})
    return sets


def match_from_sets(rules: Dict[str, Any], sets: List[Dict[str, int]]) -> Dict[str, Any]:
    """Check a finished match's sets and sum them up: {'winner': side, 'home_sets', 'away_sets',
    'home_points', 'away_points'}."""
    need = sets_to_win(rules)
    won = {'home': 0, 'away': 0}
    for i, s in enumerate(sets):
        if won['home'] == need or won['away'] == need:
            raise RulesError(f"Set {i + 1} was entered after the match was already won.")
        if i >= rules['best_of']:
            raise RulesError(f"A best of {rules['best_of']} has at most {rules['best_of']} sets.")
        won[check_set(rules, i, s['home'], s['away'])] += 1
    if max(won.values()) < need:
        raise RulesError(f"The match isn't over: a side needs {need} set{'s' if need > 1 else ''} "
                         f"(it's {won['home']}-{won['away']}).")
    return {'winner': 'home' if won['home'] == need else 'away', 'home_sets': won['home'],
            'away_sets': won['away'], 'home_points': sum(s['home'] for s in sets),
            'away_points': sum(s['away'] for s in sets)}


def live_state(rules: Dict[str, Any], sets: List[Dict[str, int]]) -> Dict[str, Any]:
    """Where a match being scored point by point stands: the sets each side has
    won, the set being played (its index and score) and whether it's over."""
    need = sets_to_win(rules)
    won = {'home': 0, 'away': 0}
    for i, s in enumerate(sets):
        w = set_winner(rules, i, s['home'], s['away'])
        if w:
            won[w] += 1
    over = max(won.values()) >= need
    current = len(sets) - 1 if sets and not set_winner(rules, len(sets) - 1, sets[-1]['home'], sets[-1]['away']) \
        else None
    return {'home_sets': won['home'], 'away_sets': won['away'], 'over': over,
            'winner': ('home' if won['home'] >= need else 'away') if over else None,
            'current': current}


def score_point(rules: Dict[str, Any], sets: List[Dict[str, int]], side: str) -> List[Dict[str, int]]:
    """Add one point for `side` to the set being played (starting a new set if
    the last one is finished). Refused once the match is over."""
    if side not in ('home', 'away'):
        raise RulesError("Choose which side scored.")
    sets = [dict(s) for s in sets]
    state = live_state(rules, sets)
    if state['over']:
        raise RulesError("The match is over.")
    if state['current'] is None:
        sets.append({'home': 0, 'away': 0})
    sets[-1][side] += 1
    return sets


def undo_point(rules: Dict[str, Any], sets: List[Dict[str, int]], side: str) -> List[Dict[str, int]]:
    """Take one point off `side` in the last set (a scorer's slip); an emptied new set is removed."""
    if side not in ('home', 'away'):
        raise RulesError("Choose which side's point to take back.")
    sets = [dict(s) for s in sets]
    if not sets or sets[-1][side] <= 0:
        raise RulesError("There's no point to take back.")
    sets[-1][side] -= 1
    # A set that would still be won after the undo was never this side's last
    # point: taking it back would leave an impossible score like 26-23 (QA Q-37)
    if set_winner(rules, len(sets) - 1, sets[-1]['home'], sets[-1]['away']):
        raise RulesError("That set's last point went to the other team, so take back their point instead.")
    if sets[-1]['home'] == 0 and sets[-1]['away'] == 0:
        sets.pop()
    return sets


def match_points(rules: Dict[str, Any], winner_sets: int, loser_sets: int,
                 win_loss: Dict[str, int]) -> Tuple[int, int]:
    """Table points (winner, loser) for a sets match."""
    if rules.get('points_system') == 'fivb':
        decider = winner_sets + loser_sets == rules['best_of'] and rules['best_of'] > 1
        if decider:
            return FIVB_POINTS['win_decider'], FIVB_POINTS['loss_decider']
        return FIVB_POINTS['win_full'], FIVB_POINTS['loss_full']
    return win_loss.get('win', 2), win_loss.get('loss', 0)


def ratio(a: int, b: int) -> float:
    """A ratio for the table: a/b, with b = 0 counted as a very large ratio when a > 0."""
    if b == 0:
        return float('inf') if a > 0 else 0.0
    return a / b


def show_ratio(a: int, b: int) -> str:
    if b == 0:
        return 'MAX' if a > 0 else '–'
    return f"{a / b:.3f}"


def roster_problems(rules: Dict[str, Any], roster: List[Dict[str, Any]]) -> List[str]:
    """What's wrong with a team's player list for this sport: its size, jersey
    numbers, one captain, and (volleyball) at most `liberos` liberos."""
    problems = []
    lo, hi = rules.get('roster') or (1, 99)
    players = [p for p in roster if str(p.get('name') or '').strip()]
    if len(players) < lo:
        problems.append(f"{len(players)} player{'s' if len(players) != 1 else ''}; "
                        f"{rules['name'].lower()} needs at least {lo}.")
    if len(players) > hi:
        problems.append(f"{len(players)} players; {rules['name'].lower()} allows at most {hi}.")
    numbers = [str(p.get('number') or '').strip() for p in players if str(p.get('number') or '').strip()]
    bad = [n for n in numbers if _int(n) is None or not 0 <= _int(n) <= 99]
    if bad:
        problems.append("Jersey numbers must be 0 to 99.")
    if len(set(numbers)) != len(numbers):
        problems.append("Two players share a jersey number.")
    captains = sum(1 for p in players if p.get('captain'))
    if players and captains != 1:
        problems.append("Name exactly one captain." if captains == 0 else "Only one player can be captain.")
    liberos = sum(1 for p in players if p.get('libero'))
    allowed = rules.get('liberos', 0)
    if liberos > allowed:
        problems.append(f"At most {allowed} libero{'s' if allowed != 1 else ''}." if allowed
                        else f"{rules['name']} has no libero.")
    if allowed and any(p.get('libero') and p.get('captain') for p in players):
        problems.append("A libero can't be the team captain.")
    return problems
