"""
tests/test_team_page_clock.py — UPG-624: the team's hackathon page goes by the
server's clock. A phone whose own clock is past the deadline reloaded the page
every 1.5 seconds, so nothing on it could be read or filled in.
"""
import pytest

from tests import headless
from tests.test_hackathon_phase2 import p2  # noqa: F401
from tests.test_hackathon_portal import hack  # noqa: F401
from tests.test_phone_journey import PHONE, _login_in_browser, _routes

# The story's clock is 20 Nov 2026, 10:00; submissions close on 22 Nov
AHEAD, RIGHT = '2027-03-01T10:00:00+05:30', '2026-11-20T10:00:00+05:30'


@pytest.mark.parametrize('phone_clock', [AHEAD, RIGHT])
def test_a_wrong_phone_clock_neither_reloads_the_page_nor_changes_the_countdown(p2, phone_clock):  # noqa: F811
    h = p2
    eid, teams = h['setup'](names=('Alpha',), submit=())
    p, browser = headless.chromium()
    try:
        with headless.live_server(h['app']) as server:
            context = browser.new_context(viewport=PHONE)
            _routes(context, server.url)
            page = context.new_page()
            _login_in_browser(page, server.url, teams['Alpha']['lead'], 'Student')
            page.clock.install(time=phone_clock)
            page.goto(f'{server.url}/hackathon/{eid}')
            loads = []
            page.on('framenavigated', lambda f: loads.append(f.url) if f == page.main_frame else None)
            text = page.locator('.hk-open [data-countdown]')
            page.wait_for_function("() => /left$/.test(document.querySelector('.hk-open [data-countdown]').textContent)")
            assert text.text_content().startswith('2d ')
            page.clock.run_for(5000)
            page.wait_for_timeout(1000)
            assert loads == [] and text.text_content().startswith('2d ')
    finally:
        browser.close()
        p.stop()
