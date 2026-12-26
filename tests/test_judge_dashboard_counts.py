"""
tests/test_judge_dashboard_counts.py — UPG-680: a judge with their own teams saw
every checked-in team of the event counted as theirs ("1 / 3" with one team to
mark), so the bar never filled and a finished event stayed on top as waiting.
"""
import re

from tests.test_student_staff import _add, campus  # noqa: F401  (campus is a fixture)
from tests.test_integration_flow import _login, _unique


def _card(client, title):
    page = client.get('/judge/dashboard').get_data(as_text=True)
    card = next(a for a in page.split('<article')[1:] if title in a)
    return re.search(r'(\d+) / (\d+)</strong>', card).groups(), card


def test_the_panel_counts_the_teams_the_judge_marks_not_the_whole_event(campus):  # noqa: F811
    c, event_id = campus, campus['mine']
    _add(c, 'Judge')
    other = c['person']('Judge')
    title = _unique('Assigned')
    c['db'].collection('events').document(event_id).update({'title': title})
    regs = [c['reg'](event_id, f"{_unique('t')}@test.edu", 'Ravi', attendance='Present', members=[],
                     assigned_judge_email=who) for who in (c['student'], other, other)]
    judge = _login(c['app'], c['student'], 'Student')
    assert _card(judge, title)[0] == ('0', '1')
    assert judge.post(f'/judge/score_inline/{regs[0]}', json={'scores': {'Overall Score': 70}}).status_code == 200
    counts, card = _card(judge, title)
    assert counts == ('1', '1') and 'btn-outline-primary' in card             # finished, not waiting for marks

    c['db'].collection('events').document(event_id).update({'open_hall_mode': True})
    assert _card(judge, title)[0] == ('1', '3')                               # every judge marks every team
    c['db'].collection('events').document(event_id).update({'active_round': 2})
    assert _card(judge, title)[0] == ('0', '0')                               # nobody is in round 2 yet
