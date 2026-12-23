"""
tests/test_sport_places.py — UPG-742: a chess event and an athletics meet were
published with "no ranks were given": their winners were on their own pages
only, never on the results page, in the places students see or on winner's
certificates. A chess event's places are now its final standings, and a meet's
results page names its medal winners. UPG-743: they, and a tournament's winners,
got the points for turning up and never the winner's points and badges.
"""
import datetime
import re

import pytest

import services_athletics as ath
import services_certificates as certs
import services_chess
import services_leaderboard as boards
from tests.test_athletics_chess import _final, meet_event  # noqa: F401  (fixture)
from tests.test_marks_and_totals import _text

PAST = datetime.date.today().isoformat()


def _regs(d):
    return {r.id: r.to_dict() for r in d['db'].collection('registrations').where('event_id', '==', d['event_id']).stream()}


def _put(d, **fields):
    d['db'].collection('events').document(d['event_id']).update(dict({'status': 'in_progress', 'date': PAST}, **fields))


def _now(d):
    return d['db'].collection('events').document(d['event_id']).get().to_dict()


def _tournament(ids, white_wins=True):
    """A finished three-round event the earlier registration always wins; its last game drawn or not."""
    c = services_chess.setup([{'id': i, 'name': f'P{n}', 'team': ''} for n, i in enumerate(ids)], rounds=3)
    for _ in range(3):
        c = services_chess.pair_next(c)
        for g in c['rounds'][-1]['pairings']:
            if g.get('black'):
                c = services_chess.record(c, c['rounds'][-1]['no'], g['board'],
                                          '1-0' if ids.index(g['white']) < ids.index(g['black']) else '0-1')
    return c


@pytest.fixture
def chess_event(meet_event):  # noqa: F811
    d = meet_event
    ids = [rid for rid, _ in sorted(_regs(d).items(), key=lambda x: x[1]['registered_at'])]
    for rid in ids[4:]:
        d['db'].collection('registrations').document(rid).delete()
    _put(d, event_type='sports_tournament', details={'sport': 'Chess'}, chess=_tournament(ids[:4]))
    return dict(d, ids=ids[:4])


def test_players_level_on_everything_share_the_place():
    ids = ['a', 'b', 'c', 'd']
    c = services_chess.pair_next(services_chess.setup([{'id': i, 'name': i, 'team': ''} for i in ids], rounds=1))
    assert services_chess.places(c) == {}                      # the round isn't played yet
    for g in c['rounds'][0]['pairings']:
        c = services_chess.record(c, 1, g['board'], '½-½')
    assert services_chess.places(c) == dict.fromkeys(ids, 1)
    assert services_chess.places(_tournament(ids)) == {'a': 1, 'b': 2, 'c': 3, 'd': 4}


def test_a_chess_events_places_are_its_standings(chess_event):
    d, eid = chess_event, chess_event['event_id']
    rows = boards.for_event(d['db'], eid)
    assert [(r['id'], r['rank'], r['score_text']) for r in rows] == list(
        zip(d['ids'], (1, 2, 3, 4), ('3 points', '2 points', '1 point', '0 points')))
    html = d['owner'].get(f'/spoc/results/{eid}').get_data(as_text=True)
    assert 'name="no_marks"' not in html and '3 points' in html


@pytest.mark.parametrize('press', ['/spoc/publish_results/{e}', '/coordinator/publish_results/{e}'])
def test_publishing_a_chess_event_gives_everyone_their_place(chess_event, press):
    d, eid = chess_event, chess_event['event_id']
    d['owner'].post(press.format(e=eid))
    assert _now(d)['results_published'] is True
    assert [_regs(d)[i]['final_rank'] for i in d['ids']] == [1, 2, 3, 4]
    assert certs._ranks(d['db'], eid, _now(d)) == dict(zip(d['ids'], (1, 2, 3)))     # who gets a winner's certificate
    page = d['app'].test_client().get(f'/results/{eid}')
    words = _text(page)
    assert 'no ranks were given' not in words and '1 Athlete 0' in words and '4 Athlete 3' in words
    assert f'/chess/standings/{eid}' in page.get_data(as_text=True)
    assert 'Athlete 0' in _text(d['app'].test_client().get(f"/results?q={_now(d)['title']}"))


def test_a_chess_event_with_a_round_to_go_asks_first(chess_event):
    d, eid = chess_event, chess_event['event_id']
    c = _now(d)['chess']
    games = c['rounds'][-1]['pairings']
    games[0]['result'] = ''
    _put(d, chess=c)
    html = d['owner'].get(f'/spoc/results/{eid}').get_data(as_text=True)
    assert "The last round isn&#39;t finished. Publish without places." in html and 'name="no_marks"' in html
    assert "nobody has a place yet" in _text(d['owner'].post(f'/spoc/publish_results/{eid}', follow_redirects=True))
    assert not _now(d).get('results_published')
    # published all the same, the last result then gives the places
    d['owner'].post(f'/spoc/publish_results/{eid}', data={'no_marks': 'yes'})
    assert not any(r.get('final_rank') for r in _regs(d).values())
    white_first = d['ids'].index(games[0]['white']) < d['ids'].index(games[0]['black'])
    told = _text(d['owner'].post(f'/chess/{eid}/result', data={
        'round': '3', f"board_{games[0]['board']}": '1-0' if white_first else '0-1'}, follow_redirects=True))
    assert 'The published places changed with it' in told
    assert [_regs(d)[i]['final_rank'] for i in d['ids']] == [1, 2, 3, 4]


def _meet(d, entered=True):
    ids = [rid for rid, _ in sorted(_regs(d).items(), key=lambda x: x[1]['registered_at'])]
    meet = ath.setup(ath.people_from(sorted(_regs(d).items(), key=lambda x: x[1]['registered_at'])), ['Long jump', 'Shot put'])
    for disc, order in zip(meet['disciplines'], (ids[:4], [ids[1], ids[0], ids[5]])):
        disc['rounds'] = _final([(rid, 9 - n / 10 if entered else None) for n, rid in enumerate(order)])
    return meet


def test_a_meets_results_page_names_its_medal_winners(meet_event):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    _put(d, athletics=_meet(d))
    assert 'name="no_marks"' not in d['owner'].get(f'/spoc/results/{eid}').get_data(as_text=True)
    d['owner'].post(f'/spoc/publish_results/{eid}')               # its medals are its results: nothing to tick
    assert _now(d)['results_published'] is True
    page = d['app'].test_client().get(f'/results/{eid}')
    words = _text(page)
    assert re.search(r'Long jump Gold: Athlete 0 .*Silver: Athlete 1 .*Bronze: Athlete 2', words)
    assert re.search(r'Shot put Gold: Athlete 1 .*Silver: Athlete 0 .*Bronze: Athlete 5', words)
    assert 'Athlete 3' not in words and 'no ranks were given' not in words
    assert f'/athletics/results/{eid}' in page.get_data(as_text=True)
    assert 'Long jump: Athlete 0' in _text(d['app'].test_client().get(f"/results?q={_now(d)['title']}"))


def test_a_meet_without_any_final_asks_first(meet_event):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    _put(d, athletics=_meet(d, entered=False))
    assert 'No final has its marks yet. Publish without medals.' in _text(d['owner'].get('/coordinator/dashboard'))
    assert 'there are no medals' in _text(d['owner'].post(f'/coordinator/publish_results/{eid}', follow_redirects=True))
    assert not _now(d).get('results_published')


# ── UPG-743: the winner's points and badges ──────────────────────────────────

def _ended(d):
    """Everyone turned up; the organiser ends the event: {name: (points, badge names)}."""
    from tests.test_integration_flow import _user
    regs = _regs(d)
    for rid, reg in regs.items():
        d['db'].collection('registrations').document(rid).update({'attendance': 'Present'})
        _user(d['db'], reg['lead_email'], 'Student', reg['lead_name'])
    assert d['owner'].post(f"/spoc/end_event/{d['event_id']}").status_code == 302
    out = {}
    for reg in regs.values():
        user = d['db'].collection('users').document(reg['lead_email']).get().to_dict() or {}
        out[reg['lead_name']] = (user.get('xp'), {b[1] for b in user.get('badges') or []})
    return out


@pytest.mark.parametrize('published', [False, True], ids=['not published', 'published'])
def test_a_chess_winner_gets_the_winners_points(chess_event, published):
    if published:
        chess_event['owner'].post(f"/spoc/publish_results/{chess_event['event_id']}")
    got = _ended(chess_event)
    assert [got[f'Athlete {i}'][0] for i in range(4)] == [600, 400, 300, 250]
    assert {'Event Winner', 'Sports Champion'} <= got['Athlete 0'][1] and 'Runner Up' in got['Athlete 1'][1]
    assert not any('Perfect Score' in badges for _, badges in got.values())


def test_a_meets_medal_winners_get_the_points_of_their_best_medal(meet_event):  # noqa: F811
    _put(meet_event, athletics=_meet(meet_event))
    got = _ended(meet_event)
    # gold and silver, silver and gold, bronze, no medal, no medal, bronze
    assert [got[f'Athlete {i}'][0] for i in range(6)] == [600, 600, 300, 50, 50, 300]
    assert 'Event Winner' in got['Athlete 1'][1] and 'Bronze Finish' in got['Athlete 5'][1] and not got['Athlete 3'][1]


def test_a_tournaments_winner_gets_the_winners_points(meet_event):  # noqa: F811
    import services_sports
    ids = [rid for rid, _ in sorted(_regs(meet_event).items(), key=lambda x: x[1]['registered_at'])][:4]
    t = services_sports.generate([{'id': i, 'name': i} for i in ids], 'knockout')
    for _ in range(3):                                            # two semi-finals and the final
        m = next(m for m in t['matches'] if m.get('home') and m.get('away') and not m.get('winner'))
        t = services_sports.record_result(t, m['id'], 2, 1)
    first = services_sports.podium(t)['first']
    _put(meet_event, tournament=t)
    names = {rid: r['lead_name'] for rid, r in _regs(meet_event).items()}
    got = _ended(meet_event)
    assert got[names[first]][0] == 600 and 'Event Winner' in got[names[first]][1]
    assert sorted(v[0] for v in got.values())[:6] == [50] * 6         # those who weren't in the draw
