"""
tests/test_corrected_live_result.py — UPG-695: a kabaddi match scored live and
corrected afterwards on the tournament page. The big screen, the live page and
the bracket name the same winner: the live record follows the fixtures.
"""
import io
import re

import pypdfium2
import pytest

import services_live_match as live
import services_sports as sp
from tests.test_knockout_follows_groups import _post, _tour
from tests.test_pkl_mode import _ok
from tests.test_sports_tournament import cup  # noqa: F401  (the event, its people and their logins)


@pytest.fixture
def semi(cup):  # noqa: F811
    """The first semi-final of a kabaddi knockout, its scoring page opened."""
    d = dict(cup, event_id=cup['event'](['Asters', 'Bees', 'Cobras', 'Drakes'])[0])
    _post(d, '/generate', 'owner', sport='kabaddi', format='knockout')
    d['m'] = _tour(d)['matches'][0]
    assert d['coord'].get(f"/tournament/{d['event_id']}/match/{d['m']['id']}/score").status_code == 200
    return d


def _score(d, home, away):
    """The match is played on its scorer, to the last minute of the second half."""
    _ok(d['coord'], d['event_id'], d['m'], op='phase', action='start')
    for team, points in (('home', home), ('away', away)):
        for _ in range(points):
            _ok(d['coord'], d['event_id'], d['m'], op='point', team=team, kind='raid', points=1)
    for action in ('half_time', 'second_half'):
        _ok(d['coord'], d['event_id'], d['m'], op='phase', action=action)


def _full_time(d, **more):
    return _ok(d['coord'], d['event_id'], d['m'], op='phase', action='full_time', **more)


def _said(d):
    """What the three pages say: the big screen's board, the live page's line and the bracket's winner."""
    live._cache.clear()
    anyone, m, names = d['app'].test_client(), d['m'], sp.names(_tour(d))
    body = anyone.get(f"/tournament/screen/{d['event_id']}/body").get_data(as_text=True)
    board = re.search(rf'data-screen-board="{m["id"]}">(.*?)<ol|data-screen-board="{m["id"]}">(.*)', body, re.S)
    screen = re.search(r'data-screen-result>.*?</span>\s*(.*?)</div>', board.group(0), re.S)
    page = anyone.get(f"/tournament/live/{d['event_id']}/{m['id']}").get_data(as_text=True)
    line = re.search(r'data-result-text>(.*?)</span>', page, re.S)
    fixtures = anyone.get(f"/tournament/fixtures/{d['event_id']}").get_data(as_text=True)
    slot = re.search(rf'data-bracket-match="{m["id"]}">(.*?)</small>|data-bracket-match="{m["id"]}">(.*)', fixtures, re.S)
    won = re.search(r'bracket-slot__team--won">\s*<span class="bracket-slot__name">\s*(.*?)\s*<', slot.group(0), re.S)
    state = anyone.get(f"/tournament/live/{d['event_id']}/{m['id']}/state").get_json()['state']
    return {'screen': screen.group(1) if screen else '', 'live': line.group(1), 'bracket': won.group(1) if won else '',
            'score': (state['home']['total'], state['away']['total']), 'state': state, 'names': names}


def _sheet(d):
    """The words of the match's score sheet."""
    pdf = d['app'].test_client().get(f"/tournament/live/{d['event_id']}/{d['m']['id']}/sheet.pdf")
    doc = pypdfium2.PdfDocument(io.BytesIO(pdf.data))
    return ' '.join(' '.join(page.get_textpage().get_text_range() for page in doc).split())


def test_a_correction_that_changes_the_winner_is_the_result_everywhere(semi):
    d, m = semi, semi['m']
    _score(d, 5, 2)
    _full_time(d)
    said = _said(d)
    home, away = said['names'][m['home']], said['names'][m['away']]
    assert said['bracket'] == home and said['screen'] == said['live'] == f'{home} won by 3 points (5–2)'
    assert 'Result saved.' in _post(d, f"/match/{m['id']}/result", home_score=2, away_score=5)
    said = _said(d)
    assert said['bracket'] == away
    assert said['screen'] == said['live'] == f'{away} won by 3 points (5–2)' and said['score'] == (2, 5)


def test_a_corrected_tie_breaker_names_its_new_winner(semi):
    d, m = semi, semi['m']
    _post(d, '/generate', 'owner', sport='kabaddi', format='knockout', rules='pkl12', confirm_replace='yes')
    d['m'] = m = _tour(d)['matches'][0]
    d['coord'].get(f"/tournament/{d['event_id']}/match/{m['id']}/score")
    _score(d, 1, 1)
    _full_time(d)                                                      # level: the tie-breaker's raids decide it
    for i in range(10):
        _ok(d['coord'], d['event_id'], m, op='shootout', team='home' if i % 2 == 0 else 'away',
            outcome='touch' if i % 2 == 0 else 'empty', touches=1)
    _full_time(d)
    said = _said(d)
    home, away = said['names'][m['home']], said['names'][m['away']]
    assert said['bracket'] == home and home in said['screen'] and 'Tie-breaker' in said['state']['shootout_text']
    _post(d, f"/match/{m['id']}/result", home_score=1, away_score=1, winner=m['away'], tb_way='shootout',
          tb_home=3, tb_away=4)
    said = _said(d)
    assert said['bracket'] == away and said['screen'] == said['live'] == f'{away} won the shootout 3–4 (1–1 at full time)'
    assert not said['state']['shootout_text']                          # the raids that named the other team
    assert f'{home} 3 – 4 {away} · {away} won the shootout' in _sheet(d)


def test_a_walkover_given_after_full_time_names_the_other_team_everywhere(semi):
    d, m = semi, semi['m']
    _score(d, 5, 2)
    _full_time(d)
    _post(d, f"/match/{m['id']}/walkover", winner=m['away'])
    said = _said(d)
    away = said['names'][m['away']]
    assert said['bracket'] == away and said['screen'] == said['live'] == f'{away} won by walkover'
    assert f'Result: {away} won by walkover' in _sheet(d)


def test_a_result_typed_on_the_tournament_page_ends_the_match_being_scored(semi):
    d, m = semi, semi['m']
    _score(d, 1, 0)
    _post(d, f"/match/{m['id']}/result", home_score=3, away_score=9)
    said = _said(d)
    away = said['names'][m['away']]
    assert said['state']['phase'] == 'full_time' and said['score'] == (3, 9)
    assert said['bracket'] == away and said['screen'] == said['live'] == f'{away} won by 6 points (9–3)'
    # Taken back, the match goes on from its raids
    _post(d, f"/match/{m['id']}/clear")
    assert _said(d)['score'] == (1, 0) and _said(d)['state']['phase'] == 'second_half'


def test_a_team_that_withdraws_during_its_match_loses_it_on_every_board(semi):
    d, m = semi, semi['m']
    _score(d, 1, 0)
    _post(d, f"/team/{m['home']}/withdraw", 'owner')
    said = _said(d)
    assert said['bracket'] == said['names'][m['away']] and said['live'] == f"{said['bracket']} won by walkover"


def test_the_same_result_saved_again_changes_nothing_on_the_live_page(semi):
    d, m = semi, semi['m']
    _score(d, 5, 2)
    _full_time(d)
    before = live.get(d['db'], d['event_id'], m['id'])
    _post(d, f"/match/{m['id']}/result", home_score=5, away_score=2)
    assert live.get(d['db'], d['event_id'], m['id']) == before
    # A correction long after full time doesn't bring the board back to the hall's screen
    _post(d, f"/match/{m['id']}/result", home_score=6, away_score=2)
    assert live.get(d['db'], d['event_id'], m['id'])['result']['ts'] == before['result']['ts']


def test_a_scoring_page_opened_and_never_used_doesnt_hide_the_result(semi):
    d, m = semi, semi['m']
    _post(d, f"/match/{m['id']}/result", home_score=30, away_score=24)
    page = d['app'].test_client().get(f"/tournament/live/{d['event_id']}/{m['id']}").get_data(as_text=True)
    said = re.search(r'data-result-text>(.*?)</span>', page, re.S).group(1)
    assert said == f"{sp.names(_tour(d))[m['home']]} won by 6 points (30–24)"
    assert re.search(r'data-score="home">30<', page) and 'Not started' not in page
