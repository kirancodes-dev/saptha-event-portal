"""
tests/test_tech_stage.py — UPG-292: stage scoring for quiz finals (and any
on-stage round). The quizmaster picks the finalists from the event's active
registrations, taps points per team per question with undo, switches rounds,
finishes, and turns the totals into the event's scores; a public projector
board (and its JSON) shows team names and totals only.
"""
import datetime

import pytest

import services_leaderboard
import services_tech_quizmaster as qm
from services_tech import active_regs
from tests.test_integration_flow import _create_event, _login, _unique, _user


@pytest.fixture
def quiz(real_app):
    flask_app, db = real_app
    spoc, coord, student = (f"{_unique(p)}@test.edu" for p in ('qmspoc', 'qmcoord', 'qmstudent'))
    _user(db, spoc, 'ClubSPOC')
    _user(db, coord, 'EventCoordinator')
    _user(db, student, 'Student')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
    event_id = _create_event(owner, db, _unique('Quiz'), day, team=True)
    db.collection('events').document(event_id).update({
        'event_type': 'quiz', 'staff': [{'name': 'Cee', 'email': coord, 'role': 'EventCoordinator'}]})
    emails = []
    for name in ['Brainiacs', 'Know-Alls', 'Quizzards', 'Trivia Titans']:
        email = f"{_unique('lead')}@test.edu"
        db.collection('registrations').document(_unique('REG')).set({
            'event_id': event_id, 'lead_email': email, 'lead_name': f'{name} lead',
            'team_name': name, 'status': 'confirmed'})
        emails.append(email)
    # the ids the event's registrations are listed under (the SQL adapter keeps its own)
    by_name = {reg['team_name']: rid for rid, reg in active_regs(db, event_id)}
    regs = [by_name[n] for n in ['Brainiacs', 'Know-Alls', 'Quizzards', 'Trivia Titans']]
    return {'app': flask_app, 'db': db, 'owner': owner, 'event_id': event_id, 'regs': regs, 'emails': emails,
            'coord': _login(flask_app, coord, 'EventCoordinator'),
            'student': _login(flask_app, student, 'Student')}


def _event(d):
    doc = d['db'].collection('events').document(d['event_id']).get()
    return dict(doc.to_dict() or {}, id=d['event_id'])


def _state(d):
    return qm.state(_event(d))


def _live(d, teams=None, rounds='Round 1\nRapid fire', buttons=''):
    """Set up through the route and return the state."""
    resp = d['owner'].post(f"/tech/{d['event_id']}/stage/setup",
                           data={'teams': teams or d['regs'][:3], 'rounds': rounds, 'buttons': buttons,
                                 'title': 'Grand finale'})
    assert resp.status_code == 302
    return _state(d)


def _tap(client, d, reg_id, points, **extra):
    return client.post(f"/tech/{d['event_id']}/stage/points", data=dict(reg_id=reg_id, points=points, **extra))


def _totals(d):
    return {r['reg_id']: r for r in qm.totals(_event(d))}


# ── Setup ───────────────────────────────────────────────────────────────────

def test_setup_page_lists_active_registrations_and_needs_two_finalists(quiz):
    d = quiz
    page = d['owner'].get(f"/tech/{d['event_id']}/stage")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'Brainiacs' in html and 'Start scoring' in html
    # one team is not enough
    d['owner'].post(f"/tech/{d['event_id']}/stage/setup", data={'teams': [d['regs'][0]]})
    assert _state(d)['status'] == 'setup'
    s = _live(d, buttons='20, 10, -10')
    assert s['status'] == 'live' and s['teams'] == d['regs'][:3]
    assert s['rounds'] == ['Round 1', 'Rapid fire'] and s['buttons'] == [20, 10, -10]
    assert s['names'][d['regs'][0]] == 'Brainiacs' and s['title'] == 'Grand finale'
    # the console now shows one button per point value
    html = d['owner'].get(f"/tech/{d['event_id']}/stage").get_data(as_text=True)
    assert '+20' in html and '-10' in html and 'Undo last' in html and '/stage/board' in html


def test_setup_refuses_a_registration_from_another_event_or_an_inactive_one(quiz):
    d, db = quiz, quiz['db']
    other_event = _create_event(d['owner'], db, _unique('Other quiz'), '2030-01-01', team=True)
    db.collection('registrations').document(_unique('REG')).set({
        'event_id': other_event, 'team_name': 'Gatecrashers', 'lead_email': 'x@test.edu',
        'status': 'confirmed'})
    other = active_regs(db, other_event)[0][0]
    with pytest.raises(qm.StageError):
        qm.setup(db, d['event_id'], _event(d), [d['regs'][0], other])
    db.collection('registrations').document(d['regs'][3]).update({'status': 'cancelled'})
    with pytest.raises(qm.StageError):
        qm.setup(db, d['event_id'], _event(d), [d['regs'][0], d['regs'][3]])
    d['owner'].post(f"/tech/{d['event_id']}/stage/setup", data={'teams': [d['regs'][0], other]})
    assert _state(d)['status'] == 'setup' and _state(d)['teams'] == []


def test_bad_button_values_are_refused_and_blank_means_the_defaults():
    assert qm.parse_buttons('') == [10, 5, -5, -10]
    assert qm.parse_buttons('20 10,-10;20') == [20, 10, -10]
    for bad in ('0', '10, abc', '5000', '2.5'):
        with pytest.raises(qm.StageError):
            qm.parse_buttons(bad)
    assert qm.parse_rounds('\n  \n') == ['Round 1']


# ── Scoring ─────────────────────────────────────────────────────────────────

def test_points_update_totals_and_the_per_round_split_including_negatives(quiz):
    d = quiz
    _live(d)
    a, b, c = d['regs'][:3]
    resp = _tap(d['owner'], d, a, 10)
    assert resp.status_code == 302 and resp.headers['Location'].endswith(f'#team-{a}')
    _tap(d['owner'], d, a, 5)
    _tap(d['owner'], d, b, -5)
    d['owner'].post(f"/tech/{d['event_id']}/stage/round", data={'round': '1'})
    assert _state(d)['current_round'] == 1
    _tap(d['owner'], d, a, -10)
    _tap(d['owner'], d, c, 20, note='Bonus')
    t = _totals(d)
    assert t[a]['total'] == 5 and t[a]['per_round'] == [15, -10]
    assert t[b]['total'] == -5 and t[b]['per_round'] == [-5, 0]
    assert t[c]['total'] == 20 and t[c]['per_round'] == [0, 20]
    assert [r['reg_id'] for r in qm.totals(_event(d))] == [c, a, b]
    log = _state(d)['log']
    assert log[-1]['note'] == 'Bonus' and log[-1]['round'] == 1 and log[-1]['by']
    html = d['owner'].get(f"/tech/{d['event_id']}/stage").get_data(as_text=True)
    assert 'Bonus' in html and 'Rapid fire' in html


@pytest.mark.parametrize('bad', ['0', '1001', '-1001', '2.5', 'ten', ''])
def test_zero_huge_or_non_integer_points_are_refused(quiz, bad):
    d = quiz
    _live(d)
    _tap(d['owner'], d, d['regs'][0], bad)
    assert _state(d)['log'] == []
    with pytest.raises(qm.StageError):
        qm.add_points(d['db'], d['event_id'], _event(d), d['regs'][0], bad, by='t')


def test_points_for_a_team_that_is_not_a_finalist_are_refused(quiz):
    d = quiz
    _live(d)
    _tap(d['owner'], d, d['regs'][3], 10)          # registered, but not on stage
    _tap(d['owner'], d, 'nobody', 10)
    assert _state(d)['log'] == []
    _tap(d['owner'], d, d['regs'][0], 1000)        # the limit itself is fine
    assert _totals(d)[d['regs'][0]]['total'] == 1000


def test_undo_removes_only_the_last_entry(quiz):
    d = quiz
    _live(d)
    a, b = d['regs'][:2]
    _tap(d['owner'], d, a, 10)
    _tap(d['owner'], d, b, 5)
    _tap(d['owner'], d, a, -5)
    d['owner'].post(f"/tech/{d['event_id']}/stage/undo")
    log = _state(d)['log']
    assert [(e['reg_id'], e['points']) for e in log] == [(a, 10), (b, 5)]
    d['owner'].post(f"/tech/{d['event_id']}/stage/undo")
    d['owner'].post(f"/tech/{d['event_id']}/stage/undo")
    assert _state(d)['log'] == []
    resp = d['owner'].post(f"/tech/{d['event_id']}/stage/undo")     # nothing left: no error page
    assert resp.status_code == 302


def test_points_are_refused_before_setup_and_after_finish_until_reopened(quiz):
    d = quiz
    with pytest.raises(qm.StageError):
        qm.add_points(d['db'], d['event_id'], _event(d), d['regs'][0], 10, by='t')
    _live(d)
    _tap(d['owner'], d, d['regs'][0], 10)
    d['owner'].post(f"/tech/{d['event_id']}/stage/finish")
    assert _state(d)['status'] == 'finished'
    _tap(d['owner'], d, d['regs'][0], 10)
    d['owner'].post(f"/tech/{d['event_id']}/stage/undo")
    assert len(_state(d)['log']) == 1
    html = d['owner'].get(f"/tech/{d['event_id']}/stage").get_data(as_text=True)
    assert 'Reopen scoring' in html and '/stage/points' not in html
    d['owner'].post(f"/tech/{d['event_id']}/stage/reopen")
    assert _state(d)['status'] == 'live'
    _tap(d['owner'], d, d['regs'][0], 10)
    assert _totals(d)[d['regs'][0]]['total'] == 20


def test_ties_share_a_rank(quiz):
    d = quiz
    _live(d, teams=d['regs'][:4])
    a, b, c, e = d['regs'][:4]
    for rid, pts in ((a, 10), (b, 20), (c, 10), (e, 5)):
        _tap(d['owner'], d, rid, pts)
    ranks = {r['reg_id']: r['rank'] for r in qm.totals(_event(d))}
    assert ranks == {b: 1, a: 2, c: 2, e: 4}


def test_teams_can_be_changed_only_before_any_points(quiz):
    d = quiz
    _live(d)
    d['owner'].post(f"/tech/{d['event_id']}/stage/change-teams")
    assert _state(d)['status'] == 'setup'
    _live(d, teams=d['regs'][1:4])
    assert _state(d)['teams'] == d['regs'][1:4]
    _tap(d['owner'], d, d['regs'][1], 10)
    d['owner'].post(f"/tech/{d['event_id']}/stage/change-teams")
    assert _state(d)['status'] == 'live'


# ── The public board ────────────────────────────────────────────────────────

def test_the_board_is_public_with_team_names_and_no_emails(quiz):
    d = quiz
    anon = d['app'].test_client()
    before = anon.get(f"/tech/{d['event_id']}/stage/board")
    assert before.status_code == 200 and 'Stay tuned' in before.get_data(as_text=True)
    _live(d)
    _tap(d['owner'], d, d['regs'][1], 10)
    page = anon.get(f"/tech/{d['event_id']}/stage/board")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'http-equiv="refresh" content="5"' in html
    assert 'Brainiacs' in html and 'Know-Alls' in html and 'Grand finale' in html and 'Round 1' in html
    assert not any(email in html for email in d['emails'])
    assert '@test.edu' not in html
    d['owner'].post(f"/tech/{d['event_id']}/stage/finish")
    html = anon.get(f"/tech/{d['event_id']}/stage/board").get_data(as_text=True)
    assert 'Final results' in html and 'Podium' in html and '1st' in html
    assert anon.get('/tech/no-such-event/stage/board').status_code == 404


def test_board_json_shape(quiz):
    d = quiz
    _live(d)
    _tap(d['owner'], d, d['regs'][2], 15)
    data = d['app'].test_client().get(f"/tech/{d['event_id']}/stage/board.json").get_json()
    assert data['status'] == 'live' and data['round'] == 'Round 1'
    assert data['rows'][0] == {'team': 'Quizzards', 'total': 15, 'rank': 1}
    assert len(data['rows']) == 3
    assert all(set(r) == {'team', 'total', 'rank'} for r in data['rows'])
    assert '@' not in str(data)


def test_team_names_are_escaped(quiz):
    d = quiz
    d['db'].collection('registrations').document(d['regs'][0]).update({'team_name': '<script>alert(1)</script>'})
    _live(d)
    for html in (d['owner'].get(f"/tech/{d['event_id']}/stage").get_data(as_text=True),
                 d['app'].test_client().get(f"/tech/{d['event_id']}/stage/board").get_data(as_text=True)):
        assert '<script>alert(1)</script>' not in html and '&lt;script&gt;alert(1)&lt;/script&gt;' in html


# ── Who may score ───────────────────────────────────────────────────────────

def test_a_student_gets_403_on_every_staff_route(quiz):
    d = quiz
    _live(d)
    base = f"/tech/{d['event_id']}/stage"
    assert d['student'].get(base).status_code == 403
    for path, data in (('/setup', {'teams': d['regs'][:2]}), ('/points', {'reg_id': d['regs'][0], 'points': 10}),
                       ('/undo', {}), ('/round', {'round': '1'}), ('/finish', {}), ('/reopen', {}),
                       ('/push', {}), ('/change-teams', {})):
        assert d['student'].post(base + path, data=data).status_code == 403, path
    assert _state(d)['log'] == [] and _state(d)['current_round'] == 0
    anon = d['app'].test_client().get(base)
    assert anon.status_code in (302, 401)


def test_an_assigned_coordinator_can_score_but_an_unassigned_one_cannot(quiz):
    d = quiz
    _live(d)
    assert d['coord'].get(f"/tech/{d['event_id']}/stage").status_code == 200
    _tap(d['coord'], d, d['regs'][0], 10)
    assert _totals(d)[d['regs'][0]]['total'] == 10
    stranger = f"{_unique('qmother')}@test.edu"
    _user(d['db'], stranger, 'EventCoordinator')
    other = _login(d['app'], stranger, 'EventCoordinator')
    assert other.get(f"/tech/{d['event_id']}/stage").status_code == 403
    assert _tap(other, d, d['regs'][0], 10).status_code == 403


# ── Totals into the event's results ─────────────────────────────────────────

def test_push_writes_stage_scores_that_the_leaderboard_ranks(quiz):
    d, db = quiz, quiz['db']
    _live(d)
    a, b, c = d['regs'][:3]
    _tap(d['owner'], d, a, 10)
    _tap(d['owner'], d, b, 30)
    _tap(d['owner'], d, c, 20)
    resp = d['owner'].post(f"/tech/{d['event_id']}/stage/push")
    assert resp.status_code == 302
    for rid, total in ((a, 10), (b, 30), (c, 20)):
        entry = db.collection('registrations').document(rid).get().to_dict()['scores']['tech-stage-score']
        assert entry['total'] == float(total) and entry['source'] == 'quizmaster'
    assert 'tech-stage-score' not in (db.collection('registrations').document(d['regs'][3]).get()
                                      .to_dict().get('scores') or {})
    rows = services_leaderboard.for_event(db, d['event_id'])
    assert [r['team'] for r in rows[:3]] == ['Know-Alls', 'Quizzards', 'Brainiacs']
    assert [r['rank'] for r in rows[:3]] == [1, 2, 3]
