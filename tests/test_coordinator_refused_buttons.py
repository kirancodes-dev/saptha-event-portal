"""
tests/test_coordinator_refused_buttons.py — UPG-714: an event coordinator's card
offered "Appoint staff / judges", "Next round / eliminate" and "End event &
publish", and each answered 403. They show only to someone the permission check
lets through; what anyone may do is unchanged.
"""
import pytest

from tests.test_integration_flow import _login, _unique, _user
from tests.test_page_loading import _questions, busy  # noqa: F401  (fixture: a dashboard that grows)
from tests.test_running_statuses import run  # noqa: F401  (fixture: a SPOC's event with one event coordinator)

BUTTONS = {'staffModal': 'assign_staff', 'eliminateModal': 'promote_round', 'publishModal': 'publish_results'}


def _page(client, event_id):
    page = client.get('/coordinator/dashboard?q=Running').get_data(as_text=True)
    assert f'data-event-card="{event_id}"' in page
    return page


def test_an_event_coordinator_sees_none_of_the_three_and_is_still_refused(run):  # noqa: F811
    run['put']('registration_open')
    coordinator = run['coord']()
    page = _page(coordinator, run['id'])
    for window, route in BUTTONS.items():
        assert f'{window}{run["id"]}' not in page and f'/coordinator/{route}/{run["id"]}' not in page, window
        assert coordinator.post(f'/coordinator/{route}/{run["id"]}', data={}).status_code == 403, route
    # what they may do stays
    assert f'broadcastModal{run["id"]}' in page and f'/coordinator/registrations/{run["id"]}' in page


@pytest.fixture
def someone(run):  # noqa: F811
    """A signed-in client for each kind of person who may do all three."""
    db, made = run['db'], []

    def client(who):
        if who == 'the organiser':
            return run['client']
        email = f"{_unique('allowed')}@test.edu"
        role = 'SuperAdmin' if who == 'an admin' else 'EventCoordinator'
        _user(db, email, role)
        made.append(('users', email))
        if role == 'EventCoordinator':   # given the organiser's role for this event (Admin → Org units)
            db.collection('role_assignments').document(f'ra_{email}').set({
                'id': f'ra_{email}', 'user_id': email, 'role': 'EventOrganizer', 'scope_type': 'event',
                'scope_id': run['id']})
            made.append(('role_assignments', f'ra_{email}'))
        return _login(run['app'], email, role)
    yield client
    for collection, key in made:
        db.collection(collection).document(key).delete()


@pytest.mark.parametrize('who', ('the organiser', 'an admin', 'a coordinator given the organiser role'))
def test_those_who_may_still_see_each_button_and_it_works(run, someone, who):  # noqa: F811
    db, event_id = run['db'], run['id']
    run['put']('registration_open', total_rounds=2, active_round=1)
    regs = [db.collection('registrations').add({
        'event_id': event_id, 'lead_email': f"{_unique('b')}@test.edu", 'lead_name': name, 'status': 'Confirmed',
        'attendance': 'Present', 'current_round': 1, 'scores': {'j@test.edu': {'raw_total': mark, 'total': mark}},
    })[1].id for name, mark in (('Asha', 90), ('Bina', 40))]
    client = someone(who)
    try:
        page = _page(client, event_id)
        for window, route in BUTTONS.items():
            assert f'data-bs-target="#{window}{event_id}"' in page, window
            assert f'action="/coordinator/{route}/{event_id}"' in page, route

        def event():
            return db.collection('events').document(event_id).get().to_dict()
        judge = f"{_unique('judge')}@test.edu"
        client.post(f'/coordinator/assign_staff/{event_id}', data={'role': 'Judge', 'name': 'Jo', 'email': judge})
        assert judge in [s['email'] for s in event()['staff']]
        client.post(f'/coordinator/promote_round/{event_id}', data={'cutoff_score': '75', 'round': '1'})
        assert event()['active_round'] == 2
        client.post(f'/coordinator/publish_results/{event_id}', data={'no_marks': 'yes'})   # round 2 has no mark yet (UPG-710)
        assert event()['status'] == 'completed'
        db.collection('users').document(judge).delete()
    finally:
        for reg in regs:
            db.collection('registrations').document(reg).delete()


def test_asking_for_the_permissions_costs_no_question_per_event(busy, real_app, monkeypatch):  # noqa: F811
    """The dashboard asks for every event's permissions, and the database only once."""
    import services_permission
    clients, _, grow = busy
    asked = []
    real = services_permission.can
    monkeypatch.setattr(services_permission, 'can',
                        lambda user, permission, *a, **k: asked.append(permission) or real(user, permission, *a, **k))
    before, once = _questions(clients['EventCoordinator'], '/coordinator/dashboard'), asked.count('publish_results')
    asked.clear()
    grow(12, 0)
    after = _questions(clients['EventCoordinator'], '/coordinator/dashboard')
    assert asked.count('publish_results') > once > 0      # it is asked event by event
    assert after == before                                # and answered from what was read once
