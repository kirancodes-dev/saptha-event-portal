"""
tests/test_knockout_follows_groups.py — UPG-688: a group result corrected after
the knockout was drawn. While no knockout match has started the knockout is
drawn again by itself, on the same dates; once one has, a correction that would
change who goes through is refused, as taking the result back already was.
"""
import re

import pytest

import services_live_match as live
import services_sports as sp
from tests.test_integration_flow import _unique
from tests.test_sports_tournament import cup  # noqa: F401  (the event, its people and their logins)


def _tour(d):
    return d['db'].collection('events').document(d['event_id']).get().to_dict()['tournament']


def _ko(t):
    return [m for m in t['matches'] if m.get('stage') == 'knockout']


def _through(t):
    """The two groups' first two, by the tables as they stand."""
    return {r['id'] for _g, rows in sp.group_tables(t) for r in rows[:2]}


def _in_knockout(t):
    return {m[side] for m in _ko(t) if m['round'] == 1 for side in ('home', 'away')}


def _post(d, path, who='coord', **data):
    return d[who].post(f"/tournament/{d['event_id']}{path}", data=data, follow_redirects=True).get_data(as_text=True)


def _enter(d, m, winner, by=2, **more):
    home = m['home'] == winner
    return _post(d, f"/match/{m['id']}/result", home_score=by if home else 0, away_score=0 if home else by, **more)


@pytest.fixture
def four(cup):  # noqa: F811
    return dict(cup, event_id=cup['event'](['Asters', 'Bees', 'Cobras', 'Drakes'])[0])


@pytest.fixture
def drawn(four):
    """Two groups of two teams, both group matches played, the two winners drawn in the final."""
    d = four
    _post(d, '/generate', 'owner', sport='football', format='groups', groups='2', advance='1')
    for m in _tour(d)['matches']:
        _enter(d, m, m['home'])
    _post(d, '/knockout', 'owner')
    t = _tour(d)
    assert len(_ko(t)) == 1 and _in_knockout(t) == {m['home'] for m in t['matches'] if m['stage'] == 'group'}
    return d


def _group(d, i=0):
    return [m for m in _tour(d)['matches'] if m['stage'] == 'group'][i]


def test_a_corrected_group_result_draws_the_knockout_again_on_the_same_dates(drawn):
    d, m = drawn, _group(drawn)
    ko = _ko(_tour(d))[0]
    _post(d, f"/match/{ko['id']}/schedule", 'owner', date='2030-01-02', time='16:30', venue='Main ground')
    page = _enter(d, m, m['away'])
    assert 'Result saved.' in page and 'the knockout was drawn again' in page
    now = _ko(_tour(d))
    assert [x['id'] for x in now] == [ko['id']]
    assert m['away'] in _in_knockout(_tour(d)) and m['home'] not in _in_knockout(_tour(d))
    assert (now[0]['date'], now[0]['time'], now[0]['venue']) == ('2030-01-02', '16:30', 'Main ground')


def test_a_correction_that_changes_nobody_leaves_the_knockout_as_it_is(drawn):
    d, m = drawn, _group(drawn)
    before = _ko(_tour(d))
    page = _enter(d, m, m['home'], by=5)
    assert 'Result saved.' in page and 'drawn again' not in page and _ko(_tour(d)) == before
    ko = before[0]
    _enter(d, ko, ko['home'])                                # the knockout is played
    page = _enter(d, m, m['home'], by=1)                     # and a score can still be put right
    assert 'Result saved.' in page and _group(d)['home_score'] == 1


@pytest.mark.parametrize('started', ['played', 'live'])
@pytest.mark.parametrize('how', ['result', 'walkover', 'live again'])
def test_once_the_knockout_has_started_a_change_of_who_goes_through_is_refused(drawn, started, how):
    d, m = drawn, _group(drawn)
    ko = _ko(_tour(d))[0]
    _enter(d, ko, ko['home'], **({'live': 'yes'} if started == 'live' else {}))
    before = _tour(d)
    page = {'result': lambda: _enter(d, m, m['away']),
            'walkover': lambda: _post(d, f"/match/{m['id']}/walkover", winner=m['away']),
            'live again': lambda: _enter(d, m, m['home'], live='yes')}[how]()
    assert re.search(r'knockout was drawn from the group tables and has started', page) and 'saved.' not in page
    assert _tour(d) == before


def test_a_result_cleared_and_entered_the_other_way_changes_the_knockout_too(drawn):
    d, m = drawn, _group(drawn)
    _post(d, f"/match/{m['id']}/clear")
    assert m['home'] in _in_knockout(_tour(d))               # not known yet: the draw waits
    page = _enter(d, m, m['away'])
    assert 'the knockout was drawn again' in page and m['away'] in _in_knockout(_tour(d))
    _post(d, f"/match/{m['id']}/clear")
    page = _enter(d, m, m['away'])                           # the same teams: nothing to say
    assert 'Result saved.' in page and 'drawn again' not in page


def test_the_scorers_page_draws_the_knockout_again_too(drawn):
    d, m = drawn, _group(drawn)
    _post(d, f"/match/{m['id']}/clear")
    _post(d, f"/match/{m['id']}/live/add", side='away', n='1')
    page = _post(d, f"/match/{m['id']}/live/finish")
    assert 'Match over' in page and 'the knockout was drawn again' in page
    assert m['away'] in _in_knockout(_tour(d))


def _eight():
    """Two groups of four: the lower id wins every match, the first two of each go through."""
    t = sp.generate([{'id': f't{i}', 'name': f'Team {i}'} for i in range(8)], 'groups', sport='football')
    for m in list(t['matches']):
        t = sp.record_result(t, m['id'], *((2, 0) if m['home'] < m['away'] else (0, 2)))
    return sp.make_knockout(t)


def _between(t, a, b, a_goals, b_goals):
    m = next(m for m in t['matches'] if {m['home'], m['away']} == {a, b} and m['stage'] == 'group')
    return sp.record_result(t, m['id'], *((a_goals, b_goals) if m['home'] == a else (b_goals, a_goals)))


def test_first_and_second_changing_places_changes_who_meets_whom_until_the_knockout_starts():
    t = _eight()
    first, second = [r['id'] for r in sp.group_tables(t)[0][1][:2]]
    swapped = _between(t, first, second, 0, 1)
    after = sp.knockout_after(t, swapped)
    old, new = _ko(t), _ko(after)
    assert [m['id'] for m in new] == [m['id'] for m in old] and new[0]['home'] == second
    assert [{m['home'], m['away']} for m in new[:2]] != [{m['home'], m['away']} for m in old[:2]]
    # Once a semi-final is played the same two teams are through: the table is put right, the draw stays
    t = sp.record_result(t, old[0]['id'], 1, 0)
    swapped = _between(t, first, second, 0, 1)
    assert sp.knockout_after(t, swapped) is swapped
    assert sp.group_tables(swapped)[0][1][0]['id'] == second and _ko(swapped) == _ko(t)


def test_teams_the_spoc_changed_in_the_knockout_stay_when_the_tables_change_nobody():
    t = _eight()
    a, b = _ko(t)[:2]
    a['away'], b['away'] = b['away'], a['away']              # the organiser's own choice
    first, last = [sp.group_tables(t)[0][1][i]['id'] for i in (0, 3)]
    after = _between(t, first, last, 3, 0)
    assert sp.knockout_after(t, after) is after


def test_kabaddi_being_scored_in_the_knockout_counts_as_started(four):
    d = four
    _post(d, '/generate', 'owner', sport='kabaddi', format='groups', groups='2', advance='1')
    for m in _tour(d)['matches']:
        _enter(d, m, m['home'], by=9)
    _post(d, '/knockout', 'owner')
    ko, m = _ko(_tour(d))[0], _group(d)
    url = f"/tournament/{d['event_id']}/match/{ko['id']}/score"
    d['coord'].get(url)                                      # opened, not started: its teams may still change
    assert 'the knockout was drawn again' in _enter(d, m, m['away'], by=9)
    d['coord'].get(url)
    doc = live.get(d['db'], d['event_id'], ko['id'])
    assert {doc['home'], doc['away']} == _in_knockout(_tour(d)) and m['away'] in (doc['home'], doc['away'])
    d['coord'].post(url, json={'op': 'phase', 'action': 'start', 'tap': 'tap-1'})
    assert live.get(d['db'], d['event_id'], ko['id'])['phase'] == 'first_half'
    # Started with nothing scored: nothing would be lost, and there is nothing to clear, so it may still change
    assert 'the knockout was drawn again' in _enter(d, m, m['home'], by=9)
    _enter(d, m, m['away'], by=9)
    d['coord'].get(url)
    d['coord'].post(url, json={'op': 'phase', 'action': 'start', 'tap': 'tap-2'})
    assert d['coord'].post(url, json={'op': 'point', 'team': 'home', 'kind': 'bonus', 'tap': 'point-1'}).get_json()['ok']
    before = _tour(d)
    assert 'has started' in _enter(d, m, m['home'], by=9) and _tour(d) == before


def _swap(d, old_id):
    """Replace a team by a fifth one, which is confirmed and not in the fixtures."""
    ref = d['db'].collection('registrations').document(old_id)
    late = d['db'].collection('registrations').document()
    lead = f"{_unique('late')}@test.edu"
    late.set(dict(ref.get().to_dict(), team_name='Eagles', lead_email=lead, leadEmail=lead))
    return late.id, _post(d, f'/team/{old_id}/replace', 'owner', new_team=late.id)


def test_a_team_replaced_before_the_knockout_starts_leaves_the_organisers_own_draw(drawn):
    d = drawn
    t = _tour(d)
    ko = _ko(t)[0]
    ko['home'], ko['away'] = ko['away'], ko['home']          # changed by hand
    d['db'].collection('events').document(d['event_id']).update({'tournament': t})
    late, page = _swap(d, ko['home'])
    now = _ko(_tour(d))[0]
    assert (now['home'], now['away']) == (late, ko['away']) and 'drawn again' not in page


def test_a_team_can_be_replaced_after_the_knockout_has_started(drawn):
    d = drawn
    ko = _ko(_tour(d))[0]
    _enter(d, ko, ko['home'])
    late, page = _swap(d, ko['home'])
    t = _tour(d)
    assert _ko(t)[0]['home'] == _ko(t)[0]['winner'] == late and 'has started' not in page
    assert ko['home'] not in str(t['matches'])


# ── UPG-754: three rare ways to lose or bend a tournament ───────────────────

def test_the_knockout_isnt_drawn_again_under_a_kabaddi_match_being_scored(four):
    d = four
    _post(d, '/generate', 'owner', sport='kabaddi', format='groups', groups='2', advance='1')
    for m in _tour(d)['matches']:
        _enter(d, m, m['home'], by=9)
    _post(d, '/knockout', 'owner')
    ko = _ko(_tour(d))[0]
    url = f"/tournament/{d['event_id']}/match/{ko['id']}/score"
    d['coord'].get(url)                                      # opened, not started: it can be drawn again
    assert 'The knockout is drawn' in _post(d, '/knockout', 'owner')
    assert live.get(d['db'], d['event_id'], ko['id']) is None
    d['coord'].get(url)
    d['coord'].post(url, json={'op': 'phase', 'action': 'start', 'tap': 'tap-1'})
    assert d['coord'].post(url, json={'op': 'point', 'team': 'home', 'kind': 'bonus', 'tap': 'point-1'}).get_json()['ok']
    before, doc = _tour(d), live.get(d['db'], d['event_id'], ko['id'])
    # The page's text escapes the apostrophe
    assert re.search(r'The knockout has started; it can(&#39;|\')t be drawn again', _post(d, '/knockout', 'owner'))
    assert _tour(d) == before and live.get(d['db'], d['event_id'], ko['id']) == doc


def _own_draw(t):
    """The organiser swaps two teams of the first round."""
    a, b = _ko(t)[:2]
    a['away'], b['away'] = b['away'], a['away']
    return t


def test_a_draw_changed_by_hand_comes_back_when_the_same_teams_go_through():
    t = _own_draw(_eight())
    mine = _ko(t)
    m = next(m for m in t['matches'] if m['stage'] == 'group')
    cleared = sp.knockout_after(t, sp.clear_result(t, m['id']))
    assert _ko(cleared) == mine
    again = sp.knockout_after(cleared, sp.record_result(cleared, m['id'], m['home_score'], m['away_score']))
    assert _ko(again) == mine and 'drawn_from' not in again


def test_two_results_taken_back_keep_it_too_and_other_teams_draw_it_again():
    t = _own_draw(_eight())
    mine = _ko(t)
    first, second, third = [r['id'] for r in sp.group_tables(t)[0][1][:3]]
    games = [next(m for m in t['matches'] if m['stage'] == 'group' and {m['home'], m['away']} == {second, x})
             for x in (first, third)]
    cleared = t
    for m in games:
        cleared = sp.knockout_after(cleared, sp.clear_result(cleared, m['id']))
    same = cleared
    for m in games:
        same = sp.knockout_after(same, sp.record_result(same, m['id'], m['home_score'], m['away_score']))
    assert _ko(same) == mine
    other = sp.knockout_after(cleared, _between(cleared, second, first, 0, 1))
    other = sp.knockout_after(other, _between(other, second, third, 0, 1))         # the third goes through instead
    assert _ko(other) != mine and third in _in_knockout(other) and second not in _in_knockout(other)


def test_the_page_keeps_the_organisers_own_draw_through_a_cleared_result(drawn):
    d, m = drawn, _group(drawn)
    t = _tour(d)
    ko = _ko(t)[0]
    ko['home'], ko['away'] = ko['away'], ko['home']
    d['db'].collection('events').document(d['event_id']).update({'tournament': t})
    page = _post(d, f"/match/{m['id']}/clear")
    assert 'Result cleared' in page and 'drawn again' not in page
    page = _enter(d, m, m['home'])
    assert 'Result saved.' in page and 'drawn again' not in page
    assert (_ko(_tour(d))[0]['home'], _ko(_tour(d))[0]['away']) == (ko['home'], ko['away'])


def test_a_cricket_result_without_its_innings_is_refused(four):
    d = four
    _post(d, '/generate', 'owner', sport='cricket', format='league')
    before = _tour(d)
    m = before['matches'][0]
    page = _enter(d, m, m['home'], by=90)
    assert 'runs, wickets and overs' in page and 'Result saved.' not in page and _tour(d) == before
    overs = before['rules']['overs']
    _post(d, f"/match/{m['id']}/cricket/result", first='home', home_runs='90', home_wickets='3', home_overs=overs,
          away_runs='80', away_wickets='6', away_overs=overs)
    assert _tour(d)['matches'][0]['winner'] == m['home']
