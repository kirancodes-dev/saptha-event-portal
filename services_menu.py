"""services_menu.py — the three-bar side menu (UPG-501).

One menu per role, in sections, so the app bar keeps only search, alerts,
theme and the user, and the page gets the whole width. Every item has a
one-line `detail` that the menu shows under its label, so people see what a
page is for before they open it.

`menu_for(role, signed_in, staff_roles)` returns a list of sections:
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
    _i('/results', 'fa-trophy', 'Past results', 'Winners of finished events'),
    _i('/clubs', 'fa-people-group', 'Clubs', 'Club pages, members and how to join'),
]}

_HELP = _i('/help', 'fa-circle-question', 'Help', 'Short answers, and who to ask')   # UPG-852

_ACCOUNT = {'title': 'Account', 'items': [
    _i('/profile/', 'fa-user-circle', 'Profile', 'Your name, photo and password'),
    _HELP,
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
            _i('/results', 'fa-trophy', 'Past results', 'Winners of finished events'),
            _i('/clubs', 'fa-people-group', 'Clubs', 'Club pages and how to join'),
        ]},
        {'title': 'Account', 'items': [
            _i('/login', 'fa-sign-in-alt', 'Log in', 'Students, organisers and staff'),
            _HELP,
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
            _i('/reports/events', 'fa-table-list', 'Event summary report', 'One line per event, with downloads'),
            _i('/admin/report', 'fa-file-alt', 'A4 report', 'The printable summary report'),
        ]},
        {'title': 'Events', 'items': [
            _i('/admin/events', 'fa-calendar-check', 'All events', 'Every event, by status'),
            _APPROVALS,
            _i('/admin/registrations', 'fa-ticket', 'Registrations', 'Every registration, searchable'),
            _i('/results', 'fa-trophy', 'Past results', 'Winners of finished events'),
        ]},
        {'title': 'Money', 'items': [
            _i('/admin/payments', 'fa-receipt', 'Payments and refunds', 'Online payments, refunds, exports'),
            _i('/admin/budgets', 'fa-wallet', 'Budgets', 'Budget against actual for every event'),
            _i('/admin/sponsors', 'fa-handshake', 'Sponsors', 'Sponsors and what they gave'),
        ]},
        {'title': 'Campus', 'items': [
            _i('/admin/users', 'fa-users', 'Users', 'Accounts, roles and invites'),
            _i('/admin/roles', 'fa-user-lock', 'Who can do what', 'The five roles and what each one opens'),
            _i('/admin/org_units', 'fa-sitemap', 'Departments and clubs', 'Add them and put someone in charge'),
            _i('/admin/approval_chain', 'fa-list-ol', 'Approval steps', 'Who approves events, in what order'),
            _i('/admin/event_templates', 'fa-bookmark', 'Event templates', 'Ready-made set-ups every SPOC can start from'),
            _i('/admin/venues', 'fa-map-marker-alt', 'Venues', 'Campuses, buildings and rooms'),
            _i('/admin/venues/calendar', 'fa-calendar-week', 'Room calendar', 'Which rooms are free this week'),
            _i('/admin/send_email', 'fa-bullhorn', 'Announcements', 'Email or notify students'),
        ]},
        {'title': 'Reports and publicity', 'items': [      # were only on the dashboard, off a phone's edge (UPG-842)
            _i('/naac/', 'fa-file-lines', 'NAAC reports', 'Event reports for accreditation'),
            _i('/impact/dashboard', 'fa-seedling', 'Impact', 'What all the events added up to'),
            _i('/certificates/reports/counts', 'fa-award', 'Certificate counts', 'How many were given, by event'),
            _i('/reach/settings', 'fa-share-nodes', 'Public pages', 'What visitors see under each page'),
            _i('/whatsapp/settings', 'fa-comment-dots', 'WhatsApp', 'Messages to people who asked for them'),
        ]},
        {'title': 'System', 'items': [
            _i('/admin/institution', 'fa-university', 'Institution setup', 'Name, logo, colours and contacts'),
            _i('/admin/website-feedback', 'fa-comments', 'Website feedback', 'What people say about the portal'),
            _i('/admin/system', 'fa-server', 'System status', 'Email, jobs and integrations'),
            _i('/diag/email', 'fa-stethoscope', 'Email test', 'Send yourself one and see if it goes out'),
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


def _helping(staff_roles):
    """What someone on an event's staff gets beside their own pages (UPG-630, UPG-632)."""
    items = []
    if 'EventCoordinator' in staff_roles:
        items.append(_i('/coordinator/dashboard', 'fa-clipboard-check', 'Coordinator desk',
                        'Registrations and check-in for your events'))
        items.append(_i('/coordinator/on_spot', 'fa-user-plus', 'Walk-ins', 'Register someone at the desk'))
    if 'EventCoordinator' in staff_roles or 'Volunteer' in staff_roles:
        items.append(_i('/coordinator/scanner', 'fa-qrcode', 'Scanner', 'Check people in with their QR ticket'))
    if 'Judge' in staff_roles:
        items.append(_i('/judge/dashboard', 'fa-gavel', 'Judge panel', 'Teams to score and your scores so far'))
    return [{'title': 'Events you help run', 'items': items}] if items else []


def _own(role):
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


def menu_for(role, signed_in, staff_roles=()):
    """The side menu for a role, with what this person helps with at events
    after their own first section. Signed out: the public pages and Log in."""
    if not signed_in:
        return _guest()
    sections = _own(role)
    own = {item['href'] for section in sections for item in section['items']}
    extra = [dict(section, items=[i for i in section['items'] if i['href'] not in own])
             for section in _helping(staff_roles or ())]
    return sections[:1] + [section for section in extra if section['items']] + sections[1:]


def with_events(sections, events):
    """The SPOC menu with a "Your events" section after the first one (UPG-560).

    `events` is what the console last saved in the session: up to 8 events still
    to run, soonest first, as {'id', 'title', 'date', 'badge'}. Each opens that
    event in the console. With none, the menu is unchanged.
    """
    items = []
    for e in (events or [])[:8]:
        if not isinstance(e, dict) or not e.get('id'):
            continue
        detail = ' · '.join(x for x in (str(e.get('date') or 'Date not set'), str(e.get('badge') or '')) if x)
        items.append(_i(f"/spoc/dashboard#event-{e['id']}", 'fa-calendar-day',
                        str(e.get('title') or 'Untitled event'), detail))
    if not items:
        return sections
    return sections[:1] + [{'title': 'Your events', 'items': items}] + sections[1:]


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


# The student's and visitor's menu in Kannada and Hindi (UPG-520; the student
# journey is translated since UPG-173). A line with no entry stays in English.
MENU_TEXT = {
    'My space': {'kn': 'ನನ್ನ ಸ್ಥಳ', 'hi': 'मेरा स्थान'},
    # A student on an event's staff (UPG-630)
    'Events you help run': {'kn': 'ನೀವು ಸಹಾಯ ಮಾಡುವ ಕಾರ್ಯಕ್ರಮಗಳು', 'hi': 'आप जिन कार्यक्रमों में मदद करते हैं'},
    'Coordinator desk': {'kn': 'ಸಂಯೋಜಕರ ಡೆಸ್ಕ್', 'hi': 'समन्वयक डेस्क'},
    'Registrations and check-in for your events': {'kn': 'ನಿಮ್ಮ ಕಾರ್ಯಕ್ರಮಗಳ ನೋಂದಣಿ ಮತ್ತು ಚೆಕ್-ಇನ್',
                                                   'hi': 'आपके कार्यक्रमों के पंजीकरण और चेक-इन'},
    'Walk-ins': {'kn': 'ಸ್ಥಳದಲ್ಲೇ ನೋಂದಣಿ', 'hi': 'मौके पर पंजीकरण'},
    'Register someone at the desk': {'kn': 'ಡೆಸ್ಕ್‌ನಲ್ಲಿ ಒಬ್ಬರನ್ನು ನೋಂದಾಯಿಸಿ', 'hi': 'डेस्क पर किसी का पंजीकरण करें'},
    'Scanner': {'kn': 'ಸ್ಕ್ಯಾನರ್', 'hi': 'स्कैनर'},
    'Check people in with their QR ticket': {'kn': 'QR ಟಿಕೆಟ್‌ನಿಂದ ಜನರನ್ನು ಚೆಕ್-ಇನ್ ಮಾಡಿ', 'hi': 'QR टिकट से लोगों का चेक-इन करें'},
    'Judge panel': {'kn': 'ತೀರ್ಪುಗಾರರ ಪುಟ', 'hi': 'निर्णायक पैनल'},
    'Teams to score and your scores so far': {'kn': 'ಅಂಕ ನೀಡಬೇಕಾದ ತಂಡಗಳು ಮತ್ತು ಈವರೆಗಿನ ನಿಮ್ಮ ಅಂಕಗಳು',
                                              'hi': 'जिन टीमों को अंक देने हैं और अब तक आपके अंक'},
    'Discover': {'kn': 'ಅನ್ವೇಷಿಸಿ', 'hi': 'खोजें'},
    'Account': {'kn': 'ಖಾತೆ', 'hi': 'खाता'},
    'Dashboard': {'kn': 'ಡ್ಯಾಶ್‌ಬೋರ್ಡ್', 'hi': 'डैशबोर्ड'},
    'Your next events and things to do': {'kn': 'ನಿಮ್ಮ ಮುಂದಿನ ಕಾರ್ಯಕ್ರಮಗಳು ಮತ್ತು ಮಾಡಬೇಕಾದವು',
                                          'hi': 'आपके अगले कार्यक्रम और करने के काम'},
    'My events': {'kn': 'ನನ್ನ ಕಾರ್ಯಕ್ರಮಗಳು', 'hi': 'मेरे कार्यक्रम'},
    'Tickets, QR codes, teams and changes': {'kn': 'ಟಿಕೆಟ್, QR ಕೋಡ್, ತಂಡಗಳು ಮತ್ತು ಬದಲಾವಣೆಗಳು',
                                             'hi': 'टिकट, QR कोड, टीम और बदलाव'},
    'Certificates': {'kn': 'ಪ್ರಮಾಣಪತ್ರಗಳು', 'hi': 'प्रमाणपत्र'},
    'Download and share your certificates': {'kn': 'ನಿಮ್ಮ ಪ್ರಮಾಣಪತ್ರಗಳನ್ನು ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ ಮತ್ತು ಹಂಚಿಕೊಳ್ಳಿ',
                                             'hi': 'अपने प्रमाणपत्र डाउनलोड करें और साझा करें'},
    'Activity points': {'kn': 'ಚಟುವಟಿಕೆ ಅಂಕಗಳು', 'hi': 'गतिविधि अंक'},
    'AICTE points and hours you earned': {'kn': 'ನೀವು ಗಳಿಸಿದ AICTE ಅಂಕಗಳು ಮತ್ತು ಗಂಟೆಗಳು',
                                          'hi': 'आपके अर्जित AICTE अंक और घंटे'},
    'Transcript': {'kn': 'ಪ್ರತಿಲೇಖನ', 'hi': 'प्रतिलेख'},
    'One verified PDF of everything you did': {'kn': 'ನೀವು ಮಾಡಿದ ಎಲ್ಲದರ ಒಂದು ಪರಿಶೀಲಿತ PDF',
                                               'hi': 'आपकी सभी गतिविधियों का एक सत्यापित PDF'},
    'On-duty letters': {'kn': 'ಆನ್-ಡ್ಯೂಟಿ ಪತ್ರಗಳು', 'hi': 'ऑन-ड्यूटी पत्र'},
    'OD letters for events in class hours': {'kn': 'ತರಗತಿ ಸಮಯದ ಕಾರ್ಯಕ್ರಮಗಳಿಗೆ OD ಪತ್ರಗಳು',
                                             'hi': 'कक्षा के समय के कार्यक्रमों के लिए OD पत्र'},
    'Volunteer': {'kn': 'ಸ್ವಯಂಸೇವಕ', 'hi': 'स्वयंसेवक'},
    'Sign up for shifts at events': {'kn': 'ಕಾರ್ಯಕ್ರಮಗಳಲ್ಲಿ ಪಾಳಿಗಳಿಗೆ ಹೆಸರು ನೋಂದಾಯಿಸಿ',
                                     'hi': 'कार्यक्रमों में शिफ्ट के लिए नाम दें'},
    'Home': {'kn': 'ಮುಖಪುಟ', 'hi': 'होम'},
    'What is happening on campus': {'kn': 'ಕ್ಯಾಂಪಸ್‌ನಲ್ಲಿ ಏನು ನಡೆಯುತ್ತಿದೆ', 'hi': 'कैंपस में क्या हो रहा है'},
    'Events': {'kn': 'ಕಾರ್ಯಕ್ರಮಗಳು', 'hi': 'कार्यक्रम'},
    'Everything open for registration': {'kn': 'ನೋಂದಣಿಗೆ ತೆರೆದಿರುವ ಎಲ್ಲವೂ', 'hi': 'पंजीकरण के लिए खुले सभी'},
    'Open events': {'kn': 'ಮುಕ್ತ ಕಾರ್ಯಕ್ರಮಗಳು', 'hi': 'खुले कार्यक्रम'},
    'Events outside students can join': {'kn': 'ಹೊರಗಿನ ವಿದ್ಯಾರ್ಥಿಗಳು ಸೇರಬಹುದಾದ ಕಾರ್ಯಕ್ರಮಗಳು',
                                         'hi': 'बाहर के छात्र जिनमें भाग ले सकते हैं'},
    'Calendar': {'kn': 'ಕ್ಯಾಲೆಂಡರ್', 'hi': 'कैलेंडर'},
    'Events by date': {'kn': 'ದಿನಾಂಕದ ಪ್ರಕಾರ ಕಾರ್ಯಕ್ರಮಗಳು', 'hi': 'तारीख के अनुसार कार्यक्रम'},
    'Events by date, add them to your calendar': {'kn': 'ದಿನಾಂಕದ ಪ್ರಕಾರ ಕಾರ್ಯಕ್ರಮಗಳು, ನಿಮ್ಮ ಕ್ಯಾಲೆಂಡರ್‌ಗೆ ಸೇರಿಸಿ',
                                                  'hi': 'तारीख के अनुसार कार्यक्रम, अपने कैलेंडर में जोड़ें'},
    'Past results': {'kn': 'ಹಿಂದಿನ ಫಲಿತಾಂಶಗಳು', 'hi': 'पिछले परिणाम'},
    'Winners of finished events': {'kn': 'ಮುಗಿದ ಕಾರ್ಯಕ್ರಮಗಳ ವಿಜೇತರು', 'hi': 'समाप्त कार्यक्रमों के विजेता'},
    'Clubs': {'kn': 'ಕ್ಲಬ್‌ಗಳು', 'hi': 'क्लब'},
    'Club pages and how to join': {'kn': 'ಕ್ಲಬ್ ಪುಟಗಳು ಮತ್ತು ಸೇರುವುದು ಹೇಗೆ', 'hi': 'क्लब पेज और जुड़ने का तरीका'},
    'Club pages, members and how to join': {'kn': 'ಕ್ಲಬ್ ಪುಟಗಳು, ಸದಸ್ಯರು ಮತ್ತು ಸೇರುವುದು ಹೇಗೆ',
                                            'hi': 'क्लब पेज, सदस्य और जुड़ने का तरीका'},
    'Profile': {'kn': 'ಪ್ರೊಫೈಲ್', 'hi': 'प्रोफ़ाइल'},
    'Your name, photo and password': {'kn': 'ನಿಮ್ಮ ಹೆಸರು, ಫೋಟೋ ಮತ್ತು ಪಾಸ್‌ವರ್ಡ್', 'hi': 'आपका नाम, फ़ोटो और पासवर्ड'},
    'Log out': {'kn': 'ಲಾಗ್ ಔಟ್', 'hi': 'लॉग आउट'},
    'Sign out on this device': {'kn': 'ಈ ಸಾಧನದಲ್ಲಿ ಸೈನ್ ಔಟ್ ಮಾಡಿ', 'hi': 'इस डिवाइस पर साइन आउट करें'},
    'Help': {'kn': 'ಸಹಾಯ', 'hi': 'सहायता'},
    'Short answers, and who to ask': {'kn': 'ಚಿಕ್ಕ ಉತ್ತರಗಳು, ಮತ್ತು ಯಾರನ್ನು ಕೇಳಬೇಕು', 'hi': 'छोटे उत्तर, और किससे पूछें'},
    'Log in': {'kn': 'ಲಾಗ್ ಇನ್', 'hi': 'लॉग इन'},
    'Students, organisers and staff': {'kn': 'ವಿದ್ಯಾರ್ಥಿಗಳು, ಸಂಘಟಕರು ಮತ್ತು ಸಿಬ್ಬಂದಿ', 'hi': 'छात्र, आयोजक और स्टाफ़'},
}


def localised(sections, locale):
    """The menu with its words in `locale` where MENU_TEXT has them. `spoken` names the
    words that are, so that they are read aloud in that language (UPG-778)."""
    if locale not in ('kn', 'hi'):
        return sections

    def tr(text):
        return MENU_TEXT.get(text, {}).get(locale, text)

    def spoken(words, *names):
        return {name: locale for name in names if locale in MENU_TEXT.get(words[name], {})}
    return [dict(sec, title=tr(sec['title']), spoken=spoken(sec, 'title'),
                 items=[dict(it, label=tr(it['label']), detail=tr(it['detail']), spoken=spoken(it, 'label', 'detail'))
                        for it in sec['items']])
            for sec in sections]
