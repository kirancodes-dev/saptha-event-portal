"""Who helps at which event (UPG-630, UPG-632).

The account's role says who someone is. What they may do at an event comes from
that event's own staff list. So a student named volunteer, coordinator or judge
keeps the Student role with their tickets, teams and certificates, and gets the
staff pages of that event beside them; a SPOC or a coordinator named judge at
someone else's event judges there. `staff_roles` on the account lists the roles
they hold at any event beside their own: it opens the staff pages and the menu,
and `services_permission.can` still decides, event by event, what they see there.

A volunteer who signed up for a shift is on the staff list only for that shift
(UPG-167); that never adds to `staff_roles`.
"""
import logging

logger = logging.getLogger(__name__)

STUDENT_ROLES = ('Student', 'Participant')
# Accounts whose role an event's staff list adds to: everyone but the admins
HELPER_ROLES = STUDENT_ROLES + ('EventCoordinator', 'Coordinator', 'Judge', 'Volunteer',
                                'ClubSPOC', 'SPOC', 'UnitAdmin', 'EventOrganizer')
_NAMES = {'EventCoordinator': 'EventCoordinator', 'Coordinator': 'EventCoordinator',
          'Judge': 'Judge', 'Volunteer': 'Volunteer'}


def _clean(email):
    return str(email or '').strip().lower()


def is_student(role) -> bool:
    return str(getattr(role, 'value', role) or '') in STUDENT_ROLES


def may_help(role) -> bool:
    return str(getattr(role, 'value', role) or '') in HELPER_ROLES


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


def on_staff(event, email, except_as=()) -> bool:
    """Whether the staff list names this person, not counting these roles."""
    email = _clean(email)
    return bool(email) and any(
        isinstance(e, dict) and _clean(e.get('email')) == email and _NAMES.get(str(e.get('role') or '')) not in except_as
        for e in (event or {}).get('staff') or [])


def allows(permission, event, email) -> bool:
    """Whether the event's staff list lets this person do `permission` there, now."""
    import services_volunteer
    from services_permission import ROLE_PERMISSIONS
    for role, entry in _entries(event, email):
        if entry.get('source') == 'volunteer_rota' and not services_volunteer.in_shift(event, _clean(email)):
            continue
        if permission in ROLE_PERMISSIONS[role]:
            return True
    return False


def refresh(db, *emails) -> None:
    """Set `staff_roles` on these accounts from every event's staff list: the
    roles beside the account's own. Never stops the change that called it."""
    wanted = {_clean(e) for e in emails} - {''}
    if not wanted:
        return
    try:
        helpers = {}
        for email in wanted:
            doc = db.collection('users').document(email).get()
            user = (doc.to_dict() or {}) if doc.exists else {}
            if user and may_help(user.get('role')):
                helpers[email] = user
        if not helpers:
            return
        found = {email: set() for email in helpers}
        for doc in db.collection('events').stream():
            event = doc.to_dict() or {}
            for email in found:
                found[email] |= standing_roles(event, email)
        for email, user in helpers.items():
            role = str(getattr(user.get('role'), 'value', user.get('role')) or '')
            now = sorted(found[email] - {_NAMES.get(role)})
            # A student without any needs no list; other accounts get one, so they
            # are looked up once and no more (see `remember`)
            had = user.get('staff_roles')
            if now != ([] if had is None and is_student(role) else had):
                db.collection('users').document(email).update({'staff_roles': now})
    except Exception:
        logger.exception("Staff roles could not be updated for %s account(s)", len(wanted))


def people(event) -> list:
    """Everyone on the event's staff, for `refresh` after it is changed or deleted."""
    event = event or {}
    listed = list(event.get('coordinators') or []) + list(event.get('judges') or [])
    listed += [s.get('email') for s in event.get('staff') or [] if isinstance(s, dict)]
    return sorted({_clean(e) for e in listed} - {''})


def of_account(user) -> list:
    """The roles this account holds at events beside its own."""
    user = user or {}
    return list(user.get('staff_roles') or []) if may_help(user.get('role')) else []


def of_session(session) -> list:
    """The staff roles of whoever is signed in, as the last account check saw them."""
    return list(session.get('staff_roles') or []) if may_help(session.get('role')) else []


def looked_up(db, email, user):
    """The account with its list. A staff account from before UPG-632 has none
    yet: it is made from the events' staff lists, once."""
    user = user or {}
    if user.get('staff_roles') is None and may_help(user.get('role')) and not is_student(user.get('role')):
        refresh(db, email)
        user = db.collection('users').document(_clean(email)).get().to_dict() or user
    return user


def remember(session, user, db=None) -> None:
    """Keep the session's list the same as the account's; called on every request."""
    if db is not None and not session.get('staff_looked_up'):
        session['staff_looked_up'] = True   # at most once a session, whatever happens
        user = looked_up(db, session.get('user_id'), user)
    roles = of_account(user)
    if roles != (session.get('staff_roles') or []):
        if roles:
            session['staff_roles'] = roles
        else:
            session.pop('staff_roles', None)
