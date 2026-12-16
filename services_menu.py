"""services_menu.py — the three-bar side menu (UPG-501).

One menu per role, in sections, so the app bar keeps only search, alerts,
theme and the user, and the page gets the whole width. Every item has a
one-line `detail` that the menu shows under its label, so people see what a
page is for before they open it.

`menu_for(role, signed_in)` returns a list of sections:
    [{'title': str, 'items': [{'href', 'icon', 'label', 'detail'}]}]
`is_current(href, path)` says whether an item is the page being shown.
"""

STUDENT_ROLES = ('Student', 'Participant')
SPOC_ROLES = ('ClubSPOC', 'SPOC', 'UnitAdmin', 'EventOrganizer')
COORD_ROLES = ('EventCoordinator', 'Coordinator')
ADMIN_ROLES = ('SuperAdmin', 'Super Admin', 'Admin', 'UniversityAdmin')
IQAC_ROLES = ('IQACCoordinator', 'DepartmentAdmin')


def _i(href, icon, label, detail):
    return {'href': href, 'icon': icon, 'label': label, 'detail': detail}


_DISCOVER = {'title': 'Discover', 'items': [
    _i('/events', 'fa-compass', 'Events', 'Everything open for registration'),
    _i('/calendar', 'fa-calendar-alt', 'Calendar', 'Events by date, add them to your calendar'),
    _i('/results', 'fa-trophy', 'Results', 'Winners of finished events'),
    _i('/clubs', 'fa-people-group', 'Clubs', 'Club pages, members and how to join'),
]}

_ACCOUNT = {'title': 'Account', 'items': [
    _i('/profile/', 'fa-user-circle', 'Profile', 'Your name, photo and password'),
    _i('/logout', 'fa-sign-out-alt', 'Log out', 'Sign out on this device'),
]}

_APPROVALS = _i('/approvals', 'fa-stamp', 'Approvals', 'Events waiting for your approval')


def _guest():
    return [
        {'title': 'Discover', 'items': [
            _i('/', 'fa-home', 'Home', 'What is happening on campus'),
            _i('/events', 'fa-compass', 'Events', 'Everything open for registration'),
            _i('/open-events', 'fa-globe', 'Open events', 'Events outside students can join'),
            _i('/calendar', 'fa-calendar-alt', 'Calendar', 'Events by date'),
            _i('/results', 'fa-trophy', 'Results', 'Winners of finished events'),
            _i('/clubs', 'fa-people-group', 'Clubs', 'Club pages and how to join'),
        ]},
        {'title': 'Account', 'items': [
            _i('/login', 'fa-sign-in-alt', 'Log in', 'Students, organisers and staff'),
        ]},
    ]


def _student():
    return [
        {'title': 'My space', 'items': [
            _i('/participant/dashboard', 'fa-th-large', 'Dashboard', 'Your next events and things to do'),
            _i('/participant/my_events', 'fa-ticket-alt', 'My events', 'Tickets, QR codes, teams and changes'),
            _i('/certificates/mine', 'fa-award', 'Certificates', 'Download and share your certificates'),
            _i('/participant/activity_points', 'fa-star', 'Activity points', 'AICTE points and hours you earned'),
            _i('/participant/transcript', 'fa-scroll', 'Transcript', 'One verified PDF of everything you did'),
            _i('/participant/od', 'fa-file-signature', 'On-duty letters', 'OD letters for events in class hours'),
            _i('/volunteer', 'fa-hands-helping', 'Volunteer', 'Sign up for shifts at events'),
        ]},
        _DISCOVER,
        _ACCOUNT,
    ]


def _spoc():
    return [
        {'title': 'Run events', 'items': [
            _i('/spoc/dashboard', 'fa-th-large', 'Console', 'Your events and what needs you'),
            _i('/spoc/create_event', 'fa-plus-circle', 'Create event', 'Start a new event in the wizard'),
            _i('/spoc/analytics', 'fa-chart-column', 'Analytics', 'Registrations, attendance and feedback'),
            _i('/spoc/budgets', 'fa-wallet', 'Budgets', 'Budget, expenses and sponsor money per event'),
        ]},
        _DISCOVER,
        {'title': 'Account', 'items': [
            _i('/spoc/profile', 'fa-id-badge', 'SPOC profile', 'Your club or unit details'),
        ] + _ACCOUNT['items']},
    ]


def _coordinator():
    return [
        {'title': 'Event day', 'items': [
            _i('/coordinator/dashboard', 'fa-th-large', 'Dashboard', 'Your events, registrations and exports'),
            _i('/coordinator/scanner', 'fa-qrcode', 'Scanner', 'Check people in with their QR ticket'),
            _i('/coordinator/on_spot', 'fa-user-plus', 'Walk-ins', 'Register someone at the desk'),
        ]},
        _DISCOVER,
        _ACCOUNT,
    ]


def _volunteer():
    return [
        {'title': 'Event day', 'items': [
            _i('/coordinator/scanner', 'fa-qrcode', 'Scanner', 'Check people in with their QR ticket'),
            _i('/volunteer', 'fa-hands-helping', 'Shifts', 'Your shifts and open volunteer slots'),
        ]},
        _DISCOVER,
        _ACCOUNT,
    ]


def _judge():
    return [
        {'title': 'Judging', 'items': [
            _i('/judge/dashboard', 'fa-gavel', 'Judge panel', 'Teams to score and your scores so far'),
        ]},
        _DISCOVER,
        _ACCOUNT,
    ]


def _iqac():
    return [
        {'title': 'Reports', 'items': [
            _i('/naac/', 'fa-file-lines', 'NAAC reports', 'AQAR tables with evidence'),
            _i('/naac/report', 'fa-table', 'Report builder', 'Pick the columns and export'),
            _APPROVALS,
        ]},
        _DISCOVER,
        _ACCOUNT,
    ]


def _admin():
    return [
        {'title': 'Overview', 'items': [
            _i('/admin/dashboard', 'fa-th-large', 'Admin home', 'What needs attention today'),
            _i('/admin/analytics', 'fa-chart-line', 'Analytics', 'Figures across all events, with exports'),
            _i('/admin/report', 'fa-file-alt', 'A4 report', 'The printable summary report'),
        ]},
        {'title': 'Events', 'items': [
            _i('/admin/events', 'fa-calendar-check', 'All events', 'Every event, by status'),
            _APPROVALS,
            _i('/admin/registrations', 'fa-ticket', 'Registrations', 'Every registration, searchable'),
            _i('/results', 'fa-trophy', 'Results', 'Winners of finished events'),
        ]},
        {'title': 'Money', 'items': [
            _i('/admin/payments', 'fa-receipt', 'Payments and refunds', 'Online payments, refunds, exports'),
            _i('/admin/budgets', 'fa-wallet', 'Budgets', 'Budget against actual for every event'),
            _i('/admin/sponsors', 'fa-handshake', 'Sponsors', 'Sponsors and what they gave'),
        ]},
        {'title': 'Campus', 'items': [
            _i('/admin/users', 'fa-users', 'Users', 'Accounts, roles and invites'),
            _i('/admin/org_units', 'fa-sitemap', 'Units and roles', 'Departments, clubs and who runs them'),
            _i('/admin/approval_chain', 'fa-list-ol', 'Approval steps', 'Who approves events, in what order'),
            _i('/admin/venues', 'fa-map-marker-alt', 'Venues', 'Campuses, buildings and rooms'),
            _i('/admin/venues/calendar', 'fa-calendar-week', 'Room calendar', 'Which rooms are free this week'),
            _i('/admin/send_email', 'fa-bullhorn', 'Announcements', 'Email or notify students'),
        ]},
        {'title': 'System', 'items': [
            _i('/admin/system', 'fa-server', 'System status', 'Email, jobs and integrations'),
            _i('/admin/audit_log', 'fa-clipboard-list', 'Audit log', 'Who changed what, and when'),
        ]},
        {'title': 'Other views', 'items': [
            _i('/spoc/dashboard', 'fa-briefcase', 'SPOC console', 'Run events as an organiser'),
            _i('/coordinator/dashboard', 'fa-clipboard-check', 'Coordinator view', 'Event-day desk'),
            _i('/judge/dashboard', 'fa-gavel', 'Judge panel', 'Scoring as a judge sees it'),
            _i('/participant/dashboard', 'fa-user-graduate', 'Student view', 'The portal as a student sees it'),
        ]},
        _ACCOUNT,
    ]


def menu_for(role, signed_in):
    """The side menu for a role. Signed out: the public pages and Log in."""
    if not signed_in:
        return _guest()
    if role in STUDENT_ROLES:
        return _student()
    if role in SPOC_ROLES:
        return _spoc()
    if role in COORD_ROLES:
        return _coordinator()
    if role == 'Volunteer':
        return _volunteer()
    if role == 'Judge':
        return _judge()
    if role in IQAC_ROLES:
        return _iqac()
    if role in ADMIN_ROLES:
        return _admin()
    return [{'title': 'Menu', 'items': [_i('/dashboard', 'fa-th-large', 'Dashboard', 'Your home page')]},
            _DISCOVER, _ACCOUNT]


def is_current(href, path):
    """True when `href` is the page at `path` (or a page under it)."""
    if not path:
        return False
    if href == '/':
        return path == '/'
    base = href.rstrip('/')
    return path == href or path == base or path.startswith(base + '/')


def current_href(sections, path):
    """The one item to mark as the current page: the longest href that matches."""
    best = ''
    for section in sections:
        for item in section['items']:
            href = item['href']
            if is_current(href, path) and len(href) > len(best):
                best = href
    return best
