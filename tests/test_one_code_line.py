"""
tests/test_one_code_line.py — UPG-567: the live code and this branch joined.

Each sport opens its own scorer and is kept by its own engine: a Kabaddi match
raid by raid in services_live_match (the live_matches collection), football and
cricket on the generic scorers (services_sport_live, services_sport_cricket),
which keep the match inside the tournament. Neither accepts the other's taps.
And the review names each item once.
"""
import re

import pytest

import services_live_match as live
import services_sport_live as lv
import services_sports as sp
from tests.test_live_match import _tap
from tests.test_sports_tournament import _t, cup  # noqa: F401


def _match(d, sport):
    event_id, ids = d['event'](['Hawks', 'Owls', 'Kites', 'Crows'])
    d['db'].collection('events').document(event_id).update({'details': {'sport': sport, 'format': 'Knockout'}})
    d['owner'].post(f'/tournament/{event_id}/generate', data={'format': 'knockout', 'sport': sport.lower()})
    return event_id, [m for m in _t(d, event_id)['matches'] if m['round'] == 1][0]['id']


@pytest.fixture(autouse=True)
def _nothing_left_live(real_app):
    """The home page counts live matches, so these tests take theirs away again."""
    db = real_app[1]
    before = {e.id for e in db.collection('events').stream()}
    yield
    for e in db.collection('events').stream():
        if e.id not in before:
            db.collection('events').document(e.id).delete()


def _find(d, event_id, match_id):
    return sp._find(_t(d, event_id)['matches'], match_id)


def test_kabaddi_is_scored_raid_by_raid(cup):  # noqa: F811
    d = cup
    event_id, mid = _match(d, 'Kabaddi')
    base = f'/tournament/{event_id}/match/{mid}'
    assert f'href="{base}/score"' in d['owner'].get(f'/tournament/{event_id}').get_data(as_text=True)
    page = d['coord'].get(f'{base}/score')
    assert page.status_code == 200 and 'Super tackle +2' in page.get_data(as_text=True)
    assert _tap(d['coord'], event_id, mid, op='phase', action='start')[0] == 200
    status, data = _tap(d['coord'], event_id, mid, op='point', team='home', kind='raid', points=2)
    assert status == 200 and data['state']['home']['total'] == 2
    assert [e['kind'] for e in live.get(d['db'], event_id, mid)['log'] if e.get('points')] == ['raid']

    # The generic scorer sends it back, and its tap changes nothing
    assert d['coord'].get(f'{base}/live').headers['Location'].endswith(f'{base}/score')
    d['coord'].post(f'{base}/live/add', data={'side': 'home', 'n': '3'})
    m = _find(d, event_id, mid)
    assert m['status'] != 'live' and not m.get('log') and m.get('home_score') is None
    with pytest.raises(sp.TournamentError, match='raid by raid'):
        lv.add(_t(d, event_id), mid, 'home', 1)


def test_football_keeps_the_generic_scorer(cup):  # noqa: F811
    d = cup
    event_id, mid = _match(d, 'Football')
    base = f'/tournament/{event_id}/match/{mid}'
    assert f'href="{base}/live"' in d['owner'].get(f'/tournament/{event_id}').get_data(as_text=True)
    assert d['coord'].get(f'{base}/score').headers['Location'].endswith(f'{base}/live')
    assert d['coord'].get(f'{base}/live').status_code == 200
    d['coord'].post(f'{base}/live/add', data={'side': 'home', 'n': '1'})
    m = _find(d, event_id, mid)
    assert (m['status'], m['home_score'], m['away_score']) == ('live', 1, 0)
    # Nothing was kept in Kabaddi's records, and a raid is refused
    assert live.get(d['db'], event_id, mid) is None
    assert _tap(d['coord'], event_id, mid, op='point', team='home', kind='raid', points=2)[0] == 409
    assert _find(d, event_id, mid)['home_score'] == 1 and live.get(d['db'], event_id, mid) is None


def test_cricket_keeps_its_ball_by_ball_scorer(cup):  # noqa: F811
    d = cup
    event_id, mid = _match(d, 'Cricket')
    base = f'/tournament/{event_id}/match/{mid}'
    page = d['coord'].get(f'{base}/live')
    assert page.status_code == 200 and 'cricket/start' in page.get_data(as_text=True)
    d['coord'].post(f'{base}/cricket/start', data={'first': 'home'})
    d['coord'].post(f'{base}/cricket/ball', data={'runs': '4'})
    m = _find(d, event_id, mid)
    assert m['status'] == 'live' and len(m['cricket']['log']) == 1
    assert live.get(d['db'], event_id, mid) is None


def test_the_review_names_each_item_once():
    review = open('docs/FEATURE_REVIEW.md', encoding='utf-8').read()
    archive = open('docs/archive/FEATURE_REVIEW_DONE.md', encoding='utf-8').read()
    index = re.findall(r'^\| ((?:UPG|BLK)-\d+) \| ([^|]*?) \|', review[:review.index('## Open items')], re.M)
    assert len(index) == len({k for k, _ in index}), "an ID has two rows"
    for text in (review, archive):
        items = re.findall(r'^#### ((?:UPG|BLK)-\d+)', text, re.M)
        assert len(items) == len(set(items)), "an ID names two items"
        assert not {k for k in items} - {k for k, _ in index}, "an item has no row in the index"
    # The old numbers of this branch's items, for older commits and pull requests
    table = archive[archive.index('## 10. Item numbers changed'):]
    pairs = re.findall(r'^\| (UPG-\d+) \| (UPG-\d+) \|', table, re.M)
    assert len(pairs) == 29 and ('UPG-266', 'UPG-589') in pairs and ('UPG-300', 'UPG-617') in pairs
    assert {new for _, new in pairs} <= {k for k, _ in index}
