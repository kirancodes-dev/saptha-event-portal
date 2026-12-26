"""
services_big_screen.py — what the hall's big screen shows of a tournament.

`boards`: the matches being played now (UPG-689), each side's score in large
figures, a few words under it, and one line for the rest. Sets sports, cricket,
and goals or points sports; a live kabaddi match has its own board, from
services_live_match. `tables`: the points tables, with the sport's own columns
(UPG-690).
"""
from __future__ import annotations

import services_sport_cricket as cricket
import services_sport_rules as rules_mod
import services_sports as sp

SIDES = ('home', 'away')


def boards(tournament: dict, but=()) -> list:
    """[{'match', 'say', 'line', 'home': {'score', 'under'}, 'away': …}] for every
    match being scored now, apart from the ids in `but`."""
    if not tournament:
        return []
    rules, names = sp.rules_of(tournament), sp.names(tournament)
    return [_board(rules, names, m) for m in sp.live_matches(tournament) if m['id'] not in but]


def _board(rules: dict, names: dict, m: dict) -> dict:
    if rules_mod.is_cricket(rules) and (m.get('cricket') or {}).get('first'):
        say, line, sides = _cricket(rules, names, m)
    elif rules['kind'] == 'sets':
        say, line, sides = _sets(rules, m)
    else:
        unit = str(rules.get('unit') or 'points').capitalize()
        say, line, sides = '', '', {s: (m.get(f'{s}_score') or 0, unit) for s in SIDES}
    return {'match': m, 'say': say, 'line': line,
            **{s: {'score': score, 'under': under} for s, (score, under) in sides.items()}}


def _sets(rules: dict, m: dict) -> tuple:
    """The points of the set being played, the sets won, and the sets before it."""
    sets = m.get('sets') or []
    state = rules_mod.live_state(rules, sets)
    now = state['current']
    over = sets if now is None else sets[:now]
    points = {'home': 0, 'away': 0} if now is None else sets[now]
    return (f'Set {len(over) + 1}',
            ' · '.join(f"Set {i}: {s['home']}–{s['away']}" for i, s in enumerate(over, 1)),
            {s: (points[s], f"Sets won: {state[f'{s}_sets']}") for s in SIDES})


def _cricket(rules: dict, names: dict, m: dict) -> tuple:
    """Runs for wickets and the overs, and in the chase what is still needed."""
    c = m['cricket']
    state = cricket.replay(rules, c['first'], c.get('log') or [])
    sides = {}
    for s in SIDES:
        inn = state['innings'][s]
        waiting = state['now'] == 1 and s != c['first']
        sides[s] = ('–', 'Yet to bat') if waiting else (
            f"{inn['runs']}/{inn['wickets']}", f"{cricket.show_overs(inn['balls'])} overs")
    line = c.get('summary') or ''
    if state['need']:
        left = state['balls_left']
        line = f"{names.get(m[state['batting']], '')} need {state['need']} from {left} ball{'' if left == 1 else 's'}"
    return ('1st innings' if state['now'] == 1 else '2nd innings'), line, sides


def tables(tournament: dict) -> list:
    """[{'id', 'title', 'through', 'rows'}]: a table for each pool or group, one for
    a league, none for a plain knockout. A row's `cells` are its figures in the
    order of the key's letters (table_key), so the headings and the key agree;
    `through`: how many at the top go on (UPG-690)."""
    t = tournament or {}
    if t.get('groups'):
        drawn = [(g, f'Group {g}', sp._int(t.get('advance'), 2), rows) for g, rows in sp.group_tables(t)]
    elif t.get('format') not in ('league', 'league_knockout'):
        drawn = []
    elif t.get('pools'):
        on = 2 if t['format'] == 'league_knockout' else 0
        drawn = [(p, f'Pool {p}', on, rows) for p, rows in sp.pool_tables(t)]
    else:
        drawn = [('', 'Points table', 0, sp.standings(t))]
    letters = [letter for letter, _meaning in sp.table_key(t)['letters']] if drawn else []
    return [{'id': key, 'title': title, 'through': on, 'letters': letters,
             'rows': [dict(r, cells=[_cell(r, x) for x in letters]) for r in rows]}
            for key, title, on, rows in drawn if rows]


def _cell(row: dict, letter: str):
    field = {'P': 'played', 'W': 'won', 'D': 'drawn', 'T': 'drawn', 'L': 'lost', 'Pts': 'points',
             'Set ratio': 'set_ratio', 'Pt ratio': 'point_ratio', 'NRR': 'nrr_show'}.get(letter)
    return row[field] if field else row['for'] - row['against']      # GD or SD
