"""
services_event_stages.py — a custom event's own stages (UPG-584).

A custom event isn't a hackathon, a talk or a tournament, so its SPOC lists its
stages: a name and a date for each, with a time if it matters ("Auditions,
12 Jan", "Final, 20 Jan 16:00"). They are saved on the event as `plan`, in the
SPOC's order, and shown on the event page, the student's page and the console.

Where the event stands comes from the dates, in India's time: the last stage
that has begun is the current one, those before it are done. Nothing has to be
pressed on the day, and a delay is a changed date.

    parse(raw, errors)        the form's JSON -> the stages to save
    stages(event, now)        [{id, name, when, state}], state done/current/upcoming
    current(event, now)       (the current stage or None, the next one or None)
"""
from __future__ import annotations

import datetime
import json
import re
from typing import Any, List, Optional, Tuple

MAX_STAGES = 15
NAME_LENGTH = 60
_TIME = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def _now() -> datetime.datetime:
    return datetime.datetime.now(IST)


def _begins(stage: dict) -> Optional[datetime.datetime]:
    try:
        day = datetime.date.fromisoformat(str(stage.get('date') or '')[:10])
    except ValueError:
        return None
    clock = str(stage.get('time') or '')
    hour, minute = (int(clock[:2]), int(clock[3:])) if _TIME.match(clock) else (0, 0)
    return datetime.datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST)


def parse(raw: Any, errors: List[str]) -> List[dict]:
    """The stages to save, from the form's JSON list. Each needs a name and a
    date, and they run forward in time; what is wrong is added to `errors`."""
    try:
        given = json.loads(raw or '[]') if isinstance(raw, (str, bytes)) else raw
    except ValueError:
        given = None
    if not isinstance(given, list):
        errors.append("The event's stages couldn't be read. Add them again.")
        return []
    out: List[dict] = []
    used = set()
    for item in given:
        if not isinstance(item, dict):
            continue
        name = ' '.join(str(item.get('name') or '').split())[:NAME_LENGTH]
        date = str(item.get('date') or '').strip()
        clock = str(item.get('time') or '').strip()
        if not (name or date or clock):   # an empty row
            continue
        if not name:
            errors.append('Give every stage a name.')
            continue
        stage = {'name': name, 'date': date, 'time': clock}
        if clock and not _TIME.match(clock):
            errors.append(f'The time of the stage "{name}" should look like 14:30.')
            stage['time'] = ''
        begins = _begins(stage)
        if begins is None:
            errors.append(f'Choose a date for the stage "{name}".')
            stage['date'] = ''
        key = re.sub(r'[^A-Za-z0-9_-]', '', str(item.get('id') or ''))[:20]
        n = 1
        while not key or key in used:
            key, n = f's{n}', n + 1
        used.add(key)
        out.append(dict(stage, id=key))
    if len(out) > MAX_STAGES:
        errors.append(f'An event can have at most {MAX_STAGES} stages.')
        out = out[:MAX_STAGES]
    for before, after in zip(out, out[1:]):
        a, b = _begins(before), _begins(after)
        if a and b and b < a:
            errors.append(f'The stage "{after["name"]}" is dated before "{before["name"]}". '
                          'Change a date, or put them in order.')
            break
    return out


def saved(event: Optional[dict]) -> List[dict]:
    """The stages as saved. Only a custom event has its own; for any other
    kind they stay saved, unshown."""
    from services_event_types import is_custom
    plan = (event or {}).get('plan')
    if not isinstance(plan, list) or not is_custom(event):
        return []
    return [s for s in plan if isinstance(s, dict) and s.get('name')]


def _when(stage: dict) -> str:
    begins = _begins(stage)
    if begins is None:
        return ''
    text = f"{begins.day} {begins:%b %Y}"
    return f"{text}, {begins:%H:%M}" if stage.get('time') else text


def stages(event: Optional[dict], now: Optional[datetime.datetime] = None) -> List[dict]:
    """Every stage in the SPOC's order with its state. When the event is
    finished they are all done; a cancelled event has no current stage."""
    plan = saved(event)
    status = str((event or {}).get('status') or '').strip().lower()
    finished = status in ('completed', 'certified', 'archived')
    now = now or _now()
    begun = [i for i, s in enumerate(plan) if (b := _begins(s)) is not None and b <= now]
    at = begun[-1] if begun else -1
    out = []
    for i, s in enumerate(plan):
        state = 'done' if finished or i < at else 'current' if i == at else 'upcoming'
        if status == 'cancelled' and state == 'current':
            state = 'done'
        out.append({'id': s.get('id') or f's{i + 1}', 'name': s['name'], 'when': _when(s), 'state': state})
    return out


def current(event: Optional[dict], now: Optional[datetime.datetime] = None) -> Tuple[Optional[dict], Optional[dict]]:
    """(the stage the event is at, the one after it); either can be None."""
    line = stages(event, now)
    here = next((s for s in line if s['state'] == 'current'), None)
    following = next((s for s in line if s['state'] == 'upcoming'), None)
    return here, following
