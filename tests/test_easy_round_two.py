"""UPG-852: what still got in a newcomer's way after the first round. A paid
event nobody could pay, a confirmation without the ticket, a form builder made
for a wide screen, pages the dark theme left unreadable, and no page to ask for
help on."""
import datetime
import re
import types

import pytest

from tests.headless import until
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

PHONE = {'width': 375, 'height': 812}


@pytest.fixture
def site(real_app):
    app, db = real_app
    s = types.SimpleNamespace(app=app, db=db, spoc=f"{_unique('roundtwo')}@test.edu")
    _user(db, s.spoc, 'ClubSPOC', name='Leela Nair')
    s.client = _login(app, s.spoc, 'ClubSPOC')

    def event(date='2031-06-01', team=False, fee=0, **fields):
        event_id = _create_event(s.client, db, _unique('Round two'), date, fee=fee, team=team)
        if fields:
            db.collection('events').document(event_id).update(fields)
        return event_id

    def student(name='Asha Rao'):
        email = f"{_unique('student')}@test.edu"
        _user(db, email, 'Student', name=name)
        return email, _login(app, email, 'Student')
    s.event, s.student = event, student
    s.ev = lambda event_id: db.collection('events').document(event_id).get().to_dict()
    return s


@pytest.fixture(scope='module')
def browser():
    from tests.headless import chromium
    p, browser = chromium()
    yield browser
    browser.close()
    p.stop()


@pytest.fixture
def screen(site, browser):
    """`screen(email, role)`: a page signed in as them, on a phone unless told otherwise."""
    from tests.headless import live_server
    opened = []
    with live_server(site.app) as server:
        def open_(email=None, role='Student', size=PHONE, dark=False):
            context = browser.new_context(viewport=size, reduced_motion='reduce')
            opened.append(context)
            _routes(context, server.url)
            context.add_init_script("localStorage.setItem('spoc-dashboard-tour-completed', 'true');"
                                    + ("localStorage.setItem('ds-theme', 'dark');" if dark else ''))
            page = context.new_page()
            page.set_default_timeout(8000)
            page.asked, page.errors = [], []
            page.on('pageerror', lambda e: page.errors.append(str(e)))
            page.home = server.url
            if email:
                _login_in_browser(page, server.url, email, role)
            return page
        yield open_
        for context in opened:
            context.close()


def _html(client, path):
    answer = client.get(path)
    assert answer.status_code == 200, (path, answer.status_code, answer.headers.get('Location'))
    return answer.get_data(as_text=True).replace('&#39;', "'").replace('&#34;', '"')


def _part(html, mark):
    """The element carrying this data- mark, up to its closing tag."""
    found = re.search(rf'<(\w+)[^>]*\b{mark}\b.*?</\1>', html, re.S)
    return found.group(0) if found else ''


# ── A fee nobody can pay ─────────────────────────────────────────────────────

ORGANISER = {'name': 'Music Club', 'email': 'music@test.edu', 'phone': '+91 80 1234 5678'}


def _pending(client, event_id, email):
    with client.session_transaction() as s:
        s['pending_reg_data'] = {'event_id': event_id, 'lead_email': email, 'lead_name': 'Asha Rao', 'members': []}


def test_a_fee_nobody_can_pay_is_said_first_with_whom_to_ask(site):
    event = site.event(fee=200, organizer=ORGANISER)
    email, student = site.student()
    form = _html(student, f'/forms/register/{event}')
    said = _part(form, 'data-no-way-to-pay')
    assert "can't be paid here yet" in said and 'mailto:music@test.edu' in said and 'tel:+918012345678' in said
    assert form.index('data-no-way-to-pay') < form.index('<fieldset class="reg-section')
    _pending(student, event, email)
    checkout = _html(student, f'/payment/checkout/{event}')
    assert 'mailto:music@test.edu' in _part(checkout, 'data-no-way-to-pay')
    assert re.search(r'id="rzp-section" class="d-none"', checkout)                       # no button that only refuses


def test_with_a_upi_id_nothing_is_said_and_they_can_pay(site):
    event = site.event(fee=200, organizer=ORGANISER, upi={'vpa': 'club@oksbi', 'payee': 'Club'})
    email, student = site.student()
    assert 'data-no-way-to-pay' not in _html(student, f'/forms/register/{event}')
    _pending(student, event, email)
    checkout = _html(student, f'/payment/checkout/{event}')
    assert 'data-no-way-to-pay' not in checkout and 'club@oksbi' in checkout
    assert 'data-no-way-to-pay' not in _html(student, f'/forms/register/{site.event()}')   # a free event


def test_the_organiser_hears_that_nobody_can_pay_and_where_to_mend_it(site):
    event = site.event(fee=200)
    mend = f'/payment/upi/settings/{event}'
    assert mend in _part(_html(site.client, f'/spoc/event/{event}/review'), 'data-no-way-to-pay')
    from services_event_steps import next_steps
    for stage in ('draft', 'open'):
        steps = next_steps(event, site.ev(event), stage)
        assert ('Choose how people pay', mend) in [step[:2] for step in steps], stage
        assert next_steps(event, dict(site.ev(event), upi={'vpa': 'club@oksbi'}), stage) == [
            step for step in steps if step[1] != mend]
    assert site.client.get(mend).status_code == 200


def test_a_practice_payment_says_so_before_it_is_pressed(site, monkeypatch):
    monkeypatch.setenv('PAYMENT_SIMULATION', '1')
    event = site.event(fee=200)
    email, student = site.student()
    _pending(student, event, email)
    checkout = _html(student, f'/payment/checkout/{event}')
    assert 'takes no money' in _part(checkout, 'data-test-payment')
    assert 'Razorpay payment window' not in checkout and 'data-no-way-to-pay' not in checkout


def test_the_demo_can_show_a_payment(tmp_path):
    import demo
    env = demo.settings(str(tmp_path), 5001)
    assert env['PAYMENT_SIMULATION'] == 'true' and env['FLASK_ENV'] != 'production'


# ── Getting in, and getting to the ticket ────────────────────────────────────

def test_the_confirmation_opens_the_ticket(site):
    _, student = site.student()
    done = {'reg_id': 'REG-1', 'event_title': 'Open Mic', 'event_date': '2031-06-01', 'event_time': '', 'venue': 'Hall',
            'confirmation_failed': False, 'is_new_user': False, 'login_email': '', 'ticket': {'key': 'open'}}
    for new, there in ((False, True), (True, False)):        # a new account has no password to open it with yet
        with student.session_transaction() as s:
            s['reg_confirmed'] = dict(done, is_new_user=new)
        page = _html(student, '/registration/confirmed')
        assert ('href="/ticket/REG-1"' in _part(page, 'data-open-ticket')) is there


def test_the_wrong_role_is_told_which_one_to_choose(site):
    email, _ = site.student()
    client = site.app.test_client()

    def sign_in(password):
        client.post('/login', data={'email': email, 'password': password, 'role': 'Judge'})
        return _html(client, '/login')
    assert 'Choose Student under Role' in sign_in(PASSWORD)
    other = sign_in('not-the-password')
    assert 'Choose Student' not in other and 'Email or password is incorrect.' in other     # says nothing to a guesser


def test_log_in_has_a_name_where_its_word_is_hidden(site, screen):
    page = screen()
    page.goto(f'{page.home}/events')
    link = page.locator('a.app-bar__link--cta')
    assert not link.locator('.app-bar__label').is_visible() and link.get_attribute('aria-label') == 'Log in'


def test_back_to_top_stays_off_a_pages_own_buttons(site, screen):
    event = site.event(description='Long. ' * 900)
    page = screen(site.spoc, 'ClubSPOC')
    page.goto(f'{page.home}/event/{event}')
    page.evaluate('window.scrollTo(0, 900)')
    until(page, "getComputedStyle(document.getElementById('sp-btt')).opacity !== '0'"
                " || getComputedStyle(document.getElementById('sp-btt')).display === 'none'")
    assert page.locator('.reg-bar').is_visible() and not page.locator('#sp-btt').is_visible()
    page.goto(f'{page.home}/spoc/create_event')
    page.locator('.type-card').first.click()
    page.click('#wz-next')
    assert page.locator('#wz-pager').is_visible()
    assert page.evaluate("getComputedStyle(document.getElementById('sp-btt')).display") == 'none'


# ── The dark theme ───────────────────────────────────────────────────────────

# Words whose colour can't be told from what they stand on (contrast below 3)
FAINT = r"""() => {
  const P = c => { const m = c.match(/[\d.]+/g).map(Number); return [m[0], m[1], m[2], m[3] === undefined ? 1 : m[3]]; };
  const L = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); };
                   return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const under = e => { const all = [];
    for (let p = e; p; p = p.parentElement) { const s = getComputedStyle(p);
      if (s.backgroundImage !== 'none') return null;
      const c = P(s.backgroundColor); if (c[3] > 0) { all.push(c); if (c[3] >= .99) break; } }
    let b = [10, 16, 40, 1]; while (all.length) b = over(all.pop(), b); return b; };
  const faint = new Set(), walk = document.createTreeWalker(document.querySelector('main') || document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) { const words = walk.currentNode.textContent.trim(), e = walk.currentNode.parentElement;
    if (!words || /SCRIPT|STYLE|NOSCRIPT|OPTION/.test(e.tagName) || e.closest('[disabled],[aria-hidden=true]')) continue;
    const r = e.getBoundingClientRect(), b = r.width && r.height ? under(e) : null; if (!b) continue;
    const a = L(over(P(getComputedStyle(e).color), b)), c = L(b);
    if ((Math.max(a, c) + .05) / (Math.min(a, c) + .05) < 3) faint.add(words.slice(0, 40)); }
  return [...faint]; }"""


def _register(site, event, email, **more):
    ref = site.db.collection('registrations').document(_unique('REG'))
    ref.set(dict({'event_id': event, 'event_title': 'Round two', 'lead_email': email, 'lead_name': 'Asha Rao',
                  'team_name': 'Apex', 'status': 'Confirmed', 'payment_status': 'Free', 'attendance': 'Pending',
                  'members': [{'role': 'Lead', 'name': 'Asha Rao', 'email': email}]}, **more))
    return ref.id


def _faint(page):
    page.wait_for_timeout(250)      # colours fade in when the theme is set
    return page.evaluate(FAINT)


def test_a_student_can_read_the_dark_theme(site, screen):
    email, _ = site.student()
    event = site.event(team=True, event_type='hackathon', category='Technical')
    ticket = _register(site, event, email)
    page = screen(email, dark=True)
    for path in (f'/ticket/{ticket}', f'/hackathon/{event}', '/gamification/leaderboard', '/about', '/privacy'):
        page.goto(page.home + path)
        assert page.evaluate('document.documentElement.dataset.theme') == 'dark', path
        assert _faint(page) == [], path


def test_an_organiser_can_read_the_dark_theme(site, screen):
    event = site.event(team=True, event_type='hackathon', category='Technical')
    _register(site, event, 'lead@test.edu')
    page = screen(site.spoc, 'ClubSPOC', dark=True)
    for path in (f'/spoc/hackathon/{event}', f'/spoc/room_allocation/{event}', f'/spoc/round_panel/{event}',
                 f'/spoc/event/{event}/tools', f'/tech/{event}/tools', f'/tech/{event}/test/manage',
                 f'/tech/{event}/challenges/manage', '/spoc/profile', f'/forms/builder/{event}'):
        page.goto(page.home + path)
        assert _faint(page) == [], path
    site.db.collection('events').document(event).update({'staff': [{'email': 'judge@test.edu', 'name': 'Dr. Rao', 'role': 'Judge'}]})
    page.goto(f'{page.home}/ai/match_page/{event}')     # "Save expertise" was navy on navy
    assert page.get_by_role('button', name='Save expertise').count() == 1 and _faint(page) == []


# ── The form builder ─────────────────────────────────────────────────────────

def _kind(page, name):
    return page.locator('#palette .field-btn').filter(has_text=name)


def test_a_form_is_built_on_a_phone(site, screen):
    """It was 600 px wide there, with every kind of question above the form and
    a question's own settings at the very bottom of the page."""
    event = site.event()
    page = screen(site.spoc, 'ClubSPOC')
    page.goto(f'{page.home}/forms/builder/{event}')
    assert page.evaluate('document.documentElement.scrollWidth') <= 375
    top = {part: page.locator(part).bounding_box()['y'] for part in ('#canvas', '#palette')}
    assert top['#canvas'] < top['#palette'] and not page.locator('#p-label').count()

    _kind(page, 'One, from a list').click()
    asked = page.locator('#p-label')
    page.wait_for_timeout(300)
    box, card = asked.bounding_box(), page.locator('.field-card.selected').bounding_box()
    assert 0 < card['y'] and card['y'] + card['height'] < box['y'] < PHONE['height']       # both in sight
    asked.fill('Which session will you come to?')
    page.get_by_label('Choice 1', exact=True).fill('Morning')
    page.get_by_label('Remove choice 3').click()
    page.get_by_role('button', name='Done').click()
    assert not asked.count() and 'Which session will you come to?' in page.locator('.field-card').last.inner_text()
    page.click('#btn-save')
    until(page, "document.getElementById('toast-wrap').innerText.includes('Saved')")
    asked = [f for f in site.db.collection('event_forms').document(event).get().to_dict()['fields'] if f['type'] == 'radio']
    assert [(f['label'], f['options']) for f in asked] == [('Which session will you come to?', ['Morning', 'Option 2'])]
    assert page.errors == []


def test_a_question_can_be_reached_and_moved_by_keyboard(site, screen):
    event = site.event()
    page = screen(site.spoc, 'ClubSPOC', size={'width': 1280, 'height': 800})
    page.goto(f'{page.home}/forms/builder/{event}')
    _kind(page, 'Short answer').focus()
    page.keyboard.press('Enter')
    page.keyboard.type('Favourite poet')                    # its words are ready to be typed over
    named = lambda: [w.strip() for w in page.locator('.field-label').all_inner_texts()]  # noqa: E731
    assert named()[-1] == 'Favourite poet'
    page.get_by_role('button', name='Move Favourite poet up').focus()
    page.keyboard.press('Enter')
    page.keyboard.press('Enter')
    assert named().index('Favourite poet') == len(named()) - 3
    page.get_by_role('button', name='Full Name').focus()
    page.keyboard.press('Enter')
    assert page.input_value('#p-label') == 'Full Name'


def test_starting_again_asks_before_it_takes_your_questions(site, screen):
    event = site.event()
    page = screen(site.spoc, 'ClubSPOC')
    page.goto(f'{page.home}/forms/builder/{event}')
    answers = [False, True]
    page.on('dialog', lambda d: page.asked.append(d.message) or (d.accept() if answers.pop(0) else d.dismiss()))
    _kind(page, 'Long answer').click()
    page.get_by_role('button', name='Done').click()
    count = page.locator('.field-card').count()
    page.get_by_role('button', name='Start again with the usual questions').click()
    assert page.asked and page.locator('.field-card').count() == count                       # "no" keeps them
    page.get_by_role('button', name='Start again with the usual questions').click()
    assert page.locator('.field-card').count() == 4
    answers[:] = [True] * 3                                                                  # leaving with unsaved changes


def test_the_form_builder_speaks_plainly(site):
    page = _html(site.client, f'/forms/builder/{site.event()}')
    for jargon in ('canvas to edit', 'Gemini', 'schema.', 'submissions database', 'Field ID', 'Placeholder Text',
                   'on the left', 'Registration Type'):
        assert jargon not in page, jargon


# ── Somewhere to ask ─────────────────────────────────────────────────────────

def _help(html):
    """{part: whether it is open} on the Help page, in order."""
    return {key: bool(opened) for key, opened in re.findall(r'data-help="(\w+)"( open)?', html)}


def test_help_is_one_press_away_and_starts_with_your_own_role(site):
    visitor = site.app.test_client()
    for path in ('/', '/login', '/events'):
        assert 'href="/help"' in _html(visitor, path), path
    assert list(_help(_html(visitor, '/help')).items())[0] == ('student', True)
    for role, parts in (('Student', ['student']), ('ClubSPOC', ['spoc', 'door', 'student']), ('Judge', ['judge', 'student']),
                        ('Volunteer', ['door', 'student']), ('SuperAdmin', ['admin', 'spoc', 'student'])):
        email = f"{_unique('asks')}@test.edu"
        _user(site.db, email, role)
        client = _login(site.app, email, role)
        page = _html(client, '/help')
        assert list(_help(page)) == parts and _help(page)[parts[0]], role
        assert 'href="/help"' in page[page.index('id="side-menu"'):page.index('</aside>')], role
        # Every page it sends them to opens for them
        own = page[page.index(f'data-help="{parts[0]}"'):page.index(f'data-help="{parts[1]}"') if parts[1:] else None]
        for href in set(re.findall(r'href="(/[^"]*)"', own.split('<section')[0].split('<footer')[0])):
            if href not in ('/login', '/register', '/forgot_password'):       # for who isn't signed in
                assert client.get(href, follow_redirects=True).status_code == 200, (role, href)


def test_help_says_who_to_ask(site, monkeypatch):
    client = site.app.test_client()
    import services_institution
    profile = services_institution.profile
    for address, said in (('help@college.test', 'mailto:help@college.test'), ('', 'the person who gave you your account')):
        monkeypatch.setattr(services_institution, 'profile', lambda db, a=address: dict(profile(db), support_email=a))
        assert said in _part(_html(client, '/help'), 'data-who-to-ask')


def test_a_volunteer_without_an_event_is_shown_the_open_shifts(site):
    email = f"{_unique('helper')}@test.edu"
    _user(site.db, email, 'Volunteer')
    page = _html(_login(site.app, email, 'Volunteer'), '/coordinator/scanner')
    assert 'You have no event to scan for yet' in page and 'See open volunteer shifts' in page


def test_the_menu_names_a_role_as_people_say_it(site):
    page = _html(site.client, '/spoc/profile')
    assert '<span>Club SPOC</span>' in page[page.index('side-menu__who'):page.index('side-menu__nav')]
    assert not re.search(r'>\s*ClubSPOC\s*<', page)


def test_an_empty_list_says_where_to_go_next(site):
    visitor = site.app.test_client()
    page = _part(_html(visitor, '/open-events?q=nothing-is-called-this'), 'data-none-open')
    assert 'Show every open event' in page and 'href="/open-events"' in page


def test_the_walk_in_desk_hears_about_the_person_not_about_itself(site, monkeypatch):
    import routes_forms
    for status, said in (('failed', 'is registered, but the email with their password link could not be sent'),
                         ('sent', 'has been emailed a link to set a password')):
        monkeypatch.setattr(routes_forms, 'email_login_link', lambda *a, s=status, **k: s)
        event = site.event(date=datetime.date.today().isoformat())
        email = f"{_unique('walkin')}@test.edu"
        site.client.post(f'/forms/submit/{event}', data={'add': 'desk', 'privacy_consent': 'yes', 'full_name': 'Wanda Walk',
                                                         'email': email, 'phone': '9876501234', 'usn': '1sn22cs555'})
        with site.client.session_transaction() as sess:
            told = ' '.join(m for _, m in sess.pop('_flashes', []))
        assert f'Wanda Walk {said}' in told and "You're registered" not in told, told
