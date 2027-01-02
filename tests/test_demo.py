"""UPG-844: `python demo.py` runs the whole portal on one computer, with sample
events, and never touches anything real."""
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import time
import types

import pytest

import demo

ROOT = pathlib.Path(__file__).resolve().parent.parent
MADE = {'today': '2031-05-04', 'events': [{'id': 'ev1', 'date': '2031-05-04', 'title': 'Open <Mic>', 'venue': 'Hall 2',
                                           'owner': 'Prof. Iyer', 'staff': ['coord2@x.test']}],
        'accounts': [{'role': role, 'name': f'{role} {n}', 'email': f'{role.lower()}{n}@x.test', 'password': 'demo-1234'}
                     for role, *_ in demo.ROLES for n in (1, 2)]
        + [{'role': 'EventCoordinator', 'name': 'Lakshmi', 'email': 'coord2@x.test', 'password': 'demo-1234'}]}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    place = tmp_path / 'demo'
    place.mkdir()
    (place / 'accounts.json').write_text(json.dumps(MADE), encoding='utf-8')
    monkeypatch.setattr(demo, 'FOLDER', str(place))
    return place


def test_nothing_of_the_real_portal_reaches_it(monkeypatch, tmp_path):
    for name in ('DATABASE_URL', 'MAIL_PASSWORD', 'RAZORPAY_KEY_SECRET', 'FIREBASE_CREDENTIALS', 'SENTRY_DSN', 'REDIS_URL'):
        monkeypatch.setenv(name, 'postgresql://real.example/live')
    env = demo.settings(str(tmp_path), 5001)
    assert not [k for k, v in env.items() if 'real.example' in v]
    assert env['DATABASE_URL'] == f'sqlite:///{tmp_path}/demo.db' and env['FLASK_ENV'] == 'development'


def test_it_never_reads_the_env_file(monkeypatch):
    from seeds import showcase

    def main():
        with pytest.raises(ImportError):
            import dotenv  # noqa: F401
        return 'made'
    monkeypatch.setattr(showcase, 'main', main)
    monkeypatch.setitem(sys.modules, 'dotenv', sys.modules.get('dotenv'))
    monkeypatch.setattr(sys, 'argv', ['demo.py'])
    assert demo.main(['--make', 'x.json']) == 'made'


def test_the_start_page_has_a_sign_in_for_every_role(folder):
    page = pathlib.Path(demo.start_page(str(folder), 5009)[0]).read_text(encoding='utf-8')
    for role, name, label, _ in demo.ROLES:
        assert f'http://{name}.localhost:5009/login' in page and f'Sign in as {label}' in page
    assert 'coord2@x.test' in page and 'eventcoordinator1@x.test' not in page      # today's event's own coordinator
    assert 'Open &lt;Mic&gt;' in page and 'are not from today' not in page


def test_the_start_page_says_what_to_show_in_order(folder):
    page = pathlib.Path(demo.start_page(str(folder), 5009)[0]).read_text(encoding='utf-8')
    steps = re.findall(r'<li><a target="_blank" href="http://(\w+)\.localhost:5009(/[^"]*)">', page)
    assert [name for name, _ in steps] == ['student', 'student', 'coordinator', 'judge', 'spoc', 'student', 'admin']
    today = next(e for e in MADE['events'] if e['date'] == MADE['today'])
    assert ('coordinator', f"/coordinator/scan/{today['id']}") in steps and '{id}' not in page


def test_it_says_when_the_sample_events_are_old(folder):
    (folder / 'accounts.json').write_text(json.dumps(dict(MADE, today='2031-05-06')), encoding='utf-8')
    page = pathlib.Path(demo.start_page(str(folder), 5009)[0]).read_text(encoding='utf-8')
    assert 'are not from today' in page and '--fresh' in page


def test_the_old_data_stays_when_new_data_cannot_be_made(folder, monkeypatch):
    monkeypatch.setattr(demo.subprocess, 'run', lambda *a, **k: types.SimpleNamespace(returncode=1))
    with pytest.raises(SystemExit) as stop:
        demo.make(str(folder), 5009)
    assert 'could not be made' in str(stop.value) and json.loads((folder / 'accounts.json').read_text())['today'] == MADE['today']


def test_a_port_in_use_is_said_in_words(folder, monkeypatch):
    monkeypatch.setitem(sys.modules, 'dotenv', sys.modules.get('dotenv'))
    with socket.socket() as taken:
        taken.bind(('127.0.0.1', 0))
        taken.listen()
        with pytest.raises(SystemExit) as stop:
            demo.main(['--port', str(taken.getsockname()[1])])
    assert 'already uses port' in str(stop.value)


# Today's event, one to come and one that is over: enough for every role, in a few seconds
FEW = """
import sys; sys.modules['dotenv'] = None; sys.argv = ['seed.py', '--summary', sys.argv[1]]
from seeds import showcase
showcase.UPCOMING = showcase.UPCOMING[:1] + showcase.UPCOMING[4:5]; showcase.PAST = showcase.PAST[-2:-1]
showcase.main()
"""
SERVE = "import sys, demo; demo.FOLDER = sys.argv[1]; demo.main(['--port', sys.argv[2], '--no-browser'])"


@pytest.fixture(scope='module')
def running(tmp_path_factory):
    place = tmp_path_factory.mktemp('demo')
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    done = subprocess.run([sys.executable, '-c', FEW, str(place / 'accounts.json')], cwd=ROOT, capture_output=True, text=True,
                          env=demo.settings(str(place), port, 'demo-1234'), timeout=240)
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-1500:]
    assert ' ! ' not in done.stdout                               # everybody registered and was checked in
    with open(place / 'server.log', 'w') as log:
        server = subprocess.Popen([sys.executable, '-c', SERVE, str(place), str(port)], cwd=ROOT, stdout=log, stderr=log,
                                  env=dict(os.environ, DATABASE_URL='postgresql://real.example/live'))
        try:
            for _ in range(240):
                if not demo.free(port):
                    break
                time.sleep(0.25)
            yield types.SimpleNamespace(folder=place, port=port, made=json.loads((place / 'accounts.json').read_text()),
                                        log=place / 'server.log')
        finally:
            server.terminate()
            server.wait(10)


def test_only_this_computer_can_open_it(running):
    assert f'Running on http://127.0.0.1:{running.port}' in running.log.read_text()
    assert '0.0.0.0' not in running.log.read_text()


def test_the_volunteer_signs_in_to_something_to_do(running):
    """UPG-860: that account had no event and no shift, so its first page was empty. Before the
    presentation below, which ends the event."""
    import http.cookiejar
    import urllib.parse
    import urllib.request
    event = next(e for e in running.made['events'] if e['date'] == running.made['today'])
    who = next(a for a in running.made['accounts'] if a['role'] == 'Volunteer')
    web = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                      urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def page(path, **form):
        data = urllib.parse.urlencode(form).encode() if form else None
        return web.open(f'http://127.0.0.1:{running.port}{path}', data, timeout=30).read().decode()
    token = re.search(r'name="csrf_token" value="([^"]+)"', page('/login')).group(1)
    page('/login', csrf_token=token, role='Volunteer', email=who['email'], password=who['password'])
    scanner = page('/coordinator/scanner')
    assert event['title'] in scanner and 'You have no event to scan for yet' not in scanner
    mine = page('/volunteer').split('id="my-shifts"')[1].split('Open shifts')[0]
    assert 'Registration desk' in mine and event['title'] in mine and 'today' in mine.lower()


def test_every_role_signs_in_side_by_side_and_the_event_day_works(running):
    """The presentation itself: six roles in one browser, a student registers,
    the coordinator's camera reads the ticket, and the judge has people to mark."""
    from tests.headless import chromium
    event = next(e for e in running.made['events'] if e['date'] == running.made['today'])
    p, browser = chromium()
    try:
        context = browser.new_context(viewport={'width': 1366, 'height': 768})
        outside = []
        context.route(lambda url: not re.match(rf'http://(\w+\.)?localhost:{running.port}/|data:|blob:|file:', url),
                      lambda route: (outside.append(route.request.url), route.abort()))
        start = context.new_page()
        start.goto(f'file://{running.folder}/start.html')
        pages = {}
        for card in start.query_selector_all('section'):
            email, password = [c.inner_text() for c in card.query_selector_all('dd code')]
            role = next(a['role'] for a in running.made['accounts'] if a['email'] == email)
            page = pages[role] = context.new_page()
            page.goto(card.query_selector('a.go').get_attribute('href'))
            page.select_option('#roleSelect', role)
            page.fill('#emailInput', email)
            page.fill('#passwordInput', password)
            page.click('button[type=submit]')
            page.wait_for_url(lambda url: '/login' not in url)
        assert len(pages) == 6
        for page in pages.values():                               # one sign-in does not end another
            page.reload()
            assert '/login' not in page.url
        step = context.new_page()
        for link in [a.get_attribute('href') for a in start.query_selector_all('.story a')]:
            assert step.goto(link).status == 200 and '/login' not in step.url, link

        student = pages['Student']
        student.goto(f"{student.url.split('/', 3)[0]}//student.localhost:{running.port}/forms/register/{event['id']}")
        student.fill('[name=phone]', '9876543210')
        student.fill('[name=performance_title]', 'The river')
        student.select_option('[name=art_subgenre]', index=1)
        student.check('[name=privacy_consent]')
        student.locator('form [type=submit]').last.click()
        student.wait_for_url('**/registration/confirmed**')
        student.goto(f'http://student.localhost:{running.port}/participant/dashboard')
        student.locator('a[href^="/ticket/"]').first.click()
        code = student.locator('img[src^="data:image/png"]').first.get_attribute('src')

        door = pages['EventCoordinator']
        door.add_init_script("""navigator.mediaDevices.getUserMedia = async () => {
          const code = new Image(); code.src = %s; await code.decode();
          const view = Object.assign(document.createElement('canvas'), {width: 640, height: 480}), pen = view.getContext('2d');
          setInterval(() => { pen.fillStyle = '#fff'; pen.fillRect(0, 0, 640, 480); pen.drawImage(code, 160, 80, 320, 320); }, 60);
          return view.captureStream(15); };""" % json.dumps(code))
        door.goto(f"http://coordinator.localhost:{running.port}/coordinator/scan/{event['id']}")
        door.wait_for_selector('#attendance-view:not(.d-none)', timeout=20000)
        assert 'Checked in' in door.inner_text('#attendance-view')

        judge = pages['Judge']
        judge.goto(f"http://judge.localhost:{running.port}/judge/event/{event['id']}")
        name = next(a['name'] for a in running.made['accounts'] if a['role'] == 'Student')
        assert name in judge.inner_text('main') and judge.locator('button:has-text("Score")').count() >= 3
        judge.locator(f'.team-card:has-text("{name}") .btn-score-sm').click()
        for box in judge.locator('#scoreModalBody .score-input').all():
            box.fill(box.get_attribute('max'))
        with judge.expect_response('**/judge/score_inline/**') as saved:
            judge.click('#submitScoreBtn')
        assert saved.value.ok

        spoc = pages['ClubSPOC']                                  # the winner has a certificate a minute later
        spoc.on('dialog', lambda question: question.accept())
        spoc.goto(f"http://spoc.localhost:{running.port}/spoc/dashboard?event={event['id']}#event-{event['id']}")
        spoc.locator('a:has-text("Publish the results") >> visible=true').click()
        spoc.get_by_role('button', name='Publish results').click()
        spoc.locator('[data-next-certificates] a').click()
        spoc.locator('[data-points-due] button >> visible=true').click()
        spoc.locator('button:has-text("End the event and send") >> visible=true').click()
        spoc.wait_for_url(f"**/spoc/dashboard?event={event['id']}*")
        for _ in range(40):
            student.goto(f'http://student.localhost:{running.port}/certificates/mine')
            if event['title'] in student.inner_text('main'):
                break
            time.sleep(0.5)
        assert event['title'] in student.inner_text('main') and 'Download PDF' in student.inner_text('main')
        student.goto(f"http://student.localhost:{running.port}/results/{event['id']}")
        assert name in student.inner_text('main tbody tr')
        admin = pages['SuperAdmin']                               # past events count their people too
        admin.goto(f'http://admin.localhost:{running.port}/admin/events?status=completed')
        counts = admin.eval_on_selector_all('td[data-label=Registrations]', 'cells => cells.map(c => parseInt(c.textContent))')
        assert len(counts) >= 2 and min(counts) > 0, counts
        assert not outside, outside
    finally:
        browser.close()
        p.stop()
