"""
services_cultural.py — running a cultural competition on the day (UPG-598 to UPG-602).

Dance, music, drama, fashion show, battle of bands and every other discipline
of `cultural_competition` share one stage flow. It is kept on the event as
`stage`:

    {'order_method': 'draw' | 'registration' | 'manual', 'seed': 'a1b2c3',
     'date': '2026-12-20', 'start': '10:00', 'minutes': 6, 'changeover': 2,
     'grace_seconds': 30, 'penalty_per_minute': 2.0,
     'acts': [{'id': <registration id>, 'name': <team or lead name>, 'slot': '10:00',
               'status': 'waiting' | 'on_stage' | 'done' | 'no_show',
               'started_at': iso, 'ended_at': iso, 'seconds': 312, 'overrun': 0}, …],
     'awards': [{'title': 'Best choreography', 'id': <registration id>}, …],
     'awards_public': False}

* The running order comes from a draw of lots (a recorded seed, so the same
  draw can be shown again), from registration order, or by hand; acts
  registered after the order was made join at the end, cancelled ones leave.
* Each act gets a slot: the start time plus its stage time and a changeover.
* Backstage marks an act on stage and done (one act on stage at a time;
  starting the next one finishes the current one), or a no-show. The time on
  stage is measured; going past the event's time limit by more than the grace
  costs `penalty_per_minute` for each started minute, kept on the
  registration as `penalty` and taken off its average judge score on every
  board (services_leaderboard.score_of).
* Each act's lead fills in what they perform (`performance` on the
  registration): title, artist or composer, length, a link to the track, the
  accompanists and props, checked against the time limit.
* Special awards (Best choreography, Best costume, …) name an act each; they
  show on the public line-up once the organiser shows them, and can be given
  as special-mention certificates (services_certificates.award).

A show (a concert, a play) has the same stage, but people register to watch it:
its acts are the performers the organiser types (`details.performers`, one act a
line), never its registrations (UPG-692). `stage_of` is the stage to read.
"""
from __future__ import annotations

import datetime
import hashlib
import math
import random
import re
import secrets
from typing import Optional

from services_registration_state import people_count, taking_part

STATUSES = ('waiting', 'on_stage', 'done', 'no_show')
STATUS_NAMES = {'waiting': 'Waiting', 'on_stage': 'On stage', 'done': 'Performed', 'no_show': 'No-show'}
ORDER_METHODS = {'draw': 'Draw of lots', 'registration': 'Registration order', 'manual': 'By hand'}
MAX_ACTS = 300
MAX_PERFORMERS_TEXT = 2000      # as the wizard keeps of a detail field
SUGGESTED_AWARDS = ('Best choreography', 'Best costume', 'Best vocalist', 'Best instrumentalist',
                    'Best actor', 'Best actress', 'Best script', 'Best direction', 'Best stage presence',
                    "Audience's choice", 'Best newcomer')
PERFORMANCE_FIELDS = ('title', 'artist', 'language', 'minutes', 'track_link', 'accompanists', 'props', 'notes')


class StageError(ValueError):
    """Shown to the organiser or performer as it is."""


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _iso(when: datetime.datetime) -> str:
    return when.astimezone(datetime.timezone.utc).isoformat(timespec='seconds')


def _parse(value) -> Optional[datetime.datetime]:
    if not value:
        return None
    try:
        when = datetime.datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)


def _number(value, default=0.0, low=0.0, high=1e6) -> float:
    try:
        n = float(str(value).strip())
    except (TypeError, ValueError):
        return default
    if math.isnan(n) or math.isinf(n):
        return default
    return min(max(n, low), high)


def is_cultural(event: dict) -> bool:
    """Whether the stage tools apply: the SPOC's tick (UPG-582), else a cultural
    competition or an event that already has a stage."""
    from services_event_types import ticked
    on = ticked(event, 'cultural')
    if on is not None:
        return on
    return str((event or {}).get('event_type') or '') == 'cultural_competition' or bool((event or {}).get('stage'))


def time_limit_seconds(event: dict) -> int:
    """The event's time on stage per act (the wizard's `time_limit_minutes`), 0 if none."""
    minutes = _number(((event or {}).get('details') or {}).get('time_limit_minutes'), 0, 0, 600)
    return int(minutes * 60)


def discipline(event: dict) -> str:
    return str(((event or {}).get('details') or {}).get('discipline') or '').strip()


# ── Performers ──────────────────────────────────────────────────────────────

def display_name(reg: dict, reg_id: str = '') -> str:
    team = reg.get('team_name')
    return str(team if team not in (None, '', 'Individual') else (reg.get('lead_name') or reg_id))


def performers(db, event_id: str) -> list:
    """[{'id', 'name', 'members', 'people', 'performance', 'registered_at', 'penalty'}] for every
    registration taking part (UPG-661), in registration order."""
    rows = []
    for d in db.collection('registrations').where('event_id', '==', event_id).stream():
        r = d.to_dict() or {}
        if not taking_part(r):
            continue
        members = [m.get('name') for m in (r.get('members') or []) if isinstance(m, dict) and m.get('name')]
        rows.append({'id': d.id, 'name': display_name(r, d.id), 'lead': r.get('lead_name') or '',
                     'members': members, 'people': people_count(r), 'performance': r.get('performance') or {},
                     'registered_at': str(r.get('registered_at') or ''), 'penalty': r.get('penalty') or 0,
                     'attendance': r.get('attendance') or ''})
    return sorted(rows, key=lambda p: (p['registered_at'], p['id']))


def is_show(event: dict) -> bool:
    """People register for a show to watch it (UPG-692)."""
    return str((event or {}).get('event_type') or '') == 'cultural_show'


def typed_performers(event: dict) -> list:
    """A show's acts, as `performers` gives a competition's: one for each line the
    organiser typed. An act's id comes from its name, so it keeps its place and
    times when the list around it changes."""
    rows, seen = [], {}
    for line in str(((event or {}).get('details') or {}).get('performers') or '').splitlines():
        name = ' '.join(line.split())[:150]
        if not name:
            continue
        key = name.casefold()
        seen[key] = seen.get(key, 0) + 1
        rows.append({'id': 'p' + hashlib.sha256(f'{key}|{seen[key]}'.encode()).hexdigest()[:12], 'name': name,
                     'lead': '', 'members': [], 'performance': {}, 'registered_at': '', 'penalty': 0,
                     'attendance': ''})
    return rows


def acts_from(db, event: dict) -> list:
    """Who can be in the event's running order: a show's typed performers, else
    everyone who registered to perform."""
    return typed_performers(event) if is_show(event) else performers(db, event['id'])


def stage_of(event: dict) -> dict:
    """The event's stage. A show's has only the acts the organiser typed: orders
    made before UPG-692 named the people who had registered to watch."""
    stage = (event or {}).get('stage')
    if not isinstance(stage, dict):
        return {}
    if not is_show(event):
        return stage
    typed = {p['id'] for p in typed_performers(event)}
    return dict(stage, acts=[a for a in stage.get('acts') or [] if a.get('id') in typed],
                awards=[w for w in stage.get('awards') or [] if w.get('id') in typed])


def moved_stage(event: dict, updates: dict) -> dict:
    """{'stage': …} when `updates` moves the event to another day: its running
    order moves as many days and keeps its times (UPG-699). {} when the day stays,
    or the running order has no day of its own."""
    stage = (event or {}).get('stage')
    try:
        was, now, day = (datetime.date.fromisoformat(str(d or '')[:10]) for d in (
            event.get('date'), updates.get('date'), stage.get('date')))
    except (AttributeError, ValueError):
        return {}
    return {'stage': dict(stage, date=(day + (now - was)).isoformat())} if now != was else {}


# ── Running order ───────────────────────────────────────────────────────────

def _act(p: dict) -> dict:
    return {'id': p['id'], 'name': p['name'], 'slot': '', 'status': 'waiting'}


def draw(ids: list, seed: str) -> list:
    """The ids in a drawn order: the same seed always gives the same order."""
    out = sorted(ids)
    random.Random(f'saptha-stage-{seed}').shuffle(out)
    return out


def build(performers_: list, method: str, *, seed: str = '', date: str = '', start: str = '',
          minutes=0, changeover=2, old: Optional[dict] = None) -> dict:
    """A new stage: the acts in order (by `method`) with their slots. Settings
    from an `old` stage (penalties, awards) carry over."""
    if method not in ORDER_METHODS:
        raise StageError("Choose how to set the running order: a draw of lots, registration order or by hand.")
    if not performers_:
        raise StageError("No one has registered yet, so there is no running order to make.")
    if len(performers_) > MAX_ACTS:
        raise StageError(f"A running order holds up to {MAX_ACTS} acts.")
    by_id = {p['id']: p for p in performers_}
    ids = [p['id'] for p in performers_]
    seed = seed or ''
    if method == 'draw':
        seed = re.sub(r'[^A-Za-z0-9]', '', seed)[:16] or secrets.token_hex(3)
        ids = draw(ids, seed)
    stage = {k: v for k, v in (old or {}).items() if k in ('grace_seconds', 'penalty_per_minute', 'awards',
                                                           'awards_public')}
    stage.update({'order_method': method, 'seed': seed if method == 'draw' else '',
                  'acts': [_act(by_id[i]) for i in ids]})
    return schedule(stage, date=date, start=start, minutes=minutes, changeover=changeover)


def show_order(event: dict, names: str, *, date: str = '', start: str = '', minutes=0) -> tuple:
    """A show's (performers text, stage) from the organiser's list: the list is the
    order. Acts already in it keep their status and times. Without minutes per
    act the acts are in order, with no time each."""
    lines = [' '.join(line.split()) for line in str(names or '').splitlines()]
    text = '\n'.join(line for line in lines if line)
    if len(text) > MAX_PERFORMERS_TEXT:
        raise StageError(f"That list is too long: keep it under {MAX_PERFORMERS_TEXT} characters.")
    people = typed_performers({'details': {'performers': text}})
    if not people:
        raise StageError("Enter who is performing, one act per line.")
    if len(people) > MAX_ACTS:
        raise StageError(f"A running order holds up to {MAX_ACTS} acts.")
    stage = stage_of(event)
    old = {a['id']: a for a in stage.get('acts') or []}
    acts = [dict(old.get(p['id']) or _act(p), name=p['name']) for p in people]
    timed = _number(minutes, 0, 0, 120) > 0
    return text, schedule(dict(stage, order_method='manual', seed='', acts=acts), date=date,
                          start=start if timed else '', minutes=minutes, changeover=0)


def _clock(text: str) -> Optional[datetime.datetime]:
    m = re.fullmatch(r'\s*(\d{1,2}):(\d{2})\s*', str(text or ''))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return datetime.datetime(2000, 1, 1, int(m.group(1)), int(m.group(2)))


def schedule(stage: dict, *, date: str = '', start: str = '', minutes=0, changeover=2) -> dict:
    """Give every act a slot, from `start`, each `minutes` on stage plus `changeover`.
    With no start time the acts keep their order and have no slots."""
    s = dict(stage)
    minutes = _number(minutes, 0, 0, 120)
    changeover = _number(changeover, 0, 0, 60)
    begin = _clock(start)
    if start and begin is None:
        raise StageError("Enter the start time as HH:MM, for example 10:00.")
    if begin is not None and minutes <= 0:
        raise StageError("Enter how many minutes each act has on stage.")
    s.update({'date': str(date or '')[:10], 'start': begin.strftime('%H:%M') if begin else '',
              'minutes': minutes, 'changeover': changeover})
    acts = []
    clock = begin
    for a in s.get('acts') or []:
        a = dict(a)
        if clock is not None and a.get('status') != 'no_show':
            a['slot'] = clock.strftime('%H:%M')
            clock += datetime.timedelta(minutes=minutes + changeover)
        else:
            a['slot'] = ''
        acts.append(a)
    s['acts'] = acts
    return s


def sync(stage: dict, performers_: list) -> tuple:
    """Bring the order up to date with the registrations: new acts join at the end,
    cancelled ones leave, renamed ones take their new name. Returns (stage, added, removed)."""
    by_id = {p['id']: p for p in performers_}
    acts, removed = [], []
    for a in stage.get('acts') or []:
        if a['id'] in by_id:
            acts.append(dict(a, name=by_id[a['id']]['name']))
        else:
            removed.append(a['name'])
    known = {a['id'] for a in acts}
    added = [p for p in performers_ if p['id'] not in known]
    acts += [_act(p) for p in added]
    s = dict(stage, acts=acts)
    if added or removed:
        s = schedule(s, date=s.get('date', ''), start=s.get('start', ''), minutes=s.get('minutes', 0),
                     changeover=s.get('changeover', 2))
    return s, [p['name'] for p in added], removed


def _index(stage: dict, act_id: str) -> int:
    for i, a in enumerate(stage.get('acts') or []):
        if a['id'] == act_id:
            return i
    raise StageError("That act isn't in the running order.")


def _reslot(stage: dict) -> dict:
    return schedule(stage, date=stage.get('date', ''), start=stage.get('start', ''),
                    minutes=stage.get('minutes', 0), changeover=stage.get('changeover', 2))


def move(stage: dict, act_id: str, position: int) -> dict:
    """Put an act at a 1-based position; the slots follow."""
    acts = list(stage.get('acts') or [])
    i = _index(stage, act_id)
    act = acts.pop(i)
    position = max(1, min(int(position), len(acts) + 1))
    acts.insert(position - 1, act)
    return _reslot(dict(stage, acts=acts, order_method='manual'))


# ── On the day ──────────────────────────────────────────────────────────────

def penalty_for(seconds: int, limit: int, grace: int, per_minute: float) -> tuple:
    """(seconds over the limit, penalty points): each started minute past the
    limit and the grace costs `per_minute`."""
    if not limit or seconds <= limit:
        return 0, 0.0
    over = seconds - limit
    if over <= grace or per_minute <= 0:
        return over, 0.0
    return over, round(math.ceil((over - grace) / 60) * per_minute, 2)


def start_act(stage: dict, act_id: str, limit: int = 0, now=None) -> tuple:
    """Put an act on stage. The act on stage before it is finished first.
    Returns (stage, the finished act or None)."""
    now = now or _now()
    s = dict(stage, acts=[dict(a) for a in stage.get('acts') or []])
    i = _index(s, act_id)
    finished = None
    for a in s['acts']:
        if a['status'] == 'on_stage' and a['id'] != act_id:
            s, finished = finish_act(s, a['id'], limit, now=now)
            break
    a = s['acts'][i]
    if a['status'] == 'done':
        raise StageError(f"{a['name']} has performed already. Reset the act first to run it again.")
    s['acts'][i] = dict(a, status='on_stage', started_at=_iso(now), ended_at='', seconds=0, overrun=0)
    return s, finished


def finish_act(stage: dict, act_id: str, limit: int = 0, now=None) -> tuple:
    """End an act's performance: its time on stage and any penalty. Returns (stage, act)."""
    now = now or _now()
    s = dict(stage, acts=[dict(a) for a in stage.get('acts') or []])
    i = _index(s, act_id)
    a = s['acts'][i]
    if a['status'] != 'on_stage':
        raise StageError(f"{a['name']} isn't on stage.")
    started = _parse(a.get('started_at')) or now
    seconds = max(0, int((now - started).total_seconds()))
    over, penalty = penalty_for(seconds, limit, int(_number(s.get('grace_seconds'), 0, 0, 600)),
                                _number(s.get('penalty_per_minute'), 0, 0, 100))
    a = dict(a, status='done', ended_at=_iso(now), seconds=seconds, overrun=over, penalty=penalty)
    s['acts'][i] = a
    return s, a


def no_show(stage: dict, act_id: str) -> dict:
    s = dict(stage, acts=[dict(a) for a in stage.get('acts') or []])
    i = _index(s, act_id)
    if s['acts'][i]['status'] == 'on_stage':
        raise StageError("That act is on stage. Mark it done instead.")
    s['acts'][i] = dict(s['acts'][i], status='no_show', started_at='', ended_at='', seconds=0, overrun=0,
                        penalty=0)
    return _reslot(s)


def reset(stage: dict, act_id: str) -> dict:
    """Back to waiting, in the same place (to run an act again, or undo a no-show)."""
    s = dict(stage, acts=[dict(a) for a in stage.get('acts') or []])
    i = _index(s, act_id)
    s['acts'][i] = dict(s['acts'][i], status='waiting', started_at='', ended_at='', seconds=0, overrun=0,
                        penalty=0)
    return _reslot(s)


def now_next(stage: dict) -> dict:
    """{'on_stage': act or None, 'next': act or None, 'after': act or None, 'done': n, 'total': n}."""
    acts = stage.get('acts') or []
    current = next((a for a in acts if a['status'] == 'on_stage'), None)
    waiting = [a for a in acts if a['status'] == 'waiting']
    return {'on_stage': current, 'next': waiting[0] if waiting else None,
            'after': waiting[1] if len(waiting) > 1 else None,
            'done': sum(1 for a in acts if a['status'] in ('done', 'no_show')), 'total': len(acts)}


def position_of(stage: dict, act_id: str) -> Optional[int]:
    for i, a in enumerate(stage.get('acts') or [], 1):
        if a['id'] == act_id:
            return i
    return None


def local_clock(value, zone: str = 'Asia/Kolkata') -> str:
    """HH:MM of a stored UTC time, in the university's time zone."""
    when = _parse(value)
    if when is None:
        return ''
    from zoneinfo import ZoneInfo
    return when.astimezone(ZoneInfo(zone)).strftime('%H:%M')


def duration_text(seconds) -> str:
    seconds = int(seconds or 0)
    return f"{seconds // 60}:{seconds % 60:02d}"


def set_rules(stage: dict, grace_seconds, penalty_per_minute) -> dict:
    return dict(stage, grace_seconds=int(_number(grace_seconds, 30, 0, 600)),
                penalty_per_minute=_number(penalty_per_minute, 0, 0, 100))


# ── What each act performs ──────────────────────────────────────────────────

def performance_from_form(form, limit_seconds: int = 0) -> dict:
    """A performer's entry details from their form, checked. `form` is a mapping."""
    def text(name, length):
        return ' '.join(str(form.get(name) or '').split())[:length]

    p = {'title': text('title', 150), 'artist': text('artist', 150), 'language': text('language', 60),
         'accompanists': text('accompanists', 300), 'props': text('props', 300), 'notes': text('notes', 500),
         'track_link': str(form.get('track_link') or '').strip()[:500]}
    if not p['title']:
        raise StageError("Enter what you will perform (the song, piece, play or theme).")
    raw_minutes = str(form.get('minutes') or '').strip()
    minutes = _number(raw_minutes, -1, -1, 600) if raw_minutes else 0
    if minutes < 0 or (raw_minutes and minutes == 0):
        raise StageError("Enter how long your performance runs, in minutes (for example 4.5).")
    if limit_seconds and minutes * 60 > limit_seconds:
        raise StageError(f"Your performance runs {minutes:g} minutes, past the {limit_seconds / 60:g} minute "
                         f"time limit. Shorten it, or it will lose marks for the extra time.")
    p['minutes'] = minutes
    if p['track_link'] and not re.match(r'https?://[^\s/]+\.[^\s]+$', p['track_link']):
        raise StageError("The track link must be a full web address starting with https://.")
    return p


def can_edit_entry(reg: dict, user_id: str) -> bool:
    """The lead or any member of the registration may fill in its performance."""
    user_id = str(user_id or '').strip().lower()
    if not user_id:
        return False
    emails = {str(reg.get('lead_email') or '').strip().lower(), str(reg.get('user_id') or '').strip().lower()}
    emails |= {str(m.get('email') or '').strip().lower() for m in reg.get('members') or [] if isinstance(m, dict)}
    return user_id in emails - {''}


# ── Judges' score sheet ─────────────────────────────────────────────────────

def standard_criteria(event: dict) -> list:
    """What a cultural contest is marked on when the organiser typed no criteria:
    its discipline's set, as the wizard's "Use a standard rubric" gives it. [] for
    any other event."""
    from services_event_types import CULTURAL_RUBRICS, TYPES
    contest = (event or {}).get('event_type') == 'cultural_competition'
    rows = CULTURAL_RUBRICS.get(discipline(event)) or (TYPES['cultural_competition']['rubric'] if contest else [])
    return [{'name': name, 'max_score': top, 'description': about} for name, top, about in rows]


def _marks(regs) -> list:
    """Every judge's marks on these entries, earlier rounds' too."""
    held = [m for reg in regs for m in [reg.get('scores')] + [
        past.get('scores') for past in reg.get('round_history') or [] if isinstance(past, dict)]]
    return [mark for m in held if isinstance(m, dict) for mark in m.values() if isinstance(mark, dict)]


def marked_on(event: dict, db=None, given=()) -> list:
    """The criteria the event is marked on, as `normalize_criteria` gives them: one
    answer for the judge's page and the printed sheet (UPG-701). With none typed it
    is the standard set, unless marks were already given on something else: they
    keep the one "Overall Score" they had. `given`: what a mark being saved names,
    which decides when it is the first."""
    from routes_judge import normalize_criteria
    typed, standard = event.get('judging_criteria'), standard_criteria(event)
    if typed or not standard:
        return normalize_criteria(typed)
    names = {c['name'] for c in standard}
    marks = _marks(r.to_dict() or {} for r in db.collection('registrations').where(
        'event_id', '==', event['id']).stream()) if db is not None else []
    if marks:
        overall = not any(names & set(mark.get('details') or {}) for mark in marks)
    else:
        overall = bool({'Overall Score', 'score_overall_score', 'overall_score'} & set(given))
    return normalize_criteria(None if overall else standard)


def criteria(event: dict, db=None) -> list:
    """[(name, max)] for the printed sheet: what the judge's page asks for."""
    return [(c['name'], float(c['max_score'])) for c in marked_on(event, db)]


# ── Special awards ──────────────────────────────────────────────────────────

def set_award(stage: dict, title: str, act_id: str) -> dict:
    title = ' '.join(str(title or '').split())[:80]
    if not title:
        raise StageError("Name the award, for example Best choreography.")
    if act_id:
        _index(stage, act_id)
    awards = [a for a in stage.get('awards') or [] if a['title'].lower() != title.lower()]
    if act_id:
        awards.append({'title': title, 'id': act_id})
    return dict(stage, awards=awards)


def awards_named(stage: dict) -> list:
    names = {a['id']: a['name'] for a in stage.get('acts') or []}
    return [dict(a, name=names.get(a['id'], a['id'])) for a in stage.get('awards') or []]
