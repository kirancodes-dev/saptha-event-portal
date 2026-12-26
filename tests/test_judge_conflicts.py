"""
tests/test_judge_conflicts.py — UPG-166: a judge who knows an entry says so on
their own page. They can't mark it, the organiser sees it and hands it to
another judge, and the entry ranks by the average of the marks it did get,
the same on every board and export.
"""
import csv
import io
import re

import pytest

import services_judge_conflicts as conflicts
import services_own_entry as own
from db_adapter import to_uuid
from tests.test_hackathon_finale import fin  # noqa: F401  (fixtures of the hackathon portal)
from tests.test_hackathon_marks import mk  # noqa: F401
from tests.test_hackathon_phase2 import p2  # noqa: F401
from tests.test_hackathon_portal import hack  # noqa: F401
from tests.test_integration_flow import PASSWORD, _login, _unique
from tests.test_student_staff import campus  # noqa: F401
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')


@pytest.fixture
def panel(campus):  # noqa: F811
    """An open-hall event (any type, not a hackathon) with three judges and two teams."""
    c = campus
    c['db'].collection('events').document(c['mine']).update({'open_hall_mode': True, 'is_team_event': True})
    c['judges'], c['clients'] = [], []
    for number in (1, 2, 3):
        email = c['person']('Judge')
        c['owner'].post(f"/coordinator/assign_staff/{c['mine']}",
                        data={'name': f'Judge {number}', 'email': email, 'role': 'Judge'})
        c['judges'].append(email)
        c['clients'].append(_login(c['app'], email, 'Judge'))
    c['leads'] = [c['person']('Student', name) for name in ('Kiri Lead', 'Lena Lead')]
    c['known'], c['other'] = [c['reg'](c['mine'], lead, name, attendance='Present', team_name=_unique(name.split()[0]))
                              for lead, name in zip(c['leads'], ('Kiri Lead', 'Lena Lead'))]
    return c


def _reg(c, reg_id):
    return c['db'].collection('registrations').document(reg_id).get().to_dict()


def _name(c, reg_id):
    return _reg(c, reg_id)['team_name']


def _declare(c, reg_id, client=None, reason='My cousin leads it', event_id=None):
    return (client or c['clients'][0]).post(f"/judge/conflict/{event_id or c['mine']}",
                                            data={'entry': reg_id, 'reason': reason}, follow_redirects=True)


def _mark(client, reg_id, mark):
    return client.post(f'/judge/score_inline/{reg_id}', json={'scores': {'Overall Score': mark}})


def _choices(client, event_id):
    """The names offered on the judge's page for it, or '' when there is no form."""
    page = client.get(f'/judge/conflict/{event_id}').get_data(as_text=True)
    return page.split('id="conflictEntry"', 1)[1].split('</select>')[0] if 'id="conflictEntry"' in page else ''


def _marks_page(c, client=None):
    page = (client or c['owner']).get(f"/spoc/judging/audit/{c['mine']}")
    return page.get_data(as_text=True) if page.status_code == 200 else page.status_code


def _cards(client, event_id):
    page = client.get(f'/judge/event/{event_id}').get_data(as_text=True)
    return set(re.findall(r'id="card-([^"]+)"', page)), page


# ── 1. A judge declares it, and can't mark that entry ───────────────────────

def test_a_declared_entry_leaves_the_judges_list_and_every_scoring_address_refuses_it(panel):
    c = panel
    judge, known = c['clients'][0], str(to_uuid(c['known']))
    cards, page = _cards(judge, c['mine'])
    assert known in cards and 'data-judge-conflicts' in page and 'data-my-conflicts' not in page
    said = _declare(c, c['known']).get_data(as_text=True)
    assert 'the organiser has been told' in said
    cards, page = _cards(judge, c['mine'])
    assert cards == {str(to_uuid(c['other']))}
    assert _name(c, c['known']) in page.split('data-my-conflicts', 1)[1].split('</span>')[0]
    own_page = judge.get(f"/judge/conflict/{c['mine']}").get_data(as_text=True)
    assert 'My cousin leads it' in own_page and _name(c, c['known']) not in _choices(judge, c['mine'])
    assert '<strong>0 / 1</strong>' in judge.get('/judge/dashboard').get_data(as_text=True)
    assert known in _cards(c['clients'][1], c['mine'])[0]                      # another judge still marks it

    form = judge.post(f"/judge/submit_score/{c['known']}", data={'score_overall_score': '90'})
    typed = judge.post(f"/judge/submit_score/{c['known']}", json={'scores': {'Overall Score': 90}})
    inline = _mark(judge, c['known'], 90)
    assert [r.status_code for r in (form, typed, inline)] == [302, 403, 403]
    assert inline.get_json()['message'] == typed.get_json()['message'] == conflicts.CONFLICT
    api = c['app'].test_client()
    data = api.post('/api/v1/auth/login', json={'email': c['judges'][0], 'password': PASSWORD, 'role': 'Judge'}).get_json()
    refused = api.post(f"/api/v1/events/{c['mine']}/scores", json={'registration_id': c['known'], 'raw_scores': {'Overall Score': 8}},
                       headers={'Authorization': f"Bearer {data['data']['tokens']['access_token']}"})
    assert refused.status_code == 403 and conflicts.CONFLICT in refused.get_data(as_text=True)
    assert not _reg(c, c['known']).get('scores')
    assert _mark(judge, c['other'], 70).status_code == 200 and _mark(c['clients'][1], c['known'], 80).status_code == 200


def test_the_project_page_refuses_it_too(panel):
    c, sub = panel, _unique('sub')
    c['db'].collection('project_submissions').document(sub).set(
        {'event_id': c['mine'], 'registration_id': c['known'], 'team_name': 'Kiri', 'project_title': 'Idea', 'total_score': 0})
    marks = {'impact': 9, 'tech': 9, 'ux': 9, 'pitch': 9}
    _declare(c, c['known'])
    refused = c['clients'][0].post(f'/api/hackathon/score/{sub}', json=marks)
    assert refused.status_code == 403 and refused.get_json()['message'] == conflicts.CONFLICT
    assert 'organisers give the marks' in c['clients'][0].get(f'/hackathon/project/{sub}').get_data(as_text=True)
    assert c['clients'][1].post(f'/api/hackathon/score/{sub}', json=marks).status_code == 200


def test_it_is_said_before_marking_for_an_entry_of_this_event_by_one_of_its_judges(panel):
    c = panel
    judge = c['clients'][0]
    assert _mark(judge, c['known'], 60).status_code == 200
    choices = _choices(judge, c['mine'])
    assert _name(c, c['known']) not in choices and _name(c, c['other']) in choices
    assert 'already marked' in _declare(c, c['known']).get_data(as_text=True)
    elsewhere = c['reg'](c['theirs'], f"{_unique('x')}@test.edu")
    out = c['reg'](c['mine'], f"{_unique('x')}@test.edu", is_eliminated=True)
    for reg_id in (elsewhere, out, 'nothing', ''):
        assert 'still in this event' in _declare(c, reg_id).get_data(as_text=True)
    outsider = _login(c['app'], c['person']('Judge'), 'Judge')
    student = _login(c['app'], c['leads'][0], 'Student')
    assert outsider.post(f"/judge/conflict/{c['mine']}", data={'entry': c['other']}).status_code == 403
    assert outsider.get(f"/judge/conflict/{c['mine']}").status_code == 403
    assert student.post(f"/judge/conflict/{c['mine']}", data={'entry': c['other']}).status_code in (302, 403)
    assert not any(_reg(c, r).get('judge_conflicts') for r in (c['known'], c['other'], elsewhere, out))
    # their own entry needs no word from them (UPG-633)
    mine = c['reg'](c['mine'], c['judges'][0], 'Judge One', attendance='Present', members=[])
    assert own.OWN_ENTRY in _declare(c, mine).get_data(as_text=True)
    assert _name(c, mine) not in _choices(judge, c['mine'])
    c['db'].collection('events').document(c['mine']).update({'results_published': True})
    assert 'The results are out' in _declare(c, c['other']).get_data(as_text=True)
    assert not _choices(judge, c['mine']) and 'data-judge-conflicts' not in _cards(judge, c['mine'])[1]


def test_it_can_be_said_before_anyone_checks_in_and_holds_in_later_rounds(panel):
    c = panel
    for reg_id in (c['known'], c['other']):
        c['db'].collection('registrations').document(reg_id).update({'attendance': 'Pending'})
    cards, page = _cards(c['clients'][0], c['mine'])
    assert not cards and 'data-judge-conflicts' in page and _name(c, c['known']) in _choices(c['clients'][0], c['mine'])
    _declare(c, c['known'])
    for reg_id in (c['known'], c['other']):
        c['db'].collection('registrations').document(reg_id).update({'attendance': 'Present', 'current_round': 2})
    c['db'].collection('events').document(c['mine']).update({'active_round': 2})
    assert _cards(c['clients'][0], c['mine'])[0] == {str(to_uuid(c['other']))}


# ── 2. It ranks by the marks it did get, the same everywhere ────────────────

def test_two_of_three_judges_scoring_ranks_by_the_average_on_every_board_and_export(panel):
    c = panel
    one, two, three = c['clients']
    _declare(c, c['known'])
    assert _mark(one, c['known'], 10).status_code == 403
    for client, mark in ((two, 90), (three, 80)):
        assert _mark(client, c['known'], mark).status_code == 200       # 85, by two judges
    for client in (one, two, three):
        assert _mark(client, c['other'], 84).status_code == 200         # 84, by three
    expected = [(_name(c, c['known']), 85.0, 1, 2), (_name(c, c['other']), 84.0, 2, 3)]
    c['db'].collection('events').document(c['mine']).update({'leaderboard_public': True})
    event_id, visitor = c['mine'], c['app'].test_client()

    def rows(data, *keys):
        return [tuple(r[k] for k in keys) for r in data]
    board = visitor.get(f'/participant/leaderboard/{event_id}', headers={'Accept': 'application/json'}).get_json()['data']
    assert rows(board, 'team_name', 'score', 'rank', 'judges_count') == expected
    judged = one.get(f'/judge/leaderboard/{event_id}').get_json()
    judged = judged if isinstance(judged, list) else next(v for v in judged.values() if isinstance(v, list))
    assert [(r.get('team_name') or r.get('team'), r['score'], r['rank']) for r in judged] == [e[:3] for e in expected]
    live = visitor.get(f'/live/data/{event_id}').get_json()['board']
    assert rows(live, 'team', 'score', 'rank') == [e[:3] for e in expected]
    old = visitor.get(f'/api/v1/leaderboard/{event_id}').get_json()['data']
    assert rows(old, 'team_name', 'avg_score', 'rank', 'judge_count') == expected
    new = visitor.get(f'/api/v1/events/{event_id}/leaderboard').get_json()['data']['leaderboard']
    assert rows(new, 'team_name', 'composite_score', 'rank', 'judges_count') == expected
    results = c['owner'].get(f'/spoc/results/{event_id}').get_data(as_text=True)
    places = {re.search(r'class="team">\s*([^<]+?)\s*<', card).group(1): (re.search(r'class="place">([^<]+)<', card).group(1),
                                                                        re.search(r'class="score">([^<]+)<', card).group(1))
              for card in results.split('aria-label="Top three"', 1)[1].split('<div class="pc')[1:]}
    assert places == {expected[0][0]: ('1st place', '85'), expected[1][0]: ('2nd place', '84')}
    with c['app'].app_context():
        from services_rounds import round_teams
        event = dict(c['db'].collection('events').document(event_id).get().to_dict(), id=event_id)
        assert {(t['score'], t['judges']) for t in round_teams(c['db'], event_id, event)} == {(85.0, 2), (84.0, 3)}

    def sheet():
        text = c['owner'].get(f'/spoc/export_csv/{event_id}').get_data(as_text=True).lstrip('\ufeff')
        lines = list(csv.DictReader(io.StringIO(text)))
        score, rank = (next(h for h in lines[0] if h.lower().endswith(w)) for w in ('score', 'rank'))
        by_team = {next(v for v in r.values() if v in (expected[0][0], expected[1][0])): r for r in lines}
        return [(name, float(by_team[name][score]), int(by_team[name][rank])) for name, *_ in expected]
    assert sheet() == [e[:3] for e in expected]
    c['owner'].post(f'/coordinator/publish_results/{event_id}')
    assert sheet() == [e[:3] for e in expected]
    assert [(_reg(c, r)['final_score'], _reg(c, r)['final_rank']) for r in (c['known'], c['other'])] == [(85.0, 1), (84.0, 2)]
    winners = c['db'].collection('events').document(event_id).get().to_dict()['winners']
    assert [(w['team_name'], w['rank']) for w in winners] == [(e[0], e[2]) for e in expected]
    with c['app'].app_context():
        import services_export
        report = services_export.event_report(c['db'], event_id)
    assert [(w['team'], w['score'], w['rank']) for w in report['winners']] == [e[:3] for e in expected]


# ── 3. The organiser sees it, and gives the entry to somebody else ──────────

def test_the_organiser_sees_each_conflict_and_who_marks_the_entry(panel):
    c = panel
    assert 'data-judge-conflicts' not in _marks_page(c)                       # nothing new where nobody declared one
    _declare(c, c['known'])
    _declare(c, c['other'], c['clients'][1], reason='')
    page = _marks_page(c)
    block = page.split('data-judge-conflicts', 1)[1]
    assert len(re.findall(r'data-conflict=', block)) == 2
    first = block.split(f'data-conflict="{to_uuid(c["known"])}"', 1)[1].split('</li>')[0]
    assert 'Judge 1' in first or c['judges'][0] in first
    assert _name(c, c['known']) in first and 'My cousin leads it' in first and 'Marked by Judge 2, Judge 3' in first
    notes = [d.to_dict() for d in c['db'].collection('notifications_v2').where('type', '==', 'judge_conflict').stream()]
    mine = [n for n in notes if _name(c, c['known']) in str(n.get('message'))]
    assert len(mine) == 1 and mine[0]['link'] == f"/spoc/judging/audit/{c['mine']}"
    assert 'My cousin' not in str(mine[0])
    assert _marks_page(c, c['stranger']) in (302, 403)


def test_a_given_entry_is_marked_by_nobody_until_the_organiser_hands_it_over(panel):
    c = panel
    ref = c['db'].collection('registrations').document(c['known'])
    c['db'].collection('events').document(c['mine']).update({'open_hall_mode': False})
    ref.update({'assigned_judge_email': c['judges'][0], 'assigned_judge_name': 'Judge 1', 'assigned_room': 'Lab 2'})
    _declare(c, c['known'])
    page = _marks_page(c)
    assert 'Nobody marks it now' in page and '0 of 1' in page              # still counted as waiting for a mark
    assert _name(c, c['known']) in page.split('data-unscored', 1)[1]
    url = f"/spoc/judging/conflict/{c['mine']}"

    def give(who, client=None, entry=c['known']):
        return (client or c['owner']).post(f'{url}/give', data={'entry': entry, 'judge': who}, follow_redirects=True)
    assert "can&#39;t mark" in give(c['judges'][0]).get_data(as_text=True)
    assert 'one of this event' in give('nobody@test.edu').get_data(as_text=True)
    assert 'no conflict noted' in give(c['judges'][1], entry=c['other']).get_data(as_text=True)
    for client in (c['stranger'], c['clients'][1], c['app'].test_client()):
        assert client.post(f'{url}/give', data={'entry': c['known'], 'judge': c['judges'][1]}).status_code in (302, 403)
    assert _reg(c, c['known'])['assigned_judge_email'] == c['judges'][0]
    said = give(c['judges'][1]).get_data(as_text=True)
    assert 'Judge 2 marks' in said and 'The room is still Lab 2' in said
    assert (_reg(c, c['known'])['assigned_judge_email'], _reg(c, c['known'])['assigned_room']) == (c['judges'][1], 'Lab 2')
    assert _cards(c['clients'][1], c['mine'])[0] == {str(to_uuid(c['known']))}
    assert 'Marked by Judge 2' in _marks_page(c) and 'Nobody marks it now' not in _marks_page(c)


def test_a_conflict_noted_by_mistake_is_taken_back_by_the_organiser_only(panel):
    c = panel
    _declare(c, c['known'])
    _declare(c, c['known'], c['clients'][1])
    url, data = f"/spoc/judging/conflict/{c['mine']}/remove", {'entry': c['known'], 'judge': c['judges'][0]}
    for client in (c['stranger'], c['clients'][0], c['app'].test_client()):
        assert client.post(url, data=data).status_code in (302, 403)
    assert set(_reg(c, c['known'])['judge_conflicts']) == {c['judges'][0], c['judges'][1]}
    c['owner'].post(url, data=data)
    assert set(_reg(c, c['known'])['judge_conflicts']) == {c['judges'][1]}
    assert _mark(c['clients'][0], c['known'], 75).status_code == 200
    c['db'].collection('events').document(c['mine']).update({'results_published': True})
    c['owner'].post(url, data=dict(data, judge=c['judges'][1]))
    assert set(_reg(c, c['known'])['judge_conflicts']) == {c['judges'][1]}      # the results are out
    assert 'It was a mistake' not in _marks_page(c)


def test_sharing_out_gives_it_to_another_judge(panel):
    c = panel
    c['db'].collection('events').document(c['mine']).update({'open_hall_mode': False})
    _declare(c, c['known'])
    for _ in range(4):   # the order is drawn each time
        c['owner'].post(f"/coordinator/allocate_rooms/{c['mine']}",
                        data={'room_name[]': ['A', 'B', 'C'], 'capacity[]': ['1', '1', '1']})
        assert _reg(c, c['known'])['assigned_judge_email'] in c['judges'][1:]
    plan = [{'judge_email': c['judges'][0], 'judge_name': 'Judge 1', 'assigned_teams': [{'reg_id': c['known']}]}]
    alone = c['owner'].post(f"/ai/apply_match/{c['mine']}", json={'matches': plan}).get_json()
    assert alone['applied'] == 0 and _name(c, c['known']) in alone['message'] and 'knows it' in alone['message']
    plan.append({'judge_email': c['judges'][2], 'judge_name': 'Judge 3', 'assigned_teams': []})
    assert c['owner'].post(f"/ai/apply_match/{c['mine']}", json={'matches': plan}).get_json()['applied'] == 1
    assert _reg(c, c['known'])['assigned_judge_email'] == c['judges'][2]


# ── Hackathon rounds ────────────────────────────────────────────────────────

def test_the_finale_leaves_a_declared_team_to_the_other_judges(fin):  # noqa: F811
    event_id, teams, judges, _ = fin['finale']()
    judges[0].post(f'/judge/conflict/{event_id}', data={'entry': teams['Alpha']['id']})
    assert _cards(judges[0], event_id)[0] == {teams['Bravo']['id'], teams['Charlie']['id']}
    assert fin['score'](judges[0], teams['Alpha'], (40, 30, 30)).status_code == 403
    for client, marks in ((judges[1], (35, 25, 20)), (judges[2], (30, 30, 30))):       # 80 and 90
        assert fin['score'](client, teams['Alpha'], marks).status_code == 200
    for client in judges:
        assert fin['score'](client, teams['Bravo'], (30, 27, 27)).status_code == 200   # 84 each
    rows = [(r['team'], r['key'], r['judges_n']) for r in fin['rows'](event_id)][:2]
    assert rows == [('Alpha', 85.0, 2), ('Bravo', 84.0, 3)]


def test_in_a_submission_round_a_team_given_to_that_judge_is_open_to_the_others(p2):  # noqa: F811
    from tests.test_judging_modes import _mode, _two_judges
    h = p2
    event_id, teams = h['setup'](names=('Alpha', 'Bravo'), submit=('Alpha', 'Bravo'))
    _mode(h, event_id, 'judges')
    (one, two), emails = _two_judges(h, event_id)
    h['db'].collection('registrations').document(teams['Alpha']['id']).update({'assigned_judge_email': emails[0]})
    one.post(f'/judge/conflict/{event_id}', data={'entry': teams['Alpha']['id']})        # submissions still open
    h['after']()
    assert _cards(one, event_id)[0] == {teams['Bravo']['id']}
    assert _cards(two, event_id)[0] == {teams['Alpha']['id'], teams['Bravo']['id']}


# ── The entry never sees it ─────────────────────────────────────────────────

def test_the_team_never_sees_it(panel):
    c = panel
    c['db'].collection('events').document(c['mine']).update({'leaderboard_public': True})
    _declare(c, c['known'], reason='secret-reason')
    assert _reg(c, c['known'])['judge_conflicts'][c['judges'][0]]['reason'] == 'secret-reason'
    _mark(c['clients'][1], c['known'], 80)
    lead = _login(c['app'], c['leads'][0], 'Student')
    api = c['app'].test_client()
    token = api.post('/api/v1/auth/login', json={'email': c['leads'][0], 'password': PASSWORD,
                                                 'role': 'Student'}).get_json()['data']['tokens']['access_token']
    from services_privacy import own_data
    with c['app'].app_context():
        texts = [str(own_data(c['db'], c['leads'][0]))]
    for url in ('/participant/my_events?format=json', '/participant/my_events', '/participant/dashboard',
                f"/ticket/{c['known']}", f"/participant/leaderboard/{c['mine']}", f"/live/data/{c['mine']}",
                f"/api/v1/leaderboard/{c['mine']}", f"/api/v1/events/{c['mine']}/leaderboard"):
        texts.append(lead.get(url).get_data(as_text=True))
    texts.append(api.get('/api/v1/registrations', headers={'Authorization': f'Bearer {token}'}).get_data(as_text=True))
    assert _name(c, c['known']) in texts[0] and _name(c, c['known']) in texts[-1]
    for text in texts:
        assert 'judge_conflicts' not in text and 'secret-reason' not in text and c['judges'][0] not in text
