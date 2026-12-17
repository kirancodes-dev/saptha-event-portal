"""
tests/test_clubs.py — UPG-182: clubs, members, office-bearers and club pages.

1. A join request becomes a membership only when the club coordinator approves.
2. A members-only event is hidden from and refuses non-members.
3. The club report counts the club's events and attendance correctly.
"""
import datetime
import uuid

import pytest

import services_clubs as sc
from tests.test_integration_flow import _login, _unique, _user

SOON = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()


@pytest.fixture
def club(real_app):
    flask_app, db = real_app
    club_id = _unique('club').replace('_', '-')
    db.collection('org_units').document(club_id).set({'id': club_id, 'name': 'Robotics Club ' + club_id,
                                                      'type': 'club', 'description': 'We build robots'})
    lead_email = f"{_unique('clead')}@test.edu"
    _user(db, lead_email, 'ClubSPOC')
    db.collection('users').document(lead_email).update({'org_unit_id': club_id})
    db.collection('org_units').document('some-other-club').set({'id': 'some-other-club', 'name': 'Other club', 'type': 'club'})
    other_email = f"{_unique('olead')}@test.edu"
    _user(db, other_email, 'ClubSPOC')
    db.collection('users').document(other_email).update({'org_unit_id': 'some-other-club'})
    people = {}
    for name in ('member', 'outsider'):
        email = f"{_unique('cstu')}@test.edu"
        _user(db, email, 'Student')
        people[name] = (email, _login(flask_app, email, 'Student'))
    return {'app': flask_app, 'db': db, 'id': club_id,
            'lead': _login(flask_app, lead_email, 'ClubSPOC'), 'lead_email': lead_email,
            'other': _login(flask_app, other_email, 'ClubSPOC'), **people}


def _event(db, club_id, title, date=SOON, visibility='Public', status='registration_open'):
    event_id = str(uuid.uuid4())
    db.collection('events').document(event_id).set({
        'id': event_id, 'title': title, 'date': date, 'time': '10:00', 'status': status,
        'visibility': visibility, 'org_unit_id': club_id, 'category': 'Technical',
        'participation_type': 'Individual', 'limits': {'max_participants': 50}, 'registration_count': 0,
        'reg_deadline': date, 'created_by': 'x@test.edu',
    })
    return event_id


def _join(d, who):
    email, client = d[who]
    client.post(f"/clubs/{d['id']}/join", data={'note': 'I like robots'})
    return email


def test_a_join_request_becomes_a_membership_only_when_the_coordinator_approves(club):
    d = club
    email = _join(d, 'member')
    (req,) = sc.pending_requests(d['db'], d['id'])
    assert not sc.is_member(d['db'], d['id'], email)
    assert 'Your request to join' in d['member'][1].get(f"/clubs/{d['id']}").get_data(as_text=True)
    # nobody else can approve it: the student, another club's SPOC
    assert d['member'][1].post(f"/clubs/{d['id']}/requests/{req['id']}/approve").status_code == 403
    assert d['other'].post(f"/clubs/{d['id']}/requests/{req['id']}/approve").status_code == 403
    assert d['other'].get(f"/clubs/{d['id']}/manage").status_code == 403
    assert not sc.is_member(d['db'], d['id'], email)
    # a decline makes no member; the club coordinator's approval does
    outsider = _join(d, 'outsider')
    out_req = next(r for r in sc.pending_requests(d['db'], d['id']) if r['email'] == outsider)
    d['lead'].post(f"/clubs/{d['id']}/requests/{out_req['id']}/decline")
    assert not sc.is_member(d['db'], d['id'], outsider)
    assert email in d['lead'].get(f"/clubs/{d['id']}/manage").get_data(as_text=True)
    d['lead'].post(f"/clubs/{d['id']}/requests/{req['id']}/approve")
    assert sc.is_member(d['db'], d['id'], email)
    assert sc.pending_requests(d['db'], d['id']) == []
    # office-bearers come from members, for this academic year, and show on the page
    d['lead'].post(f"/clubs/{d['id']}/bearers", data={'email': outsider, 'title': 'Treasurer'})
    d['lead'].post(f"/clubs/{d['id']}/bearers", data={'email': email, 'title': 'President'})
    page = d['outsider'][1].get(f"/clubs/{d['id']}").get_data(as_text=True)
    assert 'President' in page and 'Treasurer' not in page


def test_a_members_only_event_is_hidden_from_and_refuses_non_members(club):
    d = club
    email = _join(d, 'member')
    (req,) = sc.pending_requests(d['db'], d['id'])
    d['lead'].post(f"/clubs/{d['id']}/requests/{req['id']}/approve")
    title = _unique('Members Night')
    event_id = _event(d['db'], d['id'], title, visibility='Members')
    outsider = d['outsider'][1]
    member = d['member'][1]
    # hidden from listings, the event page and the club page for non-members
    assert title not in outsider.get('/events').get_data(as_text=True)
    assert title not in outsider.get(f"/clubs/{d['id']}").get_data(as_text=True)
    assert outsider.get(f'/event/{event_id}').status_code in (403, 404)
    assert d['app'].test_client().get(f'/event/{event_id}').status_code in (403, 404)
    # and its registration form refuses them, page and submit
    assert outsider.get(f'/forms/register/{event_id}').status_code == 403
    assert outsider.post(f'/forms/register/{event_id}'.replace('register', 'submit'),
                         data={'name': 'X'}).status_code == 403
    assert not [r for r in d['db'].collection('registrations').where('event_id', '==', event_id).stream()]
    # a member sees it and gets the form; so does the club's coordinator
    assert title in member.get('/events').get_data(as_text=True)
    assert title in member.get(f"/clubs/{d['id']}").get_data(as_text=True)
    assert member.get(f'/event/{event_id}').status_code == 200
    assert member.get(f'/forms/register/{event_id}').status_code == 200
    assert d['lead'].get(f'/event/{event_id}').status_code == 200
    # the wizard offers it and keeps it
    import services_event_types as set_
    assert set_.is_listed({'status': 'active', 'visibility': 'Members', 'org_unit_id': d['id']}, viewer_clubs={d['id']})
    assert not set_.is_listed({'status': 'active', 'visibility': 'Members', 'org_unit_id': d['id']}, viewer_clubs=set())
    assert "My club's members only" in d['lead'].get('/spoc/create_event').get_data(as_text=True)


def test_the_club_report_counts_events_and_attendance(club):
    d = club
    db = d['db']
    year = sc.academic_year()
    first, last = __import__('services_naac').year_range(year)
    in_year = [_event(db, d['id'], _unique('Workshop'), date=first.isoformat(), status='completed'),
               _event(db, d['id'], _unique('Hackathon'), date=SOON)]
    _event(db, d['id'], _unique('Draft idea'), date=SOON, status='draft')                       # not counted
    _event(db, d['id'], _unique('Last year'), date=(first - datetime.timedelta(days=3)).isoformat(),
           status='completed')                                                                  # other year
    _event(db, 'some-other-club', _unique('Not ours'), date=SOON)                               # other club
    rows = [(in_year[0], 'confirmed', 'Present'), (in_year[0], 'confirmed', ''), (in_year[0], 'cancelled', 'Present'),
            (in_year[1], 'checked_in', ''), (in_year[1], 'confirmed', '')]
    for event_id, status, att in rows:
        rid = str(uuid.uuid4())
        db.collection('registrations').document(rid).set({'id': rid, 'event_id': event_id, 'status': status,
                                                          'attendance': att, 'lead_email': f'{rid}@t.edu'})
    report = d['lead'].get(f"/clubs/{d['id']}/report?year={year}&format=json").get_json()
    assert report['event_count'] == 2
    assert report['registrations'] == 4      # the cancelled one is left out
    assert report['attended'] == 2
    per = {e['id']: (e['registrations'], e['attended']) for e in report['events']}
    assert per == {in_year[0]: (2, 1), in_year[1]: (2, 1)}
    assert d['member'][1].get(f"/clubs/{d['id']}/report").status_code == 403
    assert d['other'].get(f"/clubs/{d['id']}/report").status_code == 403
    assert 'Hackathon' in d['lead'].get(f"/clubs/{d['id']}/report?year={year}").get_data(as_text=True)


def test_the_public_api_hides_a_members_only_event_too(club):
    d = club
    event_id = _event(d['db'], d['id'], _unique('Members Api'), visibility='Members')
    assert d['app'].test_client().get(f'/api/v1/events/{event_id}').status_code == 404
    listed = d['app'].test_client().get('/api/v1/events?per_page=200').get_data(as_text=True)
    assert event_id not in listed
