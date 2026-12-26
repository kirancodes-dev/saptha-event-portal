"""
UPG-661: a registration whose fee isn't paid yet holds a seat and nothing more.
Fixtures, the running order, contests, rounds, judges, the hackathon's marks
and on-duty letters are for entries that are in the event. The person is told
the payment is what's missing, and is in as soon as it is confirmed.
"""
import datetime
import uuid

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')


@pytest.fixture
def entries(real_app):
    """An event with a paid entry and one still waiting for its payment."""
    flask_app, db = real_app
    n = _unique('p').split('-')[1]
    owner = f'owner-{n}@test.edu'
    _user(db, owner, 'ClubSPOC')
    spoc = _login(flask_app, owner, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=9)).isoformat()

    def event(**fields):
        event_id = _create_event(spoc, db, _unique('Paid'), day, fee=100)
        if fields:
            db.collection('events').document(event_id).update(fields)
        ids = {}
        for who, status in (('in', 'confirmed'), ('unpaid', 'pending_payment')):
            lead, mate = f'{who}-{_unique("l")}@test.edu', f'{who}-{_unique("m")}@test.edu'
            for email in (lead, mate):
                _user(db, email, 'Student', name=who.title())
            ref = db.collection('registrations').document(str(uuid.uuid4()))
            ref.set({'event_id': event_id, 'team_name': f'Team {who}', 'lead_name': who.title(), 'lead_email': lead,
                     'members': [{'role': 'Lead', 'name': who.title(), 'email': lead},
                                 {'role': 'Member', 'name': 'Mate', 'email': mate}],
                     'status': status, 'payment_status': 'Paid' if who == 'in' else 'Pending',
                     'registered_at': '2026-12-01T10:00:00'})
            ids[who] = {'id': ref.id, 'lead': lead, 'mate': mate}
        return event_id, ids

    def stored(event_id):
        return dict(db.collection('events').document(event_id).get().to_dict() or {}, id=event_id)
    return {'app': flask_app, 'db': db, 'spoc': spoc, 'owner': owner, 'event': event, 'stored': stored}


def _says(client):
    with client.session_transaction() as sess:
        return ' '.join(m for _, m in sess.pop('_flashes', []))


def test_only_paid_entries_are_in_the_fixtures_the_order_the_contest_and_the_rounds(entries):
    import services_cultural
    import services_hackathon_eval
    import services_leaderboard
    import services_od
    import services_rounds
    import services_sports
    import services_tech
    db = entries['db']
    event_id, ids = entries['event']()
    ev = entries['stored'](event_id)

    def names():
        regs = [dict(d.to_dict() or {}, id=d.id) for d in
                db.collection('registrations').where('event_id', '==', event_id).stream()]
        return {
            'fixtures': [t['id'] for t in services_sports.confirmed_teams(db, event_id)],
            'running order': [p['id'] for p in services_cultural.performers(db, event_id)],
            'contest': [rid for rid, _ in services_tech.active_regs(db, event_id)],
            'hackathon marks': [rid for rid, _ in services_hackathon_eval._event_regs(db, event_id)],
            'round': [t['id'] for t in services_rounds.round_teams(db, event_id, ev)],
            'leaderboard': [r['id'] for r in services_leaderboard.rank(regs, include_unscored=True)],
            'on-duty list': sorted({p['reg_id'] for p in services_od.event_list(db, event_id)}),
        }
    assert names() == {k: [ids['in']['id']] for k in names()}

    db.collection('registrations').document(ids['unpaid']['id']).update({'status': 'confirmed', 'payment_status': 'Paid'})
    both = sorted([ids['in']['id'], ids['unpaid']['id']])
    assert {k: sorted(v) for k, v in names().items()} == {k: both for k in names()}      # in once it is paid


def test_a_round_that_closes_doesnt_put_out_a_team_that_hasnt_paid(entries):
    import services_rounds
    db = entries['db']
    event_id, ids = entries['event'](total_rounds=2, active_round=1)
    db.collection('registrations').document(ids['in']['id']).update(
        {'attendance': 'Present', 'scores': {'judge@test.edu': 8}})
    rows = services_rounds.round_teams(db, event_id, entries['stored'](event_id))
    assert [r['id'] for r in rows] == [ids['in']['id']]


@pytest.mark.parametrize('path,fields', [
    ('/tech/{}/test', {}),
    ('/tech/{}/challenges', {}),
    ('/hackathon/{}', {'event_type': 'hackathon'}),
])
def test_the_page_says_the_payment_is_missing_and_opens_once_it_is_paid(entries, path, fields):
    db, app = entries['db'], entries['app']
    event_id, ids = entries['event'](**fields)
    url = path.format(event_id)
    lead = _login(app, ids['unpaid']['lead'], 'Student')
    resp = lead.get(url)
    assert resp.status_code == 302 and resp.headers['Location'].endswith(f"/payment/pay/{ids['unpaid']['id']}")
    assert "finish the payment" in _says(lead)

    # Their UPI payment is with the organiser: nothing more to pay
    db.collection('registrations').document(ids['unpaid']['id']).update({'payment_status': 'UPI paid, being verified'})
    resp = lead.get(url)
    assert resp.status_code == 302 and '/payment/' not in resp.headers['Location']
    assert 'organiser is checking your payment' in _says(lead)

    # A member can't pay for the team
    mate = _login(app, ids['unpaid']['mate'], 'Student')
    db.collection('registrations').document(ids['unpaid']['id']).update({'payment_status': 'Pending'})
    resp = mate.get(url)
    assert resp.status_code == 302 and '/payment/' not in resp.headers['Location']
    assert 'your team lead' in _says(mate)

    db.collection('registrations').document(ids['unpaid']['id']).update({'status': 'confirmed'})
    assert '/payment/' not in (lead.get(url).headers.get('Location') or '')
    assert 'payment' not in _says(lead)


def test_a_seat_held_for_payment_still_counts_for_clashes_and_keeps_its_problem_statement(entries):
    import services_hackathon
    import services_timetable
    event_id, ids = entries['event']()
    assert ids['unpaid']['lead'] in services_timetable._registered(entries['db'], event_id)
    assert 'pending_payment' not in services_hackathon.INACTIVE     # a freed choice is for a cancelled team only


def test_a_judge_isnt_given_an_entry_that_isnt_in_the_event(entries):
    from routes_judge import judge_teams
    db = entries['db']
    event_id, ids = entries['event'](active_round=1)
    for who in ids:
        db.collection('registrations').document(ids[who]['id']).update(
            {'attendance': 'Present', 'current_round': 1, 'assigned_judge_email': 'judge@test.edu'})
    listed = [rid for rid, _ in judge_teams(event_id, entries['stored'](event_id), 'judge@test.edu')]
    assert listed == [ids['in']['id']]
