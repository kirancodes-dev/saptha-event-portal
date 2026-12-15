"""
tests/test_sports_live_cricket.py — UPG-296 (live scoring for goals and
points sports) and UPG-297 (cricket: innings, results the cricket way, a
ball-by-ball scorer, super overs and net run rate).
"""
import datetime

import pytest

import services_sport_cricket as ck
import services_sport_live as lv
import services_sport_rules as rules_mod
import services_sports as sp
from tests.test_integration_flow import _create_event, _login, _unique, _user


def _teams(n):
    return [{'id': f't{i}', 'name': f'Team {chr(65 + i)}'} for i in range(n)]


def _m(t, mid):
    return sp._find(t['matches'], mid)


# ── UPG-296: live scoring for goals and points sports ──────────────────────

def test_a_football_goal_is_plus_one_and_undo_takes_back_the_last_tap():
    t = sp.generate(_teams(2), 'league', sport='football')
    mid = t['matches'][0]['id']
    t = lv.add(t, mid, 'home', 1)
    t = lv.add(t, mid, 'away', 1)
    t = lv.add(t, mid, 'home', 1)
    assert (_m(t, mid)['home_score'], _m(t, mid)['away_score'], _m(t, mid)['status']) == (2, 1, 'live')
    t = lv.undo(t, mid)
    assert (_m(t, mid)['home_score'], _m(t, mid)['away_score']) == (1, 1)
    with pytest.raises(sp.TournamentError):
        lv.add(t, mid, 'home', 2)                    # football has no 2-goal tap
    t = lv.undo(lv.undo(t, mid), mid)
    assert _m(t, mid)['status'] == 'scheduled' and _m(t, mid)['home_score'] is None


def test_basketball_and_kabaddi_score_in_ones_twos_and_threes():
    for sport in ('basketball', 'kabaddi'):
        assert rules_mod.increments(rules_mod.rules_for(sport)) == (1, 2, 3)
    t = sp.generate(_teams(2), 'league', sport='basketball')
    mid = t['matches'][0]['id']
    for n in (3, 2, 1):
        t = lv.add(t, mid, 'away', n)
    assert _m(t, mid)['away_score'] == 6
    with pytest.raises(sp.TournamentError):
        lv.add(t, mid, 'away', 4)


def test_ending_a_live_match_saves_it_and_moves_the_knockout_winner_on():
    t = sp.generate(_teams(4), 'knockout', sport='football')
    semi, final = t['matches'][0]['id'], t['matches'][2]['id']
    t = lv.add(t, semi, 'home', 1)
    t = lv.add(t, semi, 'away', 1)
    with pytest.raises(sp.TournamentError):
        lv.finish(t, semi)                           # level: who won the penalties?
    t = lv.finish(t, semi, winner=_m(t, semi)['away'])
    assert _m(t, semi)['status'] == 'played' and _m(t, final)['home'] == _m(t, semi)['away']
    with pytest.raises(sp.TournamentError):
        lv.add(t, semi, 'home', 1)                   # finished: correct it in the result form


def test_a_basketball_league_match_cant_end_level_and_a_sets_sport_has_its_own_scorer():
    t = sp.generate(_teams(2), 'league', sport='basketball')
    mid = t['matches'][0]['id']
    t = lv.add(lv.add(t, mid, 'home', 2), mid, 'away', 2)
    with pytest.raises(sp.TournamentError):
        lv.finish(t, mid)
    v = sp.generate(_teams(2), 'league', sport='volleyball')
    with pytest.raises(sp.TournamentError):
        lv.add(v, v['matches'][0]['id'], 'home', 1)


def test_a_league_football_draw_is_shared_in_the_table():
    t = sp.generate(_teams(2), 'league', sport='football')
    mid = t['matches'][0]['id']
    t = lv.finish(lv.add(lv.add(t, mid, 'home', 1), mid, 'away', 1), mid)
    rows = sp.standings(t)
    assert [r['points'] for r in rows] == [1, 1] and all(r['drawn'] == 1 for r in rows)


# ── UPG-297: cricket ───────────────────────────────────────────────────────

CR = rules_mod.rules_for('cricket')


def test_cricket_defaults_to_ten_overs_and_ten_wickets_and_takes_other_lengths():
    assert (CR['overs'], CR['wickets'], CR['scoring']) == (10, 10, 'cricket')
    t20 = rules_mod.rules_for('cricket', {'overs': '20'})
    assert t20['overs'] == 20
    with pytest.raises(rules_mod.RulesError):
        rules_mod.rules_for('cricket', {'overs': '60'})


@pytest.mark.parametrize('text,balls', [('10', 60), ('9.4', 58), ('0.1', 1), ('0', 0)])
def test_overs_are_read_the_cricket_way(text, balls):
    assert ck.parse_overs(text) == balls
    assert ck.parse_overs(ck.show_overs(balls)) == balls


@pytest.mark.parametrize('bad', ['9.6', '9.45', 'ten', '', '-1'])
def test_impossible_overs_are_refused(bad):
    with pytest.raises(sp.TournamentError):
        ck.parse_overs(bad)


def test_results_are_said_the_cricket_way():
    first = ck.innings(CR, 120, 6, '10')
    assert ck.outcome(CR, first, ck.innings(CR, 97, 10, '9.2'))['margin'] == '23 runs'
    chase = ck.outcome(CR, first, ck.innings(CR, 121, 6, '8.5'))
    assert chase == {'winner': 'second', 'margin': '4 wickets (7 balls left)'}
    assert ck.outcome(CR, first, ck.innings(CR, 120, 9, '10'))['winner'] is None     # tied


def test_an_unfinished_innings_is_refused_unless_the_overs_were_reduced():
    with pytest.raises(sp.TournamentError):
        ck.outcome(CR, ck.innings(CR, 80, 4, '7'), ck.innings(CR, 60, 3, '10'))   # first innings not over
    with pytest.raises(sp.TournamentError):
        ck.outcome(CR, ck.innings(CR, 80, 4, '10'), ck.innings(CR, 60, 3, '7'))   # chase not over
    with pytest.raises(sp.TournamentError):
        ck.outcome(CR, ck.innings(CR, 80, 4, '10'), ck.innings(CR, 90, 10, '9'))  # all out yet past target
    assert ck.outcome(CR, ck.innings(CR, 80, 4, '7'), ck.innings(CR, 60, 3, '7'), reduced=True)['winner'] == 'first'
    with pytest.raises(sp.TournamentError):
        ck.innings(CR, 80, 11, '10')
    with pytest.raises(sp.TournamentError):
        ck.innings(CR, 80, 3, '10.1')


def test_a_tied_knockout_needs_the_super_over_winner():
    t = sp.generate(_teams(2), 'knockout', sport='cricket')
    mid = t['matches'][0]['id']
    a, b = ck.innings(CR, 100, 5, '10'), ck.innings(CR, 100, 8, '10')
    with pytest.raises(sp.TournamentError):
        ck.record(t, mid, 'home', a, b)
    t = ck.record(t, mid, 'home', a, b, winner='t1')
    assert _m(t, mid)['winner'] == 't1' and 'super over' in _m(t, mid)['cricket']['summary']
    assert sp.champion(t) == 't1'


def test_ball_by_ball_scoring_ends_innings_and_match_by_itself():
    t = sp.generate(_teams(2), 'knockout', sport='cricket', rule_choices={'overs': '2', 'wickets': '3'})
    mid = t['matches'][0]['id']
    with pytest.raises(sp.TournamentError):
        ck.ball(t, mid, 1)                           # no toss yet
    t = ck.start(t, mid, 'away')                     # away bat first
    for r in (4, 1, 0, 6, 0, 2):                     # over 1: 13
        t = ck.ball(t, mid, r)
    t = ck.ball(t, mid, 0, extra='wd')               # wide: +1, not a ball
    t = ck.ball(t, mid, 1, extra='nb')               # no-ball with a single: +2, not a ball
    assert _m(t, mid)['cricket']['away'] == {'runs': 16, 'wickets': 0, 'balls': 6}
    for _ in range(3):
        t = ck.ball(t, mid, 0, wicket=True)          # all out at 3 wickets
    state = ck.replay(t['rules'], 'away', _m(t, mid)['cricket']['log'])
    assert state['now'] == 2 and state['target'] == 17 and state['need'] == 17
    for r in (6, 6, 4):
        t = ck.ball(t, mid, r)
    assert _m(t, mid)['status'] == 'live'
    t = ck.ball(t, mid, 1)                           # 17: target reached
    m = _m(t, mid)
    assert m['status'] == 'played' and m['winner'] == 't0'
    assert m['cricket']['summary'] == 'Team A won by 3 wickets (8 balls left)'
    with pytest.raises(sp.TournamentError):
        ck.ball(t, mid, 1)


def test_undo_takes_back_a_ball_and_the_toss():
    t = sp.generate(_teams(2), 'league', sport='cricket')
    mid = t['matches'][0]['id']
    t = ck.start(t, mid, 'home')
    t = ck.ball(t, mid, 4)
    t = ck.undo(t, mid)
    assert _m(t, mid)['cricket']['home']['runs'] == 0 and _m(t, mid)['status'] == 'live'
    t = ck.undo(t, mid)
    assert 'cricket' not in _m(t, mid) and _m(t, mid)['status'] == 'scheduled'
    t = ck.start(t, mid, 'home')
    t = ck.end_innings(ck.ball(t, mid, 2), mid)
    assert ck.replay(t['rules'], 'home', _m(t, mid)['cricket']['log'])['now'] == 2


def test_net_run_rate_ranks_teams_level_on_points_and_counts_all_out_as_full_overs():
    t = sp.generate(_teams(3), 'league', sport='cricket', points={'win': 2, 'draw': 1, 'loss': 0})
    by_pair = {frozenset((m['home'], m['away'])): m for m in t['matches']}
    m01, m12, m02 = (by_pair[frozenset(p)] for p in (('t0', 't1'), ('t1', 't2'), ('t0', 't2')))

    def inn(r, w, o):
        return ck.innings(t['rules'], r, w, o)
    # t0 beat t1 narrowly; t1 thrash t2; t2 beat t0, so all three have 2 points
    t = ck.record(t, m01['id'], 'home', *((inn(100, 5, '10'), inn(95, 7, '10')) if m01['home'] == 't0'
                                          else (inn(95, 7, '10'), inn(100, 5, '10'))))
    t = ck.record(t, m12['id'], 'home', *((inn(150, 2, '10'), inn(50, 10, '5')) if m12['home'] == 't1'
                                          else (inn(50, 10, '5'), inn(150, 2, '10'))))
    t = ck.record(t, m02['id'], 'home', *((inn(80, 10, '9'), inn(81, 2, '6')) if m02['home'] == 't0'
                                          else (inn(81, 2, '6'), inn(80, 10, '9'))))
    rows = sp.standings(t)
    assert [r['points'] for r in rows] == [2, 2, 2]
    assert rows[0]['id'] == 't1'                     # the big win gives the best net run rate
    t2 = next(r for r in rows if r['id'] == 't2')
    # t2: 50 in 10 overs (bowled out in 5 counts as 10) + 81 in 6; conceded 150 in 10 + 80 in 10
    assert t2['nrr'] == pytest.approx((50 + 81) / (10 + 6) - (150 + 80) / 20, abs=1e-3)


# ── Through the pages ──────────────────────────────────────────────────────

@pytest.fixture
def cup(real_app):
    flask_app, db = real_app
    spoc, coord, other = (f"{_unique(p)}@test.edu" for p in ('ckspoc', 'ckcoord', 'ckother'))
    _user(db, spoc, 'ClubSPOC')
    _user(db, coord, 'EventCoordinator')
    _user(db, other, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    event_id = _create_event(owner, db, _unique('Cup'), day, team=True)
    db.collection('events').document(event_id).update({
        'category': 'Sports', 'staff': [{'name': 'Cee', 'email': coord, 'role': 'EventCoordinator'}],
        'details': {'sport': 'Cricket', 'format': 'Knockout'}})
    for i, name in enumerate(['Lions', 'Tigers', 'Eagles', 'Sharks']):
        db.collection('registrations').document(_unique('REG')).set({
            'event_id': event_id, 'team_name': name, 'lead_name': f'{name} lead',
            'lead_email': f"{_unique('cap')}@test.edu", 'status': 'Confirmed',
            'registered_at': f'2026-10-01 10:00:{i:02d}'})
    yield {'app': flask_app, 'db': db, 'owner': owner, 'event_id': event_id,
            'coord': _login(flask_app, coord, 'EventCoordinator'), 'other': _login(flask_app, other, 'ClubSPOC')}
    # Leave no match live behind: the home page counts live matches across events
    db.collection('events').document(event_id).update({'tournament': {}})


def _tour(d):
    return d['db'].collection('events').document(d['event_id']).get().to_dict().get('tournament') or {}


def test_cricket_set_up_result_form_and_live_scorer_through_the_pages(cup):
    d, eid = cup, cup['event_id']
    page = d['owner'].get(f'/tournament/{eid}').get_data(as_text=True)
    assert 'Overs a side' in page
    d['owner'].post(f'/tournament/{eid}/generate', data={'sport': 'cricket', 'format': 'knockout', 'overs': '5'})
    t = _tour(d)
    assert t['rules']['overs'] == 5
    first, second = t['matches'][0], t['matches'][1]
    # The result form
    d['owner'].post(f"/tournament/{eid}/match/{first['id']}/cricket/result",
                    data={'home_runs': '60', 'home_wickets': '4', 'home_overs': '5',
                          'away_runs': '61', 'away_wickets': '2', 'away_overs': '4.3', 'first': 'home'})
    m = _m(_tour(d), first['id'])
    assert m['winner'] == m['away'] and m['cricket']['summary'].endswith('won by 8 wickets (3 balls left)')
    # A refused result saves nothing
    d['owner'].post(f"/tournament/{eid}/match/{second['id']}/cricket/result",
                    data={'home_runs': '60', 'home_wickets': '4', 'home_overs': '3',
                          'away_runs': '20', 'away_wickets': '2', 'away_overs': '4', 'first': 'home'})
    assert _m(_tour(d), second['id'])['status'] == 'scheduled'
    # The coordinator scores the other semi ball by ball
    html = d['coord'].get(f"/tournament/{eid}/match/{second['id']}/live").get_data(as_text=True)
    assert 'bat first' in html
    d['coord'].post(f"/tournament/{eid}/match/{second['id']}/cricket/start", data={'first': 'home'})
    d['coord'].post(f"/tournament/{eid}/match/{second['id']}/cricket/ball", data={'runs': '6'})
    d['coord'].post(f"/tournament/{eid}/match/{second['id']}/cricket/ball", data={'runs': '0', 'wicket': 'yes'})
    d['coord'].post(f"/tournament/{eid}/match/{second['id']}/cricket/ball", data={'runs': '0', 'extra': 'wd'})
    m = _m(_tour(d), second['id'])
    assert m['status'] == 'live' and m['cricket'][m['cricket']['first']] == {'runs': 7, 'wickets': 1, 'balls': 2}
    html = d['coord'].get(f"/tournament/{eid}/match/{second['id']}/live").get_data(as_text=True)
    assert '7/1' in html and 'Wicket' in html
    public = d['app'].test_client().get(f'/tournament/fixtures/{eid}').get_data(as_text=True)
    assert '7/1' in public and 'won by 8 wickets' in public
    # Another SPOC can't score it
    assert d['other'].get(f"/tournament/{eid}/match/{second['id']}/live").status_code == 403
    assert d['other'].post(f"/tournament/{eid}/match/{second['id']}/cricket/ball",
                           data={'runs': '4'}).status_code == 403


def test_football_live_scorer_through_the_pages(cup):
    d, eid = cup, cup['event_id']
    d['owner'].post(f'/tournament/{eid}/generate', data={'sport': 'football', 'format': 'league'})
    mid = _tour(d)['matches'][0]['id']
    # The old sets-only scorer address sends other sports to the live scorer
    resp = d['coord'].get(f'/tournament/{eid}/match/{mid}/score')
    assert resp.status_code == 302 and resp.headers['Location'].endswith(f'/match/{mid}/live')
    assert '+1' in d['coord'].get(f'/tournament/{eid}/match/{mid}/live').get_data(as_text=True)
    d['coord'].post(f'/tournament/{eid}/match/{mid}/live/add', data={'side': 'home', 'n': '1'})
    d['coord'].post(f'/tournament/{eid}/match/{mid}/live/add', data={'side': 'home', 'n': '1'})
    d['coord'].post(f'/tournament/{eid}/match/{mid}/live/undo')
    d['coord'].post(f'/tournament/{eid}/match/{mid}/live/add', data={'side': 'away', 'n': '1'})
    assert _m(_tour(d), mid)['status'] == 'live'
    d['coord'].post(f'/tournament/{eid}/match/{mid}/live/finish')
    m = _m(_tour(d), mid)
    assert (m['status'], m['home_score'], m['away_score'], m['winner']) == ('played', 1, 1, None)
    assert d['owner'].get(f'/tournament/{eid}').status_code == 200
    assert d['other'].post(f'/tournament/{eid}/match/{mid}/live/add',
                           data={'side': 'home', 'n': '1'}).status_code == 403
