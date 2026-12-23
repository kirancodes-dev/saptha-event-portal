"""
services_leaderboard.py — one ranking for every leaderboard (UPG-84).

The projector board, the live board, the judges' board, the SPOC's results,
the AI report and results publishing all rank through `rank()`, so a team has
the same score and place everywhere:

- A judge's score is `total` (judge panel) or `final_score` (evaluation engine).
- A team's score is the average over the judges who scored it, to 2 decimals.
- A cultural act's time penalty comes off that average, and is named beside it (UPG-712).
- Equal scores share a place (1, 2, 2, 4); within a tie the order follows the
  innovation, impact, clarity and presentation criteria, then the team name.
- Eliminated and cancelled registrations are left out.
"""
from typing import Optional

import services_rooms
from services_registration_state import entrant, people_count, taking_part

TIEBREAK_CRITERIA = ('innovation', 'impact', 'clarity', 'presentation')


def judge_score(entry) -> Optional[float]:
    """One judge's score for a team, whichever way it was stored."""
    if isinstance(entry, (int, float)) and not isinstance(entry, bool):
        return float(entry)
    if not isinstance(entry, dict):
        return None
    # raw_total: the judge's marks added up (UPG-309); `total` is their average per criterion
    for key in ('raw_total', 'total', 'final_score', 'score'):
        value = entry.get(key)
        if value in (None, ''):
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None


def score_of(reg: dict) -> tuple:
    """(average score or None, number of judges who scored)."""
    values = [v for v in (judge_score(e) for e in (reg.get('scores') or {}).values()) if v is not None]
    if not values:
        return None, 0
    average = round(sum(values) / len(values), 2)
    penalty = penalty_of(reg)
    if penalty:   # a cultural act's time penalty (UPG-600) comes off its average
        average = round(max(average - penalty, 0.0), 2)
    return average, len(values)


def penalty_of(reg: dict) -> float:
    """Points taken off a registration's score (a cultural act over its time, UPG-600); 0 if none."""
    try:
        value = float(reg.get('penalty') or 0)
    except (TypeError, ValueError):
        return 0.0
    return value if value > 0 else 0.0


def penalty_text(points) -> str:
    """What was taken off, beside every total it was taken off (UPG-712); '' when nothing was."""
    return f"{points:g} point{'' if points == 1 else 's'} off for time" if points else ''


def _criteria(reg: dict) -> dict:
    """Average per criterion (lower-cased) across judges."""
    sums: dict = {}
    for entry in (reg.get('scores') or {}).values():
        if not isinstance(entry, dict):
            continue
        detail = entry.get('details') or entry.get('breakdown') or entry.get('raw_scores') or {}
        if not isinstance(detail, dict):
            continue
        for name, value in detail.items():
            if isinstance(value, dict):
                value = value.get('score', value.get('value', value.get('raw')))
            try:
                number = float(value)   # first: a bad value must not leave an empty list behind
            except (TypeError, ValueError):
                continue
            sums.setdefault(str(name).lower(), []).append(number)
    return {k: sum(v) / len(v) for k, v in sums.items() if v}


def score_text(score) -> str:
    """How a score is shown on every board: up to 2 decimals, no trailing zeros."""
    if score is None:
        return '—'
    return f"{score:.2f}".rstrip('0').rstrip('.')


def _excluded(reg: dict) -> bool:
    return bool(reg.get('is_eliminated')) or not taking_part(reg)


def rank(regs, *, include_unscored: bool = False) -> list:
    """Ranked rows. `regs` are registration dicts carrying their `id`.
    Unscored teams come last with no rank when `include_unscored` is set."""
    rows = []
    for reg in regs:
        if _excluded(reg):
            continue
        score, judges = score_of(reg)
        if score is None and not include_unscored:
            continue
        name, lead_name = entrant(reg, '—'), (reg.get('lead_name') or '').strip()
        rows.append({
            'id': str(reg.get('id') or ''),
            'team': name,
            'team_name': name,
            'lead_name': lead_name,
            'lead_email': reg.get('lead_email') or '',
            'members': len(reg.get('members') or []),
            'people': people_count(reg),           # the lead counted once (UPG-697)
            'room': services_rooms.on_site(reg),   # not when sent by email only (UPG-306)
            'round': int(reg.get('current_round') or 1),
            'attended': reg.get('attendance') == 'Present',
            'score': score,
            'judges': judges,
            'score_text': score_text(score),
            'penalty_text': penalty_text(penalty_of(reg)) if score is not None else '',
            '_criteria': _criteria(reg),
        })
    rows.sort(key=lambda r: (
        r['score'] is None,
        -(r['score'] or 0),
        tuple(-r['_criteria'].get(c, 0) for c in TIEBREAK_CRITERIA),
        r['team'].lower(),
    ))
    place, previous = 0, None
    for i, row in enumerate(rows, 1):
        del row['_criteria']
        if row['score'] is None:
            row['rank'], row['tied'] = None, False
            continue
        if row['score'] != previous:
            place, previous = i, row['score']
        row['rank'] = place
    scored = [r for r in rows if r['rank'] is not None]
    counts: dict = {}
    for row in scored:
        counts[row['rank']] = counts.get(row['rank'], 0) + 1
    for row in scored:
        row['tied'] = counts[row['rank']] > 1
    return rows


def for_event(db, event_id: str, *, include_unscored: bool = False) -> list:
    """`rank()` over an event's registrations."""
    regs = []
    for doc in db.collection('registrations').where('event_id', '==', event_id).stream():
        d = doc.to_dict() or {}
        d['id'] = doc.id
        regs.append(d)
    try:
        ev = db.collection('events').document(event_id).get()
        event = (ev.to_dict() or {}) if ev.exists else {}
    except Exception:
        event = {}
    if event.get('tournament'):
        rows = _tournament_rows(regs, event['tournament'])
        if rows is not None:
            return rows
    if (event.get('chess') or {}).get('players'):
        rows = _chess_rows(regs, event['chess'])
        if rows is not None:
            return rows
    return rank(regs, include_unscored=include_unscored)


# Why publishing now would give nobody a place, by how the event is decided: (the page's tick, the refusal)
NO_PLACES = {
    'marks': ("Nobody has a mark yet. Publish without a ranking.",
              "Nobody has a mark yet, so there is no ranking. Tick the box to publish without one."),
    'chess': ("The last round isn't finished. Publish without places.",
              "The last round isn't finished, so nobody has a place yet. Tick the box to publish without places."),
    'athletics': ("No final has its marks yet. Publish without medals.",
                  "No final has its marks yet, so there are no medals. Tick the box to publish without them."),
}


def no_places(event, regs) -> str:
    """'marks', 'chess' or 'athletics' when publishing now would place nobody
    (UPG-710, UPG-742); '' when somebody has a place. `regs` are registration dicts.
    A tournament refuses by itself while its places aren't known."""
    import services_athletics
    import services_chess
    event = event or {}
    if event.get('tournament') or anyone_marked(regs):
        return ''
    if (event.get('chess') or {}).get('players'):
        return '' if services_chess.places(event['chess']) else 'chess'
    if (event.get('athletics') or {}).get('disciplines'):
        return '' if services_athletics.winners(event['athletics']) else 'athletics'
    return 'marks'


def anyone_marked(regs) -> bool:
    """Whether anyone still taking part has a mark. `regs` are registration dicts."""
    return any(score_of(reg)[0] is not None for reg in regs if not _excluded(reg))


def needs_tick(db, event_id: str, form) -> str:
    """Publishing with nobody placed waits for the form's tick (UPG-710): what
    to tell whoever pressed it, '' when the results can go out."""
    if form.get('no_marks') == 'yes':
        return ''
    event = db.collection('events').document(event_id).get().to_dict() or {}
    why = no_places(event, [d.to_dict() or {} for d in
                            db.collection('registrations').where('event_id', '==', event_id).stream()])
    return NO_PLACES[why][1] if why else ''


def played_places(db, event_id: str, event: dict) -> dict:
    """Registration id -> place in an event decided by playing: a tournament, a
    chess event, or the best medal of each athlete at a meet (UPG-743); {} for
    any other event, or before its places are known."""
    import services_athletics
    if event.get('tournament') or (event.get('chess') or {}).get('players'):
        return {row['id']: row['rank'] for row in for_event(db, event_id) if row['rank'] is not None}
    best: dict = {}
    for disc in services_athletics.winners(event.get('athletics') or {}):
        for medal in disc['medals']:
            best[medal['id']] = min(medal['place'], best.get(medal['id'], medal['place']))
    return best


def save_places(db, event_id: str) -> int:
    """Write the event's places on its registrations; how many changed (UPG-742)."""
    changed = 0
    for row in for_event(db, event_id):
        ref = db.collection('registrations').document(row['id'])
        if (ref.get().to_dict() or {}).get('final_rank') != row['rank']:
            ref.update({'final_rank': row['rank']})
            changed += 1
    return changed


PLACE_TEXT = {1: 'Winner', 2: 'Runner-up', 3: 'Third place'}


def _tournament_rows(regs, tournament: dict):
    """A sports tournament is ranked by its matches, not by judges: the
    podium of a finished knockout (champion, final's loser, third-place
    winner) or the full table of a finished league. None while it's still
    being played, so the boards keep saying it isn't decided yet."""
    import services_sports
    places = services_sports.podium(tournament)
    if not places.get('first'):
        return None
    order = {}
    if tournament.get('format') == 'league':
        for i, row in enumerate(services_sports.standings(tournament), 1):
            order[str(row['id'])] = i
    else:
        for place, key in ((1, 'first'), (2, 'second'), (3, 'third')):
            if places.get(key):
                order[str(places[key])] = place
    return _by_place(regs, order)


def _chess_rows(regs, chess: dict):
    """A chess event is ranked by its final standings, with the points as the
    score (UPG-742). None until the last round is played."""
    import services_chess
    if not services_chess.finished(chess):
        return None
    table = {str(row['id']): row for row in services_chess.standings(chess)}
    rows = _by_place(regs, {pid: row['place'] for pid, row in table.items()})
    shared = [row['rank'] for row in rows]
    for row in rows:
        if row['rank'] is not None:
            points = table[row['id']]['points']
            row['score'] = float(points)
            row['score_text'] = f"{services_chess.show_points(points)} point{'' if points in (0.5, 1) else 's'}"
            row['tied'] = shared.count(row['rank']) > 1
    return rows


def _by_place(regs, order: dict) -> list:
    """The rows of `rank()`, placed by `order` (registration id -> place) instead of by marks."""
    rows = rank(regs, include_unscored=True)
    for row in rows:
        row['rank'] = order.get(row['id'])
        row['tied'], row['penalty_text'] = False, ''
        if row['rank'] is not None:
            # Boards do arithmetic on the score: a placed team gets one that
            # orders like its place (the champion highest); the text says the place
            row['score'] = float(len(order) - row['rank'] + 1)
            row['score_text'] = PLACE_TEXT.get(row['rank'], f"{row['rank']}th")
        else:
            row['score'], row['score_text'] = None, score_text(None)
    rows.sort(key=lambda r: (r['rank'] is None, r['rank'] or 0, r['team'].lower()))
    return rows


def podium(rows: list) -> list:
    """Everyone placed 1st to 3rd (more than three when places are shared)."""
    return [r for r in rows if r['rank'] is not None and r['rank'] <= 3]


# ── Who may see an event's leaderboard (UPG-300) ────────────────────────────
# A leaderboard is hidden from the public until the event's organiser turns it
# on; an event that never said is hidden. The event's staff (its organiser,
# coordinators and judges, and the Super Admin) always see it.

HIDDEN_MESSAGE = "The leaderboard isn't public yet. The organiser opens it when the scores are ready."
STAFF_PERMISSIONS = ('edit_event', 'publish_results', 'score', 'manage_registrations')


def is_public(event) -> bool:
    return (event or {}).get('leaderboard_public') is True


def is_staff(event, user=None, db=None) -> bool:
    """The event's staff: anyone who may edit it, publish its results, score
    it or manage its registrations."""
    from services_permission import can
    if user is None:
        from flask import has_request_context, session
        if not has_request_context():
            return False
        user = session
    target = dict(event or {})
    return any(can(user, permission, target, db=db) for permission in STAFF_PERMISSIONS)


def may_see(event, user=None, db=None) -> bool:
    return is_public(event) or is_staff(event, user, db)


def set_public(db, event_id: str, public: bool, by: str = '') -> None:
    import datetime
    db.collection('events').document(event_id).update({
        'leaderboard_public': bool(public),
        'leaderboard_public_changed_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'leaderboard_public_changed_by': by,
    })
