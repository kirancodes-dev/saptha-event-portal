"""UPG-520: hardening of what UPG-501..515 added.

Budgets refuse absurd amounts, approvals refuse the organiser deciding their
own event and a step decided twice, the approval page only sends you back to
this site, coupons refuse bad numbers and codes, the room calendar survives a
typed year 0001, and the side menu speaks Kannada and Hindi to students.
"""
import datetime

import pytest

import services_approval
import services_budget as sb
import services_menu
import services_room_calendar as rc
from tests.test_integration_flow import _create_event, _login, _unique, _user


# ── Budgets ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('raw', ['inf', '-inf', 'nan', '1e12', '-5', '0', 'abc', '', None])
def test_budget_refuses_amounts_that_are_not_real_rupees(raw):
    assert sb._money(raw) is None or sb._money(raw) == 0


@pytest.mark.parametrize('raw,want', [('2500', 2500), ('2,500.50', 2500.5), ('₹ 1,200', 1200),
                                      ('100000000', 100_000_000)])
def test_budget_takes_rupees_with_commas_and_the_sign(raw, want):
    assert sb._money(raw) == want


def test_budget_screen_shows_a_clear_message_and_saves_nothing(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    c = _login(flask_app, spoc, 'ClubSPOC')
    eid = _create_event(c, db, _unique('Budget hard'), '2031-04-01', team=False)
    for amount in ('inf', '1e15', '-200'):
        resp = c.post(f'/budgets/{eid}/add', data={'kind': 'expense', 'category': 'Food',
                                                   'label': '', 'amount': amount, 'bill_no': ''},
                      follow_redirects=True)
        assert resp.status_code == 200
        assert 'up to ₹10 crore'.encode() in resp.data
    assert sb.items(db, eid) == []


# ── Approvals ───────────────────────────────────────────────────────────────

@pytest.fixture
def chain_setup(real_app):
    flask_app, db = real_app
    services_approval.save_chain(db, [])
    admin, spoc, dean = (f"{_unique(p)}@test.edu" for p in ('adm', 'spoc', 'dean'))
    _user(db, admin, 'SuperAdmin')
    _user(db, spoc, 'ClubSPOC')
    _user(db, dean, 'EventCoordinator')
    c = {'admin': _login(flask_app, admin, 'SuperAdmin'), 'spoc': _login(flask_app, spoc, 'ClubSPOC'),
         'dean': _login(flask_app, dean, 'EventCoordinator')}
    # The organiser is also listed as the first step's approver
    c['admin'].post('/admin/approval_chain', data={'name_0': 'Head of department', 'approvers_0': spoc,
                                                   'name_1': 'Dean', 'approvers_1': dean})
    title = _unique('Own event')
    resp = c['spoc'].post('/spoc/create_event', data={
        'title': title, 'category': 'Technical', 'description': 'd', 'rules': 'r',
        'date': '2031-03-10', 'time': '10:00', 'reg_deadline': '2031-03-09', 'venue': 'Hall A',
        'participation_type': 'Individual', 'team_min': '1', 'team_max': '1',
        'max_participants': '50', 'reg_fee': '0', 'visibility': 'public'})
    assert resp.status_code == 302
    eid = [d.id for d in db.collection('events').where('title', '==', title).stream()][0]
    c['spoc'].post(f'/spoc/event/{eid}/publish')
    yield db, c, eid
    services_approval.save_chain(db, [])


def _status(db, eid):
    return (db.collection('events').document(eid).get().to_dict() or {}).get('status')


def test_organiser_cannot_approve_their_own_event(chain_setup):
    db, c, eid = chain_setup
    assert _status(db, eid) == 'pending_approval'
    resp = c['spoc'].post(f'/approvals/{eid}/approve', follow_redirects=True)
    assert b'another approver decides this step' in resp.data
    ev = db.collection('events').document(eid).get().to_dict()
    assert ev['status'] == 'pending_approval'
    assert not (ev.get('approval') or {}).get('history')
    # A SuperAdmin still can
    c['admin'].post(f'/approvals/{eid}/approve', data={'step': '0'})
    assert len(db.collection('events').document(eid).get().to_dict()['approval']['history']) == 1


def test_a_step_decided_twice_counts_once(chain_setup):
    db, c, eid = chain_setup
    c['admin'].post(f'/approvals/{eid}/approve', data={'step': '0'})
    # The same page, submitted again (a double click): refused, nothing more happens
    resp = c['admin'].post(f'/approvals/{eid}/approve', data={'step': '0'}, follow_redirects=True)
    assert b'Someone decided this step a moment ago' in resp.data
    assert _status(db, eid) == 'pending_approval'
    resp = c['admin'].post(f'/approvals/{eid}/reject', data={'step': '0', 'reason': 'late'})
    assert _status(db, eid) == 'pending_approval'
    # The dean's own page shows step 2, and their decision goes through
    assert b'name="step" value="1"' in c['dean'].get('/approvals').data
    c['dean'].post(f'/approvals/{eid}/approve', data={'step': '1'})
    assert _status(db, eid) == 'published'


@pytest.mark.parametrize('target', ['https://evil.example/x', '//evil.example', '/\\evil.example', 'javascript:alert(1)'])
def test_approval_only_sends_you_back_to_this_site(chain_setup, target):
    db, c, eid = chain_setup
    resp = c['admin'].post(f'/approvals/{eid}/reject', data={'reason': '', 'next': target})
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/approvals')
    resp = c['admin'].post(f'/approvals/{eid}/reject', data={'reason': '', 'next': '/spoc/dashboard'})
    assert resp.headers['Location'].endswith('/spoc/dashboard')


# ── Coupons ─────────────────────────────────────────────────────────────────

@pytest.fixture
def coupon_setup(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    c = _login(flask_app, spoc, 'ClubSPOC')
    eid = _create_event(c, db, _unique('Coupon hard'), '2031-05-01', fee=200, team=False)
    return db, c, eid


def _codes(db, eid):
    return sorted(d.to_dict()['code'] for d in db.collection('coupons').where('event_id', '==', eid).stream())


@pytest.mark.parametrize('body', [
    {'discount_value': 'inf'}, {'discount_value': 'nan'}, {'discount_value': 'ten'},
    {'max_uses': '0'}, {'max_uses': '1.5'}, {'max_uses': 'lots'}, {'max_uses': 'inf'},
    {'code': 'A'}, {'code': 'TWO WORDS'}, {'code': '<b>X</b>'}, {'code': 'X' * 40},
])
def test_json_coupon_refuses_bad_values_with_a_400(coupon_setup, body):
    db, c, eid = coupon_setup
    data = {'event_id': eid, 'code': _unique('OK').upper().replace('_', '')[:16],
            'discount_type': 'percentage', 'discount_value': 10, 'max_uses': 5}
    data.update(body)
    resp = c.post('/coupons/create', json=data)
    assert resp.status_code == 400, resp.data
    assert resp.get_json()['error']
    assert _codes(db, eid) == []


def test_json_coupon_still_takes_good_values(coupon_setup):
    db, c, eid = coupon_setup
    resp = c.post('/coupons/create', json={'event_id': eid, 'code': 'early-50', 'discount_type': 'fixed',
                                          'discount_value': '50', 'max_uses': '20'})
    assert resp.status_code in (200, 201), resp.data
    assert _codes(db, eid) == ['EARLY-50']


@pytest.mark.parametrize('form,message', [
    ({'code': 'A', 'discount_value': '10'}, b'3 to 24 letters or digits'),
    ({'code': 'HALF', 'discount_value': '10', 'max_uses': '2.5'}, b'as a whole number'),
    ({'code': 'HALF', 'discount_value': 'inf'}, b'Enter a discount above zero'),
])
def test_coupon_screen_explains_bad_values(coupon_setup, form, message):
    db, c, eid = coupon_setup
    resp = c.post(f'/coupons/event/{eid}/new', data=dict({'discount_type': 'percentage'}, **form),
                  follow_redirects=True)
    assert resp.status_code == 200 and message in resp.data
    assert _codes(db, eid) == []


# ── Room calendar ───────────────────────────────────────────────────────────

@pytest.mark.parametrize('typed', ['0001-01-01', '9999-12-31'])
def test_room_calendar_survives_a_mistyped_year(real_app, typed):
    flask_app, db = real_app
    admin = f"{_unique('adm')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    today = datetime.date(2031, 1, 1)
    assert rc.week_start(typed, today=today) == datetime.date(2030, 12, 30)
    assert _login(flask_app, admin, 'SuperAdmin').get(f'/admin/venues/calendar?week={typed}').status_code == 200


# ── Side menu in Kannada and Hindi ──────────────────────────────────────────

def test_every_student_and_visitor_menu_line_is_translated():
    for role, signed_in in (('Student', True), ('Participant', True), ('', False)):
        for locale in ('kn', 'hi'):
            en = services_menu.menu_for(role, signed_in)
            local = services_menu.localised(en, locale)
            assert [i['href'] for s in local for i in s['items']] == [i['href'] for s in en for i in s['items']]
            for s_en, s_loc in zip(en, local):
                assert s_loc['title'] != s_en['title']
                for a, b in zip(s_en['items'], s_loc['items']):
                    assert b['label'] != a['label'] and b['detail'] != a['detail']


def test_english_and_staff_menus_are_unchanged():
    en = services_menu.menu_for('ClubSPOC', True)
    assert services_menu.localised(en, 'en') is en
    staff = services_menu.localised(en, 'kn')
    assert [i['href'] for s in staff for i in s['items']] == [i['href'] for s in en for i in s['items']]


def test_student_sees_the_menu_in_kannada(real_app):
    flask_app, db = real_app
    student = f"{_unique('stu')}@test.edu"
    _user(db, student, 'Student')
    c = _login(flask_app, student, 'Student')
    with c.session_transaction() as s:
        s['locale'] = 'kn'
    page = c.get('/participant/dashboard').get_data(as_text=True)
    assert 'ನನ್ನ ಸ್ಥಳ' in page and 'ಪ್ರಮಾಣಪತ್ರಗಳು' in page
    with c.session_transaction() as s:
        s['locale'] = 'hi'
    assert 'प्रमाणपत्र' in c.get('/participant/dashboard').get_data(as_text=True)
