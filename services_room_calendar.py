"""Room calendar (UPG-507): a week grid of rooms against days, from the venue
bookings, so an admin sees at a glance which rooms are free."""
from __future__ import annotations

import datetime

from services_venue import KOLKATA_TZ, parse_to_utc

ACTIVE = ('confirmed', 'tentative', 'pending')


def week_start(value=None, today=None):
    """The Monday of the week holding `value` (YYYY-MM-DD), or of today."""
    today = today or datetime.datetime.now(KOLKATA_TZ).date()
    try:
        day = datetime.date.fromisoformat(str(value)) if value else today
    except ValueError:
        day = today
    if abs((day - today).days) > 3660:   # a typo like 0001-01-01: the week links would overflow (UPG-520)
        day = today
    return day - datetime.timedelta(days=day.weekday())


def week(db, start):
    """{'days': [date x7], 'rooms': [{room, cells: [[booking...] x7]}], 'busy': n}."""
    days = [start + datetime.timedelta(days=i) for i in range(7)]
    rooms = sorted((dict(d.to_dict() or {}, id=d.id) for d in db.collection('rooms').stream()),
                   key=lambda r: (str(r.get('building_id') or ''), str(r.get('name') or '')))
    titles = {}
    grid = {r['id']: [[] for _ in days] for r in rooms}
    busy = 0
    for d in db.collection('venue_bookings').stream():
        b = d.to_dict() or {}
        room_id = b.get('room_id') or b.get('roomId')
        if room_id not in grid or str(b.get('status') or '').lower() not in ACTIVE:
            continue
        try:
            start_at = parse_to_utc(b.get('start_time') or b.get('startTime')).astimezone(KOLKATA_TZ)
            end_at = parse_to_utc(b.get('end_time') or b.get('endTime')).astimezone(KOLKATA_TZ)
        except Exception:
            continue
        ev_id = b.get('event_id') or b.get('eventId')
        if ev_id and ev_id not in titles:
            e = db.collection('events').document(ev_id).get()
            titles[ev_id] = (e.to_dict() or {}).get('title') if e.exists else None
        for i, day in enumerate(days):
            if start_at.date() <= day <= end_at.date():
                grid[room_id][i].append({
                    'event_id': ev_id, 'title': titles.get(ev_id) or b.get('notes') or 'Booked',
                    'from': start_at.strftime('%I:%M %p').lstrip('0') if start_at.date() == day else 'Earlier',
                    'to': end_at.strftime('%I:%M %p').lstrip('0') if end_at.date() == day else 'Later',
                    'status': str(b.get('status') or '').lower(), 'sort': start_at.isoformat(),
                })
                busy += 1
    for cells in grid.values():
        for cell in cells:
            cell.sort(key=lambda x: x['sort'])
    return {'days': days, 'busy': busy,
            'rooms': [{'room': r, 'cells': grid[r['id']]} for r in rooms]}
