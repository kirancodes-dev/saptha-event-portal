"""
tests/test_long_phone_pages.py — UPG-755: on a phone the admin's dashboard was
14 screens long, the student's 9 and the first step of the create page 10. What
is needed today comes first, the rest opens at a tap; a computer shows it all.
"""
import datetime

import pytest

from tests import headless
from tests.test_integration_flow import _create_event, _login, _unique, _user

SIZES = [(360, 640), (375, 812)]
SHOWN = "s => [...document.querySelectorAll(s)].filter(e => e.offsetParent !== null).length"
SCREENS = "document.documentElement.scrollHeight / 812"


@pytest.fixture
def busy(real_app):
    """22 events coming up and 10 past ones a student was at, with a browser signed in as each role."""
    app, db = real_app
    who = {role: f"{_unique('long')}@test.edu" for role in ('ClubSPOC', 'SuperAdmin', 'Student')}
    for role, email in who.items():
        _user(db, email, role, name='Long Pages')
    clients = {role: _login(app, email, role) for role, email in who.items()}
    today = datetime.date.today()
    first = _create_event(clients['ClubSPOC'], db, _unique('Long'), (today + datetime.timedelta(days=5)).isoformat(), team=False)
    made = [db.collection('events').document(first)]
    event = made[0].get().to_dict()
    for n in range(1, 32):
        ref = db.collection('events').document()
        day = (today + datetime.timedelta(days=5 + n) if n < 22 else today - datetime.timedelta(days=n)).isoformat()
        ref.set({**event, 'title': f'Long event number {n:02d}', 'date': day, 'end_date': day, 'reg_deadline': day,
                 'status': event['status'] if n < 22 else 'completed'})
        made.append(ref)
        if n < 3 or n >= 22:
            reg = db.collection('registrations').document(_unique('REG'))
            reg.set({'event_id': ref.id, 'event_title': f'Long event number {n:02d}', 'lead_email': who['Student'], 'lead_name': 'Long Pages',
                     'status': 'Confirmed', 'attendance': 'Present' if n >= 22 else 'Pending', 'payment_status': 'Free'})
            made.append(reg)
    play, browser = headless.chromium()
    try:
        with headless.live_server(app) as server:
            def page(role, path, width=375, height=812, scripts=True):
                context = browser.new_context(viewport={'width': width, 'height': height}, java_script_enabled=scripts)
                context.add_cookies([{'name': 'session', 'value': clients[role].get_cookie('session').value, 'url': server.url}])
                p = context.new_page()
                p.goto(server.url + path, wait_until='load')
                return p
            yield page
    finally:
        browser.close()
        play.stop()
        for ref in made:
            ref.delete()
        for email in who.values():
            db.collection('users').document(email).delete()


def _open(page, fold, items):
    """A tap shows everything in `fold`, and another puts it away again."""
    button = page.locator(f'{fold} > .fold-btn')
    before = page.evaluate(SHOWN, items)
    assert button.get_attribute('aria-expanded') == 'false' and button.bounding_box()['height'] >= 38
    closed = button.inner_text()
    button.click()
    everything = page.evaluate(SHOWN, items)
    assert everything == page.locator(items).count() > before
    assert button.get_attribute('aria-expanded') == 'true' and button.inner_text() != closed
    button.click()
    assert page.evaluate(SHOWN, items) == before and button.inner_text() == closed
    return everything


def test_the_admins_dashboard_is_short_and_all_of_it_opens(busy):
    page = busy('SuperAdmin', '/admin/dashboard')
    assert page.evaluate(SCREENS) <= 5
    assert page.evaluate(SHOWN, '#eventsTable tbody tr') == 5 and page.evaluate(SHOWN, '.quick-card') == 15
    assert _open(page, '#adminEvents', '#eventsTable tbody tr') >= 20
    assert page.locator('#adminEvents .fold__more').text_content() == f"Show all {page.locator('#eventsTable tbody tr').count()} events on this page"
    _open(page, '#adminCharts', '#adminRegChart, #adminCatChart')
    if page.locator('#adminActivity > .fold-btn').count():
        _open(page, '#adminActivity', '.log-row')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')


def test_an_events_buttons_are_under_it_on_a_phone(busy):
    page = busy('SuperAdmin', '/admin/dashboard', 360, 640)
    boxes = page.evaluate("""[...document.querySelectorAll('#eventsTable tbody tr')].filter(r => r.offsetParent)
        .map(r => ({h: r.offsetHeight, right: Math.max(...[...r.querySelectorAll('.action-btn, .se-badge')].map(b => b.getBoundingClientRect().right))}))""")
    assert len(boxes) == 5 and all(b['h'] <= 230 and b['right'] <= 360 for b in boxes), boxes
    wide = page.evaluate("""[...document.querySelectorAll('#eventsTable tbody tr')].filter(r => r.offsetParent).map(r => {
        const put = (n, text) => { r.querySelector(`td:nth-child(${n}) ${n === 2 ? '' : ':first-child'}`.trim()).textContent = text; };
        put(2, '28 Nov 2027'); put(3, 'Management'); put(5, '240'); put(6, '₹1,500'); return r.offsetHeight; })""")
    assert all(h <= 230 for h in wide), wide                 # not only on a day with one digit, as it once was
    said = page.evaluate("""[...document.querySelectorAll('#eventsTable tbody tr:first-child td[data-label]')]
        .map(c => getComputedStyle(c, '::before').content.replaceAll('"', ''))""")          # the headings are gone, so each number is named
    assert said == ['Registered: ', 'Fee: ', 'Staff: '], said


def test_typing_in_the_filter_finds_a_folded_event(busy):
    page = busy('SuperAdmin', '/admin/dashboard')
    last = page.locator('#eventsTable tbody tr .ev-title').last
    name = last.text_content()
    assert not last.is_visible()
    box = page.get_by_label('Search events')      # the list's one box (UPG-763)
    box.fill(name)
    assert last.is_visible() and not page.locator('#adminEvents > .fold-btn').is_visible()
    assert page.evaluate(SHOWN, '#eventsTable tbody tr') == 1      # a two-digit number is in no other name
    box.fill('')
    assert page.evaluate(SHOWN, '#eventsTable tbody tr') == 5 and page.locator('#adminEvents > .fold-btn').is_visible()


def test_the_charts_are_drawn_to_fit_once_shown(busy):
    page = busy('SuperAdmin', '/admin/dashboard')
    page.locator('#adminCharts > .fold-btn').click()
    page.wait_for_timeout(400)
    if page.locator('#adminRegChart canvas').count():       # the chart library comes from outside the portal
        assert page.locator('#adminRegChart canvas').first.bounding_box()['width'] > 200


def test_the_students_dashboard_is_short_and_all_of_it_opens(busy):
    page = busy('Student', '/participant/dashboard')
    assert page.evaluate(SCREENS) <= 5
    assert page.evaluate(SHOWN, '.ticket-card-lms') == 2 and page.evaluate(SHOWN, '.past-event-card') == 3
    assert _open(page, '#pastList', '.past-event-card') == 10
    assert _open(page, '#discover', '.discover-card-lms') == 6
    _open(page, '#profile-section', '.portal-widget-card')


def test_a_tab_shows_every_ticket_it_counts(busy):
    page = busy('Student', '/participant/dashboard')
    page.locator('.seg__btn[data-filter="past"]').click()
    assert page.evaluate(SHOWN, '.past-event-card') == 10
    assert not page.locator('#pastList > .fold-btn').is_visible()      # nothing is folded, so there is nothing to open
    page.locator('.seg__btn[data-filter="all"]').click()
    assert page.evaluate(SHOWN, '.past-event-card') == 3 and page.locator('#pastList > .fold-btn').is_visible()


@pytest.mark.parametrize('width,height', SIZES)
def test_every_kind_of_event_is_in_reach_on_the_create_page(busy, width, height):
    page = busy('ClubSPOC', '/spoc/create_event', width, height)
    page.wait_for_timeout(300)
    assert page.evaluate(SCREENS) <= 5
    cards = page.locator('.type-card')
    assert page.evaluate(SHOWN, '.type-card') == cards.count() >= 15
    assert page.evaluate("Math.min(...[...document.querySelectorAll('.type-card')].map(c => c.getBoundingClientRect().height))") >= 44
    quiz = page.locator('label[for="type-quiz"]')
    assert not quiz.locator('small').is_visible()
    quiz.click()
    assert quiz.locator('small').is_visible() and page.evaluate(SHOWN, '.type-card small') == 1     # what the picked kind is
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert page.evaluate("[...document.querySelectorAll('.type-card')].every(c => c.scrollWidth <= c.clientWidth + 1)")


def test_without_scripts_and_on_a_computer_everything_is_open(busy):
    for role, path, items, size in (('SuperAdmin', '/admin/dashboard', '#eventsTable tbody tr', (375, 812, False)),
                                    ('SuperAdmin', '/admin/dashboard', '#eventsTable tbody tr', (1280, 800)),
                                    ('Student', '/participant/dashboard', '.past-event-card', (375, 812, False)),
                                    ('Student', '/participant/dashboard', '.past-event-card, .portal-widget-card', (1280, 800))):
        page = busy(role, path, *size)
        assert page.evaluate(SHOWN, items) == page.locator(items).count() >= 10, (path, size)
        assert page.evaluate(SHOWN, '.fold-btn') == 0, (path, size)
    wide = busy('ClubSPOC', '/spoc/create_event', 1280, 800)
    assert wide.evaluate(SHOWN, '.type-card small') == wide.locator('.type-card').count()
