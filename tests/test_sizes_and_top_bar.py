"""UPG-837 and UPG-813: on a phone every button and field is big enough for a
finger and no text is smaller than 12 px; the bar at the top stays in view, and
nothing on the page hides behind it."""
# ruff: noqa: F811 - the fixtures taken from another test file
import datetime

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_newcomer_pages import browser  # noqa: F401 - fixture
from tests.test_phone_journey import _login_in_browser

PHONE = {'width': 375, 'height': 812}
COMPUTER = {'width': 1440, 'height': 800}

# What is too small on the page, in words: links inside a sentence are text, not buttons
TOO_SMALL = """() => {
  const found = [], seen = e => e.checkVisibility({visibilityProperty: true, opacityProperty: true});
  const name = e => e.tagName.toLowerCase() + '.' + [...e.classList].join('.');
  const press = 'a.btn, button, select, textarea, summary, .nav-link, .ftab, [role=button], ' +
                'input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=file]):not([type=range])';
  for (const e of document.querySelectorAll(press)) {
    const box = e.getBoundingClientRect();
    if (seen(e) && box.width > 2 && box.height > 2 && box.height < 43.5) found.push(name(e) + ' is ' + Math.round(box.height) + ' px high');
  }
  const words = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (words.nextNode()) {
    const e = words.currentNode.parentElement;
    if (!words.currentNode.data.trim() || !seen(e) || e.closest('svg, script, style, .visually-hidden')) continue;
    const size = parseFloat(getComputedStyle(e).fontSize);
    if (size < 11.95) found.push(name(e) + ' has text of ' + size.toFixed(1) + ' px');
  }
  return [...new Set(found)];
}"""


@pytest.fixture(scope='module')
def portal():
    """One portal with an event and a person in every role, for all the pages below."""
    import app as app_module
    import models
    from tests.headless import live_server
    patch = pytest.MonkeyPatch()
    patch.setattr(app_module, 'db', models.db)
    app = app_module.app
    before = {k: app.config.get(k) for k in ('TESTING', 'WTF_CSRF_ENABLED', 'SERVER_NAME')}
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, SERVER_NAME=None)   # conftest's `app` names localhost:5001
    db = models.db
    people = {role: f"{_unique(role.lower())}@test.edu" for role in
              ('Student', 'ClubSPOC', 'SuperAdmin', 'EventCoordinator', 'Judge', 'Volunteer')}
    for role, email in people.items():
        _user(db, email, role, name='Asha Rao')
    today = datetime.date.today().isoformat()
    event = _create_event(_login(app, people['ClubSPOC'], 'ClubSPOC'), db, _unique('Sizes'), today, team=False)
    db.collection('events').document(event).update({'status': 'registration_open', 'staff': [
        {'name': 'Asha Rao', 'email': people[r], 'role': r} for r in ('EventCoordinator', 'Judge')]})
    with live_server(app) as server:
        yield server.url, people, event
    app.config.update(before)
    patch.undo()


PAGES = {
    None: ['/', '/events', '/event/{event}', '/forms/register/{event}', '/login', '/register', '/forgot_password', '/calendar',
           '/verify', '/sports'],
    'Student': ['/participant/dashboard', '/participant/my_events', '/profile'],
    'ClubSPOC': ['/spoc/dashboard', '/spoc/create_event', '/spoc/event/{event}/review', '/coordinator/registrations/{event}'],
    'SuperAdmin': ['/admin/dashboard', '/admin/users', '/admin/venues', '/admin/events', '/admin/registrations'],
    'EventCoordinator': ['/coordinator/dashboard', '/coordinator/scanner', '/coordinator/scan/{event}'],
    'Judge': ['/judge/dashboard', '/judge/event/{event}'],
    'Volunteer': ['/profile'],
}


def _open(browser, portal, role, screen, **more):
    base, people, event = portal
    page = browser.new_context(viewport=screen, **more).new_page()
    page.route(lambda url: not url.startswith(base), lambda route: route.abort())
    if role:
        _login_in_browser(page, base, people[role], role)
    return page, [base + path.format(event=event) for path in PAGES[role]]


@pytest.mark.parametrize('role', PAGES, ids=str)
def test_a_finger_can_press_it_and_an_eye_can_read_it(browser, portal, role):
    page, addresses = _open(browser, portal, role, PHONE, has_touch=True, is_mobile=True)
    wrong = {}
    for address in addresses:
        assert page.goto(address).status == 200, address
        page.wait_for_timeout(150)
        small = page.evaluate(TOO_SMALL)
        if small:
            wrong[address.split('/', 3)[3]] = small
    page.context.close()
    assert wrong == {}


BAR = """() => {
  const bar = document.querySelector('.app-bar, .home-bar').getBoundingClientRect();
  const over = [...document.querySelectorAll('main *, .container *')].filter(e => getComputedStyle(e).position === 'sticky'
      && e.checkVisibility() && getComputedStyle(e).top !== 'auto' && e.getBoundingClientRect().top < bar.bottom - 1
      && !e.closest('.modal, .table-responsive, .wl-scroll') && e.getBoundingClientRect().bottom > 0);
  return {top: bar.top, moved: scrollY, room: document.documentElement.scrollHeight - innerHeight, behind: over.map(e => e.className),
          wide: document.documentElement.scrollWidth - innerWidth};
}"""


@pytest.mark.parametrize('screen', [PHONE, COMPUTER], ids=['phone', 'computer'])
@pytest.mark.parametrize('role', PAGES, ids=str)
def test_the_bar_stays_and_hides_nothing_that_stays_too(browser, portal, role, screen):
    page, addresses = _open(browser, portal, role, screen, reduced_motion='reduce')
    scrolled = 0
    for address in addresses:
        page.goto(address)
        if not page.locator('.app-bar, .home-bar').count():       # the sign-in pages and the door screen have none
            continue
        page.evaluate('scrollTo(0, 500)')
        page.wait_for_timeout(100)
        now = page.evaluate(BAR)
        assert now['top'] == 0 and now['wide'] <= 0 and now['behind'] == [], (address, now)
        scrolled += now['moved'] > 80
    page.context.close()
    assert scrolled or role in ('Judge', 'Volunteer')


@pytest.mark.parametrize('screen', [PHONE, COMPUTER], ids=['phone', 'computer'])
def test_a_link_to_a_part_of_the_page_ends_below_the_bar(browser, portal, screen):
    page, _ = _open(browser, portal, 'ClubSPOC', screen, reduced_motion='reduce')
    page.goto(portal[0] + f'/event/{portal[2]}')
    page.evaluate("""() => { const here = document.querySelector('main') || document.body, room = document.createElement('div');
        room.innerHTML = '<div style="height:1500px"></div><h2 id="part">Part</h2><div style="height:1500px"></div>'; here.append(room);
        location.hash = 'part'; }""")
    page.wait_for_timeout(200)
    top, bar = page.evaluate("[document.getElementById('part').getBoundingClientRect().top, document.querySelector('.app-bar').getBoundingClientRect().bottom]")
    assert bar <= top <= bar + 40
    page.context.close()


def test_a_window_over_the_page_leaves_the_bar_and_the_page_where_they_are(browser, portal):
    page, _ = _open(browser, portal, 'SuperAdmin', COMPUTER, reduced_motion='reduce')
    page.goto(portal[0] + '/admin/dashboard')
    page.evaluate("""() => { document.body.insertAdjacentHTML('beforeend', '<div style="height:2000px"></div><div class="modal" id="w" tabindex="-1">' +
        '<div class="modal-dialog"><div class="modal-content">Hello</div></div></div>'); scrollTo(0, 600);
        new bootstrap.Modal(document.getElementById('w')).show(); }""")
    page.wait_for_selector('#w.show')
    assert page.evaluate("[document.querySelector('.app-bar').getBoundingClientRect().top, scrollY]") == [0, 600]
    page.context.close()


def test_on_a_phone_held_sideways_the_bar_leaves_with_the_page(browser, portal):
    page, _ = _open(browser, portal, 'ClubSPOC', {'width': 740, 'height': 360}, has_touch=True, is_mobile=True)
    page.goto(portal[0] + '/spoc/dashboard')
    page.evaluate("document.body.insertAdjacentHTML('beforeend', '<div style=\\'height:2000px\\'></div>'); scrollTo(0, 400)")
    page.wait_for_timeout(100)
    assert page.evaluate("document.querySelector('.app-bar').getBoundingClientRect().bottom") < 0
    page.context.close()
