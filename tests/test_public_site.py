"""
tests/test_public_site.py — UPG-765, UPG-769, UPG-772: the public website in front of the portal
(public-site/), a folder of plain pages that sends people to it.
"""
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import types
import urllib.error
import urllib.request
import uuid
import zipfile

import flask
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTAL = 'https://events.college.edu.in'

spec = importlib.util.spec_from_file_location('public_site_build', os.path.join(ROOT, 'public-site', 'build.py'))
site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site)


@pytest.fixture
def made(tmp_path):
    out = str(tmp_path / 'public')
    files = site.build(PORTAL, production=True, out=out)
    return out, files


def _read(out, name):
    with open(os.path.join(out, name), encoding='utf-8') as fh:
        return fh.read()


def _links(text):
    reader = site._Links()
    reader.feed(text)
    return reader


# ── What people see ─────────────────────────────────────────────────────────

def test_the_first_page_sends_people_to_the_portal(made):
    page = _read(made[0], 'index.html')
    assert f'<a class="go" href="{PORTAL}/events">View events and register</a>' in page
    assert page.count('class="go"') == 1                      # one main button
    assert f'href="{PORTAL}/login">Sign in</a>' in page
    for part in ('id="questions"', 'id="contact"', 'id="kinds"'):
        assert part in page


def test_its_contact_details_are_the_universitys_own(made):
    from university_info import UNIVERSITY
    page = _read(made[0], 'index.html')
    assert UNIVERSITY['address'] in page and UNIVERSITY['email'] in page
    for shown, link in UNIVERSITY['phones']:
        assert shown in page and link in page


def test_it_keeps_no_dates_fees_or_forms(made):
    """Those change: they stay in the portal, so this page never shows an old one."""
    for name in site.PAGES:
        page = _read(made[0], name)
        words = re.sub(r'<[^>]+>', ' ', page)
        assert not re.search(r'\b20\d\d\b|₹|\bRs\b', words)
        assert not _links(page).tags & {'script', 'form', 'input', 'button', 'iframe'}


def test_every_portal_link_opens_in_this_portal(made, client):
    links = {link for name in site.PAGES for link in _links(_read(made[0], name)).found if link.startswith(PORTAL)}
    assert len(links) >= 10
    for link in sorted(links):
        answer = client.get(link[len(PORTAL):])
        assert answer.status_code == 200, link


def test_the_pages_can_be_read_by_a_screen_reader(made):
    for name in site.PAGES:
        page = _read(made[0], name)
        assert '<html lang="en">' in page and 'width=device-width' in page
        assert page.count('<h1') == 1 and page.count('<main') == 1
        assert all(re.search(r'alt="[^"]+"', tag) for tag in re.findall(r'<img[^>]*>', page))
        assert all('aria-hidden="true"' in tag for tag in re.findall(r'<svg[^>]*>', page))
    assert re.search(r'<body>\s*<a class="skip" href="#main">', _read(made[0], 'index.html'))
    css = next(f for f, _, _ in made[1] if re.fullmatch(r'assets/site\.\w+\.css', f))
    assert ':focus-visible' in _read(made[0], css) and 'prefers-reduced-motion' in _read(made[0], css)


def test_the_missing_page_works_from_any_address(made):
    page = _read(made[0], '404.html')
    assert 'href="/"' in page and f'{PORTAL}/events' in page and 'noindex' in page
    assert all(link.startswith(('/', PORTAL)) for link in _links(page).found)


# ── What goes into the folder ───────────────────────────────────────────────

def test_only_the_expected_files_are_published(made):
    out, files = made
    assert [f for f, _, _ in files if not f.startswith('assets/')] == ['404.html', '_routes.json', '_worker.js', 'index.html']
    assert len(files) == len(site.ASSETS) + 3 + len(site.PAGES) + 2      # three style sheets, the worker and its routes
    assert sum(size for _, size, _ in files) < 600 * 1024
    on_disk = {os.path.relpath(os.path.join(at, n), out) for at, _, names in os.walk(out) for n in names}
    assert on_disk == {f for f, _, _ in files}


def test_two_builds_of_the_same_pages_are_the_same(made, tmp_path):
    assert site.build(PORTAL, production=True, out=str(tmp_path / 'again')) == made[1]


@pytest.mark.parametrize('name,text', [('.env', 'SECRET_KEY=x'), ('backup.sql', 'select 1'), ('assets/notes.txt', 'x'),
                                       ('login.html', '<p>'), ('assets/site.js', 'x')])
def test_any_other_file_stops_the_build(made, name, text):
    with open(os.path.join(made[0], name), 'w') as fh:
        fh.write(text)
    with pytest.raises(site.Refused, match="doesn't belong"):
        site.check(made[0], PORTAL)


def test_a_link_to_a_file_outside_stops_the_build(made):
    os.symlink(os.path.join(ROOT, 'README.md'), os.path.join(made[0], 'assets', 'logo.0123456789.png'))
    with pytest.raises(site.Refused, match='is a link'):
        site.check(made[0], PORTAL)


@pytest.mark.parametrize('extra,why', [
    ('<form action="/x"></form>', 'only for reading'), ('<script src="/a.js"></script>', 'only for reading'),
    ('<p onclick="x()">a</p>', 'only for reading'), ('<a href="https://elsewhere.example.com/pay">Pay</a>', 'links to'),
    ('<img src="/assets/gone.png" alt="x">', 'links to'), ('<a href="#nowhere">x</a>', 'links to'),
    (f'<a href="{PORTAL}.evil.example/login">Sign in</a>', 'links to'), ('[[portal]]', 'empty place')])
def test_a_page_with_a_form_a_script_or_a_strange_link_stops_the_build(made, extra, why):
    with open(os.path.join(made[0], 'index.html'), 'a', encoding='utf-8') as fh:
        fh.write(extra)
    with pytest.raises(site.Refused, match=why):
        site.check(made[0], PORTAL)


# ── The one setting ─────────────────────────────────────────────────────────

def test_the_portals_address_is_written_in_one_place():
    with open(os.path.join(ROOT, 'public-site', 'settings.json'), encoding='utf-8') as fh:
        settings = json.load(fh)
    assert list(settings) == ['portal_address']
    assert site.portal_address(settings['portal_address'], production=True)
    for name in os.listdir(os.path.join(ROOT, 'public-site', 'pages')):
        with open(os.path.join(ROOT, 'public-site', 'pages', name), encoding='utf-8') as fh:
            assert 'run.app' not in fh.read()


@pytest.mark.parametrize('address', [
    '', 'PORTAL_HOST', 'https://PORTAL_HOST', 'http://events.college.edu.in', 'https://localhost', 'https://localhost:5000',
    'https://127.0.0.1', 'https://[::1]', 'https://10.0.0.5', 'https://portal', 'https://staging.college.edu.in',
    'https://portal-staging.college.edu.in', 'https://events.example.edu', 'https://demo.college.edu.in',
    'https://your-portal.edu.in', 'https://v128---saptha-967.asia-south1.run.app', 'https://events.college.edu.in:8443',
    'https://events.college.edu.in/login', 'https://user:word@events.college.edu.in', 'javascript:alert(1)',
    'https://events.college.edu.in" onclick="x'])
def test_the_real_site_refuses_an_address_people_cannot_use(tmp_path, address):
    with pytest.raises(site.Refused):
        site.build(address, production=True, out=str(tmp_path / 'public'))
    assert not os.listdir(tmp_path)


def test_a_refused_build_keeps_the_last_good_folder(made):
    before = sorted(os.listdir(os.path.join(made[0], 'assets')))
    with pytest.raises(site.Refused):
        site.build('https://staging.college.edu.in', production=True, out=made[0])
    assert sorted(os.listdir(os.path.join(made[0], 'assets'))) == before


def test_a_preview_says_so_and_stays_out_of_search_engines(tmp_path, made):
    out = str(tmp_path / 'preview')
    site.build('http://localhost:5000', out=out)                  # a preview may point at a test portal
    page = _read(out, 'index.html')
    assert 'This is a preview of the page' in page and 'content="noindex"' in page
    real = _read(made[0], 'index.html')
    assert 'preview' not in real and 'noindex' not in real


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """The builder's own folder, somewhere else."""
    monkeypatch.setattr(site, 'HERE', str(tmp_path))
    monkeypatch.setattr(site, 'STATIC', os.path.join(ROOT, 'static'))
    os.symlink(os.path.join(ROOT, 'public-site', 'pages'), tmp_path / 'pages')
    (tmp_path / 'settings.json').write_text(json.dumps({'portal_address': PORTAL}))
    return tmp_path


def test_the_command_says_what_it_made_and_what_is_wrong(desk, capsys):
    tmp_path = desk
    assert site.main(['--production']) == 0
    assert re.search(r'Real site made in public/: 13 files, \d+ KB, checksum [0-9a-f]{16}', capsys.readouterr().out)
    (tmp_path / 'settings.json').write_text(json.dumps({'portal_address': 'https://staging.college.edu.in'}))
    assert site.main(['--production']) == 1
    assert "isn't the portal's real address" in capsys.readouterr().err


# ── One file to upload (UPG-769) ────────────────────────────────────────────

def test_the_one_file_to_upload_holds_exactly_the_checked_pages(desk, capsys):
    assert site.main(['--production', '--zip']) == 0
    assert 'Packed as website.zip' in capsys.readouterr().out
    with zipfile.ZipFile(desk / 'website.zip') as box:
        assert box.testzip() is None
        packed = {name: box.read(name) for name in box.namelist()}
    assert 'index.html' in packed and '404.html' in packed          # at the top, where Cloudflare looks for them
    on_disk = {}
    for at, _, names in os.walk(desk / 'public'):
        for name in names:
            path = os.path.join(at, name)
            with open(path, 'rb') as fh:
                on_disk[os.path.relpath(path, desk / 'public')] = fh.read()
    assert packed == on_disk and len(packed) == 13
    first = (desk / 'website.zip').read_bytes()
    assert site.main(['--production', '--zip']) == 0
    assert (desk / 'website.zip').read_bytes() == first             # the same pages, the same file


def test_a_preview_is_never_packed_under_the_real_sites_name(desk):
    assert site.main(['--zip']) == 0
    assert (desk / 'website-preview.zip').exists() and not (desk / 'website.zip').exists()
    with zipfile.ZipFile(desk / 'website-preview.zip') as box:
        assert b'This is a preview of the page' in box.read('index.html')


def test_nothing_is_packed_from_a_refused_build_or_a_broken_link(desk, monkeypatch, capsys):
    monkeypatch.setattr(site, 'broken_links', lambda folder, portal: [f'{portal}/events: 404'])
    assert site.main(['--production', '--links', '--zip']) == 1
    assert 'Not packed: a link is broken.' in capsys.readouterr().err
    (desk / 'settings.json').write_text(json.dumps({'portal_address': 'https://staging.college.edu.in'}))
    assert site.main(['--production', '--zip']) == 1
    assert not [name for name in os.listdir(desk) if '.zip' in name]


def test_the_file_to_upload_is_never_committed():
    with open(os.path.join(ROOT, 'public-site', '.gitignore'), encoding='utf-8') as fh:
        assert {'public/', '*.zip'} <= set(fh.read().split())


# ── The portal's own home page as the first page (UPG-772) ──────────────────

def _host(folder):
    """The folder on this computer the way Cloudflare runs it (tests/website_host.mjs): (address, process)."""
    if not shutil.which('node'):
        pytest.skip("Node.js isn't installed")
    run = subprocess.Popen(['node', os.path.join(ROOT, 'tests', 'website_host.mjs'), folder, '0'],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return run.stdout.readline().strip(), run


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get(address, method='GET', **headers):
    """(status, headers, text), without following a redirect."""
    try:
        got = urllib.request.build_opener(_Stay).open(urllib.request.Request(address, method=method, headers=headers), timeout=20)
    except urllib.error.HTTPError as exc:
        got = exc
    return got.status, got.headers, got.read().decode()


@pytest.fixture
def website(real_app, tmp_path):
    """The website, in front of this very portal running on this computer."""
    from tests.headless import live_server
    flask_app, db = real_app
    title = f'Front Door Cup {uuid.uuid4().hex[:8]}'
    day = (datetime.date.today() + datetime.timedelta(days=9)).isoformat()
    ref = db.collection('events').add({
        'title': title, 'category': 'Sports', 'status': 'registration_open', 'event_type': 'sports', 'date': day,
        'venue': 'Main ground', 'description': 'A cup.', 'participation_type': 'Individual'})[1]
    seen = []
    note = lambda: seen.append(dict(path=flask.request.full_path.rstrip('?'), headers=dict(flask.request.headers)))  # noqa: E731
    flask_app.before_request_funcs.setdefault(None, []).insert(0, note)
    portal = live_server(flask_app)
    portal.__enter__()
    out = str(tmp_path / 'public')
    site.build(portal.url, out=out)
    address, run = _host(out)
    here = types.SimpleNamespace(url=address, portal=portal, title=title, id=ref.id, seen=seen, out=out)
    yield here
    run.kill()
    run.wait()
    flask_app.before_request_funcs[None].remove(note)
    if portal.thread.is_alive():
        portal.__exit__()


def test_the_first_page_is_the_portals_home_with_todays_events(website):
    status, headers, page = _get(website.url + '/')
    assert status == 200 and website.title in page and 'id="categories"' in page
    portal = website.portal.url
    for path in ('/login', '/events', '/participant/dashboard', '/verify', '/sports'):
        assert f'href="{portal}{path}"' in page, path
    # Nothing on it leads to an address this website doesn't have
    own = set(re.findall(r'\s(?:href|src|action|data-href)="(/[^"]*)"', page))
    assert {link for link in own if not link.startswith('/assets/')} <= {'/'}
    for link in own - {'/'}:
        assert os.path.isfile(website.out + link), link
    assert not re.search(r"""url\(['"]?/(?!/)""", page)
    assert f'<link rel="canonical" href="{website.url}/">' in page and page.count('rel="canonical"') == 1
    assert 'content="noindex"' in page                        # a preview stays out of search engines


def test_the_first_page_takes_bootstrap_and_the_icons_from_where_they_were_published(website):
    """The portal's own copies (UPG-826) open only at its own address; here the same files, with the same checksums."""
    _, headers, page = _get(website.url + '/')
    assert '/static/vendor/' not in page
    for file in ('https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css',
                 'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js',
                 'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css'):
        tag = re.search(r'<[^>]*"' + re.escape(file) + r'[^>]*>', page)
        assert tag and 'integrity="sha384-' in tag.group(0) and 'crossorigin="anonymous"' in tag.group(0), file
        kind = 'script-src' if file.endswith('.js') else 'style-src'
        assert '/'.join(file.split('/')[:3]) in headers['Content-Security-Policy'].split(kind + ' ')[1].split(';')[0], file


def test_it_passes_on_no_cookie_code_or_visitor(website):
    _, headers, page = _get(website.url + '/', Cookie='session=mine', **{'User-Agent': 'Asha phone', 'X-Forwarded-For': '10.1.2.3'})
    assert 'Set-Cookie' not in headers and 'csrf-token' not in page and 'manifest' not in re.findall(r'<link[^>]*>', page).__str__()
    asked = website.seen[-1]
    assert asked['path'] == '/' and 'Cookie' not in asked['headers'] and 'X-Forwarded-For' not in asked['headers']
    assert 'Asha' not in str(asked['headers'])
    rules = headers['Content-Security-Policy']
    assert "default-src 'none'" in rules and "frame-ancestors 'none'" in rules and f'form-action {website.portal.url}' in rules
    script = rules.split('script-src ')[1].split(';')[0]
    assert 'unsafe' not in script and 'nonce' not in script
    assert not re.search(r'<script(?![^>]*(?:src=|application/ld\+json))', page)      # so the page needs neither


def test_many_visitors_ask_the_portal_once(website):
    for _ in range(5):
        assert _get(website.url + '/')[0] == 200
        assert _get(f'{website.url}/?event={website.id}')[0] == 200
    assert len([s for s in website.seen if s['path'].startswith('/')]) == 1


def test_an_event_opens_on_the_page_and_its_buttons_lead_to_the_portal(website):
    status, _, part = _get(f'{website.url}/event/{website.id}?fragment=1')
    assert status == 200 and website.title in part and '<html' not in part
    assert f'href="{website.portal.url}/forms/register/{website.id}' in part and not re.search(r'href="/(?!/)', part)
    status, headers, body = _get(f'{website.url}/live/state.json?events={website.id}')
    assert status == 200 and headers['Content-Type'].startswith('application/json') and website.id in json.loads(body)['events']
    assert _get(website.url + '/api/translations?locale=kn')[0] == 200


@pytest.mark.parametrize('path', [
    '/login', '/events?category=Sports', '/event/abc', '/verify', '/nothing-here', '//elsewhere.example/x', '/@elsewhere.example',
    '/event/abc?fragment=1&next=x', '/live/state.json?events=a;b', '/live/ops.json?events=a', '/api/translations?locale=../x'])
def test_every_other_address_leads_to_the_same_page_of_the_portal(website, path):
    status, headers, body = _get(website.url + path)
    assert status == 302 and body == '' and headers['Location'].startswith(website.portal.url + '/')
    if not path.startswith('//'):
        assert headers['Location'] == website.portal.url + path
    assert not website.seen                                   # and nothing was fetched for it


def test_nothing_can_be_sent_through_it(website):
    for method in ('POST', 'PUT', 'DELETE', 'PATCH'):
        assert _get(website.url + '/login', method=method)[0] == 405
    assert not website.seen


def test_people_get_the_plain_page_with_a_note_when_the_portal_is_away(website):
    website.portal.__exit__()
    website.portal.server.server_close()
    status, _, page = _get(website.url + '/')
    assert status == 200 and re.search(r'<p class="away" role="status">The event portal isn.t answering just now', page)
    assert 'Questions people ask' in page
    assert _get(f'{website.url}/event/{website.id}?fragment=1')[0] == 502       # the page then offers the event's own page


def test_the_note_is_hidden_on_the_plain_page_itself(made):
    assert '<p class="away" role="status" hidden data-portal-away>' in _read(made[0], 'index.html')
    assert '[hidden] { display: none !important; }' in _read(made[0], next(f for f, _, _ in made[1] if 'site.' in f))


def test_files_cost_no_requests_and_the_worker_uses_only_files_that_are_there(made):
    assert json.loads(_read(made[0], '_routes.json')) == {'version': 1, 'include': ['/*'], 'exclude': ['/assets/*']}
    worker = os.path.join(made[0], '_worker.js')
    with open(worker, encoding='utf-8') as fh:
        text = fh.read()
    assert f"const PORTAL = '{PORTAL}';" in text and "const PREVIEW = 'no'" in text
    with open(worker, 'w', encoding='utf-8') as fh:
        fh.write(re.sub(r'/assets/letters\.\w+', '/assets/letters.0000000000', text))
    with pytest.raises(site.Refused, match="isn't a file here"):
        site.check(made[0], PORTAL)


def test_in_a_browser_it_fits_uses_our_letters_and_a_tap_leads_to_the_event(website):
    from tests.headless import chromium
    p, browser = chromium()
    try:
        for width in (390, 1280):
            page = browser.new_context(viewport={'width': width, 'height': 800}).new_page()
            wrong = []
            page.on('pageerror', lambda e: wrong.append(str(e)))
            page.on('console', lambda m: wrong.append(m.text) if 'Content Security Policy' in m.text else None)

            def known(route):                                 # nothing leaves this computer
                return route.continue_() if '://127.0.0.1' in route.request.url else route.abort()
            page.route('**/*', known)
            page.goto(website.url + '/', wait_until='load')
            assert page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
            assert page.evaluate("document.fonts.load('16px Inter').then(f => f.length)") == 1
            assert not page.locator('#mn-install-btn').is_visible()          # the app is added from the portal itself
            wrong = [w for w in wrong if 'bootstrap' not in w]
            assert not wrong, wrong
            # The popup's library is outside this computer, so a tap takes the other way: the event's own page
            card = page.locator('.ev-col:visible').first
            event_id = card.get_attribute('data-id')
            card.locator('.ev-card-clickable').click(timeout=5000)
            page.wait_for_url(f'{website.portal.url}/event/{event_id}', timeout=5000)
    finally:
        browser.close()
        p.stop()
