"""
tests/test_one_search_box.py — UPG-762 and UPG-763.

- UPG-763: a list has one search box. A list with pages searches the whole
  list as you type (it used to have a second box under the first, which
  answered "0 of 25" for somebody on page 2). On the admin dashboard typing
  filters the rows shown and Enter searches every event; the audit log is
  searched on Enter.
- UPG-762: the Super Admin's page about a person names their events.
"""
import pytest

from tests.test_admin_control import _event, admin  # noqa: F401  (fixture)
from tests.test_integration_flow import PASSWORD, _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

BOXES = """() => [...document.querySelectorAll('main input[type=search], main input[name=q], main .table-filter input, main #searchBox')]
  .filter(b => b.checkVisibility()).map(b => b.placeholder)"""


@pytest.fixture
def many(admin):   # noqa: F811
    d = admin
    event_id = _event(d)
    word = _unique('Zubaida')
    for i in range(32):
        reg = _unique('REG')
        d['db'].collection('registrations').document(reg).set({
            'event_id': event_id, 'lead_name': word if i == 0 else f'Person {i:02d}', 'team_name': f'Side {i:02d}',
            'lead_email': f"{_unique('one')}@test.edu", 'status': 'Confirmed',
            'registered_at': f'2026-10-{1 if i == 0 else 2:02d} 10:{i:02d}:00'})
        d['db'].collection('form_submissions').document(_unique('SUB')).set({
            'event_id': event_id, 'reg_id': reg, 'registration_id': reg, 'name': word if i == 0 else f'Person {i:02d}', 'email': f"{_unique('one')}@test.edu",
            'submitted_at': f'2026-10-{1 if i == 0 else 2:02d} 10:{i:02d}:00', 'answers': {}})
    return dict(d, event_id=event_id, word=word)


def _open(d, work, email=None, role='SuperAdmin'):
    from tests.headless import chromium, live_server
    p, browser = chromium()
    try:
        with live_server(d['app']) as server:
            ctx = browser.new_context(viewport={'width': 1280, 'height': 800})
            _routes(ctx, server.url)
            page = ctx.new_page()
            if role == 'SuperAdmin':
                page.goto(server.url + '/login')
                page.select_option('#roleSelect', role)
                page.fill('#emailInput', d['email'])
                page.fill('#passwordInput', PASSWORD)
                page.fill('#secretKeyInput', d['app'].config.get('MASTER_SECRET_KEY', ''))
                with page.expect_navigation():
                    page.click('button[type=submit]')
                assert '/login' not in page.url, page.url
            else:
                _login_in_browser(page, server.url, email, role)
            work(page, server.url)
    finally:
        browser.close()
        p.stop()


def test_typing_searches_the_whole_list_from_its_one_box(many):
    d = many

    def work(page, base):
        for path, box, rows in (
                (f"/admin/registrations?event={d['event_id']}", '#ar-q', 'main table tbody > tr'),
                (f"/forms/responses/{d['event_id']}", '#search-input', '#responses-table tbody > tr')):
            page.goto(base + path)
            assert len(page.evaluate(BOXES)) == 1, (path, page.evaluate(BOXES))
            assert page.locator(rows).count() == 25 and d['word'] not in page.locator('main').inner_text(), path
            page.locator(box).press_sequentially(d['word'])
            page.get_by_text(d['word'], exact=True).first.wait_for(timeout=8000)      # from page 2, without a key press more
            assert page.locator(rows).count() == 1 and page.locator(box).input_value() == d['word'], path
            assert len(page.evaluate(BOXES)) == 1 and 'q=' in page.url, path
            page.locator(box).fill('nobody has this name')
            page.locator('main .se-empty, main .empty-state, main [class*=empty]').first.wait_for(timeout=8000)
            page.locator(box).fill('')
            page.locator(rows).nth(24).wait_for(timeout=8000)                         # and the whole list is back
        for path in ('/admin/events', '/admin/audit_log'):
            page.goto(base + path)
            assert len(page.evaluate(BOXES)) == 1, (path, page.evaluate(BOXES))
        # A search of the log reads all of it, so it waits for Enter
        assert page.locator('form[data-live-search]').count() == 0
        page.fill('#filterText', 'create')
        page.press('#filterText', 'Enter')
        page.wait_for_url('**q=create*', timeout=8000)
        assert page.locator('#auditTable tbody tr').count() >= 1
    _open(d, work)


def test_the_other_filters_stay_while_you_type(many):
    d = many

    def work(page, base):
        page.goto(f"{base}/admin/registrations?event={d['event_id']}&status=confirmed")
        page.locator('#ar-q').press_sequentially('Side 0')
        page.wait_for_url('**q=Side*', timeout=8000)
        assert page.locator('main table tbody > tr').count() == 10
        assert page.locator('#ar-event').input_value() == d['event_id'] and page.locator('#ar-status').input_value() == 'confirmed'
    _open(d, work)


def test_the_dashboards_box_filters_what_is_shown_and_says_enter_searches_all(many):
    d = many
    titles = []
    for i in range(7):
        event_id = _event(d)
        titles.append(_unique(f'Dash {i}'))
        d['db'].collection('events').document(event_id).update({'title': titles[-1]})

    def work(page, base):
        page.goto(base + '/admin/dashboard')
        assert page.evaluate(BOXES) == ['Search events…']
        shown = [r for r in page.locator('#eventsTable tbody .ev-title').all_text_contents()]
        page.fill('#eventSearch', shown[0])
        assert page.locator('#eventsTable tbody tr:visible').count() < len(shown)
        assert 'on this page. Press Enter to search them all.' in page.locator('.table-filter').first.inner_text()
        page.fill('#eventSearch', '')
        assert page.locator('#eventsTable tbody tr:visible').count() == len(shown)
        assert not page.locator('.table-filter').first.is_visible()
        page.fill('#eventSearch', titles[3])
        page.press('#eventSearch', 'Enter')
        page.wait_for_url('**q=Dash*', timeout=8000)
        assert titles[3] in page.locator('#eventsTable').inner_text()
    _open(d, work)


def test_the_room_page_has_one_search_box(many):
    d = many

    def work(page, base):
        page.goto(f"{base}/spoc/room_allocation/{d['event_id']}")
        assert page.evaluate(BOXES) == ['Search team, name or room…']
    _open(d, work, email=d['spoc'], role='ClubSPOC')


def test_a_persons_page_names_their_events(admin):   # noqa: F811
    d = admin
    event_id = _event(d)
    title = _unique('Named Event')
    d['db'].collection('events').document(event_id).update({'title': title})
    student = f"{_unique('named')}@test.edu"
    _user(d['db'], student, 'Student', name='Nila')
    d['db'].collection('registrations').document(_unique('REG')).set({
        'event_id': event_id, 'lead_name': 'Nila', 'lead_email': student, 'status': 'Confirmed'})
    page = d['client'].get(f'/admin/users/{student}').get_data(as_text=True)
    assert title in page and event_id not in page
    assert _login(d['app'], student, 'Student').get(f'/admin/users/{student}').status_code in (302, 403)
