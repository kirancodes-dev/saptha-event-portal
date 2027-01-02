"""
tests/test_easy_others.py — UPG-843: the event day for a first-time coordinator,
volunteer, judge and scorer, on a phone. The gate scanner says what happened to
a ticket and what to do next, on the page; whoever can't be scanned is found by
name; a volunteer sees when the shift is; a judge's marks aren't lost by a tap
beside the window; the scorer gets to the toss and the line-ups with one tap.
With UPG-798 (a cricket match's live page) and UPG-799 (the scanner's note).
"""
import datetime
import pathlib
import re

import pytest

import services_sports
import services_volunteer as sv
from tests import headless
from tests.test_checkin_unified import TODAY, _reg, _registration, gate  # noqa: F401  (fixture)
from tests.test_dictated_marks import marking, marking_page  # noqa: F401  (fixtures)
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_kabaddi_premier_league import league  # noqa: F401  (fixture)
from tests.test_lineups_and_players import _match, _started
from tests.test_phone_journey import _routes
from tests.test_sports_tournament import cup  # noqa: F401  (fixture)

ROOT = pathlib.Path(__file__).resolve().parent.parent
PHONE = {'width': 375, 'height': 812}
ASHA = {'lead_name': 'Asha Rao', 'lead_email': 'asha@test.edu', 'lead_usn': '1SN22CS001'}
MEMBERS = [{'name': 'Asha Rao', 'email': 'asha@test.edu', 'usn': '1SN22CS001'},
           {'name': 'Ravi K', 'email': 'ravi@test.edu', 'usn': '1SN22CS002'}]


@pytest.fixture
def phone(real_app):
    """go(client, path): a page on a phone as the person `client` is signed in as.
    The camera is a stand-in (`__decoded(token)` is a scan); no question of the
    browser's own may come up, or it is in `page.asked`."""
    play, browser = headless.chromium()
    try:
        with headless.live_server(real_app[0]) as at:
            def go(client, path):
                context = browser.new_context(viewport=PHONE)
                _routes(context, at.url)
                context.add_cookies([{'name': 'session', 'value': client.get_cookie('session').value, 'url': at.url}])
                page = context.new_page()
                page.asked = []
                page.on('dialog', lambda d: (page.asked.append(d.message), d.dismiss()))
                page.goto(at.url + path, wait_until='load')
                return page
            yield go
    finally:
        browser.close()
        play.stop()


def _scanner(phone, d, client=None):
    page = phone(client or d['staff'], f"/coordinator/scan/{d['event_id']}")
    headless.until(page, 'window.__cameraStarted === true')
    return page


def _scan(page, token, shown):
    page.evaluate('token => window.__decoded(token)', token)
    page.wait_for_selector(f'{shown}:not(.d-none)')


# ── What happened to the ticket, and what next ──────────────────────────────

def test_a_scan_says_in_colour_and_words_whether_the_ticket_was_used_before(phone, gate):  # noqa: F811
    reg_id, token = _registration(gate, **ASHA, members=[MEMBERS[0]])
    page = _scanner(phone, gate)
    colours = []
    for words in ('Checked in at ', 'Already checked in at '):
        _scan(page, token, '#attendance-view')
        assert page.locator('#t_status').inner_text().startswith(words)
        colours.append(page.eval_on_selector('#t_band', 'e => getComputedStyle(e).backgroundColor'))
        # One person is in: the next scan is what is left to do; the ticks are only for a mistake
        assert not page.locator('#members-list').is_visible() and not page.locator('#save-members').is_visible()
        assert page.locator('#next-scan').bounding_box()['width'] > 280
        page.click('#next-scan')
    assert colours[0] != colours[1] and page.asked == []
    # A mistake is still taken back
    _scan(page, token, '#attendance-view')
    page.click('#members-title')
    page.uncheck('#members-list input')
    page.click('#save-members')
    page.wait_for_selector('#scanner-view:not(.d-none)')
    assert 'Asha Rao: marked as not here.' in page.locator('#scan-note').inner_text()
    assert _reg(gate, reg_id)['attendance'] == 'Absent' and page.asked == []


def test_a_teams_list_is_open_and_its_note_is_one_text(phone, gate):  # noqa: F811
    """UPG-799: the bold words stood in a narrow column of their own."""
    _, token = _registration(gate, team_name='Byte Force', **ASHA, members=MEMBERS)
    page = _scanner(phone, gate)
    _scan(page, token, '#attendance-view')
    assert page.locator('#members-list input').count() == 2 and page.locator('#save-members').is_visible()
    note = page.locator('#members-box .alert')
    parts = "e => [...e.childNodes].filter(n => n.nodeType === 1 || n.textContent.trim()).map(n => n.nodeName)"
    assert note.evaluate(parts) == ['I', 'SPAN']      # its icon and one text
    assert note.locator('span').bounding_box()['width'] > 200
    # The save that doesn't get through says so beside the ticks, and works again after
    page.context.set_offline(True)
    page.click('#save-members')
    page.locator('#save-error', has_text='Not saved').wait_for(timeout=5000)
    page.context.set_offline(False)
    page.click('#save-members')
    page.wait_for_selector('#scanner-view:not(.d-none)')
    assert page.locator('#scan-note').inner_text() == 'Byte Force: 2 members marked present.' and page.asked == []


@pytest.mark.parametrize('template', ['coordinator/scan', 'coordinator/dashboard', 'spoc/tournament_cricket',
                                      'spoc/tournament_live', 'spoc/tournament_scorer'])
def test_every_note_on_these_pages_is_one_text(template):
    """UPG-799: `.alert` is a flex row, so each thing in it that isn't its icon is a column."""
    source = (ROOT / 'templates' / f'{template}.html').read_text(encoding='utf-8')
    source = re.sub(r'{#.*?#}|{%.*?%}', '', source, flags=re.S)
    notes = re.findall(r'<div class="alert [^"]*"[^>]*>(.*?)</div>\s*(?:<|$)', source, re.S)
    assert notes
    for note in notes:
        text = re.sub(r'^\s*<i [^>]*></i>', '', note).strip()
        assert re.match(r'<(span|div)[ >]', text) and text.endswith(('</span>', '</small>', '</div>')), note


def test_a_refused_ticket_says_why_and_what_to_do_on_the_page(phone, gate):  # noqa: F811
    page = _scanner(phone, gate)
    # The number printed on the ticket and its own web address are refused, as they must be
    for typed in (gate['reg_id'], f"/ticket/{gate['reg_id']}"):
        page.fill('#manual_id', typed)
        page.press('#manual_id', 'Enter')                            # a USB scanner ends with Enter; it did nothing
        page.wait_for_selector('#refused-view:not(.d-none)')
        assert page.locator('#r_title').inner_text() == 'Not a valid ticket'
        assert "the number printed on it don't work here" in page.locator('#r_next').inner_text()
        page.click('#refused-view [data-h-click="coordinator/scan:3"]')
    gate['db'].collection('events').document(gate['event_id']).update({'entry_fee': 200})
    unpaid, token = _registration(gate, lead_name='Una Paid', payment_status='Pending')
    _scan(page, token, '#refused-view')
    assert page.locator('#r_title').inner_text() == 'Payment pending' and page.locator('#r_name').inner_text() == 'Una Paid'
    assert not page.locator('#r_by_name').is_visible()               # a name would be refused for the same reason
    assert _reg(gate, unpaid)['attendance'] == 'Pending' and page.asked == []


def test_without_a_network_the_ticket_is_kept_for_another_try(phone, gate):  # noqa: F811
    reg_id, token = _registration(gate)
    page = _scanner(phone, gate)
    page.context.set_offline(True)
    _scan(page, token, '#refused-view')
    assert page.locator('#r_title').inner_text() == 'No network' and page.locator('#r_retry').is_visible()
    page.context.set_offline(False)
    page.click('#r_retry')
    page.wait_for_selector('#attendance-view:not(.d-none)')
    assert _reg(gate, reg_id)['attendance'] == 'Present' and page.asked == []


# ── A ticket that can't be scanned ──────────────────────────────────────────

def test_the_field_says_what_it_takes(gate):  # noqa: F811
    page = gate['staff'].get(f"/coordinator/scan/{gate['event_id']}").get_data(as_text=True)
    assert 'ticket link or code' not in page.lower() and 'Ticket ID entry' not in page
    assert 'Using a USB scanner? Tap this box, then scan the QR code on the ticket.' in page
    hud = gate['staff'].get(f"/coordinator/scan-hud/{gate['event_id']}").get_data(as_text=True)
    assert 'Paste the ticket link' not in hud and 'data-find-by-name' in hud


def test_the_coordinator_finds_somebody_by_name_and_checks_them_in(phone, gate):  # noqa: F811
    reg_id, _ = _registration(gate, lead_name='Meera Bhat')
    page = _scanner(phone, gate)
    page.fill('#manual_id', reg_id)
    page.press('#manual_id', 'Enter')
    page.wait_for_selector('#refused-view:not(.d-none)')
    page.click('#r_by_name')
    page.fill('#name_q', 'meera')
    page.press('#name_q', 'Enter')
    page.get_by_role('button', name='Check in Meera Bhat').click()
    page.wait_for_selector('#attendance-view:not(.d-none)')
    assert page.locator('#t_team').inner_text() == 'Meera Bhat'
    assert page.locator('#t_status').inner_text().startswith('Checked in at')
    assert _reg(gate, reg_id)['attendance'] == 'Present'
    page.click('#next-scan')
    # Nobody by that name: the walk-in desk
    page.click('#by-name summary')
    assert page.input_value('#name_q') == ''                         # the last person's name is gone
    page.fill('#name_q', 'zzzz')
    page.click('#by-name button[type=submit]')
    desk = page.locator('#name-results a')
    desk.wait_for(timeout=5000)
    assert desk.get_attribute('href') == f"/coordinator/on_spot?event={gate['event_id']}" and page.asked == []


def test_a_volunteer_reads_whom_to_take_them_to(gate):  # noqa: F811
    helper = f"{_unique('helper')}@test.edu"
    _user(gate['db'], helper, 'Volunteer')
    gate['db'].collection('events').document(gate['event_id']).update({'staff': [
        {'name': 'Suresh Babu', 'email': gate['people']['coord_in'], 'role': 'EventCoordinator'},
        {'name': 'Hema', 'email': helper, 'role': 'Volunteer'}]})
    client = _login(gate['app'], helper, 'Volunteer')
    page = client.get(f"/coordinator/scan/{gate['event_id']}").get_data(as_text=True)
    assert "Can't scan? Take them to Suresh Babu, who can find them by name." in page
    # What the server lets a volunteer do is as it was
    assert 'id="name_q"' not in page and 'data-offline-scanner' not in page
    assert client.post('/checkin/kiosk/search', json={'query': 'a', 'event_id': gate['event_id']}).status_code != 200


def test_the_scanner_that_works_offline_is_linked_and_fits_a_phone(phone, gate):  # noqa: F811
    _registration(gate, attendance='Present')
    page = phone(gate['staff'], f"/coordinator/scan/{gate['event_id']}")
    with page.expect_navigation():
        page.click('[data-offline-scanner]')
    assert '/coordinator/scan-hud/' in page.url
    assert page.evaluate('document.documentElement.scrollWidth') <= PHONE['width']
    assert not page.locator('#entry-hud').is_visible()               # there is no entry list
    assert page.locator('#count-in').inner_text() == '1'             # it always said 0


def test_the_kiosks_check_in_button_is_not_cut_off_on_a_phone(phone, gate):  # noqa: F811
    _registration(gate, lead_name='Meera Bhat')
    page = phone(gate['staff'], f"/checkin/kiosk?event_id={gate['event_id']}")
    page.fill('#kiosk-search-input', 'meera')
    page.press('#kiosk-search-input', 'Enter')
    button = page.locator('#kiosk-results button')
    button.wait_for(timeout=8000)
    panel, box = page.locator('#kiosk-results').bounding_box(), button.bounding_box()
    assert box['x'] + box['width'] <= panel['x'] + panel['width'] and box['height'] < 60      # its words on one line
    assert page.locator('#kiosk-results .badge-status').inner_text().lower() == 'not checked in'


# ── Before and after the event's first look ─────────────────────────────────

def test_todays_event_comes_first_in_order_of_time_with_its_check_in_button(gate):  # noqa: F811
    db, me = gate['db'], gate['people']['coord_in']
    staff = [{'name': 'In', 'email': me, 'role': 'EventCoordinator'}]
    later = _create_event(gate['owner'], db, _unique('Coming Up'),
                          (datetime.date.today() + datetime.timedelta(days=3)).isoformat(), team=False)
    early = _create_event(gate['owner'], db, _unique('Early Bird'), TODAY, team=False)
    db.collection('events').document(gate['event_id']).update({'time': '14:00'})
    for event_id in (later, early):
        db.collection('events').document(event_id).update({'staff': staff, 'status': 'registration_open'})
    db.collection('events').document(early).update({'time': '09:30'})
    page = gate['staff'].get('/coordinator/dashboard').get_data(as_text=True)
    cards = {e: page[page.index(f'data-event-card="{e}"'):].split('data-event-card=', 2)[1] for e in (early, gate['event_id'], later)}
    assert list(cards) == re.findall(r'data-event-card="([^"]+)"', page)
    for event_id in (early, gate['event_id']):
        assert 'data-today' in cards[event_id]
        assert re.search(rf'href="/coordinator/scan/{event_id}"[^>]*data-scan-today', cards[event_id])
    assert 'data-today' not in cards[later] and 'data-scan-today' not in cards[later]
    menu = gate['staff'].get('/coordinator/scanner').get_data(as_text=True)
    assert menu.index(f'/coordinator/scan/{early}') < menu.index(f"/coordinator/scan/{gate['event_id']}")


def test_the_list_says_not_checked_in_and_speaks_of_the_entry_list_only_while_it_is_on(phone, gate):  # noqa: F811
    path = f"/coordinator/registrations/{gate['event_id']}"
    chips = phone(gate['staff'], path).locator('[data-reg-status]').first
    assert 'Not checked in' in chips.inner_text() and 'Pending' not in chips.inner_text()
    assert 'Not selected' not in chips.inner_text()
    gate['owner'].post(f"/coordinator/registrations/{gate['event_id']}/entry", data={'action': 'switch', 'on': '1'})
    assert 'Not selected' in phone(gate['staff'], path).locator('[data-reg-status]').first.inner_text()


# ── A volunteer's shift ─────────────────────────────────────────────────────

@pytest.fixture
def shift(gate, monkeypatch):  # noqa: F811
    """A student confirmed for today's shift, 15:00 to 17:00; at(hour) is the time of day."""
    db, email = gate['db'], f"{_unique('stu')}@test.edu"
    _user(db, email, 'Student')
    midnight = datetime.datetime.combine(datetime.date.today(), datetime.time())
    now = {'at': midnight}
    monkeypatch.setattr(sv, '_now', lambda: now['at'])
    row = sv.add_shift(db, gate['event_id'], 'Gate', 'Main gate', f'{TODAY}T15:00', f'{TODAY}T17:00', 2)
    sv.approve(db, sv.apply(db, row['id'], email, 'Pranav')['id'])
    client = _login(gate['app'], email, 'Student')

    def at(hour, path):
        now['at'] = midnight + datetime.timedelta(hours=hour)
        return client.get(path).get_data(as_text=True)
    return {'at': at, 'id': row['id'], 'scan': f"/coordinator/scan/{gate['event_id']}"}


def test_outside_the_shift_the_scanner_says_when_it_is(shift):
    early, on, late = (shift['at'](hour, shift['scan']) for hour in (9, 14.75, 18))
    assert 'Your shift has not started' in early and 'Your shift is 15:00 to 17:00.' in early
    assert 'You can scan tickets from <strong class="text-white">14:30</strong>' in early and 'id="reader"' not in early
    assert 'id="reader"' in on and 'Your shift' not in on
    assert 'Your shift is over' in late and 'id="reader"' not in late


def test_my_shifts_lead_to_the_scanner_while_the_shift_is_on(shift):
    early, on, late = (shift['at'](hour, '/volunteer') for hour in (9, 14.75, 18))
    assert 'Today, 15:00 to 17:00' in early and f'{TODAY} 15:00' not in early
    assert 'You can scan tickets from 14:30.' in early and 'data-scan-now' not in early
    assert f'href="{shift["scan"]}"' in on
    assert 'data-scan-now' not in late and 'No open shifts right now.' in late       # a shift that is over isn't offered


def test_a_shift_on_another_day_or_over_midnight_names_the_day():
    start, end = datetime.datetime(2031, 6, 1, 22), datetime.datetime(2031, 6, 2, 1)
    event = {'staff': [{'email': 'v@test.edu', 'source': 'volunteer_rota', 'shift_windows': [
        {'start': start.isoformat(), 'end': end.isoformat()},
        {'start': '2031-05-30T09:00', 'end': '2031-05-30T11:00'}]}]}
    words = sv.nearest_shift(event, 'v@test.edu', now=datetime.datetime(2031, 5, 31, 12))
    assert (words['key'], words['today'], words['opens'], words['end']) == ('before', False, '21:30', '01:00 on 2 Jun 2031')
    assert sv.nearest_shift(event, 'v@test.edu', now=datetime.datetime(2031, 6, 3))['key'] == 'over'
    assert sv.nearest_shift(event, 'somebody@test.edu') is None


# ── The judge ───────────────────────────────────────────────────────────────

def test_marks_typed_are_not_lost_and_nothing_typed_is_not_saved_without_asking(phone, marking):  # noqa: F811
    page = phone(marking['client'], f"/judge/event/{marking['event']}")
    page.locator('.btn-score-sm').first.click()
    box = page.locator('#score-Innovation')
    page.locator('#saveNextBtn').wait_for(timeout=8000)
    page.wait_for_timeout(400)                                       # Bootstrap's own window: it fades in
    page.click('#saveNextBtn')                                       # nothing entered: asked, and answered no
    page.wait_for_timeout(300)
    assert page.asked == ['No marks are entered for Team Asha. Save 0 out of 30?'] and not marking['reg'](0).get('scores')
    box.click()
    page.keyboard.type('8')
    assert box.input_value() == '8'                                  # it was 08, one tap from 80
    page.mouse.click(4, 4)                                           # beside the window
    page.wait_for_timeout(400)
    assert box.is_visible() and box.input_value() == '8'
    page.click('#scoreModal .btn-close')                             # asked, and answered no
    page.wait_for_timeout(400)
    assert page.asked[1:] == ['Close without saving these marks?'] and box.input_value() == '8'


def test_the_judge_is_told_when_every_entry_is_marked(marking_page):  # noqa: F811
    page = marking_page
    assert not page.locator('#allMarked').is_visible()
    assert 'You mark every participant' in page.content() and 'Open hall mode' not in page.content()
    for _ in range(2):
        page.locator('.btn-score-sm').first.click()
        page.fill('#score-Innovation', '7')
        page.locator('#submitScoreBtn').click()
        page.locator('#scoreModal').wait_for(state='hidden', timeout=8000)
    page.locator('#allMarked', has_text='All done').wait_for(timeout=5000)
    page.reload(wait_until='load')
    assert page.locator('#allMarked').is_visible()


# ── The scorer ──────────────────────────────────────────────────────────────

def test_one_tap_leads_to_the_toss_and_the_line_ups_until_the_match_starts(phone, league):  # noqa: F811
    d, event_id, ids = league
    m = _match(d, event_id, ids)
    path = f"/tournament/{event_id}/match/{m['id']}/score"
    page = phone(d['coord'], path)
    way = page.locator('[data-to-setup]')
    assert way.inner_text() == 'First: toss and line-ups'
    way.click()
    page.wait_for_timeout(600)
    top = page.locator('#before-start').bounding_box()['y']
    assert 0 <= top < PHONE['height'] / 2
    _started(d, event_id, m)
    assert not phone(d['coord'], path).locator('[data-to-setup]').is_visible()


# The contrast of an element's text with the first solid colour behind it
CONTRAST = """e => {
  const rgb = c => c.match(/[\\d.]+/g).map(Number);
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  let back = [255, 255, 255];
  for (let a = e; a; a = a.parentElement) { const c = rgb(getComputedStyle(a).backgroundColor);
    if (c.length === 3 || c[3] === 1) { back = c; break; } }
  const [low, high] = [lum(rgb(getComputedStyle(e).color)), lum(back)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}"""


def test_the_judges_names_and_the_scorers_steps_can_be_read_in_dark_mode(phone, marking, league):  # noqa: F811
    d, event_id, ids = league
    m = _match(d, event_id, ids)
    for client, path, places in (
            (marking['client'], f"/judge/event/{marking['event']}", ['.team-name', '.room-tag', '.btn-score-sm']),
            (d['coord'], f"/tournament/{event_id}/match/{m['id']}/score",
             ['[data-howto] li', '[data-focus-toggle]', '#before-start h3', '[data-toss-pick]', '[data-timings-now]', '.pkl-panel .pkl-player',
              '.live-views'])):
        page = phone(client, path)
        page.evaluate("localStorage.setItem('ds-theme', 'dark')")
        page.reload(wait_until='load')
        assert page.evaluate("document.documentElement.getAttribute('data-theme')") == 'dark'
        for place in places:
            assert page.locator(place).first.evaluate(CONTRAST) >= 4.5, place


def test_a_cricket_matchs_live_page_is_the_fixtures_page(league):  # noqa: F811
    """UPG-798: it said "Not started" and "Raid by raid" while runs were scored."""
    d, event_id, ids = league
    m = _match(d, event_id, ids)
    path = f"/tournament/live/{event_id}/{m['id']}"
    anyone = d['app'].test_client()
    kabaddi = anyone.get(path)
    assert kabaddi.status_code == 200 and 'data-live-board' in kabaddi.get_data(as_text=True)
    events = d['db'].collection('events').document(event_id)
    for sport in ('cricket', 'basketball', 'football'):
        t = services_sports.generate([{'id': f't{i}', 'name': f'Team {i}'} for i in range(2)], 'league', sport=sport)
        events.update({'tournament': t})
        other = f"/tournament/live/{event_id}/{t['matches'][0]['id']}"
        resp = anyone.get(other)
        assert (resp.status_code, resp.headers.get('Location')) == (302, f'/tournament/fixtures/{event_id}'), sport
        assert anyone.get(f'/tournament/live/{event_id}/nope').status_code == 404


def test_ending_an_innings_asks_first(real_app):
    from pathlib import Path
    page = (Path(__file__).resolve().parent.parent / 'templates/spoc/tournament_cricket.html').read_text(encoding='utf-8')
    assert re.search(r'data-confirm="End the first innings now\?[^"]*">End the first innings now<', page)
