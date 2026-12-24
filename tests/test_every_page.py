"""
tests/test_every_page.py — UPG-795: every page of the portal at the public
website's own address. The website's worker (public-site/pages/_worker_every_page.js)
passes requests on, the server's front door believes only that worker
(deploy/aws/Caddyfile), and the portal helps the browser ask less
(services_website.py, static/js/direct.js, static/js/keep-fresh.js).

The worker runs in Node the way Cloudflare runs it, in front of this very portal.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import types
import uuid

import flask
import pytest

import services_website
import utils_links
from tests.test_home_page_refresh import _tournament
from tests.test_public_site import PORTAL, ROOT, _get, _host, _read, desk, site  # noqa: F401

VISITOR = '203.0.113.9'                    # who the stand-in for Cloudflare says is asking (website_host.mjs)
WORD = 'Every-page-1!'


# ── The folder that is published ────────────────────────────────────────────

@pytest.fixture
def made(tmp_path):
    out = str(tmp_path / 'public')
    return out, site.build(PORTAL, production=True, out=out, every_page=True)


def test_the_folder_has_the_worker_the_plain_page_and_the_spare_way(made):
    out, files = made
    assert [f for f, _, _ in files if not f.startswith('assets/')] == ['404.html', '_redirects', '_routes.json', '_worker.js', 'index.html']
    worker = _read(out, '_worker.js')
    assert f"const PORTAL = '{PORTAL}';" in worker and "const PREVIEW = 'no'" in worker
    away = json.loads(re.search(r'const AWAY = (".*");', worker).group(1))
    assert 'data-portal-away' not in away and re.search(r'<p class="away" role="status">The event portal isn.t answering', away)
    assert json.loads(_read(out, '_routes.json'))['exclude'] == ['/assets/*']       # files cost none of the daily requests


def test_when_the_daily_limit_is_used_up_people_land_on_the_same_page_at_the_server(made):
    """Cloudflare then serves the folder without the worker, and _redirects speaks."""
    lines = _read(made[0], '_redirects').splitlines()
    assert lines == ['/assets/* /assets/:splat 200', f'/* {PORTAL}/:splat 302']
    with open(os.path.join(made[0], '_redirects'), 'a') as fh:
        fh.write('/login https://elsewhere.example.com 302\n')
    with pytest.raises(site.Refused, match='somewhere else'):
        site.check(made[0], PORTAL)


def test_the_command_makes_either_website(desk, capsys):                             # noqa: F811
    assert site.main(['--production', '--every-page', '--zip']) == 0
    assert 'Real site made in public/: 14 files' in capsys.readouterr().out
    assert 'X-Website-Host' in (desk / 'public' / '_worker.js').read_text()
    assert site.main(['--production', '--zip']) == 0                                 # and back to the one before
    assert not (desk / 'public' / '_redirects').exists()
    assert 'X-Website-Host' not in (desk / 'public' / '_worker.js').read_text()


# ── Through the website, with the portal behind it ──────────────────────────

def _start(script, *args):
    if not shutil.which('node'):
        pytest.skip("Node.js isn't installed")
    run = subprocess.Popen(['node', os.path.join(ROOT, 'tests', script), *args],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return run.stdout.readline().strip(), run


@pytest.fixture
def open_website(real_app, tmp_path):
    """open_website(believes=True) → the website, the front door and this portal, all on this computer."""
    from tests.headless import live_server
    from werkzeug.security import generate_password_hash
    flask_app, db = real_app
    mail = f'website-{uuid.uuid4().hex[:8]}@test.edu'
    db.collection('users').document(mail).set({
        'email': mail, 'name': 'Asha Rao', 'role': 'Student', 'status': 'active', 'email_verified': True,
        'password': generate_password_hash(WORD, method='pbkdf2:sha256:1000')})
    today = datetime.date.today().isoformat()
    title = f'Front Door Cup {uuid.uuid4().hex[:8]}'
    ref = db.collection('events').add({
        'title': title, 'category': 'Sports', 'status': 'registration_open', 'event_type': 'sports', 'date': today,
        'venue': 'Main ground', 'description': 'A cup.', 'participation_type': 'Team', 'tournament': _tournament(today)})[1]
    seen = []

    def note():
        r = flask.request
        seen.append(types.SimpleNamespace(method=r.method, path=r.full_path.rstrip('?'), host=r.host, ip=r.remote_addr,
                                          headers=dict(r.headers), body=hashlib.sha256(r.get_data()).hexdigest()))
    flask_app.before_request_funcs.setdefault(None, []).insert(0, note)
    portal = live_server(flask_app)
    portal.__enter__()
    runs = []

    def start(believes=True):
        gate, run = _start('website_gate.mjs', portal.url, 'on' if believes else 'off')
        runs.append(run)
        out = str(tmp_path / 'public')
        site.build(gate, out=out, every_page=True)
        address, run = _host(out)
        runs.append(run)
        return types.SimpleNamespace(url=address, gate=gate, gate_run=runs[0], portal=portal, title=title, id=ref.id,
                                     seen=seen, mail=mail, app=flask_app, db=db)
    yield start
    for run in runs:
        run.kill()
        run.wait()
    flask_app.before_request_funcs[None].remove(note)
    portal.__exit__()
    ref.delete()
    db.collection('users').document(mail).delete()


@pytest.fixture
def website(open_website):
    return open_website()


def test_every_page_is_the_portals_own_and_stays_at_this_address(website):
    for path in ('/', '/events', '/login', f'/event/{website.id}', f'/tournament/fixtures/{website.id}', '/verify', '/offline'):
        status, headers, page = _get(website.url + path, Accept='text/html')
        assert status == 200 and '<html' in page, path
        assert website.gate not in page and website.portal.url not in page, path
        assert 'X-Through-Website' not in headers and headers['X-Robots-Tag'] == 'noindex', path     # this one is a preview
        assert website.seen[-1].host == website.url.split('//')[1], path
    assert website.title in _get(website.url + '/events')[2]
    status, _, page = _get(website.url + '/nothing-here', Accept='text/html')
    assert status == 404 and 'SapthaEvent' in page                                    # the portal's own words
    status, headers, _ = _get(website.url + '/participant/dashboard')
    assert status == 302 and headers['Location'].startswith('/login')


def test_the_portal_hears_who_asked_and_nobody_can_pretend(website):
    _get(website.url + '/events', **{'X-Forwarded-For': '10.1.2.3', 'X-Website-Host': 'evil.example', 'X-Website-Visitor': '10.1.2.3',
                                     'CF-Connecting-IP': '10.1.2.3', 'CF-Worker': 'evil.example', 'X-Forwarded-Host': 'evil.example',
                                     'Forwarded': 'for=10.1.2.3', 'X-Real-IP': '10.1.2.3'})
    asked = website.seen[-1]
    assert asked.ip == VISITOR and asked.host == website.url.split('//')[1]
    assert '10.1.2.3' not in str(asked.headers) and 'evil.example' not in str(asked.headers)


def test_the_first_page_leads_a_signed_in_person_to_their_own_and_files_need_no_sign_in(website):
    status, _, _ = _get(website.url + '/static/css/global.css', Cookie='session=mine')
    assert status == 200 and 'Cookie' not in website.seen[-1].headers
    _get(website.url + '/events', Cookie='session=mine')
    assert website.seen[-1].headers['Cookie'] == 'session=mine'


def test_a_file_comes_through_whole_both_ways(website):
    import urllib.request
    with open(os.path.join(ROOT, 'static', 'app-icon.png'), 'rb') as fh:
        picture = fh.read()
    with urllib.request.urlopen(website.url + '/static/app-icon.png', timeout=20) as got:
        assert got.headers['Content-Type'] == 'image/png' and got.read() == picture
    body = b'--cut\r\nContent-Disposition: form-data; name="poster"; filename="p.png"\r\nContent-Type: image/png\r\n\r\n' \
        + picture * 8 + b'\r\n--cut--\r\n'
    asked = urllib.request.Request(website.url + '/login', data=body, method='POST',
                                   headers={'Content-Type': 'multipart/form-data; boundary=cut'})
    urllib.request.urlopen(asked, timeout=20).read()
    posted = [s for s in website.seen if s.method == 'POST'][-1]
    assert posted.body == hashlib.sha256(body).hexdigest()


def test_when_the_server_does_not_know_this_website_people_get_the_same_page_there(open_website):
    website = open_website(believes=False)
    for path in ('/login', '/events?category=Sports', '//elsewhere.example/x'):
        status, headers, body = _get(website.url + path)
        assert status == 302 and body == '' and headers['Location'].startswith(website.gate + '/'), path
    assert _get(website.url + '/events?category=Sports')[1]['Location'] == website.gate + '/events?category=Sports'


def test_when_the_portal_is_away_people_get_the_plain_page_with_a_note(website):
    website.gate_run.kill()
    website.gate_run.wait()
    status, headers, page = _get(website.url + '/events', Accept='text/html')
    assert status == 503 and headers['Retry-After'] == '30' and headers['Cache-Control'] == 'no-store'
    assert re.search(r'<p class="away" role="status">The event portal isn.t answering just now', page) and 'Questions people ask' in page
    status, _, body = _get(website.url + '/live/state.json?events=a', Accept='application/json')
    assert status == 503 and body == ''                                               # a script sees a failure, not a page


def test_a_person_signs_in_moves_around_and_signs_out_in_a_browser(website, monkeypatch):
    """The real forms, with their protection against forged requests on, at phone width."""
    from tests.headless import chromium
    monkeypatch.setitem(website.app.config, 'WTF_CSRF_ENABLED', True)
    p, browser = chromium()
    try:
        page = browser.new_context(viewport={'width': 390, 'height': 800}).new_page()
        wrong = []
        page.on('pageerror', lambda e: wrong.append(str(e)))
        page.route('**/*', lambda r: r.continue_() if '://127.0.0.1' in r.request.url else r.abort())
        page.goto(website.url + '/login', wait_until='load')
        page.select_option('select[name="role"]', 'Student')
        page.fill('input[name="email"]', website.mail)
        page.fill('input[name="password"]', WORD)
        page.locator('form:has(input[name="password"]) button[type="submit"]').first.click()
        page.wait_for_url(website.url + '/participant/**', timeout=15000)
        page.goto(website.url + '/', wait_until='load')                               # the first page is theirs now
        assert page.url.startswith(website.url + '/participant/')
        page.goto(website.url + '/events', wait_until='load')
        assert page.url == website.url + '/events' and website.title in page.content()
        assert page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
        page.goto(website.url + '/logout', wait_until='load')
        page.goto(website.url + '/participant/dashboard', wait_until='load')
        assert '/login' in page.url and page.url.startswith(website.url)
        assert not [w for w in wrong if 'bootstrap' not in w], wrong
    finally:
        browser.close()
        p.stop()


# ── The portal's part: fewer requests ───────────────────────────────────────

@pytest.fixture
def behind(website, monkeypatch):
    """As `sudo saptha website` sets it: the server's own address is known."""
    import app as app_module
    monkeypatch.setenv('DIRECT_ADDRESS', website.gate)
    allowed = app_module._csp['connect-src']            # the very list the header is made from
    allowed.append(website.gate)
    yield website
    allowed.remove(website.gate)


def test_without_the_setting_nothing_changes(website, monkeypatch):
    monkeypatch.delenv('DIRECT_ADDRESS', raising=False)
    client = website.app.test_client()
    page = client.get(f'/tournament/fixtures/{website.id}')
    text = page.get_data(as_text=True)
    assert '<meta http-equiv="refresh" content="20">' in text and '?v=' not in text and 'direct-address' not in text
    assert 'direct.js' not in text and 'keep-fresh.js' not in text and 'Access-Control-Allow-Origin' not in page.headers
    assert 'immutable' not in client.get('/static/css/global.css').headers['Cache-Control']


def test_the_setting_opens_only_the_servers_address_for_scripts():
    """app.py reads it when it starts, so a second portal is started with it."""
    code = ("import app; r = app.app.test_client().get('/offline'); "
            "print([p for p in r.headers['Content-Security-Policy'].split('; ') if p.startswith('connect-src')][0])")
    env = {**os.environ, 'DIRECT_ADDRESS': 'https://13-200-211-139.sslip.io/'}
    out = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert out.stdout.strip().splitlines()[-1] == \
        "connect-src 'self' https://api.razorpay.com https://lumberjack.razorpay.com https://13-200-211-139.sslip.io", out.stderr[-800:]


@pytest.mark.parametrize('value', ['', 'off', 'javascript:alert(1)', '13-200-211-139.sslip.io', '"><script>'])
def test_a_setting_that_is_no_address_counts_as_none(monkeypatch, value):
    monkeypatch.setenv('DIRECT_ADDRESS', value)
    assert services_website.direct_address() == ''


def test_everybodys_pages_can_be_read_from_the_server_and_nothing_else(behind):
    client = behind.app.test_client()
    assert services_website.OPEN_ENDPOINTS <= set(behind.app.view_functions)
    for path in (f'/tournament/fixtures/{behind.id}', f'/tournament/screen/{behind.id}/body', f'/live/state.json?events={behind.id}',
                 f'/tournament/live/{behind.id}/m1/state', f'/participant/leaderboard/{behind.id}', '/?part=live'):
        answer = client.get(path)
        assert answer.headers.get('Access-Control-Allow-Origin') == '*', path
        assert 'Access-Control-Allow-Credentials' not in answer.headers, path           # so never with someone's sign-in
    with client.session_transaction() as s:
        s.update(user_id=behind.mail, role='Student', name='Asha Rao')
    for path in ('/', '/events', '/login', '/participant/dashboard', f'/live/ops.json?events={behind.id}', '/participant/profile',
                 '/static/js/global.js'):
        assert 'Access-Control-Allow-Origin' not in client.get(path).headers, path


def test_the_live_strip_is_asked_for_without_starting_a_session(behind):
    answer = behind.app.test_client().get('/?part=live')
    assert answer.status_code == 200 and 'id="live-now"' in answer.get_data(as_text=True)
    assert 'Set-Cookie' not in answer.headers


def test_a_file_is_kept_until_it_changes(behind):
    client = behind.app.test_client()
    text = client.get('/events').get_data(as_text=True)
    own = re.findall(r'(?:href|src)="(/static/[^"]+\.(?:css|js|png|jpg|webp|ico|svg)[^"]*)"', text)
    assert len(own) > 8
    for link in own:
        name, _, found = link[len('/static/'):].partition('?v=')
        with open(os.path.join(ROOT, 'static', name), 'rb') as fh:
            assert found == hashlib.sha256(fh.read()).hexdigest()[:12], link
        assert client.get(link).headers['Cache-Control'] == 'public, max-age=31536000, immutable', link
    # A wrong mark (a page from before an update) must never be kept for a year
    assert 'immutable' not in client.get('/static/css/global.css?v=0123456789ab').headers['Cache-Control']
    assert 'no-cache' in client.get('/static/js/global.js').headers['Cache-Control']
    assert client.get('/static/fonts/Inter-latin-wght-normal.woff2').headers['Cache-Control'] == 'public, max-age=604800'
    assert 'max-age' not in client.get('/static/js/gone.js?v=0123456789ab').headers.get('Cache-Control', '')


def test_marks_go_only_on_the_portals_own_files():
    css = services_website.mark('css/global.css')
    assert len(css) == 12 and services_website.mark('uploads/a.png') == services_website.mark('../app.py') == ''
    same = ('<a href="/static/uploads/poster.png">', '<img src="https://cdn.example/static/css/global.css">', '<p>/static/css/global.css</p>',
            '<a data-href="/static/css/global.css">', '<link href="/static/css/global.css?v=1">', "x = '/static/css/global.css'",
            '<a href="/events?next=/static/css/global.css">')
    for text in same:
        assert services_website.with_marks(text) == text
    assert services_website.with_marks('<link href="/static/css/global.css">') == f'<link href="/static/css/global.css?v={css}">'
    pair = services_website.with_marks('<img srcset="/static/img/campus-800.webp 800w, /static/img/campus.webp 1600w">')
    assert pair.count('?v=') == 2 and '.webp?v=' in pair and ' 800w, /static' in pair


def test_links_lead_to_the_website_even_when_made_at_the_servers_address(real_app, monkeypatch):
    flask_app, _ = real_app
    monkeypatch.setitem(flask_app.config, 'FLASK_ENV', 'production')
    website, direct = 'https://saptha-events.pages.dev', 'https://13-200-211-139.sslip.io'
    with flask_app.test_request_context('/', base_url=direct):
        assert utils_links.request_origin(website) is None                            # an address nobody set
        monkeypatch.setenv('DIRECT_ADDRESS', direct)
        assert utils_links.request_origin(website) is None                            # known, but links use the website
        assert utils_links.is_trusted_host('13-200-211-139.sslip.io', website, True)  # going back or signing out works there
    with flask_app.test_request_context('/', base_url=website):
        assert utils_links.request_origin(website) == website
    assert not utils_links.is_trusted_host('check.saptha-events.pages.dev', website, True)


def _watch(website, path, blocked=False):
    """A phone looking at `path` through the website: (page, asked, close)."""
    from tests.headless import chromium
    p, browser = chromium()
    context = browser.new_context(viewport={'width': 390, 'height': 800})
    page = context.new_page()
    asked = []

    def handle(route):
        url = route.request.url
        if '://127.0.0.1' not in url or (blocked and url.startswith(website.gate)):
            return route.abort()
        asked.append(types.SimpleNamespace(url=url, headers=route.request.headers))
        return route.continue_()
    page.route('**/*', handle)
    page.clock.install()

    def close():
        browser.close()
        p.stop()
    try:
        page.goto(website.url + path, wait_until='load')
    except Exception:
        close()
        raise
    return page, asked, close


def _until(page, true_in_page, tries=40):
    """page.wait_for_function() needs eval, which the portal's own rules forbid."""
    for _ in range(tries):
        if page.evaluate(true_in_page):
            return
        page.wait_for_timeout(200)
    raise AssertionError(f'never true: {true_in_page}')


@pytest.mark.parametrize('blocked', [False, True])
def test_a_page_with_a_live_match_changes_without_loading_again(behind, blocked):
    """Asked at the server's own address; at the website's when that can't be reached."""
    page, asked, close = _watch(behind, f'/tournament/fixtures/{behind.id}', blocked)
    try:
        page.evaluate("window.stillHere = true; document.cookie = 'mine=1'")
        assert not page.locator('meta[http-equiv="refresh"]').count()
        doc = behind.db.collection('events').document(behind.id)
        t = doc.get().to_dict()['tournament']
        t['matches'][0]['sets'] = [{'home': 25, 'away': 21}, {'home': 24, 'away': 23}]
        doc.update({'tournament': t})
        before = len(asked)
        page.clock.run_for(21000)
        _until(page, "/24\\D{1,40}23/.test(document.getElementById('main-content').textContent)")
        page.wait_for_timeout(300)
        assert page.evaluate('window.stillHere') is True                              # the page never loaded again
        later = asked[before:]
        assert [a.url for a in later if '/tournament/fixtures/' in a.url] == \
            [(behind.url if blocked else behind.gate) + f'/tournament/fixtures/{behind.id}']
        if not blocked:
            assert 'cookie' not in later[0].headers and not [a for a in later if a.url.startswith(behind.url)]
        # When the match is over it stops asking
        t['matches'][0]['status'] = 'played'
        doc.update({'tournament': t})
        page.clock.run_for(21000)
        page.wait_for_timeout(500)
        count = len(asked)
        page.clock.run_for(65000)
        page.wait_for_timeout(300)
        assert len(asked) == count
    finally:
        close()


def test_a_page_leaves_alone_what_someone_is_typing(behind):
    page, asked, close = _watch(behind, f'/tournament/fixtures/{behind.id}')
    try:
        page.fill('#player-q-c', 'Ash')
        before = len(asked)
        page.clock.run_for(45000)
        page.wait_for_timeout(200)
        assert len(asked) == before and page.input_value('#player-q-c') == 'Ash'
    finally:
        close()


def test_live_scores_and_the_big_screen_ask_the_server_itself(behind):
    page, asked, close = _watch(behind, f'/tournament/screen/{behind.id}')
    try:
        before = len(asked)
        for _ in range(3):
            page.clock.run_for(2100)
            page.wait_for_timeout(250)
        polls = [a.url for a in asked[before:] if a.url.endswith('/body')]
        assert len(polls) >= 2 and all(url.startswith(behind.gate) for url in polls)
        assert page.locator('[data-screen-offline]').is_hidden()
    finally:
        close()
    for name in ('live_match.js', 'live-refresh.js', 'pages/home.js', 'tournament_screen.js'):
        with open(os.path.join(ROOT, 'static', 'js', name), encoding='utf-8') as fh:
            assert 'window.SEDirect ? window.SEDirect.fetch' in fh.read(), name


def test_the_second_page_costs_one_request_not_twenty(behind):
    from tests.headless import chromium
    p, browser = chromium()
    try:
        context = browser.new_context(viewport={'width': 390, 'height': 800})
        page = context.new_page()
        rules = context.new_cdp_session(page)       # page.route() would switch off the very cache looked at here
        rules.send('Network.enable')
        rules.send('Network.setBlockedURLs', {'urls': ['https://*']})
        page.goto(behind.url + '/events', wait_until='load')
        _until(page, 'navigator.serviceWorker.controller !== null')
        page.wait_for_timeout(1500)                                                   # the service worker settles
        behind.seen.clear()
        page.goto(behind.url + f'/event/{behind.id}', wait_until='load')
        page.wait_for_timeout(500)
        page.goto(behind.url + '/events', wait_until='load')
        page.wait_for_timeout(1500)
        def seen():                                  # but for the browser's own look for a new version
            return [s.path for s in behind.seen if s.path != '/sw.js']
        through = seen()
        # Each page once; files only when the first page hadn't got them, and never again after that
        assert [s for s in through if not s.startswith('/static/')] == [f'/event/{behind.id}', '/events'], through
        files = [s.split('?')[0] for s in through if s.startswith('/static/')]
        assert len(files) == len(set(files)) <= 6 and not {'/static/css/global.css', '/static/js/global.js'} & set(files), files
        behind.seen.clear()
        page.goto(behind.url + f'/event/{behind.id}', wait_until='load')
        page.wait_for_timeout(1000)
        assert seen() == [f'/event/{behind.id}']
    finally:
        browser.close()
        p.stop()


# ── The server's front door ─────────────────────────────────────────────────

def test_the_front_door_believes_only_cloudflare_carrying_our_websites_name():
    import ipaddress
    with open(os.path.join(ROOT, 'deploy', 'aws', 'Caddyfile'), encoding='utf-8') as fh:
        text = fh.read()
    rule = text[text.index('@website {'):text.index('handle @website')]
    ranges = [ipaddress.ip_network(r) for line in re.findall(r'remote_ip (.+)', rule) for r in line.split()]
    assert len(ranges) == 22 and ipaddress.ip_network('172.64.0.0/13') in ranges and ipaddress.ip_network('2606:4700::/32') in ranges
    assert not any(r.is_private or r.prefixlen < 12 and r.version == 4 for r in ranges)
    assert 'header CF-Worker {$WEBSITE_DOMAIN:off.invalid}\n' in rule                 # Cloudflare writes it, a visitor can't
    assert 'header X-Website-Host {$WEBSITE_DOMAIN:off.invalid}\n' in rule
    door = text[text.index('handle @website'):]
    assert door.index('handle @website') < door.index('handle {')
    for line in ('header_up Host {http.request.header.X-Website-Host}', 'header_up X-Forwarded-For {http.request.header.X-Website-Visitor}',
                 'header_down X-Through-Website yes'):
        assert line in door
    with open(os.path.join(ROOT, 'deploy', 'aws', 'docker-compose.yml'), encoding='utf-8') as fh:
        assert 'WEBSITE_DOMAIN: ${WEBSITE_DOMAIN:-off.invalid}' in fh.read()          # nobody is believed until it is set
