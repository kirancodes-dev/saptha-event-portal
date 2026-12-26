"""
tests/test_consoles_open_well.py — how the consoles look the moment they open:
at the top of the page (UPG-644), the first tour's message on the screen however
long the list (UPG-645), and each venue under its own event (UPG-646).
"""
import datetime

import pytest

from tests import headless
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user

ROLES = {'ClubSPOC': '/spoc/dashboard', 'SuperAdmin': '/admin/dashboard'}


@pytest.fixture
def many(real_app):
    """25 events of one SPOC, and pages signed in as them or as a super admin."""
    app, db = real_app
    people = {role: f"{_unique('opens')}@test.edu" for role in ROLES}
    for role, email in people.items():
        _user(db, email, role, name='First Visit')
    client = _login(app, people['ClubSPOC'], 'ClubSPOC')
    day = datetime.date.today() + datetime.timedelta(days=5)
    ids = [_create_event(client, db, _unique('Opens'), day.isoformat(), team=False)]
    first = db.collection('events').document(ids[0]).get().to_dict()
    for n in range(1, 25):
        ref = db.collection('events').document()
        ref.set({**first, 'title': f'Opens {n}', 'venue': f'Lab {n}', 'date': (day + datetime.timedelta(days=n)).isoformat()})
        ids.append(ref.id)
    play, browser = headless.chromium()
    try:
        with headless.live_server(app) as server:
            def page(role, width=1440, height=860):
                p = browser.new_context(viewport={'width': width, 'height': height}).new_page()
                p.goto(f'{server.url}/login?role={role}', wait_until='load')
                p.evaluate("""async ([role, email, password, key]) => {
                    const form = new FormData(document.querySelector('form[action*="login"], form'));
                    form.set('role', role); form.set('email', email); form.set('password', password);
                    form.set('secret_key', key);      // the super admin's, when an earlier test file set one (UPG-775)
                    await fetch('/login', {method: 'POST', body: form});
                }""", [role, people[role], PASSWORD, app.config.get('MASTER_SECRET_KEY') or ''])
                return p
            yield {'page': page, 'url': server.url}
    finally:
        browser.close()
        play.stop()
        for event_id in ids:
            db.collection('events').document(event_id).delete()
        for email in people.values():
            db.collection('users').document(email).delete()


def test_long_pages_open_at_the_top(many):
    page = many['page']('SuperAdmin')
    assert page.evaluate('document.activeElement.type') in ('email', 'text')      # the login page's first box, already in view
    page.goto(many['url'] + '/admin/dashboard', wait_until='load')
    page.wait_for_timeout(600)
    assert page.evaluate('scrollY') == 0
    assert page.evaluate("document.querySelector('#eventSearch').getBoundingClientRect().top > innerHeight")
    page.goto(many['url'] + '/spoc/create_event', wait_until='load')
    page.wait_for_timeout(600)
    assert page.evaluate('scrollY') == 0


def test_each_venue_is_under_its_own_event(many):
    page = many['page']('SuperAdmin')
    page.goto(many['url'] + '/admin/dashboard', wait_until='load')
    rows = page.evaluate("""() => [...document.querySelectorAll('tr[data-title]')].map(tr => {
        const r = e => e.getBoundingClientRect(), cell = r(tr.cells[0]), t = r(tr.querySelector('.ev-title')), v = r(tr.querySelector('.ev-venue'));
        return v.top >= t.bottom - 1 && v.bottom <= cell.bottom + 1 && v.left >= cell.left})""")
    assert len(rows) > 5 and all(rows)


@pytest.mark.parametrize('width,height', [(1440, 860), (390, 844)])
def test_every_step_of_the_first_tour_is_on_the_screen(many, width, height):
    page = many['page']('ClubSPOC', width, height)
    page.goto(many['url'] + '/spoc/dashboard', wait_until='load')
    page.locator('#tour-tooltip').wait_for(state='visible', timeout=6000)
    seen = []
    for _ in range(12):
        page.wait_for_timeout(420)      # the message slides in
        if not page.locator('#tour-tooltip').is_visible():
            break
        box = page.evaluate("""() => { const r = document.getElementById('tour-tooltip').getBoundingClientRect();
            const b = document.getElementById('tour-btn-next'), n = b.getBoundingClientRect();
            const on = document.elementFromPoint(n.x + n.width / 2, n.y + n.height / 2);
            return {title: document.getElementById('tour-title').innerText, top: r.top, left: r.left,
                    below: innerHeight - r.bottom, right: document.documentElement.clientWidth - r.right, pressable: on === b}}""")
        assert min(box['top'], box['left'], box['below'], box['right']) >= 0 and box['pressable'], box
        seen.append(box['title'])
        page.locator('#tour-btn-next').click()
    assert seen[0] == 'Home' and len(seen) >= 6, seen
