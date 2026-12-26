"""
tests/test_spoc_phone_console.py — UPG-587: the SPOC console on a phone.

When the side list went (UPG-560), the one column left was still hidden below
992px, so a SPOC on a phone saw no events, no search and no Create event link.
"""
import pytest

from tests.test_spoc_event_panel import panel  # noqa: F401  (the fixture)


@pytest.mark.parametrize('width', [375, 768, 991, 1280])
def test_the_console_shows_its_events_at_every_width(panel, width):  # noqa: F811
    from tests.headless import ORIGIN, _serve_static, chromium
    event_id = panel['event']()
    html = panel['page']()
    pw, browser = chromium()
    try:
        page = browser.new_page(viewport={'width': width, 'height': 812})
        page.add_init_script("localStorage.setItem('spoc-dashboard-tour-completed', 'true')")

        def handle(route):
            if route.request.resource_type == 'document':
                return route.fulfill(status=200, body=html, headers={'Content-Type': 'text/html; charset=utf-8'})
            return _serve_static(route)
        page.route('**/*', handle)
        page.goto(ORIGIN + '/spoc/dashboard', wait_until='load')
        assert page.is_visible(f'#card-{event_id}'), 'the event is hidden'
        assert page.is_visible('[data-home] input[type="search"]'), 'the search is hidden'
        page.click(f'#card-{event_id} .home-row-main')
        assert page.is_visible(f'#detail-panel-{event_id} [data-next-steps]')
        page.click('#tour-global-btn')
        assert page.is_visible(f'#card-{event_id}'), 'All events does not go back'
    finally:
        browser.close()
        pw.stop()
