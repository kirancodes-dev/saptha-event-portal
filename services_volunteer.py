"""Volunteer sign-up and shift rota (UPG-167).

An organiser adds shifts to an event (a role, a place, a start and end time
and how many volunteers it needs). Students apply for a shift; the organiser
approves or rejects. An approved volunteer is added to the event's staff as a
Volunteer with that shift's time window, so they can check people in only at
that event and only during the shift (BLK-18). The organiser marks an attended
shift, and its hours go to the volunteer's participation ledger once.

Collections: ``volunteer_shifts`` and ``volunteer_applications``.
"""
from __future__ import annotations

import datetime
import uuid

SHIFTS = 'volunteer_shifts'
APPLICATIONS = 'volunteer_applications'
ROLE = 'Volunteer'
EARLY_MINUTES = 30   # a volunteer may start scanning this long before the shift


class VolunteerError(ValueError):
    """A request the rota refuses, with a message for the person."""


def _now():
    return datetime.datetime.now()


def _parse(value):
    try:
        return datetime.datetime.fromisoformat(str(value or '').strip())
    except ValueError:
        return None


def _hours(shift) -> float:
    start, end = _parse(shift.get('start')), _parse(shift.get('end'))
    if not start or not end or end <= start:
        return 0.0
    return round((end - start).total_seconds() / 3600.0, 2)


def _doc(db, coll, doc_id):
    d = db.collection(coll).document(str(doc_id)).get() if doc_id else None
    return dict(d.to_dict() or {}, id=d.id) if d is not None and d.exists else None


# ── shifts ───────────────────────────────────────────────────────────────

def add_shift(db, event_id, role, place, start, end, slots, by=''):
    role, place = (role or '').strip()[:80], (place or '').strip()[:120]
    s, e = _parse(start), _parse(end)
    try:
        slots = int(slots)
    except (TypeError, ValueError):
        slots = 0
    if not role:
        raise VolunteerError('Give the shift a role, for example "Registration desk".')
    if not s or not e or e <= s:
        raise VolunteerError('The shift must end after it starts.')
    if slots < 1 or slots > 500:
        raise VolunteerError('A shift needs between 1 and 500 volunteers.')
    shift_id = f"VS-{uuid.uuid4().hex[:10].upper()}"
    data = {'event_id': str(event_id), 'role': role, 'place': place, 'start': s.isoformat(timespec='minutes'),
            'end': e.isoformat(timespec='minutes'), 'slots': slots, 'created_by': by,
            'created_at': _now().isoformat(timespec='seconds')}
    db.collection(SHIFTS).document(shift_id).set(data)
    return dict(data, id=shift_id)


def shifts_for(db, event_id):
    rows = [dict(d.to_dict() or {}, id=d.id) for d in db.collection(SHIFTS).where('event_id', '==', str(event_id)).stream()]
    apps = applications_for(db, event_id)
    for r in rows:
        mine = [a for a in apps if a.get('shift_id') == r['id']]
        r['approved'] = sum(1 for a in mine if a.get('status') == 'approved')
        r['pending'] = sum(1 for a in mine if a.get('status') == 'pending')
        r['open'] = max(0, int(r.get('slots') or 0) - r['approved'])
        r['hours'] = _hours(r)
    return sorted(rows, key=lambda r: (str(r.get('start')), r.get('role', '')))


def delete_shift(db, shift_id):
    for a in db.collection(APPLICATIONS).where('shift_id', '==', str(shift_id)).stream():
        a_data = dict(a.to_dict() or {}, id=a.id)
        if a_data.get('status') == 'approved':
            reject(db, a.id, by='shift removed')
        db.collection(APPLICATIONS).document(a.id).delete()
    db.collection(SHIFTS).document(str(shift_id)).delete()


# ── applications ────────────────────────────────────────────────────────

def applications_for(db, event_id):
    rows = [dict(d.to_dict() or {}, id=d.id)
            for d in db.collection(APPLICATIONS).where('event_id', '==', str(event_id)).stream()]
    return sorted(rows, key=lambda r: str(r.get('applied_at') or ''))


def my_applications(db, email):
    email = str(email or '').strip().lower()
    rows = []
    for d in db.collection(APPLICATIONS).where('email', '==', email).stream():
        a = dict(d.to_dict() or {}, id=d.id)
        a['shift'] = _doc(db, SHIFTS, a.get('shift_id')) or {}
        a['event'] = _doc(db, 'events', a.get('event_id')) or {}
        rows.append(a)
    return sorted(rows, key=lambda r: str((r.get('shift') or {}).get('start') or ''))


def _approved_count(db, shift_id):
    return sum(1 for d in db.collection(APPLICATIONS).where('shift_id', '==', str(shift_id)).stream()
               if (d.to_dict() or {}).get('status') == 'approved')


def apply(db, shift_id, email, name, note=''):
    email = str(email or '').strip().lower()
    shift = _doc(db, SHIFTS, shift_id)
    if not shift:
        raise VolunteerError('That shift no longer exists.')
    if _parse(shift.get('end')) and _parse(shift['end']) < _now():
        raise VolunteerError('That shift is over.')
    if _approved_count(db, shift_id) >= int(shift.get('slots') or 0):
        raise VolunteerError('That shift is full.')
    for d in db.collection(APPLICATIONS).where('shift_id', '==', str(shift_id)).stream():
        a = d.to_dict() or {}
        if a.get('email') == email and a.get('status') in ('pending', 'approved'):
            raise VolunteerError('You have already applied for this shift.')
    app_id = f"VA-{uuid.uuid4().hex[:10].upper()}"
    data = {'event_id': shift['event_id'], 'shift_id': shift['id'], 'email': email, 'name': (name or '').strip()[:120],
            'note': (note or '').strip()[:300], 'status': 'pending', 'attended': False,
            'applied_at': _now().isoformat(timespec='seconds')}
    db.collection(APPLICATIONS).document(app_id).set(data)
    return dict(data, id=app_id)


def _set_staff_windows(db, event_id, email, name):
    """The event's staff entry for this volunteer carries the windows of every
    shift they're approved for; with none left, they leave the staff list."""
    windows = []
    for d in db.collection(APPLICATIONS).where('event_id', '==', str(event_id)).stream():
        a = d.to_dict() or {}
        if a.get('email') == email and a.get('status') == 'approved':
            s = _doc(db, SHIFTS, a.get('shift_id'))
            if s:
                windows.append({'start': s.get('start'), 'end': s.get('end'), 'shift_id': s['id']})
    ref = db.collection('events').document(str(event_id))
    ev = ref.get()
    if not ev.exists:
        return
    staff = [s for s in (ev.to_dict() or {}).get('staff') or [] if isinstance(s, dict)]
    others = [s for s in staff if not (s.get('email') == email and s.get('source') == 'volunteer_rota')]
    if windows and not any(s.get('email') == email for s in others):
        others.append({'name': name or email, 'email': email, 'role': ROLE, 'source': 'volunteer_rota',
                       'shift_windows': windows})
    ref.update({'staff': others})


def approve(db, app_id, by=''):
    a = _doc(db, APPLICATIONS, app_id)
    if not a:
        raise VolunteerError('That application no longer exists.')
    if a.get('status') == 'approved':
        return a
    shift = _doc(db, SHIFTS, a.get('shift_id'))
    if not shift:
        raise VolunteerError('That shift no longer exists.')
    if _approved_count(db, shift['id']) >= int(shift.get('slots') or 0):
        raise VolunteerError('That shift is full.')
    db.collection(APPLICATIONS).document(app_id).update({'status': 'approved', 'decided_by': by,
                                                         'decided_at': _now().isoformat(timespec='seconds')})
    _set_staff_windows(db, a['event_id'], a['email'], a.get('name'))
    return dict(a, status='approved')


def reject(db, app_id, by=''):
    a = _doc(db, APPLICATIONS, app_id)
    if not a:
        raise VolunteerError('That application no longer exists.')
    db.collection(APPLICATIONS).document(app_id).update({'status': 'rejected', 'decided_by': by,
                                                         'decided_at': _now().isoformat(timespec='seconds')})
    _set_staff_windows(db, a['event_id'], a['email'], a.get('name'))
    return dict(a, status='rejected')


def mark_attended(db, app_id, attended=True, by=''):
    """Attended is a flag, not a counter: marking twice credits the hours once."""
    a = _doc(db, APPLICATIONS, app_id)
    if not a or a.get('status') != 'approved':
        raise VolunteerError('Only an approved volunteer can be marked as attended.')
    db.collection(APPLICATIONS).document(app_id).update({'attended': bool(attended), 'marked_by': by})
    return dict(a, attended=bool(attended))


def ledger_entries(db, email):
    """One ledger row per attended shift, with its hours (never counted twice)."""
    out = []
    for a in my_applications(db, email):
        if a.get('status') == 'approved' and a.get('attended'):
            shift, ev = a.get('shift') or {}, a.get('event') or {}
            out.append({'app_id': a['id'], 'event_id': a.get('event_id'), 'event_title': ev.get('title', 'Event'),
                        'role': shift.get('role', ''), 'date': str(shift.get('start') or '')[:10],
                        'hours': _hours(shift)})
    return out


# ── check-in rights ─────────────────────────────────────────────────────

def rota_entry(event, email):
    email = str(email or '').strip().lower()
    for s in (event or {}).get('staff') or []:
        if isinstance(s, dict) and s.get('email') == email and s.get('source') == 'volunteer_rota':
            return s
    return None


def in_shift(event, email, now=None) -> bool:
    """True while one of this rota volunteer's shifts is on (from EARLY_MINUTES before)."""
    entry = rota_entry(event, email)
    if not entry:
        return False
    now = now or _now()
    for w in entry.get('shift_windows') or []:
        s, e = _parse(w.get('start')), _parse(w.get('end'))
        if s and e and s - datetime.timedelta(minutes=EARLY_MINUTES) <= now <= e:
            return True
    return False


def nearest_shift(event, email, now=None):
    """The rota shift to tell a volunteer about while none is on: the next one, else
    the last one that ended (UPG-843). None for anyone who isn't on the rota."""
    now = now or _now()
    windows = sorted((s, e) for s, e in ((_parse(w.get('start')), _parse(w.get('end')))
                                         for w in (rota_entry(event, email) or {}).get('shift_windows') or []) if s and e)
    if not windows:
        return None
    start, end = next((w for w in windows if w[1] >= now), windows[-1])
    return shift_words(start, end, now)


def shift_words(start, end, now=None):
    """A shift for a person to read: its day, its hours and when scanning opens
    (UPG-843). Takes what the shift was saved with; None without both times."""
    from services_registration_state import day_text
    now, start, end = now or _now(), _parse(start), _parse(end)
    if not start or not end:
        return None
    opens = start - datetime.timedelta(minutes=EARLY_MINUTES)
    return {'key': 'over' if end < now else ('before' if now < opens else 'on'),
            'today': start.date() == now.date(), 'day': day_text(start.date().isoformat()),
            'start': start.strftime('%H:%M'), 'opens': opens.strftime('%H:%M'),
            'end': end.strftime('%H:%M') + (f" on {day_text(end.date().isoformat())}" if end.date() != start.date() else '')}
