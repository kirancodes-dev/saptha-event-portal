"""UPG-840: a club SPOC who opens the portal for the first time gets through the
main tasks: creating an event without losing it, writing to everybody, finding
the judges, and seeing the next step after publishing and after the results."""
import datetime
import re
import types

import pytest

from tests.headless import until
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

PHONE = {'width': 375, 'height': 812}


@pytest.fixture
def site(real_app):
    app, db = real_app
    s = types.SimpleNamespace(app=app, db=db, spoc=f"{_unique('easyspoc')}@test.edu")
    _user(db, s.spoc, 'ClubSPOC', name='Leela Nair')
    s.client = _login(app, s.spoc, 'ClubSPOC')

    def event(date='2031-06-01', team=True, **fields):
        event_id = _create_event(s.client, db, _unique('Easy event'), date, team=team)
        if fields:
            db.collection('events').document(event_id).update(fields)
        return event_id

    def register(event_id, status='Confirmed', **more):
        ref = db.collection('registrations').document(_unique('REG'))
        ref.set(dict({'event_id': event_id, 'lead_email': f"{_unique('lead')}@test.edu", 'lead_name': 'Asha Rao',
                      'team_name': _unique('Team'), 'status': status, 'members': []}, **more))
        return ref.id
    s.event, s.register = event, register
    s.ev = lambda event_id: db.collection('events').document(event_id).get().to_dict()
    s.page = lambda path: s.client.get(path).get_data(as_text=True)
    s.flashes = lambda path: re.findall(r'data-flash[^>]*>\s*(.*?)\s*</', s.page(path), re.S)
    return s


@pytest.fixture(scope='module')
def browser():
    from tests.headless import chromium
    p, browser = chromium()
    yield browser
    browser.close()
    p.stop()


@pytest.fixture
def phone(site, browser):
    """The SPOC signed in on a phone: `phone.page`, `phone.url`, and every question the page asked."""
    from tests.headless import live_server
    with live_server(site.app) as server:
        context = browser.new_context(viewport=PHONE, reduced_motion='reduce')
        _routes(context, server.url)
        context.add_init_script("localStorage.setItem('spoc-dashboard-tour-completed', 'true')")
        page = context.new_page()
        page.set_default_timeout(8000)
        out = types.SimpleNamespace(page=page, url=server.url, asked=[], say_yes=False, errors=[])

        def answer(dialog):
            out.asked.append(dialog.message or dialog.type)
            dialog.accept() if out.say_yes else dialog.dismiss()
        page.on('dialog', answer)
        page.on('pageerror', lambda e: out.errors.append(str(e)))
        _login_in_browser(page, server.url, site.spoc, 'ClubSPOC')
        yield out
        page.remove_listener('dialog', answer)
        context.close()


def _panel(html, event_id):
    start = html.index(f'id="detail-panel-{event_id}"')
    return html[start:html.index('<!-- /event-detail-panel -->', start)]


def _step(page):
    page.wait_for_timeout(200)
    return page.locator('.wz-step.is-active').get_attribute('data-step')


# ── Creating an event ────────────────────────────────────────────────────────

def test_the_kind_of_event_is_asked_for_not_guessed(phone):
    page = phone.page
    page.goto(f'{phone.url}/spoc/create_event')
    assert page.locator('input[name=event_type]:checked').count() == 0
    page.click('#wz-next')
    assert _step(page) == '1' and 'Choose the kind of event' in page.inner_text('#wz-problem')
    page.locator('.type-card').first.click()
    assert page.locator('#wz-problem').count() == 0
    page.click('#wz-next')
    assert _step(page) == '2'


def test_what_is_missing_stands_at_its_field_and_goes_when_put_right(phone):
    """The messages used to pile up at the bottom, over Next."""
    page = phone.page
    page.goto(f'{phone.url}/spoc/create_event')
    page.locator('.type-card').first.click()
    page.click('#wz-next')
    assert page.locator('label[for="f-title"] .req').is_visible()
    page.click('#wz-next')
    note = page.locator('#wz-problem')
    assert _step(page) == '2' and note.inner_text() == 'Give the event a title.' and note.get_attribute('role') == 'alert'
    assert page.get_attribute('#f-title', 'aria-invalid') == 'true'
    page.fill('#f-title', 'Hack the Campus')
    assert note.count() == 0 and page.get_attribute('#f-title', 'aria-invalid') is None
    page.click('#wz-next')
    assert page.locator('label[for="f-venue"] .req').is_visible()
    for field, value in (('#f-date', '2031-06-01'), ('#f-deadline', '2031-05-30'), ('#f-venue', 'Hall A')):
        page.click('#wz-next')
        assert _step(page) == '3' and note.count() == 1
        box, bar = note.bounding_box(), page.locator('#wz-pager').bounding_box()
        assert 0 < box['y'] and box['y'] + box['height'] <= bar['y'], (field, box, bar)   # in sight, above the buttons
        page.fill(field, value)
        assert note.count() == 0
    page.click('#wz-next')
    assert _step(page) == '4' and 'Give the event a title.' not in page.inner_text('#sp-toast-container')
    assert phone.errors == []


def test_back_on_the_phone_goes_one_step_back_and_leaving_asks_first(phone):
    page = phone.page
    page.goto(f'{phone.url}/spoc/create_event')
    page.locator('.type-card').first.click()
    page.click('#wz-next')
    assert _step(page) == '2'
    page.fill('#f-title', 'Hack the Campus')
    page.click('#wz-next')
    assert _step(page) == '3'
    page.go_back()
    assert page.url.endswith('/spoc/create_event') and _step(page) == '2'
    assert page.input_value('#f-title') == 'Hack the Campus'
    page.go_forward()
    assert _step(page) == '3'
    page.click('#wz-back')
    assert _step(page) == '2'
    page.locator('.mobile-nav-bar a').first.click()
    page.wait_for_timeout(400)
    assert phone.asked and page.url.endswith('/spoc/create_event')     # "stay" was the answer


def test_the_summary_says_dates_as_people_do_and_saving_asks_nothing(phone, site):
    page = phone.page
    page.goto(f'{phone.url}/spoc/create_event')
    page.locator('.type-card').first.click()
    page.click('#wz-next')
    title = _unique('Good CV')
    page.fill('#f-title', title)
    page.click('#wz-next')
    for field, value in (('#f-date', '2031-06-01'), ('#f-time', '10:00'), ('#f-deadline', '2031-05-30'), ('#f-venue', 'Hall A')):
        page.fill(field, value)
    for _ in range(4):
        page.click('#wz-next')
    assert _step(page) == '7'
    said = page.inner_text('.wz-step.is-active')
    assert re.search(r'Sun, 1 Jun\w* 2031, 10:00', said) and re.search(r'until Fri, 30 May 2031', said) and '2031-06-01' not in said
    page.locator('.wz-step.is-active button[type=submit]').click()
    page.wait_for_url('**/review')
    assert phone.asked == []
    assert len(list(site.db.collection('events').where('title', '==', title).stream())) == 1


def test_one_change_to_an_event_is_saved_from_the_step_it_is_on(phone, site):
    page, event_id = phone.page, site.event()
    page.goto(f'{phone.url}/spoc/event/{event_id}/setup#step-3')
    page.fill('#f-venue', 'Seminar Hall 2')
    page.click('#wz-save')
    page.wait_for_url('**/review')
    assert site.ev(event_id)['venue'] == 'Seminar Hall 2' and phone.asked == []
    page.goto(f'{phone.url}/spoc/create_event')
    assert page.locator('#wz-save').count() == 0                       # a new event is saved after the last look


# ── Email everyone ───────────────────────────────────────────────────────────

def test_the_email_window_previews_writes_and_asks_before_it_sends(phone, site, monkeypatch):
    import utils_email
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, *a, **k: sent.append(to) or True)
    event_id = site.event()
    site.register(event_id)
    site.register(event_id, status='confirmed')
    site.register(event_id, status='Pending Payment')
    page = phone.page
    page.goto(f'{phone.url}/spoc/dashboard#event-{event_id}')
    panel = page.locator(f'#detail-panel-{event_id}')
    panel.locator('.tab-btn[data-tab="comms"]').click()
    panel.locator('[data-email-everyone]').click()

    page.fill('#ai-copy-prompt', 'bring your laptop')                  # the button did nothing but an error
    page.get_by_role('button', name='Write it').click()
    until(page, "document.getElementById('blast-body-input').value")
    page.locator('#blastModal [data-h-click="spoc/dashboard:49"]').click()
    close = page.get_by_role('button', name='Close Preview')
    close.wait_for()
    close.click()                                                      # it was behind the email window
    assert not page.locator('#blastPreviewModal').is_visible()

    page.get_by_role('button', name='Send the email').click()
    page.wait_for_timeout(600)
    assert phone.asked == ["Send this email to 2 people now? It can't be taken back."] and sent == []
    assert page.input_value('#blast-body-input')                       # "no" loses nothing
    phone.say_yes = True
    page.get_by_role('button', name='Send the email').click()
    page.wait_for_selector('.se-toast__msg:has-text("Email sent to 2 registrants")')
    assert len(sent) == 2 and page.locator(f'#detail-panel-{event_id}').is_visible()    # back at the event
    assert phone.errors == []


# ── The people who help ──────────────────────────────────────────────────────

def test_the_event_shows_its_coordinators_and_judges(site):
    event_id = site.event(coordinators=[], staff=[
        {'name': 'Suresh Babu', 'email': 'suresh@test.edu', 'role': 'EventCoordinator'},
        {'name': 'Dr. Arun Menon', 'email': 'arun@test.edu', 'role': 'Judge'}])
    panel = _panel(site.page('/spoc/dashboard'), event_id)
    chips = re.findall(r'class="coord-chip">\s*<i[^>]*></i>\s*([^<]+?)\s*<', panel)
    assert chips == ['suresh@test.edu', 'Dr. Arun Menon']
    assert 'No coordinators yet' not in panel and 'No judges yet' not in panel
    nobody = site.event()
    panel = _panel(site.page('/spoc/dashboard'), nobody)
    assert 'No coordinators yet' in panel and 'No judges yet' in panel


def test_one_judge_comes_before_the_list_and_success_is_no_warning(site):
    event_id, judge = site.event(), f"{_unique('judge')}@test.edu"
    _user(site.db, judge, 'Judge', name='Dr. Arun Menon')
    html = site.page('/spoc/dashboard')
    window = html[html.index(f'id="judgeModal-{event_id}"'):html.index(f'id="roomModal-{event_id}"')]
    assert window.index('/spoc/add_judge/') < window.index('/spoc/upload_judges_csv/')
    for name in ('judge_name', 'judge_email'):
        field = re.search(rf'<input[^>]*name="{name}"[^>]*>', window)[0]
        assert 'required' in field and f'<label class="form-label" for="{re.search("id=.(.+?).[ >]", field)[1]}">' in window

    add = lambda: site.client.post(f'/spoc/add_judge/{event_id}', data={'judge_name': 'Arun', 'judge_email': judge})  # noqa: E731
    add()
    said = ' '.join(site.flashes('/spoc/dashboard'))
    assert f'Dr. Arun Menon ({judge}) is now a judge for this event' in said and '⚠' not in said
    add()
    assert 'was already a judge for this event' in ' '.join(site.flashes('/spoc/dashboard'))
    assert [s['email'] for s in site.ev(event_id)['staff'] if s['role'] == 'Judge'] == [judge]


# ── One main button at a time ────────────────────────────────────────────────

def test_a_draft_has_one_way_out_in_sight_and_the_others_under_the_dots(site):
    event_id = site.event(status='draft')
    panel = _panel(site.page('/spoc/dashboard'), event_id)
    assert 'data-stage-button' not in panel and re.search(r'btn-gold">\s*<i[^>]*></i>\s*Review &amp; publish', panel)
    more = re.search(r'data-more-moves>.*?</ul>', panel, re.S)[0]
    assert 'value="published"' in more


def test_marking_certificates_done_is_not_the_main_button_and_says_nothing_is_sent(site):
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    event_id = site.event(status='completed', date=yesterday, end_date=yesterday)
    panel = _panel(site.page('/spoc/dashboard?status=completed'), event_id)
    more = re.search(r'data-more-moves>.*?</ul>', panel, re.S)[0]
    assert 'value="certified"' in more and 'Nothing is sent.' in more
    assert 'value="certified"' not in panel.replace(more, '')


def test_every_part_of_an_event_and_its_stage_are_on_the_phones_screen(phone, site):
    event_id = site.event(status='in_progress', date=datetime.date.today().isoformat())
    page = phone.page
    page.goto(f'{phone.url}/spoc/dashboard#event-{event_id}')
    panel = page.locator(f'#detail-panel-{event_id}')
    panel.wait_for()
    boxes = [panel.locator('.tab-btn').nth(i).bounding_box() for i in range(panel.locator('.tab-btn').count())]
    boxes.append(panel.locator('.stage-line [aria-current]').bounding_box())
    assert len(boxes) >= 6 and all(b['x'] >= 0 and b['x'] + b['width'] <= PHONE['width'] for b in boxes), boxes


# ── What comes next ──────────────────────────────────────────────────────────

def test_the_publish_button_comes_first_and_then_the_page_says_to_share(site):
    event_id = site.event(status='draft')
    html = site.page(f'/spoc/event/{event_id}/review')
    assert html.index(f'/spoc/event/{event_id}/publish') < html.index(f'href="/certificates/events/{event_id}"')
    assert 'Before you publish' in html and 'data-next-share' not in html
    site.client.post(f'/spoc/event/{event_id}/publish')
    html = site.page(f'/spoc/event/{event_id}/review')
    step = html[html.index('data-next-share'):][:700]
    assert 'People can register now.' in step and f'href="/spoc/event/{event_id}/share"' in step
    assert 'Before you publish' not in html


def test_the_share_page_starts_with_the_events_own_link(site):
    event_id = site.event()
    html = site.page(f'/spoc/event/{event_id}/share')
    first = html[html.index('data-event-link'):html.index('sources-table')]
    link = re.search(r'data-copy="([^"]+)"', first)[1]
    assert link.endswith(f'/event/{event_id}') and 'api.whatsapp.com/send?text=' in first
    assert 'Nobody can open this link yet' not in html
    draft = site.event(status='draft')
    assert 'Nobody can open this link yet' in site.page(f'/spoc/event/{draft}/share')


def test_publishing_results_asks_first_and_then_leads_to_the_certificates(phone, site):
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    event_id = site.event(status='evaluation', date=yesterday, end_date=yesterday)
    site.register(event_id, attendance='Present', scores={'judge@test.edu': {'total': 80, 'criteria': {}}}, score=80)
    site.register(event_id, attendance='Present')
    page = phone.page
    page.goto(f'{phone.url}/spoc/results/{event_id}')
    publish = page.get_by_role('button', name='Publish results')
    publish.click()
    page.wait_for_timeout(300)
    assert 'the event is marked finished' in phone.asked[0] and '1 entry has no score yet' in phone.asked[0]
    assert not site.ev(event_id).get('results_published')
    phone.say_yes = True
    publish.click()
    page.locator('[data-next-certificates] a').click()
    # A finished event isn't in the list the console opens with; the link finds it all the same
    page.wait_for_selector(f'#detail-panel-{event_id} [data-points-due]', state='visible')
    assert page.locator(f'#detail-panel-{event_id} .tab-btn.active').get_attribute('data-tab') == 'certs'


def test_certificates_that_did_not_go_out_are_said_as_a_warning_where_it_is_put_right(site):
    """Without a signatory none goes out; that stood at the end of a green message, on the list of events."""
    today = datetime.date.today().isoformat()
    event_id = site.event(today, results_published=True, status='completed')
    site.register(event_id, attendance='Present', score=80)
    answer = site.client.post(f'/spoc/end_event/{event_id}', data={'template_id': '1'})
    assert answer.headers['Location'].endswith(f'/certificates/events/{event_id}')
    with site.client.session_transaction() as session:
        said = dict(session['_flashes'])
    assert "Certificates weren't issued: Add at least one certificate signatory" in said['warning']
    assert said['success'] == 'Points and badges are given.'
    assert site.client.get(answer.headers['Location']).status_code == 200


def test_the_day_ends_with_publishing_and_what_is_shared_opens_for_anybody(site):
    """With every mark in, nothing on the event's day said where results are published;
    and the results page offered to share its own address, which asks for a sign-in."""
    import services_event_steps
    today = datetime.date.today().isoformat()
    last = services_event_steps.next_steps('e1', site.ev(site.event(today, judges=['judge@test.edu'])), 'day')[-1]
    assert last[:2] == ('Publish the results', '/spoc/results/e1')
    talk = {'title': 'A talk', 'event_type': 'guest_lecture', 'date': today, 'status': 'published'}
    assert not [s for s in services_event_steps.next_steps('e1', talk, 'day') if s[0] == last[0]]

    event_id = site.event(today)
    page = f'/spoc/results/{event_id}'
    assert 'Share results' not in site.page(page)       # nothing to tell yet
    site.db.collection('events').document(event_id).update({'results_published': True})
    shared = re.findall(r'data-url="([^"]*)"', site.page(page))
    assert shared and all(url.endswith(f'/results/{event_id}') and '/spoc/' not in url for url in shared)
    assert site.app.test_client().get('/' + shared[0].split('/', 3)[3]).status_code == 200


def test_after_a_check_in_both_numbers_on_the_page_are_the_same(site):
    """UPG-848: "8 checked in" stood over "Attendance 7", a copy written later."""
    event_id = site.event(datetime.date.today().isoformat(), status='in_progress')
    came, _ = site.register(event_id, payment_status='Free'), site.register(event_id, payment_status='Free')
    site.client.get('/spoc/api/stats')                                   # writes the copy, before anybody came
    assert site.client.post(f'/spoc/api/checkin/{event_id}/{came}', json={}).get_json()['status'] == 'success'
    panel = _panel(site.page('/spoc/dashboard'), event_id)
    top = re.search(r'panel-num-val">(\d+)</span><span class="panel-num-label">checked in', panel)[1]
    card = re.search(r'Attendance</div>\s*<div class="event-stat-val">(\d+) <span[^>]*>\((\d+)%\)', panel)
    assert (top, card[1], card[2]) == ('1', '1', '50')


@pytest.fixture
def judged(site):
    """Today's contest with a judge and one person checked in: the judge's page is empty."""
    judge = f"{_unique('judge')}@test.edu"
    _user(site.db, judge, 'Judge', name='Dr. Arun Menon')
    event_id = site.event(datetime.date.today().isoformat(), team=False, status='in_progress',
                          staff=[{'name': 'Dr. Arun Menon', 'email': judge, 'role': 'Judge'}])
    site.register(event_id, attendance='Present', payment_status='Free', team_name='', lead_name='Meera Reddy')
    client = _login(site.app, judge, 'Judge')
    return types.SimpleNamespace(id=event_id, sees=lambda: 'data-judge-teams-empty' not in client.get(
        f'/judge/event/{event_id}').get_data(as_text=True))


def test_one_switch_from_the_first_step_gives_the_judges_everybody(site, phone, judged):
    """UPG-846: nobody told the organiser that the judges had nobody to mark."""
    assert not judged.sees()
    page, here = phone.page, f'#detail-panel-{judged.id}'
    page.goto(f'{phone.url}/spoc/dashboard#event-{judged.id}')
    step = page.locator(f'{here} [data-next-step]').first
    step.wait_for(state='visible')
    assert step.inner_text().startswith('Give the judges their entries')
    switch = page.locator(f'{here} form[action="/spoc/toggle_openhall/{judged.id}"] button')
    for _ in range(2):                                                   # and again after looking elsewhere
        assert not switch.is_visible()
        step.click()
        switch.wait_for(state='visible')
        page.locator(f'{here} .tab-btn[data-tab="overview"]').click()
    step.click()
    with page.expect_navigation():
        switch.click()
    assert 'Every judge now scores every entry.' in page.inner_text('body')
    assert 'Give the judges their entries' not in page.locator(f'{here} [data-next-steps]').inner_text()
    assert judged.sees() and phone.errors == []


def test_the_rooms_are_one_tap_from_the_same_place(site, phone, judged):
    page, here = phone.page, f'#detail-panel-{judged.id}'
    page.goto(f'{phone.url}/spoc/dashboard#event-{judged.id}/certs')
    page.locator(f'{here} [data-rooms-and-judges]').click()
    window = page.locator(f'#allocateModal{judged.id}')
    window.locator('[name="room_name[]"]').wait_for(state='visible')
    assert 'already has a room gets the new one' in window.inner_text()   # it replaces the SPOC's own room plan (UPG-307)
    window.locator('[name="room_name[]"]').fill('Hall A')
    window.locator('[name="capacity[]"]').fill('20')
    with page.expect_navigation():
        window.locator('[type=submit]').click()
    assert judged.sees() and phone.errors == []
    assert 'Give the judges their entries' not in _panel(site.page('/spoc/dashboard'), judged.id)
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    site.db.collection('events').document(judged.id).update(
        {'date': yesterday, 'end_date': yesterday, 'end_datetime': f'{yesterday}T17:00'})
    over = _panel(site.page(f'/spoc/dashboard?event={judged.id}'), judged.id)
    assert 'data-rooms-and-judges' not in over                           # the desk no longer lists it


def test_a_finished_event_is_still_open_after_something_is_done_to_it(site):
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    event_id = site.event(status='evaluation', date=yesterday, end_date=yesterday)
    there = site.client.post(f'/spoc/event/{event_id}/transition', data={'target_state': 'completed'}).headers['Location']
    assert site.ev(event_id)['status'] == 'completed'
    assert there == f'/spoc/dashboard?event={event_id}#event-{event_id}'
    assert f'id="detail-panel-{event_id}"' in site.page(there.split('#')[0])
    other = f"{_unique('otherspoc')}@test.edu"
    _user(site.db, other, 'ClubSPOC')
    page = _login(site.app, other, 'ClubSPOC').get(there.split('#')[0]).get_data(as_text=True)
    assert f'detail-panel-{event_id}' not in page                      # asking by name shows only one's own


def test_no_internal_number_on_the_edit_page(site):
    text = re.sub(r'<(style|script).*?</\1>', '', site.page(f'/spoc/edit_event/{site.event()}'), flags=re.S)
    assert 'UPG-' not in re.sub(r'<!--.*?-->|<[^>]*>', ' ', text, flags=re.S)
