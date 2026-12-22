"""
services_tech.py — what every technical event shares (UPG-607 to UPG-612).

Tech events (hackathon, coding contest, quiz, paper presentation, project
expo, robotics, CTF, ideathon, design challenge, workshop) get their own tools
on top of the portal's registration, judging, rounds, results and
certificates:

- an online test with auto-marking (services_tech_test, UPG-607),
- a challenge board with flags or answers and a live scoreboard
  (services_tech_challenges, UPG-608),
- quiz-finals scoring from the stage (services_tech_quizmaster, UPG-609),
- the hackathon's submission portal for every kind of event that takes a
  submission (UPG-610),
- a tech-events page that lists them (UPG-611).

This module holds what those share: which tools an event of each type gets,
the event's `tech` field, finding a participant's registration (lead or
member), and turning a tool's scores into the event's scores so the existing
round panel, results, leaderboards and certificates use them (UPG-612).

Everything lives in the event's `tech` field and in three collections that
need no migration (the SQL adapter keeps unknown collections in its document
store): tech_attempts, tech_solves and tech_tries.
"""
from __future__ import annotations

import datetime
from typing import Dict, List, Optional, Tuple

# The tools, by event type. A type not listed gets none; "custom" gets them all.
TOOLS_BY_TYPE: Dict[str, Tuple[str, ...]] = {
    'hackathon':          ('submissions', 'test', 'challenges'),
    'coding_contest':     ('test', 'challenges', 'scores_import'),
    'quiz':               ('test', 'quizmaster'),
    'paper_presentation': ('submissions',),
    'project_expo':       ('submissions',),
    'robotics':           ('quizmaster',),
    'ctf':                ('challenges',),
    'ideathon':           ('submissions',),
    'design_challenge':   ('submissions',),
    'workshop':           ('test',),
    'club_activity':      ('test',),
}
ALL_TOOLS = ('submissions', 'test', 'challenges', 'quizmaster', 'scores_import')

TOOL_LABELS = {
    'submissions': ('Submissions: problem statements, form, deadline, AI ranking', 'fa-code'),
    'test': ('Online test: questions, timer, auto-marking', 'fa-list-check'),
    'challenges': ('Challenge board: flags or answers, live scoreboard', 'fa-flag-checkered'),
    'quizmaster': ('Stage scoring: points per team, projector board', 'fa-bullhorn'),
    'scores_import': ('Import scores from a contest platform', 'fa-file-import'),
}

# The keys a tool's score is stored under in a registration's `scores`, next to
# the judges' own (services_leaderboard averages every entry).
SCORE_KEYS = {
    'test': 'tech-online-test',
    'challenges': 'tech-challenges',
    'quizmaster': 'tech-stage-score',
    'scores_import': 'tech-imported',
}
SCORE_NAMES = {
    'test': 'Online test',
    'challenges': 'Challenge board',
    'quizmaster': 'Stage score',
    'scores_import': 'Contest platform',
}

INACTIVE = {'cancelled', 'waitlisted', 'refunded'}


def now() -> datetime.datetime:
    """The server's clock, in UTC (tests move it)."""
    return datetime.datetime.now(datetime.timezone.utc)


def iso(when: datetime.datetime) -> str:
    return when.astimezone(datetime.timezone.utc).isoformat(timespec='seconds')


def parse_iso(value) -> Optional[datetime.datetime]:
    if not value:
        return None
    try:
        when = datetime.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    return when


# ── The event ───────────────────────────────────────────────────────────────

def type_key(event: dict) -> str:
    from services_event_types import get_type
    return get_type(str((event or {}).get('event_type') or ''))['key']


def is_tech(event: dict) -> bool:
    """A technical event: a tech type, or a custom event in the Technical category."""
    from services_event_types import get_type
    spec = get_type(str((event or {}).get('event_type') or ''))
    if spec['key'] == 'custom':
        return str((event or {}).get('category') or '').strip().lower() in ('technical', 'tech')
    return spec.get('category') == 'Technical'


def tools(event: dict) -> Tuple[str, ...]:
    """The tech tools this event has: the ones the SPOC ticked (UPG-583). An
    event made before those ticks goes by its kind, its submissions by the
    older tick (UPG-582)."""
    from services_event_tools import chosen
    from services_event_types import ticked
    saved = chosen(event)
    if saved is not None:
        return tuple(t for t in ALL_TOOLS if t in saved)
    key = type_key(event)
    if key == 'custom':
        by_kind = ALL_TOOLS if is_tech(event) else ()
    else:
        by_kind = TOOLS_BY_TYPE.get(key, ())
    submissions = ticked(event, 'hackathon')
    if submissions is None:
        return by_kind
    rest = tuple(t for t in by_kind if t != 'submissions')
    return ('submissions',) + rest if submissions else rest


def has_tool(event: dict, tool: str) -> bool:
    from services_event_tools import chosen
    if chosen(event) is not None:   # the ticks decide (UPG-583)
        return tool in tools(event)
    return tool in tools(event) or tool in (data(event).get('enabled') or ())


def hidden(event: dict, tool: str) -> bool:
    """The SPOC has ticks saved and this tool isn't one of them: its page is off
    for participants and the public, and what it holds stays saved (UPG-583)."""
    from services_event_tools import chosen
    saved = chosen(event)
    return saved is not None and tool not in saved


def data(event: dict) -> dict:
    t = (event or {}).get('tech')
    return dict(t) if isinstance(t, dict) else {}


def part(event: dict, name: str) -> dict:
    p = data(event).get(name)
    return dict(p) if isinstance(p, dict) else {}


def save_part(db, event_id: str, event: dict, name: str, value: dict) -> dict:
    """Write one tool's part of the event's `tech` field (and keep `event` in step)."""
    t = data(event)
    t[name] = value
    db.collection('events').document(str(event_id)).update({'tech': t})
    event['tech'] = t
    return t


# ── Who is taking part ──────────────────────────────────────────────────────

def _status(reg: dict) -> str:
    return str(reg.get('status') or '').strip().lower()


def _event_regs(db, event_id: str) -> List[Tuple[str, dict]]:
    from services_event_types import id_variants
    seen, out = set(), []
    for eid in id_variants(event_id):
        for doc in db.collection('registrations').where('event_id', '==', eid).stream():
            if doc.id in seen:
                continue
            seen.add(doc.id)
            out.append((doc.id, doc.to_dict() or {}))
    return out


def active_regs(db, event_id: str) -> List[Tuple[str, dict]]:
    """This event's registrations that are still in: not cancelled, waitlisted or eliminated."""
    return [(rid, reg) for rid, reg in _event_regs(db, event_id)
            if _status(reg) not in INACTIVE and not reg.get('is_eliminated')]


def emails_of(reg: dict) -> List[str]:
    found = [str(reg.get('lead_email') or reg.get('student_email') or '').strip().lower()]
    for m in reg.get('members') or []:
        if isinstance(m, dict):
            found.append(str(m.get('email') or '').strip().lower())
    return [e for e in found if e]


def registration_for(db, event_id: str, email) -> Tuple[Optional[str], dict]:
    """(reg_id, reg) of the active registration this account leads or is a member of."""
    email = str(email or '').strip().lower()
    if not email:
        return None, {}
    regs = [(rid, reg) for rid, reg in _event_regs(db, event_id) if _status(reg) not in INACTIVE]
    for rid, reg in regs:
        if str(reg.get('lead_email') or reg.get('student_email') or '').strip().lower() == email:
            return rid, reg
    for rid, reg in regs:
        if email in emails_of(reg):
            return rid, reg
    return None, {}


def team_name(reg: dict) -> str:
    return (str(reg.get('team_name') or '').strip() or str(reg.get('lead_name') or '').strip()
            or str(reg.get('lead_email') or '').strip() or 'Team')


# ── Scores into the event's results (UPG-612) ───────────────────────────────

def push_scores(db, event_id: str, event: dict, tool: str, scores: Dict[str, float],
                actor: str = '') -> int:
    """Store each registration's score from a tool as one entry in its `scores`
    (key SCORE_KEYS[tool]), next to any judge's. Round panel, results, boards
    and certificates then rank on it. Registrations not in `scores` lose an
    earlier entry from this tool. Returns how many were written."""
    from services_rounds import round_info
    key = SCORE_KEYS[tool]
    current = round_info(event)['current']
    stamp = iso(now())
    written = 0
    for rid, reg in active_regs(db, event_id):
        mine = dict(reg.get('scores') or {})
        if rid in scores:
            mine[key] = {'total': float(scores[rid]), 'judge_name': SCORE_NAMES[tool], 'round': current,
                         'timestamp': stamp, 'criteria': {}, 'by': actor, 'source': tool}
            written += 1
        elif key in mine:
            mine.pop(key)
        else:
            continue
        _write_scores(db, rid, reg, mine, key)
    return written


def _write_scores(db, rid: str, reg: dict, mine: dict, key: str) -> None:
    from google.cloud import firestore
    ref = db.collection('registrations').document(rid)
    if key not in mine:
        # the SQL adapter keeps each judge's score in its own row: clear and rewrite
        ref.update({'scores': firestore.DELETE_FIELD})
        if mine:
            ref.update({'scores': mine})
        return
    ref.update({'scores': mine})


def shortlist(db, event_id: str, event: dict, ranked: List[dict], top_n, actor: str = '') -> dict:
    """Send the top `top_n` of a tool's ranking (ties with the last place go
    too) to the next round; the rest of the round is out (services_rounds)."""
    from services_rounds import advance_to
    try:
        n = int(str(top_n).strip())
    except (TypeError, ValueError):
        n = 0
    scored = [r for r in ranked if r.get('rank')]
    if n < 1 or not scored:
        return {'ok': False, 'message': "Choose how many teams go through (1 or more), after scores exist."}
    cut = scored[min(n, len(scored)) - 1]['rank']
    go = [r['reg_id'] for r in scored if r['rank'] <= cut]
    return advance_to(db, event_id=event_id, event=event, go_ids=go,
                      scores={r['reg_id']: r.get('score') for r in ranked}, actor=actor)


def rank_rows(rows: List[dict], key=lambda r: (-r['score'],)) -> List[dict]:
    """Give `rows` (each with 'score') a shared place for equal sort keys."""
    rows = sorted(rows, key=key)
    place, previous = 0, object()
    for i, row in enumerate(rows, 1):
        k = key(row)
        if k != previous:
            place, previous = i, k
        row['rank'] = place
    return rows


def listing(db, *, viewer_dept: str = '', is_admin: bool = False) -> List[dict]:
    """Listed tech events, soonest first, with the tools each one runs (UPG-611)."""
    from services_event_types import get_type, is_listed, type_label
    out = []
    for doc in db.collection('events').stream():
        ev = doc.to_dict() or {}
        if not is_tech(ev) or not is_listed(ev, viewer_dept=viewer_dept, is_admin=is_admin):
            continue
        spec = get_type(str(ev.get('event_type') or ''))
        out.append({'id': doc.id, 'title': ev.get('title') or 'Event', 'date': str(ev.get('date') or ''),
                    'venue': ev.get('venue') or '', 'kind': type_label(ev), 'icon': spec.get('icon') or 'fa-code',
                    'mode': ev.get('mode') or '', 'fee': ev.get('entry_fee') or 0,
                    'challenges_live': bool(part(ev, 'challenges').get('items')) and not hidden(ev, 'challenges'),
                    'stage_live': bool(part(ev, 'quizmaster').get('teams')) and not hidden(ev, 'quizmaster'),
                    'event': dict(ev, id=doc.id)})
    out.sort(key=lambda e: (e['date'] or '9999', e['title'].lower()))
    return out


# ── Where each person goes (UPG-611) ────────────────────────────────────────

def participant_links(event: dict, is_lead: bool = True) -> List[dict]:
    """The tech pages a registered participant can open now: [{label, href, icon}]."""
    from services_event_types import ticked
    eid = str(event.get('id') or '')
    links = []
    if has_tool(event, 'submissions') and is_lead:
        links.append({'label': 'Submission page', 'href': f'/hackathon/{eid}', 'icon': 'fa-upload'})
    elif is_lead and ticked(event, 'problems'):   # problems to read and pick, nothing to send in (UPG-583)
        links.append({'label': 'Problem statements', 'href': f'/hackathon/{eid}', 'icon': 'fa-lightbulb'})
    test = part(event, 'test')
    if has_tool(event, 'test') and (test.get('settings') or {}).get('published'):
        links.append({'label': 'Online test', 'href': f'/tech/{eid}/test', 'icon': 'fa-list-check'})
    board = part(event, 'challenges')
    if has_tool(event, 'challenges') and any(c.get('released') for c in board.get('items') or []):
        links.append({'label': 'Challenges', 'href': f'/tech/{eid}/challenges', 'icon': 'fa-flag-checkered'})
    return links


def public_links(event: dict) -> List[dict]:
    """Boards anyone can watch (projector, phones in the hall)."""
    eid = str(event.get('id') or '')
    links = []
    board = part(event, 'challenges')
    settings = board.get('settings') or {}
    if board.get('items') and settings.get('scoreboard_public', True) and not hidden(event, 'challenges'):
        links.append({'label': 'Live scoreboard', 'href': f'/tech/{eid}/scoreboard', 'icon': 'fa-ranking-star'})
    if part(event, 'quizmaster').get('teams') and not hidden(event, 'quizmaster'):
        links.append({'label': 'Stage scoreboard', 'href': f'/tech/{eid}/stage/board', 'icon': 'fa-tv'})
    return links


# ── Scores from a contest platform (UPG-612) ────────────────────────────────

def parse_import(text: str, regs: List[Tuple[str, dict]]) -> Tuple[Dict[str, float], List[str]]:
    """Lines of "email or team name, score" (comma, tab or semicolon; a header
    line is skipped) → ({reg_id: score}, [problems]). An email matches a lead
    or member; a name matches a team or lead name, ignoring case. A team named
    twice keeps its higher score."""
    by_email, by_name = {}, {}
    for rid, reg in regs:
        for e in emails_of(reg):
            by_email.setdefault(e, rid)
        for n in (reg.get('team_name'), reg.get('lead_name')):
            if str(n or '').strip():
                by_name.setdefault(str(n).strip().lower(), rid)
    scores: Dict[str, float] = {}
    problems: List[str] = []
    for no, raw in enumerate(str(text or '').splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        sep = '\t' if '\t' in line else (';' if ';' in line else ',')
        cells = [c.strip().strip('"') for c in line.split(sep)]
        if len(cells) < 2:
            problems.append(f"Line {no}: needs a name or email and a score.")
            continue
        who, value = cells[0], cells[-1]
        try:
            score = float(value)
        except ValueError:
            if no == 1:
                continue   # a header row
            problems.append(f"Line {no}: “{value[:30]}” isn't a number.")
            continue
        if score < 0 or score > 100000:
            problems.append(f"Line {no}: the score must be between 0 and 100000.")
            continue
        rid = by_email.get(who.lower()) or by_name.get(who.lower())
        if not rid:
            problems.append(f"Line {no}: no registered team or person matches “{who[:60]}”.")
            continue
        scores[rid] = max(score, scores.get(rid, score))
    return scores, problems
