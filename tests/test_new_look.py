"""
tests/test_new_look.py — UPG-773 (one look: colour, texture, clear text) and
UPG-774 (small things that made the portal harder to use than it had to be).
"""
import datetime
import os
import re

import pytest

from tests.headless import _serve_static, chromium
from tests.test_integration_flow import _login, _unique, _user

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = open(os.path.join(ROOT, 'static/css/refresh.css'), encoding='utf-8').read()
LOOK = '/static/css/refresh.css'


# ── UPG-773: the look ──────────────────────────────────────────────────────

def _light(colour):
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(one, two):
    a, b = sorted((_light(one), _light(two)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _token(name, dark=False):
    where = CSS[CSS.index('[data-theme="dark"] {'):] if dark else CSS
    return re.search(rf'{name}:\s*([^;]+);', where)[1]


def _stops(name, dark=False):
    return re.findall(r'#[0-9a-f]{6}', _token(name, dark))


def test_text_on_every_gradient_and_every_kinds_colour_is_easy_to_read():
    white, gold_text = '#ffffff', '#001046'
    for name, dark in (('--grad-navy', False), ('--grad-button', False), ('--grad-button', True)):
        stops = _stops(name, dark)
        assert len(stops) >= 2
        for stop in stops:
            assert _contrast(white, stop) >= 4.5, (name, dark, stop)
    for stop in _stops('--grad-gold') + _stops('--grad-gold-hover'):
        assert _contrast(gold_text, stop) >= 4.5, stop
    kinds = ('technical', 'cultural', 'sports', 'management', 'general')
    colours = [_token(f'--cat-{k}').strip() for k in kinds]
    assert len(set(colours)) == len(kinds)                    # each kind is told apart
    for kind, colour in zip(kinds, colours):
        assert _contrast(colour, white) >= 4.5, kind
    for kind in kinds[:4]:                                    # the white picture on a banner
        for stop in _stops(f'--grad-{kind}')[:2]:
            assert _contrast(white, stop) >= 4.5, (kind, stop)


def test_every_page_loads_the_look_after_the_shared_styles_and_home_loads_it_last(real_app):
    client = real_app[0].test_client()
    for path in ('/', '/login', '/register', '/forgot_password', '/events', '/sports', '/tech', '/cultural'):
        html = client.get(path).get_data(as_text=True)
        assert html.count(LOOK) == 1, path
        assert html.index('/static/css/global.css') < html.index(LOOK), path
    home = client.get('/').get_data(as_text=True)
    head = home[:home.index('</head>')]
    after = head[head.index(LOOK):]
    assert '<style' not in after and 'rel="stylesheet"' not in after.split('>', 1)[1]


def test_the_look_stays_off_certificates_and_full_screen_screens():
    for page in ('participant/certificate.html', 'public/kiosk.html', 'live/leaderboard.html'):
        assert LOOK not in open(os.path.join(ROOT, 'templates', page), encoding='utf-8').read()


def test_the_look_respects_less_motion_and_printing():
    assert '@media (prefers-reduced-motion: no-preference)' in CSS
    outside = re.sub(r'@media \(prefers-reduced-motion: no-preference\) \{.*?\n\}', '', CSS, flags=re.S)
    assert 'transition:' not in outside and 'animation:' not in outside
    assert '@media print' in CSS


def test_a_category_page_says_its_kind_so_its_cards_take_that_colour(real_app):
    flask_app, db = real_app
    title = _unique('Look')
    db.collection('events').add({'title': title, 'category': 'Sports', 'status': 'registration_open',
                                 'event_type': 'sports', 'date': '2031-02-03'})
    html = flask_app.test_client().get('/sports').get_data(as_text=True)
    card = next(c for c in re.findall(r'<[^>]*data-category-event=.*?</article>|<[^>]*data-category-event=.*?</li>|<[^>]*data-category-event=[^>]*>', html, re.S))
    assert 'data-category="Sports"' in card
    assert '[data-category="Sports"]' in CSS


# ── UPG-774: easier to use ─────────────────────────────────────────────────

def test_no_page_claims_an_address_the_portal_does_not_have(real_app):
    client = real_app[0].test_client()
    for path in ('/', '/login', '/register', '/events'):
        html = client.get(path).get_data(as_text=True)
        assert 'events.snpsu.edu.in' not in html, path
        address = re.search(r'<link rel="canonical" href="(https?://[^/"]+)([^"]*)">', html)
        assert address and address[2] == path, path
    home = client.get('/').get_data(as_text=True)
    # WhatsApp and others only show a preview picture with its whole address
    assert re.search(r'property="og:image" content="https?://[^/"]+/static/snpsu-logo\.png"', home)


def _event(**more):
    day = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).date()
    ahead = lambda n: (day + datetime.timedelta(days=n)).isoformat()   # noqa: E731
    return dict({'status': 'registration_open', 'date': ahead(9), 'deadline': ahead(5)},
                **{k: ahead(v) if isinstance(v, int) and k in ('date', 'deadline', 'reg_opens') else v
                   for k, v in more.items()})


@pytest.mark.parametrize('event, badge, title', [
    (_event(), 'Registration open', 'Registration is open'),
    (_event(deadline=-1), 'Registration closed', 'Registration has closed'),
    (_event(reg_opens=2), 'Opens soon', 'Registration opens soon'),
    (_event(date=0, deadline=-1), 'Event day', "It's the event day"),
    (_event(date=0, deadline=0), 'Registration open', "It's the event day"),
    (_event(date=-3, deadline=-5), 'Event over', 'The event is over'),
])
def test_the_organisers_list_says_open_only_while_people_can_register(event, badge, title):
    import services_spoc_panel as panel
    now = panel.stage(event)
    assert panel.status_badge(event, now)[0] == badge
    assert panel.stage_title(event, now) == title


def test_the_organisers_page_greets_in_a_few_words(real_app):
    flask_app, db = real_app
    email = f"{_unique('look')}@test.edu"
    _user(db, email, 'ClubSPOC', name='Asha Rao')
    html = _login(flask_app, email, 'ClubSPOC').get('/spoc/dashboard').get_data(as_text=True)
    # one heading: the greeting is its small first line, and whose page it is stands under it
    assert re.search(r'<h1 class="home-hello" id="page-title">Good (morning|afternoon|evening), '
                     r"<span class=\"h4\">Asha Rao(&#39;|')s console</span></h1>", html)


@pytest.fixture
def browser():
    p, b = chromium()
    yield b
    b.close()
    p.stop()


def _show(context, html, path='/'):
    page = context.new_page()

    def handle(route):
        if route.request.resource_type == 'document':
            if route.request.method == 'POST':
                return route.fulfill(status=204)
            return route.fulfill(status=200, body=html, content_type='text/html; charset=utf-8')
        return _serve_static(route)
    page.route('**/*', handle)
    page.goto('http://localhost' + path)
    return page


def test_sign_in_remembers_the_role_but_not_an_admins(real_app, browser):
    html = real_app[0].test_client().get('/login').get_data(as_text=True)
    context = browser.new_context()

    def sign_in(role):
        page = _show(context, html, '/login')
        page.select_option('#roleSelect', role)
        page.evaluate("document.getElementById('roleSelect').form.dispatchEvent(new Event('submit', {cancelable: true}))")
        return page

    first = _show(context, html, '/login')
    assert first.input_value('#roleSelect') == '' and not first.is_visible('#roleRemembered')
    page = sign_in('Judge')
    page.close()
    again = _show(context, html, '/login')
    assert again.input_value('#roleSelect') == 'Judge' and again.is_visible('#roleRemembered')
    again.close()

    admin = sign_in('SuperAdmin')
    admin.reload()                                            # a mistyped password: still chosen
    assert admin.input_value('#roleSelect') == 'SuperAdmin'
    admin.wait_for_selector('#secretKeyDiv.show')
    kept = admin.evaluate("JSON.stringify(localStorage)")
    assert 'SuperAdmin' not in kept and '@' not in kept
    admin.close()
    assert _show(context, html, '/login').input_value('#roleSelect') == 'Judge'
    context.close()


def test_sign_in_for_a_students_page_has_student_chosen(real_app, browser):
    html = real_app[0].test_client().get('/login').get_data(as_text=True)
    context = browser.new_context()
    page = _show(context, html, '/login?next=/forms/register/abc')
    assert page.input_value('#roleSelect') == 'Student'
    other = _show(context, html, '/login?next=/spoc/dashboard')
    assert other.input_value('#roleSelect') == ''
    context.close()


def test_home_counts_the_days_to_an_event_like_its_own_page(browser):
    today = datetime.date.today()
    chips = ''.join(f'<b data-starts="{today + datetime.timedelta(days=n)}"></b>' for n in (0, 1, 2, 12, 20))
    context = browser.new_context()
    page = _show(context, f'<body>{chips}<script src="/static/js/pages/home.js"></script></body>')
    said = page.evaluate("[...document.querySelectorAll('b')].map(b => b.hidden ? null : b.textContent)")
    assert said == ['Today', 'Tomorrow', 'In 2 days', 'In 12 days', None]
    context.close()


def test_nothing_shows_below_the_register_bar_of_an_events_popup(browser):
    sheets = ''.join(f'<link rel="stylesheet" href="/static/css/{name}.css">' for name in ('global', 'event-details', 'refresh'))
    for width in (360, 1280):
        context = browser.new_context(viewport={'width': width, 'height': 700})
        page = _show(context, f'''<head>{sheets}</head><body><div class="modal-body" style="height:400px;overflow-y:auto">
            <div class="ev-fragment"><p style="height:1500px">Long</p><div class="ev-fragment__actions"><b>Free</b>
            <a class="btn">Register now</a></div></div></div></body>''')
        gaps = """() => { const box = document.querySelector('.modal-body').getBoundingClientRect(),
            bar = document.querySelector('.ev-fragment__actions').getBoundingClientRect();
            return [box.bottom - bar.bottom, bar.left - box.left, box.left + document.querySelector('.modal-body').clientWidth - bar.right].map(Math.round) }"""
        assert page.evaluate(gaps) == [0, 0, 0], width
        page.evaluate("document.querySelector('.modal-body').scrollTo(0, 9999)")
        assert page.evaluate(gaps) == [0, 0, 0], width
        context.close()


def test_on_a_phone_buttons_are_one_row_and_help_starts_folded(real_app, browser):
    flask_app, db = real_app
    email = f"{_unique('look')}@test.edu"
    _user(db, email, 'SuperAdmin', name='Dean Rao')
    admin = _login(flask_app, email, 'SuperAdmin').get('/admin/dashboard').get_data(as_text=True)
    email = f"{_unique('look')}@test.edu"
    _user(db, email, 'ClubSPOC', name='Asha Rao')
    spoc = _login(flask_app, email, 'ClubSPOC').get('/spoc/dashboard').get_data(as_text=True)

    phone = browser.new_context(viewport={'width': 390, 'height': 800}, is_mobile=True)
    page = _show(phone, admin, '/admin/dashboard')
    tops = page.evaluate("[...document.querySelectorAll('.page-head__actions > *')].map(b => Math.round(b.getBoundingClientRect().top))")
    assert len(tops) >= 3 and len(set(tops)) == 1      # there were more; five are in the menu now (UPG-842)
    assert page.evaluate("(row => row.scrollWidth > row.clientWidth)(document.querySelector('.page-head__actions'))")   # too wide for the phone, and still one row
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    first = page.evaluate("[...document.querySelectorAll('.page-head__actions > *')].sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left)[0].textContent.trim()")
    assert first == 'New event'
    assert not _show(phone, spoc, '/spoc/dashboard').evaluate("document.querySelector('details.page-help').open")
    phone.close()
    desk = browser.new_context(viewport={'width': 1280, 'height': 800})
    assert _show(desk, spoc, '/spoc/dashboard').evaluate("document.querySelector('details.page-help').open")
    desk.close()


# ── Plain words on a student's ticket and on the certificate check ─────────

def _ticket(flask_app, db, client, email, days):
    """A page of one student's ticket for an event `days` from today."""
    day = (datetime.date.today() + datetime.timedelta(days=days)).isoformat()
    event = db.collection('events').document()
    event.set({'title': 'Chess Open', 'category': 'Sports', 'status': 'registration_open', 'date': day, 'venue': 'Hall 2'})
    reg = db.collection('registrations').document()
    reg.set({'reg_id': reg.id, 'event_id': event.id, 'lead_name': 'Asha Rao', 'lead_email': email, 'member_count': 1,
             'team_name': 'Individual', 'status': 'Confirmed', 'payment_status': 'Free'})
    return client.get(f'/ticket/{reg.id}').get_data(as_text=True)


def test_a_ticket_says_when_its_qr_opens_and_its_buttons_and_footer_can_be_read(real_app, browser):
    flask_app, db = real_app
    email = f"{_unique('look')}@test.edu"
    _user(db, email, 'Student', name='Asha Rao')
    client = _login(flask_app, email, 'Student')
    html = _ticket(flask_app, db, client, email, 12)
    assert "Your QR code isn't open yet" in html and 'opens here 1 day before the event, on' in html and 'nothing to do until then' in html
    assert '1 person' in html and "You're registered" in html
    assert 'Locked' not in html and 'Person(s)' not in html and 'Powered by AI' not in html
    over = _ticket(flask_app, db, client, email, -3)
    assert 'The event is over' in over and 'open yet' not in over

    for width in (360, 390, 1280):
        context = browser.new_context(viewport={'width': width, 'height': 800})
        page = _show(context, html, '/ticket/x')
        got = page.evaluate("""() => { const all = s => [...document.querySelectorAll(s)];
            const light = c => { const p = c.match(/[\\d.]+/g).map(Number), a = p[3] === undefined ? 1 : p[3], on = [4, 11, 51];
                const [r, g, b] = on.map((v, i) => (p[i] * a + v * (1 - a)) / 255).map(v => v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
                return .2126 * r + .7152 * g + .0722 * b; };
            const contrast = e => (light(getComputedStyle(e).color) + .05) / (light('rgb(4, 11, 51)') + .05);
            return {tall: all('.action-row > *').filter(b => b.offsetParent).map(b => b.offsetHeight),
                    words: Math.min(...all('.site-footer, .site-footer a, .share-strip-wrap__label').map(contrast)),
                    gap: document.querySelector('.site-footer').getBoundingClientRect().top
                         - document.querySelector('.share-strip-wrap__btns').getBoundingClientRect().bottom,
                    over: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }""")
        assert len(got['tall']) >= 3 and all(44 <= t <= 50 for t in got['tall']), (width, got)    # each on one line, big enough for a thumb
        assert got['words'] >= 4.5 and got['gap'] >= 12 and got['over'] == 0, (width, got)
        context.close()


def test_a_certificate_that_is_not_found_is_said_in_plain_words_with_a_way_on(real_app):
    client = real_app[0].test_client()
    page = client.get('/verify').get_data(as_text=True)
    assert 'Type the number printed on the certificate' in page and '/verify/&lt;' not in page
    reply = client.get('/verify/SE-NOPE-0000')
    html = reply.get_data(as_text=True)
    assert reply.status_code == 404
    assert 'Invalid certificate number' in html                      # the verdict, for whoever checks it
    assert "We can't find this certificate" in html and 'No certificate has this number' in html
    assert 'href="/verify"' in html
    for word in ('hash', 'registry', 'credential', 'our system'):
        assert word not in html[html.index('failed-pill mb-4'):html.index('id="copy-toast"')], word


def test_a_real_certificate_is_not_called_invalid_when_the_portal_could_not_look(real_app, monkeypatch):
    import routes_verification
    class Away:
        def collection(self, name):
            raise RuntimeError('the database is away')
    monkeypatch.setattr(routes_verification, '_db', Away)
    reply = real_app[0].test_client().get(f"/verify/{'a1' * 32}")
    html = reply.get_data(as_text=True)
    assert reply.status_code == 500 and 'the database is away' not in html
    assert "We can't check this certificate just now" in html
    assert 'try again in a few minutes' in html
    assert 'invalid' not in html[html.index('failed-pill mb-4'):html.index('id="copy-toast"')].lower()


def test_a_time_is_written_once_when_the_end_is_the_same_as_the_start(real_app):
    flask_app, db = real_app
    day = datetime.date.today() + datetime.timedelta(days=9)

    def shown(**times):
        ref = db.collection('events').document()
        ref.set({'title': 'League', 'category': 'Sports', 'status': 'registration_open', 'date': day.isoformat(),
                 'end_date': (day + datetime.timedelta(days=5)).isoformat(), 'venue': 'Court', **times})
        page = flask_app.test_client().get(f'/event/{ref.id}').get_data(as_text=True)
        return re.search(r'fa-clock" aria-hidden="true"></i> ([^<]*)</span>', page)[1].strip()
    assert shown(time='10:30', end_time='10:30') == '10:30'
    assert shown(time='10:30', end_time='17:00') == '10:30 – 17:00'
    assert shown(time='10:30') == '10:30'
    home = open(os.path.join(ROOT, 'templates/index.html'), encoding='utf-8').read()
    assert 'serviceAccountKey' not in home and "The events can't be shown just now." in home


# ── A student's own lists ──────────────────────────────────────────────────

def test_my_events_has_the_soonest_first_and_a_ticket_for_each(real_app):
    from routes_participant import _ist_today
    flask_app, db = real_app
    email = f"{_unique('mine')}@test.edu"
    _user(db, email, 'Student', name='Asha Rao')

    def signed_up(title, first, last=None, **more):
        day = lambda n: (_ist_today() + datetime.timedelta(days=n)).isoformat()      # noqa: E731
        event = db.collection('events').document(_unique('ME'))
        event.set({'title': title, 'category': 'Technical', 'status': 'registration_open', 'date': day(first),
                   'end_date': day(first if last is None else last), 'venue': 'Hall 2'})
        db.collection('registrations').document(_unique('REG')).set(
            dict({'event_id': event.id, 'lead_name': 'Asha Rao', 'lead_email': email, 'status': 'Confirmed'}, **more))

    signed_up('Later', 9)
    signed_up('Over', -4)
    signed_up('Second day of three', -1, 1)
    signed_up('Today', 0)
    signed_up('Called off', 5, status='Cancelled')
    client = _login(flask_app, email, 'Student')
    tabs = client.get('/participant/api/my_events').get_json()
    titles = {tab: [r['event_title'] for r in tabs[tab]] for tab in ('upcoming', 'registered', 'cancelled')}
    assert titles == {'upcoming': ['Second day of three', 'Today', 'Later'],      # an event of three days is not over on its second
                      'registered': ['Later', 'Today', 'Second day of three', 'Over'], 'cancelled': ['Called off']}
    html = client.get('/participant/my_events').get_data(as_text=True)
    first_tab = html[html.index('id="upcoming" role="tabpanel"'):html.index('id="registered" role="tabpanel"')]
    assert re.findall(r'href="/ticket/([^"]+)"', first_tab) == [r['id'] for r in tabs['upcoming']]
    assert f"/ticket/{tabs['cancelled'][0]['id']}" not in html and 'Digital Badge' not in html
    # the calendar link is explained where it is offered, and is not a button at the top
    top = html[html.index('class="page-head'):html.index('id="eventsTab"')]
    own = html[html.index('data-own-calendar'):html.index('</details>', html.index('data-own-calendar'))]
    assert '/calendar/feed' not in top
    link = re.search(r'href="(/calendar/feed\.ics\?token=[^"]+)"', own).group(1)
    assert re.search(r'data-copy="https?://[^"/]+' + re.escape(link) + '"', own)      # the whole address, to paste elsewhere
    assert 'action="/calendar/feed/rotate"' in own and 'the old one stops working' in own


def test_a_certificate_card_names_the_event_first_and_has_two_main_buttons(real_app, browser):
    flask_app, db = real_app
    page = flask_app.jinja_env.get_template('certificates/mine.html')
    card = {'number': 'SE-AAAA-BBBB-CCCC-D', 'type_title': 'Certificate of Participation', 'event_title': 'Robo Race',
            'position': '', 'award_line': '', 'version': 1, 'issued_at': None, 'status': 'issued', 'name': 'Asha Rao',
            'pending': None, 'verify': 'https://portal.test/verify/SE-AAAA-BBBB-CCCC-D', 'linkedin_add': 'https://www.linkedin.com/profile/add?x=1'}
    with flask_app.test_request_context('/certificates/mine'):
        from flask import render_template
        html = render_template(page, certificates=[card])
    assert re.search(r'<h2[^>]*>Robo Race</h2>', html)

    context = browser.new_context(viewport={'width': 390, 'height': 800})
    page = _show(context, html, '/certificates/mine')
    seen = """() => [...document.querySelectorAll('.card .btn')].filter(b => b.offsetParent && b.checkVisibility()).map(b => b.firstChild.nextSibling.textContent.trim())"""
    assert page.evaluate(seen) == ['Download PDF', 'Share']
    page.click('text=Put it on LinkedIn')
    assert page.evaluate(seen) == ['Download PDF', 'Share', 'Add to my profile', 'Write a post', 'Save as a picture']
    # Share opens the phone's own list, and copies the link where there is none
    page.evaluate("() => { navigator.share = what => { window.shared = what; return Promise.resolve(); }; }")
    page.click('a[data-share]')
    assert page.evaluate('window.shared') == {'title': 'Certificate of Participation: Robo Race', 'url': card['verify']}
    page.evaluate("""() => { Object.defineProperty(navigator, 'share', {value: undefined, configurable: true});
        Object.defineProperty(navigator, 'clipboard', {value: {writeText: t => { window.copied = t; return Promise.resolve(); }}, configurable: true}); }""")
    page.click('a[data-share]')
    page.wait_for_selector('.se-toast.is-shown')
    assert page.evaluate('window.copied') == card['verify'] and 'Link copied' in page.inner_text('.se-toast')
    context.close()


# ── The pages of the people who run an event ───────────────────────────────

def _event_for(db, email, role, title, days, **more):
    from routes_participant import _ist_today
    db.collection('events').document(_unique('RUN')).set(dict({'title': title, 'category': 'Technical', 'status': 'published',
                    'date': (_ist_today() + datetime.timedelta(days=days)).isoformat(), 'venue': 'Hall 2',
                    'staff': [{'email': email, 'role': role, 'name': 'Ravi'}]}, **more))


def test_a_volunteers_page_starts_with_todays_event_and_has_the_helpdesk_once(real_app):
    flask_app, db = real_app
    email = f"{_unique('desk')}@test.edu"
    _user(db, email, 'Volunteer', name='Ravi')
    page = lambda: _login(flask_app, email, 'Volunteer').get('/coordinator/scanner').get_data(as_text=True)      # noqa: E731
    empty = page()
    empty = empty[empty.index('<main'):empty.index('</main>')]
    assert 'You have no event to scan for yet' in empty and 'class="stat-tile"' not in empty      # not three zeros
    assert empty.count('Walk-in helpdesk') == 1 and empty.count('href="/coordinator/on_spot"') == 1

    _event_for(db, email, 'Volunteer', 'Quiz today', 0)
    _event_for(db, email, 'Volunteer', 'Quiz later', 6)
    full = page()
    full = full[full.index('<main'):full.index('</main>')]
    order = [full.index(x) for x in ('class="stat-tile"', 'Quiz today', 'Walk-in helpdesk', 'Quiz later')]
    assert order == sorted(order) and full.count('Walk-in helpdesk') == 1


@pytest.mark.parametrize('role, path, tiles', [('Volunteer', '/coordinator/scanner', 3), ('Judge', '/judge/dashboard', 4),
                                               ('EventCoordinator', '/coordinator/dashboard', 3)])
def test_the_numbers_on_a_staff_page_are_one_short_row_on_a_phone(real_app, browser, role, path, tiles):
    flask_app, db = real_app
    email = f"{_unique('num')}@test.edu"
    _user(db, email, role, name='Ravi')
    _event_for(db, email, role, 'Robo Race', 0)
    html = _login(flask_app, email, role).get(path).get_data(as_text=True)
    for width in (360, 390, 1280):
        context = browser.new_context(viewport={'width': width, 'height': 800})
        got = _show(context, html, path).evaluate("""() => { const all = [...document.querySelectorAll('.stat-strip > .stat-tile')];
            const box = all.map(t => t.getBoundingClientRect()), strip = document.querySelector('.stat-strip').getBoundingClientRect();
            return {n: all.length, rows: new Set(box.map(b => Math.round(b.top))).size, tall: Math.round(strip.height),
                    cut: all.filter(t => t.scrollWidth > t.clientWidth + 1).length,
                    small: Math.min(...all.map(t => parseFloat(getComputedStyle(t.querySelector('.stat-tile__label')).fontSize))),
                    over: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }""")
        assert got['n'] == tiles and got['rows'] == 1 and not got['cut'] and got['over'] == 0, (width, got)
        assert got['small'] >= 11 and (width > 600 or got['tall'] <= 90), (width, got)
        context.close()


def test_on_a_phone_an_events_title_shows_once_and_the_coordinators_two_buttons_share_a_row(real_app, browser):
    from tests.headless import live_server
    from tests.test_phone_journey import PHONE, _login_in_browser, _routes
    flask_app, db = real_app
    email = f"{_unique('row')}@test.edu"
    _user(db, email, 'EventCoordinator', name='Ravi')
    _event_for(db, email, 'EventCoordinator', 'Robo Race', 3)
    event_id = next(d.id for d in db.collection('events').where('title', '==', 'Robo Race').stream()
                    if (d.to_dict().get('staff') or [{}])[0].get('email') == email)
    db.collection('registrations').document(_unique('REG')).set({'event_id': event_id, 'lead_name': 'Meera', 'lead_email': 'm@test.edu',
                                                                 'status': 'Confirmed'})
    path = """[...document.querySelectorAll('.ev-hero .crumbs li')].filter(li => li.offsetParent).map(li => li.innerText.trim())"""
    with live_server(flask_app) as server:
        for viewport, shown in ((PHONE, ['Home', 'Events']), ({'width': 1280, 'height': 800}, ['Home', 'Events', 'Robo Race'])):
            context = browser.new_context(viewport=viewport)
            _routes(context, server.url)
            page = context.new_page()
            page.goto(f'{server.url}/event/{event_id}')
            assert page.evaluate(path) == shown, viewport
            _login_in_browser(page, server.url, email, 'EventCoordinator')
            page.goto(f'{server.url}/coordinator/dashboard')
            sheet = page.locator(f'a[href="/coordinator/runsheet/{event_id}"]').bounding_box()
            message = page.locator(f'button[data-bs-target="#broadcastModal{event_id}"]').bounding_box()
            assert sheet['y'] == message['y'] and sheet['height'] == message['height'] >= 40, (viewport, sheet, message)
            assert page.evaluate('document.documentElement.scrollWidth') <= viewport['width']
            context.close()
