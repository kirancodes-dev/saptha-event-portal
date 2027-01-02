"""UPG-826, UPG-829, UPG-830 and UPG-831: Bootstrap and the icons come from the
portal itself, a page gives the facts a newcomer needs, a message to act on
stays, and the wizard's Next button is always in reach."""
import base64
import hashlib
import pathlib
import re
import subprocess
import types

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

ROOT = pathlib.Path(__file__).resolve().parent.parent
VENDOR = ROOT / 'static' / 'vendor'
PHONE = {'width': 375, 'height': 812}


@pytest.fixture
def site(real_app):
    flask_app, db = real_app
    who = types.SimpleNamespace(app=flask_app, db=db, spoc=f"{_unique('spoc')}@test.edu",
                                student=f"{_unique('student')}@test.edu")
    _user(db, who.spoc, 'ClubSPOC')
    _user(db, who.student, 'Student', name='Asha Rao')
    organiser = _login(flask_app, who.spoc, 'ClubSPOC')
    who.event = lambda team=False, date='2031-06-01': _create_event(
        organiser, db, _unique('Facts'), date, team=team)
    return who


@pytest.fixture(scope='module')
def browser():
    from tests.headless import chromium
    p, browser = chromium()
    yield browser
    browser.close()
    p.stop()


# ── UPG-826: Bootstrap and the icons from the portal itself ──────────────────

def _tags():
    """(where, href or src, integrity) of every Bootstrap and Font Awesome file a page asks for."""
    for path in [*ROOT.glob('templates/**/*.html'), *ROOT.glob('*.py')]:
        text = path.read_text(encoding='utf-8')
        for tag in re.findall(r'<(?:link|script)\b[^>]*(?:bootstrap|font-?awesome)[^>]*>', text, re.I):
            file = re.search(r'(?:href|src)=["\']([^"\']+\.(?:css|js))', tag)
            if file and re.search(r'bootstrap|font-?awesome', file.group(1), re.I):
                yield path.name, file.group(1), (re.search(r'integrity=["\']([^"\']+)', tag) or [None, ''])[1]


def test_no_page_asks_another_site_for_bootstrap_or_the_icons():
    tags = list(_tags())
    assert len(tags) >= 6                                    # the three shared parts, and the two-step sign-in
    for where, file, sha in tags:
        assert file.startswith('/static/vendor/'), (where, file)
        made = base64.b64encode(hashlib.sha384((ROOT / file.lstrip('/')).read_bytes()).digest()).decode()
        assert sha == f'sha384-{made}' or (not sha and where == 'auth_2fa.py'), (where, file)     # as published


def test_git_leaves_none_of_them_behind():
    """`dist/` is ignored everywhere else; a file left out here would be missing only once deployed."""
    files = [str(f.relative_to(ROOT)) for f in VENDOR.rglob('*') if f.is_file()]
    left_out = subprocess.run(['git', 'check-ignore', '--no-index', *files], cwd=ROOT, capture_output=True, text=True)
    assert len(files) >= 9 and left_out.stdout == ''


def test_every_file_the_icons_need_is_there():
    css = next(VENDOR.glob('font-awesome@*/css/all.min.css'))
    needed = set(re.findall(r'url\(([^)]+\.woff2)\)', css.read_text(encoding='utf-8')))
    assert needed and all((css.parent / name.strip('"\'')).resolve().is_file() for name in needed)
    assert all(list(folder.glob('LICENSE*')) for folder in VENDOR.iterdir())


def test_the_public_website_can_keep_them_for_good():
    import services_website
    page = '<link rel="stylesheet" href="/static/vendor/bootstrap@5.3.3/dist/css/bootstrap.min.css">'
    assert re.search(r'bootstrap\.min\.css\?v=\w+"', services_website.with_marks(page))


def test_the_rules_for_pages_allow_no_more_than_is_used(site):
    rules = site.app.test_client().get('/login').headers['Content-Security-Policy']
    assert 'cdnjs.cloudflare.com' not in rules


def test_the_first_pages_need_nothing_from_outside(site, browser):
    """With every other site out of reach, the pages a newcomer opens first look and work the same."""
    from tests.headless import live_server
    event = site.event()
    with live_server(site.app) as server:
        page = browser.new_context(viewport=PHONE).new_page()
        asked = []
        page.on('request', lambda r: asked.append(r.url) if not r.url.startswith((server.url, 'data:', 'blob:')) else None)
        page.route(lambda url: not url.startswith(server.url), lambda route: route.abort())
        for path in ('/', '/events', f'/event/{event}', f'/forms/register/{event}', '/login', '/register'):
            page.goto(server.url + path)
            if page.locator('script[src*="bootstrap"]').count():      # the events page needs only its styles
                assert page.evaluate("typeof bootstrap") == 'object', path
            assert page.evaluate("document.fonts.load('900 16px \"Font Awesome 6 Free\"').then(f => f.length)") == 1, path
            assert page.evaluate("getComputedStyle(document.querySelector('.btn')).display") != 'inline', path
        assert not asked, asked
        page.context.close()


# ── UPG-829: the facts a newcomer needs ──────────────────────────────────────

@pytest.mark.parametrize('kind, limits, says', [
    ('Team', {'team_min': 2, 'team_max': 4}, 'Teams of 2–4'),
    ('Team', {'team_min': 5, 'team_max': 5}, 'Teams of 5'),
    ('Team', {'team_min': 1, 'team_max': 3}, 'Teams of up to 3'),
    ('Both', {'team_min': 1, 'team_max': 3}, 'Individuals or teams of up to 3'),
    ('Individual', {'team_min': 1, 'team_max': 1}, 'Individuals'),
])
def test_the_event_page_says_how_many_a_team_needs(site, kind, limits, says):
    event = site.event(team=True)
    site.db.collection('events').document(event).update({'participation_type': kind, 'limits': limits})
    page = site.app.test_client().get(f'/event/{event}').get_data(as_text=True)
    chip = re.search(r'data-team-size>(.*?)</span>', page, re.S).group(1)
    assert re.sub(r'<[^>]+>', '', chip).strip() == says


def test_the_start_time_is_beside_the_date_everywhere(site):
    event = site.event()
    student = _login(site.app, site.student, 'Student')
    resp = student.post(f'/forms/submit/{event}', data={
        'privacy_consent': 'yes', 'full_name': 'Asha Rao', 'email': site.student, 'phone': '9876543210'})
    assert resp.headers['Location'] == '/registration/confirmed'
    confirmed = student.get('/registration/confirmed').get_data(as_text=True)
    assert re.search(r'data-event-days>[^<]*1 June 2031 · 10:00<', confirmed.replace('Jun ', 'June '))
    assert 'Sent to your inbox' in confirmed
    for path in ('/participant/dashboard', '/participant/my_events'):
        assert re.search(r'Jun\w* 2031 · 10:00', student.get(path).get_data(as_text=True)), path
    ticket = next(t.to_dict() for t in site.db.collection('tickets').where('event_id', '==', event).stream())
    code = ticket.get('ticket_code') or ticket.get('id')
    assert re.search(r'Jun\w* 2031 · 10:00', student.get(f'/ticket/wallet/{code}').get_data(as_text=True))


def test_a_confirmation_that_did_not_go_is_not_called_sent(site, monkeypatch):
    import routes_forms
    monkeypatch.setattr(routes_forms, 'send_registration_confirmed_email', lambda *a, **k: False)
    event, student = site.event(), _login(site.app, site.student, 'Student')
    student.post(f'/forms/submit/{event}', data={
        'privacy_consent': 'yes', 'full_name': 'Asha Rao', 'email': site.student, 'phone': '9876543210'})
    page = student.get('/registration/confirmed').get_data(as_text=True)
    assert 'Sent to your inbox' not in page and 'You are registered all the same' in page


def test_the_general_ticket_advice_gives_no_time_of_its_own():
    import services_event_contact
    first = services_event_contact.guidelines({})[0]
    assert 'before the start time' in first and not re.search(r'\d', first)      # the event's page says how early


def test_the_dashboard_leads_to_every_event_and_does_not_call_six_all(site):
    for _ in range(7):
        site.event()
    page = _login(site.app, site.student, 'Student').get('/participant/dashboard').get_data(as_text=True)
    assert re.search(r'<a href="/events"[^>]*data-all-events>See all events</a>', page)
    assert 'Show 3 more' in page and not re.search(r'Show all \d+ upcoming', page)


# ── UPG-830: a message to act on stays ───────────────────────────────────────

def test_an_error_stays_on_the_page_and_good_news_goes_by_itself(site, browser):
    from tests.headless import live_server
    with live_server(site.app) as server:
        context = browser.new_context(viewport=PHONE)
        _routes(context, server.url)
        page = context.new_page()
        page.clock.install()
        # A failed sign-in, then a minute of thinking
        page.goto(f'{server.url}/login')
        page.select_option('#roleSelect', 'Student')
        page.fill('#emailInput', site.student)
        page.fill('#passwordInput', 'wrong')
        with page.expect_navigation():
            page.click('button[type=submit]')
        page.clock.fast_forward(60_000)
        assert page.is_visible('text=Email or password is incorrect.') and not page.locator('.se-toast').count()
        assert page.input_value('#emailInput') == site.student
        # The reset request's answer
        page.goto(f'{server.url}/forgot_password')
        page.fill('#emailInput', site.student)
        with page.expect_navigation():
            page.click('button[type=submit]')
        page.clock.fast_forward(60_000)
        assert page.locator('.flash-stack .alert').count() == 1
        # Good news still goes by itself
        _login_in_browser(page, server.url, site.student, 'Student')
        page.wait_for_selector('.se-toast.is-shown')
        page.clock.run_for(7_000)
        page.wait_for_selector('.se-toast', state='detached')
        # Somebody else's page: the reason is still there after a minute
        page.goto(f'{server.url}/spoc/dashboard')
        page.clock.run_for(60_000)
        assert page.is_visible('text=That page is for event organisers')
        context.close()


def test_a_form_sent_back_opens_at_the_answer_to_correct(site, browser):
    from tests.headless import live_server
    event = site.event(team=True)
    with live_server(site.app) as server:
        context = browser.new_context(viewport=PHONE, reduced_motion='reduce')
        _routes(context, server.url)
        page = context.new_page()
        page.goto(f'{server.url}/forms/register/{event}')
        for name, typed in {'full_name': 'Meera Rao', 'email': 'meera@test.edu', 'phone': '9876543210',
                            'member_1_name': 'Ravi', 'member_1_email': 'ravi@test.edu'}.items():
            page.fill(f'#{name}', typed)
        page.check('#privacy_consent')
        page.click('#submit-btn')                             # no team name
        page.wait_for_load_state('load')
        page.wait_for_timeout(300)
        assert page.evaluate('document.activeElement.id') == 'team_name'
        box = page.locator('#team_name').bounding_box()
        assert 60 <= box['y'] and box['y'] + box['height'] <= PHONE['height'] - 62      # clear of the bars
        assert not page.locator('.se-toast').count()                                    # nothing over the fields
        assert page.input_value('#member_1_email') == 'ravi@test.edu' and page.is_checked('#privacy_consent')
        context.close()


# ── UPG-831: the wizard on a phone ───────────────────────────────────────────

WHERE = """() => {
  const box = s => { const r = document.querySelector(s).getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
  const next = document.getElementById('wz-next'), r = next.getBoundingClientRect();
  const at = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return {next: box('#wz-next'), step: box('#wz-nav [aria-current="step"]'), menu: box('.mobile-nav-bar').top,
          onTop: !!at && next.contains(at) };
}"""


def test_next_and_the_current_step_are_in_reach_at_every_step(site, browser):
    from tests.headless import live_server
    with live_server(site.app) as server:
        context = browser.new_context(viewport=PHONE, reduced_motion='reduce')
        _routes(context, server.url)
        page = context.new_page()
        _login_in_browser(page, server.url, site.spoc, 'ClubSPOC')
        page.goto(f'{server.url}/spoc/create_event')
        page.locator('.type-card').first.click()
        for step in range(1, 7):
            page.wait_for_timeout(150)
            now = page.evaluate(WHERE)
            assert now['next']['bottom'] <= now['menu'] and now['onTop'], (step, now)
            assert now['step']['left'] >= 0 and now['step']['right'] <= PHONE['width'], (step, now)
            if step == 2:
                page.fill('#f-title', 'Newcomer night')
            if step == 3:
                marked = page.locator('label[for="f-deadline"] .req')
                assert marked.is_visible() and page.locator('label[for="f-date"] .req').is_visible()
                page.fill('#f-date', '2031-06-01')
                page.fill('#f-deadline', '2031-05-30')
                page.fill('#f-venue', 'Hall A')
            page.click('#wz-next')
        assert page.locator('.wz-step[data-step="7"]').is_visible() and not page.is_visible('#wz-next')
        context.close()


OFF_SCREEN = """() => [...document.querySelectorAll('.wz-step.is-active :is(input, select, textarea, button, a)')]
  .filter(e => e.checkVisibility({visibilityProperty: true}) && !e.closest('.visually-hidden, .table-responsive'))
  .map(e => [e.id || e.getAttribute('aria-label') || e.name || e.textContent.trim().slice(0, 30), e.getBoundingClientRect()])
  .filter(([, r]) => r.width > 1 && (r.left < 0 || r.right > innerWidth)).map(([who, r]) => `${who}: ${Math.round(r.left)} to ${Math.round(r.right)}`)"""


@pytest.mark.parametrize('kind', ['custom', 'hackathon'])
def test_no_button_or_field_of_the_wizard_is_beside_the_screen(site, browser, kind):
    """The page can't be moved sideways, so what is out there can't be reached."""
    from tests.headless import live_server
    with live_server(site.app) as server:
        context = browser.new_context(viewport=PHONE, reduced_motion='reduce')
        _routes(context, server.url)
        page = context.new_page()
        _login_in_browser(page, server.url, site.spoc, 'ClubSPOC')
        page.goto(f'{server.url}/spoc/create_event')
        page.evaluate(f"document.querySelector('input[name=event_type][value={kind}]').click()")
        rows = 0
        for step in range(1, 8):
            page.evaluate("n => document.querySelectorAll('.wz-step').forEach(s => s.classList.toggle('is-active', s.dataset.step == n))", step)
            for add in ('#stage-add', '#tt-add', '#crit-add', '#field-add', '#sponsor-add'):
                if page.is_visible(add):
                    page.click(add)
                    page.click(add)
                    rows += 1
            assert page.evaluate(OFF_SCREEN) == [], (kind, step)
        assert rows >= 2
        context.close()
