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


# ── UPG-284 ─────────────────────────────────────────────────────────────────

def test_the_event_endpoints_know_the_role_names_accounts_are_stored_with(real_app):
    flask_app, db = real_app
    owner, mine, _ = _spoc(flask_app, db)
    api = flask_app.test_client()

    def ask(role, email=None):
        email = email or f"{_unique('apirole')}@test.edu"
        if not db.collection('users').document(email).get().exists:
            _user(db, email, role)
        with flask_app.app_context():
            headers = {'Authorization': f'Bearer {create_access_token(email, role)}'}
        return api.put(f'/api/v1/events/{mine}', json={'venue': f'Hall of {role}'}, headers=headers).status_code
    assert ask('SuperAdmin') == 200 and ask('ClubSPOC', owner) == 200
    for role in ('EventCoordinator', 'Judge', 'Student'):          # not on this event's staff
        assert ask(role) == 403, role


def test_no_endpoint_asks_for_a_role_no_account_has():
    """The names in every role list are ones an account can be stored with."""
    import re
    from pathlib import Path

    import services_roles
    known = set(services_roles.LOGIN_MENU_ROLES) | {'Admin'}        # 'Admin': an old token's name for SuperAdmin
    source = (Path(__file__).parent.parent / 'routes_api_v1.py').read_text()
    lists = re.findall(r'@jwt_roles_required\(\[([^\]]*)\]\)', source)
    assert len(lists) > 15
    asked = {name for names in lists for name in re.findall(r'"(\w+)"', names)}
    assert asked <= known, asked - known


def test_a_spoc_kept_under_the_old_name_is_still_a_spoc(real_app):
    flask_app, db = real_app
    owner, mine, _ = _spoc(flask_app, db)
    with flask_app.app_context():
        headers = {'Authorization': f"Bearer {create_access_token(owner, 'SPOC')}"}
    answer = flask_app.test_client().get(f'/api/v1/events/{mine}/payout-summary', headers=headers)
    assert answer.status_code == 200, answer.data[:200]


def test_the_ai_event_maker_is_the_admins_and_a_spoc_writes_only_through_their_event(real_app):
    flask_app, db = real_app
    _, mine, headers = _spoc(flask_app, db)
    api = flask_app.test_client()
    for method, path in (('post', '/api/v1/ai/copilot/propose'), ('get', '/api/v1/ai/copilot/proposals/x'),
                         ('post', '/api/v1/ai/copilot/proposals/x/approve'), ('post', '/api/v1/notifications/trigger')):
        assert getattr(api, method)(path, headers=headers, **({'json': {}} if method == 'post' else {})).status_code == 403, path
    admin = f"{_unique('apiadmin')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    with flask_app.app_context():
        boss = {'Authorization': f"Bearer {create_access_token(admin, 'SuperAdmin')}"}
    assert api.get('/api/v1/ai/copilot/proposals/x', headers=boss).status_code == 404
    assert api.post('/api/v1/notifications/trigger', json={}, headers=boss).status_code == 400
    assert api.post(f'/api/v1/events/{mine}/broadcast', json={'trigger_name': 'on_event_reminder'},
                    headers=headers).status_code == 200
