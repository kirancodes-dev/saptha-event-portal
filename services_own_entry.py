"""Nobody marks an entry they are in (UPG-633).

A person can help at an event they also take part in: a student who judges one
round, a teacher in the staff quiz. Their own entry isn't in their judging list,
the scoring addresses refuse it, and sharing teams out among the judges gives it
to somebody else.
"""
OWN_ENTRY = "You are in this entry, so another judge marks it."


def _clean(value):
    return str(value or '').strip().lower()


def is_in(entry, email, usn='') -> bool:
    """Whether this person is the lead or a member of the entry: by email, or by
    USN for a member entered without one."""
    entry, email, usn = entry or {}, _clean(email), _clean(usn)
    if email and email in (_clean(entry.get('lead_email')), _clean(entry.get('student_email'))):
        return True
    for member in entry.get('members') or []:
        if not isinstance(member, dict):
            continue
        theirs = _clean(member.get('email'))
        if theirs and theirs == email or not theirs and usn and _clean(member.get('usn')) == usn:
            return True
    return False


def usn_of(db, email) -> str:
    """The USN on this person's account, or ''."""
    try:
        doc = db.collection('users').document(_clean(email)).get()
        return _clean((doc.to_dict() or {}).get('usn')) if doc.exists else ''
    except Exception:
        return ''


def entries_of(db, event_id, email) -> list:
    """The names of this event's entries the person is in, cancelled ones left out."""
    from services_registration_edit import cancelled
    usn, names = usn_of(db, email), []
    for doc in db.collection('registrations').where('event_id', '==', str(event_id)).stream():
        entry = doc.to_dict() or {}
        if not cancelled(entry) and is_in(entry, email, usn):
            names.append(str(entry.get('team_name') or entry.get('lead_name') or 'their entry'))
    return names


def note_for_spoc(db, event_id, email, name) -> str:
    """What to tell the SPOC who names a participant as judge, or ''."""
    names = entries_of(db, event_id, email)
    if not names:
        return ''
    return (f"{name or email} also takes part in this event ({', '.join(names[:3])}). "
            "They won't see or mark that entry; another judge has to.")
