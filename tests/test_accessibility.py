"""
tests/test_accessibility.py — UPG-184: the main pages of each role have no
serious or critical finding of axe-core (tests/vendor/axe-core, MPL 2.0), in the
light and the dark look; the registration form is sent with the keyboard alone;
and the page that says what works is linked from every footer.
"""
import datetime
import pathlib

import pytest

import services_registration_state as rs
from tests.headless import chromium, live_server, until
from tests.test_integration_flow import _create_event, _login, _unique, _user

AXE = (pathlib.Path(__file__).parent / 'vendor' / 'axe-core' / 'axe.min.js').read_text(encoding='utf-8')
RULES = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']


@pytest.fixture
def site(real_app):
    app, db = real_app
    people = {role: f"{_unique(role.lower())}@test.edu"
              for role in ('SuperAdmin', 'ClubSPOC', 'EventCoordinator', 'Judge', 'Student')}
    for role, email in people.items():
        _user(db, email, role, 'Asha Rao')
    owner = _login(app, people['ClubSPOC'], 'ClubSPOC')
    day = (rs.today() + datetime.timedelta(days=20)).isoformat()
    ids = {}
    for name, fields in (('open', {}), ('over', {'status': 'completed', 'date': '2026-01-10', 'end_date': '2026-01-10',
                                                 'results_published': True})):
        ids[name] = _create_event(owner, db, _unique('Accessible Event'), day, team=False)
        db.collection('events').document(ids[name]).update(dict({
            'status': 'registration_open', 'reg_deadline': day, 'max_participants': 60, 'prize_1': '5000', 'prize_2': '3000',
            'staff_emails': [people['EventCoordinator'], people['Judge']],
            'judges': [people['Judge']], 'coordinators': [people['EventCoordinator']]}, **fields))
    for name, event_id in ids.items():
        db.collection('registrations').document(f'acc-{event_id}').set({
            'reg_id': f'acc-{event_id}', 'event_id': event_id, 'lead_name': 'Asha Rao', 'lead_email': people['Student'],
            'lead_usn': '1SN22CS101', 'team_name': 'Individual', 'payment_status': 'Free', 'status': 'Confirmed',
            'attendance': 'Present' if name == 'over' else 'Absent'})
    yield {'app': app, 'db': db, 'people': people, 'ids': ids, 'owner': owner}


def _pages(d, role):
    here, over = d['ids']['open'], d['ids']['over']
    return {
        None: ['/', '/events', f'/event/{here}', f'/forms/register/{here}', '/login', '/register', '/calendar', '/help',
               '/privacy', '/accessibility'],
        'Student': ['/participant/dashboard', '/participant/my_events', f'/ticket/acc-{here}', '/certificates/mine', '/profile/',
                    '/gamification/leaderboard'],
        'ClubSPOC': [f'/spoc/dashboard?event={here}', f'/spoc/event/{here}/review', f'/coordinator/registrations/{here}',
                     f'/spoc/event/{here}/share', f'/certificates/events/{over}', f'/spoc/results/{over}', '/spoc/create_event',
                     '/spoc/analytics'],
        'SuperAdmin': ['/admin/dashboard', '/admin/users', '/admin/events'],
        'EventCoordinator': ['/coordinator/dashboard', f'/coordinator/scan/{here}'],
        'Judge': ['/judge/dashboard', f'/judge/event/{here}'],
    }[role]


def _open(d, browser, url, role, theme='light'):
    context = browser.new_context(viewport={'width': 375, 'height': 812}, reduced_motion='reduce', service_workers='block',
                                  bypass_csp=True)
    context.add_init_script(f"localStorage.setItem('ds-theme', '{theme}');"
                            "localStorage.setItem('spoc-dashboard-tour-completed', 'true')")
    if role:
        name = d['app'].config.get('SESSION_COOKIE_NAME', 'session')
        cookie = _login(d['app'], d['people'][role], role).get_cookie(name)
        context.add_cookies([{'name': name, 'value': cookie.value, 'url': url}])
    page = context.new_page()
    page.set_default_timeout(15000)
    return page


@pytest.mark.parametrize('theme', ['light', 'dark'])
@pytest.mark.parametrize('role', [None, 'Student', 'ClubSPOC', 'SuperAdmin', 'EventCoordinator', 'Judge'])
def test_the_main_pages_have_no_serious_finding(site, role, theme):
    found = []
    with live_server(site['app']) as server:
        p, browser = chromium()
        try:
            page = _open(site, browser, server.url, role, theme)
            for path in _pages(site, role):
                answer = page.goto(server.url + path, wait_until='load')
                assert answer.status == 200 and page.url.split('?')[0] == server.url + path.split('?')[0], (path, page.url)
                if path != '/' and '/coordinator/scan/' not in path:      # the home page and the scanner have one look
                    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == theme, path
                page.wait_for_timeout(200)
                page.evaluate(AXE)
                found += [(path, *v) for v in page.evaluate(
                    """rules => axe.run(document, {runOnly: rules, resultTypes: ['violations']}).then(r => r.violations
                       .filter(v => ['serious', 'critical'].includes(v.impact)).map(v => [v.id, v.nodes.length,
                        v.nodes[0].html.slice(0, 160), (v.nodes[0].any[0] || {message: ''}).message]))""", RULES)]
        finally:
            browser.close()
            p.stop()
    assert not found, '\n'.join(map(str, found))


def test_the_form_is_filled_in_and_sent_with_the_keyboard_alone(site):
    here, email = site['ids']['open'], f"{_unique('keys')}@test.edu"
    typed = {'full_name': 'Meera Iyer', 'email': email, 'phone': '9876543210', 'usn': '1SN22CS102'}
    with live_server(site['app']) as server:
        p, browser = chromium()
        try:
            page = _open(site, browser, server.url, None)
            page.goto(server.url + f'/event/{here}', wait_until='load')
            page.keyboard.press('Tab')
            assert 'skip-link' in page.evaluate('document.activeElement.className')
            page.goto(server.url + f'/forms/register/{here}', wait_until='load')     # it starts in the first field
            left = dict(typed)
            for _ in range(80):
                name, kind, ident = page.evaluate("(e => [e.name || '', e.type || '', e.id])(document.activeElement)")
                shown = page.evaluate("(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);"
                                      " return r.width > 0 && (s.outlineStyle !== 'none' || s.boxShadow !== 'none') })(document.activeElement)")
                if name in left:
                    assert shown, f'nothing shows that {name} is chosen'
                    page.keyboard.type(left.pop(name))
                elif name == 'privacy_consent':
                    page.keyboard.press('Space')
                elif ident == 'submit-btn':
                    assert shown and not left, left
                    page.keyboard.press('Enter')
                    break
                page.keyboard.press('Tab')
            page.wait_for_url(lambda url: '/forms/register/' not in url)
        finally:
            browser.close()
            p.stop()
    sent = [r.to_dict() for r in site['db'].collection('registrations').where('lead_email', '==', email).stream()]
    assert [r['lead_name'] for r in sent] == ['Meera Iyer']


def test_an_event_opens_from_its_title_and_a_wide_table_is_reached(site):
    here = site['ids']['open']
    with live_server(site['app']) as server:
        p, browser = chromium()
        try:
            page = _open(site, browser, server.url, None)
            page.goto(server.url + '/', wait_until='load')
            assert page.locator('.ev-card-clickable[role], .ev-card-clickable[tabindex]').count() == 0
            title = page.locator(f'.ev-col[data-id="{here}"] .ev-title a').first
            assert title.get_attribute('href') == f'/event/{here}'
            title.focus()
            page.keyboard.press('Enter')
            page.locator('#eventModalBody .ev-fragment').wait_for()
            page.goto(server.url + '/accessibility', wait_until='load')
            page.evaluate("""() => { const box = document.createElement('div'); box.className = 'table-responsive';
                box.innerHTML = '<table class="table"><caption>Points</caption><tr><td style="min-width:900px">wide</td></tr></table>';
                document.getElementById('main-content').append(box) }""")
            until(page, "!!document.querySelector('.table-responsive[tabindex=\"0\"][role=region]')")
            box = page.locator('.table-responsive')
            assert box.get_attribute('aria-label') == 'Points, table that scrolls sideways'
            box.focus()
            page.keyboard.press('ArrowRight')
            until(page, "document.querySelector('.table-responsive').scrollLeft > 0")
            page.evaluate("document.querySelector('.table-responsive td').style.minWidth = '10px'")
            until(page, "!document.querySelector('.table-responsive').hasAttribute('tabindex')")
            looks = page.evaluate("""() => new Promise(done => { let n = 0; const find = document.querySelectorAll.bind(document);
                document.querySelectorAll = q => { n += q.includes('data-scrolls'); return find(q) }; setTimeout(() => done(n), 400) })""")
            assert looks == 0                                              # at rest the page does nothing
        finally:
            browser.close()
            p.stop()


def test_the_statement_is_in_every_footer_and_claims_only_what_was_checked(site):
    visitor = site['app'].test_client()
    said = visitor.get('/accessibility').get_data(as_text=True)
    assert 'What does not work well yet' in said and "don't claim to meet the whole standard" in said
    for path in ('/', '/login', '/events', '/privacy'):
        assert 'href="/accessibility"' in visitor.get(path).get_data(as_text=True), path
    for code, word in (('hi', 'सुलभता'), ('kn', 'ಪ್ರವೇಶಿಸುವಿಕೆ')):
        visitor.get(f'/lang/{code}?next=/events')
        assert f'<a href="/accessibility">{word}</a>' in visitor.get('/events').get_data(as_text=True)
