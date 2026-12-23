"""
services_sport_live.py — live scoring from the ground for goals and points
sports (UPG-613): football, futsal, hockey, handball, netball, basketball,
kho-kho, tug of war and the rest. (Volleyball and the other sets sports are
scored rally by rally in services_sports.score_point; cricket ball by ball in
services_sport_cricket; kabaddi raid by raid in services_live_match.)

Each tap adds to one side's score (+1 a goal; +1, +2 or +3 in basketball) and is kept in the match's `log`, so Undo takes back exactly the last
tap. The match shows as live on the public pages until the scorer ends it;
ending it saves the result through services_sports.record_result, so a
knockout moves the winner on and a level knockout match needs the side that
went through (penalties, golden raid, …).
"""
from __future__ import annotations

import services_sport_rules as rules_mod
import services_sports as sp
from services_sports import TournamentError

MAX_LOG = 2000


def _check(tournament: dict, match_id: str) -> tuple:
    if sp.is_kabaddi(tournament):
        raise TournamentError("Score kabaddi raid by raid on its own scorer.")
    rules = sp.rules_of(tournament)
    if rules['kind'] == 'sets':
        raise TournamentError("Score a sets sport rally by rally on its own scorer.")
    if rules_mod.is_cricket(rules):
        raise TournamentError("Score cricket ball by ball on the cricket scorer.")
    m = sp._find(tournament.get('matches') or [], match_id)
    if m.get('status') == 'bye':
        raise TournamentError("A bye has nothing to score.")
    if m.get('status') == 'played':
        raise TournamentError("This match is finished; correct it in the result form.")
    if not m.get('home') or not m.get('away'):
        raise TournamentError("Both teams must be known before the match is scored.")
    return rules, m


def totals(log: list) -> tuple:
    home = sum(int(e.get('n', 0)) for e in log if e.get('side') == 'home')
    away = sum(int(e.get('n', 0)) for e in log if e.get('side') == 'away')
    return home, away


def taps(m: dict) -> int:
    """How many taps the match has; a typed live score isn't one (UPG-687)."""
    return sum(1 for e in m.get('log') or [] if not e.get('typed'))


def _with_log(tournament: dict, match_id: str, log: list) -> dict:
    """Save the log and the live score (or put the match back to not started)."""
    t = dict(tournament)
    matches = [dict(x) for x in t.get('matches') or []]
    m = sp._find(matches, match_id)
    home, away = totals(log)
    if log:
        m.update(log=log, home_score=home, away_score=away, status='live', winner=None)
    else:
        m.update(log=[], home_score=None, away_score=None, status='scheduled', winner=None)
    t['matches'] = matches
    return t


def add(tournament: dict, match_id: str, side: str, amount) -> dict:
    """One tap: `amount` for `side`. The amount must be one the sport scores in."""
    rules, m = _check(tournament, match_id)
    if side not in ('home', 'away'):
        raise TournamentError("Choose which side scored.")
    try:
        amount = int(amount)
    except (TypeError, ValueError):
        raise TournamentError("Choose how much to add.") from None
    allowed = rules_mod.increments(rules)
    if amount not in allowed:
        raise TournamentError(f"{rules['name']} scores in steps of " + ', '.join(f'+{a}' for a in allowed) + '.')
    log = list(m.get('log') or [])
    if not log and m.get('status') == 'live':
        # A live score typed in the result form is what the taps count from (UPG-687)
        log = [{'side': s, 'n': int(m.get(f'{s}_score') or 0), 'typed': True} for s in ('home', 'away')]
    if len(log) >= MAX_LOG:
        raise TournamentError("This match has too many taps to keep; enter the final score in the result form.")
    log.append({'side': side, 'n': amount})
    return _with_log(tournament, match_id, log)


def undo(tournament: dict, match_id: str) -> dict:
    """Take back the last tap."""
    _rules, m = _check(tournament, match_id)
    log = list(m.get('log') or [])
    if m.get('status') == 'live' and (not log or log[-1].get('typed')):      # UPG-687
        raise TournamentError("This score was typed in, not tapped, so there is no tap to take back. "
                              "Type the right score in the result form on the matches page.")
    if not log:
        raise TournamentError("There's nothing to take back.")
    log.pop()
    return _with_log(tournament, match_id, log)


def finish(tournament: dict, match_id: str, winner: str = '') -> dict:
    """End the match at its live score. A level knockout match needs `winner`
    (the team that went through on penalties or a tie-break)."""
    _rules, m = _check(tournament, match_id)
    if m.get('status') != 'live':
        raise TournamentError("Score the match before ending it.")
    log = list(m.get('log') or [])
    home, away = totals(log) if log else (int(m.get('home_score') or 0), int(m.get('away_score') or 0))
    t = sp.record_result(tournament, match_id, home, away, winner=winner)
    out = sp._find(t['matches'], match_id)
    out['log'] = log
    return t
