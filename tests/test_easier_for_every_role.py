"""
tests/test_easier_for_every_role.py — UPG-779 to UPG-784: each role's pages
start with the work, on a phone most of all.

UPG-779, every role: one short path line, no second "back" beside the arrow at the top.
UPG-780, the judge: "Save and next"; events with nobody to mark yet are a short list.
UPG-781, the coordinator: the soonest event first, later ones one tap away on a phone.
UPG-782, the organiser: an event's kind folds while it is edited; the templates are one
  row; a team's rarely used buttons wait behind "Manage".
UPG-783, the admin: the same "Manage" on the admin's lists; people before forms; room
  bookings by the event's name, soonest first.
UPG-784, the student, the volunteer and everyone's profile.
"""
import datetime
import re

import pytest

import services_registration_state as state
from tests import headless
from tests.test_dictated_marks import marking, marking_page  # noqa: F401  (fixtures: one judge, two teams)
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_phone_journey import _routes

PHONE, DESKTOP = {'width': 375, 'height': 812}, {'width': 1280, 'height': 800}


def _day(ahead):
    return (state.today() + datetime.timedelta(days=ahead)).isoformat()


@pytest.fixture
def browse(real_app):
    """`browse(client)` opens the portal in a phone's browser as whoever that test client is signed in as."""
    app, _ = real_app
    open_ones = []

    def start(client):
        play, browser = headless.chromium()
        server = headless.live_server(app)
        at = server.__enter__()
        open_ones.append((play, browser, server))
        context = browser.new_context(viewport=PHONE)
        _routes(context, at.url)
        context.add_cookies([{'name': 'session', 'value': client.get_cookie('session').value, 'url': at.url}])
        page = context.new_page()

        def go(path, size=PHONE):
            page.set_viewport_size(size)
            page.goto('about:blank')                                 # so that a #part of the same page loads it again
            assert page.goto(at.url + path, wait_until='load').status == 200, path
            return page
        return go
    yield start
    for play, browser, server in open_ones:
        browser.close()
        play.stop()
        server.__exit__(None, None, None)


@pytest.fixture
def team(real_app):
    """An organiser, a coordinator, an admin and a volunteer around one event in nine days with two teams."""
    app, db = real_app
    who = {k: f"{_unique('ez' + k)}@test.edu" for k in ('spoc', 'coord', 'admin', 'help')}
    for key, role, name in (('spoc', 'ClubSPOC', 'Olga'), ('coord', 'EventCoordinator', 'Cora Rao'),
                            ('admin', 'SuperAdmin', 'Asha'), ('help', 'Volunteer', 'Vik')):
        _user(db, who[key], role, name=name)
    clients = {'spoc': _login(app, who['spoc'], 'ClubSPOC'), 'coord': _login(app, who['coord'], 'EventCoordinator'),
               'admin': _login(app, who['admin'], 'SuperAdmin'), 'help': _login(app, who['help'], 'Volunteer')}
    made = []

    def event(title, ahead, regs=0, **fields):
        event_id = _create_event(clients['spoc'], db, _unique(title), _day(ahead), team=False)
        db.collection('events').document(event_id).update(dict({'status': 'registration_open', 'staff': [
            {'name': 'Cora Rao', 'email': who['coord'], 'role': 'EventCoordinator'},
            {'name': 'Vik', 'email': who['help'], 'role': 'Volunteer'}]}, **fields))
        made.append(('events', event_id))
        for n in range(regs):
            reg = _unique('REG')
            db.collection('registrations').document(reg).set({
                'event_id': event_id, 'lead_name': f'Lead {n}', 'lead_email': f"{_unique('lead')}@test.edu",
                'status': 'Confirmed', 'payment_status': 'Free', 'registered_at': f'2026-10-01 10:00:0{n}'})
            made.append(('registrations', reg))
        return event_id
    event_id = event('Easy Quiz', 9, regs=2)
    yield {'app': app, 'db': db, 'id': event_id, 'event': event, 'made': made, 'who': who, **clients,
           'title': lambda e: db.collection('events').document(e).get().to_dict()['title']}
    for kind, key in made:
        db.collection(kind).document(key).delete()
    for email in who.values():
        db.collection('users').document(email).delete()


def _shown(page, selector):
    return page.eval_on_selector_all(selector, 'all => all.filter(e => e.checkVisibility()).length')


# ── UPG-779: every role ─────────────────────────────────────────────────────

def test_on_a_phone_the_path_is_one_line_and_back_is_not_there_twice(team, browse):
    go = browse(team['coord'])
    path = f"/coordinator/registrations/{team['id']}"
    page = go(path)
    assert page.locator('.app-bar--has-back').count() == 1           # the arrow at the top
    assert _shown(page, 'main .page-back') == 0
    crumbs = page.locator('.crumbs')
    if crumbs.count():
        assert crumbs.first.bounding_box()['height'] < 40
    page = go(path, DESKTOP)
    assert _shown(page, '.page-back') == 1


def test_the_first_person_of_an_events_list_is_on_the_second_screen_at_the_latest(team, browse):
    page = browse(team['coord'])(f"/coordinator/registrations/{team['id']}")
    first = page.locator('#registrations tr[data-reg]').first.bounding_box()
    assert first['y'] < 2 * PHONE['height'], first
    numbers = page.eval_on_selector_all('.reg-summary__item', 'all => all.map(e => Math.round(e.getBoundingClientRect().top))')
    assert len(numbers) >= 3 and len(set(numbers)) == 1              # one row of numbers


# ── UPG-780: the judge ──────────────────────────────────────────────────────

def test_save_and_next_saves_this_team_and_opens_the_one_without_marks(marking, marking_page):  # noqa: F811
    page = marking_page
    page.locator('.btn-score-sm').first.click()
    first = page.locator('#scoreModalTitle').inner_text()
    page.locator('#saveNextBtn').wait_for(timeout=8000)              # the window itself fades in (UPG-826)
    page.fill('#score-Innovation', '7')
    page.fill('#score-Demo', '15')
    page.locator('#saveNextBtn').click()
    page.locator('#scoreSaved', has_text='22 / 30').wait_for(timeout=8000)
    second = page.locator('#scoreModalTitle').inner_text()
    assert second != first and 'Saved: ' + first.replace('Score: ', '') in page.locator('#scoreSaved').inner_text()
    assert page.input_value('#score-Innovation') == '0'              # the first team's marks don't carry over
    assert not page.locator('#saveNextBtn').is_visible()             # nobody is left after this one
    page.fill('#score-Innovation', '4')
    page.locator('#submitScoreBtn').click()
    page.locator('#scoredCount', has_text='2 / 2').wait_for(timeout=8000)
    page.locator('#scoreModal').wait_for(state='hidden', timeout=8000)


def test_an_event_with_nobody_to_mark_is_a_line_below_the_ones_to_mark(marking):  # noqa: F811
    db = marking['db']
    empty = _create_event(marking['owner'], db, _unique('Empty Finals'), _day(4), team=False)
    db.collection('events').document(empty).update({'status': 'registration_open', 'staff': [
        {'name': 'Judy', 'email': marking['judge'], 'role': 'Judge'}]})
    try:
        page = marking['client'].get('/judge/dashboard').get_data(as_text=True)
        fold = page.index('data-judge-later')
        assert page.index(f"/judge/event/{marking['event']}") < fold < page.index('Empty Finals')
        assert f'/judge/event/{empty}"' not in page                  # no button that leads to an empty page
        assert re.search(r'<details class="judge-later" data-judge-later>', page)
    finally:
        db.collection('events').document(empty).delete()


# ── UPG-781: the coordinator ────────────────────────────────────────────────

def test_the_soonest_event_comes_first_and_later_ones_open_with_one_tap(team, browse):
    later, soon = team['event']('Far Away', 30), team['event']('Very Soon', 0)
    last = team['event']('Farthest', 40)
    page = team['coord'].get('/coordinator/dashboard').get_data(as_text=True)
    order = [page.index(f'data-event-card="{e}"') for e in (soon, team['id'], later, last)]
    assert order == sorted(order)
    go = browse(team['coord'])
    phone = go('/coordinator/dashboard')
    for event_id, folded in ((soon, False), (last, True)):
        card = f'[data-event-card="{event_id}"]'
        assert _shown(phone, f'{card} [data-folded-event]') == int(folded), event_id
        assert bool(_shown(phone, f'{card} a[href^="/coordinator/registrations/"]')) != folded, event_id
    button = phone.locator(f'[data-event-card="{last}"] [data-folded-event] button')
    assert button.get_attribute('data-bs-target') == f'#card-{last}' and button.get_attribute('aria-expanded') == 'false'
    wide = go('/coordinator/dashboard', DESKTOP)                     # a wider screen shows every card whole
    assert _shown(wide, '[data-folded-event]') == 0
    assert _shown(wide, f'[data-event-card="{last}"] a[href^="/coordinator/registrations/"]') >= 1


# ── UPG-782: the organiser ──────────────────────────────────────────────────

def test_a_teams_rare_buttons_wait_behind_manage_on_a_phone_only(team, browse):
    go = browse(team['spoc'])
    row = '#registrations tr[data-reg]'
    page = go(f"/coordinator/registrations/{team['id']}")
    first = page.locator(row).first
    assert _shown(page, f'{row} .row-fold') == 0 and first.locator('.row-more').is_visible()
    first.locator('.row-more').click()
    assert first.locator('.row-more').get_attribute('aria-expanded') == 'true'
    assert first.locator('[data-bs-target^="#cancel-"]').is_visible()
    assert not page.locator(row).nth(1).locator('.row-fold').first.is_visible()      # only that team's
    wide = go(f"/coordinator/registrations/{team['id']}", DESKTOP)
    assert _shown(wide, f'{row} .row-more') == 0 and _shown(wide, f'{row} .row-fold') >= 2


def test_an_edited_events_kind_is_one_line_until_change_is_pressed(team, browse):
    go = browse(team['spoc'])
    team['db'].collection('events').document(team['id']).update({'event_type': 'quiz', 'status': 'draft'})
    page = go(f"/spoc/event/{team['id']}/setup")
    assert _shown(page, '[data-kind-picked]') == 1 and _shown(page, '#wz-kinds .wz-group') == 0
    kept = page.evaluate("() => document.querySelector('input[name=event_type]:checked').value")
    page.locator('[data-change-kind]').click()
    assert _shown(page, '#wz-kinds .wz-group') >= 3 and _shown(page, '[data-kind-picked]') == 0
    assert page.evaluate("() => document.querySelector('input[name=event_type]:checked').value") == kept
    new = go('/spoc/create_event')                                   # a new event starts with the whole list
    assert _shown(new, '#wz-kinds .wz-group') >= 3


def test_the_templates_are_one_row_to_slide_on_a_phone(team, browse):
    for n in range(3):
        name = f'Easy template {n}'
        assert team['spoc'].post(f"/spoc/event/{team['id']}/save_template", data={'name': name}).status_code == 302
    team['made'].extend(('event_templates', t.id) for t in team['db'].collection('event_templates').stream()
                        if (t.to_dict() or {}).get('name', '').startswith('Easy template'))
    page = browse(team['spoc'])('/spoc/create_event')
    tops = page.eval_on_selector_all('.tpl-list > *', 'all => all.map(e => Math.round(e.getBoundingClientRect().top))')
    assert len(tops) >= 3 and len(set(tops)) == 1
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')      # the row slides, not the page


# ── UPG-783: the admin ──────────────────────────────────────────────────────

@pytest.mark.parametrize('path, always', [('/admin/events?q=Easy', 'a[href]'), ('/admin/registrations?q=Lead', 'a[href]')])
def test_the_admins_lists_keep_rare_controls_behind_manage_on_a_phone(team, browse, path, always):
    go = browse(team['admin'])
    page = go(path)
    row = page.locator('tr[data-row-folds]').first
    assert _shown(page, 'tr[data-row-folds] .row-fold') == 0
    assert row.locator(always).first.is_visible()
    row.locator('.row-more').click()
    assert row.locator('.row-fold').first.is_visible()
    wide = go(path, DESKTOP)
    assert _shown(wide, '.row-more') == 0 and _shown(wide, 'tr[data-row-folds] .row-fold') >= 1


def test_without_scripts_no_control_is_hidden(team):
    with open('static/css/refresh.css', encoding='utf-8') as fh:
        css = fh.read()
    for rule in ('[data-row-folds]:has(.fold:not(.fold--open) > .row-more) .row-fold {', '.short-list-later {'):
        before = css[:css.index(rule)]
        assert '(scripting: enabled)' in before[before.rindex('@media'):], rule


def test_people_come_before_the_import_form_and_a_link_to_it_opens_it(team, browse):
    go = browse(team['admin'])
    page = go('/admin/users')
    assert not page.locator('#roster input[type=file]').is_visible()
    page = go('/admin/users#roster')
    page.locator('#roster[open]').wait_for(timeout=5000)
    assert page.locator('#roster input[type=file]').is_visible()
    html = team['admin'].get('/admin/users').get_data(as_text=True)
    assert html.index('<tbody') < html.index('About passwords and roles')


def test_room_bookings_are_named_soonest_first_and_the_filter_finds_every_one(team, browse):
    db, made = team['db'], team['made']
    campus, building, room = _unique('campus'), _unique('building'), _unique('room')
    db.collection('campuses').document(campus).set({'id': campus, 'name': 'Easy Campus', 'slug': campus})
    db.collection('buildings').document(building).set({'id': building, 'campus_id': campus, 'name': 'Easy Block', 'code': 'EZ'})
    db.collection('rooms').document(room).set({'id': room, 'building_id': building, 'name': 'Easy Hall', 'capacity': 50})
    places_made = [('rooms', room), ('buildings', building), ('campuses', campus)]

    def book(ahead, title, status='confirmed'):
        event_id = team['event'](title, max(ahead, 1))
        key = _unique('bk')
        db.collection('venue_bookings').document(key).set({
            'id': key, 'room_id': room, 'event_id': event_id, 'status': status, 'notes': '',
            'start_time': f'{_day(ahead)}T09:30:00+05:30', 'end_time': f'{_day(ahead)}T17:00:00+05:30'})
        made.append(('venue_bookings', key))
        return team['title'](event_id)
    far = book(400, 'Zebra Night')
    many = [book(n, f'Booked {n}') for n in range(2, 13)]
    past, gone = book(-3, 'Past Show'), book(5, 'Called Off', status='cancelled')
    made.extend(places_made)                                         # taken away after the bookings in them

    html = team['admin'].get('/admin/venues').get_data(as_text=True)
    coming = html[html.index('id="bookings"'):html.index('data-bookings-over')]
    over = html[html.index('data-bookings-over'):]
    places = [coming.index(t) for t in many + [far]]
    assert places == sorted(places)
    when = state.today() + datetime.timedelta(days=2)
    assert f"{when.day} {when.strftime('%b %Y')}, 9:30 AM to 5:00 PM" in coming
    assert past in over and gone in over and past not in coming and gone not in coming

    page = browse(team['admin'])('/admin/venues')
    assert _shown(page, '#bookings [data-booking]') == 10
    assert not page.locator('#bookings tr', has_text=far).is_visible()
    box = page.locator('#bookings .table-filter input')
    box.fill('Zebra')
    page.locator('#bookings tr', has_text=far).wait_for(state='visible', timeout=5000)       # typing looks through all
    assert _shown(page, '#bookings [data-booking]') == 1
    box.fill('')
    page.wait_for_timeout(300)
    page.locator('.short-list-more').click()
    assert _shown(page, '#bookings [data-booking]') >= 12 and not page.locator('.short-list-more').is_visible()


# ── UPG-784: the volunteer, the student, and everyone's profile ─────────────

def test_a_volunteer_reads_who_registers_walk_ins_and_still_can_not(team):
    today = team['event']('Gate Day', 0)
    client = team['help']
    page = client.get('/coordinator/scanner').get_data(as_text=True)
    main = page[page.index('<main'):page.index('</main>')]
    assert 'See who to ask' in main and 'Open helpdesk' not in main and 'Walk-in</a>' not in main
    desk = client.get('/coordinator/on_spot')
    text = desk.get_data(as_text=True)
    assert desk.status_code == 200 and 'data-desk-ask' in text
    assert text.index('Gate Day') < text.index('Easy Quiz') and '<strong>Cora Rao</strong>' in text
    assert team['who']['coord'] not in text and '?add=desk' not in text              # a name, no address and no form
    before = len(list(team['db'].collection('registrations').where('event_id', '==', today).stream()))
    sent = client.post('/coordinator/process_walkin', data={'event_id': today, 'name': 'X', 'email': 'x@test.edu'})
    assert sent.status_code == 302
    assert len(list(team['db'].collection('registrations').where('event_id', '==', today).stream())) == before
    assert 'Open helpdesk' in team['coord'].get('/coordinator/scanner').get_data(as_text=True)      # hers is as before
    assert '?add=desk' in team['coord'].get('/coordinator/on_spot').get_data(as_text=True)


def test_a_volunteers_phone_bar_has_the_shifts(team):
    page = team['help'].get('/coordinator/scanner').get_data(as_text=True)
    bar = page[page.index('<nav class="mobile-nav-bar"'):]
    assert re.findall(r'<a href="([^"]+)" class="mobile-nav-item"', bar[:bar.index('</nav>')]) == [
        '/coordinator/scanner', '/volunteer']


def test_later_events_wait_behind_one_line_on_the_scanner_page(team):
    team['event']('Scan Now', 0)
    assert 'data-later-events' not in team['coord'].get('/coordinator/scanner').get_data(as_text=True)       # few: shown
    for n in range(11, 15):
        team['event'](f'Later {n}', n)
    page = team['coord'].get('/coordinator/scanner').get_data(as_text=True)
    assert page.index('Scan Now') < page.index('data-later-events') < page.index('Later 11')
    assert 'Upcoming events (5)' in page


@pytest.mark.parametrize('who, path, said', [
    ('help', '/coordinator/dashboard', 'That page is for event organisers and event coordinators. Your account is for volunteers.'),
    ('coord', '/admin/users', 'That page is for the admin'),
])
def test_another_roles_page_says_whose_it_is_in_words(team, who, path, said):
    client = team[who]
    assert client.get(path).status_code == 302
    with client.session_transaction() as sess:
        words = ' '.join(m for _, m in sess.get('_flashes', []))
    assert '[' not in words and 'EventCoordinator' not in words and 'SuperAdmin' not in words
    assert said in words


def test_your_details_come_first_and_the_camera_opens_the_photo(team, browse):
    html = team['help'].get('/profile/').get_data(as_text=True)
    order = [html.index(x) for x in ('Edit Profile', 'Security Settings', 'id="photo"', 'id="your-data"')]
    assert order == sorted(order)
    for hint in ('autocomplete="current-password"', 'autocomplete="new-password"', 'autocomplete="tel"', 'autocomplete="name"'):
        assert hint in html, hint
    page = browse(team['help'])('/profile/')
    assert page.locator('input[name=name]').bounding_box()['y'] < 1.2 * PHONE['height']
    assert not page.locator('#photo .pcard-body').is_visible()
    page.locator('.profile-hero__photo-btn').click()
    page.locator('#photo[open]').wait_for(timeout=5000)
    assert page.locator('#photo .pcard-body').is_visible()


def test_a_students_locked_code_is_one_line_and_their_record_opens_as_a_pdf(team, browse):
    app, db = team['app'], team['db']
    email = f"{_unique('ezstudent')}@test.edu"
    _user(db, email, 'Student', name='Mira')
    team['made'].append(('users', email))
    reg = _unique('REG')
    db.collection('registrations').document(reg).set({
        'event_id': team['id'], 'lead_name': 'Mira', 'lead_email': email, 'status': 'Confirmed',
        'payment_status': 'Free', 'attendance': 'Pending', 'registered_at': '2026-10-01 10:00:00'})
    team['made'].append(('registrations', reg))
    go = browse(_login(app, email, 'Student'))
    page = go('/participant/dashboard')
    assert page.locator('.qr-box-lms--locked').first.bounding_box()['height'] < 50
    page = go('/participant/ledger')
    tops = page.eval_on_selector_all('.ledger-sums .stat-card', 'all => all.map(e => Math.round(e.getBoundingClientRect().top))')
    assert len(tops) == 3 and len(set(tops)) == 1
    assert page.locator('main a[href="/participant/transcript"]').first.is_visible()
    page = go('/participant/transcript')
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')


# ── The report and the round panel, last looked at (UPG-782, UPG-783) ───────

def test_the_event_report_is_a_card_per_event_with_the_total_first(team, browse):
    go = browse(team['spoc'])
    page = go('/reports/events')
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    wide = "() => { const t = document.querySelector('[data-summary]').parentElement; return t.scrollWidth <= t.clientWidth + 1; }"
    assert page.evaluate(wide)                                       # nothing off to the side
    total, row = page.locator('tr[data-total]'), page.locator(f'tr[data-event="{team["id"]}"]')
    assert total.bounding_box()['y'] < row.bounding_box()['y']
    assert row.locator('[data-k=registrations]').is_visible() and not row.locator('[data-k=pending]').is_visible()
    page.locator('main .row-more').click()
    assert row.locator('[data-k=pending]').is_visible() and total.locator('[data-k=pending]').is_visible()
    labels = page.eval_on_selector_all('tr[data-total] [data-k]', 'all => all.map(e => e.dataset.label)')
    assert len(labels) == 14 and all(labels)                         # each number of the total says what it is
    page = go('/reports/events', DESKTOP)                            # the table as it was
    row = page.locator(f'tr[data-event="{team["id"]}"]')
    assert row.locator('[data-k=pending]').is_visible() and _shown(page, 'main .row-more') == 0
    assert page.locator('tr[data-total]').bounding_box()['y'] > row.bounding_box()['y']


def test_the_round_panels_numbers_are_one_line_on_a_phone(marking, browse):  # noqa: F811
    page = browse(marking['owner'])(f"/spoc/round_panel/{marking['event']}")
    tops = page.eval_on_selector_all('.round-stats .stat-pill', 'all => all.map(e => Math.round(e.getBoundingClientRect().top))')
    assert len(tops) == 4 and len(set(tops)) == 1
    words, button = page.locator('.lock-banner > div').bounding_box(), page.locator('.lock-banner button').bounding_box()
    assert button['y'] >= words['y'] + words['height'] and button['height'] >= 44
