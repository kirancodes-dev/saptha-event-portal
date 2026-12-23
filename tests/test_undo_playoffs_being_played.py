"""
tests/test_undo_playoffs_being_played.py — UPG-705: "Undo the playoffs" while a
playoff match is being played is refused, and its score is kept.
"""
import pytest

import services_live_match as live
import services_sports as sp
from tests.test_knockout_follows_groups import _enter, _post, _tour
from tests.test_pkl_mode import _ok
from tests.test_sports_tournament import cup  # noqa: F401  (the event, its people and their logins)


def _playoffs(cup, sport):  # noqa: F811
    d = dict(cup, event_id=cup['event'](['Asters', 'Bees', 'Cobras', 'Drakes'])[0])
    _post(d, '/generate', 'owner', sport=sport, format='league_knockout')
    for m in _tour(d)['matches']:
        _enter(d, m, m['home'])
    _post(d, '/playoffs', 'owner', size='2')
    d['final'] = next(m for m in _tour(d)['matches'] if m['stage'] == 'final')
    return d


def _now(d):
    return next((m for m in _tour(d)['matches'] if m['id'] == d['final']['id']), None)


def test_a_playoff_match_being_scored_keeps_the_playoffs_and_its_score(cup):  # noqa: F811
    d = _playoffs(cup, 'football')
    _post(d, f"/match/{d['final']['id']}/result", home_score=1, away_score=0, live='yes')
    assert 'data-undo-playoffs' not in _post(d, f"/match/{d['final']['id']}/postpone", 'owner')   # not offered
    page = _post(d, '/playoffs/undo', 'owner')
    assert 'M-07 is being played, so the playoffs stay: its score would be lost.' in page
    assert _now(d) and (_now(d)['status'], _now(d)['home_score']) == ('live', 1)
    _post(d, f"/match/{d['final']['id']}/clear", 'owner')              # its score taken back: it can be undone
    assert 'Playoffs undone' in _post(d, '/playoffs/undo', 'owner') and not sp.has_playoffs(_tour(d))


@pytest.fixture
def kabaddi(cup):  # noqa: F811
    d = _playoffs(cup, 'kabaddi')
    assert d['coord'].get(f"/tournament/{d['event_id']}/match/{d['final']['id']}/score").status_code == 200
    return d


def _tap(d, **what):
    return _ok(d['coord'], d['event_id'], d['final'], **what)


def test_a_kabaddi_playoff_match_on_its_scorer_counts_too(kabaddi):
    d = kabaddi
    _tap(d, op='phase', action='start')
    assert 'M-07 is being played' in _post(d, '/playoffs/undo', 'owner') and _now(d)       # at 0–0, the clock runs
    _tap(d, op='point', team='home', kind='raid', points=2)
    _tap(d, op='phase', action='pause')
    page = _post(d, '/playoffs/undo', 'owner')
    assert 'M-07 is being played' in page and 'data-undo-playoffs' not in page and _now(d)
    assert live.score(live.get(d['db'], d['event_id'], d['final']['id']))['home']['total'] == 2


def test_a_kabaddi_playoff_match_started_by_mistake_can_be_undone(kabaddi):
    d = kabaddi
    _tap(d, op='phase', action='start')
    _tap(d, op='phase', action='pause')                                # no point yet and its clock stopped
    page = _post(d, '/playoffs/undo', 'owner')
    assert 'Playoffs undone' in page and not sp.has_playoffs(_tour(d))
    assert live.get(d['db'], d['event_id'], d['final']['id']) is None
