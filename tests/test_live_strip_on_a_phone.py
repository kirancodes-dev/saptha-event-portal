"""
tests/test_live_strip_on_a_phone.py — UPG-625: on a match day the home page
stays as wide as the phone. The strip of live matches scrolls by itself.
"""
import datetime

from tests import headless
from tests.test_home_page_refresh import _tournament
from tests.test_integration_flow import _unique


def test_three_live_matches_scroll_in_their_strip_and_not_the_page(real_app):
    flask_app, db = real_app
    today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)).date().isoformat()
    ids = []
    for n in range(3):
        ids.append(_unique('live'))
        db.collection('events').document(ids[-1]).set({
            'title': f'Volleyball Cup {n}', 'date': today, 'status': 'in_progress', 'category': 'Sports',
            'event_type': 'sports_tournament', 'details': {'sport': 'Volleyball'}, 'tournament': _tournament(today)})
    play, browser = headless.chromium()
    try:
        with headless.live_server(flask_app) as server:
            for width in (320, 375, 768):
                page = browser.new_context(viewport={'width': width, 'height': 812}).new_page()
                page.goto(server.url + '/', wait_until='load')
                assert page.locator('.live-card--live').count() >= 3
                assert page.evaluate('document.documentElement.scrollWidth') <= width, width
                strip = page.locator('.live-strip__list')
                strip.evaluate("el => { el.style.scrollBehavior = 'auto'; el.scrollLeft = el.scrollWidth; }")
                last = page.locator('.live-card').last.bounding_box()
                assert last['x'] >= 0 and last['x'] + last['width'] <= width + 1, (width, last)
                page.context.close()
    finally:
        browser.close()
        play.stop()
        for event_id in ids:
            db.collection('events').document(event_id).delete()
