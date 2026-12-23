"""
tests/test_withdrawn_before_the_draw.py — UPG-725: a team that pulls out after
the group (or league) matches but before the knockout is drawn. It isn't drawn
as if it plays: its opponent gets the walkover, and the organiser is told.
"""
import pytest

import services_sports as sp
from tests.test_knockout_follows_groups import _enter, _ko, _post, _tour
from tests.test_sports_tournament import cup  # noqa: F401  (the event, its people and their logins)

NAMES = ['Asters', 'Bees', 'Cobras', 'Drakes', 'Eagles', 'Foxes', 'Gulls', 'Hawks']


@pytest.fixture
def groups(cup):  # noqa: F811
    """Two groups of four, two of each going through, every group match over: the better seed won."""
    d = dict(cup)
    d['event_id'], ids = cup['event'](NAMES)
    _post(d, '/generate', 'owner', sport='football', format='groups', groups='2', advance='2')
    for m in _tour(d)['matches']:
        _enter(d, m, min(m['home'], m['away'], key=list(ids.values()).index))
    return d


@pytest.fixture
def league(cup):  # noqa: F811
    """A league of four, every match over."""
    d = dict(cup)
    d['event_id'], ids = cup['event'](NAMES[:4])
    _post(d, '/generate', 'owner', sport='football', format='league_knockout')
    for m in _tour(d)['matches']:
        _enter(d, m, min(m['home'], m['away'], key=list(ids.values()).index))
    return d


def _of(t, team):
    """The knockout match the team is in first."""
    return next(m for m in t['matches'] if sp.knockout_match(t, m) and team in (m['home'], m['away']))


def _other(m, team):
    return m['away'] if m['home'] == team else m['home']


def test_a_team_that_withdrew_after_the_groups_gives_its_opponent_a_walkover(groups):
    d = groups
    first = sp.qualifiers_slots(_tour(d))[0]
    _post(d, f'/team/{first}/withdraw', 'owner')
    page = _post(d, '/knockout', 'owner')
    t = _tour(d)
    m = _of(t, first)
    other = _other(m, first)
    assert (m['status'], m['winner'], m.get('walkover'), m['home_score']) == ('played', other, True, None)
    final = sp._find(t['matches'], m['next'])
    assert final[m['next_side']] == other and final['status'] == 'scheduled'
    names = sp.names(t)
    assert f"{names[first]} withdrew, so {names[other]} get a walkover in {sp.match_no(m)}." in page
    assert [x['status'] for x in _ko(t)].count('scheduled') == 2         # the other semi-final and the final


def test_that_walkover_does_not_count_as_a_knockout_that_has_started(groups):
    d = groups
    first = sp.qualifiers_slots(_tour(d))[0]
    _post(d, f'/team/{first}/withdraw', 'owner')
    _post(d, '/knockout', 'owner')
    assert 'has started' not in _post(d, '/knockout', 'owner')           # it can be drawn again
    assert _of(_tour(d), first)['walkover']
    # A corrected group result still draws it again, and gives the walkover again
    letter = next(k for k, teams in _tour(d)['groups'].items() if first not in teams)
    before = [r['id'] for r in sp.standings(_tour(d), letter)]
    m = next(x for x in _tour(d)['matches'] if {x['home'], x['away']} == {before[1], before[2]})
    page = _enter(d, m, before[2])
    t = _tour(d)
    assert 'the knockout was drawn again' in page
    assert _of(t, before[2]) and not any(before[1] in (x['home'], x['away']) for x in _ko(t))
    assert _of(t, first)['walkover'] and _of(t, first)['winner'] == _other(_of(t, first), first)


def test_once_another_knockout_match_is_played_it_has_started(groups):
    d = groups
    first = sp.qualifiers_slots(_tour(d))[0]
    _post(d, f'/team/{first}/withdraw', 'owner')
    _post(d, '/knockout', 'owner')
    semi = next(m for m in _ko(_tour(d)) if m['status'] == 'scheduled' and m['home'] and m['away'])
    _enter(d, semi, semi['home'])
    assert 'The knockout has started' in _post(d, '/knockout', 'owner').replace('&#39;', "'")


def test_a_team_that_withdrew_after_the_league_gives_a_walkover_in_the_playoffs(league):
    d = league
    top = sp.standings(_tour(d))[0]['id']
    _post(d, f'/team/{top}/withdraw', 'owner')
    page = _post(d, '/playoffs', 'owner', size='4')
    t = _tour(d)
    m, names = _of(t, top), sp.names(_tour(d))
    other = _other(m, top)
    assert m['walkover'] and m['winner'] == other
    assert f"{names[top]} withdrew, so {names[other]} get a walkover in {sp.match_no(m)}." in page
    assert 'data-undo-playoffs' in page                                  # nothing was played: they can still be undone
    assert 'Playoffs undone' in _post(d, '/playoffs/undo', 'owner') and not sp.has_playoffs(_tour(d))


def test_a_team_brought_back_plays_once_its_walkover_is_cleared(groups):
    d = groups
    first = sp.qualifiers_slots(_tour(d))[0]
    _post(d, f'/team/{first}/withdraw', 'owner')
    _post(d, '/knockout', 'owner')
    _post(d, f'/team/{first}/reinstate', 'owner')
    m = _of(_tour(d), first)
    _post(d, f"/match/{m['id']}/clear", 'owner')
    m = _of(_tour(d), first)
    assert m['status'] == 'scheduled' and not m.get('walkover') and not m['winner']


def test_nothing_is_said_when_nobody_withdrew(groups):
    page = _post(groups, '/knockout', 'owner')
    assert 'The knockout is drawn from the group tables.' in page and 'withdrew, so' not in page
    assert not any(m.get('walkover') for m in _ko(_tour(groups)))
