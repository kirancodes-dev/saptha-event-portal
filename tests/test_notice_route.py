"""UPG-667: a notice sent through the API goes only to somebody of an event the
caller manages, and says what the portal knows, not what the request claims.
A coordinator of one small event could write to anybody in the portal's name."""
import pytest

import utils_email
from auth_jwt import create_access_token
from tests.test_integration_flow import _create_event, _login, _unique, _user

URL = '/api/v1/notifications/trigger'
REMINDER = 'on_event_reminder'


@pytest.fixture
def desk(real_app, monkeypatch):
    """An event with a registered team, its coordinator, and a second event of somebody else's."""
    app, db = real_app
    sent = []
    monkeypatch.setattr(utils_email, 'send_email_notification', lambda **mail: sent.append(mail))
    spoc, coordinator = f"{_unique('spoc')}@test.edu", f"{_unique('coord')}@test.edu"
    lead, member, gone, stranger = (f"{_unique(n)}@test.edu" for n in ('lead', 'member', 'gone', 'stranger'))
    _user(db, spoc, 'ClubSPOC')
    _user(db, coordinator, 'EventCoordinator')
    organiser = _login(app, spoc, 'ClubSPOC')
    mine, other = (_create_event(organiser, db, _unique(t), '2031-06-01') for t in ('Mine', 'Other'))
    db.collection('events').document(mine).update({'staff': [
        {'name': 'Suresh', 'email': coordinator, 'role': 'EventCoordinator'}]})
    for email, status in ((lead, 'Confirmed'), (gone, 'Cancelled')):
        db.collection('registrations').document(_unique('REG')).set({
            'event_id': mine, 'lead_email': email, 'lead_name': 'Asha Rao', 'team_name': _unique('Team'), 'status': status,
            'payment_status': 'Free', 'members': [{'name': 'Ravi K', 'email': member}] if status == 'Confirmed' else []})
    with app.app_context():
        tokens = {who: {'Authorization': f'Bearer {create_access_token(email, role)}'} for who, email, role in (
            ('coordinator', coordinator, 'EventCoordinator'), ('spoc', spoc, 'ClubSPOC'))}
    api = app.test_client()

    class Desk:
        title = db.collection('events').document(mine).get().to_dict()['title']

        @staticmethod
        def send(to, event=mine, **context):
            return api.post(URL, headers=tokens['coordinator'], json={
                'trigger_name': REMINDER, **({'event_id': event} if event else {}), 'context': {'recipient_email': to, **context}})

        @staticmethod
        def broadcast(**context):
            return api.post(f'/api/v1/events/{mine}/broadcast', headers=tokens['spoc'],
                            json={'trigger_name': REMINDER, 'context': context})

        @staticmethod
        def notices(email):
            return [d.to_dict() for d in db.collection('notifications').where('user_email', '==', email).stream()]
    Desk.sent, Desk.other = sent, other
    Desk.lead, Desk.member, Desk.gone, Desk.stranger, Desk.coordinator = lead, member, gone, stranger, coordinator
    return Desk


def test_no_event_another_event_or_a_stranger_is_refused_and_nothing_is_sent(desk):
    assert desk.send(desk.lead, event=None).status_code == 400
    assert desk.send(desk.lead, event='no-such-event').status_code == 404
    assert desk.send(desk.lead, event=desk.other).status_code == 403        # not one of theirs
    for nobody in (desk.stranger, desk.gone):                               # no part in it, or cancelled
        assert desk.send(nobody).status_code == 403
        assert desk.notices(nobody) == []
    assert desk.sent == []


def test_a_registered_person_and_the_staff_can_still_be_written_to(desk):
    for person in (desk.lead, desk.member.upper(), desk.coordinator):
        answer = desk.send(person)
        assert answer.status_code == 200 and answer.get_json()['data']['status'] == 'success'
    assert [mail['to_email'] for mail in desk.sent] == [desk.lead, desk.member, desk.coordinator]
    assert all(desk.title in mail['subject'] for mail in desk.sent)


def test_the_facts_are_the_portals_and_a_link_stays_on_the_site(desk):
    claims = {'event_title': 'Your bank', 'venue_name': 'https://evil.example', 'ticket_url': 'https://evil.example',
              'start_time': 'now', 'recipient_name': 'Customer', 'phone': '9800000000'}
    assert desk.send(desk.lead, **claims).status_code == 200
    said = desk.sent[0]['subject'] + desk.sent[0]['message'] + str(desk.notices(desk.lead))
    assert desk.title in said and 'evil' not in said and 'bank' not in said and '9800000000' not in said
    for link in ('https://evil.example', '//evil.example', 'javascript:alert(1)'):
        assert desk.send(desk.lead, link=link).status_code == 400
        assert desk.broadcast(link=link).status_code == 400
    assert len(desk.sent) == 1


def test_a_broadcast_reaches_only_the_events_own_people(desk):
    """Its context could put another address and another event's name in."""
    assert desk.broadcast(recipient_email=desk.stranger, event_title='Your bank').status_code == 200
    assert [mail['to_email'] for mail in desk.sent] == [desk.lead]          # not the stranger, nor who cancelled
    assert desk.title in desk.sent[0]['subject'] and desk.notices(desk.stranger) == []
