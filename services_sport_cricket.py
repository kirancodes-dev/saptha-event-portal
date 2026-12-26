"""
services_sport_cricket.py — cricket in a sports tournament (UPG-614).

A cricket match is two innings of a set number of overs (10 by default, as
most college matches are; T20 and others by choice). Each side's innings is
its runs, the wickets it lost and the balls it faced; the result is said the
cricket way ("Lions won by 23 runs", "Tigers won by 4 wickets (7 balls
left)"), a tie in a knockout is settled by a super over (the organiser picks
who won it), and league and group tables rank on points, then wins, then net
run rate (NRR), where a side bowled out counts as having faced its full
overs.

A match is kept on the tournament's match as `cricket`:

    {'first': 'home' | 'away',             # who batted first
     'home': {'runs', 'wickets', 'balls'}, 'away': {...},
     'reduced': False,                     # overs cut short (rain, light): innings may end early
     'ended': False,                       # the scorer ended the first innings early (UPG-676)
     'log': [...],                         # the live scorer's balls, oldest first
     'summary': 'Lions won by 23 runs'}

The live scorer adds one ball at a time — 0, 1, 2, 3, 4 or 6 runs, a wicket,
a wide or a no-ball (one run each and not a legal ball) — and works out the
score, the overs, the target and when an innings and the match end. Undo
takes back the last ball. The score shown on the fixtures is the runs.
"""
from __future__ import annotations

import services_sport_rules as rules_mod
import services_sports as sp
from services_sports import TournamentError

RUN_TAPS = (0, 1, 2, 3, 4, 6)
EXTRAS = ('wd', 'nb')
MAX_BALLS_LOG = 1500


def _int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def other(side: str) -> str:
    return 'away' if side == 'home' else 'home'


# ── Overs ───────────────────────────────────────────────────────────────────

def parse_overs(text) -> int:
    """Balls from overs written the cricket way: '9.4' is 9 overs and 4 balls (58)."""
    raw = str(text if text is not None else '').strip()
    if raw == '':
        raise TournamentError("Enter the overs each side faced, as 9.4 for 9 overs and 4 balls.")
    whole, _, part = raw.partition('.')
    overs, balls = _int(whole), _int(part or '0')
    if overs is None or balls is None or overs < 0 or not 0 <= balls <= 5 or len(part) > 1:
        raise TournamentError(f"'{raw}' isn't overs: write 9.4 for 9 overs and 4 balls (0 to 5 balls).")
    return overs * 6 + balls


def show_overs(balls: int) -> str:
    balls = int(balls or 0)
    return f"{balls // 6}.{balls % 6}" if balls % 6 else str(balls // 6)


def score_text(inn: dict) -> str:
    """'142/6 (10)' or '87 all out (8.3)'."""
    if not inn:
        return ''
    return f"{inn['runs']}/{inn['wickets']} ({show_overs(inn['balls'])})"


# ── Checking a result ───────────────────────────────────────────────────────

def innings(rules: dict, runs, wickets, overs) -> dict:
    """One side's innings from the result form, checked against the match's overs and wickets."""
    r, w = _int(runs), _int(wickets)
    if r is None or not 0 <= r <= 999:
        raise TournamentError("Runs must be a number from 0 to 999.")
    if w is None or not 0 <= w <= rules['wickets']:
        raise TournamentError(f"Wickets must be 0 to {rules['wickets']}.")
    balls = parse_overs(overs) if not isinstance(overs, int) else overs
    if balls > rules['overs'] * 6:
        raise TournamentError(f"An innings in this match is at most {rules['overs']} overs.")
    return {'runs': r, 'wickets': w, 'balls': balls}


def _complete(rules: dict, inn: dict) -> bool:
    return inn['wickets'] >= rules['wickets'] or inn['balls'] >= rules['overs'] * 6


def ended_early(c: dict) -> bool:
    """Did the scorer end the first innings of this match before its last wicket or over? (UPG-676)"""
    return bool((c or {}).get('ended')) or any(e.get('end') for e in (c or {}).get('log') or [])


def outcome(rules: dict, first: dict, second: dict, reduced: bool = False, ended: bool = False) -> dict:
    """Who won a finished match and by how much: {'winner': 'first' | 'second' | None (a tie),
    'margin': '23 runs' | '4 wickets (7 balls left)' | ''}. Refuses a score that couldn't
    have happened (an unfinished innings, a chase that went on after the target).
    `ended`: the scorer ended the first innings early, so it counts as over; the chase
    still has all its wickets and overs (UPG-676)."""
    if not reduced and not ended and not _complete(rules, first):
        raise TournamentError(f"The first innings isn't over: it ends at {rules['wickets']} wickets or "
                              f"{rules['overs']} overs. Tick 'overs reduced' if the match was cut short.")
    if second['runs'] > first['runs']:
        if second['wickets'] >= rules['wickets']:
            raise TournamentError("A side that passed the target can't also be all out: the match ended "
                                  "when it passed the target.")
        left = rules['overs'] * 6 - second['balls']
        wk = rules['wickets'] - second['wickets']
        margin = f"{wk} wicket{'s' if wk != 1 else ''}"
        if left > 0 and not reduced:
            margin += f" ({left} ball{'s' if left != 1 else ''} left)"
        return {'winner': 'second', 'margin': margin}
    if not reduced and not _complete(rules, second):
        raise TournamentError(f"The chase isn't over: it needed {first['runs'] + 1 - second['runs']} more "
                              f"with wickets and overs left. Tick 'overs reduced' if the match was cut short.")
    if second['runs'] == first['runs']:
        return {'winner': None, 'margin': ''}
    diff = first['runs'] - second['runs']
    return {'winner': 'first', 'margin': f"{diff} run{'s' if diff != 1 else ''}"}


def summary(names: dict, m: dict, result: dict, decided_by: str = '') -> str:
    c = m['cricket']
    first, second = m[c['first']], m[other(c['first'])]
    if result['winner'] is None:
        if decided_by:
            return f"Match tied; {names.get(decided_by, decided_by)} won the super over"
        return "Match tied"
    team = first if result['winner'] == 'first' else second
    return f"{names.get(team, team)} won by {result['margin']}"


def record(tournament: dict, match_id: str, first_side: str, home: dict, away: dict,
           winner: str = '', reduced: bool = False, log: list = None, ended: bool = False) -> dict:
    """Save a finished cricket match: both innings, who batted first, and (for a tie
    in a knockout) who won the super over. A knockout moves the winner on. `ended`:
    the scorer ended the first innings early (UPG-676)."""
    rules = sp.rules_of(tournament)
    if not rules_mod.is_cricket(rules):
        raise TournamentError("This tournament isn't cricket.")
    if first_side not in ('home', 'away'):
        raise TournamentError("Choose which side batted first.")
    m = sp._find(tournament.get('matches') or [], match_id)
    inns = {'home': home, 'away': away}
    result = outcome(rules, inns[first_side], inns[other(first_side)], reduced, ended)
    if result['winner'] is None:
        win_id = winner if winner in (m.get('home'), m.get('away')) else ''
    else:
        win_side = first_side if result['winner'] == 'first' else other(first_side)
        win_id = m[win_side]
    t = sp.record_result(tournament, match_id, home['runs'], away['runs'], winner=win_id)
    out = sp._find(t['matches'], match_id)
    out['cricket'] = {'first': first_side, 'home': home, 'away': away, 'reduced': bool(reduced),
                      'ended': bool(ended), 'log': list(log or [])}
    tie_decider = win_id if result['winner'] is None and out.get('winner') else ''
    out['cricket']['summary'] = summary(sp.names(t), out, result, tie_decider)
    return t


# ── Live, ball by ball ──────────────────────────────────────────────────────

def replay(rules: dict, first_side: str, log: list) -> dict:
    """Where a match stands after the balls in `log`: both innings, which
    innings is on (1 or 2), the target, and whether the match is over."""
    inns = {first_side: {'runs': 0, 'wickets': 0, 'balls': 0},
            other(first_side): {'runs': 0, 'wickets': 0, 'balls': 0}}
    now = 1
    for e in log:
        if e.get('end'):
            now = 2
            continue
        side = first_side if now == 1 else other(first_side)
        inn = inns[side]
        if e.get('extra') in EXTRAS:
            inn['runs'] += 1 + int(e.get('runs') or 0)
        else:
            inn['runs'] += int(e.get('runs') or 0)
            inn['balls'] += 1
        if e.get('wicket'):
            inn['wickets'] += 1
        if now == 1 and _complete(rules, inn):
            now = 2
    first, second = inns[first_side], inns[other(first_side)]
    target = first['runs'] + 1 if now == 2 else None
    over = now == 2 and (second['runs'] >= (target or 0) or _complete(rules, second))
    return {'innings': inns, 'now': now, 'batting': first_side if now == 1 else other(first_side),
            'target': target, 'over': over,
            'need': (target - second['runs']) if target and not over else None,
            'balls_left': rules['overs'] * 6 - second['balls'] if now == 2 else None}


def _live_check(tournament: dict, match_id: str) -> tuple:
    rules = sp.rules_of(tournament)
    if not rules_mod.is_cricket(rules):
        raise TournamentError("This tournament isn't cricket.")
    m = sp._find(tournament.get('matches') or [], match_id)
    if m.get('status') == 'played':
        raise TournamentError("This match is finished; correct it in the result form.")
    if m.get('status') == 'bye':
        raise TournamentError("A bye has nothing to score.")
    if not m.get('home') or not m.get('away'):
        raise TournamentError("Both teams must be known before the match is scored.")
    return rules, m


def _save_live(tournament: dict, match_id: str, first_side: str, log: list) -> dict:
    rules = sp.rules_of(tournament)
    state = replay(rules, first_side, log)
    t = dict(tournament)
    matches = [dict(x) for x in t.get('matches') or []]
    m = sp._find(matches, match_id)
    inns = state['innings']
    ended = ended_early({'log': log})
    m['cricket'] = {'first': first_side, 'home': inns['home'], 'away': inns['away'], 'reduced': False,
                    'ended': ended, 'log': log, 'summary': ''}
    m.update(home_score=inns['home']['runs'], away_score=inns['away']['runs'], status='live', winner=None)
    t['matches'] = matches
    if state['over']:
        first, second = inns[first_side], inns[other(first_side)]
        result = outcome(rules, first, second, ended=ended)
        if result['winner'] is not None:      # a tie waits for the super over (or a shared result)
            return record(t, match_id, first_side, inns['home'], inns['away'], log=log, ended=ended)
        m['cricket']['summary'] = "Match tied"
    return t


def start(tournament: dict, match_id: str, first_side: str) -> dict:
    """Begin scoring: the toss decided who bats first."""
    _rules, m = _live_check(tournament, match_id)
    if first_side not in ('home', 'away'):
        raise TournamentError("Choose which side bats first.")
    if (m.get('cricket') or {}).get('log'):
        raise TournamentError("This match has started; undo every ball to change who bats first.")
    return _save_live(tournament, match_id, first_side, [])


def ball(tournament: dict, match_id: str, runs=0, extra: str = '', wicket: bool = False) -> dict:
    """One delivery: runs off the bat (0, 1, 2, 3, 4 or 6), a wicket, or a wide or no-ball."""
    rules, m = _live_check(tournament, match_id)
    c = m.get('cricket') or {}
    if not c.get('first'):
        raise TournamentError("Choose who bats first to start scoring.")
    log = list(c.get('log') or [])
    if replay(rules, c['first'], log)['over']:
        raise TournamentError("The match is over; end it below.")
    runs = _int(runs, -1)
    if runs not in RUN_TAPS:
        raise TournamentError("Runs off a ball are 0, 1, 2, 3, 4 or 6.")
    extra = extra if extra in EXTRAS else ''
    if len(log) >= MAX_BALLS_LOG:
        raise TournamentError("Too many balls to keep; enter the final score in the result form.")
    entry = {'runs': runs}
    if extra:
        entry['extra'] = extra
    if wicket:
        entry['wicket'] = True
    log.append(entry)
    return _save_live(tournament, match_id, c['first'], log)


def end_innings(tournament: dict, match_id: str) -> dict:
    """End the first innings early (the side retired or time ran out)."""
    rules, m = _live_check(tournament, match_id)
    c = m.get('cricket') or {}
    if not c.get('first'):
        raise TournamentError("Choose who bats first to start scoring.")
    log = list(c.get('log') or [])
    if replay(rules, c['first'], log)['now'] != 1:
        raise TournamentError("The second innings is on; it ends at the target, all out or the last over.")
    log.append({'end': True})
    return _save_live(tournament, match_id, c['first'], log)


def undo(tournament: dict, match_id: str) -> dict:
    _rules, m = _live_check(tournament, match_id)
    c = m.get('cricket') or {}
    log = list(c.get('log') or [])
    if not log:
        if c.get('first'):        # back to before the toss
            t = dict(tournament)
            matches = [dict(x) for x in t.get('matches') or []]
            mm = sp._find(matches, match_id)
            mm.pop('cricket', None)
            mm.update(home_score=None, away_score=None, status='scheduled', winner=None)
            t['matches'] = matches
            return t
        raise TournamentError("There's nothing to take back.")
    log.pop()
    return _save_live(tournament, match_id, c['first'], log)


def finish_tie(tournament: dict, match_id: str, winner: str = '') -> dict:
    """Close a tied match from the live scorer: the super-over winner in a knockout,
    a shared result in a league."""
    _rules, m = _live_check(tournament, match_id)
    c = m.get('cricket') or {}
    rules = sp.rules_of(tournament)
    state = replay(rules, c.get('first') or 'home', c.get('log') or [])
    if not state['over']:
        raise TournamentError("The match isn't over yet.")
    return record(tournament, match_id, c['first'], state['innings']['home'], state['innings']['away'],
                  winner=winner, log=c.get('log'), ended=ended_early(c))


def no_result(tournament: dict, match_id: str) -> dict:
    """A league or group match that rain or bad light stopped for good: the points of a
    tie for each side and nothing for the net run rate (UPG-745). The balls scored so
    far stay to be seen; a result entered later replaces it."""
    if not rules_mod.is_cricket(sp.rules_of(tournament)):
        raise TournamentError("This tournament isn't cricket.")
    t, matches = sp._copy(tournament)
    m = sp._find(matches, match_id)
    if not m.get('home') or not m.get('away') or m.get('status') == 'bye':
        raise TournamentError("Both teams must be known first.")
    if sp.knockout_match(t, m):
        raise TournamentError("A knockout match needs a winner: play it again, or give a walkover.")
    if m.get('status') == 'played':
        raise TournamentError("This match has a result. Clear it first.")
    if m.get('stage') == 'league' and sp.has_playoffs(t):
        raise TournamentError("The playoffs were made from the league table. Undo the playoffs first.")
    if m.get('cricket'):
        m['cricket'] = dict(m['cricket'], summary='')
    # `walkover` too: like one, it is over without a score
    m.update(home_score=None, away_score=None, status='played', winner=None, walkover=True, no_result=True,
             played_at=sp._stamp())
    m.pop('postponed', None)
    t['matches'] = matches
    return t


# ── Net run rate ────────────────────────────────────────────────────────────

def _faced(rules: dict, inn: dict, reduced: bool) -> int:
    """Balls counted for NRR: a side bowled out counts its full overs."""
    if inn['wickets'] >= rules['wickets'] and not reduced:
        return rules['overs'] * 6
    return inn['balls']


def add_nrr(tournament: dict, rows: list, group: str = None) -> list:
    """Add net run rate to table rows and sort them: points, wins, NRR, name."""
    rules = sp.rules_of(tournament)
    acc = {r['id']: [0, 0, 0, 0] for r in rows}     # runs for, balls faced, runs against, balls bowled
    for m in tournament.get('matches') or []:
        c = m.get('cricket')
        if m.get('status') != 'played' or m.get('no_result') or not c or m.get('home') not in acc or m.get('away') not in acc:
            continue
        if sp.knockout_match(tournament, m):
            continue
        if group and m.get('group') != group:
            continue
        for side in ('home', 'away'):
            mine, theirs = c[side], c[other(side)]
            a = acc[m[side]]
            a[0] += mine['runs']
            a[1] += _faced(rules, mine, c.get('reduced'))
            a[2] += theirs['runs']
            a[3] += _faced(rules, theirs, c.get('reduced'))
    for r in rows:
        rf, bf, ra, bb = acc[r['id']]
        nrr = (rf / (bf / 6) if bf else 0.0) - (ra / (bb / 6) if bb else 0.0)
        r['nrr'] = round(nrr, 3)
        r['nrr_show'] = f"{nrr:+.3f}" if (bf or bb) else '–'
    return sorted(rows, key=lambda r: (-r['points'], -r['won'], -r['nrr'], r['name']))
