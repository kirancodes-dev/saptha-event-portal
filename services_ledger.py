"""
services_ledger.py — what one registration earns for the participation ledger (UPG-11).

Credit is worked out from the registration's current attendance, never added
up as scans happen: a registration marked Present earns its event's activity
points and hours once, whether the ticket was scanned once or five times, and
undoing then redoing attendance doesn't credit it twice. The participant's
ledger page and the department export both use this.

An event whose agenda sessions carry hours (an FDP, NSS) credits the hours of
the sessions the registration was scanned into instead of the event's hours
(UPG-159); its points stay the event's.
"""


def credit_for(registration: dict, event: dict, reg_id: str = ''):
    """(points, hours) the registration earns: the event's, once, if it's Present.
    `reg_id` is the registration's document ID, needed for session hours."""
    if str((registration or {}).get('attendance') or '').strip().lower() != 'present':
        return 0.0, 0.0
    event = event or {}
    points = float(event.get('activity_points') or 0.0)
    import services_sessions
    if services_sessions.has_session_hours(event):
        rid = reg_id or (registration or {}).get('reg_id') or ''
        return points, services_sessions.session_hours(str(rid), event)
    return points, float(event.get('activity_hours') or 0.0)


def counts(registrations) -> dict:
    """How many events somebody registered for and attended. Their profile and
    their activity points page both say it, from the teams they lead and the
    teams they joined; one that was cancelled counts in neither (UPG-861)."""
    from services_registration_edit import cancelled
    kept = [r for r in registrations if not cancelled(r)]
    return {'registered': len(kept),
            'attended': sum(str(r.get('attendance') or '').strip().lower() == 'present' for r in kept)}


def ledger_for(db, user_email: str) -> dict:
    """The participant's whole ledger: every registration (as lead or member)
    with what it earned, attended volunteer shifts, and the totals. The ledger
    page and the transcript (UPG-179) both read this."""
    user_email = (user_email or '').strip().lower()
    # User's registrations
    regs_stream = db.collection('registrations').where('lead_email', '==', user_email).stream()
    registrations = [(r.id, r.to_dict() or {}) for r in regs_stream]

    # and the teams they are a member of, without reading every registration (UPG-228)
    import services_batch
    led = {r[0] for r in registrations}
    registrations += [(rid, data) for rid, data in services_batch.member_registrations(db, user_email) if rid not in led]

    events_map = services_batch.documents(db, 'events', [r.get('event_id') for _, r in registrations])

    entries = []
    total_points = 0.0
    total_hours = 0.0

    # The person's certificates, one per event for the ledger (the attendance one first, UPG-125)
    import services_certificates
    issued = {}
    for c in sorted(services_certificates.for_person([user_email]),
                    key=lambda c: c['cert_type'] not in services_certificates.ATTENDED_TYPES):
        issued.setdefault(str(c['event_id']), c)

    from services_registration_edit import cancelled
    for reg_id, reg in sorted(registrations, key=lambda x: str(x[1].get('registered_at') or ''), reverse=True):
        event_id = str(reg.get('event_id') or '')
        event = events_map.get(event_id, {})

        attendance = str(reg.get('attendance') or '').strip()
        is_present = attendance.lower() == 'present'

        ev_points = float(event.get('activity_points') or 0.0)
        ev_hours = float(event.get('activity_hours') or 0.0)

        # Once per registration, from its current attendance (services_ledger)
        points_earned, hours_earned = credit_for(reg, event, reg_id)

        total_points += points_earned
        total_hours += hours_earned

        entries.append({
            'reg_id': reg_id,
            'event_id': event_id,
            'event_title': event.get('title') or reg.get('event_title', 'Event'),
            'category': event.get('category', 'General'),
            'date': str(event.get('date') or reg.get('registered_at', '')),
            'attendance': attendance or 'Pending',
            'is_present': is_present,
            'is_cancelled': cancelled(reg),
            'event_points': ev_points,
            'event_hours': ev_hours,
            'points_earned': points_earned,
            'hours_earned': hours_earned,
            'certificate_id': reg.get('certificate_id', ''),
            'certificate_number': (issued.get(event_id) or {}).get('number', ''),
        })

    # Attended volunteer shifts add their hours, once each (UPG-167)
    import services_volunteer
    volunteer_rows = services_volunteer.ledger_entries(db, user_email)
    total_hours += sum(v['hours'] for v in volunteer_rows)

    return {'user_email': user_email, 'total_points': total_points, 'total_hours': total_hours,
            'entries': entries, 'volunteer_shifts': volunteer_rows, **counts([r for _, r in registrations])}
