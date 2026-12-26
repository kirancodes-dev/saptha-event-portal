"""services_stay.py — accommodation desk for outstation participants (UPG-181).

The organiser switches a stay on for an event (`event['accommodation']`):
the dates, a note, and blocks (a hostel wing, a hall) each for women, men
or anyone, with a number of beds. A participant asks for a stay on the
registration form; the request is saved on the registration
(`reg['stay']`). The hospitality team (the organiser, staff with the
Hospitality role on the event, admins) sees the requests, allots a block
and a room, marks check-in and check-out and exports the list. A full
block refuses more. The ticket shows the allotted room.

Contact details and allotments are shown to the hospitality team only.
"""
import datetime
import uuid

GENDERS = {'female': 'Women', 'male': 'Men', 'any': 'Anyone'}
ADMIN_ROLES = ('SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin')
CANCELLED = ('cancelled', 'canceled', 'withdrawn', 'rejected', 'refunded')


class StayError(ValueError):
    pass


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def settings(event):
    acc = (event or {}).get('accommodation') or {}
    return acc if isinstance(acc, dict) else {}


def offered(event) -> bool:
    return bool(settings(event).get('enabled'))


def blocks(event):
    return list(settings(event).get('blocks') or [])


def save_settings(db, event_id, event, form):
    """The organiser's form: on/off, dates, note and one block per line
    ("Block A, female, 20")."""
    old = {b['id']: b for b in blocks(event)}
    new_blocks = []
    for line in str(form.get('blocks') or '').splitlines():
        parts = [p.strip() for p in line.split(',')]
        if len(parts) < 3 or not parts[0]:
            continue
        gender = parts[1].lower() if parts[1].lower() in GENDERS else 'any'
        try:
            beds = max(0, int(parts[2]))
        except ValueError:
            raise StayError(f'Beds must be a number: "{line}".')
        same = next((b for b in old.values() if b['name'] == parts[0][:60]), None)
        new_blocks.append({'id': same['id'] if same else uuid.uuid4().hex[:8], 'name': parts[0][:60],
                           'gender': gender, 'beds': beds})
    acc = {'enabled': form.get('enabled') == 'on', 'check_in': str(form.get('check_in') or '')[:10],
           'check_out': str(form.get('check_out') or '')[:10], 'note': str(form.get('note') or '')[:300],
           'blocks': new_blocks}
    db.collection('events').document(event_id).update({'accommodation': acc})
    return acc


def is_desk(db, event, user) -> bool:
    """The hospitality team: admins, the event's organiser, staff with the Hospitality role."""
    user = user or {}
    if user.get('role') in ADMIN_ROLES:
        return True
    email = str(user.get('user_id') or user.get('email') or '').lower()
    if not email:
        return False
    for s in (event or {}).get('staff') or []:
        if isinstance(s, dict) and str(s.get('email') or '').lower() == email \
                and str(s.get('role') or '').lower() in ('hospitality', 'hospitality team'):
            return True
    from services_permission import can
    return can(user, 'edit_event', event, db=db)


def request_from_form(event, form):
    """A stay request from the registration form, or None."""
    if not offered(event) or form.get('stay_needed') != 'yes':
        return None
    gender = str(form.get('stay_gender') or '').lower()
    if gender not in ('female', 'male'):
        gender = 'any'
    return {'status': 'requested', 'gender': gender, 'note': str(form.get('stay_note') or '')[:300],
            'requested_at': _now()}


def requests_for(db, event_id):
    out = []
    for d in db.collection('registrations').where('event_id', '==', event_id).stream():
        reg = dict(d.to_dict() or {}, id=d.id)
        if reg.get('stay') and str(reg.get('status') or '').lower() not in CANCELLED:
            out.append(reg)
    return sorted(out, key=lambda r: str((r.get('stay') or {}).get('requested_at') or ''))


def used(db, event_id, block_id, skip_reg=''):
    return sum(1 for r in requests_for(db, event_id)
               if r['id'] != skip_reg and (r.get('stay') or {}).get('block_id') == block_id
               and (r.get('stay') or {}).get('status') in ('allotted', 'checked_in'))


def allot(db, event, reg_id, block_id, room, by=''):
    block = next((b for b in blocks(event) if b['id'] == block_id), None)
    if not block:
        raise StayError('Pick a block.')
    doc = db.collection('registrations').document(reg_id).get()
    reg = (doc.to_dict() or {}) if doc.exists else {}
    if not reg or reg.get('event_id') != event['id'] or not reg.get('stay'):
        raise StayError('That registration has not asked for a stay.')
    stay = dict(reg['stay'])
    if block['gender'] != 'any' and stay.get('gender') not in (block['gender'],):
        raise StayError(f"{block['name']} is for {GENDERS[block['gender']].lower()} only.")
    if used(db, event['id'], block_id, skip_reg=reg_id) >= int(block.get('beds') or 0):
        raise StayError(f"{block['name']} is full.")
    stay.update(status='allotted', block_id=block_id, block_name=block['name'],
                room=str(room or '').strip()[:40], allotted_by=by, allotted_at=_now())
    db.collection('registrations').document(reg_id).update({'stay': stay})
    return stay


def mark(db, event, reg_id, action, by=''):
    doc = db.collection('registrations').document(reg_id).get()
    reg = (doc.to_dict() or {}) if doc.exists else {}
    if not reg or reg.get('event_id') != event['id'] or not reg.get('stay'):
        raise StayError('That registration has not asked for a stay.')
    stay = dict(reg['stay'])
    if action == 'check_in' and stay.get('status') == 'allotted':
        stay.update(status='checked_in', checked_in_at=_now())
    elif action == 'check_out' and stay.get('status') == 'checked_in':
        stay.update(status='checked_out', checked_out_at=_now())
    elif action == 'release' and stay.get('status') == 'allotted':
        stay = {k: v for k, v in stay.items() if k not in ('block_id', 'block_name', 'room', 'allotted_by', 'allotted_at')}
        stay['status'] = 'requested'
    else:
        raise StayError('That step does not fit the stay as it stands.')
    stay['updated_by'] = by
    db.collection('registrations').document(reg_id).update({'stay': stay})
    return stay


def csv_rows(db, event_id):
    rows = [['Name', 'Email', 'Phone', 'Institution', 'Gender', 'Status', 'Block', 'Room', 'Note']]
    for r in requests_for(db, event_id):
        s = r.get('stay') or {}
        rows.append([r.get('lead_name', ''), r.get('lead_email', ''), r.get('lead_phone', ''), r.get('institution', ''),
                     GENDERS.get(s.get('gender'), ''), s.get('status', ''), s.get('block_name', ''), s.get('room', ''),
                     s.get('note', '')])
    return rows
