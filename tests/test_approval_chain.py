"""UPG-503: multi-step event approval with reasons, notices and an audit trail."""
from tests.test_integration_flow import _user, _login, _unique

import pytest

import services_approval


@pytest.fixture(autouse=True)
def _no_steps_after(real_app):
    """Leave no approval steps behind for other tests, which share the database."""
    yield
    services_approval.save_chain(real_app[1], [])


def _draft(client, db, title):
    resp = client.post('/spoc/create_event', data={
        'title': title, 'category': 'Technical', 'description': 'desc', 'rules': 'rules',
        'date': '2031-03-10', 'time': '10:00', 'reg_deadline': '2031-03-09', 'venue': 'Hall A',
        'participation_type': 'Individual', 'team_min': '1', 'team_max': '1',
        'max_participants': '50', 'reg_fee': '0', 'visibility': 'public',
    })
    assert resp.status_code == 302
    ev = [d for d in db.collection('events').where('title', '==', title).stream()][0]
    return ev.id


def _status(db, eid):
    return (db.collection('events').document(eid).get().to_dict() or {}).get('status')


def _setup(real_app):
    flask_app, db = real_app
    services_approval.save_chain(db, [])   # the test database is shared: start with no steps
    admin = f"{_unique('adm')}@test.edu"
    spoc = f"{_unique('spoc')}@test.edu"
    hod = f"{_unique('hod')}@test.edu"
    dean = f"{_unique('dean')}@test.edu"
    other = f"{_unique('oth')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    _user(db, spoc, 'ClubSPOC')
    for e in (hod, dean, other):
        _user(db, e, 'EventCoordinator')
    c = {
        'admin': _login(flask_app, admin, 'SuperAdmin'),
        'spoc': _login(flask_app, spoc, 'ClubSPOC'),
        'hod': _login(flask_app, hod, 'EventCoordinator'),
        'dean': _login(flask_app, dean, 'EventCoordinator'),
        'other': _login(flask_app, other, 'EventCoordinator'),
    }
    return flask_app, db, c, {'spoc': spoc, 'hod': hod, 'dean': dean}


def _set_chain(c, people):
    resp = c['admin'].post('/admin/approval_chain', data={
        'name_0': 'Head of department', 'approvers_0': people['hod'],
        'name_1': 'Dean', 'approvers_1': people['dean'],
    })
    assert resp.status_code == 302


def test_admin_sets_steps_and_bad_steps_are_refused(real_app):
    flask_app, db, c, people = _setup(real_app)
    assert c['admin'].get('/admin/approval_chain').status_code == 200
    resp = c['admin'].post('/admin/approval_chain', data={'name_0': 'Dean', 'approvers_0': ''},
                           follow_redirects=True)
    assert b'needs at least one approver' in resp.data
    assert services_approval.get_chain(db) == []
    _set_chain(c, people)
    chain = services_approval.get_chain(db)
    assert [s['name'] for s in chain] == ['Head of department', 'Dean']
    assert chain[0]['approvers'] == [people['hod']]
    # Only admins can change the steps
    assert c['spoc'].post('/admin/approval_chain', data={'name_0': 'x', 'approvers_0': 'a@b.c'}).status_code in (302, 403)
    assert [s['name'] for s in services_approval.get_chain(db)] == ['Head of department', 'Dean']


def test_two_steps_then_published_with_history_and_audit(real_app):
    flask_app, db, c, people = _setup(real_app)
    _set_chain(c, people)
    eid = _draft(c['spoc'], db, _unique('Chain fest'))
    c['spoc'].post(f'/spoc/event/{eid}/publish')
    assert _status(db, eid) == 'pending_approval'
    review = c['spoc'].get(f'/spoc/event/{eid}/review').data
    assert b'Step 1 of 2: Head of department' in review

    # The dean is not up yet; someone outside the chain never is
    assert eid.encode() not in c['dean'].get('/approvals').data
    assert c['other'].post(f'/approvals/{eid}/approve').status_code == 403
    assert c['dean'].post(f'/approvals/{eid}/approve').status_code == 403
    assert _status(db, eid) == 'pending_approval'

    assert eid.encode() in c['hod'].get('/approvals').data
    c['hod'].post(f'/approvals/{eid}/approve')
    assert _status(db, eid) == 'pending_approval'
    assert eid.encode() in c['dean'].get('/approvals').data
    assert eid.encode() not in c['hod'].get('/approvals').data

    c['dean'].post(f'/approvals/{eid}/approve')
    ev = db.collection('events').document(eid).get().to_dict()
    assert ev['status'] == 'published'
    assert [h['decision'] for h in ev['approval']['history']] == ['approved', 'approved']
    assert [h['by'] for h in ev['approval']['history']] == [people['hod'], people['dean']]

    actions = [ (d.to_dict() or {}).get('action') for d in db.collection('audit_log').stream()]
    assert 'EVENT_APPROVAL_STEP' in actions and 'EVENT_APPROVED' in actions
    notes = [d.to_dict() for d in db.collection('notifications_v2').stream()
             if (d.to_dict() or {}).get('user_email') == people['spoc']]
    assert any('Approved' in n['title'] for n in notes)


def test_reject_needs_a_reason_and_goes_back_to_draft(real_app):
    flask_app, db, c, people = _setup(real_app)
    _set_chain(c, people)
    eid = _draft(c['spoc'], db, _unique('Reject me'))
    c['spoc'].post(f'/spoc/event/{eid}/publish')
    c['hod'].post(f'/approvals/{eid}/reject', data={'reason': ''})
    assert _status(db, eid) == 'pending_approval'
    c['hod'].post(f'/approvals/{eid}/reject', data={'reason': 'Add the faculty in charge'})
    ev = db.collection('events').document(eid).get().to_dict()
    assert ev['status'] == 'draft'
    assert ev['approval']['last_rejection']['reason'] == 'Add the faculty in charge'
    assert b'Add the faculty in charge' in c['spoc'].get(f'/spoc/event/{eid}/review').data
    notes = [d.to_dict() for d in db.collection('notifications_v2').stream()
             if (d.to_dict() or {}).get('user_email') == people['spoc']]
    assert any('Add the faculty in charge' in n['message'] for n in notes)
    actions = [(d.to_dict() or {}).get('action') for d in db.collection('audit_log').stream()]
    assert 'EVENT_REJECTED' in actions
    # Publishing again starts from step 1
    c['spoc'].post(f'/spoc/event/{eid}/publish')
    assert _status(db, eid) == 'pending_approval'
    assert eid.encode() in c['hod'].get('/approvals').data


def test_admin_can_decide_at_any_step(real_app):
    flask_app, db, c, people = _setup(real_app)
    _set_chain(c, people)
    eid = _draft(c['spoc'], db, _unique('Admin skip'))
    c['spoc'].post(f'/spoc/event/{eid}/publish')
    assert eid.encode() in c['admin'].get('/approvals').data
    c['admin'].post(f'/approvals/{eid}/approve')
    c['admin'].post(f'/approvals/{eid}/approve')
    assert _status(db, eid) == 'published'


def test_without_steps_nothing_changes_for_central_events(real_app):
    flask_app, db, c, people = _setup(real_app)
    eid = _draft(c['spoc'], db, _unique('No chain'))
    c['spoc'].post(f'/spoc/event/{eid}/publish')
    assert _status(db, eid) == 'registration_open'
    assert c['hod'].get('/approvals').status_code == 200
