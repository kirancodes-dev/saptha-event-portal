"""
tests/test_upi.py — UPG-533: UPI payments without a gateway, on the real
database layer.

  1. The organiser sets a UPI ID (checked); no one else on the event can.
  2. Checkout shows the QR and the upi:// link for the exact fee; the QR is
     priced on the server for this payer's pending registration only.
  3. A UTR holds the seat (pending_payment, counted) and is stored encrypted;
     a wrong-format or reused UTR is refused. No ticket goes out yet.
  4. A bank statement CSV verifies UTRs with the right amount (the seat is
     confirmed and the ticket queued); a different amount is flagged, not
     verified. A manual "not received" keeps the seat held.
  5. Demo mode (PAYMENT_SIMULATION, never in production) verifies at once.
"""
import pytest

import services_upi as upi
from tests.test_integration_flow import _login, _unique, _user
from tests.test_payments_secure import _regs, _start


@pytest.fixture
def mail(real_app, monkeypatch):
    """The ticket and receipt tasks payments queue, captured."""
    import routes_payment
    queued = []

    class FakeTask:
        def __init__(self, name):
            self.name = name

        def delay(self, *a, **k):
            queued.append((self.name, k))

    for name in ('send_ticket_email_task', 'send_ticket_whatsapp_task', 'send_payment_receipt_email_task',
                 'send_payment_receipt_whatsapp_task'):
        monkeypatch.setattr(routes_payment, name, FakeTask(name))
    return queued


@pytest.fixture
def real_mode(monkeypatch):
    monkeypatch.delenv('PAYMENT_SIMULATION', raising=False)
    monkeypatch.delenv('UPI_VERIFIER', raising=False)


OWNERS = {}


def _upi_event(flask_app, db, fee=250):
    """A paid event taking UPI; its hosting SPOC's client is in OWNERS."""
    from tests.test_integration_flow import _create_event
    spoc = f"{_unique('upihost')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    event_id = _create_event(owner, db, _unique('UPI Event'), '2030-06-01', fee=fee, team=False)
    db.collection('events').document(event_id).update({'upi': {'vpa': 'techclub@okaxis', 'payee': 'Tech Club'}})
    OWNERS[event_id] = owner
    return event_id


def _utr():
    import random
    return ''.join(random.choice('0123456789') for _ in range(12))


def test_pay_link_carries_the_exact_amount_and_payee():
    link = upi.pay_link('techclub@okaxis', 'Tech Club', 250, 'SapthaEvent REG-1')
    assert link.startswith('upi://pay?pa=techclub@okaxis&pn=Tech%20Club&am=250.00&cu=INR&tn=')
    assert upi.qr_png(link)[:8] == b'\x89PNG\r\n\x1a\n'


def test_organiser_sets_a_checked_upi_id_and_others_cannot(real_app, real_mode):
    flask_app, db = real_app
    spoc = f"{_unique('upispoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    from tests.test_integration_flow import _create_event
    event_id = _create_event(owner, db, _unique('UPI Cup'), '2030-06-01', fee=200, team=False)

    assert owner.get(f'/payment/upi/settings/{event_id}').status_code == 200
    owner.post(f'/payment/upi/settings/{event_id}', data={'vpa': 'not a upi id', 'payee': 'X'})
    assert not (db.collection('events').document(event_id).get().to_dict().get('upi') or {}).get('vpa')
    owner.post(f'/payment/upi/settings/{event_id}', data={'vpa': 'club@oksbi', 'payee': 'Club'})
    assert db.collection('events').document(event_id).get().to_dict()['upi'] == {'vpa': 'club@oksbi', 'payee': 'Club'}

    other = f"{_unique('otherspoc')}@test.edu"
    _user(db, other, 'ClubSPOC')
    stranger = _login(flask_app, other, 'ClubSPOC')
    assert stranger.post(f'/payment/upi/settings/{event_id}', data={'vpa': 'thief@okaxis'}).status_code == 403
    assert stranger.get(f'/payment/upi/review/{event_id}').status_code == 403


def test_checkout_shows_the_qr_for_the_exact_fee(real_app, real_mode, mail):
    flask_app, db = real_app
    event_id = _upi_event(flask_app, db, fee=250)
    page = _start(flask_app, event_id).get(f'/payment/checkout/{event_id}').get_data(as_text=True)
    assert f'/payment/upi/qr/{event_id}.png' in page
    assert 'upi://pay?pa=techclub@okaxis&amp;pn=Tech%20Club&amp;am=250.00' in page
    assert 'name="utr"' in page

    client = _start(flask_app, event_id)
    resp = client.get(f'/payment/upi/qr/{event_id}.png')
    assert resp.status_code == 200 and resp.data[:4] == b'\x89PNG'
    assert 'no-store' in resp.headers['Cache-Control']
    # No pending registration for this event: no QR
    assert flask_app.test_client().get(f'/payment/upi/qr/{event_id}.png').status_code == 404


def test_a_utr_holds_the_seat_encrypted_and_never_confirms_it(real_app, real_mode, mail):
    flask_app, db = real_app
    event_id = _upi_event(flask_app, db, fee=250)
    client = _start(flask_app, event_id)

    assert client.post(f'/payment/upi/pay/{event_id}', data={'utr': '12345'}).status_code == 302
    assert _regs(db, event_id) == []

    utr = _utr()
    resp = client.post(f'/payment/upi/pay/{event_id}', data={'utr': utr})
    assert resp.status_code == 200 and utr[-4:] in resp.get_data(as_text=True)
    [reg] = _regs(db, event_id)
    assert reg['status'] == 'pending_payment' and reg['payment_method'] == 'UPI'
    assert int(db.collection('events').document(event_id).get().to_dict()['registration_count']) == 1
    assert not [m for m in mail if m[0] == 'send_ticket_email_task']

    [pay] = [d.to_dict() for d in db.collection('upi_payments').where('event_id', '==', event_id).stream()]
    assert pay['status'] == 'submitted' and pay['amount_inr'] == 250
    assert utr not in str(pay) and pay['utr_last4'] == utr[-4:]

    again = _start(flask_app, event_id)
    again.post(f'/payment/upi/pay/{event_id}', data={'utr': utr})
    assert len(_regs(db, event_id)) == 1          # a reused UTR holds nothing


def _paid(flask_app, db, event_id):
    client = _start(flask_app, event_id)
    utr = _utr()
    client.post(f'/payment/upi/pay/{event_id}', data={'utr': utr})
    return utr


def test_statement_csv_verifies_matching_utrs_and_flags_a_wrong_amount(real_app, real_mode, mail):
    flask_app, db = real_app
    event_id = _upi_event(flask_app, db, fee=250)
    good, short, absent = _paid(flask_app, db, event_id), _paid(flask_app, db, event_id), _paid(flask_app, db, event_id)
    owner = OWNERS[event_id]

    page = owner.get(f'/payment/upi/review/{event_id}').get_data(as_text=True)
    assert good in page and '3</strong> payments waiting' in page   # organisers see the UTR

    statement = (f"Date,Narration,Ref No,Withdrawal,Deposit\n"
                 f"01/06/2030,UPI/{good}/Pay Er,{good},,\"250.00\"\n"
                 f"01/06/2030,UPI/{short}/Pay Er,{short},,100.00\n").encode()
    import io
    resp = owner.post(f'/payment/upi/review/{event_id}', data={
        'action': 'statement', 'statement': (io.BytesIO(statement), 'statement.csv')},
        content_type='multipart/form-data', follow_redirects=True)
    assert '1 verified, 1 with a different amount, 1 not on it yet' in resp.get_data(as_text=True)

    pays = {upi.crypto.decrypt(p['utr_enc']): p for p in
            (d.to_dict() for d in db.collection('upi_payments').where('event_id', '==', event_id).stream())}
    assert pays[good]['status'] == 'verified' and pays[good]['method'] == 'statement'
    assert pays[short]['status'] == 'submitted' and pays[short]['flag']
    assert pays[absent]['status'] == 'submitted'
    confirmed = [r for r in _regs(db, event_id) if r['status'] == 'Confirmed']
    assert len(confirmed) == 1 and confirmed[0]['payment_status'] == 'Paid (UPI)'
    assert [m for m in mail if m[0] == 'send_ticket_email_task']
    assert int(db.collection('events').document(event_id).get().to_dict()['registration_count']) == 3


def test_manual_verify_and_not_received(real_app, real_mode, mail, monkeypatch):
    flask_app, db = real_app
    import utils_email
    told = []
    monkeypatch.setattr(utils_email, 'send_email_notification',
                        lambda to, subject, message, event_name='': told.append((subject, message)) or True)
    event_id = _upi_event(flask_app, db, fee=250)
    one, two = _paid(flask_app, db, event_id), _paid(flask_app, db, event_id)
    owner = OWNERS[event_id]
    ids = {upi.crypto.decrypt(d.to_dict()['utr_enc']): d.id
           for d in db.collection('upi_payments').where('event_id', '==', event_id).stream()}
    owner.post(f'/payment/upi/review/{event_id}', data={'action': 'verify', 'payment_id': ids[one]})
    owner.post(f'/payment/upi/review/{event_id}', data={'action': 'reject', 'payment_id': ids[two],
                                                         'reason': 'Not in bank app'})
    statuses = sorted(r['status'] for r in _regs(db, event_id))
    assert statuses == ['Confirmed', 'pending_payment']
    [(subject, message)] = told      # the payer whose UTR wasn't found is told, with a way to pay again
    assert "couldn't find your payment" in subject and two[-4:] in message
    assert 'Not in bank app' in message and '/payment/pay/' in message
    # A payment from another event can't be decided here
    other = _upi_event(flask_app, db)
    assert owner.post(f'/payment/upi/review/{other}', data={
        'action': 'verify', 'payment_id': ids[two]}).status_code in (403, 404)


def test_demo_mode_verifies_at_once_but_never_in_production(real_app, mail, monkeypatch):
    flask_app, db = real_app
    monkeypatch.setenv('PAYMENT_SIMULATION', 'true')
    event_id = _upi_event(flask_app, db, fee=250)
    client = _start(flask_app, event_id)
    resp = client.post(f'/payment/upi/pay/{event_id}', data={'utr': _utr()})
    assert resp.status_code == 302
    [reg] = _regs(db, event_id)
    assert reg['status'] == 'Confirmed' and reg['payment_status'] == 'Paid (UPI)'

    monkeypatch.setenv('FLASK_ENV', 'production')
    assert upi.verifier_name() == 'manual'
