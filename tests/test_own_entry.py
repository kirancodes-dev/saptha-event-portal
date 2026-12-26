"""
tests/test_own_entry.py — UPG-633: nobody marks an entry they are in. It isn't
in their judging list, the scoring addresses refuse it, sharing teams out gives
it to another judge, and the SPOC is told when they name a participant judge.
"""
import pytest

import services_own_entry as own
from db_adapter import to_uuid
from tests.test_integration_flow import PASSWORD, _login, _unique
from tests.test_student_staff import _add, campus  # noqa: F401  (campus is a fixture)


@pytest.fixture
def panel(campus):  # noqa: F811
    """The student judges an event they are in as a member, beside two entries that aren't theirs."""
    c = campus
    c['db'].collection('events').document(c['mine']).update({'open_hall_mode': True})
    lead = f"{_unique('lead')}@test.edu"
    c['own'] = c['reg'](c['mine'], lead, 'Other Lead', attendance='Present', team_name=_unique('Ownteam'), members=[
        {'name': 'Other Lead', 'email': lead, 'usn': '1SN22CS100'},
        {'name': 'Asha', 'email': c['student'].upper(), 'usn': '1SN22CS007'}])
    c['others'] = [c['reg'](c['mine'], f"{_unique('g')}@test.edu", 'Ravi', attendance='Present', members=[])
                   for _ in range(2)]
    _add(c, 'Judge')
    c['client'] = _login(c['app'], c['student'], 'Student')
    return c


def _reg(c, reg_id):
    return c['db'].collection('registrations').document(reg_id).get().to_dict()


# ── 1. Not in the list, and refused ─────────────────────────────────────────

def test_their_own_entry_isnt_in_the_list_and_isnt_counted(panel):
    c = panel
    page = c['client'].get(f"/judge/event/{c['mine']}").get_data(as_text=True)
    assert _reg(c, c['own'])['team_name'] not in page
    assert all(_reg(c, r)['team_name'] in page for r in c['others'])
    from routes_judge import judge_teams
    event = dict(c['db'].collection('events').document(c['mine']).get().to_dict(), id=c['mine'])
    with c['app'].app_context():
        assert {r for r, _ in judge_teams(c['mine'], event, c['student'])} == {str(to_uuid(r)) for r in c['others']}
        assert len(judge_teams(c['mine'], event, 'someone@test.edu')) == 3   # another judge sees it


def test_the_scoring_addresses_refuse_it_and_take_the_others(panel):
    c = panel
    tries = [
        lambda r: c['client'].post(f'/judge/submit_score/{r}', data={'score_overall_score': '90'}),
        lambda r: c['client'].post(f'/judge/submit_score/{r}', json={'scores': {'Overall Score': 90}}),
        lambda r: c['client'].post(f'/judge/score_inline/{r}', json={'scores': {'Overall Score': 90}}),
    ]
    codes = [t(c['own']).status_code for t in tries]
    assert codes == [302, 403, 403] and not _reg(c, c['own']).get('scores')
    assert own.OWN_ENTRY in c['client'].get('/judge/dashboard').get_data(as_text=True)
    assert tries[2](c['own']).get_json()['message'] == own.OWN_ENTRY
    for number, attempt in enumerate(tries):
        assert attempt(c['others'][number % 2]).status_code in (200, 302)
    assert all(_reg(c, r)['scores'] for r in c['others'])


def test_the_api_refuses_it_too(panel):
    c = panel
    api = c['app'].test_client()
    data = api.post('/api/v1/auth/login', json={'email': c['student'], 'password': PASSWORD, 'role': 'Judge'}).get_json()
    head = {'Authorization': f"Bearer {data['data']['tokens']['access_token']}"}

    def score(reg_id):
        return api.post(f"/api/v1/events/{c['mine']}/scores", headers=head,
                        json={'registration_id': reg_id, 'raw_scores': {'Overall Score': 8}})
    refused = score(c['own'])
    assert refused.status_code == 403 and own.OWN_ENTRY in refused.get_data(as_text=True)
    assert not _reg(c, c['own']).get('scores') and score(c['others'][0]).status_code == 201


def test_a_member_entered_by_usn_only_is_recognised():
    entry = {'lead_email': 'a@test.edu', 'members': [{'usn': '1sn22cs007 '}, {'usn': '1SN22CS008', 'email': 'b@test.edu'}, 'x']}
    assert own.is_in(entry, 'z@test.edu', '1SN22CS007') and own.is_in(entry, 'A@test.edu')
    assert not own.is_in(entry, 'z@test.edu', '1SN22CS008')   # that member has their own email
    assert not own.is_in(entry, 'z@test.edu') and not own.is_in(None, '')


# ── Sharing teams out ───────────────────────────────────────────────────────

def test_sharing_out_gives_it_to_another_judge(panel):
    c = panel
    other = c['person']('Judge')
    c['owner'].post(f"/coordinator/assign_staff/{c['mine']}", data={'name': 'Two', 'email': other, 'role': 'Judge'})
    for _ in range(4):   # the order is drawn each time
        c['owner'].post(f"/coordinator/allocate_rooms/{c['mine']}",
                        data={'room_name[]': ['A', 'B'], 'capacity[]': ['2', '2']})
        assert _reg(c, c['own'])['assigned_judge_email'] == other
        assert {_reg(c, r)['assigned_judge_email'] for r in c['others']} <= {other, c['student']}
        assert all(_reg(c, r)['assigned_judge_email'] for r in c['others'])
    plan = [{'judge_email': c['student'], 'judge_name': 'Asha', 'assigned_teams': [{'reg_id': c['own']}, {'reg_id': c['others'][0]}]},
            {'judge_email': other, 'judge_name': 'Two', 'assigned_teams': [{'reg_id': c['others'][1]}]}]
    done = c['owner'].post(f"/ai/apply_match/{c['mine']}", json={'matches': plan}).get_json()
    assert done['status'] == 'ok' and done['applied'] == 3
    assert _reg(c, c['own'])['assigned_judge_email'] == other
    assert _reg(c, c['others'][0])['assigned_judge_email'] == c['student']


def test_with_no_other_judge_it_stays_without_one_and_the_page_says_so(panel):
    c = panel
    team = _reg(c, c['own'])['team_name']
    c['owner'].post(f"/coordinator/allocate_rooms/{c['mine']}", data={'room_name[]': ['A'], 'capacity[]': ['9']})
    assert not _reg(c, c['own']).get('assigned_judge_email')
    assert all(_reg(c, r)['assigned_judge_email'] == c['student'] for r in c['others'])
    with c['owner'].session_transaction() as s:
        assert any('Not placed' in m and team in m for _, m in s['_flashes'])
    plan = [{'judge_email': c['student'], 'judge_name': 'Asha', 'assigned_teams': [{'reg_id': c['own']}]}]
    done = c['owner'].post(f"/ai/apply_match/{c['mine']}", json={'matches': plan}).get_json()
    assert done['applied'] == 0 and team in done['message']


# ── 2. The SPOC is told ─────────────────────────────────────────────────────

@pytest.mark.parametrize('how', ['staff form', 'add judge'])
def test_naming_a_participant_as_judge_says_so(campus, how):  # noqa: F811
    c = campus
    who = c['student'] if how == 'staff form' else c['person']('EventCoordinator')
    team = _unique('Quizteam')
    reg_id = c['reg'](c['mine'], who, team_name=team)

    def name_judge():
        if how == 'staff form':
            c['owner'].post(f"/coordinator/assign_staff/{c['mine']}", data={'name': 'Asha', 'email': who, 'role': 'Judge'})
        else:
            c['owner'].post(f"/spoc/add_judge/{c['mine']}", data={'judge_name': 'Asha', 'judge_email': who})
        with c['owner'].session_transaction() as s:
            return ' '.join(m for _, m in s.pop('_flashes', []))
    said = name_judge()
    assert team in said and "won't see or mark that entry" in said
    c['db'].collection('registrations').document(reg_id).update({'status': 'Cancelled'})
    assert "won't see or mark" not in name_judge()
