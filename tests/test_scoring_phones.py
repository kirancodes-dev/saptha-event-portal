"""
tests/test_scoring_phones.py — the phone a match is scored from.

UPG-475: taps made without a connection are kept on the phone, survive a
reload, and are saved once. UPG-474: one phone scores a match; a second one is
told who is scoring and can take over. UPG-454: a clock left running stops at
the half's length on every screen.
"""
import re

import pytest

import services_live_match as live
from tests import headless
from tests.test_kabaddi_premier_league import league  # noqa: F401
from tests.test_live_match import _kabaddi_knockout, _tap
from tests.test_lineups_and_players import _match, _started
from tests.test_match_day_scoring import Clock
from tests.test_sports_tournament import cup  # noqa: F401
from tests.test_phone_journey import PHONE, _login_in_browser, _routes
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')


def _point(d, event_id, m, device, client='coord', **extra):
    return _tap(d[client], event_id, m['id'], op='point', team='home', kind='raid', points=1, device=device, **extra)


def _total(d, event_id, m):
    return live.state(live.get(d['db'], event_id, m['id']), {})['home']['total']


@pytest.fixture
def match(cup):  # noqa: F811
    d = cup
    event_id, _, m = _kabaddi_knockout(d)
    d['coord'].get(f"/tournament/{event_id}/match/{m['id']}/score")
    assert _tap(d['coord'], event_id, m['id'], op='phase', action='start', device='phone-1')[0] == 200
    return d, event_id, m


# ── UPG-474: one phone at a time ────────────────────────────────────────────

def test_a_second_phone_is_refused_until_it_takes_over(match, monkeypatch):
    d, event_id, m = match
    clock = Clock(monkeypatch)
    status, data = _point(d, event_id, m, 'phone-1')
    assert status == 200 and data['scorer'] == {'other': False, 'name': '', 'secs': 0}
    name = live.get(d['db'], event_id, m['id'])['scorer']['name']
    assert name

    clock.wait(20)
    status, data = _point(d, event_id, m, 'phone-2', client='owner')
    assert status == 409 and data['refused_for'] == 'other_phone'
    assert data['error'] == f'Being scored on another phone ({name}, last tap 20 s ago).'
    assert data['scorer'] == {'other': True, 'name': name, 'secs': 20}
    assert _total(d, event_id, m) == 1
    # It can still look at the match, and is told the same
    status, data = _tap(d['owner'], event_id, m['id'], op='state', device='phone-2')
    assert status == 200 and data['state']['home']['total'] == 1 and data['scorer']['other'] is True

    # Take over: now it scores, and the first phone is told and refused
    assert _tap(d['owner'], event_id, m['id'], op='take', device='phone-2')[1]['scorer']['other'] is False
    assert _point(d, event_id, m, 'phone-2', client='owner')[0] == 200 and _total(d, event_id, m) == 2
    status, data = _point(d, event_id, m, 'phone-1')
    assert status == 409 and 'Being scored on another phone' in data['error'] and _total(d, event_id, m) == 2
    assert any(x.to_dict().get('action') == 'SCORING_TAKEN_OVER' and m['id'] in x.to_dict().get('details', '')
               for x in d['db'].collection('audit_log').stream())


def test_a_phone_that_reloads_keeps_scoring_and_a_quiet_one_lets_go(match, monkeypatch):
    d, event_id, m = match
    clock = Clock(monkeypatch)
    assert _point(d, event_id, m, 'phone-1')[0] == 200
    d['coord'].get(f"/tournament/{event_id}/match/{m['id']}/score")            # reloaded: the same id
    assert _point(d, event_id, m, 'phone-1')[0] == 200
    clock.wait(live.SCORER_SECONDS - 1)
    assert _point(d, event_id, m, 'phone-2', client='owner')[0] == 409
    clock.wait(1)
    assert _point(d, event_id, m, 'phone-2', client='owner')[0] == 200         # two quiet minutes
    assert _total(d, event_id, m) == 3


def test_a_tap_sent_twice_is_answered_and_one_without_an_id_works_as_before(match):
    d, event_id, m = match
    assert _point(d, event_id, m, 'phone-1', tap='once')[0] == 200
    _tap(d['owner'], event_id, m['id'], op='take', device='phone-2')
    status, data = _point(d, event_id, m, 'phone-1', tap='once')               # its answer was lost on the way
    assert status == 200 and _total(d, event_id, m) == 1 and data['scorer']['other'] is True
    assert _tap(d['coord'], event_id, m['id'], op='point', team='home', kind='raid', points=1)[0] == 200


def test_old_taps_dont_overwrite_what_another_phone_scored_since(match, monkeypatch):
    d, event_id, m = match
    clock = Clock(monkeypatch)
    assert _point(d, event_id, m, 'phone-1')[0] == 200
    clock.wait(300)                                                            # phone 1 loses its connection
    assert _point(d, event_id, m, 'phone-2', client='owner')[0] == 200
    clock.wait(300)                                                            # both quiet; phone 1 is back
    status, data = _point(d, event_id, m, 'phone-1', waited=500)
    assert status == 409 and 'last tap 5 min ago' in data['error'] and _total(d, event_id, m) == 2
    assert _point(d, event_id, m, 'phone-1', waited=0)[0] == 200               # a tap made now is welcome


def test_the_public_never_sees_who_is_scoring_from_which_phone(match):
    d, event_id, m = match
    assert _tap(d['coord'], event_id, m['id'], op='take', device='phone-secret-id')[0] == 200
    assert _point(d, event_id, m, 'phone-secret-id')[0] == 200
    name = live.get(d['db'], event_id, m['id'])['scorer']['name']
    anon = d['app'].test_client()
    page = anon.get(f"/tournament/live/{event_id}/{m['id']}")
    feed = anon.get(f"/tournament/live/{event_id}/{m['id']}/state")
    assert page.status_code == 200 and feed.status_code == 200
    for text in (page.get_data(as_text=True), feed.get_data(as_text=True)):
        assert 'phone-secret-id' not in text and '"scorer"' not in text
    assert name not in feed.get_data(as_text=True)


# ── UPG-454: time up ────────────────────────────────────────────────────────

def test_a_half_left_running_stops_at_its_length_on_every_screen(league, monkeypatch):  # noqa: F811
    d, event_id, ids = league
    clock = Clock(monkeypatch)
    m = _match(d, event_id, ids)
    _started(d, event_id, m)
    half = live.state(live.get(d['db'], event_id, m['id']), {})['half_seconds']
    clock.wait(half - 5)
    assert live.state(live.get(d['db'], event_id, m['id']), {})['clock'] == half - 5
    clock.wait(3 * 3600)                                                       # nobody tapped Half time
    live._cache.clear()
    st = live.state(live.get(d['db'], event_id, m['id']), {})
    assert st['clock'] == half
    text = f'{half // 60:02d}:{half % 60:02d}'
    app = d['app']
    pages = {'scorer': d['coord'].get(f"/tournament/{event_id}/match/{m['id']}/score").get_data(as_text=True),
             'public': app.test_client().get(f"/tournament/live/{event_id}/{m['id']}").get_data(as_text=True),
             'big screen': app.test_client().get(f'/tournament/screen/{event_id}').get_data(as_text=True)}
    for name, html in pages.items():
        assert re.search(rf'>\s*{text}\s*<', html), name
    assert f'data-half="{half}"' in pages['big screen']

    # And the clocks the pages tick themselves: half a minute later, still the half's length
    p, browser = headless.chromium()
    try:
        for name, html in pages.items():
            page = browser.new_page()
            page.clock.install()
            page.route('**/*', lambda route: headless._serve_static(route)
                       if route.request.resource_type != 'document'
                       else route.fulfill(status=200, body=html, content_type='text/html; charset=utf-8'))
            page.goto(headless.ORIGIN + '/x')
            page.clock.run_for(30_000)
            shown = page.locator('[data-screen-clock]' if name == 'big screen' else '[data-clock-text]').first
            assert shown.inner_text().strip() == text, name
            if name != 'big screen':
                assert 'Time up' in page.inner_text('body'), name
            page.close()
    finally:
        browser.close()
        p.stop()


# ── The scorer's page in a browser ──────────────────────────────────────────

def _phone(browser, server, d, url, email, role):
    ctx = browser.new_context(viewport=PHONE)
    _routes(ctx, server.url)
    page = ctx.new_page()
    page.on('dialog', lambda dlg: dlg.accept())
    _login_in_browser(page, server.url, email, role)
    page.goto(server.url + url)
    return ctx, page


def _in_view(page, what):
    box = page.locator(what).bounding_box()
    return box['y'] >= 0 and box['y'] + box['height'] <= PHONE['height']


def _raid(page):
    page.locator('[data-point][data-team="home"][data-kind="raid"][data-points="1"]').first.click()


def test_taps_made_offline_survive_a_reload_and_are_saved_once(match):
    d, event_id, m = match
    url = f"/tournament/{event_id}/match/{m['id']}/score"
    before = _total(d, event_id, m)
    app = d['app']
    with d['coord'].session_transaction() as sess:
        coord = sess['user_id']
    p, browser = headless.chromium()
    try:
        with headless.live_server(app) as server:
            _tap(d['coord'], event_id, m['id'], op='take', device='x')
            d['db'].collection(live.COLLECTION).document(live.doc_id(event_id, m['id'])).update({'scorer': {}})
            ctx, page = _phone(browser, server, d, url, coord, 'EventCoordinator')
            page.wait_for_load_state('networkidle')
            assert page.locator('[data-waiting]').is_hidden()
            _raid(page)
            page.wait_for_function('() => !document.querySelector(".live-message").textContent.includes("Sending")')
            assert _total(d, event_id, m) == before + 1

            ctx.set_offline(True)
            for _ in range(3):
                _raid(page)
            page.wait_for_selector('[data-waiting]:not([hidden])')
            assert page.inner_text('[data-waiting]').strip() == '3 taps waiting to be saved'
            assert page.evaluate('() => window.scrollY') > 0                    # scrolled down to the buttons
            assert _in_view(page, '[data-waiting]') and page.locator('#sp-btt').is_hidden()
            assert 'kept on this phone' in page.inner_text('.live-message')
            assert _total(d, event_id, m) == before + 1

            # The browser is closed and the page opened again with the network back
            page.close()
            ctx.set_offline(False)
            page = ctx.new_page()
            page.goto(server.url + url)
            page.wait_for_function(
                '() => document.querySelector(".live-message").textContent.includes("3 taps sent from before")')
            assert _total(d, event_id, m) == before + 4
            assert page.locator('[data-score="home"]').first.inner_text().strip() == str(before + 4)
            assert page.locator('[data-waiting]').is_hidden()
            page.reload()
            page.wait_for_load_state('networkidle')
            assert _total(d, event_id, m) == before + 4                         # once, not again
    finally:
        browser.close()
        p.stop()


def test_the_score_is_right_when_the_page_says_the_kept_taps_were_sent(match):
    """The page asks for the match after sending them; on a slow line that answer
    comes later, and the score must not wait for it."""
    d, event_id, m = match
    url = f"/tournament/{event_id}/match/{m['id']}/score"
    before = _total(d, event_id, m)
    with d['coord'].session_transaction() as sess:
        coord = sess['user_id']
    p, browser = headless.chromium()
    try:
        with headless.live_server(d['app']) as server:
            d['db'].collection(live.COLLECTION).document(live.doc_id(event_id, m['id'])).update({'scorer': {}})
            ctx, page = _phone(browser, server, d, url, coord, 'EventCoordinator')
            page.wait_for_load_state('networkidle')
            ctx.set_offline(True)
            for _ in range(3):
                _raid(page)
            page.wait_for_selector('[data-waiting]:not([hidden])')
            page.close()
            ctx.set_offline(False)
            page = ctx.new_page()
            held = []
            page.route('**/match/*/score', lambda route: held.append(route)
                       if '"op":"state"' in (route.request.post_data or '') else route.fallback())
            page.goto(server.url + url)
            page.wait_for_function(
                '() => document.querySelector(".live-message").textContent.includes("3 taps sent from before")')
            page.wait_for_timeout(300)
            assert held                                                         # the question is still unanswered
            assert page.locator('[data-score="home"]').first.inner_text().strip() == str(before + 3)
            assert _total(d, event_id, m) == before + 3
            for route in held:
                route.abort()
    finally:
        browser.close()
        p.stop()


def test_the_page_says_another_phone_is_scoring_and_offers_take_over(match):
    d, event_id, m = match
    url = f"/tournament/{event_id}/match/{m['id']}/score"
    app = d['app']
    with d['coord'].session_transaction() as sess:
        coord = sess['user_id']
    d['db'].collection(live.COLLECTION).document(live.doc_id(event_id, m['id'])).update({'scorer': {}})
    p, browser = headless.chromium()
    try:
        with headless.live_server(app) as server:
            _, one = _phone(browser, server, d, url, coord, 'EventCoordinator')
            _raid(one)
            one.wait_for_function('() => document.querySelector("[data-score=home]").textContent.trim() === "1"')
            _, two = _phone(browser, server, d, url, coord, 'EventCoordinator')
            two.wait_for_selector('[data-other-phone]:not([hidden])')
            assert 'Being scored on another phone' in two.inner_text('[data-other-text]')
            assert two.locator('.live-sides').first.get_attribute('inert') is not None
            two.click('[data-take-over]')
            two.wait_for_selector('[data-other-phone]', state='hidden')
            assert two.locator('.live-sides').first.get_attribute('inert') is None
            _raid(two)
            two.wait_for_function('() => document.querySelector("[data-score=home]").textContent.trim() === "2"')
            _raid(one)                                                         # the first phone learns it at its next tap
            one.wait_for_selector('[data-other-phone]:not([hidden])')
            assert "1 tap made on this phone wasn't saved" in one.inner_text('[data-other-text]')
            one.wait_for_function('''() => { const r = document.querySelector("[data-other-phone]").getBoundingClientRect();
                return r.top >= 0 && r.bottom <= innerHeight; }''')                # in view: why its buttons went grey
            assert _total(d, event_id, m) == 2
    finally:
        browser.close()
        p.stop()
