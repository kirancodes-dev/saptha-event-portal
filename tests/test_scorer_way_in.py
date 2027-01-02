"""
tests/test_scorer_way_in.py — a scorer's way to a match, and the buttons there.

UPG-671: the page a coordinator signs in to (the scanner) has a button to the
matches of a tournament. UPG-672: on a sets match the +1 buttons stay where they
are after the first tap, and the help names only what is on the page. UPG-673:
the same on goals, points and cricket matches. UPG-674: an event of more than one
day stays on the scanner page until its last day is over. UPG-677: on a small phone
the nine buttons of a cricket ball are in reach without scrolling, whatever is above
them. UPG-678: the goals and points scorer says "1 tap" and "4 taps so far".
"""
import datetime
import re
from html import unescape

import pytest

import services_page_help
from services_registration_state import today
from tests import headless
from tests.test_e2e_organiser import _m, _points, vb  # noqa: F401
from tests.test_integration_flow import _login, _unique, _user
from tests.test_phone_journey import DESKTOP, PHONE, _login_in_browser, _routes
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')


@pytest.fixture
def cup(vb):  # noqa: F811
    """The volleyball event with its fixtures made, on for today."""
    app, db, spoc, coord, eid, _ = vb
    assert spoc.post(f'/tournament/{eid}/generate', data={'sport': 'volleyball', 'format': 'knockout'}).status_code == 302
    db.collection('events').document(eid).update({'status': 'registration_open',
                                                  'date': datetime.date.today().isoformat()})
    return {'app': app, 'db': db, 'spoc': spoc, 'coord': coord, 'id': eid}


def _card(client, event_id):
    """The event's own card on the scanner page."""
    page = client.get('/coordinator/scanner')
    assert page.status_code == 200
    cards = [c for c in re.findall(r'<article class="scan-card.*?</article>', page.get_data(as_text=True), re.S)
             if f'/coordinator/scan/{event_id}"' in c]
    assert len(cards) == 1
    return cards[0]


# ── UPG-671: from the scanner page to the matches ───────────────────────────

@pytest.mark.parametrize('days', [0, 1, 5])        # its card under Today, Tomorrow and Upcoming
def test_the_scanner_page_has_a_button_to_the_matches(cup, days):
    day = (datetime.date.today() + datetime.timedelta(days=days)).isoformat()
    cup['db'].collection('events').document(cup['id']).update({'date': day})
    link = re.search(r'<a href="([^"]+)"[^>]*data-tournament-link[^>]*>(.*?)</a>', _card(cup['coord'], cup['id']), re.S)
    assert link[1] == f"/tournament/{cup['id']}" and 'Score matches' in link[2]
    assert '/score' in cup['coord'].get(link[1]).get_data(as_text=True)       # and it is where matches are scored


def test_an_event_without_a_tournament_has_no_such_button(cup):
    cup['db'].collection('events').document(cup['id']).update({'tournament': {}})
    card = _card(cup['coord'], cup['id'])
    assert 'Score matches' not in card and '/tournament/' not in card


def test_a_volunteer_who_may_not_score_gets_no_button_to_a_refusal(cup):
    volunteer = f"{_unique('gate')}@test.edu"
    _user(cup['db'], volunteer, 'Volunteer')
    ref = cup['db'].collection('events').document(cup['id'])
    ref.update({'staff': (ref.get().to_dict().get('staff') or [])
                + [{'name': 'Gate', 'email': volunteer, 'role': 'Volunteer'}]})
    client = _login(cup['app'], volunteer, 'Volunteer')
    assert client.get(f"/tournament/{cup['id']}").status_code == 403
    assert '/tournament/' not in _card(client, cup['id'])
    assert 'Score matches' in _card(cup['coord'], cup['id'])


# ── UPG-672: the sets scorer ────────────────────────────────────────────────

@pytest.mark.parametrize('size', [PHONE, DESKTOP], ids=['phone', 'desktop'])
def test_the_point_buttons_stay_put_after_the_first_tap(cup, size):
    """A scorer's first visit, tapping the same spot of the screen three times."""
    email = next(s['email'] for s in cup['db'].collection('events').document(cup['id']).get().to_dict()['staff'])
    p, browser = headless.chromium()
    try:
        with headless.live_server(cup['app']) as server:
            context = browser.new_context(viewport=size)
            _routes(context, server.url)
            page = context.new_page()
            _login_in_browser(page, server.url, email, 'EventCoordinator')
            page.goto(f"{server.url}/tournament/{cup['id']}/match/m1/score", wait_until='load')
            assert page.eval_on_selector('details.page-help', 'd => d.open')          # a first visit
            before = page.locator('.scorer__add').first.bounding_box()
            assert before['y'] + before['height'] <= size['height']                   # no scrolling to reach it
            for n in (1, 2, 3):
                with page.expect_navigation(wait_until='load'):
                    page.mouse.click(before['x'] + before['width'] / 2, before['y'] + before['height'] / 2)
                assert page.locator('.scorer__add').first.bounding_box()['y'] == before['y'], n
                assert page.locator('.scorer__points').first.inner_text() == str(n)
            assert not page.eval_on_selector('details.page-help', 'd => d.open')
    finally:
        browser.close()
        p.stop()
    assert _m(cup['db'], cup['id'], 'm1')['sets'] == [{'home': 3, 'away': 0}]


def test_the_sets_scorers_help_names_only_what_is_on_its_page(cup):
    path = f"/tournament/{cup['id']}/match/m1/score"
    html = cup['coord'].get(path).get_data(as_text=True)
    boxes = re.findall(r'<details class="page-help".*?</details>', html, re.S)
    assert len(boxes) == 1
    text = unescape(boxes[0])
    buttons = [' '.join(re.sub(r'<[^>]+>', ' ', b).split())
               for b in re.findall(r'<button[^>]*>(.*?)</button>', html, re.S)]
    for name in ('+1', 'Undo a point'):
        assert f'Press {name} under' in text
        assert sum(b.startswith(name) for b in buttons) == 2, name                    # one for each team
    assert 'End the match' not in text and 'ends by itself' in text

    # Over: no buttons left on the page, so no steps that name them
    _points(cup['coord'], cup['id'], 'm1', 'home', 50)
    over = cup['coord'].get(path).get_data(as_text=True)
    assert 'Match over.' in over and 'scorer__add' not in over and 'class="page-help"' not in over


def test_named_help_keeps_the_same_rules_as_the_rest():
    for key, (purpose, steps) in services_page_help.NAMED.items():
        assert purpose.endswith('.') and 1 <= len(steps) <= 3 and all(len(s) <= 140 for s in steps), key
        assert services_page_help.help_for('/any', 'ClubSPOC', key)['key'] == key
        assert services_page_help.help_for('/any', 'Student', key) is None
    # Kabaddi is scored on the same path and does end its match with a button
    assert services_page_help.help_for('/tournament/x1/match/m1/score', 'ClubSPOC')['key'] == 'tournament-match'


# ── UPG-673: goals, points and cricket ──────────────────────────────────────

SMALL_PHONE = {'width': 360, 'height': 640}
#        sport: a scoring button of the side listed first, and that side's score after three taps
LIVE = {'football': ('.scorer__add', '3'), 'basketball': ('.scorer__add', '3'),
        'cricket': ('.card form button:has-text("1")', '3/0')}


def _play(cup, sport):
    """The event as a knockout of this sport; cricket has had its toss."""
    ref = cup['db'].collection('events').document(cup['id'])
    ref.update({'tournament': {}, 'details': {'sport': sport.title(), 'format': 'Knockout'}})
    made = cup['spoc'].post(f"/tournament/{cup['id']}/generate", data={'sport': sport, 'format': 'knockout'})
    assert made.status_code == 302 and _m(cup['db'], cup['id'], 'm1')['status'] == 'scheduled'
    if sport == 'cricket':
        cup['coord'].post(f"/tournament/{cup['id']}/match/m1/cricket/start", data={'first': 'home'})
        assert _m(cup['db'], cup['id'], 'm1')['cricket']['first'] == 'home'
    return f"/tournament/{cup['id']}/match/m1"


@pytest.mark.parametrize('size', [PHONE, SMALL_PHONE, DESKTOP], ids=['phone', 'small-phone', 'desktop'])
@pytest.mark.parametrize('sport', list(LIVE))
def test_the_scoring_buttons_of_every_other_sport_stay_put_too(cup, sport, size):
    """A scorer's first visit, tapping the same spot of the screen three times."""
    button, total = LIVE[sport]
    path = _play(cup, sport)
    email = next(s['email'] for s in cup['db'].collection('events').document(cup['id']).get().to_dict()['staff'])
    p, browser = headless.chromium()
    try:
        with headless.live_server(cup['app']) as server:
            context = browser.new_context(viewport=size)
            _routes(context, server.url)
            page = context.new_page()
            _login_in_browser(page, server.url, email, 'EventCoordinator')
            page.goto(f'{server.url}{path}/live', wait_until='load')
            assert page.eval_on_selector('details.page-help', 'd => d.open')          # a first visit
            before = page.locator(button).first.bounding_box()
            at = [before['x'] + before['width'] / 2, before['y'] + before['height'] / 2]
            assert page.evaluate("([x, y]) => !!document.elementFromPoint(x, y)?.closest('main button')", at)   # in reach, no scrolling
            for n in (1, 2, 3):
                with page.expect_navigation(wait_until='load'):
                    page.mouse.click(*at)
                assert page.locator(button).first.bounding_box() == before, n
            assert page.locator('.scorer__points').first.inner_text().split()[0] == total
            assert not page.eval_on_selector('details.page-help', 'd => d.open')
    finally:
        browser.close()
        p.stop()


# ── UPG-677: cricket on a small phone ────────────────────────────────────────

LONG_NAME = 'Inter-department Cricket Cup for the Annual Sports Meet 2026'       # two lines at 360 px
# Where the nine buttons are on the screen, and whether a tap in the middle of each reaches it
NINE = """() => [...document.querySelectorAll('form[action$="/cricket/ball"] button')].map(b => {
  const r = b.getBoundingClientRect(), hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
  return {word: b.innerText.trim().split('\\n')[0], x: r.x, y: r.y, w: r.width, h: r.height, reached: !!hit && b.contains(hit)}; })"""
WORDS = ['0', '1', '2', '3', '4', '6', 'Wicket', 'Wide +1', 'No-ball +1']


def _scorer(cup, browser, server, size, path, script=True):
    """The coordinator's own page on this match's live scorer, with or without scripts."""
    email = next(s['email'] for s in cup['db'].collection('events').document(cup['id']).get().to_dict()['staff'])
    context = browser.new_context(viewport=size)
    _routes(context, server.url)
    page = context.new_page()
    _login_in_browser(page, server.url, email, 'EventCoordinator')
    if not script:
        context = browser.new_context(viewport=size, java_script_enabled=False, storage_state=context.storage_state())
        _routes(context, server.url)
        page = context.new_page()
    page.goto(f'{server.url}{path}/live', wait_until='load')
    return page


@pytest.mark.parametrize('size, script', [(SMALL_PHONE, True), (SMALL_PHONE, False), ({'width': 375, 'height': 667}, True), (PHONE, True)],
                         ids=['360x640', '360x640-no-script', '375x667', '375x812'])
def test_ten_balls_are_scored_in_the_same_places_with_no_more_scrolling(cup, size, script):
    """One scroll, as a scorer looking for the buttons makes, then ten balls of every kind."""
    cup['db'].collection('events').document(cup['id']).update({'title': LONG_NAME})
    path = _play(cup, 'cricket')
    p, browser = headless.chromium()
    try:
        with headless.live_server(cup['app']) as server:
            page = _scorer(cup, browser, server, size, path, script)
            page.mouse.move(size['width'] / 2, 300)
            page.mouse.wheel(0, 200)
            page.wait_for_timeout(400)
            before = page.evaluate(NINE)
            assert [b['word'] for b in before] == WORDS and all(b['reached'] for b in before), before
            for n, word in enumerate(WORDS + ['1'], 1):
                b = before[WORDS.index(word)]
                with page.expect_navigation(wait_until='load'):
                    page.mouse.click(b['x'] + b['w'] / 2, b['y'] + b['h'] / 2)
                assert page.evaluate(NINE) == before, (n, word)
                # and the score is on the screen above them, not under them
                board = page.locator('.scorer__board').bounding_box()
                assert board['y'] >= page.locator('.app-bar').bounding_box()['height'], (n, word)
                assert board['y'] + board['height'] <= before[0]['y'], (n, word)
            assert page.locator('.scorer__points').first.inner_text().split()[0] == '19/1'
    finally:
        browser.close()
        p.stop()


@pytest.mark.parametrize('size', [SMALL_PHONE, PHONE, {'width': 768, 'height': 1024}, DESKTOP],
                         ids=['360x640', '375x812', 'tablet', 'desktop'])
def test_a_longer_score_does_not_move_the_buttons(cup, size):
    """0/0 (0 ov) and 104/0 (6.4 ov): the same place on the page."""
    path = _play(cup, 'cricket')
    p, browser = headless.chromium()
    try:
        with headless.live_server(cup['app']) as server:
            page = _scorer(cup, browser, server, size, path)
            assert page.locator('.scorer__points').first.inner_text().split()[0] == '0/0'
            before = page.evaluate(NINE)
            for runs in ['0'] * 22 + ['4'] * 2 + ['6'] * 16:                           # 40 balls, 104 runs
                cup['coord'].post(f'{path}/cricket/ball', data={'runs': runs})
            page.goto(f'{server.url}{path}/live', wait_until='load')
            side = page.locator('.scorer__side').first.inner_text()
            assert '104/0' in side and '6.4 ov' in side
            assert page.evaluate(NINE) == before
    finally:
        browser.close()
        p.stop()


@pytest.mark.parametrize('size', [SMALL_PHONE, DESKTOP], ids=['phone', 'desktop'])
def test_a_refused_tap_is_explained_where_the_scorer_looks(cup, size):
    """The ball that comes in after the match was finished on another phone."""
    cup['db'].collection('events').document(cup['id']).update({'title': LONG_NAME})
    path = _play(cup, 'cricket')
    p, browser = headless.chromium()
    try:
        with headless.live_server(cup['app']) as server:
            page = _scorer(cup, browser, server, size, path)
            cup['coord'].post(f'{path}/cricket/undo')                                 # the toss taken back meanwhile
            with page.expect_navigation():
                page.locator('form[action$="/cricket/ball"] button').first.click()
            page.wait_for_timeout(400)
            said = page.locator('.se-toast__msg').bounding_box()
            assert 0 <= said['y'] and said['y'] + said['height'] <= size['height']
    finally:
        browser.close()
        p.stop()


def _help_and_buttons(client, path):
    """(the page's one help text or '', the words on its buttons)"""
    html = client.get(path).get_data(as_text=True)
    boxes = re.findall(r'<details class="page-help".*?</details>', html, re.S)
    assert len(boxes) <= 1
    words = [' '.join(re.sub(r'<[^>]+>', ' ', b).split()) for b in re.findall(r'<button[^>]*>(.*?)</button>', html, re.S)]
    return unescape(boxes[0]) if boxes else '', words


@pytest.mark.parametrize('sport', ['football', 'basketball'])
def test_the_live_scorers_help_names_only_what_is_on_its_page(cup, sport):
    path = _play(cup, sport)
    after_a_tap = ('Undo the last tap', 'End match and save the result')
    text, buttons = _help_and_buttons(cup['coord'], f'{path}/live')
    assert '+ button' in text and any(b.startswith('+1') for b in buttons)
    assert 'After the first tap' in text and not set(after_a_tap) & set(buttons)
    assert text.index('After the first tap') < min(text.index(name) for name in after_a_tap)

    cup['coord'].post(f'{path}/live/add', data={'side': 'home', 'n': '1'})
    text, buttons = _help_and_buttons(cup['coord'], f'{path}/live')
    assert all(name in text and name in buttons for name in after_a_tap)

    cup['coord'].post(f'{path}/live/finish')
    text, buttons = _help_and_buttons(cup['coord'], f'{path}/live')
    assert text == '' and not any(b.startswith('+') for b in buttons)


def test_the_cricket_scorers_help_is_crickets_own(cup):
    path = _play(cup, 'cricket')
    cup['coord'].post(f'{path}/cricket/undo')                                         # back to the toss
    text, buttons = _help_and_buttons(cup['coord'], f'{path}/live')
    assert 'bat first' in text and sum(b.endswith('bat first') for b in buttons) == 2
    assert 'Wicket' not in text and 'Wicket' not in buttons

    cup['coord'].post(f'{path}/cricket/start', data={'first': 'home'})
    text, buttons = _help_and_buttons(cup['coord'], f'{path}/live')
    for name in ('Wicket', 'Wide +1', 'No-ball +1', 'Undo the last ball'):
        assert name in text and name in buttons, name
    assert 'End the match' not in text and 'Add points' not in text

    def innings_of_one_run():
        cup['coord'].post(f'{path}/cricket/ball', data={'runs': '1'})
        for _ in range(10):
            cup['coord'].post(f'{path}/cricket/ball', data={'wicket': 'yes'})

    # The chase: the first innings' button is gone, and the help never named it
    innings_of_one_run()
    text, buttons = _help_and_buttons(cup['coord'], f'{path}/live')
    assert 'End the first innings' not in text + ' '.join(buttons) and 'Wicket' in buttons and 'Wicket' in text

    # Level at the end: only the tie is left to save, and won: nothing is
    innings_of_one_run()
    text, buttons = _help_and_buttons(cup['coord'], f'{path}/live')
    assert text == '' and 'Wicket' not in buttons and any(b.startswith('Save the tie') for b in buttons)
    cup['coord'].post(f'{path}/cricket/finish', data={'winner': _m(cup['db'], cup['id'], 'm1')['home']})
    text, buttons = _help_and_buttons(cup['coord'], f'{path}/live')
    assert text == '' and not any('tie' in b for b in buttons)


# ── UPG-678: how many taps so far ────────────────────────────────────────────

@pytest.mark.parametrize('sport', ['football', 'basketball'])
def test_the_live_scorer_counts_the_taps_in_correct_english(cup, sport):
    path = _play(cup, sport)

    def said():
        html = cup['coord'].get(f'{path}/live').get_data(as_text=True)
        return ' '.join(re.sub(r'<[^>]+>', ' ', re.search(r'<p class="text-center mb-2".*?</p>', html, re.S)[0]).split())
    assert said() == 'Not started · tap when a side scores'
    cup['coord'].post(f'{path}/live/add', data={'side': 'home', 'n': '1'})
    assert said() == 'Live · 1 tap so far'
    for side in ('away', 'home', 'home'):
        cup['coord'].post(f'{path}/live/add', data={'side': side, 'n': '1'})
    assert said() == 'Live · 4 taps so far'


# ── UPG-674: an event of more than one day ──────────────────────────────────

def _run(cup, first, last):
    """The event runs from `first` to `last`, in days from today."""
    cup['db'].collection('events').document(cup['id']).update({
        'date': (today() + datetime.timedelta(days=first)).isoformat(),
        'end_date': (today() + datetime.timedelta(days=last)).isoformat()})


def _heading_over(client, event_id):
    """The scanner page's heading that the event's card is under."""
    html = client.get('/coordinator/scanner').get_data(as_text=True)
    return re.findall(r'<h2>([^<]+)</h2></div>', html[:html.index(f'/coordinator/scan/{event_id}"')])[-1]


@pytest.mark.parametrize('first, last, heading', [
    (0, 1, "Today's events"), (-1, 0, "Today's events"), (-1, 1, "Today's events"),   # its first, last and middle day
    (1, 2, "Tomorrow's events"), (3, 5, 'Upcoming events')])
def test_an_event_of_more_than_one_day_is_under_the_right_heading(cup, first, last, heading):
    _run(cup, first, last)
    assert 'Score matches' in _card(cup['coord'], cup['id'])
    assert _heading_over(cup['coord'], cup['id']) == heading


def test_a_volunteer_can_open_the_scanner_from_the_page_on_the_second_day(cup):
    volunteer = f"{_unique('gate')}@test.edu"
    _user(cup['db'], volunteer, 'Volunteer')
    cup['db'].collection('events').document(cup['id']).update(
        {'staff': [{'name': 'Gate', 'email': volunteer, 'role': 'Volunteer'}]})
    _run(cup, -1, 0)
    client = _login(cup['app'], volunteer, 'Volunteer')
    link = re.search(r'href="(/coordinator/scan/[^"]+)"', _card(client, cup['id']))[1]
    assert client.get(link).status_code == 200


@pytest.mark.parametrize('first, last', [(-2, -1), (-1, -1)])
def test_an_event_whose_last_day_was_yesterday_is_not_on_the_page(cup, first, last):
    _run(cup, first, last)
    page = cup['coord'].get('/coordinator/scanner').get_data(as_text=True)
    assert cup['id'] not in page and 'You have no event to scan for yet' in page


def test_an_event_with_no_date_yet_is_not_under_today(cup):
    cup['db'].collection('events').document(cup['id']).update({'date': 'TBA', 'end_date': ''})
    assert 'TBA' in _card(cup['coord'], cup['id'])
    assert _heading_over(cup['coord'], cup['id']) == 'Upcoming events'
