"""A student who helps at an event stays a student (UPG-630).

The account's role says who someone is. What they may do at an event comes from
that event's own staff list. So a student named volunteer, coordinator or judge
keeps the Student role with their tickets, teams and certificates, and gets the
staff pages of that event beside them. `staff_roles` on the account lists the
roles they hold at any event: it opens the staff pages and the menu, and
`services_permission.can` still decides, event by event, what they see there.

A volunteer who signed up for a shift is on the staff list only for that shift
(UPG-167); that never adds to `staff_roles`.
"""
import logging

logger = logging.getLogger(__name__)

STUDENT_ROLES = ('Student', 'Participant')
_NAMES = {'EventCoordinator': 'EventCoordinator', 'Coordinator': 'EventCoordinator',
          'Judge': 'Judge', 'Volunteer': 'Volunteer'}


def _clean(email):
    return str(email or '').strip().lower()


def is_student(role) -> bool:
    return str(getattr(role, 'value', role) or '') in STUDENT_ROLES


def _entries(event, email):
    """(role, staff entry) for each way this person is on the event's staff."""
    event, email = event or {}, _clean(email)
    if not email:
        return
    if email in [_clean(c) for c in event.get('coordinators') or []]:
        yield 'EventCoordinator', {}
    if email in [_clean(j) for j in event.get('judges') or []]:
        yield 'Judge', {}
    for entry in event.get('staff') or []:
        if isinstance(entry, dict) and _clean(entry.get('email')) == email:
            role = _NAMES.get(str(entry.get('role') or ''))
            if role:
                yield role, entry


def standing_roles(event, email) -> set:
    """The roles the event's SPOC gave this person, without volunteer shifts."""
    return {role for role, entry in _entries(event, email) if entry.get('source') != 'volunteer_rota'}


def allows(permission, event, email) -> bool:
    """Whether this student may do `permission` at this event, now."""
    import services_volunteer
    from services_permission import ROLE_PERMISSIONS
    for role, entry in _entries(event, email):
        if entry.get('source') == 'volunteer_rota' and not services_volunteer.in_shift(event, _clean(email)):
            continue
        if permission in ROLE_PERMISSIONS[role]:
            return True
    return False


def refresh(db, *emails) -> None:
    """Set `staff_roles` on these accounts from every event's staff list. Only
    a student's account carries it. Never stops the change that called it."""
    wanted = {_clean(e) for e in emails} - {''}
    if not wanted:
        return
    try:
        students = {}
        for email in wanted:
            doc = db.collection('users').document(email).get()
            user = (doc.to_dict() or {}) if doc.exists else {}
            if user and is_student(user.get('role')):
                students[email] = user
        if not students:
            return
        found = {email: set() for email in students}
        for doc in db.collection('events').stream():
            event = doc.to_dict() or {}
            for email in found:
                found[email] |= standing_roles(event, email)
        for email, user in students.items():
            if sorted(found[email]) != (user.get('staff_roles') or []):
                db.collection('users').document(email).update({'staff_roles': sorted(found[email])})
    except Exception:
        logger.exception("Staff roles could not be updated for %s account(s)", len(wanted))


def people(event) -> list:
    """Everyone on the event's staff, for `refresh` after it is changed or deleted."""
    event = event or {}
    listed = list(event.get('coordinators') or []) + list(event.get('judges') or [])
    listed += [s.get('email') for s in event.get('staff') or [] if isinstance(s, dict)]
    return sorted({_clean(e) for e in listed} - {''})


def of_account(user) -> list:
    """The staff roles of this account: only a student's account has any."""
    user = user or {}
    return list(user.get('staff_roles') or []) if is_student(user.get('role')) else []


def of_session(session) -> list:
    """The staff roles of whoever is signed in, as the last account check saw them."""
    return list(session.get('staff_roles') or []) if is_student(session.get('role')) else []


def remember(session, user) -> None:
    """Keep the session's list the same as the account's; called on every request."""
    roles = of_account(user)
    if roles != (session.get('staff_roles') or []):
        if roles:
            session['staff_roles'] = roles
        else:
            session.pop('staff_roles', None)
