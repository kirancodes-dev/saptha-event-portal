"""
tests/test_page_loading.py — UPG-619: a page or panel still on its way shows
its shape, and the busiest pages stay fast.

  * Headless Chromium against the app on a local server, with chosen addresses
    held back: the placeholder shows for a slow page and not for a fast one,
    goes on arrival, on Back and on Escape, and never shows for a file, a new
    tab or a link within the page. Panels filled by a request never keep it.
  * The home page, the student's dashboard, the organisers' dashboards and the
    registrations list ask the database the same number of questions however
    many events and registrations there are.
"""
import inspect
import pathlib
import re
import time
from datetime import date, timedelta

import pytest
from sqlalchemy import event as sa_event

from tests.test_integration_flow import _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / 'static/js/page-loading.js').read_text(encoding='utf-8')
SHAPES = '.page-loading'


class Held:
    """The app, with some addresses answered late or refused."""
    def __init__(self, app):
        self.app, self.late, self.broken = app, {}, set()

    def __call__(self, environ, start_response):
        path = environ.get('PATH_INFO', '')
        for part, seconds in self.late.items():
            if part in path:
                time.sleep(seconds)
        if any(part in path for part in self.broken):
            start_response('500 Internal Server Error', [('Content-Type', 'text/plain')])
            return [b'no']
        return self.app(environ, start_response)


@pytest.fixture
def signed_in(real_app):
    """open(role, **context) -> (page, held, server url), signed in; everything it made is removed."""
    from tests.headless import chromium, live_server
    flask_app, db = real_app
    held = Held(flask_app)
    made = []
    p, browser = chromium()
    server = live_server(held).__enter__()

    def open_as(role, **context):
        email = f"{_unique('loading')}@test.edu"
        _user(db, email, role)
        made.append(email)
        ctx = browser.new_context(**dict({'viewport': {'width': 1280, 'height': 800}}, **context))
        _routes(ctx, server.url)
        ctx.add_init_script(NOTES)
        page = ctx.new_page()
        _login_in_browser(page, server.url, email, role)
        page.wait_for_load_state('load')
        return page, held, server.url
    yield open_as
    browser.close()
    p.stop()
    server.__exit__()
    for email in made:
        db.collection('users').document(email).delete()


def _tap(page, href, **attributes):
    """Add a link to the page and click it, as a person would."""
    page.evaluate("""([href, extra]) => {
        document.querySelectorAll('#tap').forEach(a => a.remove());
        const a = document.createElement('a'); a.id = 'tap'; a.href = href; a.textContent = 'Open';
        a.style.cssText = 'position:fixed;top:45%;left:45%;padding:20px;z-index:99999;background:#fff';
        Object.entries(extra).forEach(([k, v]) => a.setAttribute(k, v));
        document.body.appendChild(a); }""", [href, attributes])
    page.click('#tap', no_wait_after=True)


# Playwright's own calls hold until the next page is there, which is exactly the
# time this file is about: the page notes what it shows, and the next one reads it.
NOTES = """setInterval(() => {
    const shapes = document.querySelector('.page-loading');
    if (!shapes) return;
    const box = s => document.querySelector(s).getBoundingClientRect();
    sessionStorage.setItem('seen', JSON.stringify({
        on: location.pathname, top: box('.page-loading').top, bar: box('.app-bar').bottom, words: shapes.textContent,
        moving: [shapes, ...shapes.querySelectorAll('*')].filter(el => getComputedStyle(el).animationName !== 'none').length}));
    if (sessionStorage.getItem('press')) {
        window.dispatchEvent(new KeyboardEvent('keydown', {key: sessionStorage.getItem('press')}));
        sessionStorage.setItem('left', document.querySelectorAll('.page-loading').length);
    }
}, 40);"""


def _seen(page):
    """What the last placeholder looked like, or None; forgotten once read."""
    return page.evaluate("""() => { const seen = sessionStorage.getItem('seen');
        sessionStorage.removeItem('seen'); return JSON.parse(seen); }""")


# ── Criterion 1 ─────────────────────────────────────────────────────────────

def test_a_slow_page_shows_its_shape_until_it_arrives_and_a_fast_one_never_does(signed_in):
    page, held, url = signed_in('Student')
    _seen(page)
    # Fast: the page is there before anyone would wonder
    _tap(page, '/about')
    page.wait_for_url('**/about')
    page.wait_for_timeout(500)
    assert page.locator(SHAPES).count() == 0 and _seen(page) is None

    # Slow: the shapes cover the content, the bar at the top stays
    held.late['/participant/my_events'] = 1.5
    page.goto(url + '/participant/dashboard')
    _tap(page, '/participant/my_events')
    page.wait_for_url('**/participant/my_events')
    page.wait_for_load_state('load')
    seen = _seen(page)
    assert seen and seen['on'] == '/participant/dashboard', seen
    assert seen['top'] >= seen['bar'] > 0 and 'Loading the page' in seen['words']
    page.wait_for_timeout(500)
    assert page.locator(SHAPES).count() == 0 and _seen(page) is None

    # Back brings the page, not the shapes
    page.go_back()
    page.wait_for_url('**/participant/dashboard')
    page.wait_for_timeout(500)
    assert page.locator(SHAPES).count() == 0


def test_the_shape_leaves_on_escape_and_when_the_page_never_comes(signed_in):
    page, held, url = signed_in('Student')
    held.late['/participant/my_events'] = 1.5
    page.evaluate("sessionStorage.setItem('press', 'Escape')")
    _tap(page, '/participant/my_events')
    page.wait_for_url('**/participant/my_events')
    assert _seen(page) and page.evaluate("sessionStorage.getItem('left')") == '0'
    # Never an endless wait: a way back, then it gives up by itself
    slow, give_up = (int(re.search(rf'{name} = (\d+)', SCRIPT).group(1)) for name in ('SLOW_MS', 'GIVE_UP_MS'))
    assert slow < give_up <= 30000


# ── Criterion 2 ─────────────────────────────────────────────────────────────

def _seen_after(page, seconds):
    """What was shown in this time. The next page may be arriving just now: then it is asked again (UPG-770)."""
    from playwright.sync_api import Error
    page.wait_for_timeout(seconds * 1000)
    for _ in range(20):
        try:
            return _seen(page)
        except Error as exc:
            if 'context was destroyed' not in str(exc):
                raise
            page.wait_for_load_state('load')
    raise AssertionError('the page never settled')


@pytest.mark.parametrize('late', [1.0, 2.0])
def test_files_new_tabs_and_links_within_the_page_never_show_it(signed_in, late):
    page, held, url = signed_in('Student')
    held.late.update(dict.fromkeys(('/export', '/calendar.ics', '/about', '/download', '/od', '/my_events'), late))
    here = page.evaluate('location.pathname + location.search')
    for href, extra in [
            ('/events/nothing/calendar.ics', {}), ('/coordinator/export_registrations/x', {}),
            ('/participant/od?format=csv', {}), ('/verify/x/download', {}), ('/about', {'download': ''}),
            ('/about', {'target': '_blank'}), ('/about', {'data-no-loading': ''}),
            ('#main-content', {}), (here + '#main-content', {})]:
        page.goto(url + here)
        _tap(page, href, **extra)
        assert _seen_after(page, late) is None, (href, extra)
    page.goto(url + here)
    _tap(page, '/participant/my_events')                     # an ordinary link, looked at in the same way, does
    assert _seen_after(page, late)


def test_it_stands_still_for_people_who_ask_for_less_motion(signed_in):
    for setting, moves in (('no-preference', True), ('reduce', False)):
        page, held, url = signed_in('Student', reduced_motion=setting)
        held.late['/participant/my_events'] = 1.5
        _tap(page, '/participant/my_events')
        page.wait_for_url('**/participant/my_events')
        seen = _seen(page)
        assert seen and bool(seen['moving']) is moves, (setting, seen)


FILE = re.compile(re.search(r'var FILE = /(.+)/i;', SCRIPT).group(1).replace(r'\/', '/'), re.I)
SENDS_A_FILE = re.compile(r"attachment|send_file|text/csv|application/pdf|\.ics|_csv\(|_xlsx|_pdf\(|zip")
# A page that only mentions a file: its own ?format= link is what sends one
PAGE_OR_FILE = re.compile(r"args\.get\(\s*['\"](?:format|export|download)['\"]")


def test_every_address_that_sends_a_file_is_known_to_the_script(real_app):
    flask_app, _ = real_app
    unknown = []
    for rule in flask_app.url_map.iter_rules():
        if 'GET' not in rule.methods or rule.endpoint == 'static':
            continue
        try:
            source = inspect.getsource(inspect.unwrap(flask_app.view_functions[rule.endpoint]))
        except (OSError, TypeError):
            continue
        if not SENDS_A_FILE.search(source) or PAGE_OR_FILE.search(source):
            continue
        path = re.sub(r'<[^>]*kind>|<[^>]*fmt>', 'csv', str(rule))
        path = re.sub(r'<[^>]+>', 'abc123', path)
        if not FILE.search(path):
            unknown.append((path, rule.endpoint))
    assert not unknown, unknown
    for page in ('/spoc/dashboard', '/participant/my_events', '/events', '/event/abc', '/', '/admin/budgets',
                 '/certificates/reports/counts', '/hackathon/abc/portal'):
        assert not FILE.search(page), page


# ── Every panel a request fills ─────────────────────────────────────────────

def test_the_notifications_panel_shows_shapes_then_the_answer_or_a_reason(signed_in):
    page, held, url = signed_in('Student')
    held.late['/notifications/feed'] = 0.8
    page.click('#bell-btn')
    assert page.locator('#notif-list [data-skeleton] .skeleton').count() > 0
    page.wait_for_selector('#notif-list [data-skeleton]', state='detached', timeout=4000)
    assert page.locator('#notif-list').inner_text().strip()

    held.late.clear()
    held.broken.add('/notifications/feed')
    page.reload()
    page.click('#bell-btn')
    page.wait_for_selector('#notif-list [data-skeleton]', state='detached', timeout=4000)
    assert 'Could not load' in page.locator('#notif-list').inner_text()


def test_the_consoles_activity_never_stays_loading(signed_in):
    page, held, url = signed_in('ClubSPOC')
    held.broken.add('/spoc/api/stats')
    page.goto(url + '/spoc/dashboard')
    page.wait_for_selector('#live-activity-feed [data-skeleton]', state='detached', timeout=4000)
    assert "couldn't be loaded" in page.locator('#live-activity-feed').text_content()


def test_no_panel_says_loading_without_its_shape():
    bare = re.compile(r'fa-spin[^\n]{0,60}(?:Loading|Querying|Calculating|Recalculating)|>\s*Loading[^<\n]{0,40}(?:…|\.\.\.)\s*<')
    for path in list((ROOT / 'templates').rglob('*.html')) + list((ROOT / 'static/js').rglob('*.js')):
        assert not bare.search(path.read_text(encoding='utf-8')), path


@pytest.mark.parametrize('path', ['/login', '/register'])
def test_the_form_is_there_at_once_not_after_a_made_up_wait(real_app, path):
    flask_app, _ = real_app
    html = flask_app.test_client().get(path).get_data(as_text=True)
    form = re.search(r'<form[^>]*id="main-content"[^>]*>', html).group(0)
    assert 'display:none' not in form.replace(' ', '') and 'formSkeleton' not in html


def test_returning_visitors_get_the_shape_too(real_app):
    """The service worker keeps a copy of these files. One missing address and
    the whole new version would never install."""
    flask_app, _ = real_app
    worker = open('static/sw.js', encoding='utf-8').read()
    shell = re.findall(r"'(/static/[^']+)'", worker.split('PRECACHE_ASSETS = [')[1].split('];')[0])
    assert '/static/css/loading.css' in shell and '/static/js/page-loading.js' in shell
    client = flask_app.test_client()
    assert [a for a in shell if client.get(a).status_code != 200] == []


# ── Criterion 3 ─────────────────────────────────────────────────────────────

def _questions(client, url):
    """How many statements a page sends to the database, asked twice so caches are warm.
    Counted twice, the lower kept: settings are read again every 30 seconds, and
    that one read can fall in either count."""
    return min(_count(client, url), _count(client, url))


def _count(client, url):
    from db_pg import get_engine
    sent = []

    def record(conn, cursor, statement, params, context, executemany):
        sent.append(statement)
    engine = get_engine()
    client.get(url)
    sa_event.listen(engine, 'before_cursor_execute', record)
    try:
        response = client.get(url)
    finally:
        sa_event.remove(engine, 'before_cursor_execute', record)
    assert response.status_code == 200, (url, response.status_code)
    return len(sent)


@pytest.fixture
def busy(real_app):
    """(clients by role, first event id, grow(events, teams)); removed at the end."""
    flask_app, db = real_app
    who = {role: f"{_unique('busy')}@test.edu"
           for role in ('Student', 'ClubSPOC', 'EventCoordinator', 'Judge', 'SuperAdmin')}
    for role, email in who.items():
        _user(db, email, role)
    made = {'events': [], 'registrations': [], 'users': list(who.values())}

    def add(collection, data):
        _, ref = db.collection(collection).add(data)
        made[collection].append(ref.id)
        return ref.id

    def team(event_id, lead):
        add('registrations', {'event_id': event_id, 'lead_email': lead, 'lead_name': 'Lead', 'status': 'Confirmed',
                              'team_name': _unique('Team'), 'members': [{'name': 'Mate', 'email': f"{_unique('m')}@test.edu"}]})

    def grow(events, teams):
        for i in range(events):
            event_id = add('events', {
                'title': _unique('Busy Event'), 'date': (date.today() + timedelta(days=5 + i)).isoformat(),
                'spoc_id': who['ClubSPOC'], 'status': 'registration_open', 'category': 'Technical', 'capacity': 100,
                'staff': [{'email': who['EventCoordinator'], 'role': 'EventCoordinator'}]})
            team(event_id, who['Student'])
        for _ in range(teams):
            team(made['events'][0], f"{_unique('lead')}@test.edu")
    grow(3, 30)
    clients = {role: _login(flask_app, email, role) for role, email in who.items()}
    clients[''] = flask_app.test_client()
    yield clients, made['events'][0], grow
    for collection, ids in made.items():
        for i in ids:
            db.collection(collection).document(i).delete()


def _pages_ask_the_same(busy):
    clients, event_id, grow = busy
    pages = [('', '/', 12), ('', f'/event/{event_id}', 12), ('', '/events', 12), ('Student', '/events', 14),
             ('Student', '/participant/dashboard', 24), ('Student', '/participant/my_events', 24),
             ('ClubSPOC', '/spoc/dashboard', 20), ('ClubSPOC', f'/coordinator/registrations/{event_id}', 24),
             ('EventCoordinator', '/coordinator/dashboard', 20), ('Judge', '/judge/dashboard', 20),
             ('SuperAdmin', '/admin/dashboard', 20)]
    before = {(role, url): _questions(clients[role], url) for role, url, _ in pages}
    grow(12, 40)
    after = {(role, url): _questions(clients[role], url) for role, url, _ in pages}
    assert after == before
    assert not [(role, url, after[role, url]) for role, url, most in pages if after[role, url] > most], after


@pytest.fixture
def whole_lists(monkeypatch):
    """Long lists are read `services_batch.CHUNK` ids at a time. How many batches
    that takes depends on what other tests left in the database, so a list is one
    question here however long it is (UPG-675)."""
    import services_batch
    monkeypatch.setattr(services_batch, 'CHUNK', 20000)


def test_the_busiest_pages_ask_the_same_number_of_questions_as_the_portal_grows(busy, whole_lists):
    _pages_ask_the_same(busy)


@pytest.fixture
def left_behind(real_app):
    """leave(events, registrations, tournaments): what other tests may have left; removed at the end."""
    _, db = real_app
    made = {'events': [], 'registrations': []}

    def add(collection, data):
        _, ref = db.collection(collection).add(data)
        made[collection].append(ref.id)
        return ref.id

    def leave(events=0, registrations=0, tournaments=0):
        for i in range(events + tournaments):
            sheet = {'tournament': {'matches': [{'id': 'm1', 'status': 'scheduled', 'home': 'a', 'away': 'b'}]}}
            add('events', {'title': _unique('Left Behind'), 'status': 'registration_open', 'category': 'Sports',
                           'date': (date.today() + timedelta(days=40)).isoformat(), **(sheet if i < tournaments else {})})
        for _ in range(registrations):
            add('registrations', {'event_id': made['events'][0], 'lead_email': f"{_unique('left')}@test.edu",
                                  'lead_name': 'Left', 'status': 'Confirmed'})
        return made
    yield leave
    for collection, ids in made.items():
        for i in ids:
            db.collection(collection).document(i).delete()


@pytest.mark.parametrize('left', [{'events': 490, 'registrations': 480}, {'events': 600}, {'tournaments': 100}],
                         ids=['490 events and 480 registrations', '600 events', '100 unfinished tournaments'])
def test_what_other_tests_left_behind_does_not_change_the_count(left_behind, left, busy, whole_lists):
    """UPG-675: the count is about the page, not about what was in the database before."""
    left_behind(**left)
    _pages_ask_the_same(busy)


def test_the_home_page_reads_all_tournaments_together_on_the_first_visit_too(real_app, left_behind):
    """UPG-675: one question for the live matches, however many tournaments there are."""
    import services_live_match
    flask_app, db = real_app
    visitor = flask_app.test_client()

    def first_visit():
        visitor.get('/')                       # settings and the like are read
        services_live_match._cache.clear()     # but no live match is remembered
        from db_pg import get_engine
        sent = []

        def record(conn, cursor, statement, params, context, executemany):
            sent.append(statement)
        sa_event.listen(get_engine(), 'before_cursor_execute', record)
        try:
            page = visitor.get('/')
        finally:
            sa_event.remove(get_engine(), 'before_cursor_execute', record)
        assert page.status_code == 200
        return len(sent)
    left_behind(tournaments=1)
    one = min(first_visit(), first_visit())
    left_behind(tournaments=19)
    assert min(first_visit(), first_visit()) == one


def test_tournaments_read_together_say_the_same_as_one_by_one(real_app, left_behind):
    """UPG-675: the grouped read keeps what the single one keeps: being played, the toss, just finished."""
    import services_live_match as live
    _, db = real_app
    made = left_behind(tournaments=3)['events']
    now = live._now()
    live_docs = {
        f'{made[0]}__m1': {'event_id': made[0], 'match_id': 'm1', 'phase': live.IN_PLAY[0]
                           if isinstance(live.IN_PLAY, (list, tuple)) else sorted(live.IN_PLAY)[0]},
        f'{made[1]}__m1': {'event_id': made[1], 'match_id': 'm1', 'phase': 'full_time', 'result': {'ts': now}},
        f'{made[1]}__m2': {'event_id': made[1], 'match_id': 'm2', 'phase': 'not_started', 'home': 'a', 'away': 'b',
                           'toss': {'ts': now, 'winner': 'a'}}}
    kept = [(what, i) for i in made for what in ('live', 'toss', 'done')]
    try:
        for doc_id, data in live_docs.items():
            db.collection(live.COLLECTION).document(doc_id).set(data)
        live._cache.clear()
        alone = {i: live.live_matches(db, i) for i in made}
        remembered = {k: live._cache[k][1] for k in kept}
        live._cache.clear()
        assert live._live_together(db, made) == alone
        assert {k: live._cache[k][1] for k in kept} == remembered
        assert alone[made[0]] and remembered['done', made[1]] and remembered['toss', made[1]] and alone[made[2]] == {}
    finally:
        for doc_id in live_docs:
            db.collection(live.COLLECTION).document(doc_id).delete()
        live._cache.clear()


def test_a_member_of_many_teams_waits_no_longer_than_a_member_of_one(real_app, left_behind, whole_lists):
    """UPG-825: the teams somebody is in without leading them are read together, and all of them show."""
    flask_app, db = real_app
    me = f"{_unique('mate')}@test.edu"
    _user(db, me, 'Student')
    events = left_behind(events=8)['events']
    teams = []

    def join(event_ids):
        for event_id in event_ids:
            _, ref = db.collection('registrations').add({
                'event_id': event_id, 'lead_email': f"{_unique('lead')}@test.edu", 'lead_name': 'Lead',
                'status': 'Confirmed', 'team_name': _unique('Team'), 'members': [{'name': 'Me', 'email': me}]})
            teams.append(ref.id)
    try:
        client = _login(flask_app, me, 'Student')
        join(events[:1])
        pages = ('/participant/dashboard', '/participant/my_events')
        one = {url: _questions(client, url) for url in pages}
        join(events[1:])
        assert {url: _questions(client, url) for url in pages} == one
        from routes_participant import member_registrations
        assert sorted(i for i, _ in member_registrations(me)) == sorted(teams)
    finally:
        for i in teams:
            db.collection('registrations').document(i).delete()
        db.collection('users').document(me).delete()


def test_reading_together_gives_the_same_records_as_one_by_one(real_app, busy):
    import services_batch
    _, db = real_app
    clients, event_id, _ = busy
    events = [d.id for d in db.collection('events').stream()]
    together = services_batch.documents(db, 'events', events + ['no-such-event', '', None])
    assert together == {i: db.collection('events').document(i).get().to_dict() for i in events}

    by_event = services_batch.by_field(db, 'registrations', 'event_id', events + ['no-such-event'])
    for i in events:
        alone = {d.id: d.to_dict() for d in db.collection('registrations').where('event_id', '==', i).stream()}
        assert dict(by_event[i]) == alone
    assert by_event['no-such-event'] == [] and len(by_event[event_id]) == 31

    # An event kept under an old-style id is found by that id
    db.collection('events').document('old-style-batch').set({'title': 'Old id', 'date': '2030-01-01'})
    try:
        assert services_batch.documents(db, 'events', ['old-style-batch'])['old-style-batch']['title'] == 'Old id'
    finally:
        db.collection('events').document('old-style-batch').delete()


def test_a_remembered_question_is_asked_once_and_only_for_its_collection(real_app):
    import services_batch
    _, db = real_app
    asked = []

    class Spy:
        def collection(self, name):
            asked.append(name)
            return db.collection(name)
    seen = services_batch.remembering(Spy(), 'role_assignments')
    first = [d.id for d in seen.collection('role_assignments').where('user_id', '==', 'a@test.edu').stream()]
    assert [d.id for d in seen.collection('role_assignments').where('user_id', '==', 'a@test.edu').stream()] == first
    assert len(list(seen.collection('role_assignments').where('user_id', '==', 'a@test.edu')
                    .where('role', '==', 'ClubSPOC').stream())) == 0
    assert seen.collection('events').where('title', '==', 'nothing at all').count() == 0
    assert asked.count('events') == 1
