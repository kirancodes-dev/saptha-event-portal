"""
tests/test_event_day_load.py — UPG-523 on the real database layer: the slow
spots the event-day load test found (scripts/load_test.py) stay fixed.

  * The one-team-per-person check (QA Q-08) looks the people up instead of
    reading every registration of the event and its members.
  * A new registrant's placeholder password hash is cheap to make.
"""
import time

from werkzeug.security import check_password_hash

import db_adapter
import routes_forms
import services_accounts
from tests.test_integration_flow import _create_event, _login, _unique, _user


def _team(db, event_id, lead, members=(), status='Confirmed'):
    reg_id = _unique('REG')
    db.collection('registrations').document(reg_id).set({
        'event_id': event_id, 'lead_email': lead, 'lead_name': 'Lead', 'lead_phone': '9876543210',
        'team_name': _unique('Team'), 'status': status, 'payment_status': 'Free', 'attendance': 'Pending',
        'current_round': 1, 'is_eliminated': False,
        'members': [{'name': 'Mate', 'email': m} for m in members]})
    return reg_id


def _old_scan(db, event_id, emails):
    """The check as it was before UPG-523: every registration, every member."""
    from services_registration_edit import cancelled
    wanted = {str(e or '').strip().lower() for e in emails if str(e or '').strip()}
    for d in db.collection('registrations').where('event_id', '==', event_id).stream():
        r = d.to_dict() or {}
        if cancelled(r):
            continue
        people = {str(r.get('lead_email') or '').strip().lower()}
        people |= {str((m or {}).get('email') or '').strip().lower() for m in r.get('members') or []}
        hit = wanted & people
        if hit:
            return sorted(hit)[0]
    return ''


def test_one_team_per_person_gives_the_same_answers_and_reads_only_the_matches(real_app, monkeypatch):
    flask_app, db = real_app
    spoc = f"{_unique('loadspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    event_id = _create_event(owner, db, _unique('Load Team Event'), '2099-01-10', team=True)
    other_event = _create_event(owner, db, _unique('Load Other Event'), '2099-01-10', team=True)
    for i in range(120):
        _team(db, event_id, f'filler{i}-{event_id[:6]}@test.edu', members=[f'fmate{i}-{event_id[:6]}@test.edu'])
    _team(db, event_id, 'Lead.One@Test.edu', members=['mate.one@test.edu', ' Mate.Two@test.edu '])
    _team(db, event_id, 'gone@test.edu', members=['gonemate@test.edu'], status='Cancelled')
    _team(db, other_event, 'elsewhere@test.edu', members=['elsemate@test.edu'])

    asks = [['lead.one@test.edu'], ['MATE.ONE@test.edu'], ['mate.two@test.edu'], ['new@test.edu', 'mate.one@test.edu'],
            ['gone@test.edu'], ['gonemate@test.edu'], ['elsewhere@test.edu'], ['elsemate@test.edu'],
            ['nobody@test.edu'], ['', None], ['filler7-' + event_id[:6] + '@test.edu']]
    with flask_app.test_request_context():
        expected = [_old_scan(db, event_id, a) for a in asks]
        reads = []
        original = db_adapter.SQLDocumentReference._record_to_dict
        monkeypatch.setattr(db_adapter.SQLDocumentReference, '_record_to_dict',
                            lambda self, *a, **k: reads.append(1) or original(self, *a, **k))
        got = [routes_forms.on_a_team_for(event_id, a) for a in asks]
    assert got == expected
    assert got[:4] == ['lead.one@test.edu', 'mate.one@test.edu', 'mate.two@test.edu', 'mate.one@test.edu']
    assert got[4:10] == [''] * 6
    assert len(reads) <= len(asks)   # one per matching team; it was 123 for each ask (every registration)


def test_registering_stays_fast_as_the_event_fills(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('loadspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    event_id = _create_event(owner, db, _unique('Load Fill Event'), '2099-01-10', team=False)
    db.collection('events').document(event_id).update({'max_participants': 5000})
    visitor = flask_app.test_client()

    def register(i):
        t = time.perf_counter()
        resp = visitor.post(f'/forms/submit/{event_id}', data={
            'privacy_consent': 'yes', 'full_name': 'Fill Er', 'email': f'fill{i}-{event_id[:6]}@test.edu',
            'phone': '9876543210', 'usn': f'1SN24CS{i:04d}'})
        assert resp.headers['Location'] == '/registration/confirmed'
        return time.perf_counter() - t

    early = sorted(register(i) for i in range(5))[2]
    for i in range(400):
        _team(db, event_id, f'busy{i}-{event_id[:6]}@test.edu')
    late = sorted(register(100 + i) for i in range(5))[2]
    # Before UPG-523 a registration at 400 others took ~8 times as long as the first
    assert late < early * 3 + 0.05, (early, late)
    # And the same person still can't register twice
    visitor.post(f'/forms/submit/{event_id}', data={
        'privacy_consent': 'yes', 'full_name': 'Fill Er', 'email': f'fill1-{event_id[:6]}@test.edu',
        'phone': '9876543210', 'usn': '1SN24CS0001'})
    regs = [d for d in db.collection('registrations').where('event_id', '==', event_id).stream()
            if d.to_dict().get('lead_email') == f'fill1-{event_id[:6]}@test.edu']
    assert len(regs) == 1


def test_a_new_registrants_placeholder_password_is_cheap_and_unguessable(real_app):
    flask_app, db = real_app
    email = f"{_unique('placeholder')}@test.edu"
    with flask_app.app_context():
        assert services_accounts.create_unverified_account(db, email, 'Place Holder', '9876543210')
    stored = db.collection('users').document(email).get().to_dict()['password']
    assert stored.startswith('pbkdf2:sha256:1000$')
    assert not check_password_hash(stored, '') and not check_password_hash(stored, email)
    t = time.perf_counter()
    services_accounts.generate_password_hash('x' * 43, method=services_accounts.UNUSABLE_HASH)
    assert time.perf_counter() - t < 0.05
