"""
tests/test_public_answers_hold_public_facts.py — BLK-20: the home page's and
the events page's data answers and the API's event gave away the whole stored
record of an event: staff addresses, the meeting link, problem statements
before their release and challenge answers. A student's own registration came
back with the judges' names and marks.
"""
import datetime
import json

import pytest

from tests.test_e2e_admin import _api_token, _bearer
from tests.test_integration_flow import _create_event, _login, _unique, _user

SECRETS = ('hidden-problem', 'hidden-flag', 'hidden-link', 'hidden-upi', 'hidden-note', 'hidden-judge', 'hidden-code',
           'hidden-criterion', 'hidden-secret')


@pytest.fixture
def d(real_app):
    app, db = real_app
    spoc, lead, member = (f"{_unique(n)}@test.local" for n in ('facts-spoc', 'facts-lead', 'facts-member'))
    _user(db, spoc, 'ClubSPOC', name='Facts SPOC')
    for email in (lead, member):
        _user(db, email, 'Student', name='Facts Student')
    client = _login(app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=20)).isoformat()
    title = _unique('Open facts')
    event = _create_event(client, db, title, day)
    db.collection('events').document(event).update({
        'status': 'active', 'online_link': 'https://meet.example/hidden-link', 'upi': {'id': 'hidden-upi@bank'},
        'staff': [{'name': 'Hidden', 'email': 'hidden-note@test.local', 'role': 'Judge'}],
        'hackathon': {'problem_statements': [{'id': 'p1', 'title': 'hidden-problem', 'release_at': '2099-01-01T00:00:00+00:00'}]},
        'tech': {'challenges': {'items': [{'id': 'c1', 'title': 'Puzzle', 'flag': 'hidden-flag', 'released': False}]}}})
    reg = _unique('facts-reg')
    db.collection('registrations').document(reg).set({
        'event_id': event, 'lead_email': lead, 'lead_name': 'Facts Student', 'team_name': 'Facts Team', 'status': 'confirmed',
        'final_score': 61.5, 'final_rank': 3, 'form_answers': {'emergency_contact': 'hidden-to-members'},
        'members': [{'name': 'Mate', 'email': member, 'confirm_nonce': 'hidden-code'}],
        'scores': {'hidden-judge@test.local': {'total': 61.5, 'judge_name': 'hidden-judge', 'details': {'hidden-criterion': 9}}},
        'judge_conflicts': {'hidden-judge@test.local': {'name': 'hidden-judge', 'reason': 'hidden-note'}}})   # UPG-166
    db.collection('users').document(lead).update({'totp_secret': 'hidden-secret'})
    yield {'app': app, 'db': db, 'event': event, 'title': title, 'spoc': spoc, 'lead': lead, 'member': member, 'reg': reg,
           'owner': client}
    db.collection('registrations').document(reg).delete()
    db.collection('events').document(event).delete()
    for email in (spoc, lead, member):
        db.collection('users').document(email).delete()


def _clean(resp, title=None):
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200, text[:200]
    assert [s for s in SECRETS if s in text] == []
    if title:
        assert title in text
    return json.loads(text)


def test_a_visitor_reads_public_facts_only(d):
    visitor = d['app'].test_client()
    for url in ('/?format=json', '/events?format=json'):
        answer = _clean(visitor.get(url), d['title'])
        mine = next(e for e in answer['events'] if e['id'] == d['event'])
        assert mine['title'] == d['title'] and mine['date'] and mine['venue'] is not None
        assert d['spoc'] not in json.dumps(mine)
    one = _clean(visitor.get(f"/api/v1/events/{d['event']}"), d['title'])['data']
    assert one['id'] == d['event'] and d['spoc'] not in json.dumps(one)


def test_only_someone_who_may_change_the_event_gets_its_whole_record(d):
    url = f"/api/v1/events/{d['event']}"
    assert d['owner'].get(url).get_json()['data']['online_link'].endswith('hidden-link')
    _clean(_login(d['app'], d['lead'], 'Student').get(url), d['title'])


def test_a_student_never_reads_the_judges_marks_in_their_own_registration(d):
    db, api = d['db'], d['app'].test_client()
    head = _bearer(_api_token(api, d['lead'], 'Student').get_json()['data']['tokens'])
    lead = _login(d['app'], d['lead'], 'Student')

    def answers():
        page = _clean(lead.get('/participant/my_events?format=json'), d['title'])['registered']
        rows = _clean(api.get('/api/v1/registrations', headers=head), d['title'])['data']
        return [next(r for r in rows_ if r['team_name'] == 'Facts Team') for rows_ in (page, rows)]
    for r in answers():
        assert 'scores' not in r and 'final_score' not in r and r['final_rank'] is None      # not out yet
        assert r['team_name'] == 'Facts Team' and r['members'][0]['email'] == d['member']
        assert r['form_answers']['emergency_contact']                                        # their own answers
    db.collection('events').document(d['event']).update({'results_published': True})
    assert [r['final_rank'] for r in answers()] == [3, 3]

    mate = _login(d['app'], d['member'], 'Student').get('/participant/my_events?format=json')
    assert 'hidden-to-members' not in json.dumps(_clean(mate, d['title']))                    # nor a mate's private answers


def test_the_data_a_student_downloads_names_no_judge(d):
    import services_privacy
    for email in (d['lead'], d['member']):
        rows = services_privacy.own_data(d['db'], email)['sections']['registrations']
        assert [r['team_name'] for r in rows] == ['Facts Team']
        assert [s for s in SECRETS if s in json.dumps(rows, default=str)] == []


def test_a_notice_does_not_say_which_account_sent_it(d):
    from routes_notifications_v2 import create_notification
    create_notification(d['db'], user_email=d['lead'], notif_type='announcement', title='Facts notice',
                        message='Doors open at nine', metadata={'from': 'hidden-note@test.local'})
    student, api = _login(d['app'], d['lead'], 'Student'), d['app'].test_client()
    head = _bearer(_api_token(api, d['lead'], 'Student').get_json()['data']['tokens'])
    for answer in (student.get('/notifications/feed'), student.get('/notifications/api/list'),
                   api.get('/api/v1/notifications', headers=head)):
        _clean(answer, 'Facts notice')


def test_my_profile_never_holds_a_secret(d):
    api = d['app'].test_client()
    head = _bearer(_api_token(api, d['lead'], 'Student').get_json()['data']['tokens'])
    me = _clean(api.get('/api/v1/users/me', headers=head))['data']
    assert me['email'] == d['lead'] and me['name'] == 'Facts Student' and me['role'] == 'Student'


def test_a_draft_is_not_found_except_to_its_own_spoc(d):
    """UPG-278."""
    url, ref = f"/api/v1/events/{d['event']}", d['db'].collection('events').document(d['event'])
    ref.update({'status': 'draft'})
    assert d['app'].test_client().get(url).status_code == 404
    assert _login(d['app'], d['lead'], 'Student').get(url).status_code == 404
    assert d['owner'].get(url).status_code == 200
