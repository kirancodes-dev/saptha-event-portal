"""
services_sports.py — sports tournaments of every kind: fixtures, results,
standings (UPG-13, UPG-567).

A tournament is kept on its event as `tournament`:

    {'format': 'knockout' | 'league' | 'league_knockout' | 'groups',
     'sport': 'Kabaddi' | 'volleyball' | …,                 # optional
     'rules': {...},                                        # services_sport_rules; every sport but kabaddi
     'points': {'win': 3, 'draw': 1, 'loss': 0,             # league only
                'close_loss': 0, 'close_margin': 0},        # kabaddi: 1 within 7
     'playoffs': {'size': 4, 'seeds': [...]},               # league then knockout
     'legs': 2,                                             # each pair plays twice, home and away
     'pools': ['A', 'B'], 'cross': True,                    # two pools, an inter-pool round
     'groups': {'A': [team id, …], …}, 'advance': 2,        # 'groups' only
     'rosters': {team id: [{'name', 'number', 'captain', 'libero'}, …]},
     'teams':  [{'id': <registration id>, 'name': <team or lead name>,
                 'pool': 'A', 'seed': 1, 'logo': <url>}, …],
     'matches': [{'id': 'm1', 'round': 1, 'home': id|None, 'away': id|None,
                  'date': '', 'time': '', 'venue': '',
                  'home_score': None, 'away_score': None, 'winner': None,
                  'sets': [{'home': 25, 'away': 21}, …],    # sets sports
                  'status': 'scheduled' | 'live' | 'played' | 'bye',
                  'next': 'm5', 'next_side': 'home',        # knockout only
                  'stage': 'final' | 'third' | 'group' | …, # where it is in the draw
                  'group': 'A', 'label': 'Quarter-final',   # what people call it
                  'loser_next': 'm8', 'loser_side': 'home',  # a semi-final's loser to the third-place match
                  'pool': 'A', 'leg': 2, 'cross': True}, …]}  # a pool match, its leg; an inter-pool match

Teams come from the event's confirmed registrations (UPG-08 teams are
registrations with members). A knockout gets byes up to the next power of
two; a bye's team goes straight through, and each result moves the winner on.
A league plays every pair once (circle method) and its table counts played,
won, drawn, lost, scored, conceded and points. A league then knockout plays
the league, then its top 4 (or 2) play off (UPG-350). Groups then knockout
spreads the teams over 2 to 8 groups like a snake draft, every pair in a group
plays, and the top `advance` of each group go into a knockout, the winner of
one group meeting the runner-up of the next (UPG-591).

How a sport is scored is its rules' business (services_sport_rules): a sets
sport (volleyball, badminton, …) takes its sets, checked against the rules, and
can be scored rally by rally; cricket has innings and a net run rate; goals and
points sports take the two scores. Kabaddi is scored by its own live scorer
(services_live_match) and keeps no `rules`; neither does a tournament saved
without a sport, which plays like a goals sport.

A league then knockout may have two pools, A and B (UPG-381), like a
kabaddi premier league: each pool plays its own league, once or twice
(home and away, UPG-382), then an inter-pool round, A1 v B1, A2 v B2, …,
whose points count in each team's own pool table (UPG-383), and then 1st A
v 2nd B and 1st B v 2nd A in the semi-finals (UPG-384). The matches are
numbered M-01, M-02, … pool A first, then pool B, then the inter-pool round,
then the playoffs; a schedule file sets every date, time and venue at once
(UPG-385); each team may have a logo (UPG-386).

Once the deciding matches are played, `placings` gives each team's place and
`publish` makes it the event's result (UPG-342): places on the registrations,
the result email and WhatsApp to the placed teams, a push to everyone, and the
position certificates.

Every change to the fixtures goes through `change`, which holds a short lock
across every copy of the app while it reads the tournament, changes it and
writes it back, so two results saved at the same moment both stay (UPG-354).

Mistakes are fixed from the page, not in code (UPG-355 to UPG-359): a result
cleared (and the knockout winner taken back), a walkover, a team withdrawn or
brought back, renamed, replaced or added late, a match's teams changed, the
points rule changed, the playoffs undone, and corrected results published again.
"""
import contextlib
import datetime
import logging
import math
import threading
import time

import services_sport_rules as rules_mod
from services_registration_state import taking_part
from services_sport_rules import RulesError

log = logging.getLogger(__name__)

DEFAULT_POINTS = {'win': 3, 'draw': 1, 'loss': 0, 'close_loss': 0, 'close_margin': 0}
# A kabaddi league (UPG-350): 5 a win, 3 a tie, 1 for losing by 7 points or fewer
KABADDI_POINTS = {'win': 5, 'draw': 3, 'loss': 0, 'close_loss': 1, 'close_margin': 7}
# PKL Season 12 (2025) (UPG-396): 2 a win, 0 a loss, and no ties: a match level at
# full time goes to a tie-breaker (a five-raid shootout, then a golden raid, then
# a coin toss), whose winner takes the win; the match keeps its full-time score.
PKL12_POINTS = {'win': 2, 'draw': 0, 'loss': 0, 'close_loss': 0, 'close_margin': 0}
RULES = {'pkl12': 'PKL Season 12: win 2, loss 0, a tie goes to the tie-breaker',
         'classic': 'Older PKL: win 5, tie 3, lost by 7 or fewer 1, loss 0'}
TIEBREAK_WAYS = {'shootout': 'shootout', 'golden': 'golden raid', 'toss': 'coin toss'}
FORMATS = ('knockout', 'league', 'league_knockout', 'groups')
POOLS = ('A', 'B')                       # two pools (UPG-381)
GROUP_LETTERS = 'ABCDEFGH'               # groups, then a knockout (UPG-591)
FORMAT_NAMES = {'knockout': 'Knockout', 'league': 'League', 'league_knockout': 'League then knockout',
                'groups': 'Groups then knockout'}
TRIANGULAR = 'triangular'                # 3 teams: each plays the other two, then 1st v 2nd (UPG-473)


def format_name(tournament: 'dict | None', empty: str = 'Not generated') -> str:
    """'Triangular series', 'League then knockout', …; `empty` before the fixtures."""
    if not tournament:
        return empty
    if tournament.get('triangular'):
        return 'Triangular series'
    return FORMAT_NAMES.get(tournament.get('format'), str(tournament.get('format') or '').title())


KNOCKOUT_STAGES = ('semi', 'final', 'third', 'qualifier1', 'eliminator', 'qualifier2')
STAGE_NAMES = {'final': 'Final', 'semi': 'Semi-final', 'third': 'Third place',
               'qualifier1': 'Qualifier 1', 'eliminator': 'Eliminator', 'qualifier2': 'Qualifier 2'}
# IPL-style playoffs (UPG-479): Qualifier 1 (1st v 1st, or 1 v 2) and the
# Eliminator (2nd v 2nd, or 3 v 4); Qualifier 2 is Q1's loser v the
# Eliminator's winner; the final is Q1's winner v Q2's winner. 4 matches.
IPL = 'ipl'
IPL_FIRST = ('qualifier1', 'eliminator')


class TournamentError(ValueError):
    pass


# ── One change at a time (UPG-354) ─────────────────────────────────────────
LOCK_SECONDS = 10        # a lock older than this is taken over (its holder died)
LOCK_WAIT = 8.0
_plocks: dict = {}
_plocks_guard = threading.Lock()


def _process_lock(event_id):
    with _plocks_guard:
        return _plocks.setdefault(event_id, threading.Lock())


@contextlib.contextmanager
def one_at_a_time(event_id: str):
    """One change to an event's fixtures, meet or chess rounds at a time, on every
    copy of the app. Read what you change inside it (UPG-354, UPG-733)."""
    with _process_lock(event_id), _tournament_lock(event_id):
        yield


@contextlib.contextmanager
def _tournament_lock(event_id: str):
    """A lease in the shared counter table (one conditional UPDATE takes it),
    so two copies of the app never change one tournament at once."""
    from sqlalchemy import update
    from sqlalchemy.exc import IntegrityError
    from db_pg import get_session
    from models_pg import TicketTypeSale
    key = f"{event_id}:tournament-lock"
    try:
        with get_session(primary=True) as s:
            if s.get(TicketTypeSale, key) is None:
                s.add(TicketTypeSale(key=key, sold=0))
    except IntegrityError:
        pass                                   # another copy made it first
    deadline = time.time() + LOCK_WAIT
    while True:
        now = int(time.time())
        with get_session(primary=True) as s:
            taken = s.execute(update(TicketTypeSale)
                              .where(TicketTypeSale.key == key, TicketTypeSale.sold < now - LOCK_SECONDS)
                              .values(sold=now)).rowcount == 1
        if taken:
            break
        if time.time() > deadline:
            raise TournamentError("Someone else is saving a change to this tournament. Try again in a moment.")
        time.sleep(0.05)
    try:
        yield
    finally:
        with get_session(primary=True) as s:
            s.execute(update(TicketTypeSale).where(TicketTypeSale.key == key, TicketTypeSale.sold == now)
                      .values(sold=0))


def change(db, event_id: str, fn, notes: list = None) -> dict:
    """Read the event's tournament afresh, apply `fn(tournament, event)` (which
    returns the new tournament or raises TournamentError) and save it, all under
    the lock. Returns the saved tournament. `notes` collects what else the change
    did, to be told to the person (the knockout drawn again, UPG-688). Once it is
    saved, the teams concerned are told what is new for them (UPG-345)."""
    import services_match_notices as match_notices
    news = []
    with one_at_a_time(event_id):
        ref = db.collection('events').document(event_id)
        snap = ref.get()
        event = dict(snap.to_dict() or {}, id=event_id)
        before = event.get('tournament') or {}
        t = fn(before, event)
        kabaddi = t.get('format') == 'groups' and is_kabaddi(t)
        if kabaddi:                            # its matches being played are kept apart from the fixtures
            import services_live_match as live
        after = knockout_after(before, t, live.started(db, event_id) if kabaddi else ())
        redrawn = _knockout_matches_of(after) != _knockout_matches_of(t)
        try:
            told, news = match_notices.news(event, before, after)
            after = dict(after, told=told)
        except Exception:
            log.exception("What to tell the teams of %s couldn't be worked out", event_id)
        ref.update({'tournament': after})
        if redrawn:
            if kabaddi:                        # opened for scoring, not started: made again with the new teams
                live.forget(db, event_id, {m['id'] for m in after['matches'] if m.get('stage') == 'knockout'})
            if notes is not None:
                notes.append(KNOCKOUT_REDRAWN)
    try:                                       # outside the lock; a notice that fails never undoes the save
        if news:
            match_notices.send(db, event, news)
    except Exception:
        log.exception("The teams of %s weren't all told", event_id)
    return after


def confirmed_teams(db, event_id: str) -> list:
    """[{'id', 'name'}] for every registration taking part (UPG-661), in registration order;
    with 'logo' when the lead uploaded the team's logo at registration (UPG-405)."""
    teams = []
    regs = [(d.id, d.to_dict() or {}) for d in db.collection('registrations').where('event_id', '==', event_id).stream()]
    for rid, r in sorted(regs, key=lambda x: str(x[1].get('registered_at') or '')):
        if not taking_part(r):
            continue
        name = r.get('team_name') if r.get('team_name') not in (None, '', 'Individual') else r.get('lead_name')
        team = {'id': rid, 'name': name or rid}
        if r.get('team_logo'):
            team['logo'] = r['team_logo']
        teams.append(team)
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


# ── The sport's rules (UPG-589) ─────────────────────────────────────────────
def rules_of(tournament: dict) -> dict:
    """The tournament's sport rules; one without any (kabaddi, or an older one) plays as a goals sport."""
    saved = tournament.get('rules')
    if saved and saved.get('kind'):
        return saved
    return rules_mod.rules_for('other')


def is_sets(tournament: dict) -> bool:
    return rules_of(tournament).get('kind') == 'sets'


def sport_name(tournament: dict) -> str:
    """'Volleyball', 'Kabaddi', …: the sport as people read it; '' when none was given."""
    t = tournament or {}
    return str((t.get('rules') or {}).get('name') or t.get('sport') or '')


def _int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _num(mid) -> int:
    return _int(str(mid or '').lstrip('m'), 0)


def _match(mid, rnd, home=None, away=None):
    return {'id': mid, 'round': rnd, 'home': home, 'away': away, 'date': '', 'time': '', 'venue': '',
            'home_score': None, 'away_score': None, 'winner': None, 'status': 'scheduled',
            'next': None, 'next_side': None}


def round_label(rnd: int, rounds: int) -> str:
    left = rounds - rnd
    return {0: 'Final', 1: 'Semi-final', 2: 'Quarter-final'}.get(left, f'Round of {2 ** (left + 1)}')


def _bracket(slots: list, start: int = 0, third_place: bool = False) -> list:
    """A single-elimination bracket from first-round slots (pairs in order; None
    is a bye, settled at once). Numbered round by round from m{start + 1}. With
    `third_place`, the semi-finals' losers meet for third (UPG-342)."""
    size = len(slots)
    rounds = int(math.log2(size))
    matches, counter, by_round = [], start, []
    for rnd in range(1, rounds + 1):
        row = []
        for _ in range(size // (2 ** rnd)):
            counter += 1
            m = dict(_match(f"m{counter}", rnd), label=round_label(rnd, rounds))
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
    by_round[-1][0]['stage'] = 'final'
    if rounds >= 2:
        for m in by_round[-2]:
            m['stage'] = 'semi'
    if third_place and rounds >= 2:
        counter += 1
        third = dict(_match(f"m{counter}", rounds), stage='third', label='Third place')
        matches.append(third)
        for i, m in enumerate(by_round[-2]):
            m.update(loser_next=third['id'], loser_side='home' if i % 2 == 0 else 'away')
    for m in by_round[0]:
        if m['away'] is None:
            m.update(status='bye', winner=m['home'])
            _advance(matches, m)
    return matches


def knockout(teams: list, third_place: bool = False) -> list:
    """A single-elimination bracket; the first matches get one team each when the
    teams aren't a power of two, and that team goes straight through (UPG-13)."""
    n = len(teams)
    if n < 2:
        raise TournamentError("A knockout needs at least 2 teams.")
    if third_place and n < 4:
        raise TournamentError("A third-place match needs at least 4 teams.")
    size = 2 ** math.ceil(math.log2(n))
    byes = size - n
    queue, slots = [t['id'] for t in teams], []
    for i in range(size // 2):
        slots.append(queue.pop(0))
        slots.append(None if i < byes else queue.pop(0))
    return _bracket(slots, third_place=third_place)


def seed_positions(size: int) -> list:
    """Seed numbers (1-based) in bracket order, so 1 and 2 can meet only in the final: [1, 4, 2, 3] for 4."""
    order = [1]
    while len(order) < size:
        n = len(order) * 2
        order = [x for s in order for x in (s, n + 1 - s)]
    return order


def league(teams: list) -> list:
    """Every pair once, in rounds (circle method)."""
    if len(teams) < 2:
        raise TournamentError("A league needs at least 2 teams.")
    ids = [t['id'] for t in teams]
    if len(ids) % 2:
        ids.append(None)                      # a resting team each round
    n, matches, counter = len(ids), [], 0
    for rnd in range(1, n):
        for i in range(n // 2):
            home, away = ids[i], ids[n - 1 - i]
            if home is not None and away is not None:
                counter += 1
                matches.append(_match(f"m{counter}", rnd, home, away))
        ids = [ids[0]] + [ids[-1]] + ids[1:-1]
    return matches


def _legs(matches: list, legs: int) -> list:
    """Leg 2 plays every leg-1 match again with home and away swapped, in
    rounds after leg 1's (UPG-382)."""
    if legs != 2:
        return matches
    last = max([m['round'] for m in matches] or [0])
    for m in matches:
        m['leg'] = 1
    again = [dict(_match('', m['round'] + last, m['away'], m['home']), leg=2) for m in matches]
    return matches + again


def _number(matches: list) -> list:
    for i, m in enumerate(matches, start=1):
        m['id'] = f"m{i}"
    return matches


def _pooled(teams: list, legs: int, cross: bool) -> list:
    """Each pool's league (pool A's matches first, then pool B's), then the
    inter-pool round: the same seed from each pool (UPG-381 to UPG-383)."""
    by_pool = {p: sorted([x for x in teams if x.get('pool') == p], key=lambda x: x.get('seed') or 0) for p in POOLS}
    for p, members in by_pool.items():
        if len(members) < 2:
            raise TournamentError(f"Pool {p} needs at least 2 teams.")
    matches = []
    for p in POOLS:
        for m in _legs(league(by_pool[p]), legs):
            m.update(pool=p, stage='league')
            matches.append(m)
    if cross:
        rnd = max(m['round'] for m in matches) + 1
        for a, b in zip(by_pool['A'], by_pool['B']):
            matches.append(dict(_match('', rnd, a['id'], b['id']), stage='league', cross=True))
    return _number(matches)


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


def _grouped(teams: list, groups: int, advance: int, legs: int) -> tuple:
    """({'A': [team ids], …}, how many go through, the matches): every group's league, group A first (UPG-591)."""
    drawn = draw_groups(teams, _int(groups, 2))
    advance = _int(advance, 2)
    smallest = min(len(v) for v in drawn.values())
    if advance < 1 or advance >= smallest:
        raise TournamentError(f"With {smallest} teams in the smallest group, 1 to {smallest - 1} "
                              f"can go through from each group.")
    by_id = {x['id']: x for x in teams}
    matches = []
    for letter, ids in drawn.items():
        for m in _legs(league([by_id[i] for i in ids]), legs):
            m.update(stage='group', group=letter, label=f"Group {letter} · Round {m['round']}")
            matches.append(m)
    return drawn, advance, _number(matches)


def _sport(name: str, rule_choices: dict = None) -> dict:
    """{'sport'} and, for every sport but kabaddi (which has its own scorer), its {'rules'} and {'rosters'}."""
    name = ' '.join(str(name or '').split())[:60]
    if not name:
        return {}
    key = rules_mod.sport_key(name)
    if key == 'kabaddi':
        return {'sport': 'Kabaddi'}
    try:
        rules = rules_mod.rules_for(key, rule_choices)
    except RulesError as exc:
        raise TournamentError(str(exc)) from exc
    if key == 'other' and name.lower() != 'other':
        rules['name'] = name                   # a sport we have no rules for keeps the name it was given
    return {'sport': key, 'rules': rules, 'rosters': {}}


def generate(teams: list, fmt: str, points: dict = None, third_place: bool = False, sport: str = '',
             legs: int = 1, pools: dict = None, cross: bool = False, tiebreak: bool = False,
             rule_choices: dict = None, groups: int = 2, advance: int = 2) -> dict:
    """`pools` maps a team id to ('A' or 'B', seed); only a league then knockout has pools.
    `tiebreak`: a match level at full time is decided by a tie-breaker (PKL Season 12, UPG-396).
    `fmt` 'triangular' (UPG-473): exactly 3 teams, each plays the other two
    (twice with `legs` 2), then the top 2 play the final; a league then knockout
    underneath, so everything else works as for one.
    `fmt` 'groups' (UPG-591): `groups` groups, the top `advance` of each go through.
    `sport` brings its rules, with the organiser's `rule_choices` (best of, overs, …)."""
    of_sport = _sport(sport, rule_choices)
    triangular = fmt == TRIANGULAR
    if triangular:
        if len(teams) != 3:
            raise TournamentError(f"A triangular series is for exactly 3 teams; there are {len(teams)} confirmed.")
        if pools:
            raise TournamentError("A triangular series has no pools: choose No pools.")
        fmt = 'league_knockout'
    if fmt not in FORMATS:
        raise TournamentError("Choose knockout, league, league then knockout, or groups then knockout.")
    legs = 2 if str(legs) == '2' else 1
    if pools and fmt != 'league_knockout':
        raise TournamentError("Pools need the format League then knockout: the pools' top teams play the semi-finals.")
    if pools:
        teams = [dict(x, pool=(pools.get(x['id']) or ('', 0))[0], seed=(pools.get(x['id']) or ('', 0))[1])
                 for x in teams]
        if any(x['pool'] not in POOLS for x in teams):
            raise TournamentError("Put every team in pool A or pool B.")
        for p in POOLS:
            seeds = [x['seed'] for x in teams if x['pool'] == p]
            if len(set(seeds)) != len(seeds):
                raise TournamentError(f"Two teams in pool {p} have the same seed number.")
        matches = _pooled(teams, legs, cross)
    elif fmt == 'knockout':
        matches = knockout(teams, third_place)
    elif fmt == 'groups':
        drawn, advance, matches = _grouped(teams, groups, advance, legs)
    else:
        matches = _number(_legs(league(teams), legs))
        if fmt == 'league_knockout':
            if len(teams) < 3:
                raise TournamentError("A league then knockout needs at least 3 teams.")
            for m in matches:
                m['stage'] = 'league'
    t = {'format': fmt, 'points': dict(DEFAULT_POINTS, **(points or {})), 'teams': teams, 'matches': matches}
    t.update(of_sport)
    if fmt in ('league_knockout', 'groups'):
        t['third_place'] = bool(third_place)
    if fmt == 'groups':
        t.update(groups=drawn, advance=advance)
    if legs == 2 and fmt != 'knockout':
        t['legs'] = 2
    if pools:
        t['pools'] = list(POOLS)
        t['cross'] = bool(cross)
    if tiebreak:
        t['tiebreak'] = True
    if triangular:
        t['triangular'] = True
        t['third_place'] = False
    return t


def tiebreak_on(tournament: dict) -> bool:
    """Ties go to a tie-breaker (UPG-396)."""
    return bool(tournament.get('tiebreak'))


def needs_winner(tournament: dict, m: dict) -> bool:
    """A level score needs a winner: every knockout match, and every match when ties go to a tie-breaker."""
    return knockout_match(tournament, m) or tiebreak_on(tournament)


def tiebreak_text(m: dict, names: dict) -> str:
    """'Vajra won the shootout 4–3' for a match decided by the tie-breaker, else ''."""
    tb = m.get('tiebreak') or {}
    if not tb or not m.get('winner'):
        return ''
    way = TIEBREAK_WAYS.get(tb.get('decided'), 'tie-breaker')
    score = f" {tb['home']}–{tb['away']}" if tb.get('decided') == 'shootout' and tb.get('home') is not None else ''
    return f"{names.get(m['winner'], '')} won the {way}{score}"


def result_text(m: dict, names: dict, kabaddi: bool = True, rules: dict = None) -> str:
    """Who won a played match, in words for the boards (UPG-456): 'Garuda Sena
    won by 4 points (24–20)', 'Vajra won the shootout 4–3 (20–20 at full
    time)', 'Vajra won by walkover', 'Match tied 18–18'; '' until it is played.
    With the sport's `rules`: its sets, its innings, or its own unit (UPG-567)."""
    if (m or {}).get('status') != 'played':
        return ''
    win, home, away = m.get('winner'), m.get('home_score'), m.get('away_score')
    if m.get('called_off'):
        return "Called off: both teams withdrew"
    if m.get('no_result'):
        return "No result: points shared"
    if m.get('walkover') and win:
        return f"{names.get(win, '')} won by walkover"
    if home is None or away is None:
        return f"{names.get(win, '')} won" if win else ''
    if (m.get('cricket') or {}).get('summary'):
        return m['cricket']['summary']
    if win and (rules or {}).get('kind') == 'sets':
        flip = win != m.get('home')              # the winner's score first
        sets = ', '.join(f"{s['away']}–{s['home']}" if flip else f"{s['home']}–{s['away']}" for s in m.get('sets') or [])
        return f"{names.get(win, '')} won {max(home, away)}–{min(home, away)}{f' ({sets})' if sets else ''}"
    if win and m.get('tiebreak'):
        return f"{tiebreak_text(m, names)} ({home}–{away} at full time)"
    if win and home != away:
        unit = str(rules.get('unit') or 'points').rstrip('s') if rules else 'point' if kabaddi else 'goal'
        diff = abs(home - away)
        return f"{names.get(win, '')} won by {diff} {unit}{'' if diff == 1 else 's'} ({max(home, away)}–{min(home, away)})"
    return f"Match {'tied' if kabaddi else 'drawn'} {home}–{away}"


def preset_points(sport: str) -> dict:
    """The points a sport's league uses by default (UPG-350)."""
    return dict(KABADDI_POINTS if str(sport or '').strip().lower() == 'kabaddi' else DEFAULT_POINTS)


def event_defaults(event: dict) -> dict:
    """The generate form's starting format, sport and points, from the event's own
    details; `key` is the sport's rules (services_sport_rules), '' when no sport was given."""
    details = event.get('details') or {}
    sport = str((details.get('sport_other') if details.get('sport') == 'Other' else '')
                or details.get('sport') or '').strip()
    fmt = {'knockout': 'knockout', 'league': 'league', 'league then knockout': 'league_knockout',
           'groups then knockout': 'groups'}.get(str(details.get('format') or '').strip().lower(), 'knockout')
    t = event.get('tournament') or {}
    now = sport_name(t) or sport
    return {'sport': now, 'key': rules_mod.sport_key(now) if now else '', 'format': t.get('format') or fmt,
            'points': dict(DEFAULT_POINTS, **(t.get('points') or {})) if t.get('points') else preset_points(sport)}


def is_kabaddi(tournament: dict) -> bool:
    return str(tournament.get('sport') or '').strip().lower() == 'kabaddi'


def knockout_match(tournament: dict, m: dict) -> bool:
    """A match someone has to win: every knockout match, a league then
    knockout's playoffs, and the knockout after the groups."""
    fmt = tournament.get('format')
    return fmt == 'knockout' or (fmt == 'league_knockout' and m.get('stage') in KNOCKOUT_STAGES) or (
        fmt == 'groups' and m.get('stage') == 'knockout')


def third_place_match(m: dict) -> bool:
    return m.get('stage') == 'third' or bool(m.get('third_place'))


def league_done(tournament: dict) -> bool:
    league_matches = [m for m in tournament.get('matches') or [] if m.get('stage') not in KNOCKOUT_STAGES]
    return bool(league_matches) and all(m.get('status') in ('played', 'bye') for m in league_matches)


def has_playoffs(tournament: dict) -> bool:
    return any(m.get('stage') in KNOCKOUT_STAGES for m in tournament.get('matches') or [])


def ipl_style(tournament: dict) -> bool:
    """The playoffs are (or will be) IPL style (UPG-479)."""
    t = tournament or {}
    return t.get('playoff_style') == IPL or any(m.get('stage') == 'qualifier1' for m in t.get('matches') or [])


def set_playoff_style(tournament: dict, style: str) -> dict:
    """Choose how the top 4 play off, before the playoffs are made: semi-finals,
    or IPL style (UPG-479). Only this setting changes: no match, result or table."""
    t, _ = _copy(tournament)
    if t.get('format') != 'league_knockout':
        raise TournamentError("Only a league then knockout has playoffs.")
    if t.get('triangular'):
        raise TournamentError("A triangular series plays the final only.")
    if has_playoffs(t):
        raise TournamentError("The playoffs are made. Undo the playoffs first, then change their format.")
    if style == IPL:
        t['playoff_style'] = IPL
    else:
        t.pop('playoff_style', None)
    return t


def make_playoffs(tournament: dict, size: int = 4, third_place: bool = None) -> dict:
    """After the league stage: the top 4 play semi-finals (1 v 4, 2 v 3) and a
    final, and a third-place match if wanted; or the top 2 play the final (UPG-350).
    IPL style (UPG-479): Qualifier 1, Eliminator, Qualifier 2 and the final.
    Top 3 (UPG-480): 1st goes straight to the final; 2nd v 3rd play an
    Eliminator, whose winner meets 1st in the final; its loser is third."""
    t = dict(tournament)
    if t.get('format') != 'league_knockout':
        raise TournamentError("Only a league then knockout has playoffs.")
    if has_playoffs(t):
        raise TournamentError("The playoffs are made already.")
    if not league_done(t):
        raise TournamentError("Finish the league first: every league match needs a result.")
    if size not in (2, 3, 4):
        raise TournamentError("The playoffs take the top 2, 3 or 4.")
    if size == 3 and t.get('pools'):
        raise TournamentError("Top 3 is for one table, without pools.")
    if t.get('pools'):                        # 1st A v 2nd B, 1st B v 2nd A (UPG-384)
        a, b = standings(t, 'A'), standings(t, 'B')
        need = size // 2
        if len(a) < need or len(b) < need:
            raise TournamentError(f"Each pool needs at least {need} teams.")
        if size == 4 and t.get('playoff_style') == IPL:   # 1st A v 1st B, 2nd A v 2nd B (UPG-479)
            seeds = [a[0]['id'], b[0]['id'], a[1]['id'], b[1]['id']]
        else:
            seeds = [a[0]['id'], b[1]['id'], b[0]['id'], a[1]['id']] if size == 4 else [a[0]['id'], b[0]['id']]
    else:
        table = standings(t)
        if len(table) < size:
            raise TournamentError(f"The top {size} need at least {size} teams.")
        seeds = [row['id'] for row in table[:size]]
    third_place = t.get('third_place') if third_place is None else third_place
    matches = [dict(m) for m in t.get('matches') or []]
    counter = max(int(str(m['id']).lstrip('m') or 0) for m in matches)
    rnd = max(int(m.get('round') or 0) for m in matches) + 1

    def new(stage, rnd_, home=None, away=None):
        nonlocal counter
        counter += 1
        m = dict(_match(f"m{counter}", rnd_, home, away), stage=stage)
        matches.append(m)
        return m

    if size == 4 and t.get('playoff_style') == IPL:
        q1 = new('qualifier1', rnd, seeds[0], seeds[1])
        elim = new('eliminator', rnd, seeds[2], seeds[3])
        q2 = new('qualifier2', rnd + 1)
        final = new('final', rnd + 2)
        q1.update(next=final['id'], next_side='home', loser_next=q2['id'], loser_side='home')
        elim.update(next=q2['id'], next_side='away')
        q2.update(next=final['id'], next_side='away')
    elif size == 4 and t.get('pools'):
        semi1 = new('semi', rnd, seeds[0], seeds[1])
        semi2 = new('semi', rnd, seeds[2], seeds[3])
    elif size == 4:
        semi1 = new('semi', rnd, seeds[0], seeds[3])
        semi2 = new('semi', rnd, seeds[1], seeds[2])
    if size == 4 and t.get('playoff_style') != IPL:
        final = new('final', rnd + 1)
        semi1.update(next=final['id'], next_side='home')
        semi2.update(next=final['id'], next_side='away')
        if third_place:
            third = new('third', rnd + 1)
            semi1.update(loser_next=third['id'], loser_side='home')
            semi2.update(loser_next=third['id'], loser_side='away')
    elif size == 3:                            # 2nd v 3rd, the winner meets 1st (UPG-480)
        elim = new('eliminator', rnd, seeds[1], seeds[2])
        final = new('final', rnd + 1, seeds[0])
        elim.update(next=final['id'], next_side='away')
    elif size == 2:
        new('final', rnd, seeds[0], seeds[1])
    _settle_withdrawn(t, matches)              # a team that pulled out after the league doesn't play (UPG-725)
    t['matches'] = matches
    t['playoffs'] = {'size': size, 'seeds': seeds}
    return t


def stage_name(m: dict) -> str:
    if m.get('stage') in STAGE_NAMES:
        return STAGE_NAMES[m['stage']]
    if m.get('label'):
        return m['label']
    if m.get('cross'):
        return 'Inter-pool'
    if m.get('pool'):
        return f"Pool {m['pool']} · {'Leg ' + str(m['leg']) + ' · ' if m.get('leg') else ''}Round {m.get('round')}"
    return f"{'League round' if m.get('stage') == 'league' else 'Round'} {m.get('round')}"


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
        _find(matches, m['loser_next'])[m['loser_side']] = loser


def _loser(m):
    if m.get('status') != 'played' or not m.get('winner'):
        return None
    return m['away'] if m['winner'] == m['home'] else m['home']


def record_result(tournament: dict, match_id: str, home_score: int, away_score: int, winner: str = '',
                  tiebreak: dict = None, sets: list = None, live: bool = False) -> dict:
    """Enter or correct a result. A knockout needs a winner (the higher score,
    or the one chosen after a tie) and moves it on; a correction is refused
    once the next match has been played. When ties go to a tie-breaker (PKL
    Season 12, UPG-396) a league match level at full time needs its winner too;
    `tiebreak` is how it was decided ({'decided', 'home', 'away'}: a shootout's score).

    A sets sport takes its `sets` ([{'home', 'away'}, …] or [(home, away), …])
    and works out the score in sets and the winner; a set the rules don't allow
    is refused (UPG-589). A sport without draws (basketball) can't end level in a
    league either. `live` saves the score of a match still being played: no
    winner, not in the table yet."""
    t = dict(tournament)
    rules = rules_of(t)
    matches = [dict(m) for m in t.get('matches') or []]
    m = _find(matches, match_id)
    if not m.get('home') or not m.get('away'):
        raise TournamentError("Both teams must be known before a result is entered.")
    if m.get('stage') == 'league' and has_playoffs(t):
        raise TournamentError("The playoffs were seeded from the league table, so its results can't change now.")
    if rules['kind'] == 'sets':
        if sets is None:
            raise TournamentError("Enter the score of each set.")
        sets = [dict(s) if isinstance(s, dict) else {'home': int(s[0]), 'away': int(s[1])} for s in sets]
        try:
            state = rules_mod.live_state(rules, sets)
            live = live and not state['over']                  # a side has won its sets: the match is over
            if not live:
                rules_mod.match_from_sets(rules, sets)         # refused unless it is a finished match
        except RulesError as exc:
            raise TournamentError(str(exc)) from exc
        home_score, away_score = state['home_sets'], state['away_sets']
        m['sets'] = sets
    if home_score < 0 or away_score < 0:
        raise TournamentError("Scores can't be negative.")
    if live:
        _reopen(t, matches, m)
        # The taps so far (`log`) go too: the scorer counts on from this score (UPG-687)
        for key in ('walkover', 'no_result', 'called_off', 'tiebreak', 'postponed', 'played_at', 'log'):
            m.pop(key, None)
        m.update(home_score=home_score, away_score=away_score, status='live', winner=None)
        t['matches'] = matches
        return t
    if home_score == away_score and not needs_winner(t, m) and not rules.get('draws', True):
        raise TournamentError(f"A {rules['name'].lower()} match can't end level: enter the score after extra time.")
    m.update(home_score=home_score, away_score=away_score, status='played', played_at=_stamp())
    m.pop('walkover', None)
    m.pop('no_result', None)
    m.pop('postponed', None)                   # played after all (UPG-394)
    m.pop('tiebreak', None)
    if home_score == away_score and needs_winner(t, m):
        if winner not in (m['home'], m['away']):
            raise TournamentError("It's a tie: choose who won the tie-breaker." if tiebreak_on(t)
                                  else "It's a tie: choose who goes through.")
        tb = dict(tiebreak or {})
        way = tb.get('decided') if tb.get('decided') in TIEBREAK_WAYS else 'tiebreak'
        if way == 'shootout':
            _check_shootout(t, m, tb.get('home'), tb.get('away'), winner)
        m['tiebreak'] = {'decided': way, 'home': tb.get('home'), 'away': tb.get('away')}
        win = winner                           # decided on penalties, a tie-break, …; the tie-breaker's winner
    else:                                      # takes the win in a league too (UPG-396)
        win = m['home'] if home_score > away_score else m['away'] if away_score > home_score else None
    if knockout_match(t, m):
        _check_next(matches, m, win)
        m['winner'] = win
        m.pop('called_off', None)
        _advance(matches, m)
        _settle_withdrawn(t, matches)
    else:
        m['winner'] = win
        m.pop('called_off', None)
    t['matches'] = matches
    return t


def _check_shootout(t, m, home, away, winner):
    """A shootout's score, when it is given, is one the chosen winner won (UPG-703)."""
    if home is None and away is None:
        return
    if home is None or away is None:
        raise TournamentError("Enter both teams' shootout scores, or leave both empty.")
    if home == away:
        raise TournamentError("A level shootout has no winner: correct its score, or choose golden raid or coin toss.")
    won = m['home'] if home > away else m['away']
    if won != winner:
        named = names(t)
        raise TournamentError(f"The shootout score says {named.get(won, won)} won it, but {named.get(winner, winner)} "
                              "is chosen as the winner. Correct the score or the winner.")


def _check_next(matches, m, win):
    """A knockout result that changes who goes through is refused once the
    match they went on to is played or being played: clear that one first."""
    for key in ('next', 'loser_next'):
        if m.get(key):
            nxt = _find(matches, m[key])
            sent = m.get('winner') or m.get('called_off')      # a match called off sent nobody on (UPG-706)
            if nxt.get('status') in ('played', 'live') and sent and m.get('winner') != win:
                raise TournamentError(f"{stage_name(nxt)} (match {nxt['id'].upper()}) "
                                      f"{'is already played' if nxt['status'] == 'played' else 'has started'} with the "
                                      "team that went through. Clear that result first, then correct this one.")


def _take_back(matches, m):
    """A knockout match loses its result: the team it sent on (and the loser
    sent to the third-place match) leaves the next match. Refused once that
    match has a result or is being played."""
    for key, side in (('next', 'next_side'), ('loser_next', 'loser_side')):
        if m.get(key):
            nxt = _find(matches, m[key])
            if nxt.get('status') in ('played', 'live'):
                raise TournamentError(f"{stage_name(nxt)} (match {nxt['id'].upper()}) "
                                      f"{'is already played' if nxt['status'] == 'played' else 'has started'}. "
                                      "Clear that result first.")
    for key, side in (('next', 'next_side'), ('loser_next', 'loser_side')):
        if m.get(key):
            _find(matches, m[key])[m[side]] = None


def _reopen(t, matches, m):
    """A finished knockout match goes back to live."""
    if knockout_match(t, m) and m.get('winner'):
        _take_back(matches, m)


def _drop_score(m):
    for key in ('walkover', 'no_result', 'called_off', 'tiebreak', 'sets', 'log', 'cricket'):
        m.pop(key, None)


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


# ── Fixing mistakes (UPG-355 to UPG-358) ───────────────────────────────────
def _copy(tournament):
    t = dict(tournament)
    t['matches'] = [dict(m) for m in t.get('matches') or []]
    t['teams'] = [dict(x) for x in t.get('teams') or []]
    return t, t['matches']


def clear_result(tournament: dict, match_id: str) -> dict:
    """Take a match's result back: it is to be played again, and in a knockout
    the team it sent on (and the loser sent to the third-place match) is taken
    back out. Refused while that next match has a result (UPG-355)."""
    t, matches = _copy(tournament)
    m = _find(matches, match_id)
    if m.get('status') == 'bye':
        raise TournamentError("A bye has no result to clear.")
    if m.get('status') not in ('played', 'live'):
        raise TournamentError("This match has no result yet.")
    if m.get('stage') == 'league' and has_playoffs(t):
        raise TournamentError("The playoffs were made from the league table. Undo the playoffs first.")
    if m.get('stage') == 'group' and any(knockout_match(t, x) and _begun(t, x) for x in matches):
        raise TournamentError("The knockout was drawn from the group tables and has started. Clear its results first.")
    _take_back(matches, m)
    m.update(home_score=None, away_score=None, winner=None, status='scheduled')
    _drop_score(m)
    if {m.get('home'), m.get('away')} <= withdrawn(t):       # nobody is left to play it (UPG-706)
        _settle_withdrawn(t, matches)
    t['matches'] = matches
    return t


def walkover(tournament: dict, match_id: str, winner: str) -> dict:
    """A team didn't turn up or gave the match away: the other wins with no
    score. In a league it counts as a win and a loss (no close-loss point)."""
    t, matches = _copy(tournament)
    m = _find(matches, match_id)
    if not m.get('home') or not m.get('away'):
        raise TournamentError("Both teams must be known before a walkover is given.")
    if m.get('status') == 'bye':
        raise TournamentError("A bye isn't played.")
    if winner not in (m['home'], m['away']):
        raise TournamentError("Choose the team that gets the walkover.")
    if m.get('stage') == 'league' and has_playoffs(t):
        raise TournamentError("The playoffs were made from the league table. Undo the playoffs first.")
    _check_next(matches, m, winner)
    _drop_score(m)
    m.update(home_score=None, away_score=None, status='played', winner=winner, walkover=True, played_at=_stamp())
    m.pop('postponed', None)
    _advance(matches, m)
    _settle_withdrawn(t, matches)
    t['matches'] = matches
    return t


def withdrawn(tournament: dict) -> set:
    return {x['id'] for x in tournament.get('teams') or [] if x.get('withdrawn')}


def _settle_withdrawn(t, matches):
    """Every match still to play against a withdrawn team is a walkover to
    the other team (a knockout's next round included, as teams reach it). With
    both teams withdrawn the match is called off (UPG-706): over, won by nobody
    and in no table; in a knockout the team waiting for its winner goes on."""
    out = withdrawn(t)
    changed = True
    while out and changed:
        changed = False
        for m in matches:
            if m.get('status') != 'scheduled':
                continue
            if m.get('stage') == 'league' and has_playoffs(dict(t, matches=matches)):
                continue
            gone = [side for side in ('home', 'away') if (m[side] in out if m.get(side) else _nobody_left(matches, m, side))]
            here = [side for side in ('home', 'away') if m.get(side) and side not in gone]
            if not gone or len(gone) + len(here) < 2:         # both play, or a team is still to come
                continue
            m.update(home_score=None, away_score=None, status='played', winner=m[here[0]] if here else None, walkover=True)
            if not here:
                m['called_off'] = True
            _advance(matches, m)
            changed = True


def _begun(t, m) -> bool:
    """A knockout match with a score or a result of its own. A walkover given
    because a team withdrew is neither: nobody played, and a draw made again
    gives it again (UPG-725)."""
    if m.get('status') != 'played':
        return m.get('status') == 'live'
    return not (m.get('walkover') and (m.get('called_off') or _loser(m) in withdrawn(t)))


def through_by_withdrawal(tournament: dict) -> str:
    """What to say after the knockout or the playoffs are drawn: which team in
    them has withdrawn, so its opponent goes through without playing (UPG-725)."""
    by_name = names(tournament)
    return ' '.join(f"{by_name.get(_loser(m), _loser(m))} withdrew, so {by_name.get(m['winner'], m['winner'])} "
                    f"get a walkover in {match_no(m)}." for m in tournament.get('matches') or []
                    if knockout_match(tournament, m) and m.get('walkover') and _loser(m) in withdrawn(tournament))


def _nobody_left(matches, m, side):
    """No team comes to this side of a knockout match: the match that sends one is over and sent nobody."""
    return any((x.get('next') == m['id'] and x.get('next_side') == side and not x.get('winner'))
               or (x.get('loser_next') == m['id'] and x.get('loser_side') == side and not _loser(x))
               for x in matches if x.get('status') == 'played')


def withdraw(tournament: dict, team_id: str) -> dict:
    """The team pulls out: its matches still to play become walkovers to its
    opponents; results it already has stay (UPG-356)."""
    t, matches = _copy(tournament)
    team = next((x for x in t['teams'] if x['id'] == team_id), None)
    if team is None:
        raise TournamentError("That team isn't in the fixtures.")
    if team.get('withdrawn'):
        raise TournamentError("That team has withdrawn already.")
    team['withdrawn'] = True
    _settle_withdrawn(t, matches)
    t['matches'] = matches
    return t


def reinstate(tournament: dict, team_id: str) -> dict:
    """Bring a withdrawn team back. Walkovers already given stay; clear any of
    them to have that match played."""
    t, _ = _copy(tournament)
    team = next((x for x in t['teams'] if x['id'] == team_id), None)
    if team is None or not team.get('withdrawn'):
        raise TournamentError("That team hasn't withdrawn.")
    team.pop('withdrawn', None)
    return t


def rename_team(tournament: dict, team_id: str, name: str) -> dict:
    t, _ = _copy(tournament)
    name = ' '.join(str(name or '').split())[:120]
    if not name:
        raise TournamentError("Give the team a name.")
    team = next((x for x in t['teams'] if x['id'] == team_id), None)
    if team is None:
        raise TournamentError("That team isn't in the fixtures.")
    team['name'] = name
    return t


def replace_team(tournament: dict, old_id: str, new_team: dict) -> dict:
    """Another registration takes a team's place everywhere in the fixtures,
    its results included (registered under the wrong team, a late swap) (UPG-357)."""
    t, matches = _copy(tournament)
    if not any(x['id'] == old_id for x in t['teams']):
        raise TournamentError("That team isn't in the fixtures.")
    if not new_team or any(x['id'] == new_team['id'] for x in t['teams']):
        raise TournamentError("Choose a confirmed team that isn't in the fixtures yet.")
    keep = lambda old: {k: old[k] for k in ('pool', 'seed') if k in old}   # noqa: E731  its place in its pool
    t['teams'] = [dict(new_team, **keep(x)) if x['id'] == old_id else x for x in t['teams']]
    for m in matches:
        for key in ('home', 'away', 'winner'):
            if m.get(key) == old_id:
                m[key] = new_team['id']
    if t.get('playoffs'):
        t['playoffs'] = dict(t['playoffs'], seeds=[new_team['id'] if x == old_id else x
                                                   for x in t['playoffs'].get('seeds') or []])
    if t.get('groups'):
        t['groups'] = {g: [new_team['id'] if x == old_id else x for x in ids] for g, ids in t['groups'].items()}
    if old_id in (t.get('rosters') or {}):     # its player list isn't the new team's
        t['rosters'] = {k: v for k, v in t['rosters'].items() if k != old_id}
    return t


def add_team(tournament: dict, new_team: dict) -> dict:
    """A late team joins a league (before any playoffs): it gets a match
    against every other team, in new rounds after the last one (UPG-357)."""
    t, matches = _copy(tournament)
    if t.get('format') not in ('league', 'league_knockout'):
        what = "The groups are" if t.get('format') == 'groups' else "A knockout's draw is"
        raise TournamentError(f"{what} fixed. Replace a team, or make the fixtures again.")
    if has_playoffs(t):
        raise TournamentError("The playoffs are made. Undo the playoffs first.")
    if t.get('pools') or t.get('legs') == 2:
        raise TournamentError("With pools or home-and-away matches, a late team needs the fixtures made again "
                              "(or Replace a team that pulled out).")
    if not new_team or any(x['id'] == new_team['id'] for x in t['teams']):
        raise TournamentError("Choose a confirmed team that isn't in the fixtures yet.")
    counter = max([int(str(m['id']).lstrip('m') or 0) for m in matches] or [0])
    rnd = max([int(m.get('round') or 0) for m in matches] or [0])
    for other in t['teams']:
        counter += 1
        rnd += 1
        m = _match(f"m{counter}", rnd, other['id'], new_team['id'])
        if t.get('format') == 'league_knockout':
            m['stage'] = 'league'
        matches.append(m)
    t['teams'].append(dict(new_team))
    _settle_withdrawn(t, matches)
    t['matches'] = matches
    return t


def play_league_again(tournament: dict) -> dict:
    """Every pair plays once more, home and away swapped, in new rounds after
    the last (UPG-481): the women's 3 teams level after one round play
    M-04 to M-06. The matches already played, their results and their raid
    records stay as they are; the table counts both rounds."""
    t, matches = _copy(tournament)
    if t.get('format') not in ('league', 'league_knockout'):
        raise TournamentError("Only a league can be played again.")
    if has_playoffs(t):
        raise TournamentError("The playoffs are made. Undo the playoffs first, then play the league again.")
    if t.get('pools'):
        raise TournamentError("With pools, each pool's matches are set when the fixtures are made.")
    if t.get('legs') == 2:
        raise TournamentError("Every pair already plays twice.")
    league_matches = [m for m in matches if m.get('stage') not in KNOCKOUT_STAGES and m.get('status') != 'bye']
    if not league_matches:
        raise TournamentError("There are no league matches to play again.")
    counter = max(int(str(m['id']).lstrip('m') or 0) for m in matches)
    last = max(int(m.get('round') or 0) for m in matches)
    for m in league_matches:
        counter += 1
        again = dict(_match(f"m{counter}", int(m.get('round') or 0) + last, m['away'], m['home']), leg=2)
        if m.get('stage'):
            again['stage'] = m['stage']
        matches.append(again)
    t['legs'] = 2
    _settle_withdrawn(t, matches)
    t['matches'] = matches
    return t


def set_match_teams(tournament: dict, match_id: str, home: str, away: str) -> dict:
    """Change who plays in a match not yet played: a seeding decided by a
    toss, a team put in the wrong slot (UPG-357)."""
    t, matches = _copy(tournament)
    m = _find(matches, match_id)
    if m.get('status') in ('played', 'bye', 'live'):
        raise TournamentError("Clear this match's result first.")
    ids = {x['id'] for x in t['teams']}
    home, away = (home or None), (away or None)
    if (home and home not in ids) or (away and away not in ids):
        raise TournamentError("Choose teams from the fixtures.")
    if home and home == away:
        raise TournamentError("A team can't play itself.")
    for other in matches:                     # one match a round: swapping two matches goes through TBD
        same = other.get('stage') == m.get('stage') or {other.get('stage'), m.get('stage')} <= set(IPL_FIRST)
        if other is not m and other.get('round') == m.get('round') and same:
            clash = {home, away} & {other.get('home'), other.get('away')} - {None}
            if clash:
                raise TournamentError(
                    f"{names(t).get(clash.pop(), 'That team')} already plays in match {other['id'].upper()} "
                    "in this round. Set that side to TBD there first.")
    m.update(home=home, away=away)
    if t.get('playoffs'):                     # the seeds are whoever starts the playoffs now
        size = t['playoffs'].get('size')
        if size == 3:                         # 1st (the final's home side), then the Eliminator's two
            fin = next((mm for mm in matches if mm.get('stage') == 'final'), {})
            el = next((mm for mm in matches if mm.get('stage') == 'eliminator'), {})
            t['playoffs'] = dict(t['playoffs'], seeds=[x for x in (fin.get('home'), el.get('home'), el.get('away')) if x])
        else:
            first = (IPL_FIRST if ipl_style(t) else ('semi',)) if size == 4 else ('final',)
            t['playoffs'] = dict(t['playoffs'], seeds=[x for mm in matches if mm.get('stage') in first
                                                       for x in (mm.get('home'), mm.get('away')) if x])
    _settle_withdrawn(t, matches)
    t['matches'] = matches
    return t


def set_points(tournament: dict, points: dict, tiebreak: bool = None) -> dict:
    """Change the league's points rule; the table is worked out again from the
    results (UPG-358). Refused once the playoffs were seeded from it. `tiebreak`
    turns the tie-breaker on or off (UPG-396); None leaves it as it is."""
    t, _ = _copy(tournament)
    if t.get('format') not in ('league', 'league_knockout', 'groups'):
        raise TournamentError("Only a league has a points rule.")
    if knockout_started(t):
        raise TournamentError("The knockout was drawn from the group tables, so their points can't change now.")
    if has_playoffs(t):
        raise TournamentError("The playoffs were made from the table. Undo the playoffs first.")
    t['points'] = dict(DEFAULT_POINTS, **{k: max(0, int(v)) for k, v in (points or {}).items() if k in DEFAULT_POINTS})
    if tiebreak is not None:
        if tiebreak:
            t['tiebreak'] = True
        else:
            t.pop('tiebreak', None)
    return t


def playoffs_being_played(tournament: dict, playing=()) -> list:
    """The playoff matches with a score now: live in the fixtures, or among
    `playing`, the ids on kabaddi's own scorer (UPG-705)."""
    return [m for m in tournament.get('matches') or [] if m.get('stage') in KNOCKOUT_STAGES
            and (m.get('status') == 'live' or m.get('id') in playing)]


def playoff_results(tournament: dict) -> bool:
    """A playoff match has a result of its own, so the playoffs stay (UPG-358, UPG-725)."""
    return any(m.get('stage') in KNOCKOUT_STAGES and m.get('status') == 'played' and _begun(tournament, m)
               for m in tournament.get('matches') or [])


def undo_playoffs(tournament: dict, playing=()) -> dict:
    """Take the playoffs away (none of them played yet), so the league can be
    corrected and the playoffs made again (UPG-358). `playing`: see
    playoffs_being_played."""
    t, matches = _copy(tournament)
    if not has_playoffs(t):
        raise TournamentError("There are no playoffs to undo.")
    if playoff_results(t):
        raise TournamentError("A playoff match has a result. Clear the playoff results first (the final first).")
    on = playoffs_being_played(t, playing)
    if on:
        raise TournamentError(f"{match_no(on[0])} is being played, so the playoffs stay: its score would be lost.")
    t['matches'] = [m for m in matches if m.get('stage') not in KNOCKOUT_STAGES]
    t.pop('playoffs', None)
    return t


def playoff_ids(tournament: dict) -> list:
    return [m['id'] for m in tournament.get('matches') or [] if m.get('stage') in KNOCKOUT_STAGES]


def _stamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


# ── Postponed matches, what's next, the bracket (UPG-392 to UPG-394) ────────
def postpone(tournament: dict, match_id: str, on: bool = True) -> dict:
    """Mark a match postponed (it keeps its place and plays later) or back on.
    A result, live or typed, takes the mark off by itself (UPG-394)."""
    t, matches = _copy(tournament)
    m = _find(matches, match_id)
    if on and m.get('status') == 'live':
        raise TournamentError("This match is being played. Clear its score first.")
    if on and m.get('status') in ('played', 'bye'):
        raise TournamentError("This match has a result, so it can't be postponed.")
    if on:
        m['postponed'] = True
    else:
        m.pop('postponed', None)
    return t


def up_next(tournament: dict, live=()) -> 'dict | None':
    """The first match in order that can be played now: both teams known, no
    result, not being played, not postponed (UPG-392)."""
    for m in tournament.get('matches') or []:
        if (m.get('home') and m.get('away') and m.get('status') not in ('played', 'bye', 'live')
                and m['id'] not in live and not m.get('postponed')):
            return m
    return None


def last_result(tournament: dict) -> 'dict | None':
    """The match most recently given a result (UPG-392)."""
    played = [(m.get('played_at') or '', i, m) for i, m in enumerate(tournament.get('matches') or [])
              if m.get('status') == 'played' and not m.get('called_off')]
    return max(played, key=lambda x: (x[0], x[1]))[2] if played else None


def _slot(m: dict = None, home_label: str = '', away_label: str = '', title: str = '', **extra) -> dict:
    m = m or {}
    return {'id': m.get('id'), 'no': match_no(m) if m.get('id') else '', 'title': title or (stage_name(m) if m else ''),
            'home': m.get('home'), 'away': m.get('away'), 'home_label': home_label, 'away_label': away_label,
            'home_score': m.get('home_score'), 'away_score': m.get('away_score'), 'winner': m.get('winner'),
            'status': m.get('status') or '', 'walkover': bool(m.get('walkover')),
            'postponed': bool(m.get('postponed')), 'tiebreak': m.get('tiebreak'), 'projected': False, **extra}


ROUND_TITLES = {1: 'Final', 2: 'Semi-finals', 3: 'Quarter-finals'}


def bracket(tournament: dict) -> dict:
    """The road to the title, for the map on the SPOC's page, the fixtures page
    and the big screen (UPG-393): {'columns': [{'title', 'slots'}], 'champion',
    'projected'}. In a league then knockout, before the playoffs are made the
    semi-finals show who would play if the league ended now (1st A v 2nd B,
    1st B v 2nd A with pools; 1 v 4, 2 v 3 without), with the teams named
    only once the league is over (UPG-467). {} for a plain league."""
    t = tournament or {}
    matches = t.get('matches') or []
    fmt = t.get('format')
    if fmt == 'groups':                       # the knockout drawn from the groups, once it is
        matches = [m for m in matches if knockout_match(t, m)]
    if not matches or fmt not in ('knockout', 'league_knockout', 'groups'):
        return {}
    if fmt in ('knockout', 'groups'):
        rounds = {}
        for m in matches:
            rounds.setdefault(int(m.get('round') or 0), []).append(m)
        cols = []
        for i, rnd in enumerate(sorted(rounds)):
            left = len(rounds) - i
            cols.append({'title': ROUND_TITLES.get(left, f'Round {rnd}'),
                         'slots': [_slot(m) for m in rounds[rnd]]})
        return {'columns': cols, 'champion': champion(t), 'projected': False}
    pools = bool(t.get('pools'))
    ko = [m for m in matches if m.get('stage') in KNOCKOUT_STAGES]
    ipl_labels = ((('1st Pool A', '1st Pool B'), ('2nd Pool A', '2nd Pool B')) if pools
                  else (('1st', '2nd'), ('3rd', '4th')))
    if ko and any(m.get('stage') == 'qualifier1' for m in ko):     # IPL style (UPG-479)
        by = {m['stage']: m for m in ko}
        cols = _ipl_columns(lambda stage, h, a_, title: _slot(by.get(stage), h, a_, title=title), ipl_labels)
        return {'columns': cols, 'champion': champion(t), 'projected': False, 'ipl': True}
    if ko and (t.get('playoffs') or {}).get('size') == 3:          # Top 3 (UPG-480)
        by = {m['stage']: m for m in ko}
        cols = [{'title': 'Eliminator', 'slots': [_slot(by.get('eliminator'), '2nd', '3rd', title='Eliminator')]},
                {'title': 'Final', 'slots': [_slot(by.get('final'), '1st', 'Winner Eliminator', title='Final')]}]
        return {'columns': cols, 'champion': champion(t), 'projected': False}
    if ko:
        semis = [m for m in ko if m['stage'] == 'semi']
        finals = [m for m in ko if m['stage'] == 'final']
        third = [m for m in ko if m['stage'] == 'third']
        labels = ((('1st Pool A', '2nd Pool B'), ('1st Pool B', '2nd Pool A')) if pools
                  else (('1st', '4th'), ('2nd', '3rd')))
        cols = []
        if semis:
            cols.append({'title': 'Semi-finals', 'slots': [_slot(m, *labels[i], title=f'Semi-final {i + 1}')
                                                           for i, m in enumerate(semis[:2])]})
        final_labels = ('Winner SF1', 'Winner SF2') if semis else (('1st Pool A', '1st Pool B') if pools else ('1st', '2nd'))
        cols.append({'title': 'Final', 'slots': [_slot(m, *final_labels, title='Final') for m in finals]
                     + [_slot(m, 'Loser SF1', 'Loser SF2', title='Third place') for m in third]})
        return {'columns': cols, 'champion': champion(t), 'projected': False}
    # Not made yet: today's table positions (a pool none of whose teams has
    # played names nobody), settled once the league is over
    def ranked(rows):
        return rows if any(r['played'] for r in rows) else [{'id': None}] * len(rows)
    if pools:
        a, b = ranked(standings(t, 'A')), ranked(standings(t, 'B'))
        size = 4 if len(a) >= 2 and len(b) >= 2 else 2
        pick = {'1st Pool A': a[:1], '2nd Pool A': a[1:2], '1st Pool B': b[:1], '2nd Pool B': b[1:2]}
        pairs = ((('1st Pool A', '2nd Pool B'), ('1st Pool B', '2nd Pool A')) if size == 4
                 else (('1st Pool A', '1st Pool B'),))
    else:
        table = ranked(standings(t))
        size = 4 if len(table) >= 4 else 2
        pick = {label: table[i:i + 1] for i, label in enumerate(('1st', '2nd', '3rd', '4th'))}
        pairs = (('1st', '4th'), ('2nd', '3rd')) if size == 4 else (('1st', '2nd'),)

    settled = league_done(t)

    def team(label):
        # Only once every league match is over (UPG-467): a team shown early
        # in a semi-final it may not reach caused confusion; until then the
        # slots say "1st Pool A", "2nd Pool B"
        rows = (pick.get(label) or []) if settled else []
        return rows[0]['id'] if rows else None

    def projected(h, a_, title):
        return dict(_slot(None, h, a_, title=title), home=team(h), away=team(a_), projected=True)

    if size == 4 and t.get('playoff_style') == IPL:
        cols = _ipl_columns(lambda stage, h, a_, title: (
            projected(h, a_, title) if stage in IPL_FIRST
            else dict(_slot(None, h, a_, title=title), projected=True)), ipl_labels)
        return {'columns': cols, 'champion': None, 'projected': True, 'settled': settled, 'ipl': True}
    if size == 4:
        cols = [{'title': 'Semi-finals', 'slots': [projected(*pairs[0], 'Semi-final 1'), projected(*pairs[1], 'Semi-final 2')]},
                {'title': 'Final', 'slots': [dict(_slot(None, 'Winner SF1', 'Winner SF2', title='Final'), projected=True)]}]
    else:
        cols = [{'title': 'Final', 'slots': [projected(*pairs[0], 'Final')]}]
    return {'columns': cols, 'champion': None, 'projected': True, 'settled': settled}


def _ipl_columns(slot, labels) -> list:
    """Qualifier 1 and the Eliminator → Qualifier 2 → Final (UPG-479)."""
    return [{'title': 'Qualifier 1 & Eliminator',
             'slots': [slot('qualifier1', *labels[0], 'Qualifier 1'), slot('eliminator', *labels[1], 'Eliminator')]},
            {'title': 'Qualifier 2', 'slots': [slot('qualifier2', 'Loser Q1', 'Winner Eliminator', 'Qualifier 2')]},
            {'title': 'Final', 'slots': [slot('final', 'Winner Q1', 'Winner Q2', 'Final')]}]


def update_schedule(tournament: dict, match_id: str, date: str, time: str, venue: str) -> dict:
    t = dict(tournament)
    matches = [dict(m) for m in t.get('matches') or []]
    m = _find(matches, match_id)
    m.update(date=date.strip()[:20], time=time.strip()[:10], venue=venue.strip()[:200])
    t['matches'] = matches
    return t


def auto_schedule(tournament: dict, date: str, start: str, minutes: int, courts: list,
                  playing=()) -> dict:
    """Times and courts for every match not yet started: matches fill the
    courts slot by slot, in round order, a team never plays twice in one slot,
    and a knockout match comes after the matches that feed it. A slot past
    midnight moves to the next day. `playing`: matches on now (kabaddi's live
    matches are kept apart from the fixtures), which stay as they are."""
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

    def is_final(m):
        return knockout_match(t, m) and not m.get('next') and not third_place_match(m)

    todo = [m for m in matches if m.get('status') in ('scheduled', None) and m['id'] not in playing]
    todo.sort(key=lambda m: (knockout_match(t, m), m['round'], is_final(m), _num(m['id'])))
    feeders = {}
    for m in matches:
        for key in ('next', 'loser_next'):
            if m.get(key) and m.get('status') != 'bye':
                feeders.setdefault(m[key], []).append(m['id'])
    finals = [m['id'] for m in matches if is_final(m)]
    thirds = [m['id'] for m in matches if third_place_match(m)]
    if finals and thirds:             # the third-place match is played before the final
        feeders.setdefault(finals[0], []).append(thirds[0])
    slot_of = {m['id']: -1 for m in matches if m not in todo}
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
            m.pop('postponed', None)          # it has a new time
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


def when(m: dict) -> str:
    """A match's date and time as people read it (UPG-443): "Sat 28 Nov · 4:30 PM";
    whatever was typed if it isn't a date; '' when there's neither."""
    date, time = str(m.get('date') or '').strip(), str(m.get('time') or '').strip()
    try:
        d = datetime.date.fromisoformat(date)
        date = f"{d:%a} {d.day} {d:%b}"
    except ValueError:
        pass
    try:
        hh, mm = (int(x) for x in time.split(':')[:2])
        time = f"{(hh % 12) or 12}:{mm:02d} {'AM' if hh < 12 else 'PM'}"
    except ValueError:
        pass
    return ' · '.join(x for x in (date, time) if x)


def update_schedules(tournament: dict, rows: dict) -> dict:
    """Every match's date, time and venue at once (UPG-443): rows is match id →
    (date, time, venue). Matches not in rows stay as they are. A wrong date
    changes nothing and says which match."""
    t = dict(tournament)
    matches = [dict(m) for m in t.get('matches') or []]
    for m in matches:
        if m['id'] not in rows:
            continue
        date, time, venue = (str(x or '') for x in rows[m['id']])
        try:
            date = _clean_date(date)
        except ValueError as exc:
            raise TournamentError(f"{match_no(m)}: {exc}.")
        m.update(date=date[:20], time=time.strip()[:10], venue=venue.strip()[:200])
    t['matches'] = matches
    return t


SCHEDULE_COLUMNS = ('Match', 'Stage', 'Team 1', 'Team 2', 'Date', 'Time', 'Venue')


def schedule_rows(tournament: dict) -> list:
    """The fixture list as rows for the schedule file (UPG-385)."""
    n = names(tournament)
    return [[match_no(m), stage_name(m), n.get(m.get('home'), 'TBD'), n.get(m.get('away'), 'TBD'),
             m.get('date') or '', m.get('time') or '', m.get('venue') or ''] for m in tournament.get('matches') or []]


def _clean_date(value: str) -> str:
    """2026-11-28, 28-11-2026, 28/11/2026 or 28.11.2026 → 2026-11-28; '' stays ''."""
    value = str(value or '').strip()
    if not value:
        return ''
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%d.%m.%Y', '%d-%m-%y', '%d/%m/%y', '%Y/%m/%d'):
        try:
            return datetime.datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"date \"{value}\" isn't a date like 28-11-2026")


def _clean_time(value: str) -> str:
    """15:30, 15:30:00, 3:30 PM or 3 PM → 15:30; '' stays ''."""
    value = ' '.join(str(value or '').upper().replace('.', ':').split())
    if not value:
        return ''
    for fmt in ('%H:%M', '%H:%M:%S', '%I:%M %p', '%I:%M%p', '%I %p', '%I%p'):
        try:
            return datetime.datetime.strptime(value, fmt).strftime('%H:%M')
        except ValueError:
            continue
    raise ValueError(f"time \"{value}\" isn't a time like 15:30 or 3:30 PM")


# Other headings people use for the same columns, as on a printed fixture sheet (UPG-391)
COLUMN_NAMES = {
    'match': ('match', 'match no', 'match no.', 'match number', 'm.no', 'm no', 'no', 'no.', '#', 'sl no', 'sl. no.'),
    'team 1': ('team 1', 'team1', 'team a', 'home', 'home team'),
    'team 2': ('team 2', 'team2', 'team b', 'away', 'away team'),
    'date': ('date', 'day'),
    'time': ('time', 'start time', 'start'),
    'venue': ('venue', 'court', 'ground', 'place'),
}


def _column(head) -> str:
    head = ' '.join(str(head or '').strip().lower().split())
    return next((key for key, names_ in COLUMN_NAMES.items() if head in names_), head)


def _match_key(value: str) -> str:
    """'M-01', 'M1', 'm 1', 'Match 1' or '1' → 'M-01'; anything else as typed."""
    key = str(value or '').upper().replace(' ', '').replace('MATCH', 'M')
    digits = key.lstrip('M-').lstrip('.')
    if digits.isdigit() and (key.isdigit() or key.startswith('M')):
        return f"M-{int(digits):02d}"
    return key


def _team_key(name: str) -> str:
    return ' '.join(str(name or '').lower().split())


def same_names(teams: list) -> list:
    """The names more than one team has, as first written (UPG-401): a fixture
    sheet names its teams, so nobody could tell which one is meant."""
    count, first = {}, {}
    for x in teams or []:
        key = _team_key(x.get('name'))
        count[key] = count.get(key, 0) + 1
        first.setdefault(key, str(x.get('name') or ''))
    return [first[k] for k, n in count.items() if n > 1 and k]


def apply_schedule(tournament: dict, rows: list, skipped: 'list | None' = None) -> tuple:
    """Every match's date, time and venue — and its two teams, if the file
    names them (UPG-391) — from the schedule file's rows; all or nothing: one
    wrong row and nothing changes, every problem listed (UPG-385). A row for a
    playoff match not made yet is passed over and named in `skipped`.
    Returns (tournament, count of matches changed)."""
    t, matches = _copy(tournament)
    by_no = {match_no(m): m for m in matches}
    by_name = {_team_key(x['name']): x['id'] for x in t.get('teams') or []}
    key_of = {x['id']: _team_key(x['name']) for x in t.get('teams') or []}
    shared = {_team_key(n) for n in same_names(t.get('teams'))}       # one name, two teams (UPG-401)
    pool_of = {x['id']: x.get('pool') for x in t.get('teams') or [] if x.get('pool')}
    team_name = names(t)
    out = withdrawn(t)
    problems, changed, moved = [], 0, False
    for line, row in enumerate(rows, start=2):
        line = row.get('_row') or line                 # the sheet's own row number
        row = {_column(k): str(v if v is not None else '').strip() for k, v in row.items() if k != '_row'}
        key = _match_key(row.get('match', ''))
        if not key:
            continue
        m = by_no.get(key)
        if m is None:
            if key.startswith('M-') and key[2:].isdigit() and int(key[2:]) > len(matches):
                if skipped is not None:
                    skipped.append(key)            # a semi-final or final the playoffs will make
                continue
            problems.append(f"Row {line}: there is no match {row.get('match')}.")
            continue
        try:
            date, time_ = _clean_date(row.get('date', '')), _clean_time(row.get('time', ''))
        except ValueError as exc:
            problems.append(f"Row {line} ({key}): {exc}.")
            continue
        new = {'date': date, 'time': time_, 'venue': row.get('venue', '')[:200]}
        sides, bad = {}, False
        for side, col in (('home', 'team 1'), ('away', 'team 2')):
            typed = row.get(col, '')
            if not typed or typed.upper() == 'TBD' or (m.get(side) and key_of.get(m.get(side)) == _team_key(typed)):
                continue                           # as it is: also when another team has that name
            if _team_key(typed) in shared:
                problems.append(f"Row {line} ({key}): two teams are called \"{typed}\"; rename one on the tournament page.")
                bad = True
                continue
            team_id = by_name.get(_team_key(typed))
            if team_id is None:
                if m.get('stage') in KNOCKOUT_STAGES + ('knockout',):
                    continue                       # "1st A", "Winner SF1": the playoffs fill these
                problems.append(f"Row {line} ({key}): no team is called \"{typed}\"; use the names on the teams list.")
                bad = True
            elif team_id in out:
                problems.append(f"Row {line} ({key}): {typed} was withdrawn.")
                bad = True
            else:
                sides[side] = team_id
        if bad:
            continue
        if sides:
            if m.get('status') == 'played':
                problems.append(f"Row {line} ({key}): it has been played; clear its result before changing its teams.")
                continue
            home, away = sides.get('home', m.get('home')), sides.get('away', m.get('away'))
            if home and home == away:
                problems.append(f"Row {line} ({key}): a team can't play itself.")
                continue
            new.update(sides)
        # A pool match is in the pool its two teams are in, as the sheet orders them (UPG-459)
        if pool_of and m.get('stage') == 'league':
            home, away = new.get('home', m.get('home')), new.get('away', m.get('away'))
            ph, pa = pool_of.get(home), pool_of.get(away)
            if m.get('cross') and ph and ph == pa:
                problems.append(f"Row {line} ({key}): it is an inter-pool match, but {team_name.get(home)} and "
                                f"{team_name.get(away)} are both in pool {ph}.")
                continue
            if not m.get('cross') and ph and pa and ph != pa:
                problems.append(f"Row {line} ({key}): {team_name.get(home)} is in pool {ph} and {team_name.get(away)} "
                                f"in pool {pa}; only the inter-pool round mixes the pools.")
                continue
            if not m.get('cross') and ph and ph == pa and m.get('pool') != ph:
                new['pool'] = ph
                moved = True
        if any((m.get(k) or '') != v for k, v in new.items()):
            changed += 1
        m.update(new)
    if problems:
        raise TournamentError("Nothing was changed. " + ' '.join(problems[:8])
                              + (f" And {len(problems) - 8} more." if len(problems) > 8 else ''))
    if moved and t.get('legs') != 2:
        _pool_rounds(matches)
    t['matches'] = matches
    return t, changed


def _pool_rounds(matches: list) -> None:
    """Each pool's league rounds again, in match-number order: a new round
    starts when a team would play twice in one (UPG-459)."""
    for p in POOLS:
        rnd, busy = 1, set()
        for m in matches:
            if m.get('pool') != p or m.get('stage') != 'league' or m.get('cross'):
                continue
            pair = {m.get('home'), m.get('away')} - {None}
            if pair & busy:
                rnd, busy = rnd + 1, set()
            busy |= pair
            m['round'] = rnd


def read_sheet(raw: bytes, filename: str) -> list:
    """The rows of an uploaded fixture sheet, CSV or Excel (.xlsx), as dicts
    keyed by the header row: the first row, within the top 10, that has a
    Match column (a printed sheet may start with a title) (UPG-391)."""
    import csv
    import io
    if str(filename or '').lower().endswith(('.xlsx', '.xlsm')):
        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception as exc:
            raise TournamentError("That Excel file couldn't be read. Save it again as .xlsx (or CSV).") from exc
        grid = []
        for values in book.worksheets[0].iter_rows(values_only=True):
            grid.append([_cell(v) for v in values])
            if len(grid) > 2000:
                break
    else:
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('latin-1')
        grid = [list(r) for r in csv.reader(io.StringIO(text))]
    for start, head in enumerate(grid[:10]):
        cols = [_column(h) for h in head]
        if 'match' in cols:
            return [dict(zip(cols, r), _row=n) for n, r in enumerate(grid[start + 1:], start=start + 2)
                    if any(str(c or '').strip() for c in r)]
    return []


def _cell(value) -> str:
    """An Excel cell as the text a person would type: a date as 2026-11-24, a time as 15:30."""
    if value is None:
        return ''
    if isinstance(value, datetime.datetime):
        return value.strftime('%H:%M') if value.date() == datetime.date(1899, 12, 30) else value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, datetime.time):
        return value.strftime('%H:%M')
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def set_logo(tournament: dict, team_id: str, url: str) -> dict:
    """A team's logo (or none), shown in the fixtures, tables and scoreboard (UPG-386)."""
    t, _ = _copy(tournament)
    team = next((x for x in t['teams'] if x['id'] == team_id), None)
    if team is None:
        raise TournamentError("That team isn't in the fixtures.")
    if url:
        team['logo'] = url
    else:
        team.pop('logo', None)
    return t


LOGO_SIZE = 256
LOGO_MAX_BYTES = 2 * 1024 * 1024


def logo_webp(data: bytes, min_side: int = 0) -> bytes:
    """Check an uploaded logo and return it as a square WebP, transparency kept,
    the whole logo shown (not cropped), metadata dropped. `min_side`: a logo
    smaller than this on its shorter side is refused as too small to show
    clearly (the registration form's 200, UPG-405)."""
    import io
    from PIL import Image, ImageOps, UnidentifiedImageError
    if len(data) > LOGO_MAX_BYTES:
        raise TournamentError("That logo is larger than 2 MB.")
    try:
        # Only these are tried: no upload picks a decoder we never use (UPG-851)
        with Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP')) as probe:
            fmt = probe.format
            probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise TournamentError("That file isn't an image we can read. Use a PNG, JPG or WebP logo.")
    if fmt not in ('JPEG', 'PNG', 'WEBP'):
        raise TournamentError("Use a PNG, JPG or WebP logo.")
    with Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP')) as img:
        if img.width > 6000 or img.height > 6000:
            raise TournamentError("That logo is too large (at most 6000 pixels on a side).")
        if min_side and min(img.width, img.height) < min_side:
            raise TournamentError(f"That logo is too small to show clearly ({img.width} × {img.height} pixels): "
                                  f"use one at least {min_side} pixels on each side.")
        img = ImageOps.exif_transpose(img).convert('RGBA')
        img = ImageOps.contain(img, (LOGO_SIZE, LOGO_SIZE), Image.Resampling.LANCZOS)
        canvas = Image.new('RGBA', (LOGO_SIZE, LOGO_SIZE), (0, 0, 0, 0))
        canvas.paste(img, ((LOGO_SIZE - img.width) // 2, (LOGO_SIZE - img.height) // 2), img)
        out = io.BytesIO()
        canvas.save(out, 'WEBP', quality=88)
        return out.getvalue()


def store_logo(event_id: str, data: bytes, min_side: int = 0) -> str:
    """Check, convert and save a team's logo; its address (UPG-386, UPG-405).
    Raises TournamentError when the file isn't a usable logo or can't be saved."""
    import secrets
    from utils_storage import upload_file
    webp = logo_webp(data, min_side)
    url = upload_file(webp, f'team-logos/{event_id}-{secrets.token_hex(6)}.webp', 'image/webp')
    if not url:
        raise TournamentError("The logo couldn't be saved. Please try again.")
    return url[url.index('/static/uploads/'):] if '/static/uploads/' in url else url


def _loss_points(pts: dict, margin: int) -> int:
    """A loss's points: the close-loss point when within the margin (kabaddi: 7)."""
    close = int(pts.get('close_margin') or 0)
    return int(pts.get('close_loss') or 0) if close and margin <= close else int(pts.get('loss') or 0)


def standings(tournament: dict, pool: str = None) -> list:
    """League table rows, best first: points, score (goal) difference, scored, name.
    A league then knockout's table counts its league matches only. With a
    pool, that pool's teams only, counting every league match they played,
    the inter-pool round included (UPG-383); with a group's letter, that
    group's teams and matches (UPG-591).

    A sets sport ranks by points (FIVB match points or points a win), matches
    won, sets ratio, then points ratio; cricket by points, wins, then net run rate."""
    rules = rules_of(tournament)
    sets_sport = rules['kind'] == 'sets'
    pts = dict(DEFAULT_POINTS, **(tournament.get('points') or {}))
    group = pool if pool and tournament.get('groups') else None
    members = set(tournament['groups'].get(group) or []) if group else {
        x['id'] for x in tournament.get('teams') or [] if not pool or x.get('pool') == pool}
    rows = {t['id']: dict({'id': t['id'], 'name': t['name'], 'played': 0, 'won': 0, 'drawn': 0, 'lost': 0,
                           'for': 0, 'against': 0, 'points': 0},
                          **({'sets_won': 0, 'sets_lost': 0} if sets_sport else {}))
            for t in tournament.get('teams') or []}
    for m in tournament.get('matches') or []:
        if m.get('status') != 'played' or m.get('called_off') or m['home'] not in rows or m['away'] not in rows:
            continue
        if knockout_match(tournament, m) or (group and m.get('group') != group):
            continue
        h, a = rows[m['home']], rows[m['away']]
        if m.get('no_result'):                # washed out: the points of a tie each, no runs (UPG-745)
            for row in (h, a):
                row['played'] += 1; row['drawn'] += 1; row['points'] += pts['draw']  # noqa: E702
            continue
        if m.get('walkover'):                 # a win and a loss, no score (UPG-356)
            win, lose = (h, a) if m.get('winner') == m['home'] else (a, h)
            wp, lp = (rules_mod.match_points(rules, rules_mod.sets_to_win(rules), 0, pts) if sets_sport
                      else (pts['win'], pts['loss']))
            win['played'] += 1; lose['played'] += 1; win['won'] += 1; lose['lost'] += 1  # noqa: E702
            win['points'] += wp; lose['points'] += lp  # noqa: E702
            continue
        hs, as_ = int(m['home_score']), int(m['away_score'])
        if sets_sport and m.get('sets'):
            _count_sets(rules, pts, m, h, a, hs, as_)
            continue
        for row, f, ag in ((h, hs, as_), (a, as_, hs)):
            row['played'] += 1
            row['for'] += f
            row['against'] += ag
        if hs == as_ and m.get('tiebreak') and m.get('winner') in (m['home'], m['away']):
            win, lose = (h, a) if m['winner'] == m['home'] else (a, h)      # won the tie-breaker (UPG-396)
            win['won'] += 1; lose['lost'] += 1; win['points'] += pts['win']; lose['points'] += pts['loss']  # noqa: E702
        elif hs > as_:
            h['won'] += 1; a['lost'] += 1; h['points'] += pts['win']; a['points'] += _loss_points(pts, hs - as_)  # noqa: E702,E501
        elif as_ > hs:
            a['won'] += 1; h['lost'] += 1; a['points'] += pts['win']; h['points'] += _loss_points(pts, as_ - hs)  # noqa: E702,E501
        else:
            h['drawn'] += 1; a['drawn'] += 1; h['points'] += pts['draw']; a['points'] += pts['draw']  # noqa: E702
    found = [r for k, r in rows.items() if k in members]
    if sets_sport:
        for r in found:
            r['set_ratio'] = rules_mod.show_ratio(r['sets_won'], r['sets_lost'])
            r['point_ratio'] = rules_mod.show_ratio(r['for'], r['against'])
        return sorted(found, key=lambda r: (-r['points'], -r['won'], -rules_mod.ratio(r['sets_won'], r['sets_lost']),
                                            -rules_mod.ratio(r['for'], r['against']), r['name']))
    if rules_mod.is_cricket(rules):           # points, wins, then net run rate (UPG-614)
        import services_sport_cricket
        return services_sport_cricket.add_nrr(tournament, found, group)
    return sorted(found, key=lambda r: (-r['points'], -(r['for'] - r['against']), -r['for'], r['name']))


def _count_sets(rules, pts, m, h, a, hs, as_):
    """One finished sets match in the table: its rallies, sets and match points."""
    hp, ap = (sum(int(s[side]) for s in m['sets']) for side in ('home', 'away'))
    for row, f, ag, sw, sl in ((h, hp, ap, hs, as_), (a, ap, hp, as_, hs)):
        row['played'] += 1
        row['for'] += f
        row['against'] += ag
        row['sets_won'] += sw
        row['sets_lost'] += sl
    win, lose = (h, a) if hs > as_ else (a, h)
    wp, lp = rules_mod.match_points(rules, max(hs, as_), min(hs, as_), pts)
    win['won'] += 1
    lose['lost'] += 1
    win['points'] += wp
    lose['points'] += lp


def table_key(tournament: dict) -> dict:
    """What the points table's letters mean, how it is ordered, and why kabaddi
    has no rate like cricket's net run rate (UPG-425)."""
    t = tournament or {}
    kab, rules = is_kabaddi(t), rules_of(t)
    pts = dict(DEFAULT_POINTS, **(t.get('points') or {}))
    if t.get('rules') and rules['kind'] == 'sets':
        return _key(*_sets_key(rules, pts))
    if rules_mod.is_cricket(rules):
        shared = 'tied or no result' if any(m.get('no_result') for m in t.get('matches') or []) else 'tied'
        return _key([('P', 'played'), ('W', 'won'), ('D', shared), ('L', 'lost'),
                     ('NRR', 'net run rate (runs an over scored minus runs an over given away)'),
                     ('Pts', f"points: a win {pts['win']}, a tie {pts['draw']}, a loss {pts['loss']}")],
                    [('Runs', 'runs scored'), ('Agst', 'runs conceded')],
                    "Most points first; level on points, more wins, then the better net run rate.", 'NRR', 'net run rate')
    word = 'goals' if not t.get('rules') else str(rules.get('unit') or 'points')      # goals, points, games, pulls
    if kab:
        diff, scored, word = 'SD', 'score difference', 'points'
    else:
        diff, scored = ('GD', 'goal difference') if word == 'goals' else ('SD', 'score difference')
    tie = ('T', 'tied') if kab else ('D', 'drawn')
    against = f'{word} scored minus {word} conceded'
    rule = f"a win {pts['win']}, {'a tie' if kab else 'a draw'} {pts['draw']}, a loss {pts['loss']}"
    if pts.get('close_margin') and pts.get('close_loss'):
        rule += f" ({pts['close_loss']} if lost by {pts['close_margin']} or fewer)"
    if kab and not pts['draw'] and not pts['loss'] and pts['win'] == 2:
        rule = 'a win 2, a loss 0; a match level at full time goes to the tie-breaker and its winner takes the win'
    letters = [('P', 'played'), ('W', 'won'), tie, ('L', 'lost'), (diff, f'{scored} ({against})'),
               ('Pts', f'points: {rule}')]
    order = f"Most points first; level on points, the bigger {scored}, then more {word} scored, then the team's name."
    why = ("Why the score difference and not a rate: every kabaddi match lasts the same 40 minutes, "
           "so there is nothing to divide by. Cricket works out a net run rate because teams face "
           "different numbers of overs.") if kab else ''
    extra = [('GF', 'goals for'), ('GA', 'goals against')] if word == 'goals' else [
        ('PF', f'{word} scored'), ('PA', f'{word} conceded')]
    return _key(letters, extra, order, diff, scored, why)


def _sets_key(rules: dict, pts: dict) -> tuple:
    if rules.get('points_system') == 'fivb':
        rule = 'a win 3, 2 when it took the deciding set; a loss 0, 1 in the deciding set'
    else:
        rule = f"a win {pts['win']}, a loss {pts['loss']}"
    letters = [('P', 'played'), ('W', 'won'), ('L', 'lost'), ('Set ratio', 'sets won divided by sets lost'),
               ('Pt ratio', 'points scored divided by points conceded'), ('Pts', f'points: {rule}')]
    return (letters, [('SW', 'sets won'), ('SL', 'sets lost')],
            "Most points first; level on points, more wins, then the better set ratio, then the better point ratio.",
            'Set ratio', 'set ratio')


def _key(letters: list, extra: list, order: str, diff: str, diff_name: str, why: str = '') -> dict:
    return {'letters': letters, 'extra': extra, 'order': order, 'why': why, 'diff': diff, 'diff_name': diff_name,
            'line': ' · '.join(f'{a} {b.split(" (")[0].split(":")[0]}' for a, b in letters)}


def pool_tables(tournament: dict) -> list:
    """[(pool, rows)] for a tournament with pools, else [] (UPG-381)."""
    return [(p, standings(tournament, p)) for p in tournament.get('pools') or []]


def pool_teams(tournament: dict) -> list:
    """[(pool, teams by seed)] for a tournament with pools, else []: which team
    is in which pool, for the audience (UPG-407)."""
    teams = tournament.get('teams') or []
    return [(p, sorted([x for x in teams if x.get('pool') == p], key=lambda x: (x.get('seed') or 99, x['name'].lower())))
            for p in tournament.get('pools') or []]


# ── Groups, then a knockout (UPG-591) ───────────────────────────────────────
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
        same_place.sort(key=lambda r: (-r['points'], -r['won'], -rules_mod.ratio(r.get('sets_won', 0), r.get('sets_lost', 0)),
                                       -r.get('nrr', 0), -(r['for'] - r['against']), -r['for'], r['name']))
        seeded += [r['id'] for r in same_place]
    size = 2 ** math.ceil(math.log2(len(seeded)))
    return [seeded[s - 1] if s <= len(seeded) else None for s in seed_positions(size)]


def make_knockout(tournament: dict, playing=()) -> dict:
    """Add the knockout to a 'groups' tournament once every group match is played.
    `playing`: matches with a score the fixtures don't say (kabaddi's live matches)."""
    if tournament.get('format') != 'groups':
        raise TournamentError("Only groups then knockout has a knockout to draw.")
    if not group_stage_done(tournament):
        raise TournamentError("Enter every group match first.")
    t = dict(tournament)
    matches = [dict(m) for m in t.get('matches') or []]
    if any(m.get('stage') == 'knockout' and (_begun(t, m) or m['id'] in playing) for m in matches):
        raise TournamentError("The knockout has started; it can't be drawn again.")
    t.pop('drawn_from', None)
    matches = [m for m in matches if m.get('stage') != 'knockout']
    t['matches'] = matches + _knockout_matches(t, max(_num(m['id']) for m in matches))
    return t


def _knockout_matches(t: dict, start: int) -> list:
    """The knockout drawn from the group tables as they stand, numbered from m{start + 1}."""
    slots = qualifiers_slots(t)
    ko = _bracket(slots, start=start, third_place=bool(t.get('third_place')) and len([s for s in slots if s]) >= 4)
    for m in ko:
        if third_place_match(m):
            m['third_place'] = True
        m['stage'] = 'knockout'
    _settle_withdrawn(t, ko)                   # a team that pulled out after the groups doesn't play (UPG-725)
    return ko


KNOCKOUT_REDRAWN = ("This changed the group tables, so the knockout was drawn again from them: check who meets whom. "
                    "Its dates and places are as they were.")


KNOCKOUT_HAS_STARTED = ("The knockout was drawn from the group tables and has started, so who goes through can't "
                        "change now. Clear its results first, and take back the points of a match being scored.")


def _group_results(tournament: dict) -> list:
    """What happened in the group matches, by side and not by team: a team replaced
    in the fixtures keeps its results, so nothing happened."""
    keys = ('id', 'status', 'home_score', 'away_score', 'walkover', 'tiebreak', 'sets', 'cricket')
    return [[m.get(k) for k in keys] + [m.get('winner') and m['winner'] == m.get('home')]
            for m in tournament.get('matches') or [] if m.get('stage') == 'group']


def _knockout_matches_of(t: dict) -> list:
    return [m for m in t.get('matches') or [] if m.get('stage') == 'knockout']


def knockout_after(before: dict, after: dict, playing=()) -> dict:
    """`after`, with its knockout still the group tables' (UPG-688). When a group
    result entered, corrected or given away changes who meets whom, the knockout
    is drawn again, keeping its match numbers, dates and places. Once one of its
    matches is played or being played it stays as it is, and a change that would
    send another team through is refused. A change that leaves the draw as it was
    returns `after` itself, the organiser's own changes to the knockout included.
    While a group result is taken back, `drawn_from` keeps whom the tables had sent
    through, so a draw changed by hand stays when the same teams go through again (UPG-754).
    `playing`: matches started that the fixtures don't say (kabaddi's live matches)."""
    ko = _knockout_matches_of(after)
    if after.get('format') != 'groups' or not ko or _group_results(before) == _group_results(after):
        return after
    was_done, done = group_stage_done(before), group_stage_done(after)
    if not done and not was_done:
        return after                           # a group match is still to be played, as before
    started = any(_begun(after, m) or m['id'] in playing for m in ko)
    if not done:                               # a group match goes back to being played
        if started:
            raise TournamentError(KNOCKOUT_HAS_STARTED)
        return dict(after, drawn_from=qualifiers_slots(before))   # the draw waits for its result
    first = [m for m in ko if m['round'] == 1]
    drawn = (qualifiers_slots(before) if was_done else after.get('drawn_from')
             or [m[side] for m in first for side in ('home', 'away')])
    if 'drawn_from' in after:
        after = {k: v for k, v in after.items() if k != 'drawn_from'}
    now = qualifiers_slots(after)
    if started:
        if set(drawn) != set(now):
            raise TournamentError(KNOCKOUT_HAS_STARTED)
        return after
    if [set(drawn[i:i + 2]) for i in range(0, len(drawn), 2)] == [set(now[i:i + 2]) for i in range(0, len(now), 2)]:
        return after
    fresh = _knockout_matches(after, min(_num(m['id']) for m in ko) - 1)
    for new, old in zip(fresh, ko):
        new.update({k: old[k] for k in ('date', 'time', 'venue', 'postponed') if old.get(k)})
    return dict(after, matches=[m for m in after['matches'] if m.get('stage') != 'knockout'] + fresh)


def match_no(m: dict) -> str:
    """M-01, M-02, … as on a printed fixture sheet (UPG-385)."""
    digits = str(m.get('id') or '').lstrip('m')
    return f"M-{int(digits):02d}" if digits.isdigit() else str(m.get('id') or '').upper()


def logos(tournament: dict) -> dict:
    return {x['id']: x['logo'] for x in tournament.get('teams') or [] if x.get('logo')}


def _final(tournament: dict):
    """The knockout's last match (not the third-place match), or None."""
    matches = tournament.get('matches') or []
    final = [m for m in matches if m.get('stage') == 'final'] or \
        [m for m in matches if not m.get('next') and m.get('stage') not in ('league', 'group')
         and not third_place_match(m)]
    return final[0] if len(final) == 1 else None


def champion(tournament: dict):
    """The knockout's (or the playoffs') winner once the final is played, else None."""
    if tournament.get('format') not in ('knockout', 'league_knockout', 'groups'):
        return None
    final = _final(tournament)
    return final.get('winner') if final and final.get('status') in ('played', 'bye') else None


def placings(tournament: dict) -> dict:
    """Team id → place (1, 2, 3; two thirds when no third-place match is
    played), once the deciding matches are played; {} while undecided (UPG-342)."""
    matches = tournament.get('matches') or []
    if not matches:
        return {}
    if tournament.get('format') == 'league':
        if any(m.get('status') not in ('played', 'bye') for m in matches):
            return {}
        return {row['id']: place for place, row in enumerate(standings(tournament)[:3], start=1)}
    final = _final(tournament)
    if not final or final.get('status') != 'played' or not final.get('winner'):
        return {}
    places = {final['winner']: 1, _loser(final): 2}
    third = [m for m in matches if third_place_match(m)]
    q2 = [m for m in matches if m.get('stage') == 'qualifier2']
    if q2:                                     # IPL style: Qualifier 2's loser is third (UPG-479)
        if _loser(q2[0]):
            places[_loser(q2[0])] = 3
    elif third:
        if third[0].get('status') != 'played' or not third[0].get('winner'):
            return {}
        places[third[0]['winner']] = 3
    else:
        for m in matches:
            if m.get('next') == final['id'] and _loser(m):
                places[_loser(m)] = 3
        if tournament.get('triangular') and (tournament.get('playoffs') or {}).get('size') == 2:
            # A triangular series (UPG-473): the team that missed the final is third
            rest = [row['id'] for row in standings(tournament) if row['id'] not in places]
            if rest:
                places[rest[0]] = 3
    return {team: place for team, place in places.items() if team}


def podium(tournament: dict) -> dict:
    """{'first', 'second', 'third'} team ids as far as the results show them: the
    final may be over while the third-place match isn't, and a shared third
    place names nobody (UPG-592). `placings` is the settled result."""
    out = {'first': None, 'second': None, 'third': None}
    if tournament.get('format') == 'league':
        out.update({('first', 'second', 'third')[place - 1]: team for team, place in placings(tournament).items()})
        return out
    out['first'] = champion(tournament)
    if out['first']:
        out['second'] = _loser(_final(tournament))
    third = [m for m in tournament.get('matches') or [] if third_place_match(m)]
    if third:
        out['third'] = third[0].get('winner') if third[0].get('status') == 'played' else None
    else:
        thirds = [team for team, place in placings(tournament).items() if place == 3]
        out['third'] = thirds[0] if len(thirds) == 1 else None
    return out


def live_matches(tournament: dict) -> list:
    """The matches being scored now (kabaddi's are in services_live_match)."""
    return [m for m in tournament.get('matches') or [] if m.get('status') == 'live']


# ── Team lists (UPG-593) ────────────────────────────────────────────────────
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


def _registrations(db, event_id):
    return [(d.id, d.to_dict() or {}) for d in db.collection('registrations').where('event_id', '==', event_id).stream()]


def published_places(db, event_id: str) -> dict:
    """Registration id → the place it was given when the results were published."""
    return {rid: r['final_rank'] for rid, r in _registrations(db, event_id) if r.get('final_rank')}


def publish(db, event_id: str, actor: str) -> list:
    """Make the tournament's places the event's result (UPG-342). Returns notes
    for the publisher; raises TournamentError while the places aren't known.

    Pressed again after a result was corrected (UPG-359), it changes only what
    changed: the teams whose place changed are told their new place, and the
    position certificates issued for an old place are revoked before the right
    ones are issued."""
    ref = db.collection('events').document(event_id)
    event = ref.get().to_dict() or {}
    places = placings(event.get('tournament') or {})
    if not places:
        raise TournamentError("The places aren't known yet: play the final (and the third-place match) first.")
    again = bool(event.get('results_published'))
    import services_hackathon
    portal = services_hackathon.portal_only(event)
    title = event.get('title', 'Event')
    winners, changed = [], set()
    for reg_id, reg in _registrations(db, event_id):
        place = places.get(reg_id)
        if (reg.get('final_rank') or None) != place:
            changed.add(reg_id)
            db.collection('registrations').document(reg_id).update({'final_rank': place})
        if place:
            team = reg.get('team_name') if reg.get('team_name') not in (None, '', 'Individual') else ''
            winners.append({'team_name': team or reg.get('lead_name') or '', 'lead_name': reg.get('lead_name') or '',
                            'email': reg.get('lead_email') or '', 'phone': reg.get('lead_phone') or reg.get('phone') or '',
                            'rank': place, 'score': None, 'reg_id': reg_id})
    if again and not changed:
        return ["The published places already match the fixtures; nothing was changed."]
    winners.sort(key=lambda w: (w['rank'], w['team_name'].lower()))
    ref.update({'status': 'completed', 'winners': [{k: v for k, v in w.items() if k != 'reg_id'} for w in winners],
                'results_published': True,
                **({} if again else {'completed_at': datetime.datetime.now(datetime.timezone.utc)})})
    podium = ', '.join(_ordinal(w['rank']) + ' ' + w['team_name'] for w in winners)
    notes = [f"{'Corrected results' if again else 'Results'} published: {podium}."]
    told = 0
    for w in winners:                       # the place only, never a score
        if again and w['reg_id'] not in changed:
            continue
        told += 1
        if w['email'] and not portal:
            try:
                from utils_email import send_result_email
                send_result_email(str(w['email']), str(w['lead_name']), title, w['rank'], None)
            except Exception:
                log.warning("Result email to %s failed", w['email'], exc_info=True)
        if w['phone']:
            try:
                from utils_whatsapp import send_result_whatsapp
                send_result_whatsapp(w['phone'], w['lead_name'], title, w['rank'], None)
            except Exception:
                log.warning("Result WhatsApp for %s failed", event_id, exc_info=True)
    if again:
        notes.append(f"{told} team{'s' if told != 1 else ''} told {'their' if told != 1 else 'its'} new place.")
        revoked = _revoke_old_places(db, event_id, changed, actor)
        if revoked:
            notes.append(f"{revoked} position certificate{'s' if revoked != 1 else ''} for the old places revoked.")
    try:
        import services_push
        services_push.push_to_registrants(db, event_id, 'results',
                                          f"Results {'corrected' if again else 'are out'}: {title}",
                                          "See where your team placed.", f"/tournament/fixtures/{event_id}")
    except Exception:
        log.warning("Results push failed for %s", event_id, exc_info=True)
    from utils import log_action
    log_action(db, "RESULTS_REPUBLISHED" if again else "RESULTS_PUBLISHED",
               f"Tournament {event_id} by {actor}" + (f": {len(changed)} places changed" if again else ''))
    from services_certificate_runs import on_results_published   # position certificates (UPG-124)
    note = on_results_published(db, event_id, actor)
    if note:
        notes.append(note)
    return notes


def _revoke_old_places(db, event_id: str, reg_ids: set, actor: str) -> int:
    """Revoke the valid winner, runner-up and third-place certificates of the
    registrations whose place changed (UPG-359)."""
    if not reg_ids:
        return 0
    try:
        import services_certificates as certs
        import services_certificate_changes as changes
        count = 0
        for cert in certs.for_event(event_id):
            if cert['cert_type'] in certs.POSITION_TYPES and cert['status'] == 'valid' and cert['reg_id'] in reg_ids:
                changes.revoke(db, cert['number'], actor, certs.RESULT_CORRECTED[0])
                count += 1
        return count
    except Exception:
        log.warning("Revoking old position certificates for %s failed", event_id, exc_info=True)
        return 0


def has_tournament(event: dict) -> bool:
    return bool((event.get('tournament') or {}).get('matches'))


def _ordinal(n: int) -> str:
    return {1: '1st', 2: '2nd', 3: '3rd'}.get(n, f'{n}th')


def names(tournament: dict) -> dict:
    return {t['id']: t['name'] for t in tournament.get('teams') or []}
