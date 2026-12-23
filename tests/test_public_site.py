"""
tests/test_public_site.py — UPG-765, UPG-769: the public website in front of the portal
(public-site/), a folder of plain pages that sends people to it.
"""
import importlib.util
import json
import os
import re
import zipfile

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
    css = next(f for f, _, _ in made[1] if f.endswith('.css'))
    assert ':focus-visible' in _read(made[0], css) and 'prefers-reduced-motion' in _read(made[0], css)


def test_the_missing_page_works_from_any_address(made):
    page = _read(made[0], '404.html')
    assert 'href="/"' in page and f'{PORTAL}/events' in page and 'noindex' in page
    assert all(link.startswith(('/', PORTAL)) for link in _links(page).found)


# ── What goes into the folder ───────────────────────────────────────────────

def test_only_the_expected_files_are_published(made):
    out, files = made
    assert [f for f, _, _ in files if not f.startswith('assets/')] == ['404.html', 'index.html']
    assert len(files) == len(site.ASSETS) + 1 + len(site.PAGES)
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
    assert re.search(r'Real site made in public/: 9 files, \d+ KB, checksum [0-9a-f]{16}', capsys.readouterr().out)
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
    assert packed == on_disk and len(packed) == 9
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
