"""UPG-835 and UPG-845: the calendar, the charts, the map, the ticket scanner and
the confetti are the portal's own files, so they work when a library's website
is slow or blocked; and a ticket's code is read from further away."""
# ruff: noqa: F811 - the fixtures taken from another test file
import base64
import hashlib
import io
import pathlib
import re

import pytest

from tests.test_integration_flow import _unique, _user
from tests.test_newcomer_pages import browser, site  # noqa: F401 - fixtures
from tests.test_phone_journey import _login_in_browser

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIBRARY_SITES = re.compile(r'cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com|unpkg\.com')
PAGES = [*ROOT.glob('templates/**/*.html'), *ROOT.glob('*.py'),
         *(p for p in ROOT.glob('static/js/**/*.js')), ROOT / 'static' / 'sw.js']


def test_no_page_asks_a_library_site_for_anything(site):
    assert not [p.name for p in PAGES if LIBRARY_SITES.search(p.read_text(encoding='utf-8'))]
    rules = site.app.test_client().get('/login').headers['Content-Security-Policy']
    assert not LIBRARY_SITES.search(rules)


def test_every_library_file_is_there_and_is_the_one_published():
    seen = set()
    for page in ROOT.glob('templates/**/*.html'):
        for tag in re.findall(r'<(?:link|script)\b[^>]*/static/vendor/[^>]*>', page.read_text(encoding='utf-8')):
            file = re.search(r'(?:href|src)="/(static/vendor/[^"]+)"', tag).group(1)
            kind, want = re.search(r'integrity="(sha\d+)-([^"]+)"', tag).groups()
            assert base64.b64encode(hashlib.new(kind, (ROOT / file).read_bytes()).digest()).decode() == want, (page.name, file)
            seen.add(file.split('/')[2].split('@')[0])
    assert seen >= {'bootstrap', 'font-awesome', 'echarts', 'fullcalendar', 'html5-qrcode', 'leaflet', 'canvas-confetti'}


@pytest.mark.parametrize('path, role, there', [
    ('/calendar', None, "document.querySelectorAll('#calendar .fc-daygrid-day, #calendar .fc-list').length > 0"),
    ('/platform/wayfinder', None, "document.querySelectorAll('.leaflet-container .leaflet-control-zoom').length === 1"),
    ('/admin/dashboard', 'SuperAdmin', "document.querySelectorAll('[_echarts_instance_]').length > 0"),
])
def test_calendar_map_and_charts_start_with_every_other_site_blocked(site, browser, path, role, there):
    from tests.headless import live_server
    site.event()
    with live_server(site.app) as server:
        page = browser.new_context(viewport={'width': 1280, 'height': 800}).new_page()
        page.route(lambda url: not url.startswith(server.url), lambda route: route.abort())
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        if role:
            email = f"{_unique('boss')}@test.edu"
            _user(site.db, email, role)
            _login_in_browser(page, server.url, email, role)
        page.goto(server.url + path)
        page.wait_for_function(there, timeout=10000)
        assert not errors
        page.context.close()


# ── UPG-845: the ticket's code ───────────────────────────────────────────────

@pytest.fixture
def ticket(site):
    from routes_ticket import generate_ticket_token
    with site.app.app_context():
        token = generate_ticket_token('1f8a5507-0678-5397-bfca-9657cb491bac', 'f499757d-b2d1-4e3f-b6db-00ce1501c3f9', 'Meera Reddy')
    return f'https://saptha-events.pages.dev/ticket/verify/{token}'


# The camera is a drawn picture: the ticket's code, `size` pixels wide, held in front of a 720 × 1280 phone camera
CAMERA = """([src, size]) => new Promise(async done => {
  const code = new Image(); code.src = src; await code.decode();
  const view = Object.assign(document.createElement('canvas'), {width: 720, height: 1280}), pen = view.getContext('2d');
  const draw = () => { pen.fillStyle = '#999'; pen.fillRect(0, 0, 720, 1280); pen.filter = 'blur(0.6px)';
                       pen.drawImage(code, (720 - size) / 2, (1280 - size) / 2, size, size); pen.filter = 'none'; };
  draw(); const drawing = setInterval(draw, 60);
  navigator.mediaDevices.getUserMedia = async () => view.captureStream(15);
  document.body.innerHTML = '<div id="r" style="width:366px"></div>';
  const end = text => { clearInterval(drawing); done(text); };
  setTimeout(() => end(null), 5000);
  new Html5Qrcode('r').start({facingMode: 'environment'}, {fps: 10, FRAME}, end, () => {});
})"""


def _frame(template):
    return re.search(r'qrbox: function.*?return \{.*?\}; \}', (ROOT / 'templates' / template).read_text(encoding='utf-8')).group(0)


def test_every_scanner_uses_most_of_the_picture():
    frames = {_frame(t) for t in ('coordinator/scan.html', 'coordinator/scan_hud.html', 'spoc/scan.html')}
    assert len(frames) == 1 and '0.85' in frames.pop()


def test_a_phone_reads_a_ticket_from_near_and_far(ticket, browser):
    from utils_qr import generate_qr_base64
    page = browser.new_page(viewport={'width': 390, 'height': 800})
    page.route('**/*', lambda route: route.fulfill(body='<!doctype html><body>', content_type='text/html'))
    page.goto('http://localhost/')
    page.add_script_tag(path=str(ROOT / 'static/vendor/html5-qrcode@2.3.8/html5-qrcode.min.js'))
    code = 'data:image/png;base64,' + generate_qr_base64(ticket)
    camera = CAMERA.replace('FRAME', _frame('coordinator/scan.html'))
    read = {size: page.evaluate(camera, [code, size]) for size in (560, 480, 420, 360, 300, 260)}
    page.close()
    assert read == {size: ticket for size in read}


def test_a_ticket_has_fewer_squares_and_still_a_spare_part(ticket):
    """Level M: a code that is up to 15% covered or scratched is still read."""
    from PIL import Image

    import utils_qr
    code = Image.open(io.BytesIO(base64.b64decode(utils_qr.generate_qr_base64(ticket))))
    assert code.size[0] == 8 * (57 + 4)              # it was 73 squares, and the edge
    assert 'ERROR_CORRECT_M' in (ROOT / 'utils_qr.py').read_text(encoding='utf-8')
