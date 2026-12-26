"""
tests/test_volleyball_tournament.py — UPG-589..UPG-593: sport rules (volleyball
sets to 25, decider to 15, win by 2), set-by-set results and courtside live
scoring, FIVB tables with set and point ratios, groups then a cross-over
knockout with a third-place match, team lists with captain and libero checks,
automatic scheduling by court, and the public page showing it all.
"""
import datetime

import pytest

import services_sport_rules as rules_mod
import services_sports as sp
from tests.test_integration_flow import _create_event, _login, _unique, _user

VB = rules_mod.rules_for('volleyball')


def _teams(n):
    return [{'id': f't{i}', 'name': f'Team {chr(65 + i)}'} for i in range(n)]


# ── Rules engine ─────────────────────────────────────────────────────────────

def test_volleyball_defaults_are_best_of_three_to_25_with_a_15_point_decider():
    assert (VB['best_of'], VB['set_points'], VB['decider_points'], VB['win_by']) == (3, 25, 15, 2)
    assert rules_mod.sets_to_win(VB) == 2
    assert rules_mod.target(VB, 2) == 15 and rules_mod.target(VB, 0) == 25   # 0-based set index
    five = rules_mod.rules_for('volleyball', {'best_of': '5'})
    assert rules_mod.target(five, 4) == 15 and rules_mod.target(five, 3) == 25


@pytest.mark.parametrize('home,away,ok', [
    (25, 23, True), (26, 24, True), (31, 29, True), (25, 24, False), (24, 22, False),
    (27, 24, False), (23, 25, True), (0, 25, True)])
def test_a_set_must_reach_the_target_with_a_two_point_lead(home, away, ok):
    if ok:
        rules_mod.check_set(VB, 1, home, away)
    else:
        with pytest.raises(rules_mod.RulesError):
            rules_mod.check_set(VB, 1, home, away)


def test_the_deciding_set_is_played_to_15():
    rules_mod.check_set(VB, 2, 15, 13)
    rules_mod.check_set(VB, 2, 17, 15)
    with pytest.raises(rules_mod.RulesError):
        rules_mod.check_set(VB, 2, 25, 20)            # past 15 it ends at a 2-point lead


def test_a_match_result_from_sets_rejects_extra_and_missing_sets():
    def sets(*pairs):
        return [{'home': h, 'away': a} for h, a in pairs]
    assert rules_mod.match_from_sets(VB, sets((25, 20), (25, 18)))['winner'] == 'home'
    with pytest.raises(rules_mod.RulesError):
        rules_mod.match_from_sets(VB, sets((25, 20), (25, 18), (15, 10)))   # over after two
    with pytest.raises(rules_mod.RulesError):
        rules_mod.match_from_sets(VB, sets((25, 20)))                        # not finished


def test_badminton_caps_a_game_at_30():
    bad = rules_mod.rules_for('badminton')
    rules_mod.check_set(bad, 1, 30, 29)
    with pytest.raises(rules_mod.RulesError):
        rules_mod.check_set(bad, 1, 31, 29)


def test_fivb_points_reward_a_straight_win_more_than_a_tie_break_win():
    assert rules_mod.match_points(VB, 2, 0, {}) == (3, 0)
    assert rules_mod.match_points(VB, 2, 1, {}) == (2, 1)
    five = rules_mod.rules_for('volleyball', {'best_of': '5'})
    assert rules_mod.match_points(five, 3, 1, {}) == (3, 0)
    assert rules_mod.match_points(five, 3, 2, {}) == (2, 1)


# ── Live scoring and results ────────────────────────────────────────────────

def test_live_scoring_ends_sets_and_the_match_by_itself():
    t = sp.generate(_teams(2), 'knockout', sport='volleyball')
    mid = t['matches'][0]['id']
    for _ in range(25):
        t = sp.score_point(t, mid, 'home')
    m = t['matches'][0]
    assert m['status'] == 'live' and m['sets'] == [{'home': 25, 'away': 0}]
    for _ in range(25):
        t = sp.score_point(t, mid, 'away')
    # Deuce in the decider: 14-14, away leads 15-14 (not over), the tap is undone, home wins 16-14
    for _ in range(14):
        t = sp.score_point(t, mid, 'home')
        t = sp.score_point(t, mid, 'away')
    t = sp.score_point(t, mid, 'away')
    assert t['matches'][0]['status'] == 'live'                       # 14-15 is not over
    t = sp.score_point(t, mid, 'away', undo=True)                    # a wrong tap undone
    for _ in range(2):
        t = sp.score_point(t, mid, 'home')
    m = t['matches'][0]
    assert m['status'] == 'played' and m['winner'] == 't0'
    assert (m['home_score'], m['away_score']) == (2, 1)
    assert m['sets'][-1] == {'home': 16, 'away': 14}
    with pytest.raises(sp.TournamentError):
        sp.score_point(t, mid, 'home')                               # the match is over


def test_a_sets_sport_needs_set_scores_and_a_tie_cannot_stand_in_volleyball():
    t = sp.generate(_teams(4), 'league', sport='volleyball')
    mid = t['matches'][0]['id']
    with pytest.raises(sp.TournamentError):
        sp.record_result(t, mid, 2, 1)                               # no sets given
    t = sp.record_result(t, mid, 0, 0, sets=[(25, 20), (20, 25), (15, 12)])
    m = sp._find(t['matches'], mid)
    assert m['status'] == 'played' and (m['home_score'], m['away_score']) == (2, 1)


def test_the_volleyball_table_ranks_by_points_then_set_and_point_ratio():
    t = sp.generate(_teams(3), 'league', sport='volleyball')
    names = sp.names(t)
    by_pair = {frozenset((m['home'], m['away'])): m for m in t['matches']}

    def play(a, b, sets):
        m = by_pair[frozenset((a, b))]
        flip = m['home'] != a
        return sp.record_result(t, m['id'], 0, 0, sets=[(y, x) if flip else (x, y) for x, y in sets])

    t = play('t0', 't1', [(25, 20), (25, 20)])              # A 3 pts, straight
    t = play('t1', 't2', [(25, 20), (20, 25), (15, 13)])    # B 2, C 1
    t = play('t2', 't0', [(25, 23), (23, 25), (15, 10)])    # C 2, A 1
    rows = sp.standings(t)
    assert [names[r['id']] for r in rows] == ['Team A', 'Team C', 'Team B']
    a = rows[0]
    assert a['points'] == 4 and a['sets_won'] == 3 and a['sets_lost'] == 2
    assert rules_mod.show_ratio(3, 2) == '1.500' and rules_mod.show_ratio(4, 0) == 'MAX'


def test_correcting_a_result_is_refused_once_the_next_round_is_played():
    t = sp.generate(_teams(4), 'knockout', sport='volleyball')
    semis = [m for m in t['matches'] if m['round'] == 1]
    for m in semis:
        t = sp.record_result(t, m['id'], 0, 0, sets=[(25, 10), (25, 10)])
    final = [m for m in t['matches'] if m['round'] == 2][0]
    t = sp.record_result(t, final['id'], 0, 0, sets=[(25, 10), (25, 10)])
    with pytest.raises(sp.TournamentError):
        sp.record_result(t, semis[0]['id'], 0, 0, sets=[(10, 25), (10, 25)])


# ── Groups, knockout, third place ───────────────────────────────────────────

def test_groups_then_a_crossover_knockout_with_a_third_place_match():
    t = sp.generate(_teams(8), 'groups', sport='volleyball', groups=2, advance=2, third_place=True)
    groups = sorted({m['group'] for m in t['matches']})
    assert groups == ['A', 'B'] and all(m['stage'] == 'group' for m in t['matches'])
    with pytest.raises(sp.TournamentError):
        sp.make_knockout(t)                                          # groups not finished
    for m in list(t['matches']):
        t = sp.record_result(t, m['id'], 0, 0, sets=[(25, 20), (25, 20)])
    assert sp.group_stage_done(t)
    t = sp.make_knockout(t)
    tables = {g: [r['id'] for r in rows] for g, rows in sp.group_tables(t)}
    ko = [m for m in t['matches'] if m['stage'] == 'knockout']
    semis = [m for m in ko if m['round'] == 1 and m.get('label') != 'Third place']
    assert {(m['home'], m['away']) for m in semis} == {(tables['A'][0], tables['B'][1]),
                                                      (tables['B'][0], tables['A'][1])}
    third = [m for m in ko if m.get('label') == 'Third place']
    assert len(third) == 1
    for m in semis:
        t = sp.record_result(t, m['id'], 0, 0, sets=[(25, 20), (25, 20)])
    t3 = sp._find(t['matches'], third[0]['id'])
    assert {t3['home'], t3['away']} == {m['away'] for m in semis}    # the semi losers meet
    final = [m for m in t['matches'] if m.get('label') == 'Final'][0]
    t = sp.record_result(t, t3['id'], 0, 0, sets=[(25, 20), (25, 20)])
    t = sp.record_result(t, final['id'], 0, 0, sets=[(20, 25), (20, 25)])
    pod = sp.podium(t)
    assert pod['first'] == sp._find(t['matches'], final['id'])['away']
    assert pod['third'] == t3['home']
    assert sp.champion(t) == pod['first']


# ── Scheduling ──────────────────────────────────────────────────────────────

def test_auto_schedule_never_puts_a_team_on_two_courts_at_once():
    t = sp.generate(_teams(6), 'league', sport='volleyball')
    t = sp.auto_schedule(t, '2026-12-20', '09:00', 40, ['Court 1', 'Court 2'])
    slots = {}
    for m in t['matches']:
        assert m['date'] == '2026-12-20' and m['venue'] in ('Court 1', 'Court 2')
        for team in (m['home'], m['away']):
            assert (m['time'], team) not in slots, m
            slots[(m['time'], team)] = m['id']
    with pytest.raises(sp.TournamentError):
        sp.auto_schedule(t, '', '09:00', 40, ['Court 1'])


def test_auto_schedule_plays_feeders_first_and_third_place_before_the_final():
    t = sp.generate(_teams(4), 'knockout', sport='volleyball', third_place=True)
    t = sp.auto_schedule(t, '2026-12-20', '09:00', 30, ['Main court', 'Court 2'])
    by_label = {m.get('label'): m for m in t['matches']}
    semis = [m for m in t['matches'] if m['round'] == 1 and m.get('label') != 'Third place']
    assert all(s['time'] < by_label['Final']['time'] for s in semis)
    assert by_label['Third place']['time'] < by_label['Final']['time']


# ── Rosters ─────────────────────────────────────────────────────────────────

def test_a_volleyball_team_list_needs_six_players_one_captain_and_a_libero_who_is_not_captain():
    good = [{'name': f'P{i}', 'number': str(i), 'captain': i == 1, 'libero': i == 7} for i in range(1, 9)]
    assert rules_mod.roster_problems(VB, good) == []
    too_few = good[:4]
    assert any('6' in p for p in rules_mod.roster_problems(VB, too_few))
    bad = [dict(p) for p in good]
    bad[6]['captain'], bad[0]['captain'] = True, False               # the libero is captain
    assert rules_mod.roster_problems(VB, bad)
    dup = [dict(p) for p in good]
    dup[1]['number'] = '1'
    assert rules_mod.roster_problems(VB, dup)
    three_liberos = [dict(p, libero=i in (5, 6, 7)) for i, p in enumerate(good)]
    assert rules_mod.roster_problems(VB, three_liberos)


def test_an_old_tournament_without_a_sport_still_works():
    old = {'format': 'league', 'teams': _teams(2), 'points': {'win': 3, 'draw': 1, 'loss': 0},
           'matches': [{'id': 'm1', 'round': 1, 'home': 't0', 'away': 't1', 'status': 'scheduled',
                        'home_score': None, 'away_score': None, 'winner': None, 'next': None}]}
    t = sp.record_result(old, 'm1', 1, 1)
    rows = sp.standings(t)
    assert [r['points'] for r in rows] == [1, 1] and rows[0]['for'] == 1


# ── Through the routes ──────────────────────────────────────────────────────

@pytest.fixture
def vb(real_app):
    flask_app, db = real_app
    spoc, coord, other = (f"{_unique(p)}@test.edu" for p in ('vbspoc', 'vbcoord', 'vbother'))
    _user(db, spoc, 'ClubSPOC')
    _user(db, coord, 'EventCoordinator')
    _user(db, other, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    event_id = _create_event(owner, db, _unique('Volley'), day, team=True)
    db.collection('events').document(event_id).update({
        'category': 'Sports', 'staff': [{'name': 'Vee', 'email': coord, 'role': 'EventCoordinator'}],
        'details': {'sport': 'Volleyball', 'format': 'Knockout'}})
    for i, name in enumerate(['Spikers', 'Blockers', 'Setters', 'Diggers']):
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


def test_the_staff_page_suggests_volleyball_from_the_event_details_and_draws_with_its_rules(vb):
    d, eid = vb, vb['event_id']
    page = d['owner'].get(f'/tournament/{eid}')
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'Volleyball' in html and 'Best of' in html
    resp = d['owner'].post(f'/tournament/{eid}/generate',
                           data={'sport': 'volleyball', 'format': 'knockout', 'best_of': '3', 'third_place': 'yes'})
    assert resp.status_code == 302
    t = _tour(d)
    assert t['rules']['sport'] == 'volleyball' and t['rules']['best_of'] == 3
    assert any(m.get('label') == 'Third place' for m in t['matches'])
    assert d['owner'].get(f'/tournament/{eid}').status_code == 200   # renders with a draw


def test_set_scores_through_the_result_form_and_the_courtside_scorer(vb):
    d, eid = vb, vb['event_id']
    d['owner'].post(f'/tournament/{eid}/generate', data={'sport': 'volleyball', 'format': 'knockout'})
    first, second = [m for m in _tour(d)['matches'] if m['round'] == 1][:2]
    # A bad set is refused and nothing is saved
    d['owner'].post(f"/tournament/{eid}/match/{first['id']}/result",
                    data={'set1_home': '25', 'set1_away': '24', 'set2_home': '25', 'set2_away': '10'})
    assert next(m for m in _tour(d)['matches'] if m['id'] == first['id'])['status'] == 'scheduled'
    d['owner'].post(f"/tournament/{eid}/match/{first['id']}/result",
                    data={'set1_home': '25', 'set1_away': '20', 'set2_home': '26', 'set2_away': '24'})
    m = next(m for m in _tour(d)['matches'] if m['id'] == first['id'])
    assert m['status'] == 'played' and m['winner'] == m['home']

    # The coordinator scores the other semi from the court
    scorer = d['coord'].get(f"/tournament/{eid}/match/{second['id']}/score")
    assert scorer.status_code == 200 and '+1' in scorer.get_data(as_text=True)
    for _ in range(3):
        d['coord'].post(f"/tournament/{eid}/match/{second['id']}/point", data={'side': 'away'})
    m = next(m for m in _tour(d)['matches'] if m['id'] == second['id'])
    assert m['status'] == 'live'
    public = d['app'].test_client().get(f'/tournament/fixtures/{eid}').get_data(as_text=True)
    assert 'http-equiv="refresh"' in public and 'Live now' in public
    d['coord'].post(f"/tournament/{eid}/match/{second['id']}/point", data={'side': 'away', 'undo': 'yes'})
    m = next(m for m in _tour(d)['matches'] if m['id'] == second['id'])
    assert m['sets'] == [{'home': 0, 'away': 2}]


def test_only_event_staff_can_score_draw_or_schedule(vb):
    d, eid = vb, vb['event_id']
    d['owner'].post(f'/tournament/{eid}/generate', data={'sport': 'volleyball', 'format': 'knockout'})
    mid = _tour(d)['matches'][0]['id']
    o = d['other']
    assert o.get(f'/tournament/{eid}/match/{mid}/score').status_code == 403
    assert o.post(f'/tournament/{eid}/match/{mid}/point', data={'side': 'home'}).status_code == 403
    assert o.post(f'/tournament/{eid}/auto-schedule', data={'date': '2026-12-20', 'start': '09:00',
                                                            'minutes': '40', 'courts': 'C1'}).status_code == 403
    assert o.post(f'/tournament/{eid}/knockout').status_code == 403
    team = _tour(d)['teams'][0]['id']
    assert o.post(f'/tournament/{eid}/roster/{team}', data={'player_name': ['X']}).status_code == 403
    # Drawing the knockout and the schedule are the SPOC's; the coordinator can't
    assert d['coord'].post(f'/tournament/{eid}/auto-schedule', data={'date': '2026-12-20'}).status_code == 403


def test_the_spoc_saves_a_team_list_and_sees_what_is_still_wrong(vb):
    d, eid = vb, vb['event_id']
    d['owner'].post(f'/tournament/{eid}/generate', data={'sport': 'volleyball', 'format': 'knockout'})
    team = _tour(d)['teams'][0]['id']
    resp = d['owner'].post(f'/tournament/{eid}/roster/{team}', follow_redirects=True, data={
        'player_name': ['Asha', 'Bilal', 'Chen', 'Dev'], 'player_number': ['1', '2', '3', '4'],
        'captain': '0', 'libero': ['0']})
    assert resp.status_code == 200
    roster = _tour(d)['rosters'][team]
    assert [p['name'] for p in roster] == ['Asha', 'Bilal', 'Chen', 'Dev']
    assert 'Still to fix' in resp.get_data(as_text=True)


def test_auto_schedule_and_knockout_through_the_routes(vb):
    d, eid = vb, vb['event_id']
    d['owner'].post(f'/tournament/{eid}/generate', data={'sport': 'volleyball', 'format': 'groups',
                                                         'groups': '2', 'advance': '1'})
    d['owner'].post(f'/tournament/{eid}/auto-schedule', data={'date': '2026-12-20', 'start': '09:00',
                                                              'minutes': '40', 'courts': 'Court 1\nCourt 2'})
    t = _tour(d)
    assert all(m['venue'] in ('Court 1', 'Court 2') for m in t['matches'])
    for m in t['matches']:
        d['owner'].post(f"/tournament/{eid}/match/{m['id']}/result",
                        data={'set1_home': '25', 'set1_away': '15', 'set2_home': '25', 'set2_away': '15'})
    assert d['owner'].post(f'/tournament/{eid}/knockout').status_code == 302
    t = _tour(d)
    final = [m for m in t['matches'] if m['stage'] == 'knockout']
    assert len(final) == 1 and final[0]['home'] and final[0]['away']
    page = d['app'].test_client().get(f'/tournament/fixtures/{eid}').get_data(as_text=True)
    assert 'Group A' in page and 'Set ratio' in page


def test_every_tournament_page_renders_mid_tournament(vb):
    d, eid = vb, vb['event_id']
    d['owner'].post(f'/tournament/{eid}/generate', data={'sport': 'volleyball', 'format': 'groups',
                                                         'groups': '2', 'advance': '1'})
    t = _tour(d)
    first, second = t['matches'][0], t['matches'][1]
    d['owner'].post(f"/tournament/{eid}/match/{first['id']}/result",
                    data={'set1_home': '25', 'set1_away': '15', 'set2_home': '25', 'set2_away': '15'})
    d['owner'].post(f"/tournament/{eid}/match/{second['id']}/point", data={'side': 'home'})
    team = t['teams'][0]['id']
    d['owner'].post(f'/tournament/{eid}/roster/{team}', data={'player_name': ['Asha'], 'player_number': ['7'],
                                                             'captain': '0'})
    staff = d['owner'].get(f'/tournament/{eid}').get_data(as_text=True)
    assert 'Group A' in staff and 'Carry on scoring live' in staff and 'Asha' in staff
    assert d['coord'].get(f'/tournament/{eid}').status_code == 200
    assert d['owner'].get(f"/tournament/{eid}/match/{first['id']}/score").status_code == 200  # over: shows the result
    event_page = d['app'].test_client().get(f'/event/{eid}')
    assert event_page.status_code == 200
    assert 'Group A' in event_page.get_data(as_text=True)
