"""
tests/test_ticket_pass.py — the ticket's pass page and the ticket engine's own
check-in: after a transfer they belong to the new holder (UPG-189), no two
tickets share a code (UPG-768), and a pass gives away no address, no other
event facts, and nothing to somebody trying out codes (UPG-853)
"""
import base64
import datetime
import json

import pytest

import services_entry
from services_ticket import TicketService
from tests.test_ticket_transfer import _person, _reg, _transfer, trip   # noqa: F401  (fixture)


def _ticket(t):
    doc = next(iter(t['db'].collection('tickets').where('event_id', '==', t['event_id']).stream()))
    return dict(doc.to_dict(), id=doc.id)


def _today(t):
    """The event is today: the QR shows and people are let in."""
    t['db'].collection('events').document(t['event_id']).update({'date': datetime.date.today().isoformat()})


def _pass(client, code):
    return client.get(f'/ticket/api/wallet/{code}')


def test_after_a_transfer_the_pass_is_the_new_holders(trip):   # noqa: F811
    t, before = trip, _ticket(trip)
    assert _pass(t['holder_client'], before['id']).status_code == 200
    new, new_client = _person(t['db'], t['app'], 'nita')
    assert _transfer(t, t['holder_client'], new).status_code in (302, 303)
    _today(t)

    # the earlier holder: not by its number, not by its code
    for path in (f"/ticket/wallet/{before['id']}", f"/ticket/api/wallet/{before['id']}"):
        assert t['holder_client'].get(path).status_code == 403, path
    assert t['app'].test_client().get(f"/ticket/wallet/{before['ticket_code']}").status_code == 404

    after = _ticket(t)   # one ticket still, so the organiser's numbers stay right
    assert after['id'] == before['id'] and after['user_email'] == new and after['lead_name'] == 'Nita'
    page = new_client.get(f"/ticket/wallet/{after['id']}")
    assert page.status_code == 200 and b'id="qr-image"' in page.data and b'Nita' in page.data
    assert _reg(t)['ticket_code'] == after['ticket_code'] != before['ticket_code']

    # at the door: the earlier QR is refused by every scanner, the new one works
    refused = t['staff'].post(f"/ticket/api/verify/{before['signed_token']}")
    assert refused.status_code == 409 and refused.get_json()['status'] == 'transferred'
    with t['app'].app_context():
        for kept in (before['signed_token'], before['ticket_code']):
            assert TicketService.checkin_ticket(t['db'], kept, event_id=t['event_id'])['status'] == 'invalid', kept
    assert _reg(t).get('attendance') != 'Present'
    assert t['staff'].post(f"/ticket/api/verify/{after['signed_token']}").get_json()['status'] == 'success'


def test_a_transferred_ticket_works_in_the_apps_check_in(trip):   # noqa: F811
    t = trip
    new, _client = _person(t['db'], t['app'], 'nila')
    _transfer(t, t['holder_client'], new)
    with t['app'].app_context():
        assert TicketService.checkin_ticket(t['db'], _ticket(t)['signed_token'],
                                            event_id=t['event_id'])['status'] == 'success'


def _codes(monkeypatch, *codes):
    left = list(codes)
    monkeypatch.setattr(TicketService, 'new_code', classmethod(lambda cls, event_id: left.pop(0)))


def test_a_code_that_is_taken_is_drawn_again(trip, monkeypatch):   # noqa: F811
    t, first = trip, _ticket(trip)
    _codes(monkeypatch, first['ticket_code'], first['ticket_code'], 'TKT-FREE-ABCDEFGHJK')
    with t['app'].app_context():
        second = TicketService.issue_ticket(t['db'], event_id=t['event_id'], registration_id=t['reg_id'],
                                            user_email='a@test.edu', lead_name='A')
    assert second['ticket_code'] == 'TKT-FREE-ABCDEFGHJK'
    assert t['db'].collection('tickets').document(second['id']).get().exists
    _codes(monkeypatch, *[first['ticket_code']] * 20)
    with t['app'].app_context(), pytest.raises(RuntimeError):
        TicketService.free_code(t['db'], t['event_id'])


def test_moving_up_from_the_waiting_list_survives_a_taken_code(trip, monkeypatch):   # noqa: F811
    t, first = trip, _ticket(trip)
    db = t['db']
    db.collection('events').document(t['event_id']).update({'max_participants': 1, 'capacity': 1})
    waiting, client = _person(db, t['app'], 'wanda')
    joined = client.post(f"/waitlist/join/{t['event_id']}", json={'name': 'Wanda', 'phone': '9876543210'})
    assert joined.status_code in (200, 201), joined.data[:200]
    _codes(monkeypatch, first['ticket_code'], 'TKT-WAIT-ABCDEFGHJK')
    assert t['spoc'].post(f"/waitlist/promote/{t['event_id']}").status_code == 200
    mine = [d.to_dict() for d in db.collection('tickets').where('event_id', '==', t['event_id']).stream()
            if d.to_dict().get('user_email') == waiting]
    assert [m['ticket_code'] for m in mine] == ['TKT-WAIT-ABCDEFGHJK']


def test_a_code_cannot_be_tried_out(trip):   # noqa: F811
    t, ticket = trip, _ticket(trip)
    ending = ticket['ticket_code'].rsplit('-', 1)[-1]
    assert len(ending) >= 10 and len(TicketService.CODE_LETTERS) >= 30   # over 10**14 endings
    assert not set('01IO') & set(ending)

    # a ticket from before, with its six characters, asks a visitor to sign in
    t['db'].collection('tickets').document(ticket['id']).update({'ticket_code': 'TKT-OLDEVENT-A1B2C3'})
    visitor = t['app'].test_client()
    assert visitor.get('/ticket/wallet/TKT-OLDEVENT-A1B2C3').headers['Location'] == '/login'
    assert _pass(visitor, 'TKT-OLDEVENT-A1B2C3').status_code == 403
    assert _pass(t['holder_client'], 'TKT-OLDEVENT-A1B2C3').status_code == 200


def test_trying_many_codes_is_stopped(trip):   # noqa: F811
    from extensions import limiter
    was, limiter.enabled = limiter.enabled, True
    try:
        visitor = trip['app'].test_client()
        for path in ('/ticket/wallet/TKT-X-', '/ticket/api/wallet/TKT-X-'):
            answers = [visitor.get(f'{path}{n}', environ_base={'REMOTE_ADDR': '198.51.100.77'}).status_code
                       for n in range(32)]
            assert answers[0] == 404 and answers[-1] == 429, path
    finally:
        limiter.enabled = was


def test_a_pass_in_json_says_only_what_the_pass_shows(trip):   # noqa: F811
    t, ticket = trip, _ticket(trip)
    t['db'].collection('events').document(t['event_id']).update({
        'online_link': 'https://meet.example/secret', 'organizer': 'organiser@test.edu'})
    _today(t)
    visitor = t['app'].test_client()
    for path in (f"/ticket/api/wallet/{ticket['ticket_code']}", f"/ticket/wallet/{ticket['ticket_code']}?format=json"):
        answer = visitor.get(path)
        text = answer.get_data(as_text=True)
        assert answer.status_code == 200 and '@' not in text and 'meet.example' not in text, path
        assert ticket['signed_token'] not in text
        data = answer.get_json()['data']
        assert data['ticket']['lead_name'] == 'Hana Holder' and data['event']['title'] and data['qr_image_base64']
        assert base64.b64decode(data['qr_image_base64'])[:4] == b'\x89PNG'
        assert json.dumps(sorted(data)) == json.dumps(
            ['event', 'is_valid', 'qr_image_base64', 'refused', 'theme', 'ticket'])


def test_the_pass_shows_the_qr_on_the_days_the_ticket_does(trip):   # noqa: F811
    t, ticket = trip, _ticket(trip)   # the event is in 2030
    page = t['holder_client'].get(f"/ticket/wallet/{ticket['id']}").get_data(as_text=True)
    assert 'id="qr-image"' not in page and 'Your entry QR appears here on' in page and 'Ready for entry' not in page
    assert 'id="qr-image"' in t['spoc'].get(f"/ticket/wallet/{ticket['id']}").get_data(as_text=True)   # staff preview
    _today(t)
    assert 'id="qr-image"' in t['holder_client'].get(f"/ticket/wallet/{ticket['id']}").get_data(as_text=True)


@pytest.mark.parametrize('why', ['cancelled', 'not on the list'])
def test_the_apps_check_in_refuses_whom_the_scanner_refuses(trip, why):   # noqa: F811
    t, ticket = trip, _ticket(trip)
    _today(t)
    if why == 'cancelled':
        t['db'].collection('registrations').document(t['reg_id']).update({'status': 'cancelled'})
        says = 'This registration was cancelled; no entry.'
        page = t['holder_client'].get(f"/ticket/wallet/{ticket['id']}").get_data(as_text=True)
        assert says in page and 'id="qr-image"' not in page
    else:
        t['db'].collection('events').document(t['event_id']).update({services_entry.SWITCH: True})
        says = services_entry.REFUSED
    with t['app'].app_context():
        for scanned in (ticket['signed_token'], ticket['id'], ticket['ticket_code']):
            result = TicketService.checkin_ticket(t['db'], scanned, event_id=t['event_id'])
            assert (result['status'], result['message']) == ('invalid', says), scanned
    assert _reg(t).get('attendance') != 'Present'


def test_the_health_page_says_the_version_that_runs(trip, monkeypatch):   # noqa: F811
    import services_releases
    visitor = trip['app'].test_client()
    monkeypatch.delenv('K_REVISION', raising=False)
    assert visitor.get('/health').get_json()['version'] == services_releases.version() != ''   # UPG-793
    monkeypatch.setenv('K_REVISION', 'portal-00042')
    assert visitor.get('/health').get_json()['version'] == 'portal-00042'
