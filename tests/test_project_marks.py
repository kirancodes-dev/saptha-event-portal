"""
tests/test_project_marks.py — UPG-634: the project page's marks and stage are
decided by the project's own event, not by the role alone.
"""
import pytest

import services_own_entry
from tests.test_integration_flow import _login, _unique
from tests.test_student_staff import _add, campus  # noqa: F401  (campus is a fixture)

GOOD = {'impact': 9, 'tech': 8.5, 'ux': 9, 'pitch': 9.5}


@pytest.fixture
def project(campus):  # noqa: F811
    c = campus
    c['sub'] = _unique('sub')
    c['db'].collection('project_submissions').document(c['sub']).set(
        {'event_id': c['mine'], 'registration_id': c['reg'](c['mine'], f"{_unique('lead')}@test.edu"),
         'team_name': 'Makers', 'project_title': 'Smart Campus', 'milestone_stage': 'Ideation', 'total_score': 0})
    judge = c['person']('Judge')
    c['owner'].post(f"/coordinator/assign_staff/{c['mine']}", data={'name': 'Jay', 'email': judge, 'role': 'Judge'})
    c['judge'] = _login(c['app'], judge, 'Judge')
    return c


def _sub(c, sub_id=None):
    doc = c['db'].collection('project_submissions').document(sub_id or c['sub']).get()
    return doc.to_dict() if doc.exists else None


def _mark(c, client, marks=None, sub_id=None):
    return client.post(f"/api/hackathon/score/{sub_id or c['sub']}", json=GOOD if marks is None else marks)


def test_only_this_events_judges_and_organisers_mark_it(project):
    c = project
    before = _sub(c)
    for client in (_login(c['app'], c['person']('Judge'), 'Judge'), c['stranger'], c['app'].test_client(),
                   _login(c['app'], c['person']('Student'), 'Student')):
        assert _mark(c, client).status_code in (302, 401, 403)
        assert _sub(c) == before
    assert 'organisers give the marks' in c['stranger'].get(f"/hackathon/project/{c['sub']}").get_data(as_text=True)
    for client in (c['judge'], c['owner']):
        assert _mark(c, client).get_json()['total_score'] == 9.0
        page = client.get(f"/hackathon/project/{c['sub']}").get_data(as_text=True)
        assert 'organisers give the marks' not in page
    assert _sub(c)['total_score'] == 9.0


def test_a_student_who_judges_the_event_marks_it_but_not_their_own(project):
    c = project
    _add(c, 'Judge')
    client = _login(c['app'], c['student'], 'Student')
    assert _mark(c, client).status_code == 200
    own = c['reg'](c['mine'], c['student'])
    c['db'].collection('project_submissions').document(c['sub']).update({'registration_id': own, 'total_score': 1})
    refused = _mark(c, client)
    assert refused.status_code == 403 and refused.get_json()['message'] == services_own_entry.OWN_ENTRY
    assert _sub(c)['total_score'] == 1


def test_an_unknown_project_is_404_and_isnt_created(project):
    c = project
    for client in (c['judge'], c['owner']):
        assert _mark(c, client, sub_id='sub-nobody-sent').status_code == 404
    assert _sub(c, 'sub-nobody-sent') is None


@pytest.mark.parametrize('bad', [11, -1, 'abc', None, 'nan', 'inf', [1]])
def test_a_mark_outside_the_scale_is_refused(project, bad):
    c = project
    assert _mark(c, c['judge'], dict(GOOD, ux=bad)).status_code == 400
    assert _sub(c)['total_score'] == 0


def test_only_the_events_own_spoc_moves_its_stage(project):
    c = project
    address = f"/api/hackathon/stage/{c['sub']}"
    assert c['stranger'].post(address, json={'stage': 'Prototype'}).status_code == 403
    assert c['judge'].post(address, json={'stage': 'Prototype'}).status_code in (302, 403)
    assert _sub(c)['milestone_stage'] == 'Ideation'
    assert c['owner'].post(address, json={'stage': 'Prototype'}).status_code == 200
    assert _sub(c)['milestone_stage'] == 'Prototype'
    assert c['owner'].post('/api/hackathon/stage/sub-nobody-sent', json={'stage': 'Prototype'}).status_code == 404


# UPG-640: editing a project keeps its stage and the time it was first sent
def test_editing_a_project_keeps_its_stage_and_first_time(campus):  # noqa: F811
    import datetime

    from services_hackathon import parse_iso
    c = campus
    lead = c['person']('Student')
    event_id = c['mine']
    c['reg'](event_id, lead)
    student = _login(c['app'], lead, 'Student')

    def send(title):
        return student.post(f'/hackathon/submit/{event_id}', data={'project_title': title, 'solution_overview': 'It works'})
    first = send('Rover').headers['Location'].rsplit('/', 1)[1]
    sent = _sub(c, first)
    age = datetime.datetime.now(datetime.timezone.utc) - parse_iso(sent['submitted_at'])
    assert abs(age.total_seconds()) < 60 and sent['milestone_stage'] == 'Ideation'

    c['db'].collection('project_submissions').document(first).update({'milestone_stage': 'Prototype'})
    send('Rover 2')
    assert len(list(c['db'].collection('project_submissions').where('event_id', '==', event_id).stream())) == 1
    edited = _sub(c, first)
    assert edited['project_title'] == 'Rover 2' and edited['milestone_stage'] == 'Prototype'
    assert parse_iso(edited['submitted_at']) == parse_iso(sent['submitted_at'])


def test_a_project_keeps_the_time_it_was_first_sent(project):
    """UPG-202: `submitted_at` is the moment of sending, in UTC, not an identifier."""
    import datetime
    c = project
    lead = c['person']('Student')
    c['reg'](c['mine'], lead)
    student = _login(c['app'], lead, 'Student')
    before = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=2)
    form = {'project_title': 'Night Bus Map', 'problem_statement': 'Late buses', 'solution_overview': 'A live map'}

    def sent():
        return [d.to_dict() for d in c['db'].collection('project_submissions').where('event_id', '==', c['mine']).stream()
                if (d.to_dict() or {}).get('project_title', '').startswith('Night Bus Map')]
    assert student.post(f"/hackathon/submit/{c['mine']}", data=form).status_code == 302
    first = sent()
    assert len(first) == 1
    when = datetime.datetime.fromisoformat(first[0]['submitted_at'])
    assert when.tzinfo and before <= when <= datetime.datetime.now(datetime.timezone.utc)
    student.post(f"/hackathon/submit/{c['mine']}", data=dict(form, project_title='Night Bus Map 2'))
    again = sent()
    assert len(again) == 1 and again[0]['submitted_at'] == first[0]['submitted_at']      # an update keeps it
