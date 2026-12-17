"""
tests/test_api_spoc_role.py — UPG-516 (QA Q-27 and a hole found with it):
the API takes a SPOC's own role, ClubSPOC, on their own event's endpoints and
refuses it on another SPOC's; a plain event edit can neither touch another
SPOC's event nor change an event's status; publishing goes through approval.
"""
from auth_jwt import create_access_token
from tests.test_integration_flow import _create_event, _login, _unique, _user


def _spoc(flask_app, db):
    email = f"{_unique('apispoc')}@test.edu"
    _user(db, email, 'ClubSPOC')
    client = _login(flask_app, email, 'ClubSPOC')
    event_id = _create_event(client, db, _unique('API Scope'), '2030-06-01', fee=0, team=False)
    with flask_app.app_context():
        headers = {'Authorization': f"Bearer {create_access_token(email, 'ClubSPOC')}"}
    return email, event_id, headers


OWN_EVENT_GETS = ['/api/v1/events/{id}/payout-summary', '/api/v1/analytics/events/{id}/funnel',
                  '/api/v1/analytics/events/{id}/throughput', '/api/v1/analytics/events/{id}/demographics',
                  '/api/v1/analytics/events/{id}/executive-summary', '/api/v1/events/{id}/ticket-manifest']


def test_a_spoc_token_works_on_their_own_event_and_gets_403_on_another(real_app):
    flask_app, db = real_app
    _, mine, headers = _spoc(flask_app, db)
    _, theirs, _ = _spoc(flask_app, db)
    api = flask_app.test_client()
    for path in OWN_EVENT_GETS:
        own = api.get(path.format(id=mine), headers=headers)
        assert own.status_code != 403 and own.status_code != 401, (path, own.status_code, own.data[:200])
        other = api.get(path.format(id=theirs), headers=headers)
        assert other.status_code == 403, (path, other.status_code, other.data[:200])
    assert api.post(f'/api/v1/events/{theirs}/broadcast', json={'trigger_name': 'reminder'},
                    headers=headers).status_code == 403


def test_a_spoc_cannot_edit_another_spocs_event_or_change_status_by_a_plain_edit(real_app):
    flask_app, db = real_app
    _, mine, headers = _spoc(flask_app, db)
    _, theirs, _ = _spoc(flask_app, db)
    api = flask_app.test_client()
    other = api.put(f'/api/v1/events/{theirs}', json={'title': 'Taken over'}, headers=headers)
    assert other.status_code == 403
    assert db.collection('events').document(theirs).get().to_dict()['title'] != 'Taken over'
    db.collection('events').document(mine).update({'status': 'draft'})
    status = api.put(f'/api/v1/events/{mine}', json={'status': 'published'}, headers=headers)
    assert status.status_code == 400
    assert db.collection('events').document(mine).get().to_dict()['status'] == 'draft'
    ok = api.put(f'/api/v1/events/{mine}', json={'venue': 'Hall B'}, headers=headers)
    assert ok.status_code == 200
    assert db.collection('events').document(mine).get().to_dict()['venue'] == 'Hall B'


def test_the_api_never_publishes_past_the_approval_steps(real_app):
    flask_app, db = real_app
    _, mine, headers = _spoc(flask_app, db)
    db.collection('events').document(mine).update({'status': 'draft'})
    api = flask_app.test_client()
    r = api.post(f'/api/v1/events/{mine}/workflow-transition', json={'target_state': 'published'}, headers=headers)
    assert r.status_code == 403
    assert db.collection('events').document(mine).get().to_dict()['status'] == 'draft'
