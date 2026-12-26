"""
tests/test_shootout_score.py — UPG-703: a tie-breaker's shootout score typed on
the tournament page has to be one the chosen winner won.
"""
import html

import pytest

import services_sports as sp
from tests.test_knockout_follows_groups import _post, _tour
from tests.test_sports_tournament import cup  # noqa: F401  (the event, its people and their logins)


@pytest.fixture
def tie(cup):  # noqa: F811
    """A kabaddi semi-final, PKL Season 12 rules, level at full time."""
    d = dict(cup, event_id=cup['event'](['Asters', 'Bees'])[0])
    _post(d, '/generate', 'owner', sport='kabaddi', format='knockout', rules='pkl12')
    d['m'] = _tour(d)['matches'][0]
    d['home'], d['away'] = (sp.names(_tour(d))[d['m'][side]] for side in ('home', 'away'))
    return d


def _save(d, home, away, winner='home', way='shootout'):
    return _post(d, f"/match/{d['m']['id']}/result", home_score=30, away_score=30, winner=d['m'][winner],
                 tb_way=way, tb_home=home, tb_away=away)


def _saved(d):
    return _tour(d)['matches'][0]


def test_a_shootout_the_winner_didnt_win_is_refused_in_words(tie):
    d = tie
    page = _save(d, 3, 5)
    assert f"The shootout score says {d['away']} won it, but {d['home']} is chosen as the winner. " \
           "Correct the score or the winner." in page
    assert _saved(d)['status'] == 'scheduled'
    assert 'A level shootout has no winner' in _save(d, 5, 5) and _saved(d)['status'] == 'scheduled'
    assert "Enter both teams' shootout scores, or leave both empty." in html.unescape(_save(d, 5, ''))
    assert _saved(d)['status'] == 'scheduled'


def test_a_shootout_the_winner_won_is_saved(tie):
    d = tie
    assert 'Result saved.' in _save(d, 5, 3)
    assert (_saved(d)['winner'], _saved(d)['tiebreak']) == (d['m']['home'], {'decided': 'shootout', 'home': 5, 'away': 3})
    assert 'Result saved.' in _save(d, 3, 5, 'away') and _saved(d)['winner'] == d['m']['away']


def test_no_shootout_score_or_another_way_is_still_fine(tie):
    d = tie
    assert 'Result saved.' in _save(d, '', '') and _saved(d)['winner'] == d['m']['home']
    assert 'Result saved.' in _save(d, 5, 5, 'away', 'golden')         # level, then the golden raid
    assert _saved(d)['winner'] == d['m']['away'] and _saved(d)['tiebreak']['decided'] == 'golden'
