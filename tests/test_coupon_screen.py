"""UPG-505: a coupon screen for organisers, and coupons only on your own events (QA Q-15)."""
from tests.test_integration_flow import _user, _login, _unique, _create_event


def _setup(real_app):
    flask_app, db = real_app
    spoc, other, admin = (f"{_unique(p)}@test.edu" for p in ('spoc', 'other', 'adm'))
    _user(db, spoc, 'ClubSPOC')
    _user(db, other, 'ClubSPOC')
    _user(db, admin, 'SuperAdmin')
    c = {'spoc': _login(flask_app, spoc, 'ClubSPOC'), 'other': _login(flask_app, other, 'ClubSPOC'),
         'admin': _login(flask_app, admin, 'SuperAdmin')}
    eid = _create_event(c['spoc'], db, _unique('Coupon fest'), '2031-05-01', fee=200, team=False)
    return db, c, eid


def _coupons(db, eid):
    return [d.to_dict() for d in db.collection('coupons').where('event_id', '==', eid).stream()]


def test_owner_creates_lists_and_turns_off_a_coupon(real_app):
    db, c, eid = _setup(real_app)
    assert c['spoc'].get(f'/coupons/event/{eid}').status_code == 200
    c['spoc'].post(f'/coupons/event/{eid}/new', data={'code': 'early', 'discount_type': 'percentage',
                                                      'discount_value': '20', 'max_uses': '10'})
    rows = _coupons(db, eid)
    assert len(rows) == 1 and rows[0]['code'] == 'EARLY' and rows[0]['is_active']
    assert b'EARLY' in c['spoc'].get(f'/coupons/event/{eid}').data
    # Same code twice, and bad values, are refused
    c['spoc'].post(f'/coupons/event/{eid}/new', data={'code': 'EARLY', 'discount_value': '5'})
    c['spoc'].post(f'/coupons/event/{eid}/new', data={'code': 'BIG', 'discount_value': '150'})
    c['spoc'].post(f'/coupons/event/{eid}/new', data={'code': 'NONE', 'discount_value': '0'})
    assert len(_coupons(db, eid)) == 1
    c['spoc'].post(f"/coupons/event/{eid}/{rows[0]['id']}/off")
    assert _coupons(db, eid)[0]['is_active'] is False
    assert f'/coupons/event/{eid}'.encode() in c['spoc'].get(f'/spoc/event/{eid}/review').data


def test_other_spoc_is_refused_everywhere(real_app):
    db, c, eid = _setup(real_app)
    c['spoc'].post(f'/coupons/event/{eid}/new', data={'code': 'MINE', 'discount_value': '10'})
    cid = _coupons(db, eid)[0]['id']
    o = c['other']
    assert o.get(f'/coupons/event/{eid}').status_code == 403
    assert o.post(f'/coupons/event/{eid}/new', data={'code': 'X', 'discount_value': '10'}).status_code == 403
    assert o.post(f'/coupons/event/{eid}/{cid}/off').status_code == 403
    assert o.get(f'/coupons/list/{eid}').status_code == 403
    assert o.get(f'/coupons/analytics/{eid}').status_code == 403
    assert o.put(f'/coupons/{cid}/deactivate').status_code == 403
    assert len(_coupons(db, eid)) == 1 and _coupons(db, eid)[0]['is_active']


def test_admin_can_manage_any_event(real_app):
    db, c, eid = _setup(real_app)
    assert c['admin'].get(f'/coupons/event/{eid}').status_code == 200
    resp = c['admin'].post('/coupons/create', json={'event_id': eid, 'code': 'ADM10',
                                                    'discount_type': 'fixed', 'discount_value': 10})
    assert resp.status_code == 201
    assert c['admin'].get(f'/coupons/list/{eid}').get_json()['total'] == 1
