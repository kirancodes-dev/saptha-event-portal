"""
services_sports.py — sports tournaments: fixtures, results, standings (UPG-13,
UPG-266 to UPG-270).

A tournament is kept on its event as `tournament`:

    {'format': 'knockout' | 'league' | 'groups',
     'sport': 'volleyball', 'rules': {...},                # services_sport_rules
     'points': {'win': 3, 'draw': 1, 'loss': 0},          # league and group tables
     'teams':  [{'id': <registration id>, 'name': <team or lead name>}, …],
     'groups': {'A': [team id, …], …}, 'advance': 2,      # 'groups' only
     'third_place': False,
     'rosters': {team id: [{'name', 'number', 'captain', 'libero'}, …]},
     'matches': [{'id': 'm1', 'round': 1, 'stage': 'league' | 'group' | 'knockout',
                  'group': 'A', 'label': 'Semi-final',
                  'home': id|None, 'away': id|None,
                  'date': '', 'time': '', 'venue': '',
                  'home_score': None, 'away_score': None, 'winner': None,
                  'sets': [{'home': 25, 'away': 21}, …],   # sets sports
                  'status': 'scheduled' | 'live' | 'played' | 'bye',
                  'next': 'm5', 'next_side': 'home',       # knockout only
                  'loser_next': 'm8', 'loser_next_side': 'home',  # semi-finals, with a third-place match
                  'third_place': False}, …]}

Teams come from the event's confirmed registrations (UPG-08 teams are
registrations with members).

* knockout: byes up to the next power of two; a bye's team goes straight
  through, and each result moves the winner on (and, with a third-place
  match, each semi-final's loser to it).
* league: every pair once (circle method).
* groups ("league then knockout"): teams are spread over the groups like a
  snake draft, every pair in a group plays once, and once the group matches
  are played the top `advance` of each group go into a knockout, the winner
  of one group meeting the runner-up of the next.

For a sets sport (volleyball first) a result is its sets, checked against the
sport's rules, and a match can be scored point by point from the court: each
point updates the live score, and the match ends itself when a side has won
its sets. Tables count sets and points and rank by match points, then
matches won, sets ratio and points ratio.

Kept for older tournaments: one saved without `sport` is played like a goals
sport (any score, draws allowed in a league), as UPG-13 built it.
"""
from __future__ import annotations

import datetime
import math

import services_sport_rules as rules_mod
from services_sport_rules import RulesError

DEFAULT_POINTS = {'win': 3, 'draw': 1, 'loss': 0}
FORMATS = ('knockout', 'league', 'groups')
FORMAT_NAMES = {'knockout': 'Knockout', 'league': 'League', 'groups': 'League then knockout'}
GROUP_LETTERS = 'ABCDEFGH'


class TournamentError(ValueError):
    pass


def confirmed_teams(db, event_id: str) -> list:
    """[{'id', 'name'}] for every registration that isn't cancelled, in registration order."""
    teams = []
    regs = [(d.id, d.to_dict() or {}) for d in db.collection('registrations').where('event_id', '==', event_id).stream()]
    for rid, r in sorted(regs, key=lambda x: str(x[1].get('registered_at') or '')):
        if str(r.get('status') or '').strip().lower() in ('cancelled', 'refunded', 'waitlisted', 'pending payment'):
            continue
        name = r.get('team_name') if r.get('team_name') not in (None, '', 'Individual') else r.get('lead_name')
        teams.append({'id': rid, 'name': name or rid})
    return teams


def registered_players(db, event_id: str) -> dict:
    """{registration id: [names]}: the lead and the members each team registered, to start its roster."""
    out = {}
    for d in db.collection('registrations').where('event_id', '==', event_id).stream():
        r = d.to_dict() or {}
        people = [r.get('lead_name')] + [m.get('name') for m in (r.get('members') or []) if isinstance(m, dict)]
        seen, found = set(), []
        for p in people:
            p = str(p or '').strip()
            if p and p.lower() not in seen:
                seen.add(p.lower())
                found.append(p)
        out[d.id] = found
    return out


def rules_of(tournament: dict) -> dict:
    """The tournament's sport rules; an older tournament without any plays as a goals sport."""
    saved = tournament.get('rules')
    if saved and saved.get('kind'):
        return saved
    return rules_mod.rules_for('other')


def is_sets(tournament: dict) -> bool:
    return rules_of(tournament).get('kind') == 'sets'


def _match(mid, rnd, home=None, away=None, stage='knockout', group=None, label=''):
    m = {'id': mid, 'round': rnd, 'stage': stage, 'label': label, 'home': home, 'away': away,
         'date': '', 'time': '', 'venue': '',
         'home_score': None, 'away_score': None, 'winner': None, 'sets': [], 'status': 'scheduled',
         'next': None, 'next_side': None}
    if group:
        m['group'] = group
    return m


def round_label(rnd: int, rounds: int) -> str:
    left = rounds - rnd
    if left == 0:
        return 'Final'
    if left == 1:
        return 'Semi-final'
    if left == 2:
        return 'Quarter-final'
    return f'Round of {2 ** (left + 1)}'


def _bracket(slots: list, start: int = 0, third_place: bool = False) -> list:
    """A single-elimination bracket from first-round slots (pairs in order;
    None is a bye). Numbering goes round by round from m{start + 1}."""
    size = len(slots)
    rounds = int(math.log2(size))
    matches, counter, by_round = [], start, []
    for rnd in range(1, rounds + 1):
        row = []
        for _ in range(size // (2 ** rnd)):
            counter += 1
            m = _match(f"m{counter}", rnd, label=round_label(rnd, rounds))
            row.append(m)
            matches.append(m)
        by_round.append(row)
    for rnd in range(rounds - 1):           # where each winner goes next
        for i, m in enumerate(by_round[rnd]):
            m['next'] = by_round[rnd + 1][i // 2]['id']
            m['next_side'] = 'home' if i % 2 == 0 else 'away'
    for i, m in enumerate(by_round[0]):
        m['home'], m['away'] = slots[2 * i], slots[2 * i + 1]
        if m['home'] is None and m['away'] is not None:
            m['home'], m['away'] = m['away'], None
    if third_place and rounds >= 2:
        counter += 1
        third = _match(f"m{counter}", rounds, label='Third place')
        third['third_place'] = True
        for i, semi in enumerate(by_round[rounds - 2]):
            semi['loser_next'] = third['id']
            semi['loser_next_side'] = 'home' if i == 0 else 'away'
        matches.append(third)
    for m in by_round[0]:
        if m['away'] is None:
            m.update(status='bye', winner=m['home'])
            _advance(matches, m)
    return matches


def knockout(teams: list, start: int = 0, third_place: bool = False) -> list:
    """A single-elimination bracket with byes; byes are settled at once. The
    first `byes` matches get one team each, in registration order (UPG-13)."""
    n = len(teams)
    if n < 2:
        raise TournamentError("A knockout needs at least 2 teams.")
    size = 2 ** math.ceil(math.log2(n))
    byes = size - n
    queue, slots = [t['id'] for t in teams], []
    for i in range(size // 2):
        slots.append(queue.pop(0))
        slots.append(None if i < byes else queue.pop(0))
    return _bracket(slots, start, third_place and n >= 4)


def seed_positions(size: int) -> list:
    """Seed numbers (1-based) in bracket order, so 1 and 2 can meet only in the final: [1, 4, 2, 3] for 4."""
    order = [1]
    while len(order) < size:
        n = len(order) * 2
        order = [x for s in order for x in (s, n + 1 - s)]
    return order


def league(teams: list, start: int = 0, stage: str = 'league', group: str = None) -> list:
    """Every pair once, in rounds (circle method)."""
    if len(teams) < 2:
        raise TournamentError("A league needs at least 2 teams." if not group
                              else f"Group {group} needs at least 2 teams.")
    ids = [t['id'] for t in teams]
    if len(ids) % 2:
        ids.append(None)                      # a resting team each round
    n, matches, counter = len(ids), [], start
    for rnd in range(1, n):
        for i in range(n // 2):
            home, away = ids[i], ids[n - 1 - i]
            if home is not None and away is not None:
                counter += 1
                label = f"Group {group} · Round {rnd}" if group else f"Round {rnd}"
                matches.append(_match(f"m{counter}", rnd, home, away, stage=stage, group=group, label=label))
        ids = [ids[0]] + [ids[-1]] + ids[1:-1]
    return matches


def draw_groups(teams: list, count: int) -> dict:
    """{'A': [team ids], …}: teams dealt like a snake draft (A B C D D C B A …), so seeds spread."""
    if count < 2 or count > len(GROUP_LETTERS):
        raise TournamentError(f"Choose between 2 and {len(GROUP_LETTERS)} groups.")
    if len(teams) < 2 * count:
        raise TournamentError(f"{count} groups need at least {2 * count} teams (you have {len(teams)}).")
    groups = {GROUP_LETTERS[i]: [] for i in range(count)}
    letters = list(groups)
    for i, team in enumerate(teams):
        lap, pos = divmod(i, count)
        groups[letters[pos if lap % 2 == 0 else count - 1 - pos]].append(team['id'])
    return groups


def _int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _num(mid) -> int:
    return _int(str(mid)[1:], 0)


def generate(teams: list, fmt: str, points: dict = None, sport: str = '', rule_choices: dict = None,
             groups: int = 2, advance: int = 2, third_place: bool = False) -> dict:
    """A new tournament for `teams`: its sport's rules, its format's matches."""
    if fmt not in FORMATS:
        raise TournamentError("Choose knockout, league, or league then knockout.")
    try:
        rules = rules_mod.rules_for(sport, rule_choices)
    except RulesError as exc:
        raise TournamentError(str(exc)) from exc
    pts = dict(DEFAULT_POINTS, **(points or {}))
    t = {'format': fmt, 'sport': rules['sport'], 'rules': rules, 'points': pts, 'teams': teams,
         'third_place': bool(third_place), 'rosters': {}}
    if fmt == 'knockout':
        t['matches'] = knockout(teams, third_place=third_place)
    elif fmt == 'league':
        t['matches'] = league(teams)
    else:
        groups = _int(groups, 2)
        advance = _int(advance, 2)
        drawn = draw_groups(teams, groups)
        smallest = min(len(v) for v in drawn.values())
        if advance < 1 or advance >= smallest:
            raise TournamentError(f"With {smallest} teams in the smallest group, 1 to {smallest - 1} "
                                  f"can go through from each group.")
        by_id = {x['id']: x for x in teams}
        matches = []
        for letter, ids in drawn.items():
            matches += league([by_id[i] for i in ids], start=len(matches), stage='group', group=letter)
        t.update(groups=drawn, advance=advance, matches=matches)
    return t


def _find(matches, mid):
    for m in matches:
        if m['id'] == mid:
            return m
    raise TournamentError("No such match.")


def _advance(matches, m):
    if m.get('next') and m.get('winner'):
        nxt = _find(matches, m['next'])
        nxt[m['next_side']] = m['winner']
    if m.get('loser_next') and m.get('winner') and m.get('status') == 'played':
        loser = m['away'] if m['winner'] == m['home'] else m['home']
        nxt = _find(matches, m['loser_next'])
        nxt[m['loser_next_side']] = loser


def _reopen(t: dict, matches: list, m: dict) -> None:
    """A knockout match taken back to live loses its result: refused once a
    match it fed has started, else its old winner (and loser) leave the
    matches they were moved on to."""
    if not _is_knockout(t, m) or not m.get('winner'):
        return
    for key, side in (('next', 'next_side'), ('loser_next', 'loser_next_side')):
        if m.get(key):
            nxt = _find(matches, m[key])
            if nxt.get('status') in ('played', 'live'):
                raise TournamentError("The next match has already started; correct it first.")
    for key, side in (('next', 'next_side'), ('loser_next', 'loser_next_side')):
        if m.get(key) and m.get(side):
            _find(matches, m[key])[m[side]] = None


def _is_knockout(t: dict, m: dict) -> bool:
    return m.get('stage') == 'knockout' or (t.get('format') == 'knockout' and m.get('stage') != 'group')


def record_result(tournament: dict, match_id: str, home_score: int, away_score: int, winner: str = '',
                  sets: list = None, live: bool = False) -> dict:
    """Enter or correct a result.

    A sets sport takes its sets (`sets`, [{'home', 'away'}, …]) and works out
    the score in sets and the winner; a set score that the rules don't allow
    is refused. Other sports take the two scores. `live` saves a score for a
    match still being played (no winner, not in the table yet).

    A knockout needs a winner (the higher score, or the one chosen after a
    tie) and moves it on; a correction that changes who went through is
    refused once the next match has started. A sport without draws (say
    basketball) can't end level in a league either."""
    t = dict(tournament)
    rules = rules_of(t)
    matches = [dict(m) for m in t.get('matches') or []]
    m = _find(matches, match_id)
    if not m.get('home') or not m.get('away'):
        raise TournamentError("Both teams must be known before a result is entered.")
    knockout_match = _is_knockout(t, m)
    if sets is not None:   # [(home, away), …] is taken as well as [{'home', 'away'}, …]
        sets = [dict(s) if isinstance(s, dict) else {'home': int(s[0]), 'away': int(s[1])} for s in sets]

    if rules['kind'] == 'sets' and sets is not None:
        try:
            state = rules_mod.live_state(rules, sets)
            if live and state['over']:
                live = False
            summary = None if live else rules_mod.match_from_sets(rules, sets)
        except RulesError as exc:
            raise TournamentError(str(exc)) from exc
        if live:
            _reopen(t, matches, m)
            m.update(sets=[dict(s) for s in sets], home_score=state['home_sets'], away_score=state['away_sets'],
                     status='live', winner=None)
            t['matches'] = matches
            return t
        home_score, away_score = summary['home_sets'], summary['away_sets']
        win = m['home'] if summary['winner'] == 'home' else m['away']
    else:
        if rules['kind'] == 'sets':
            raise TournamentError("Enter the score of each set.")
        if home_score < 0 or away_score < 0:
            raise TournamentError("Scores can't be negative.")
        if live:
            _reopen(t, matches, m)
            m.update(home_score=home_score, away_score=away_score, status='live', winner=None)
            t['matches'] = matches
            return t
        win = None
        if home_score != away_score:
            win = m['home'] if home_score > away_score else m['away']
        elif knockout_match:
            if winner in (m['home'], m['away']):
                win = winner                       # decided on penalties, a tie-break, …
            else:
                raise TournamentError("It's a tie: choose who goes through.")
        elif not rules.get('draws', True):
            raise TournamentError(f"A {rules['name'].lower()} match can't end level: enter the score "
                                  f"after extra time.")

    if knockout_match:
        for key in ('next', 'loser_next'):
            if m.get(key):
                nxt = _find(matches, m[key])
                if nxt.get('status') in ('played', 'live') and m.get('winner') and m['winner'] != win:
                    raise TournamentError("The next match has already started; correct it first.")
    m.update(home_score=home_score, away_score=away_score, status='played', winner=win)
    if sets is not None:
        m['sets'] = [dict(s) for s in sets]
    if knockout_match:
        _advance(matches, m)
    t['matches'] = matches
    return t


def score_point(tournament: dict, match_id: str, side: str, undo: bool = False) -> dict:
    """One rally point for `side` (or take one back) in a sets match scored live
    from the court. The match is saved as live, and as played (with the winner
    moved on in a knockout) the moment a side has won its sets."""
    rules = rules_of(tournament)
    if rules['kind'] != 'sets':
        raise TournamentError("Point-by-point scoring is for sets sports such as volleyball.")
    m = _find(tournament.get('matches') or [], match_id)
    if m.get('status') == 'played':
        raise TournamentError("This match is finished; correct its sets in the result form.")
    if m.get('status') == 'bye':
        raise TournamentError("A bye has nothing to score.")
    if not m.get('home') or not m.get('away'):
        raise TournamentError("Both teams must be known before the match is scored.")
    try:
        if undo:
            sets = rules_mod.undo_point(rules, m.get('sets') or [], side)
        else:
            sets = rules_mod.score_point(rules, m.get('sets') or [], side)
    except RulesError as exc:
        raise TournamentError(str(exc)) from exc
    if not sets:
        t = dict(tournament)
        matches = [dict(x) for x in t.get('matches') or []]
        _find(matches, match_id).update(sets=[], home_score=None, away_score=None, status='scheduled')
        t['matches'] = matches
        return t
    return record_result(tournament, match_id, 0, 0, sets=sets, live=True)


def update_schedule(tournament: dict, match_id: str, date: str, time: str, venue: str) -> dict:
    t = dict(tournament)
    matches = [dict(m) for m in t.get('matches') or []]
    m = _find(matches, match_id)
    m.update(date=date.strip()[:20], time=time.strip()[:10], venue=venue.strip()[:200])
    t['matches'] = matches
    return t


def auto_schedule(tournament: dict, date: str, start: str, minutes: int, courts: list) -> dict:
    """Times and courts for every match not yet started: matches fill the
    courts slot by slot, in round order, a team never plays twice in one slot,
    and a knockout match comes after the matches that feed it. A slot past
    midnight moves to the next day."""
    try:
        day = datetime.date.fromisoformat(str(date).strip()[:10])
        clock = datetime.datetime.strptime(str(start).strip()[:5], '%H:%M').time()
    except ValueError as exc:
        raise TournamentError("Give the first match's date and time.") from exc
    minutes = _int(minutes)
    if not 10 <= minutes <= 600:
        raise TournamentError("Each match slot must be 10 to 600 minutes.")
    courts = [str(c).strip()[:60] for c in courts if str(c).strip()][:20]
    if not courts:
        raise TournamentError("Name at least one court.")
    t = dict(tournament)
    matches = [dict(m) for m in t.get('matches') or []]
    stage_order = {'group': 0, 'league': 0, 'knockout': 1}

    def is_final(m):
        return 1 if _is_knockout(t, m) and not m.get('next') and not m.get('third_place') else 0

    todo = [m for m in matches if m.get('status') in ('scheduled', None)]
    todo.sort(key=lambda m: (stage_order.get(m.get('stage') or 'knockout', 1), m['round'], is_final(m),
                             _num(m['id'])))
    feeders = {}
    for m in matches:
        for key in ('next', 'loser_next'):
            if m.get(key) and m.get('status') != 'bye':
                feeders.setdefault(m[key], []).append(m['id'])
    finals = [m['id'] for m in matches if is_final(m)]
    thirds = [m['id'] for m in matches if m.get('third_place')]
    if finals and thirds:             # the third-place match is played before the final
        feeders.setdefault(finals[0], []).append(thirds[0])
    slot_of = {m['id']: -1 for m in matches if m.get('status') in ('played', 'bye', 'live')}
    first = datetime.datetime.combine(day, clock)
    slot, pending = 0, list(todo)
    while pending:
        busy, used = set(), 0
        for m in list(pending):
            if used == len(courts):
                break
            if any(slot_of.get(f, slot) >= slot for f in feeders.get(m['id'], [])):
                continue
            teams = {x for x in (m.get('home'), m.get('away')) if x}
            if teams & busy:
                continue
            at = first + datetime.timedelta(minutes=slot * minutes)
            m.update(date=at.date().isoformat(), time=at.strftime('%H:%M'), venue=courts[used])
            busy |= teams
            slot_of[m['id']] = slot
            used += 1
            pending.remove(m)
        slot += 1
        if slot > 10000:      # a safety stop; the feeders always clear
            raise TournamentError("Couldn't fit the matches into slots.")
    t['matches'] = matches
    t['schedule'] = {'date': day.isoformat(), 'start': clock.strftime('%H:%M'), 'minutes': minutes,
                     'courts': courts}
    return t


# ── Tables ─────────────────────────────────────────────────────────────────

def _blank_row(team_id, name):
    return {'id': team_id, 'name': name, 'played': 0, 'won': 0, 'drawn': 0, 'lost': 0, 'for': 0,
            'against': 0, 'points': 0, 'sets_won': 0, 'sets_lost': 0, 'set_ratio': '–', 'point_ratio': '–'}


def standings(tournament: dict, group: str = None) -> list:
    """Table rows, best first. Goals and points sports: points, goal
    difference, goals for, name. Sets sports: points (FIVB match points or
    points per win), matches won, sets ratio, points ratio, name. With
    `group`, only that group's teams and matches; knockout matches never
    count."""
    rules = rules_of(tournament)
    pts = dict(DEFAULT_POINTS, **(tournament.get('points') or {}))
    members = set((tournament.get('groups') or {}).get(group) or []) if group else None
    rows = {t['id']: _blank_row(t['id'], t['name']) for t in tournament.get('teams') or []
            if members is None or t['id'] in members}
    for m in tournament.get('matches') or []:
        if m.get('status') != 'played' or m['home'] not in rows or m['away'] not in rows:
            continue
        if _is_knockout(tournament, m) and tournament.get('format') != 'league':
            continue
        if group and m.get('group') != group:
            continue
        h, a = rows[m['home']], rows[m['away']]
        hs, as_ = int(m['home_score']), int(m['away_score'])
        if rules['kind'] == 'sets' and m.get('sets'):
            hp = sum(int(s['home']) for s in m['sets'])
            ap = sum(int(s['away']) for s in m['sets'])
            for row, f, ag, sw, sl in ((h, hp, ap, hs, as_), (a, ap, hp, as_, hs)):
                row['played'] += 1
                row['for'] += f
                row['against'] += ag
                row['sets_won'] += sw
                row['sets_lost'] += sl
            win_row, lose_row = (h, a) if hs > as_ else (a, h)
            wp, lp = rules_mod.match_points(rules, max(hs, as_), min(hs, as_), pts)
            win_row['won'] += 1
            lose_row['lost'] += 1
            win_row['points'] += wp
            lose_row['points'] += lp
            continue
        for row, f, ag in ((h, hs, as_), (a, as_, hs)):
            row['played'] += 1
            row['for'] += f
            row['against'] += ag
        if hs > as_:
            h['won'] += 1; a['lost'] += 1; h['points'] += pts['win']; a['points'] += pts['loss']  # noqa: E702
        elif as_ > hs:
            a['won'] += 1; h['lost'] += 1; a['points'] += pts['win']; h['points'] += pts['loss']  # noqa: E702
        else:
            h['drawn'] += 1; a['drawn'] += 1; h['points'] += pts['draw']; a['points'] += pts['draw']  # noqa: E702
    if rules['kind'] == 'sets':
        for r in rows.values():
            r['set_ratio'] = rules_mod.show_ratio(r['sets_won'], r['sets_lost'])
            r['point_ratio'] = rules_mod.show_ratio(r['for'], r['against'])
        return sorted(rows.values(), key=lambda r: (-r['points'], -r['won'],
                                                    -rules_mod.ratio(r['sets_won'], r['sets_lost']),
                                                    -rules_mod.ratio(r['for'], r['against']), r['name']))
    if rules_mod.is_cricket(rules):     # UPG-297: points, wins, then net run rate
        import services_sport_cricket
        return services_sport_cricket.add_nrr(tournament, list(rows.values()), group)
    return sorted(rows.values(), key=lambda r: (-r['points'], -(r['for'] - r['against']), -r['for'], r['name']))


def group_tables(tournament: dict) -> list:
    """[(letter, rows)] for a 'groups' tournament, in group order."""
    return [(g, standings(tournament, g)) for g in sorted((tournament.get('groups') or {}))]


def group_stage_done(tournament: dict) -> bool:
    group = [m for m in tournament.get('matches') or [] if m.get('stage') == 'group']
    return bool(group) and all(m.get('status') == 'played' for m in group)


def knockout_started(tournament: dict) -> bool:
    return any(m.get('stage') == 'knockout' for m in tournament.get('matches') or [])


def qualifiers_slots(tournament: dict) -> list:
    """First-round slots of the knockout after the groups. With 2 going through
    from each of an even number of groups whose total is a power of two, the
    winner of each group meets the runner-up of its neighbour (A1 v B2, B1 v A2)
    and the two winners of a pair start in opposite halves; otherwise the
    qualifiers are seeded by place in group, then points and ratios."""
    tables = dict(group_tables(tournament))
    adv = int(tournament.get('advance') or 2)
    letters = sorted(tables)
    total = len(letters) * adv
    if adv == 2 and len(letters) % 2 == 0 and total & (total - 1) == 0:
        top, bottom = [], []
        for i in range(0, len(letters), 2):
            a, b = tables[letters[i]], tables[letters[i + 1]]
            top.append((a[0]['id'], b[1]['id']))
            bottom.append((b[0]['id'], a[1]['id']))
        return [x for pair in top + bottom for x in pair]
    seeded = []
    for place in range(adv):
        same_place = [tables[g][place] for g in letters if len(tables[g]) > place]
        same_place.sort(key=lambda r: (-r['points'], -r['won'], -rules_mod.ratio(r['sets_won'], r['sets_lost']),
                                       -r.get('nrr', 0), -(r['for'] - r['against']), -r['for'], r['name']))
        seeded += [r['id'] for r in same_place]
    size = 2 ** math.ceil(math.log2(len(seeded)))
    return [seeded[s - 1] if s <= len(seeded) else None for s in seed_positions(size)]


def make_knockout(tournament: dict) -> dict:
    """Add the knockout to a 'groups' tournament once every group match is played."""
    if tournament.get('format') != 'groups':
        raise TournamentError("Only a league-then-knockout tournament has a knockout to add.")
    if not group_stage_done(tournament):
        raise TournamentError("Enter every group match first.")
    t = dict(tournament)
    matches = [dict(m) for m in t.get('matches') or []]
    if any(m.get('stage') == 'knockout' and m.get('status') in ('played', 'live') for m in matches):
        raise TournamentError("The knockout has started; it can't be drawn again.")
    matches = [m for m in matches if m.get('stage') != 'knockout']
    slots = qualifiers_slots(t)
    ko = _bracket(slots, start=max(_num(m['id']) for m in matches),
                  third_place=bool(t.get('third_place')) and len([s for s in slots if s]) >= 4)
    for m in ko:
        m['stage'] = 'knockout'
    t['matches'] = matches + ko
    return t


def champion(tournament: dict):
    """The knockout's winner once the final is played, else None."""
    if tournament.get('format') not in ('knockout', 'groups'):
        return None
    final = [m for m in tournament.get('matches') or []
             if _is_knockout(tournament, m) and not m.get('next') and not m.get('third_place')]
    return final[0].get('winner') if final and final[0].get('status') in ('played', 'bye') else None


def podium(tournament: dict) -> dict:
    """{'first', 'second', 'third'} team ids as far as the results show them."""
    if tournament.get('format') == 'league':
        matches = tournament.get('matches') or []
        table = standings(tournament)
        if not matches or not all(m.get('status') == 'played' for m in matches):
            return {'first': None, 'second': None, 'third': None}
        return {'first': table[0]['id'], 'second': table[1]['id'] if len(table) > 1 else None,
                'third': table[2]['id'] if len(table) > 2 else None}
    out = {'first': champion(tournament), 'second': None, 'third': None}
    for m in tournament.get('matches') or []:
        if not _is_knockout(tournament, m) or m.get('status') != 'played':
            continue
        loser = m['away'] if m.get('winner') == m['home'] else m['home']
        if m.get('third_place'):
            out['third'] = m['winner']
        elif not m.get('next') and out['first']:
            out['second'] = loser
    return out


def live_matches(tournament: dict) -> list:
    return [m for m in tournament.get('matches') or [] if m.get('status') == 'live']


def names(tournament: dict) -> dict:
    return {t['id']: t['name'] for t in tournament.get('teams') or []}


# ── Rosters ────────────────────────────────────────────────────────────────

def roster_from_form(names_: list, numbers: list, captain: str, liberos: list) -> list:
    """A roster from the staff page's rows: names, jersey numbers, the captain's
    row number and the libero row numbers (as strings)."""
    roster = []
    picked = {str(x) for x in liberos}
    for i, name in enumerate(names_[:40]):
        name = str(name or '').strip()[:80]
        if not name:
            continue
        roster.append({'name': name, 'number': str(numbers[i] if i < len(numbers) else '').strip()[:3],
                       'captain': str(i) == str(captain), 'libero': str(i) in picked})
    return roster


def set_roster(tournament: dict, team_id: str, roster: list) -> tuple:
    """Save a team's player list; returns (tournament, problems). Problems are
    shown to the organiser, and don't stop the list being saved."""
    if team_id not in names(tournament):
        raise TournamentError("No such team in this tournament.")
    t = dict(tournament)
    rosters = dict(t.get('rosters') or {})
    rosters[team_id] = roster
    t['rosters'] = rosters
    return t, rules_mod.roster_problems(rules_of(t), roster)


def roster_problems(tournament: dict) -> dict:
    """{team id: [problems]} for every team with a saved roster."""
    rules = rules_of(tournament)
    return {tid: rules_mod.roster_problems(rules, r) for tid, r in (tournament.get('rosters') or {}).items()}
