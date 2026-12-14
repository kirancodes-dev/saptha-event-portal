"""
tests/test_api_event_scope.py: the JSON API keeps the web's per-event rule
(services_permission.can). A volunteer, judge or coordinator acts only on
events they are staff on; a score with a bad value never breaks the boards;
a cancel twice frees one seat; a cancelled team never passes a scanner.
"""
import uuid

from auth_jwt import create_access_token
from tests.test_integration_flow import _create_event, _login, _unique, _user


def _bearer(flask_app, email, role):
    with flask_app.app_context():
        return {'Authorization': f'Bearer {create_access_token(email, role)}'}


def _reg(db, event_id, **extra):
    reg_id = str(uuid.uuid4())
    db.collection('registrations').document(reg_id).set(dict({
        'event_id': event_id, 'lead_name': 'Lead', 'lead_email': f"{_unique('lead')}@test.edu",
        'team_name': _unique('Team'), 'status': 'Confirmed', 'fee': 0}, **extra))
    return reg_id


def _event(flask_app, db):
    owner = f"{_unique('own')}@test.edu"
    _user(db, owner, 'ClubSPOC')
    client = _login(flask_app, owner, 'ClubSPOC')
    return _create_event(client, db, _unique('Scoped'), '2030-06-01', fee=0, team=False), client


def test_staff_from_another_event_get_403_on_the_api(real_app):
    flask_app, db = real_app
    event_id, _ = _event(flask_app, db)
    reg_id = _reg(db, event_id)
    api = flask_app.test_client()
    for role in ('Volunteer', 'Judge', 'EventCoordinator'):
        email = f"{_unique(role.lower())}@test.edu"
        _user(db, email, role)
        h = _bearer(flask_app, email, role)
        if role in ('Volunteer', 'Judge'):
            r = api.post(f'/api/v1/registrations/{reg_id}/workflow-transition',
                         json={'target_state': 'cancelled'}, headers=h)
            assert r.status_code == 403, (role, r.data[:200])
        if role == 'EventCoordinator':
            assert api.get(f'/api/v1/events/{event_id}/ticket-manifest', headers=h).status_code == 403
            assert api.post(f'/api/v1/events/{event_id}/checkin-batch',
                            json={'checkins': [{'token_or_id': 'x'}]}, headers=h).status_code == 403
        if role in ('Judge', 'EventCoordinator'):
            r = api.post(f'/api/v1/events/{event_id}/scores',
                         json={'registration_id': reg_id, 'raw_scores': {'Voice': 10}}, headers=h)
            assert r.status_code == 403, (role, r.data[:200])
    reg = db.collection('registrations').document(reg_id).get().to_dict()
    assert str(reg['status']).lower() == 'confirmed'


def test_staff_on_the_event_still_work_through_the_api(real_app):
    flask_app, db = real_app
    event_id, _ = _event(flask_app, db)
    coord = f"{_unique('coord')}@test.edu"
    judge = f"{_unique('judge')}@test.edu"
    _user(db, coord, 'EventCoordinator')
    _user(db, judge, 'Judge')
    db.collection('events').document(event_id).update({'coordinators': [coord], 'judges': [judge]})
    reg_id = _reg(db, event_id)
    api = flask_app.test_client()
    assert api.get(f'/api/v1/events/{event_id}/ticket-manifest',
                   headers=_bearer(flask_app, coord, 'EventCoordinator')).status_code == 200
    r = api.post(f'/api/v1/events/{event_id}/scores', json={'registration_id': reg_id, 'raw_scores': {'Voice': 9}},
                 headers=_bearer(flask_app, judge, 'Judge'))
    assert r.status_code == 201, r.data[:300]
    # A registration of another event can't be scored under this one
    other_id, _ = _event(flask_app, db)
    other_reg = _reg(db, other_id)
    r = api.post(f'/api/v1/events/{event_id}/scores', json={'registration_id': other_reg, 'raw_scores': {'Voice': 9}},
                 headers=_bearer(flask_app, judge, 'Judge'))
    assert r.status_code == 404


def test_a_score_with_a_bad_value_does_not_break_the_criteria_average():
    import services_leaderboard
    reg = {'scores': {'a': {'details': {'Voice': None, 'Pitch': 8}}, 'b': {'raw_scores': {'Voice': {'raw': 6}}}}}
    assert services_leaderboard._criteria(reg) == {'pitch': 8.0, 'voice': 6.0}


def test_cancelling_twice_frees_one_seat(real_app):
    flask_app, db = real_app
    event_id, _ = _event(flask_app, db)
    student = f"{_unique('stu')}@test.edu"
    _user(db, student, 'Student')
    reg_id = _reg(db, event_id, lead_email=student)
    db.collection('events').document(event_id).update({'registration_count': 5})
    client = _login(flask_app, student, 'Student')
    client.post(f'/participant/cancel/{reg_id}')
    client.post(f'/participant/cancel/{reg_id}')
    assert db.collection('events').document(event_id).get().to_dict()['registration_count'] == 4
    assert str(db.collection('registrations').document(reg_id).get().to_dict()['status']).lower() == 'cancelled'


def test_a_cancelled_registration_is_refused_by_the_spoc_scanner(real_app):
    flask_app, db = real_app
    event_id, owner = _event(flask_app, db)
    import datetime
    today = datetime.date.today().isoformat()
    db.collection('events').document(event_id).update({'date': today, 'end_date': today})
    reg_id = _reg(db, event_id, status='Cancelled')
    r = owner.post(f'/spoc/api/checkin/{event_id}/{reg_id}', json={'round': 1})
    assert r.status_code == 409, r.data[:300]
    assert db.collection('registrations').document(reg_id).get().to_dict().get('attendance') != 'Present'
