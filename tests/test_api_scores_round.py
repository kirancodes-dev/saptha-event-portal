"""
tests/test_api_scores_round.py — UPG-753: a mark sent through the API without a
round was saved to round 1, which also put the entry back in round 1. It goes to
the event's current round. UPG-759: the API refuses what the judge's page refuses:
another round (which moved the entry into it), an entry that is out, scoring
that is locked, and an event without judging.
"""
import re

from tests.test_integration_flow import PASSWORD
from tests.test_own_entry import _reg, panel  # noqa: F401
from tests.test_student_staff import campus  # noqa: F401


def _round_two(c):
    c['db'].collection('events').document(c['mine']).update({'active_round': 2, 'total_rounds': 3})
    for reg_id in c['others']:
        c['db'].collection('registrations').document(reg_id).update({'current_round': 2})
    client = c['app'].test_client()
    data = client.post('/api/v1/auth/login', json={'email': c['student'], 'password': PASSWORD}).get_json()
    headers = {'Authorization': f"Bearer {data['data']['tokens']['access_token']}"}
    return lambda reg_id, **more: client.post(f"/api/v1/events/{c['mine']}/scores", headers=headers, json={
        'registration_id': reg_id, 'raw_scores': {'Overall Score': 8}, **more})


def test_no_round_means_the_events_current_one(panel):  # noqa: F811
    c = panel
    post = _round_two(c)

    def send(reg_id, **more):
        resp = post(reg_id, **more)
        assert resp.status_code == 201, resp.get_json()
        saved = list(_reg(c, reg_id)['scores'].values())[0]
        return saved['round'], _reg(c, reg_id)['current_round']
    a, b = c['others']
    assert send(a) == (2, 2)
    assert send(b, round=2) == (2, 2)


def test_the_api_refuses_what_the_judges_page_refuses(panel):  # noqa: F811
    c = panel
    post = _round_two(c)
    a = c['others'][0]
    event = c['db'].collection('events').document(c['mine'])
    reg = c['db'].collection('registrations').document(a)

    def refused(status, code, **more):
        resp = post(a, **more)
        assert (resp.status_code, resp.get_json()['error']) == (status, code), resp.get_json()
        assert not _reg(c, a).get('scores') and _reg(c, a)['current_round'] == 2
        return resp.get_json()['message']
    assert 'The event is in round 2' in refused(409, 'wrong_round', round=3)
    refused(409, 'wrong_round', round=1)
    event.update({'scoring_locked': True})
    refused(403, 'locked')
    event.update({'scoring_locked': False, 'tools': ['certificates']})
    refused(409, 'not_judged')
    event.update({'tools': ['judging', 'certificates']})
    reg.update({'is_eliminated': True})
    assert "isn't in the current round" in refused(409, 'wrong_round')
    reg.update({'is_eliminated': False})
    assert post(a).status_code == 201


def test_the_guide_says_so_and_names_the_refusals():
    with open('docs/API.md', encoding='utf-8') as f:
        text = re.sub(r'\s+', ' ', f.read())
    assert "A score goes to the event's current round." in text
    for answer in ('409 wrong_round', '403 locked', '409 not_yet', '409 not_judged', '403 own_entry', '403 conflict'):
        assert f'`{answer}`' in text, answer
