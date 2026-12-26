"""
tests/test_tournament_screens_tidy.py — UPG-620: the public tournament pages
show no empty box, say "LIVE" only while a match is on, write dates the way the
rest of the site does, and fit a phone.
"""
import re

import services_live_match as live
from tests.headless import chromium, live_server
from tests.test_kabaddi_premier_league import league  # noqa: F401
from tests.test_lineups_and_players import _match, _started
from tests.test_sports_tournament import cup  # noqa: F401


def _page(d, path):
    live._cache.clear()
    return d['app'].test_client().get(path).get_data(as_text=True)


def test_no_empty_box_where_there_is_no_last_result_or_knockout(league, monkeypatch):  # noqa: F811
    import services_sports
    d, event_id, ids = league
    _match(d, event_id, ids)
    screen = _page(d, f'/tournament/screen/{event_id}')
    assert 'data-screen-next' in screen and 'data-screen-last' not in screen and 'Last result' not in screen
    assert 'tv-bracket' in screen and 'data-bracket' in screen          # this league has a knockout
    monkeypatch.setattr(services_sports, 'bracket', lambda *a, **k: None)
    plain = _page(d, f'/tournament/screen/{event_id}')
    assert 'data-screen-next' in plain and 'tv-bracket' not in plain


def _live_words(page):
    return [m for m in re.findall(r'<span class="live-(?:dot|views__live)"([^>]*)>LIVE</span>', page) if 'hidden' not in m]


def test_a_match_says_when_it_starts_and_live_only_while_it_is_on(league):  # noqa: F811
    d, event_id, ids = league
    m = _match(d, event_id, ids)
    ref = d['db'].collection('events').document(event_id)
    t = ref.get().to_dict()['tournament']
    for x in t['matches']:
        if x['id'] == m['id']:
            x.update(date='2026-12-26', time='16:30')
    ref.update({'tournament': t})
    path = f"/tournament/live/{event_id}/{m['id']}"
    before = _page(d, path)
    assert 'watching' in before and _live_words(before) == []
    assert re.search(r'data-starts\s*>Starts Sat 26 Dec', before), re.findall(r'data-starts[^<]*<', before)
    _started(d, event_id, m)
    during = _page(d, path)
    assert len(_live_words(during)) == 2 and re.search(r'data-starts hidden', during)


def test_the_dates_read_like_the_rest_of_the_site(league):  # noqa: F811
    d, event_id, ids = league
    _match(d, event_id, ids)
    ref = d['db'].collection('events').document(event_id)
    ref.update({'date': '2026-12-22', 'end_date': '2026-12-22'})
    fixtures = _page(d, f'/tournament/fixtures/{event_id}')
    assert '22 Dec 2026' in fixtures and '</i> 2026-12-22' not in fixtures
    ref.update({'status': 'completed', 'results_published': True, 'winners': [{'rank': 1, 'team_name': 'Vajra'}]})
    results = _page(d, '/results')
    card = results[results.index(f'/results/{event_id}'):][:900]
    assert '22 Dec 2026' in card and '2026-12-22' not in card


def test_every_column_of_the_points_table_shows_on_a_phone(league):  # noqa: F811
    d, event_id, ids = league
    _match(d, event_id, ids)
    live._cache.clear()
    p, browser = chromium()
    try:
        with live_server(d['app']) as server:
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.goto(f'{server.url}/tournament/fixtures/{event_id}')
            wide = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
            assert page.evaluate(wide) <= 0
            tables = page.evaluate("""() => [...document.querySelectorAll('.points-table')].map(t => ({
                box: t.closest('.table-responsive').getBoundingClientRect().right,
                last: t.querySelector('th:last-child').getBoundingClientRect().right, says: t.querySelector('th:last-child').innerText}))""")
            assert tables and all(t['last'] <= t['box'] + 1 and t['says'].lower() == 'pts' for t in tables), tables
    finally:
        browser.close()
        p.stop()
