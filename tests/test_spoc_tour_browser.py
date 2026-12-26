"""tests/test_spoc_tour_browser.py — UPG-627: the first-visit tour of the SPOC
console never takes over an event someone has opened to work on, and its event
steps point into the event that is open, not into another one's hidden panel.
"""
import datetime

import pytest

from tests import headless
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user


@pytest.fixture
def console(real_app):
    app, db = real_app
    spoc = f"{_unique('tourspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(app, spoc, 'ClubSPOC')
    ids = [_create_event(client, db, _unique(f'Tour {n}'),
                         (datetime.date.today() + datetime.timedelta(days=5 + n)).isoformat(), team=False)
           for n in range(3)]
    play, browser = headless.chromium()
    try:
        with headless.live_server(app) as server:
            page = browser.new_context(viewport={'width': 1280, 'height': 900}).new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(server.url + '/login?role=ClubSPOC', wait_until='load')
            page.evaluate("""async ([email, password]) => {
                const form = new FormData(document.querySelector('form[action*="login"], form'));
                form.set('role', 'ClubSPOC'); form.set('email', email); form.set('password', password);
                await fetch('/login', {method: 'POST', body: form});
            }""", [spoc, PASSWORD])
            yield {'page': page, 'url': server.url, 'ids': ids, 'errors': errors}
            assert not errors
    finally:
        browser.close()
        play.stop()
        for event_id in ids:
            db.collection('events').document(event_id).delete()
        db.collection('users').document(spoc).delete()


def _tab(page, event_id):
    return page.evaluate("id => document.querySelector(`#detail-panel-${id} .tab-btn.active`).dataset.tab", event_id)


def test_the_tour_leaves_an_opened_event_alone(console):
    page, event_id = console['page'], console['ids'][1]
    page.goto(f"{console['url']}/spoc/dashboard#event-{event_id}", wait_until='load')
    page.locator(f'#detail-panel-{event_id} .tab-btn[data-tab="settings"]').click()
    page.wait_for_timeout(2200)
    assert _tab(page, event_id) == 'settings'
    assert not page.locator('#tour-tooltip').is_visible()


def test_on_the_list_the_tour_starts_and_its_event_steps_point_into_the_open_event(console):
    page = console['page']
    page.goto(f"{console['url']}/spoc/dashboard", wait_until='load')
    page.locator('#tour-tooltip').wait_for(state='visible', timeout=6000)
    seen = {}
    for _ in range(12):
        title = page.locator('#tour-title').inner_text()
        seen[title] = page.evaluate("""() => {
            const el = document.querySelector('.tour-highlight'), panel = el && el.closest('[id^="detail-panel-"]');
            return {shown: !!el && el.offsetParent !== null, own: !panel || panel.id === 'detail-panel-' + activeEventId,
                    inEvent: !!panel, tab: panel && panel.querySelector('.tab-btn.active').dataset.tab};
        }""")
        if page.locator('#tour-btn-next').inner_text() == 'Finish':
            break
        page.locator('#tour-btn-next').click()
    assert all(step['shown'] and step['own'] for step in seen.values()), seen
    assert seen["This event in numbers"]['inEvent'] and seen["The event's tabs"]['inEvent']
    assert seen['Event day']['tab'] == 'logistics' and seen['Judging and certificates']['tab'] == 'certs'


def test_started_by_hand_on_an_opened_event_the_tour_shows_that_events_tabs(console):
    page, event_id = console['page'], console['ids'][2]
    page.goto(f"{console['url']}/spoc/dashboard#event-{event_id}", wait_until='load')
    page.locator(f'#detail-panel-{event_id} .tab-btn[data-tab="settings"]').wait_for(state='visible')
    page.evaluate('startTour()')
    titles = []
    for _ in range(12):
        titles.append(page.locator('#tour-title').inner_text())
        if titles[-1] == "The event's tabs":
            assert page.evaluate("id => !!document.querySelector(`#detail-panel-${id} .tour-highlight`)", event_id)
        if page.locator('#tour-btn-next').inner_text() == 'Finish':
            break
        page.locator('#tour-btn-next').click()
    assert "The event's tabs" in titles and 'Event day' in titles


def test_back_shows_the_step_before_and_never_goes_on(console):
    """UPG-643: a step with nothing on the screen threw Back forward again."""
    page = console['page']
    page.goto(f"{console['url']}/spoc/dashboard", wait_until='load')
    page.locator('#tour-tooltip').wait_for(state='visible', timeout=6000)

    def title():
        return page.locator('#tour-title').inner_text()
    onwards = [title()]
    while page.locator('#tour-btn-next').inner_text() != 'Finish':
        page.locator('#tour-btn-next').click()
        onwards.append(title())
    back = [onwards[-1]]
    while back[-1] != onwards[0] and len(back) < 12:
        page.locator('#tour-btn-prev').click(timeout=5000)
        back.append(title())
    assert len(set(onwards)) == len(onwards) > 5 and back == onwards[::-1], (onwards, back)
    assert page.locator('#global-panel').is_visible()
    page.locator('#tour-btn-prev').wait_for(state='hidden', timeout=3000)


def test_back_never_closes_an_event_the_spoc_opened(console):
    page, event_id = console['page'], console['ids'][0]
    page.goto(f"{console['url']}/spoc/dashboard#event-{event_id}", wait_until='load')
    page.locator(f'#detail-panel-{event_id} .tab-btn[data-tab="settings"]').wait_for(state='visible')
    page.evaluate('startTour()')
    first = page.locator('#tour-title').inner_text()
    for _ in range(3):
        if page.locator('#tour-btn-prev').is_visible():
            page.locator('#tour-btn-prev').click()
    assert page.locator('#tour-title').inner_text() == first
    assert page.locator(f'#detail-panel-{event_id}').is_visible()
