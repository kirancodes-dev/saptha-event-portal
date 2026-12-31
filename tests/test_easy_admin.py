"""UPG-842: the Super Admin's pages for someone who opens them the first time.
An unfinished choice never emails everybody, dangerous buttons ask first, the
pages speak plainly, and nothing that is needed is off a phone's screen."""
import re
import types

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_phone_journey import _routes

PHONE = {'width': 375, 'height': 812}
DAY = '2031-06-01'


@pytest.fixture
def site(real_app):
    app, db = real_app
    who = types.SimpleNamespace(app=app, db=db, admin=f"{_unique('easyadmin')}@test.edu", spoc=f"{_unique('easyspoc')}@test.edu",
                                student=f"{_unique('easystudent')}@test.edu")
    before = {d.id for d in db.collection('users').stream()}
    _user(db, who.admin, 'SuperAdmin', name='Dean Office')
    _user(db, who.spoc, 'ClubSPOC', name='Club Lead')
    _user(db, who.student, 'Student', name='Asha Rao')
    who.client = _login(app, who.admin, 'SuperAdmin')
    organiser = _login(app, who.spoc, 'ClubSPOC')
    made = []

    def event(status=None):
        made.append(_create_event(organiser, db, _unique('Easy'), DAY, team=False))
        if status:
            db.collection('events').document(made[-1]).update({'status': status})
        return made[-1]

    def register(event_id, **more):
        reg = _unique('REG')
        db.collection('registrations').document(reg).set({
            'event_id': event_id, 'event_title': 'Easy', 'lead_email': who.student, 'lead_name': 'Asha Rao',
            'status': 'confirmed', 'attendance': 'Pending', 'registered_at': '2030-10-01 10:00:00', **more})
        return reg
    who.event, who.register = event, register
    who.page = lambda path: who.client.get(path).get_data(as_text=True)
    who.doc = lambda coll, key: db.collection(coll).document(key).get().to_dict() or {}
    yield who
    for key in made:
        db.collection('events').document(key).delete()
        for r in db.collection('registrations').where('event_id', '==', key).stream():
            r.reference.delete()
    for d in db.collection('users').stream():
        if d.id not in before:
            d.reference.delete()


@pytest.fixture(scope='module')
def browser():
    from tests.headless import chromium
    p, browser = chromium()
    yield browser
    browser.close()
    p.stop()


@pytest.fixture
def phone(site, browser):
    """A phone signed in as the Super Admin; `asked` holds each question, `answer` says yes or no to it."""
    from tests.headless import live_server
    with live_server(site.app) as server:
        context = browser.new_context(viewport=PHONE)
        context.add_cookies([{'name': 'session', 'value': site.client.get_cookie('session').value, 'url': server.url}])
        page = context.new_page()
        _routes(page, server.url)
        page.set_default_timeout(10000)
        page.asked, page.answer = [], False

        def said(dialog):
            page.asked.append(dialog.message)
            dialog.accept() if page.answer else dialog.dismiss()
        page.on('dialog', said)
        page.open = lambda path: page.goto(server.url + path, wait_until='load')
        page.fits = lambda: page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        yield page
        context.close()


def _flat(html):
    return re.sub(r'\s+', ' ', html)


# ── Send email ──────────────────────────────────────────────────────────────

@pytest.fixture
def outbox(monkeypatch):
    import utils_email
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, *a, **k: sent.append(to) or True)
    return sent


@pytest.mark.parametrize('choice, says', [
    ({'audience': 'event_regs', 'event_id': ''}, 'Choose the event first. Nothing was sent.'),
    ({'audience': 'role_filter', 'role_filter': ''}, 'Choose the role first. Nothing was sent.'),
    ({}, 'Choose who it goes to first. Nothing was sent.')])
def test_a_choice_left_open_emails_nobody_and_keeps_what_was_written(site, outbox, choice, says):
    page = site.client.post('/admin/send_email', data={**choice, 'subject': 'Hall changed', 'message': 'Now in Hall 2'}).get_data(as_text=True)
    assert outbox == []                                                  # it went to every account
    assert says in page and 'value="Hall changed"' in page and '>Now in Hall 2</textarea>' in page


def test_every_role_offered_reaches_its_people(site, outbox):
    coordinator, admin = f"{_unique('coord')}@test.edu", f"{_unique('oldadmin')}@test.edu"
    _user(site.db, coordinator, 'EventCoordinator')
    _user(site.db, admin, 'Admin')                                       # stored under the older name
    offered = re.findall(r'<option value="(\w+)" data-people="(\d+)"', site.page('/admin/send_email'))
    assert [v for v, _ in offered] == ['Student', 'EventCoordinator', 'ClubSPOC', 'Judge', 'SuperAdmin']
    for role, person in (('EventCoordinator', coordinator), ('SuperAdmin', admin)):
        outbox.clear()
        site.client.post('/admin/send_email', data={'audience': 'role_filter', 'role_filter': role, 'subject': 's', 'message': 'm'})
        assert person in outbox and len(outbox) == int(dict(offered)[role]) and site.student not in outbox


def test_the_question_before_sending_names_who_gets_it(site, phone, outbox, monkeypatch):
    for name in ('BREVO_API_KEY', 'RESEND_API_KEY', 'MAIL_USER', 'MAIL_PASS', 'MAIL_PASSWORD'):
        monkeypatch.delenv(name, raising=False)
    event = site.event()
    phone.open('/admin/send_email')
    assert phone.locator('[data-mail-not-ready]').is_visible()
    assert phone.locator('input[name="audience"]:checked').count() == 0  # "All users" was chosen already
    phone.locator('input[name="subject"]').fill('Hall changed')
    phone.locator('#msgBody').fill('Now in Hall 2')
    phone.locator('#radioEvent').check()
    send = phone.locator('#emailForm button[type="submit"]')
    send.click()
    assert phone.evaluate("document.querySelector('#eventPicker select').validity.valueMissing") and outbox == []
    phone.locator('#eventPicker select').select_option(event)
    send.click()
    phone.locator('#radioRole').check()
    phone.locator('#rolePicker select').select_option('Judge')
    send.click()
    title = site.doc('events', event)['title']
    assert title in phone.asked[-2] and 'Judge' in phone.asked[-1] and outbox == []


# ── Audit log ───────────────────────────────────────────────────────────────

def test_the_audit_log_speaks_plainly_and_fits_a_phone(site, phone):
    from services_activity import action_text
    mark = _unique('mark')
    site.db.collection('audit_log').document(mark).set({'action': 'ROLE_ASSIGNED', 'details': mark, 'user': site.admin, 'user_role': 'ClubSPOC',
                                                        'role': 'ClubSPOC', 'timestamp': '2031-01-01T06:30:00+00:00'})
    phone.open(f'/admin/audit_log?q={mark}')
    row = phone.locator('#auditTable tbody tr').first
    text = row.inner_text()
    assert action_text('ROLE_ASSIGNED').lower() in text.lower() and 'ROLE_ASSIGNED' not in text and 'Club SPOC' in text
    assert '12:00' in text and '06:30' not in text                       # the time in India
    assert phone.fits() and row.evaluate("r => [...r.cells].every(c => c.getBoundingClientRect().right <= innerWidth)")
    # and it can be read in the dark look too: the text was as dark as the page
    light = "e => getComputedStyle(e).color.match(/\\d+/g).slice(0, 3).reduce((a, b) => a + +b, 0) / 3"
    assert row.locator('.details-cell').evaluate(light) < 100
    phone.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    phone.wait_for_timeout(400)
    assert row.locator('.details-cell').evaluate(light) > 150
    site.db.collection('audit_log').document(mark).delete()


# ── Departments and clubs ───────────────────────────────────────────────────

def test_someone_is_put_in_charge_by_names_not_ids(site, phone):
    unit = _unique('unit')
    site.db.collection('org_units').document(unit).set({'id': unit, 'name': 'Robotics ' + unit, 'type': 'club', 'parent_id': 'central'})
    phone.open('/admin/org_units')
    assert phone.locator('select[name="role"]').input_value() == ''       # Super Admin was chosen already
    assert not phone.locator('#scope_unit').is_visible() and phone.fits()
    phone.locator('input[name="user_id"]').fill(site.student)
    phone.locator('select[name="role"]').select_option('ClubSPOC')
    phone.locator('#scope_type_select').select_option('event')
    assert phone.locator('#scope_event').is_visible() and not phone.locator('#scope_unit').is_visible()
    phone.locator('#scope_type_select').select_option('unit')
    phone.locator('#scope_unit').select_option(label='Robotics ' + unit)
    phone.locator('form[action="/admin/roles/assign"] button').click()
    phone.wait_for_load_state()
    row = phone.locator('tr', has_text=site.student)
    assert 'Robotics ' + unit in row.inner_text() and 'Club SPOC' in row.inner_text()
    given = [d.to_dict() for d in site.db.collection('role_assignments').where('user_id', '==', site.student).stream()]
    assert [(g['scope_type'], g['scope_id']) for g in given] == [('unit', unit)]
    phone.answer = True
    row.get_by_role('button', name='Take away').click()
    phone.wait_for_load_state()
    assert 'Club SPOC' in phone.asked[-1] and site.student in phone.asked[-1]
    assert site.doc('users', site.student)['role'] == 'Student'
    site.db.collection('org_units').document(unit).delete()


def test_a_role_for_no_department_changes_nothing(site):
    site.client.post('/admin/roles/assign', data={'user_id': site.student, 'role': 'ClubSPOC', 'scope_type': 'unit', 'scope_id': ''})
    assert site.doc('users', site.student)['role'] == 'Student'
    assert 'Choose which department or club it is for. Nothing was changed.' in site.page('/admin/org_units')


def test_the_departments_page_has_no_technical_words(site):
    words = re.sub(r'<(script|style)[\s\S]*?</\1>|<[^>]+>', ' ', site.page('/admin/org_units').split('<main', 1)[1])
    for term in ('OrgUnit', 'Slug', 'slug', 'Scope', 'scoped', 'Gatekeeper', 'pending_approval', 'seed'):
        assert term not in words, term


# ── The dashboard ───────────────────────────────────────────────────────────

def test_an_empty_portal_says_what_to_do_first(site, mock_db, monkeypatch):
    import routes_admin
    monkeypatch.setattr(routes_admin, 'db', mock_db)
    mock_db.collection('org_units').document('central').set({'id': 'central', 'name': 'Central'})
    page = site.page('/admin/dashboard')
    assert re.findall(r'data-step="(\w+)" data-done="(\w+)"', page) == [
        (k, 'no') for k in ('details', 'units', 'rooms', 'people', 'students', 'event')]
    mock_db.collection('rooms').document('r1').set({'name': 'Hall'})
    mock_db.collection('users').document('s@test.edu').set({'role': 'ClubSPOC'})
    assert re.findall(r'data-step="(\w+)" data-done="yes"', site.page('/admin/dashboard')) == ['rooms', 'people']
    mock_db.collection('events').document('e1').set({'title': 'First', 'status': 'active', 'date': DAY})
    page = site.page('/admin/dashboard')
    assert 'data-first-steps' not in page and 'Nothing is waiting for you' in page


@pytest.mark.parametrize('path, says', [('/admin/events', 'No events yet'), ('/admin/registrations', 'No registrations yet')])
def test_an_empty_list_doesnt_talk_of_a_search(site, mock_db, monkeypatch, path, says):
    import routes_admin
    monkeypatch.setattr(routes_admin, 'db', mock_db)
    assert says in site.page(path) and ' match' not in site.page(path).split('<main', 1)[1].split('</main>')[0]
    assert says not in site.page(path + '?q=dance')


def test_every_page_of_the_dashboards_heading_is_in_the_menu(site, phone):
    from services_menu import menu_for
    hrefs = {i['href'] for s in menu_for('SuperAdmin', True) for i in s['items']}
    for path in ('/reach/settings', '/whatsapp/settings', '/impact/dashboard', '/naac/', '/certificates/reports/counts'):
        assert path in hrefs and site.client.get(path).status_code == 200, path
    phone.open('/admin/dashboard')
    links = phone.locator('[data-more-pages] a')
    assert links.count() == 5
    assert all(links.nth(n).evaluate('a => a.getBoundingClientRect().right <= innerWidth') for n in range(5))   # not off the edge


def test_the_dashboards_buttons_have_words_on_a_phone_and_delete_says_what_goes(site, phone):
    event = site.event()
    site.register(event)
    phone.open('/admin/dashboard?q=' + site.doc('events', event)['title'].replace(' ', '+'))
    delete = phone.locator(f'form[action="/coordinator/delete_event/{event}"] button')
    assert delete.evaluate("b => getComputedStyle(b, '::after').content") == '"Delete"'
    delete.click()
    assert '1 registration' in phone.asked[-1] and site.doc('events', event)


# ── Events and approvals ────────────────────────────────────────────────────

def test_sending_an_event_back_always_carries_a_reason(site):
    event = site.event('pending_approval')
    page = _flat(site.page('/admin/events'))
    assert f'href="/approvals#approval-{event}">Send back with a reason' in page
    assert 'Send back to draft' not in page
    queue = _flat(site.page('/approvals'))
    card = queue[queue.index(f'id="approval-{event}"'):].split('</section>')[0]
    assert f'href="/spoc/event/{event}/review"' in card and 'Sent by Club Lead' in card and 'required' in card
    assert site.client.get(f'/spoc/event/{event}/review').status_code == 200


def test_cancelling_or_handing_over_an_event_asks_first(site, phone):
    event = site.event()
    title = site.doc('events', event)['title']
    phone.open('/admin/events?q=' + title.replace(' ', '+'))
    row = phone.locator('tr[data-row-folds]').first
    assert all(row.locator(f'a[href="{h}"]').inner_text().strip().startswith(w) for h, w in (
        (f'/spoc/event/{event}/setup', 'Edit'), (f'/admin/registrations?event={event}', 'People')))
    row.locator('.row-more').click()
    row.locator('select[name="target_state"]').select_option('cancelled')
    row.get_by_role('button', name='Move').click()
    assert title in phone.asked[-1] and 'Everyone registered' in phone.asked[-1]
    assert site.doc('events', event)['status'] != 'cancelled'
    row.locator('select[name="spoc_email"]').select_option(site.spoc)
    row.locator('.ae-owner button').click()
    assert site.spoc in phone.asked[-1] and len(phone.asked) == 2
    phone.answer = True
    row.locator('select[name="target_state"]').select_option('cancelled')
    row.get_by_role('button', name='Move').click()
    phone.wait_for_load_state()
    assert site.doc('events', event)['status'] == 'cancelled'


# ── Registrations and payments ──────────────────────────────────────────────

def test_cancelling_a_registration_says_so_and_asks(site, phone):
    reg = site.register(site.event())
    phone.open(f'/admin/registrations?q={site.student}')
    row = phone.locator('tr[data-row-folds]').first
    row.locator('.row-more').click()
    button = row.get_by_role('button', name='Cancel registration')
    button.click()
    assert phone.asked == []                                             # a reason first
    row.locator('input[name="reason"]').fill('Double entry')
    button.click()
    assert 'Asha Rao' in phone.asked[-1] and site.doc('registrations', reg)['status'] == 'confirmed'
    phone.answer = True
    button.click()
    phone.wait_for_load_state()
    assert site.doc('registrations', reg)['status'] == 'cancelled'


def test_marking_as_refunded_says_that_no_money_is_sent(site, phone):
    reg = site.register(site.event(), payment_status='paid', amount_paid=300)
    phone.open(f'/admin/payments?q={site.student}')
    row = phone.locator('tr[data-row-folds]').first
    row.locator('.row-more').click()
    row.locator('input[name="reason"]').fill('Paid back in cash')
    row.get_by_role('button', name='Mark as refunded (sends no money)').click()
    assert 'This sends no money' in phone.asked[-1] and site.doc('registrations', reg)['payment_status'] == 'paid'
    row.get_by_role('button', name='Cancel registration').click()
    assert 'No money is sent back' in phone.asked[-1]
    phone.answer = True
    row.get_by_role('button', name='Mark as refunded (sends no money)').click()
    phone.wait_for_load_state()
    assert site.doc('registrations', reg)['payment_status'] == 'Refunded'


# ── Rooms ───────────────────────────────────────────────────────────────────

@pytest.fixture
def room(site):
    from tests.test_admin_cancel_and_rooms import _room
    key = _room(site.client, site.db)
    site.client.post(f'/admin/venues/room/{key}/edit', data={'type': 'seminar_hall', 'facilities': 'Projector, AC'})
    yield key
    site.db.collection('rooms').document(key).delete()


def test_a_room_can_be_put_right_and_not_only_deleted(site, phone, room):
    phone.open('/admin/venues')
    name = site.doc('rooms', room)['name']
    row = phone.locator('tr', has_text=name)
    row.locator('[data-edit-room] summary').click()
    row.locator('input[name="capacity"]').fill('90')
    row.get_by_role('button', name='Save room').click()
    phone.wait_for_load_state()
    now = site.doc('rooms', room)
    assert (now['capacity'], now['name'], now['type'], now['facilities']) == (90, name, 'seminar_hall', ['Projector', 'AC'])
    assert phone.fits()


def test_a_booked_room_says_which_event_has_it(site, room):
    event, booking = site.event(), _unique('bk')
    site.db.collection('venue_bookings').document(booking).set({'room_id': room, 'event_id': event, 'status': 'confirmed',
                                                                'start_time': '2031-06-01T04:30:00+00:00', 'end_time': '2031-06-01T06:30:00+00:00'})
    site.client.post(f'/admin/venues/room/{room}/delete')
    page = site.page('/admin/venues')
    assert site.doc('events', event)['title'] in page and 'Give the event another room or cancel it first' in page
    site.db.collection('venue_bookings').document(booking).update({'start_time': '2020-06-01T04:30:00+00:00', 'end_time': '2020-06-01T06:30:00+00:00'})
    site.client.post(f'/admin/venues/room/{room}/delete')
    assert '1 booking that is over' in site.page('/admin/venues') and site.doc('rooms', room)
    site.db.collection('venue_bookings').document(booking).delete()


def test_the_starter_rooms_ask_before_they_are_added(site, phone):
    before = {d.id for d in site.db.collection('rooms').stream()}
    phone.open('/admin/venues')
    box = phone.locator('details', has=phone.locator('[data-venue-order]'))
    if box.get_attribute('open') is None:
        box.locator('summary').first.click()
    phone.get_by_role('button', name='Add a starter set of rooms').click()
    assert 'Rooms you already have stay' in phone.asked[-1]
    assert {d.id for d in site.db.collection('rooms').stream()} == before
    assert 'Seed' not in phone.locator('main').inner_text()


# ── People ──────────────────────────────────────────────────────────────────

def test_a_new_account_needs_a_role_to_be_chosen(site, phone):
    phone.open('/admin/users')
    phone.locator('summary', has_text='Add a user').click()
    phone.locator('#nu-name').fill('Prof. New')
    new = f"{_unique('prof')}@test.edu"
    phone.locator('#nu-email').fill(new)
    phone.get_by_role('button', name='Create account').click()
    assert phone.evaluate("document.getElementById('nu-role').validity.valueMissing")          # it was Student
    assert not site.doc('users', new)


def test_adding_someone_who_is_there_opens_their_account(site):
    resp = site.client.post('/admin/users/add', data={'name': 'Again', 'email': site.spoc, 'role': 'Judge'})
    assert resp.headers['Location'].endswith(f'/admin/users/{site.spoc}')
    assert 'already has an account: this is it' in site.page(f'/admin/users/{site.spoc}')
    assert site.doc('users', site.spoc)['role'] == 'ClubSPOC'
    assert '<td data-label="Role">Club SPOC</td>' in site.page(f'/admin/users?q={site.spoc}')


def test_the_account_page_helps_someone_who_cant_sign_in(site, phone):
    path = f'/admin/users/{site.student}'
    assert 'Forgot password?' in site.page(path).split('data-sign-in-help')[1].split('</p>')[0]
    phone.open(path)
    box = phone.locator('.ud-actions').bounding_box()
    assert box['y'] < phone.locator('#u-name').bounding_box()['y'] and box['y'] < PHONE['height']
    phone.get_by_role('button', name='Deactivate').click()
    assert 'Asha Rao' in phone.asked[-1] and site.doc('users', site.student).get('is_active') is not False
    phone.answer = True
    phone.get_by_role('button', name='Deactivate').click()
    phone.wait_for_load_state()
    assert site.doc('users', site.student)['is_active'] is False
    assert 'switched off' in phone.locator('[data-sign-in-help]').inner_text()
    site.db.collection('users').document(site.student).update({'is_active': True, 'needs_password_reset': True})
    assert "chosen a password yet" in site.page(path)


# ── The email test, and the roster check ────────────────────────────────────

def test_the_email_test_is_a_page_for_people_and_json_for_scripts(site, monkeypatch):
    import utils_email
    browser_says = {'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'}
    page = site.client.post('/diag/email', headers=browser_says).get_data(as_text=True)
    assert 'data-email-test="sent"' in page and f'The test email was sent to {site.admin}.' in page
    monkeypatch.setattr(utils_email, '_send', lambda *a, **k: False)
    monkeypatch.setenv('BREVO_API_KEY', 'not-a-key')
    page = site.client.post('/diag/email', headers=browser_says).get_data(as_text=True)
    assert 'The test email could not be sent.' in page and 'not-a-key' not in page
    assert site.client.post('/diag/email').get_json()['sent'] is False
    assert site.client.post('/diag/email', headers={'Accept': '*/*'}).is_json


def test_the_reason_a_roster_row_cant_be_used_is_on_the_phones_screen(site, phone):
    phone.open('/admin/users#roster')
    if not phone.locator('#roster-csv').is_visible():
        phone.locator('#roster summary').click()
    phone.set_input_files('#roster-csv', {'name': 'r.csv', 'mimeType': 'text/csv', 'buffer': b'email,name\nnot-an-email,Bad Row\n'})
    phone.get_by_role('button', name='Check the file').click()
    phone.wait_for_load_state()
    why = phone.locator('[data-roster-rows] [data-problem]').first.bounding_box()
    assert why['width'] > 0 and why['x'] >= 0 and why['x'] + why['width'] <= PHONE['width'] and phone.fits()
