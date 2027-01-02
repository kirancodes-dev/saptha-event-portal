"""
tests/test_phone_tables.py — UPG-761: on a phone, the buttons and boxes in a
list's rows are on the screen, not past its right edge.

- Every table whose rows hold a control has a phone layout (a static check, so
  a new list can't bring the fault back).
- In headless Chromium at 360 and 375 px, on the organisers' and the Super
  Admin's lists, no control in a table is off the screen, no page scrolls
  sideways and each value carries its column's name; at 1280 px the same lists
  are still tables with their headings.
- The "Type to filter" box still filters, and a folded row stays folded.
"""
import datetime
import glob
import os
import re

import pytest

import services_cultural as sc
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LONG = 'Venkatanarasimharajuvaripeta'

# A table with its own phone layout: the shared cards, or one written earlier
PHONE_LAYOUTS = ('table-cards', 'table-stack', 'row-cards', 'table-entry', 'data-phone-cards')
# No layout needed, and why
FITS_AS_IT_IS = {
    ('templates/admin/dashboard.html', 'id="eventsTable"'): "its own phone styles, by id (test_long_phone_pages.py)",
    ('templates/spoc/tournament.html', 'table-tight"'): 'a name, a number and two ticks: fits 360 px (measured below)',
}


def test_every_list_with_buttons_in_its_rows_has_a_phone_layout():
    missing, used = [], set()
    for path in sorted(glob.glob(os.path.join(ROOT, 'templates', '**', '*.html'), recursive=True)):
        with open(path, encoding='utf-8') as fh:
            source = fh.read()
        name = os.path.relpath(path, ROOT)
        for table in re.finditer(r'<table\b([^>]*)>(.*?)</table>', source, re.S):
            attrs, inside = table.groups()
            body = inside[inside.index('<tbody'):] if '<tbody' in inside else inside
            if not re.search(r'<(?:button|form|input|select|textarea)\b|class="[^"]*\bbtn\b', body):
                continue
            if any(layout in attrs for layout in PHONE_LAYOUTS):
                continue
            reasons = [key for key in FITS_AS_IT_IS if key[0] == name and key[1] in attrs]
            used.update(reasons)
            if not reasons:
                missing.append(f"{name}:{source[:table.start()].count(chr(10)) + 1}")
    assert missing == [], f'give these tables class="table-cards" (static/css/global.css, UPG-761): {missing}'
    assert used == set(FITS_AS_IT_IS), 'an exception that no table uses any more'


LISTS = """() => {
  document.querySelectorAll('details').forEach(d => { d.open = true; });
  const off = [], bare = []; let controls = 0, heads = 0;
  for (const t of document.querySelectorAll('main table')) {
    if (t.tHead && t.tHead.getBoundingClientRect().height > 5) heads++;
    for (const e of t.querySelectorAll('button, a, input:not([type=hidden]), select, textarea, summary')) {
      const r = e.getBoundingClientRect();
      if (!r.width || e.closest('.visually-hidden') || !e.checkVisibility()) continue;
      controls++;
      if (r.left < -0.5 || r.right > innerWidth + 0.5) off.push((e.textContent || e.name || '').trim().slice(0, 30));
    }
    if (t.matches('.table-cards')) for (const c of t.querySelectorAll('tbody > tr > td:not(.tc-main, .tc-act, .tc-one, .tc-lead, .tc-empty, [colspan])'))
      if (c.checkVisibility() && !c.dataset.label) bare.push(c.textContent.trim().slice(0, 30));
  }
  return {off, bare, controls, heads, cards: document.querySelectorAll('main .table-cards').length,
          wide: document.documentElement.scrollWidth > innerWidth};
}"""


def _measure(page, base, paths):
    """Every list at both phone widths, then on a computer: what is wrong, and that something was there to see."""
    wrong = []
    for path, least in paths:
        page.set_viewport_size({'width': 375, 'height': 812})
        resp = page.goto(base + path)
        assert resp.status == 200, (path, resp.status)
        for width in (375, 360):
            page.set_viewport_size({'width': width, 'height': 812})
            page.wait_for_timeout(120)
            seen = page.evaluate(LISTS)
            assert seen['controls'] >= least, (path, width, seen)
            if seen['off'] or seen['wide'] or seen['bare']:
                wrong.append((path, width, seen))
        page.set_viewport_size({'width': 1280, 'height': 800})
        page.wait_for_timeout(120)
        seen = page.evaluate(LISTS)
        if seen['off'] or seen['wide'] or (seen['cards'] and not seen['heads']):
            wrong.append((path, 1280, seen))
    return wrong


@pytest.fixture
def lists(real_app):
    """One organiser with an event of each kind whose pages hold lists with buttons, every name a long one."""
    flask_app, db = real_app
    spoc, admin = f"{_unique('ptspoc')}@test.edu", f"{_unique('ptadmin')}@test.edu"
    _user(db, spoc, 'ClubSPOC', name='Olga Organiser')
    _user(db, admin, 'SuperAdmin', name='Asha Rao')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()

    def event(title, team=True, regs=7, fee=0, **fields):
        event_id = _create_event(owner, db, _unique(title), day, team=team, fee=fee)
        if fields:
            db.collection('events').document(event_id).update(fields)
        for i in range(regs):
            db.collection('registrations').document(_unique('REG')).set({
                'event_id': event_id, 'team_name': f'Team {i} {LONG}' if team else '', 'lead_name': f'Lead {i} {LONG}',
                'lead_email': f"{_unique('lead-with-a-long-address')}@test.edu", 'lead_phone': '9876543210',
                'status': 'Confirmed', 'payment_status': 'paid' if fee else 'free', 'amount_paid': fee,
                'members': [{'name': f'Player {n} {LONG}', 'email': f"{_unique('pl')}@test.edu"} for n in range(6)],
                'registered_at': f'2026-10-01 10:00:{i:02d}'})
        return event_id

    show = event('Dance Off', category='Cultural', event_type='cultural_competition')
    db.collection('events').document(show).update({'stage': sc.build(sc.performers(db, show), 'registration')})
    return {'app': flask_app, 'db': db, 'spoc': spoc, 'admin': admin, 'owner': owner, 'event': event, 'show': show}


def _browser_test(d, work):
    from tests.headless import chromium, live_server
    p, browser = chromium()
    try:
        with live_server(d['app']) as server:
            ctx = browser.new_context(viewport={'width': 375, 'height': 812})
            _routes(ctx, server.url)
            work(ctx.new_page(), server.url)
    finally:
        browser.close()
        p.stop()


def test_the_organisers_lists_keep_their_buttons_on_a_phones_screen(lists, monkeypatch):
    import services_hackathon_eval
    monkeypatch.setattr(services_hackathon_eval, 'ai_enabled', lambda: True)     # so that its criteria are on the page
    d = lists
    cup = d['event']('Volleyball Cup', category='Sports', event_type='sports_tournament',
                     details={'sport': 'Volleyball'})
    assert d['owner'].post(f'/tournament/{cup}/generate', data={'format': 'league'}).status_code == 302
    hack = d['event']('Hack Night', event_type='hackathon', regs=3)
    for title in (f'Queue-free canteen for {LONG}', 'Smart attendance'):
        assert d['owner'].post(f'/spoc/hackathon/{hack}/problems', data={
            'title': title, 'track': 'Campus life', 'description': 'What to solve'}).status_code == 302
    drive = d['event']('Campus Drive', team=False, is_placement=True, placement={
        'company': 'Infosys', 'role': 'Systems Engineer', 'branches': [], 'years': [], 'rounds': [
            {'id': 'r1', 'name': 'Aptitude test'}, {'id': 'r2', 'name': 'Technical interview'}]})
    fest = d['event']('Annual Fest', regs=0, event_type='cultural_fest', is_fest=True)
    d['db'].collection('events').document(d['show']).update({'parent_event_id': fest})
    paths = [(f"/cultural/{d['show']}", 14), (f"/coordinator/registrations/{d['show']}", 14),
             (f'/tournament/{cup}', 40), (f'/spoc/hackathon/{hack}', 16), (f'/placement/{drive}', 7),
             (f'/spoc/event/{fest}/review', 1), (f"/spoc/room_allocation/{d['show']}", 7)]

    def work(page, base):
        _login_in_browser(page, base, d['spoc'], 'ClubSPOC')
        assert _measure(page, base, paths) == []

        # The filter box still finds one card, and clearing it brings the rest back
        page.set_viewport_size({'width': 375, 'height': 812})
        page.goto(f"{base}/cultural/{d['show']}")
        rows = "() => [...document.querySelectorAll('main .table-cards tbody tr')].filter(r => r.checkVisibility()).length"
        every = page.evaluate(rows)
        assert every >= 7
        page.locator('.table-filter input, input.table-filter').first.fill('Team 3')
        page.wait_for_timeout(400)
        assert 1 <= page.evaluate(rows) < every
        page.locator('.table-filter input, input.table-filter').first.fill('')
        page.wait_for_timeout(400)
        assert page.evaluate(rows) == every
    _browser_test(d, work)


def test_the_super_admins_lists_keep_their_buttons_on_a_phones_screen(lists):
    d = lists
    d['event']('Paid Workshop', team=False, fee=300, regs=3)
    campus, building, room = _unique('campus'), _unique('building'), _unique('room')
    d['db'].collection('campuses').document(campus).set({'id': campus, 'name': 'Main Campus', 'slug': campus})
    d['db'].collection('buildings').document(building).set({
        'id': building, 'campus_id': campus, 'name': 'CSE & Mechanical Block', 'code': 'CSE'})
    d['db'].collection('rooms').document(room).set({
        'id': room, 'name': f'Seminar Hall {LONG}', 'room_number': 'SH-1', 'building_id': building,
        'capacity': 120, 'facilities': ['Projector', 'Wi-Fi', 'Air conditioning']})

    def work(page, base):
        page.goto(base + '/login')                       # the Super Admin also types the master key
        page.select_option('#roleSelect', 'SuperAdmin')
        page.fill('#emailInput', d['admin'])
        page.fill('#passwordInput', PASSWORD)
        page.fill('#secretKeyInput', d['app'].config.get('MASTER_SECRET_KEY', ''))
        with page.expect_navigation():
            page.click('button[type=submit]')
        assert '/login' not in page.url, page.url
        assert _measure(page, base, [('/admin/registrations', 15), ('/admin/payments', 3), ('/admin/budgets', 2),
                                     ('/admin/venues', 1), ('/naac/', 0), (f"/admin/users/{d['spoc']}", 0),
                                     ('/admin/org_units', 0), ('/admin/sponsors', 0)]) == []
        # A button's words stay on one line, whatever is beside it
        page.set_viewport_size({'width': 360, 'height': 812})
        page.goto(base + '/admin/registrations')
        tall = page.evaluate("""() => [...document.querySelectorAll('main .table-cards .btn')]
            .filter(b => b.checkVisibility() && b.getBoundingClientRect().height > 60).map(b => b.textContent.trim())""")
        assert tall == []
    _browser_test(d, work)
