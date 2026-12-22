"""On-duty (OD) letters (UPG-506).

Students miss class for events and need a letter for their class teacher or
HOD. A student sees an OD letter for each event they're registered for at
/participant/od, worded "registered to take part" before the event and
"took part" once the gate marked them present. The organiser gets the OD list
for an event (everyone registered, with roll number and attendance) to send to
departments, as a printable page or a CSV.
"""
from __future__ import annotations

INACTIVE = ('cancelled', 'refunded', 'rejected')


def _active(reg):
    return str(reg.get('status') or '').strip().lower() not in INACTIVE


def _people(reg):
    """Everyone on a registration: the lead first, then members, once each."""
    out, seen = [], set()
    lead = {'name': reg.get('lead_name'), 'email': reg.get('lead_email'), 'usn': reg.get('lead_usn'),
            'attendance': reg.get('attendance')}
    for p in [lead] + [m for m in reg.get('members') or [] if isinstance(m, dict)]:
        email = str(p.get('email') or '').strip().lower()
        key = email or str(p.get('name') or '').strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append({'name': (p.get('name') or '').strip() or email, 'email': email,
                    'usn': (p.get('usn') or '').strip().upper(),
                    'attendance': str(p.get('attendance') or reg.get('attendance') or '').strip()})
    return out


def _event(db, event_id, cache):
    if event_id not in cache:
        d = db.collection('events').document(event_id).get() if event_id else None
        cache[event_id] = dict(d.to_dict() or {}, id=d.id) if d is not None and d.exists else None
    return cache[event_id]


def my_letters(db, email):
    """One entry per event this person is registered for, newest event first."""
    from routes_participant import member_registrations
    email = str(email or '').strip().lower()
    regs = [(d.id, d.to_dict() or {}) for d in db.collection('registrations').where('lead_email', '==', email).stream()]
    regs += member_registrations(email)
    cache, out, seen = {}, [], set()
    for rid, reg in regs:
        if rid in seen or not _active(reg):
            continue
        seen.add(rid)
        ev = _event(db, reg.get('event_id'), cache)
        if not ev or str(ev.get('status') or '').lower() in ('draft', 'cancelled'):
            continue
        me = next((p for p in _people(reg) if p['email'] == email), None)
        if not me:
            continue
        out.append({'reg_id': rid, 'event': ev, 'person': me, 'attended': me['attendance'] == 'Present'})
    return sorted(out, key=lambda e: str(e['event'].get('date') or ''), reverse=True)


def letter(db, email, reg_id):
    """The letter for one registration, or None when it isn't this person's."""
    for entry in my_letters(db, email):
        if str(entry['reg_id']) == str(reg_id):
            return entry
    return None


def event_list(db, event_id):
    """Everyone registered for the event, sorted by roll number then name."""
    rows = []
    for d in db.collection('registrations').where('event_id', '==', event_id).stream():
        reg = d.to_dict() or {}
        if not _active(reg):
            continue
        for p in _people(reg):
            rows.append(dict(p, team=reg.get('team_name') or '', reg_id=d.id))
    return sorted(rows, key=lambda r: (r['usn'] or '~', r['name'].lower()))
