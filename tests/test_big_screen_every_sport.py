"""
tests/test_big_screen_every_sport.py — the hall's big screen in every sport:
the match being played with its score, not only kabaddi's (UPG-689), and each
sport's own points tables (UPG-690).
"""
import re

import pytest

import services_big_screen as big
import services_sport_cricket as ck
import services_sport_live as lv
import services_sports as sp
from tests import headless
from tests.test_knockout_follows_groups import _post, _tour, four  # noqa: F401
from tests.test_sports_tournament import cup  # noqa: F401


@pytest.fixture(autouse=True)
def no_match_left_live(request):
    """Matches these tests leave live would fill the home page's strip, which shows eight, for the tests after them."""
    if not {'four', 'cup'} & set(request.fixturenames):
        yield
        return
    from models import db
    before = {d.id for d in db.collection('events').stream()}
    yield
    for d in db.collection('events').stream():
        if d.id not in before:
            db.collection('events').document(d.id).delete()


def _teams(n):
    return [{'id': f't{i}', 'name': f'Team {chr(65 + i)}'} for i in range(n)]


def _start(sport, fmt='league', n=4, **choices):
    t = sp.generate(_teams(n), fmt, sport=sport, rule_choices=choices or None)
    return t, t['matches'][0]['id']


def _board(t):
    [b] = big.boards(t)
    return b


def _screen(d):
    import services_live_match
    services_live_match._cache.clear()
    return d['app'].test_client().get(f"/tournament/screen/{d['event_id']}/body").get_data(as_text=True)


def _said(html):
    return ' '.join(re.sub(r'<[^>]+>', ' ', html).split())


# ── UPG-689: the match being played ──────────────────────────────────────────

def test_a_volleyball_board_shows_the_set_being_played_and_the_sets_won():
    t, mid = _start('volleyball')
    assert big.boards(t) == []                               # nothing is being played
    for _ in range(25):
        t = sp.score_point(t, mid, 'home')
    b = _board(t)                                            # between two sets
    assert (b['home']['score'], b['away']['score'], b['say']) == (0, 0, 'Set 2')
    t = sp.score_point(sp.score_point(t, mid, 'away'), mid, 'away')
    b = _board(t)
    assert b['match']['id'] == mid and b['say'] == 'Set 2' and b['line'] == 'Set 1: 25–0'
    assert (b['home']['score'], b['away']['score']) == (0, 2)
    assert (b['home']['under'], b['away']['under']) == ('Sets won: 1', 'Sets won: 0')


def test_a_cricket_board_shows_runs_wickets_overs_and_what_is_needed():
    t, mid = _start('cricket', overs=1)
    t = ck.start(t, mid, 'away')
    assert _board(t)['say'] == '1st innings'
    for runs, wicket in ((4, False), (0, True), (6, False)):
        t = ck.ball(t, mid, runs, '', wicket)
    b = _board(t)
    assert (b['away']['score'], b['away']['under']) == ('10/1', '0.3 overs')
    assert (b['home']['score'], b['home']['under']) == ('–', 'Yet to bat') and b['line'] == ''
    for _ in range(3):
        t = ck.ball(t, mid, 0)
    t = ck.ball(t, mid, 4)
    b = _board(t)
    home = sp.names(t)[b['match']['home']]
    assert b['say'] == '2nd innings' and b['home']['score'] == '4/0' and b['line'] == f'{home} need 7 from 5 balls'


@pytest.mark.parametrize('sport,unit', [('football', 'goals'), ('basketball', 'points')])
def test_a_goals_or_points_board_shows_the_score(sport, unit):
    t, mid = _start(sport)
    t = lv.add(lv.add(t, mid, 'away', 1), mid, 'away', 1)
    b = _board(t)
    assert (b['home']['score'], b['away']['score'], b['home']['under']) == (0, 2, unit.capitalize())
    assert big.boards(lv.finish(t, mid)) == []               # over: it goes to Last result


def test_the_big_screen_shows_every_match_being_played_and_then_the_last_result(four):  # noqa: F811
    d = four
    _post(d, '/generate', 'owner', sport='football', format='league')
    one, two = [m['id'] for m in _tour(d)['matches'][:2]]
    assert 'data-screen-next' in _screen(d) and 'data-screen-board' not in _screen(d)
    _post(d, f'/match/{one}/live/add', side='home', n='1')
    html = _screen(d)
    assert re.findall(r'data-screen-board="([^"]+)"', html) == [one] and 'tv-boards--many' not in html
    assert 'LIVE' in html and 'data-screen-score="home">1<' in html and 'data-screen-score="away">0<' in html
    assert 'data-screen-next' not in html
    _post(d, f'/match/{two}/live/add', side='away', n='1')
    html = _screen(d)
    assert re.findall(r'data-screen-board="([^"]+)"', html) == [one, two] and 'tv-boards--many' in html
    for mid in (one, two):
        _post(d, f'/match/{mid}/live/finish')
    html = _screen(d)
    assert 'data-screen-board' not in html and 'data-screen-last' in html and 'data-screen-next' in html


def _two_volleyball_matches(d):
    _post(d, '/generate', 'owner', sport='volleyball', format='league')
    for m in _tour(d)['matches'][:2]:
        for side in ('home', 'home', 'away'):
            _post(d, f"/match/{m['id']}/point", side=side)


def _two_long_cricket_scores(d):
    """142/6, and 136/9 in reply: as wide as a score gets."""
    _post(d, '/generate', 'owner', sport='cricket', format='league', overs='20')

    def play(t, _event):
        for m in t['matches'][:2]:
            t = ck.start(t, m['id'], 'home')
            for runs, wicket, times in ((6, False, 23), (4, False, 1), (0, True, 6)):
                for _ in range(times):
                    t = ck.ball(t, m['id'], runs, '', wicket)
            t = ck.end_innings(t, m['id'])
            for runs, wicket, times in ((6, False, 22), (4, False, 1), (0, True, 9)):
                for _ in range(times):
                    t = ck.ball(t, m['id'], runs, '', wicket)
        return t
    sp.change(d['db'], d['event_id'], play)


@pytest.mark.parametrize('size', [(1280, 720), (1920, 1080), (375, 812), (360, 640)],
                         ids=['laptop', 'hall', 'phone', 'small-phone'])
@pytest.mark.parametrize('play', [_two_volleyball_matches, _two_long_cricket_scores], ids=['volleyball', 'cricket'])
def test_two_live_matches_fit_the_hall_screen_and_a_phone(four, play, size):  # noqa: F811
    d, (width, height) = four, size
    play(d)
    p, browser = headless.chromium()
    try:
        with headless.live_server(d['app']) as server:
            page = browser.new_context(viewport={'width': width, 'height': height}).new_page()
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(server.url) else r.abort())
            page.goto(f"{server.url}/tournament/screen/{d['event_id']}")
            boards = page.evaluate("""() => [...document.querySelectorAll('[data-screen-board]')].map(b => {
              const box = b.getBoundingClientRect();
              const inks = [...b.querySelectorAll('[data-screen-score]')].map(s => {
                const r = document.createRange(); r.selectNodeContents(s); return r.getBoundingClientRect(); });
              return {right: box.right, bottom: box.bottom, inside: inks[0].left >= box.left && inks[1].right <= box.right,
                      apart: inks[0].right < inks[1].left, size: parseFloat(getComputedStyle(b.querySelector('[data-screen-score]')).fontSize)}; })""")
    finally:
        browser.close()
        p.stop()
    assert len(boards) == 2 and all(b['inside'] and b['apart'] and b['right'] <= width for b in boards), boards
    assert min(b['size'] for b in boards) >= (55 if width > 1000 else 36), boards      # readable from the back of the hall
    if width > 1000:                                                                    # both in view without scrolling
        assert max(b['bottom'] for b in boards) <= height, boards


# ── UPG-690: the points tables ───────────────────────────────────────────────

def _tables(d):
    """The screen's tables: [(title, headings, rows of cells)]."""
    page = d['app'].test_client().get(f"/tournament/screen/{d['event_id']}").get_data(as_text=True)
    cells = lambda row, tag: [_said(c) for c in re.findall(rf'<{tag}\b[^>]*>(.*?)</{tag}>', row, re.S)]   # noqa: E731
    out = []
    for panel in re.findall(r'data-screen-pool="[^"]*">(.*?)</table>', page, re.S):
        title = _said(re.search(r'<h2[^>]*>(.*?)</h2>', panel, re.S).group(1))
        head, body = panel.split('</thead>')
        out.append((title, cells(head, 'th'), [cells(r, 'td') for r in re.findall(r'<tr.*?</tr>', body, re.S)]))
    return page, out


def test_each_group_has_its_own_table_with_who_goes_through_marked(four):  # noqa: F811
    d = four
    _post(d, '/generate', 'owner', sport='football', format='groups', groups='2', advance='1')
    m = _tour(d)['matches'][0]
    _post(d, f"/match/{m['id']}/result", home_score='0', away_score='3')
    page, tables = _tables(d)
    t = _tour(d)
    assert [title for title, _h, _r in tables] == ['Group A', 'Group B']
    for (_title, _heads, rows), (_letter, want) in zip(tables, sp.group_tables(t)):
        assert [r[1] for r in rows] == [w['name'] for w in want] and len(rows) == 2
    assert page.count('class="tv-through"') == 2                          # one from each group


@pytest.mark.parametrize('sport,heads', [
    ('football', ['P', 'W', 'D', 'L', 'GD', 'Pts']),
    ('kabaddi', ['P', 'W', 'T', 'L', 'SD', 'Pts']),
    ('volleyball', ['P', 'W', 'L', 'Set ratio', 'Pt ratio', 'Pts']),
    ('cricket', ['P', 'W', 'D', 'L', 'NRR', 'Pts']),
])
def test_the_columns_are_the_sports_own_and_the_ones_the_key_under_them_explains(four, sport, heads):  # noqa: F811
    d = four
    _post(d, '/generate', 'owner', sport=sport, format='league', overs='1')
    m = _tour(d)['matches'][0]
    if sport == 'volleyball':
        for _ in range(50):
            _post(d, f"/match/{m['id']}/point", side='home')
    elif sport == 'cricket':
        def play(t, _event):
            t = ck.start(t, m['id'], 'home')
            for runs in (6, 6, 0, 0, 0, 0) + (1, 0, 0, 0, 0, 0):
                t = ck.ball(t, m['id'], runs)
            return t
        sp.change(d['db'], d['event_id'], play)
    else:
        _post(d, f"/match/{m['id']}/result", home_score='5', away_score='2')
    t = _tour(d)
    assert t['matches'][0]['status'] == 'played'
    _page, [(title, shown, rows)] = _tables(d)
    assert title == 'Points table' and shown == ['#', 'Team'] + heads
    assert heads == [letter for letter, _meaning in sp.table_key(t)['letters']]
    first, last = sp.standings(t)[0], sp.standings(t)[-1]
    diff = {'football': ['3'], 'kabaddi': ['3'], 'cricket': [first.get('nrr_show')],
            'volleyball': [str(first.get('set_ratio')), str(first.get('point_ratio'))]}[sport]
    level = [] if sport == 'volleyball' else ['0']
    assert rows[0] == ['1', first['name'], '1', '1', *level, '0', *diff, str(first['points'])]
    assert rows[-1][1:5] == [last['name'], '1', '0', '0' if level else '1']


def test_a_plain_knockout_has_no_points_table(four):  # noqa: F811
    d = four
    for sport in ('football', 'kabaddi'):
        _post(d, '/generate', 'owner', sport=sport, format='knockout', confirm_replace='yes')
        assert _tour(d)['sport'].lower() == sport
        page, tables = _tables(d)
        assert tables == [] and 'data-table-key' not in page and 'data-bracket' in page, sport


def test_no_filter_box_is_put_on_the_big_screen(cup):  # noqa: F811
    """A list of eight or more gets a "Type to filter" box; a screen in a hall has nobody to type in it."""
    d = dict(cup, event_id=cup['event']([f'Team {x}' for x in 'ABCDEFGHI'])[0])
    _post(d, '/generate', 'owner', sport='football', format='league')
    p, browser = headless.chromium()
    try:
        with headless.live_server(d['app']) as server:
            page = browser.new_context(viewport={'width': 1280, 'height': 720}).new_page()
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(server.url) else r.abort())
            page.goto(f"{server.url}/tournament/screen/{d['event_id']}", wait_until='load')
            assert page.locator('.tv-table tbody tr').count() == 9 and page.locator('.tv-right input').count() == 0
    finally:
        browser.close()
        p.stop()


@pytest.mark.parametrize('size', [(1280, 720), (375, 812), (360, 640)], ids=['laptop', 'phone', 'small-phone'])
def test_the_tables_fit_with_a_long_team_name_and_a_knockout_takes_the_whole_width(cup, size):  # noqa: F811
    d = dict(cup, event_id=cup['event'](['Chanakya Institute of Technology A', 'Hoysala Tigers', 'Kaveri', 'Tunga'])[0])
    p, browser = headless.chromium()
    try:
        with headless.live_server(d['app']) as server:
            page = browser.new_context(viewport={'width': size[0], 'height': size[1]}).new_page()
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(server.url) else r.abort())
            _post(d, '/generate', 'owner', sport='volleyball', format='groups', groups='2', advance='1')
            for live in (False, True):
                if live:
                    _post(d, f"/match/{_tour(d)['matches'][0]['id']}/point", side='home')
                page.goto(f"{server.url}/tournament/screen/{d['event_id']}", wait_until='load')
                assert page.locator('[data-screen-board]').count() == int(live)
                cut = page.evaluate("""() => [...document.querySelectorAll('.tv-table')].map(t => {
                  const panel = t.closest('.tv-panel').getBoundingClientRect(), table = t.getBoundingClientRect();
                  return [Math.round(table.right - panel.right), Math.round(panel.right - innerWidth)]; })""")
                assert len(cut) == 2 and all(a <= 0 and b <= 0 for a, b in cut), (live, cut)
            _post(d, '/generate', 'owner', sport='football', format='knockout', confirm_replace='yes')
            page.goto(f"{server.url}/tournament/screen/{d['event_id']}", wait_until='load')
            grid, bracket = (page.locator(x).bounding_box()['width'] for x in ('.tv-grid', '.tv-bracket'))
            assert bracket >= grid - 2                                    # no empty strip where the tables would be
    finally:
        browser.close()
        p.stop()
