"""
tests/test_coordinator_edit_button.py — UPG-693: an event coordinator saw an
Edit button whose every save answered "403 Forbidden". Only those who may edit
the event see it now.
"""
from tests.test_running_statuses import run  # noqa: F401  (fixture: a SPOC's event with one event coordinator)


def _card(client, event_id):
    page = client.get('/coordinator/dashboard').get_data(as_text=True)
    assert f'data-event-card="{event_id}"' in page
    return page


def test_only_those_who_may_edit_the_event_see_edit(run):  # noqa: F811
    run['put']('registration_open')
    window, form = f'editModal{run["id"]}', f'/coordinator/edit_event/{run["id"]}'
    organiser, coordinator = _card(run['client'], run['id']), _card(run['coord'](), run['id'])
    assert f'data-bs-target="#{window}"' in organiser and form in organiser
    assert window not in coordinator and form not in coordinator
    assert f'/coordinator/export_registrations/{run["id"]}' in coordinator       # the button beside it stays


def test_a_posted_form_is_still_refused(run):  # noqa: F811
    run['put']('registration_open')
    coordinator = run['coord']()
    coordinator.post(f'/coordinator/edit_event/{run["id"]}', data={'title': 'Changed'})
    assert run['db'].collection('events').document(run['id']).get().to_dict()['title'] == run['title']
