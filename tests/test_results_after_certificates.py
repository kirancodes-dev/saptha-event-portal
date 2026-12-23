"""
tests/test_results_after_certificates.py — UPG-691 on the real database layer:
an event with published results keeps its page and its place in the results list
after the organiser marks its certificates done. The public page went to 404 the
moment they did, for every kind of event.
"""
import pytest

from tests.test_event_creation import _create, _day, _event_id, _form, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _unique


@pytest.fixture
def held(spoc):  # noqa: F811
    s = spoc
    anyone = s['app'].test_client()

    def event(kind, **fields):
        title = _unique('Finale')
        event_id = _event_id(_create(s['client'], _form(kind, title, date=_day(0), end_date=_day(0),
                                                        reg_deadline=_day(0))))
        s['db'].collection('events').document(event_id).update(dict({'status': 'in_progress'}, **fields))
        s['db'].collection('registrations').document(_unique('REG')).set({
            'event_id': event_id, 'lead_name': 'Asha Rao', 'lead_email': f"{_unique('asha')}@test.edu",
            'status': 'confirmed', 'attendance': 'Present', 'final_rank': 1})
        return event_id, title

    def shown(event_id, title):
        """(its own page opens, it is in the list), for someone who isn't signed in."""
        return (anyone.get(f'/results/{event_id}').status_code == 200,
                title in anyone.get('/results').get_data(as_text=True))
    return dict(s, event=event, shown=shown,
                state=lambda e: s['db'].collection('events').document(e).get().to_dict()['status'])


@pytest.mark.parametrize('kind', ['cultural_competition', 'hackathon', 'quiz', 'sports_tournament'])
def test_published_results_stay_up_once_certificates_are_done(held, kind):
    h = held
    event_id, title = h['event'](kind, status='completed', results_published=True)
    assert h['shown'](event_id, title) == (True, True)
    h['client'].post(f'/spoc/event/{event_id}/transition', data={'target_state': 'certified'})
    assert h['state'](event_id) == 'certified'
    assert h['shown'](event_id, title) == (True, True)


def test_the_organisers_two_clicks_publish_and_keep_the_results(held):
    h = held
    event_id, title = h['event']('cultural_competition')
    assert h['shown'](event_id, title) == (False, False)
    h['client'].post(f'/spoc/publish_results/{event_id}', data={'no_marks': 'yes'})   # nobody is marked (UPG-710)
    h['client'].post(f'/spoc/event/{event_id}/transition', data={'target_state': 'certified'})
    assert h['state'](event_id) == 'certified' and h['shown'](event_id, title) == (True, True)


@pytest.mark.parametrize('fields', [
    {'status': 'draft', 'results_published': True},
    {'status': 'cancelled', 'results_published': True},
    {'status': 'certified', 'results_published': False},
    {'status': 'certified', 'results_published': True, 'visibility': 'Private'}],
    ids=['draft', 'cancelled', 'not published', 'private'])
def test_what_the_public_may_not_see_still_shows_no_results(held, fields):
    event_id, title = held['event']('cultural_competition', **fields)
    assert held['shown'](event_id, title) == (False, False)
