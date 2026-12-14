"""
End-to-end tests for the organiser side (Club SPOC, coordinator, judge) with the
PR #56 volleyball tournament first. Real SQL layer, through the same routes the
screens use (tests/test_event_journey_real_db.py pattern).

Run:Run: python -m pytest -o addopts="" -q tests/test_e2e_organiser.py
"""
import datetime

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user


# ── helpers ────────────────────────────────────────────────────────────────

def _sports_event(db, spoc_client, sport='Volleyball', fmt='Knockout'):
    eid = _create_event(spoc_client, db, _unique(f'QA {sport}'), '2030-03-03', fee=0, team=True)
    db.collection('events').document(eid).update({
        'event_type': 'sports_tournament', 'category': 'Sports',
        'details': {'sport': sport, 'format': fmt, 'gender': 'Men'}})
    return eid


def _teams(db, eid, n):
    ids = []
    for i in range(n):
        rid = _unique('reg')
        db.collection('registrations').document(rid).set({
            'event_id': eid, 'team_name': f'Team {i + 1}', 'lead_name': f'Lead {i + 1}',
            'lead_email': f'{_unique("lead")}@test.edu', 'status': 'Confirmed', 'members': [],
            'registered_at': f'2026-12-01 10:{i:02d}:00'})
        ids.append(rid)
    return ids


def _t(db, eid):
    return db.collection('events').document(eid).get().to_dict()['tournament']


def _m(db, eid, mid):
    return next(m for m in _t(db, eid)['matches'] if m['id'] == mid)


def _points(client, eid, mid, side, n):
    for _ in range(n):
        assert client.post(f'/tournament/{eid}/match/{mid}/point', data={'side': side}).status_code == 302


def _play_set(client, eid, mid, home, away):
    """Rally to home-away, alternating while level so the set can't end early."""
    h = a = 0
    while (h, a) != (home, away):
        if h < home and (a >= away or h <= a):
            side, h = 'home', h + 1
        else:
            side, a = 'away', a + 1
        _points(client, eid, mid, side, 1)


def _sets_form(sets, live=False):
    data = {}
    for i, (h, a) in enumerate(sets, 1):
        data[f'set{i}_home'], data[f'set{i}_away'] = str(h), str(a)
    if live:
        data['live'] = 'yes'
    return data


@pytest.fixture
def vb(real_app):
    """A volleyball event of the SPOC's with 8 confirmed teams and an assigned coordinator."""
    flask_app, db = real_app
    spoc, coord = f"{_unique('spoc')}@test.edu", f"{_unique('coord')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    _user(db, coord, 'EventCoordinator')
    spoc_c = _login(flask_app, spoc, 'ClubSPOC')
    eid = _sports_event(db, spoc_c)
    assert spoc_c.post(f'/spoc/assign_coordinator/{eid}', data={'coordinator_email': coord}).status_code == 302
    teams = _teams(db, eid, 8)
    return flask_app, db, spoc_c, _login(flask_app, coord, 'EventCoordinator'), eid, teams


# ── passing flows ──────────────────────────────────────────────────────────

def test_volleyball_knockout_schedule_live_scorer_and_permissions(vb):
    flask_app, db, spoc_c, coord_c, eid, teams = vb
    assert spoc_c.get(f'/tournament/{eid}').status_code == 200
    assert spoc_c.post(f'/tournament/{eid}/generate', data={
        'sport': 'volleyball', 'format': 'knockout', 'third_place': 'yes'}).status_code == 302
    t = _t(db, eid)
    assert t['sport'] == 'volleyball' and t['rules']['points_system'] == 'fivb'
    assert [m['label'] for m in t['matches']] == ['Quarter-final'] * 4 + ['Semi-final'] * 2 + ['Final', 'Third place']

    # One step schedules every match on 2 courts: no team on two courts at once,
    # semis after the quarters, the third-place match before the final
    assert spoc_c.post(f'/tournament/{eid}/auto-schedule', data={
        'date': '2030-03-03', 'start': '09:00', 'minutes': '45', 'courts': 'Court 1\nCourt 2'}).status_code == 302
    t = _t(db, eid)
    seen = set()
    for m in t['matches']:
        for team in (m['home'], m['away']):
            if team:
                assert (m['date'], m['time'], team) not in seen
                seen.add((m['date'], m['time'], team))
    at = {m['id']: m['time'] for m in t['matches']}
    assert max(at['m1'], at['m2']) < at['m5'] and at['m8'] < at['m7']

    # The assigned coordinator scores m1 from the court: 26-24, 20-25, 16-14
    assert coord_c.get(f'/tournament/{eid}/match/m1/score').status_code == 200
    _points(coord_c, eid, 'm1', 'home', 0)
    for _ in range(24):
        _points(coord_c, eid, 'm1', 'home', 1)
        _points(coord_c, eid, 'm1', 'away', 1)
    _points(coord_c, eid, 'm1', 'home', 1)
    assert _m(db, eid, 'm1')['sets'] == [{'home': 25, 'away': 24}]        # no set at 25-24
    _points(coord_c, eid, 'm1', 'home', 1)
    assert _m(db, eid, 'm1')['home_score'] == 1 and _m(db, eid, 'm1')['status'] == 'live'
    _play_set(coord_c, eid, 'm1', 20, 25)
    _points(coord_c, eid, 'm1', 'home', 1)                               # start set 3 then undo
    coord_c.post(f'/tournament/{eid}/match/m1/point', data={'side': 'home', 'undo': 'yes'})
    assert len(_m(db, eid, 'm1')['sets']) == 2
    _play_set(coord_c, eid, 'm1', 15, 14)
    assert _m(db, eid, 'm1')['status'] == 'live'                         # deciding set to 15, win by 2
    _points(coord_c, eid, 'm1', 'home', 1)
    m1 = _m(db, eid, 'm1')
    assert m1['status'] == 'played' and m1['winner'] == m1['home'] and (m1['home_score'], m1['away_score']) == (2, 1)
    assert _m(db, eid, 'm5')['home'] == m1['home']                       # winner moved on
    _points(coord_c, eid, 'm1', 'home', 1)                               # no point after the end
    assert len(_m(db, eid, 'm1')['sets']) == 3

    # The set-by-set form refuses impossible scores
    for bad in ([(25, 24), (25, 10)], [(27, 24), (25, 10)], [(25, 10), (25, 10), (15, 10)], [(25, 10)]):
        spoc_c.post(f'/tournament/{eid}/match/m2/result', data=_sets_form(bad))
        assert _m(db, eid, 'm2')['status'] == 'scheduled', bad
    spoc_c.post(f'/tournament/{eid}/match/m2/result', data=_sets_form([(25, 20), (26, 24)]))
    assert _m(db, eid, 'm2')['status'] == 'played' and _m(db, eid, 'm5')['away'] == _m(db, eid, 'm2')['home']

    # Public live view needs no login
    anon = flask_app.test_client()
    assert anon.get(f'/tournament/fixtures/{eid}').status_code == 200

    # Boundaries: coordinator can't (re)generate or schedule; other club's SPOC and an
    # unassigned coordinator can't see or score it
    assert coord_c.post(f'/tournament/{eid}/generate', data={'format': 'league', 'confirm_replace': 'yes'}).status_code == 403
    assert coord_c.post(f'/tournament/{eid}/auto-schedule', data={}).status_code == 403
    other_spoc, other_coord = f"{_unique('ospoc')}@test.edu", f"{_unique('ocoord')}@test.edu"
    _user(db, other_spoc, 'ClubSPOC')
    _user(db, other_coord, 'EventCoordinator')
    for c in (_login(flask_app, other_spoc, 'ClubSPOC'), _login(flask_app, other_coord, 'EventCoordinator')):
        assert c.get(f'/tournament/{eid}').status_code == 403
        assert c.post(f'/tournament/{eid}/match/m3/point', data={'side': 'home'}).status_code == 403
        assert c.post(f'/tournament/{eid}/match/m3/result', data=_sets_form([(25, 1), (25, 1)])).status_code == 403
    assert _m(db, eid, 'm3')['status'] == 'scheduled'


def test_volleyball_groups_knockout_third_place_podium_and_rosters(vb):
    flask_app, db, spoc_c, coord_c, eid, teams = vb
    assert spoc_c.post(f'/tournament/{eid}/generate', data={
        'sport': 'volleyball', 'format': 'groups', 'groups': '2', 'advance': '2', 'third_place': 'yes'}).status_code == 302
    t = _t(db, eid)
    assert len(t['matches']) == 12
    spoc_c.post(f'/tournament/{eid}/knockout')
    assert not any(m.get('stage') == 'knockout' for m in _t(db, eid)['matches'])   # groups not done yet
    order = [x['id'] for x in t['teams']]
    for m in t['matches']:      # earlier registration wins; one 2-1 so FIVB 2/1 points show
        home_wins = order.index(m['home']) < order.index(m['away'])
        sets = [(25, 20), (20, 25), (15, 10)] if m['id'] == 'm1' else [(25, 15), (25, 15)]
        if not home_wins:
            sets = [(a, h) for h, a in sets]
        assert spoc_c.post(f'/tournament/{eid}/match/{m["id"]}/result', data=_sets_form(sets)).status_code == 302
    import services_sports
    tables = dict(services_sports.group_tables(_t(db, eid)))
    assert [r['points'] for r in tables['A']] == [8, 6, 3, 1] or [r['points'] for r in tables['B']] == [8, 6, 3, 1]
    spoc_c.post(f'/tournament/{eid}/knockout')
    t = _t(db, eid)
    ko = [m for m in t['matches'] if m.get('stage') == 'knockout']
    a, b = tables['A'], tables['B']
    assert (ko[0]['home'], ko[0]['away']) == (a[0]['id'], b[1]['id'])     # A1 v B2
    assert (ko[1]['home'], ko[1]['away']) == (b[0]['id'], a[1]['id'])     # B1 v A2
    semi1, semi2, final, third = ko
    for m in (semi1, semi2):
        spoc_c.post(f'/tournament/{eid}/match/{m["id"]}/result', data=_sets_form([(25, 20), (25, 20)]))
    spoc_c.post(f'/tournament/{eid}/match/{third["id"]}/result', data=_sets_form([(20, 25), (20, 25)]))
    spoc_c.post(f'/tournament/{eid}/match/{final["id"]}/result', data=_sets_form([(25, 23), (23, 25), (15, 13)]))
    pod = services_sports.podium(_t(db, eid))
    assert pod == {'first': a[0]['id'], 'second': b[0]['id'], 'third': a[1]['id']}
    page = flask_app.test_client().get(f'/tournament/fixtures/{eid}').get_data(as_text=True)
    assert 'Podium' in page
    spoc_c.post(f'/tournament/{eid}/knockout')                         # can't redraw once started
    assert [m['id'] for m in _t(db, eid)['matches'] if m.get('stage') == 'knockout'] == [m['id'] for m in ko]

    # Team list: saved with problems listed; a clean 6-player list with 1 captain, 1 libero
    tid = _t(db, eid)['teams'][0]['id']
    def roster(names, captain, liberos=()):
        data = [('player_name', n) for n in names] + [('player_number', str(i + 1)) for i in range(len(names))]
        data += [('captain', str(captain))] + [('libero', str(x)) for x in liberos]
        from werkzeug.datastructures import MultiDict
        resp = coord_c.post(f'/tournament/{eid}/roster/{tid}', data=MultiDict(data))
        assert resp.status_code == 302, resp.data[:200]
        return services_sports.roster_problems(_t(db, eid))[tid]
    assert roster([f'P{i}' for i in range(5)], 0)                          # too few
    assert roster([f'P{i}' for i in range(8)], 1, (1,))                    # libero captain
    assert roster([f'P{i}' for i in range(8)], 0, (1, 2, 3))               # 3 liberos
    assert roster([f'P{i}' for i in range(6)], 0, (5,)) == []


def test_spoc_creates_new_pr56_types_and_room_clash(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    c = _login(flask_app, spoc, 'ClubSPOC')
    base = dict(description='d', rules='r', date='2030-04-04', time='10:00', end_time='12:00',
                reg_deadline='2030-04-03', venue='Hall', max_participants='50', reg_fee='0',
                visibility='Public', category='Technical')
    kinds = {'robotics': {'detail_robotics__robo_event': 'Line follower', 'participation_type': 'Team',
                          'team_min': '2', 'team_max': '5'},
             'ctf': {'detail_ctf__ctf_style': 'Jeopardy', 'participation_type': 'Team', 'team_min': '1', 'team_max': '4'},
             'ideathon': {'participation_type': 'Team', 'team_min': '1', 'team_max': '4'},
             'design_challenge': {'detail_design_challenge__design_kind': 'Poster'},
             'fun_event': {'detail_fun_event__game': 'Treasure hunt', 'participation_type': 'Team',
                           'team_min': '2', 'team_max': '5', 'category': 'Cultural'},
             'run_ride': {'detail_run_ride__run_kind': 'Marathon / run', 'detail_run_ride__gender': 'Open',
                          'category': 'Sports'},
             'cultural_competition': {'detail_cultural_competition__discipline': 'Battle of bands',
                                      'detail_cultural_competition__performance_size': 'Group',
                                      'participation_type': 'Team', 'team_min': '3', 'team_max': '6',
                                      'category': 'Cultural'}}
    for kind, extra in kinds.items():
        title = _unique(f'QA {kind}')
        assert c.post('/spoc/create_event', data=dict(base, title=title, event_type=kind, **extra)).status_code == 302, kind
        ev = [d.to_dict() for d in db.collection('events').where('title', '==', title).stream()]
        assert len(ev) == 1 and ev[0]['event_type'] == kind and ev[0]['status'] == 'draft'
    # a cultural competition without its discipline is refused
    title = _unique('QA nodisc')
    assert c.post('/spoc/create_event', data=dict(base, title=title, event_type='cultural_competition',
                                                  category='Cultural')).status_code == 400


# ── confirmed bugs: tests assert the CORRECT behaviour ─────────────────────

@pytest.mark.xfail(strict=True, reason="BUG Q-11: a played knockout match set back to live keeps its winner in the next match, "
                                       "which can then be scored and is silently re-filled")
def test_knockout_match_set_back_to_live_takes_winner_out_of_next_match(vb):
    flask_app, db, spoc_c, coord_c, eid, teams = vb
    spoc_c.post(f'/tournament/{eid}/generate', data={'sport': 'volleyball', 'format': 'knockout'})
    spoc_c.post(f'/tournament/{eid}/match/m1/result', data=_sets_form([(25, 10), (25, 10)]))
    spoc_c.post(f'/tournament/{eid}/match/m2/result', data=_sets_form([(25, 10), (25, 10)]))
    assert _m(db, eid, 'm3')['home']
    spoc_c.post(f'/tournament/{eid}/match/m1/result', data=_sets_form([(10, 8)], live=True))
    assert _m(db, eid, 'm1')['status'] == 'live'
    # either refused, or the semi no longer holds m1's old winner
    assert _m(db, eid, 'm5')['home'] is None


@pytest.mark.xfail(strict=True, reason="BUG Q-32: badminton accepts impossible capped game scores such as 30-27")
def test_badminton_refuses_30_27():
    import services_sport_rules as R
    with pytest.raises(R.RulesError):
        R.match_from_sets(R.rules_for('badminton'), [{'home': 30, 'away': 27}, {'home': 21, 'away': 10}])


@pytest.mark.xfail(strict=True, reason="BUG Q-06: /spoc/api/checkin admits a cancelled registration")
def test_cancelled_team_cannot_check_in(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    c = _login(flask_app, spoc, 'ClubSPOC')
    eid = _create_event(c, db, _unique('QA gate'), datetime.date.today().isoformat(), fee=0, team=True)
    rid = _teams(db, eid, 1)[0]
    assert c.post(f'/coordinator/registrations/{eid}/cancel_team', data={'reg_id': rid, 'reason': 'qa'}).status_code == 302
    assert db.collection('registrations').document(rid).get().to_dict()['status'].lower() == 'cancelled'
    resp = c.post(f'/spoc/api/checkin/{eid}/{rid}', json={'round': 1})
    assert resp.status_code != 200
    assert db.collection('registrations').document(rid).get().to_dict().get('attendance') != 'Present'


@pytest.mark.xfail(strict=True, reason="BUG Q-12: publishing a sports tournament's results ignores its podium "
                                       "(no final_rank, no winner/runner-up certificates)")
def test_publish_results_uses_tournament_podium(vb):
    flask_app, db, spoc_c, coord_c, eid, teams = vb
    spoc_c.post(f'/tournament/{eid}/generate', data={'sport': 'volleyball', 'format': 'knockout'})
    for mid in ('m1', 'm2', 'm3', 'm4', 'm5', 'm6', 'm7'):
        spoc_c.post(f'/tournament/{eid}/match/{mid}/result', data=_sets_form([(25, 10), (25, 10)]))
    import services_sports
    champ = services_sports.champion(_t(db, eid))
    assert champ
    spoc_c.post(f'/spoc/publish_results/{eid}')
    assert db.collection('registrations').document(champ).get().to_dict().get('final_rank') == 1


@pytest.mark.xfail(strict=True, reason="BUG Q-21: /spoc/add_judge appoints a Student account as a judge (and it gets a judge certificate)")
def test_add_judge_refuses_a_student_account(real_app):
    flask_app, db = real_app
    spoc, stu = f"{_unique('spoc')}@test.edu", f"{_unique('stu')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    _user(db, stu, 'Student')
    c = _login(flask_app, spoc, 'ClubSPOC')
    eid = _create_event(c, db, _unique('QA judged'), '2030-05-05', fee=0, team=False)
    c.post(f'/spoc/add_judge/{eid}', data={'judge_name': 'S', 'judge_email': stu})
    staff = db.collection('events').document(eid).get().to_dict().get('staff') or []
    assert not any(s.get('email') == stu and s.get('role') == 'Judge' for s in staff)


@pytest.mark.xfail(strict=True, reason="BUG Q-22: coordinator broadcast emails cancelled teams too")
def test_broadcast_skips_cancelled_teams(real_app, monkeypatch):
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    c = _login(flask_app, spoc, 'ClubSPOC')
    eid = _create_event(c, db, _unique('QA bcast'), '2030-05-05', fee=0, team=True)
    keep, gone = _teams(db, eid, 2)
    c.post(f'/coordinator/registrations/{eid}/cancel_team', data={'reg_id': gone, 'reason': 'qa'})
    sent = []
    import routes_coordinator
    monkeypatch.setattr(routes_coordinator, 'send_broadcast_email', lambda emails, *a, **k: sent.extend(emails))
    c.post(f'/coordinator/broadcast/{eid}', data={'subject': 'Hi', 'message': 'Bring ID'})
    gone_email = db.collection('registrations').document(gone).get().to_dict()['lead_email']
    assert sent and gone_email not in sent
