"""
tests/test_chess_athletics_phone.py — the chess and athletics pages on a small
phone. UPG-726: an athlete's time and status boxes are on the screen, full size,
with the whole time in view. UPG-727: the points show without a swipe, and the
organiser's chess page opens with what to do next.
"""
import re

import pytest

from tests.headless import chromium, live_server
from tests.test_athletics_chess import _ev, meet_event  # noqa: F401  (an event of ten, its people and their logins)
from tests.test_phone_journey import _login_in_browser

NAMES = ['Raghavendra Kulkarni', 'Priya Venkataraman', 'Anjali Deshpande', 'Mohammed Irfan Shaikh', 'Kavya R',
         'Soumya Hiremath', 'Vishwanath Patil', 'Deepika Suresh', 'Ganesh', 'Tejaswini Kulkarni']
WIDTHS = [360, 390]
# Every cell of a table's last column that ends outside the box the table is in
OUTSIDE = """sel => [...document.querySelectorAll(sel)].flatMap(t => {
    const box = (t.closest('.table-responsive') || t.closest('form')).getBoundingClientRect().right;
    return [...t.rows].map(r => r.cells[r.cells.length - 1]).filter(c => c.getBoundingClientRect().right > box + 1)
        .map(c => c.innerText); })"""


@pytest.fixture
def named(meet_event):  # noqa: F811
    """The ten with real names and a long department."""
    d = meet_event
    regs = d['db'].collection('registrations')
    for snap, name in zip(list(regs.where('event_id', '==', d['event_id']).stream()), NAMES):
        regs.document(snap.id).update({'lead_name': name, 'department': 'Computer Science and Engineering'})
    return d


@pytest.fixture
def browse(named):
    d = named
    spoc = _ev(d)['spoc_id']
    p, browser = chromium()
    try:
        with live_server(d['app']) as server:
            def page(width, path, signed_in=True):
                shown = browser.new_page(viewport={'width': width, 'height': 740})
                if signed_in:
                    _login_in_browser(shown, server.url, spoc, 'ClubSPOC')
                shown.goto(server.url + path, wait_until='load')
                return shown
            yield page
    finally:
        browser.close()
        p.stop()


def _heats(d):
    eid = d['event_id']
    d['owner'].post(f'/athletics/{eid}/setup', data={'events': '1500 m, Long jump'})
    d['owner'].post(f'/athletics/{eid}/d1/settings', data={'lanes': '8', 'advance_place': '2', 'advance_time': '0'})
    d['owner'].post(f'/athletics/{eid}/d1/draw')
    for h in _ev(d)['athletics']['disciplines'][0]['rounds'][0]['heats']:
        ids = [e['id'] for e in h['entries']]
        d['owner'].post(f"/athletics/{eid}/d1/0/{h['no']}/marks", data=dict(
            {'athlete': ids}, **{f'mark_{x}': f'4:1{i}.6{i}4' for i, x in enumerate(ids)}))


def _chess(d, rounds=2):
    d['owner'].post(f"/chess/{d['event_id']}/setup", data={'rounds': rounds})


def _pair(d):
    d['owner'].post(f"/chess/{d['event_id']}/pair")


def _enter(d):
    rnd = _ev(d)['chess']['rounds'][-1]
    d['owner'].post(f"/chess/{d['event_id']}/result", data=dict(
        {'round': rnd['no']}, **{f"board_{g['board']}": '1-0' for g in rnd['pairings'] if g['black']}))


@pytest.mark.parametrize('width', WIDTHS)
def test_every_time_and_status_box_is_on_the_screen_with_the_whole_time_in_view(named, browse, width):
    _heats(named)
    page = browse(width, f"/athletics/{named['event_id']}")
    boxes = page.evaluate("""() => [...document.querySelectorAll('[name^=mark_], [name^=status_]')].map(x => {
        const r = x.getBoundingClientRect(), form = x.closest('form').getBoundingClientRect();
        return {says: x.value, left: r.left - form.left, over: r.right - form.right, tall: r.height, wide: r.width,
                cut: x.tagName === 'INPUT' && x.scrollWidth > x.clientWidth}; })""")
    assert len(boxes) == 20
    assert all(b['left'] >= 0 and b['over'] <= 0 for b in boxes), boxes
    assert all(b['tall'] >= 40 and b['wide'] >= 70 for b in boxes), boxes
    assert not [b['says'] for b in boxes if b['cut']]
    # Typed and saved on the phone
    first = page.locator('[name^=mark_]').first
    first.fill('4:09.987')
    with page.expect_navigation():
        page.locator('form[action*="/marks"] button').first.click()
    assert page.locator('[name^=mark_]').first.input_value() == '4:09.987'


@pytest.mark.parametrize('width', WIDTHS)
def test_marks_points_and_results_show_without_a_swipe(named, browse, width):
    d = named
    _heats(d)
    _chess(d)
    _pair(d)
    _enter(d)
    _pair(d)
    for path, tables in ((f"/athletics/results/{d['event_id']}", 2), (f"/chess/standings/{d['event_id']}", 3)):
        page = browse(width, path, signed_in=False)
        assert page.locator('main table').count() == tables
        assert page.evaluate(OUTSIDE, 'main table') == [], path
    shown = page.locator('[data-chess-standings] tbody tr').first.inner_text()
    assert re.search(r'Won 1, drawn 0, lost 0', shown), shown           # nothing is lost with the four columns
    page = browse(width, f"/chess/{d['event_id']}")
    assert page.evaluate(OUTSIDE, 'main table') == []
    assert page.evaluate("""() => [...document.querySelectorAll('[name^=board_]')].filter(x => {
        const r = x.getBoundingClientRect(); return r.right > innerWidth - 16 || r.width < 150 || r.height < 40; }).length""") == 0


def test_a_wide_screen_keeps_every_column(named, browse):
    _chess(named)
    _pair(named)
    page = browse(1280, f"/chess/standings/{named['event_id']}", signed_in=False)
    heads = page.locator('[data-chess-standings] thead th:visible').all_inner_texts()
    assert [h.strip().upper() for h in heads] == ['#', 'PLAYER', 'P', 'W', 'D', 'L', 'BU', 'SB', 'POINTS']
    assert not page.get_by_text('Won 0, drawn 0, lost 0').first.is_visible()


def test_the_organisers_chess_page_opens_with_what_to_do_next(named):
    d = named

    def cards():
        html = d['owner'].get(f"/chess/{d['event_id']}").get_data(as_text=True)
        return re.findall(r'id="(pair|standings|players|round-\d+|setup)"', html)
    _chess(d)
    assert cards() == ['pair', 'players', 'setup']                       # no table of zeros before a game
    _pair(d)
    assert cards() == ['round-1', 'pair', 'standings', 'setup']          # results to enter
    _enter(d)
    assert cards() == ['pair', 'standings', 'round-1', 'setup']          # the next round to pair
    _pair(d)
    assert cards() == ['round-2', 'pair', 'standings', 'round-1', 'setup']
    _enter(d)
    assert cards() == ['standings', 'round-2', 'round-1', 'setup']       # finished: who won
    assert 'Winner:' in d['owner'].get(f"/chess/{d['event_id']}").get_data(as_text=True)
