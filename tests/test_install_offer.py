"""
tests/test_install_offer.py — UPG-621: the "Install SapthaEvent" window opens by
itself only for visitors and students, on pages people browse. It used to open
over an organiser's form three seconds after the third page of any kind.
"""
import datetime
import uuid

import pytest

from tests import headless
from tests.test_integration_flow import _login, _unique, _user

OPEN = """() => { const w = document.getElementById('pwaInstallModal');
    return !!w && getComputedStyle(w).display !== 'none'; }"""


@pytest.fixture
def visit(real_app):
    """visit(role, paths) opens each page in one browser and says whether the
    window is open four seconds after the last."""
    flask_app, db = real_app
    p, browser = headless.chromium()
    server = headless.live_server(flask_app)
    with server:
        def go(role, paths, typing=False):
            context = browser.new_context(viewport={'width': 390, 'height': 844}, service_workers='block')
            if role:
                email = f"{_unique('install')}@test.edu"
                _user(db, email, role)
                cookie = _login(flask_app, email, role).get_cookie('session')
                context.add_cookies([{'name': 'session', 'value': cookie.value, 'url': server.url}])
            page = context.new_page()
            for path in paths:
                assert page.goto(server.url + path, wait_until='load').status == 200, path
            if typing:
                page.evaluate("() => { const i = document.createElement('input'); document.body.appendChild(i); i.focus(); }")
            page.wait_for_timeout(4000)
            shown = page.evaluate(OPEN)
            if path == '/login':                     # it has no menu bar, so no such window
                context.close()
                return shown
            by_menu = page.evaluate('() => { window.showPwaInstallModal(); return true; }') and page.evaluate(OPEN)
            context.close()
            assert by_menu                       # "Install app" in the menu opens it anywhere
            return shown
        yield go
    browser.close()
    p.stop()


@pytest.fixture
def event_page(real_app):
    db = real_app[1]
    event_id = str(uuid.uuid4())
    day = (datetime.date.today() + datetime.timedelta(days=20)).isoformat()
    db.collection('events').document(event_id).set({
        'title': _unique('Install'), 'date': day, 'status': 'registration_open', 'category': 'Technical'})
    yield f'/event/{event_id}'
    db.collection('events').document(event_id).delete()


def test_a_visitor_or_student_is_offered_it_on_the_third_page_they_browse(visit, event_page):
    assert visit(None, ['/', event_page, '/']) is True
    assert visit(None, ['/', '/']) is False
    assert visit('Student', [event_page] * 3) is True


def test_it_never_opens_by_itself_for_staff_or_away_from_the_browse_pages(visit, event_page):
    assert visit('ClubSPOC', [event_page] * 3) is False
    assert visit('ClubSPOC', ['/spoc/create_event'] * 3) is False
    assert visit('Judge', ['/judge/dashboard'] * 3) is False
    assert visit('Student', ['/participant/dashboard'] * 3) is False
    assert visit(None, [event_page, event_page, '/login']) is False


def test_it_does_not_open_over_a_field_being_filled_in(visit):
    assert visit(None, ['/', '/', '/'], typing=True) is False
