"""
services_timetable.py — "Plan a timetable without clashes" (UPG-629): what
really clashes in an event's schedule, and a time that is free.

Everything shown is counted from what the portal holds: rooms needed twice
(the run sheet's own check), rooms another event uses at that time, and this
event's students who are also registered for another event at the same time.
Nothing is changed here; the organiser changes the schedule in its editor.
"""
from typing import Dict, List, Optional, Tuple

import services_runsheet as runsheet
from services_sessions import dated
from services_workflow import LIVE_STATUSES

DAY_START, DAY_END, STEP = 8 * 60, 21 * 60, 15   # suggested times: 8 am to 9 pm, on the quarter hour
NO_END = 120                                     # an event saved without an end holds two hours, as a room booking does


def _clock(minutes: int) -> str:
    return f'{minutes // 60:02d}:{minutes % 60:02d}'


def _days(event: dict) -> Tuple[str, str]:
    first = str(event.get('date') or '')[:10]
    return first, max(first, str(event.get('end_date') or '')[:10])


def _hours(event: dict) -> Optional[Tuple[int, int]]:
    start = runsheet.minutes(event.get('time'))
    if start is None:
        return None
    end = runsheet.minutes(event.get('end_time'))
    return start, end if end is not None and end > start else start + NO_END


def same_time(a: dict, b: dict) -> bool:
    """Both events on at once. Events longer than a day, and events without a
    time, are compared by their days."""
    (a1, a2), (b1, b2) = _days(a), _days(b)
    if not a1 or not b1 or a1 > b2 or b1 > a2:
        return False
    ha, hb = _hours(a), _hours(b)
    if a1 != a2 or b1 != b2 or not ha or not hb:
        return True
    return ha[0] < hb[1] and hb[0] < ha[1]


def _registered(db, event_id: str) -> set:
    from services_tech import active_regs, emails_of
    return {email for _, reg in active_regs(db, event_id, held=True) for email in emails_of(reg)}


def student_clashes(db, event_id: str, event: dict) -> Tuple[List[Dict], int, int]:
    """`(events, students, registered)`: the live events on at the same time
    with students of this one, how many different students that is, and how
    many people this event has."""
    here = _registered(db, event_id)
    if not here or not _days(event)[0]:
        return [], 0, len(here)
    from services_event_types import is_listed
    rows, both = [], set()
    for doc in db.collection('events').where('status', 'in', list(LIVE_STATUSES)).stream():
        other = doc.to_dict() or {}
        if str(doc.id) == str(event_id) or not same_time(event, other):
            continue
        shared = here & _registered(db, doc.id)
        if shared:
            both |= shared
            first, last = _days(other)
            rows.append({'title': other.get('title') if is_listed(other) else "Another event that isn't public",
                         'day': first if first == last else f'{first} to {last}',
                         'time': str(other.get('time') or ''), 'students': len(shared)})
    rows.sort(key=lambda r: -r['students'])
    return rows, len(both), len(here)


def _free_start(length: int, start: int, taken: List[Tuple[int, int]]) -> Optional[int]:
    """The nearest start with room for `length` minutes, later ones first."""
    def fits(at):
        return DAY_START <= at and at + length <= DAY_END and all(at >= b or at + length <= a for a, b in taken)
    on_grid = start - start % STEP
    later = next((t for t in range(on_grid + STEP, DAY_END, STEP) if fits(t)), None)
    return later if later is not None else next((t for t in range(on_grid, DAY_START - 1, -STEP) if fits(t)), None)


def plan(db, event_id: str, event: dict) -> dict:
    agenda = [dict(i, id=str(i.get('id') or f'row{n}')) for n, i in enumerate(dated(event)) if i.get('title')]
    agenda.sort(key=lambda i: (not i.get('day'), i.get('day') or 0,
                               runsheet.minutes(i.get('time')) is None, runsheet.minutes(i.get('time')) or 0))
    one_day = not runsheet.multi_day(event)
    problems, warnings = runsheet.check(agenda, runsheet.staff_fields(db, event_id), one_day=one_day)
    outside = runsheet.elsewhere(db, event_id, event, agenda)
    clashes = problems + warnings + outside
    notes: Dict[str, List[str]] = {}
    for clash in clashes:
        for sid in clash['ids']:
            notes.setdefault(sid, []).append(clash['message'])
    if problems or outside:                          # both are certain: the day is known
        _suggest(agenda, problems, outside, runsheet.rooms_elsewhere(db, event_id, [i['on'] for i in agenda if i.get('on')]))
    events, students, registered = student_clashes(db, event_id, event)
    return {'items': [dict(i, notes=notes.get(i['id'], []), when=runsheet._when(i)) for i in agenda],
            'clashes': len(clashes), 'no_clash': sum(1 for i in agenda if i['id'] not in notes),
            'events': events, 'students': students, 'registered': registered,
            'no_days': not one_day and any(not i.get('day') for i in agenda)}


def _suggest(agenda: List[dict], problems: List[dict], outside: List[dict], others: List[dict]) -> None:
    """Give each item whose room is taken a time when it is free that day. Of two
    items of this event the later one moves; a suggested item counts as moved.
    An item without a day may be on that day, so its time is kept clear too."""
    by_id = {i['id']: i for i in agenda}
    at = {i['id']: runsheet._span(i) for i in agenda if runsheet.status_of(i) != 'cancelled'}
    moving = [c['ids'][-1] for c in problems if len(c['ids']) == 2] + [c['ids'][0] for c in outside]
    for sid in dict.fromkeys(moving):
        item, span = by_id[sid], at.get(sid)
        if not span:
            continue
        room, on = runsheet._room(item), item.get('on')
        taken = [s for other, s in at.items() if other != sid and s and runsheet._room(by_id[other]) == room
                 and by_id[other].get('on') in (on, None)]
        taken += [s for s in (runsheet._span(o) for o in others if runsheet._room(o) == room and o['on'] == on) if s]
        length = max(span[1] - span[0], STEP)
        start = _free_start(length, span[0], [(a, max(b, a + STEP)) for a, b in taken])
        if start is not None:
            at[sid] = (start, start + length)
            item['free'] = f"{_clock(start)}–{_clock(start + length)}"
