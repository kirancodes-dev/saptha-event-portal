"""
tests/test_judge_expertise.py — UPG-639: a judge's field of expertise is saved
by the staff of an event they judge, on the account they already have.
"""
from tests.test_integration_flow import _login
from tests.test_student_staff import campus  # noqa: F401  (campus is a fixture)


def _save(client, event_id, email, text='Robotics'):
    return client.post(f'/ai/update_expertise/{event_id}', json={'email': email, 'expertise': text})


def test_only_the_judges_of_an_event_you_run_can_be_described(campus):  # noqa: F811
    c, db = campus, campus['db']
    judge, other = c['person']('Judge'), c['person']('Judge')
    c['owner'].post(f"/coordinator/assign_staff/{c['mine']}", data={'name': 'Jay', 'email': judge, 'role': 'Judge'})

    def known(email):
        doc = db.collection('users').document(email).get()
        return (doc.to_dict() or {}).get('expertise') if doc.exists else 'no account'
    before = (known(judge), known(other))
    assert _save(c['stranger'], c['mine'], judge).status_code == 403
    assert _save(c['owner'], c['mine'], other).status_code == 404                     # not a judge here
    assert _save(c['owner'], c['mine'], 'nobody@test.edu').status_code == 404
    assert _save(c['owner'], c['mine'], '').status_code == 400
    assert _save(c['owner'], 'no-such-event', judge).status_code == 404
    assert _save(_login(c['app'], c['person']('Student'), 'Student'), c['mine'], judge).status_code in (302, 403)
    assert (known(judge), known(other)) == before and known('nobody@test.edu') == 'no account'

    assert _save(c['owner'], c['mine'], judge.upper()).get_json()['status'] == 'ok'
    account = db.collection('users').document(judge).get().to_dict()
    assert account['expertise'] == 'Robotics' and account['role'] == 'Judge'
    page = c['owner'].get(f"/ai/match_page/{c['mine']}").get_data(as_text=True)
    assert 'Robotics' in page and "'/ai/update_expertise/' + EVENT_ID" in page
