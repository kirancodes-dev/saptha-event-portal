"""
services_tech_quizmaster.py — stage scoring for quiz finals, robotics runs or
any on-stage round (UPG-609).

A quizmaster (the SPOC or an assigned coordinator) picks the finalist teams
from the event's active registrations, then taps points per team per question
from a phone or laptop, with undo. A public projector board shows the live
totals; at the end the totals can become the event's scores (UPG-612).

Everything lives in event['tech']['quizmaster']:

    teams         [reg_id, ...]  finalists in seat order (2 to 12)
    names         {reg_id: team name when set up}  (so the board needs no lookups)
    labels        {reg_id: short name override}     (optional)
    rounds        [round name, ...]                 (default ['Round 1'])
    current_round index into rounds
    buttons       [point value, ...]                (default [10, 5, -5, -10])
    log           [{id, reg_id, points, round, note, at, by}, ...]
    status        'setup' | 'live' | 'finished'
    title         optional heading for the board
"""
from __future__ import annotations

import re
import uuid
from typing import Dict, Iterable, List, Optional

from services_tech import active_regs, iso, now, part, push_scores, rank_rows, save_part, team_name

PART = 'quizmaster'
DEFAULT_BUTTONS = [10, 5, -5, -10]
DEFAULT_ROUNDS = ['Round 1']
MIN_TEAMS, MAX_TEAMS = 2, 12
POINT_LIMIT = 1000
MAX_BUTTONS = 8
MAX_ROUNDS = 20
NAME_LEN = 60
LABEL_LEN = 24
NOTE_LEN = 120


class StageError(ValueError):
    """A stage-scoring step that cannot be done; the message is for the scorer."""


# ── Reading the state ───────────────────────────────────────────────────────

def state(event: dict) -> dict:
    """The stage part of the event with every field filled in."""
    s = part(event, PART)
    rounds = [str(r) for r in (s.get('rounds') or []) if str(r).strip()] or list(DEFAULT_ROUNDS)
    try:
        current = int(s.get('current_round') or 0)
    except (TypeError, ValueError):
        current = 0
    return {
        'teams': [str(t) for t in (s.get('teams') or [])],
        'names': dict(s.get('names') or {}),
        'labels': dict(s.get('labels') or {}),
        'rounds': rounds,
        'current_round': min(max(current, 0), len(rounds) - 1),
        'buttons': [int(b) for b in (s.get('buttons') or DEFAULT_BUTTONS)],
        'log': [dict(e) for e in (s.get('log') or []) if isinstance(e, dict)],
        'status': s.get('status') if s.get('status') in ('setup', 'live', 'finished') else 'setup',
        'title': str(s.get('title') or ''),
    }


def display_name(s: dict, reg_id: str) -> str:
    return (str(s['labels'].get(reg_id) or '').strip() or str(s['names'].get(reg_id) or '').strip()
            or 'Team')


def round_name(s: dict) -> str:
    return s['rounds'][s['current_round']]


# ── Parsing the setup form ──────────────────────────────────────────────────

def parse_points(value) -> int:
    """A non-zero whole number within ±POINT_LIMIT, or StageError."""
    text = str(value if value is not None else '').strip()
    if not re.fullmatch(r'[+-]?\d+', text):
        raise StageError("Points must be a whole number, such as 10 or -5.")
    points = int(text)
    if points == 0:
        raise StageError("Points can't be zero.")
    if abs(points) > POINT_LIMIT:
        raise StageError(f"Points must be between -{POINT_LIMIT} and {POINT_LIMIT}.")
    return points


def parse_buttons(text) -> List[int]:
    """'20, 10, -10' → [20, 10, -10]; blank → the defaults."""
    parts = [p for p in re.split(r'[\s,;]+', str(text or '').strip()) if p]
    if not parts:
        return list(DEFAULT_BUTTONS)
    out: List[int] = []
    for p in parts:
        try:
            value = parse_points(p)
        except StageError as exc:
            raise StageError(f"Button '{p[:12]}': {exc}") from None
        if value not in out:
            out.append(value)
    if len(out) > MAX_BUTTONS:
        raise StageError(f"Use at most {MAX_BUTTONS} point buttons.")
    return out


def parse_rounds(text) -> List[str]:
    """One round name per line; blank → ['Round 1']."""
    names = [line.strip()[:NAME_LEN] for line in str(text or '').splitlines() if line.strip()]
    if len(names) > MAX_ROUNDS:
        raise StageError(f"Use at most {MAX_ROUNDS} rounds.")
    return names or list(DEFAULT_ROUNDS)


# ── Steps ───────────────────────────────────────────────────────────────────

def _resolve(rid, known) -> Optional[str]:
    """`rid` as one of `known` ids. The SQL adapter stores a non-UUID document
    id as its uuid5, so a caller may hold either form."""
    rid = str(rid or '').strip()
    if not rid:
        return None
    if rid in known:
        return rid
    try:
        from db_adapter import to_uuid
        alt = str(to_uuid(rid))
    except Exception:
        return None
    return alt if alt in known else None


def _save(db, event_id: str, event: dict, s: dict) -> dict:
    save_part(db, event_id, event, PART, s)
    return s


def setup(db, event_id: str, event: dict, team_ids: Iterable[str], rounds_text='', buttons_text='',
          title: str = '', labels: Optional[Dict[str, str]] = None, by: str = '') -> dict:
    """Choose the finalists (in seat order) and start scoring."""
    s = state(event)
    if s['status'] != 'setup':
        raise StageError("Scoring has already started. Finish or clear the scores before changing the teams.")
    regs = dict(active_regs(db, event_id))
    chosen: List[str] = []
    for raw in team_ids or []:
        if not str(raw or '').strip():
            continue
        rid = _resolve(raw, regs)
        if rid is None:
            raise StageError("One of the chosen teams isn't an active registration of this event.")
        if rid not in chosen:
            chosen.append(rid)
    if len(chosen) < MIN_TEAMS:
        raise StageError(f"Choose at least {MIN_TEAMS} finalist teams.")
    if len(chosen) > MAX_TEAMS:
        raise StageError(f"Choose at most {MAX_TEAMS} finalist teams.")
    rounds = parse_rounds(rounds_text)
    buttons = parse_buttons(buttons_text)
    clean_labels = {}
    for raw, label in (labels or {}).items():
        rid = _resolve(raw, chosen)
        label = str(label or '').strip()[:LABEL_LEN]
        if rid and label:
            clean_labels[rid] = label
    s.update({
        'teams': chosen,
        'names': {rid: team_name(regs[rid]) for rid in chosen},
        'labels': clean_labels,
        'rounds': rounds,
        'current_round': 0,
        'buttons': buttons,
        'log': [],
        'status': 'live',
        'title': str(title or '').strip()[:NAME_LEN],
        'set_up_by': by,
        'set_up_at': iso(now()),
    })
    return _save(db, event_id, event, s)


def back_to_setup(db, event_id: str, event: dict, by: str = '') -> dict:
    """Change the finalists before any points are given."""
    s = state(event)
    if s['log']:
        raise StageError("Points have been given already; undo them all before changing the teams.")
    s['status'] = 'setup'
    return _save(db, event_id, event, s)


def _require_live(s: dict) -> None:
    if s['status'] == 'finished':
        raise StageError("Scoring is finished. Reopen it to change the scores.")
    if s['status'] != 'live':
        raise StageError("Choose the finalist teams first.")


def add_points(db, event_id: str, event: dict, reg_id, points, by: str, note: str = '') -> dict:
    """Give (or take away) points from one finalist in the current round."""
    s = state(event)
    _require_live(s)
    reg_id = _resolve(reg_id, s['teams'])
    if reg_id is None:
        raise StageError("That team isn't one of the finalists.")
    value = parse_points(points)
    entry = {'id': uuid.uuid4().hex[:8], 'reg_id': reg_id, 'points': value,
             'round': s['current_round'], 'note': str(note or '').strip()[:NOTE_LEN],
             'at': iso(now()), 'by': str(by or '')}
    s['log'].append(entry)
    _save(db, event_id, event, s)
    return entry


def undo(db, event_id: str, event: dict, by: str = '') -> dict:
    """Take back the last points given (whichever team they went to)."""
    s = state(event)
    _require_live(s)
    if not s['log']:
        raise StageError("There is nothing to undo.")
    entry = s['log'].pop()
    _save(db, event_id, event, s)
    return entry


def set_round(db, event_id: str, event: dict, index, by: str = '', new_name: str = '') -> dict:
    """Move to another round, or add a round by name and move to it."""
    s = state(event)
    if s['status'] == 'setup':
        raise StageError("Choose the finalist teams first.")
    new_name = str(new_name or '').strip()[:NAME_LEN]
    if new_name:
        if len(s['rounds']) >= MAX_ROUNDS:
            raise StageError(f"Use at most {MAX_ROUNDS} rounds.")
        s['rounds'].append(new_name)
        s['current_round'] = len(s['rounds']) - 1
    else:
        try:
            i = int(str(index).strip())
        except (TypeError, ValueError):
            raise StageError("Choose a round.") from None
        if not 0 <= i < len(s['rounds']):
            raise StageError("Choose a round.")
        s['current_round'] = i
    return _save(db, event_id, event, s)


def finish(db, event_id: str, event: dict, by: str = '') -> dict:
    s = state(event)
    _require_live(s)
    s['status'] = 'finished'
    s['finished_at'] = iso(now())
    s['finished_by'] = by
    return _save(db, event_id, event, s)


def reopen(db, event_id: str, event: dict, by: str = '') -> dict:
    s = state(event)
    if s['status'] != 'finished':
        raise StageError("Scoring isn't finished.")
    s['status'] = 'live'
    return _save(db, event_id, event, s)


# ── Totals ──────────────────────────────────────────────────────────────────

def totals(event: dict) -> List[dict]:
    """One row per finalist: {reg_id, team, total, per_round, rank, seat},
    highest total first; equal totals share a rank (seat order between them)."""
    s = state(event)
    n = len(s['rounds'])
    rows = {rid: {'reg_id': rid, 'team': display_name(s, rid), 'total': 0, 'per_round': [0] * n,
                  'seat': i + 1}
            for i, rid in enumerate(s['teams'])}
    for e in s['log']:
        row = rows.get(str(e.get('reg_id')))
        if row is None:
            continue
        try:
            pts = int(e.get('points') or 0)
            r = int(e.get('round') or 0)
        except (TypeError, ValueError):
            continue
        row['total'] += pts
        if 0 <= r < n:
            row['per_round'][r] += pts
    return rank_rows(list(rows.values()), key=lambda r: (-r['total'],))


def recent(event: dict, limit: int = 15) -> List[dict]:
    """The last `limit` log lines, newest first, with team and round names."""
    s = state(event)
    out = []
    for e in reversed(s['log'][-limit:]):
        try:
            r = int(e.get('round') or 0)
        except (TypeError, ValueError):
            r = 0
        out.append(dict(e, team=display_name(s, str(e.get('reg_id'))),
                        round_name=s['rounds'][r] if 0 <= r < len(s['rounds']) else ''))
    return out


def podium(rows: List[dict]) -> List[dict]:
    return [r for r in rows if r['rank'] <= 3]


def board(event: dict) -> dict:
    """What the public board shows: team names and totals only."""
    s = state(event)
    return {'status': s['status'], 'round': round_name(s) if s['teams'] else '', 'title': s['title'],
            'rows': [{'team': r['team'], 'total': r['total'], 'rank': r['rank']} for r in totals(event)]}


def push(db, event_id: str, event: dict, by: str = '') -> int:
    """Store each finalist's total as its 'tech-stage-score' (UPG-612)."""
    s = state(event)
    if not s['teams'] or s['status'] == 'setup':
        raise StageError("Choose the finalist teams first.")
    return push_scores(db, event_id, event, PART, {r['reg_id']: r['total'] for r in totals(event)}, by)
