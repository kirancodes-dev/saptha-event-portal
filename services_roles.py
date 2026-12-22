"""services_roles.py — the five roles the portal needs, and who can do what (UPG-618).

An admin gives one of five roles. What each may do comes from
services_permission.ROLE_PERMISSIONS, the table `can()` decides by, so the
"Who can do what" page can't say anything the portal doesn't do.

Two kinds of account sit beside the five:
  - a volunteer, whom a SPOC adds to one event; it isn't given here;
  - an account with an older role. It keeps exactly what it had, and the page
    lists it so an admin can move it to one of the five.
"""

ASSIGNABLE_ROLES = [('Student', 'Student / participant'), ('EventCoordinator', 'Event coordinator'),
                    ('ClubSPOC', 'Club SPOC'), ('Judge', 'Judge'), ('SuperAdmin', 'Super Admin')]

# Older names of the five: the same role with the same permissions, stored
# under the name in use now
OLD_ROLE_NAMES = {'Admin': 'SuperAdmin', 'UniversityAdmin': 'SuperAdmin', 'SPOC': 'ClubSPOC', 'UnitAdmin': 'ClubSPOC',
                  'Coordinator': 'EventCoordinator', 'Participant': 'Student'}

# What the sign-in page offers. An account with any other role signs in with
# whichever of these it picks, and gets its own role (routes_auth.login).
LOGIN_MENU_ROLES = ('SuperAdmin', 'ClubSPOC', 'EventCoordinator', 'Judge', 'Student', 'Volunteer')

# Roles nobody is given any more, and what an account with one can still do
OLDER_ROLES = {
    'IQACCoordinator': ('IQAC coordinator', 'Reads the NAAC reports of every department.'),
    'DepartmentAdmin': ('Department admin', "Reads the NAAC reports of their own department."),
    'EventOrganizer': ('Event organiser', 'Runs only the events or unit they were given, without giving marks.'),
}

PERMISSION_LABELS = [
    ('create_event', 'Create events'),
    ('edit_event', 'Change an event and its tools'),
    ('approve_event', 'Approve events before they go public'),
    ('publish_event', 'Open registration once approved'),
    ('manage_registrations', 'See and change registrations'),
    ('check_in', 'Check people in'),
    ('score', 'Give marks'),
    ('publish_results', 'Publish results'),
    ('issue_certificates', 'Issue certificates'),
    ('view_analytics', "See an event's figures"),
    ('export_data', 'Download lists and reports'),
]

# role, name, icon, what it's for, where it applies, how someone gets it, what
# they can do beyond the permission table
_GUIDE = [
    ('SuperAdmin', 'Super admin', 'fa-user-shield', 'Runs the whole portal.', 'Every event and every account',
     'Another super admin gives it on the Users page.',
     ['Add accounts and give roles', 'Set up departments, venues, approval steps and the college name']),
    ('ClubSPOC', 'SPOC', 'fa-briefcase', 'Plans and runs events for a club or department.',
     'Events they made, and events of a unit they were given', 'A super admin gives it on the Users page.',
     ['Add coordinators, judges and volunteers to an event']),
    ('EventCoordinator', 'Event coordinator', 'fa-clipboard-check', 'Looks after the desk on the day.',
     'Only events they were added to', "The event's SPOC adds them, or a super admin gives it.",
     ['Register people who walk in']),
    ('Judge', 'Judge', 'fa-gavel', 'Marks teams and performances.', 'Only events they were added to',
     "The event's SPOC adds them, or a super admin gives it.", []),
    ('Student', 'Student', 'fa-user-graduate', 'Takes part.', 'Their own registrations and teams',
     'They sign up themselves, or come in with the student list.',
     ['Register, pay and join a team', 'Show their ticket, hand in work and see their results',
      'Download their certificates',
      "Help at an event its SPOC adds them to: they stay a student and get that event's pages too"]),
    ('Volunteer', 'Volunteer', 'fa-hands-helping', 'Helps at one event.',
     'Only that event, and only during their shift when they have one',
     "The event's SPOC adds them, or a student signs up for a shift. It isn't given on the Users page.", []),
]


def current_name(role):
    """The name in use now for a role that was stored under an older one."""
    return OLD_ROLE_NAMES.get(role, role)


def guide(db):
    """Each role with what it may do and how many accounts have it."""
    from services_permission import ROLE_MAP, ROLE_PERMISSIONS
    old = {}
    for name, now in OLD_ROLE_NAMES.items():
        old.setdefault(now, []).append(name)
    rows, staff = [], 0
    for role, name, icon, purpose, where, how, extra in _GUIDE:
        allowed = ROLE_PERMISSIONS.get(ROLE_MAP.get(role.lower(), role), set())
        count = None
        if role != 'Student':
            count = sum(1 for _ in db.collection('users').where('role', 'in', [role] + old.get(role, [])).stream())
            staff += count
        rows.append({'role': role, 'name': name, 'icon': icon, 'purpose': purpose, 'where': where, 'how': how,
                     'can': [label for key, label in PERMISSION_LABELS if key in allowed] + extra, 'count': count})
    older = older_accounts(db)
    for row in rows:
        if row['role'] == 'Student':   # every account that isn't one of the others, without loading them
            row['count'] = max(db.collection('users').count() - staff - len(older), 0)
    return rows, older


def older_accounts(db):
    """Accounts that still hold a role nobody is given any more."""
    out = []
    for doc in db.collection('users').where('role', 'in', list(OLDER_ROLES)).stream():
        user = doc.to_dict() or {}
        role = getattr(user.get('role'), 'value', user.get('role'))
        name, does = OLDER_ROLES.get(role, (role, ''))
        out.append({'email': doc.id, 'name': user.get('name') or doc.id, 'role': name, 'does': does,
                    'active': user.get('is_active', True) is not False})
    return sorted(out, key=lambda a: a['email'])
