"""UPG-504: an event budget ledger: budget, expenses with bills, money in."""
from tests.test_integration_flow import _user, _login, _unique, _create_event

import services_budget as sb


def _setup(real_app):
    flask_app, db = real_app
    spoc, other, admin = (f"{_unique(p)}@test.edu" for p in ('spoc', 'other', 'adm'))
    _user(db, spoc, 'ClubSPOC')
    _user(db, other, 'ClubSPOC')
    _user(db, admin, 'SuperAdmin')
    c = {'spoc': _login(flask_app, spoc, 'ClubSPOC'), 'other': _login(flask_app, other, 'ClubSPOC'),
         'admin': _login(flask_app, admin, 'SuperAdmin')}
    eid = _create_event(c['spoc'], db, _unique('Budget fest'), '2031-04-01', team=False)
    return db, c, eid


def _add(client, eid, **kw):
    data = {'kind': 'budget', 'category': 'Food', 'label': '', 'amount': '100', 'bill_no': ''}
    data.update(kw)
    return client.post(f'/budgets/{eid}/add', data=data)


def test_summary_budget_against_actual(real_app):
    db, c, eid = _setup(real_app)
    _add(c['spoc'], eid, kind='budget', category='Food', amount='5000')
    _add(c['spoc'], eid, kind='budget', category='Prizes', amount='3000')
    _add(c['spoc'], eid, kind='expense', category='Food', amount='5600.50', bill_no='INV-22')
    _add(c['spoc'], eid, kind='expense', category='Prizes', amount='2000')
    _add(c['spoc'], eid, kind='income', category='Sponsor', amount='4000', label='Acme')
    db.collection('registrations').document(_unique('r')).set(
        {'event_id': eid, 'payment_status': 'Paid', 'amount_paid': 250, 'status': 'Confirmed'})
    s = sb.summary(db, eid)
    assert s['budget'] == 8000 and s['actual'] == 7600.5
    assert s['categories']['Food']['over'] is True
    assert s['categories']['Prizes']['left'] == 1000
    assert s['tickets'] == 250 and s['money_in'] == 4250
    assert s['balance'] == round(4250 - 7600.5, 2)
    assert s['missing_bills'] == 1
    page = c['spoc'].get(f'/budgets/{eid}').data
    assert b'id="budget-totals"' in page and b'INV-22' in page and b'no bill yet' in page


def test_bad_amounts_are_refused(real_app):
    db, c, eid = _setup(real_app)
    for amt in ('', '0', '-5', 'abc'):
        _add(c['spoc'], eid, amount=amt)
    assert sb.items(db, eid) == []


def test_only_the_owner_and_admins_see_a_budget(real_app):
    db, c, eid = _setup(real_app)
    _add(c['spoc'], eid, amount='900')
    assert c['other'].get(f'/budgets/{eid}').status_code == 403
    assert c['other'].post(f'/budgets/{eid}/add', data={'kind': 'budget', 'amount': '5'}).status_code == 403
    item = sb.items(db, eid)[0]
    assert c['other'].post(f"/budgets/item/{item['id']}/delete").status_code == 403
    assert len(sb.items(db, eid)) == 1
    assert c['admin'].get(f'/budgets/{eid}').status_code == 200
    # The SPOC's list shows only their own events
    assert eid.encode() in c['spoc'].get('/spoc/budgets').data
    assert eid.encode() not in c['other'].get('/spoc/budgets').data


def test_delete_and_admin_csv(real_app):
    db, c, eid = _setup(real_app)
    _add(c['spoc'], eid, kind='expense', amount='750', bill_no='B-1')
    item = sb.items(db, eid)[0]
    c['spoc'].post(f"/budgets/item/{item['id']}/delete")
    assert sb.items(db, eid) == []
    _add(c['spoc'], eid, kind='budget', amount='1200')
    resp = c['admin'].get('/admin/budgets?format=csv')
    assert resp.status_code == 200 and resp.mimetype == 'text/csv'
    assert b'Budget,Spent,Money in,Balance' in resp.data
    assert c['admin'].get('/admin/budgets').status_code == 200
    assert c['spoc'].get('/admin/budgets').status_code in (302, 403)
