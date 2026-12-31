"""
UPG-517: the office's cancel behaves like the student's own (QA Q-29), a room
with bookings can't be deleted with them (QA Q-30), and the showcase issues
its certificates (QA Q-31).

Run: python -m pytest -o addopts="" -q tests/test_admin_cancel_and_rooms.py
"""
import pathlib

from tests.test_e2e_admin import _admin, _setup_event
from tests.test_integration_flow import _unique


def _count(db, event_id):
    return int(db.collection('events').document(event_id).get().to_dict().get('registration_count') or 0)


def test_the_office_cancel_frees_the_seat_once_and_tells_the_lead(real_app, monkeypatch):
    flask_app, db = real_app
    _, _, student, _, event_id, reg_id = _setup_event(flask_app, db)
    sent = []
    import utils_email
    monkeypatch.setattr(utils_email, 'send_email_notification',
                        lambda to, subject, message, event_name='': sent.append((to, subject, message)) or True)
    _, admin_c = _admin(flask_app, db)
    before = _count(db, event_id)
    admin_c.post(f'/admin/registrations/{reg_id}/cancel', data={'reason': 'Duplicate entry'})
    reg = db.collection('registrations').document(reg_id).get().to_dict()
    assert str(reg['status']).lower() == 'cancelled' and reg['cancel_reason'] == 'Duplicate entry'
    assert _count(db, event_id) == before - 1
    assert [t for t, _, _ in sent] == [student]
    assert 'Duplicate entry' in sent[0][2]
    # a second click frees nothing and sends nothing
    admin_c.post(f'/admin/registrations/{reg_id}/cancel', data={'reason': 'Again'})
    assert _count(db, event_id) == before - 1
    assert len(sent) == 1


def test_a_cancelled_registration_cannot_be_marked_present(real_app):
    flask_app, db = real_app
    _, _, _, _, _, reg_id = _setup_event(flask_app, db)
    _, admin_c = _admin(flask_app, db)
    admin_c.post(f'/admin/registrations/{reg_id}/cancel', data={'reason': 'Duplicate'})
    admin_c.post(f'/admin/registrations/{reg_id}/attendance', data={'attendance': 'present'})
    assert db.collection('registrations').document(reg_id).get().to_dict().get('attendance') != 'Present'


def test_the_student_sees_a_cancelled_ticket_with_no_qr(real_app):
    flask_app, db = real_app
    _, _, _, stu_c, _, reg_id = _setup_event(flask_app, db)
    page = stu_c.get(f'/ticket/{reg_id}').get_data(as_text=True)
    assert 'data-ticket-cancelled' not in page
    _, admin_c = _admin(flask_app, db)
    admin_c.post(f'/admin/registrations/{reg_id}/cancel', data={'reason': 'Duplicate'})
    resp = stu_c.get(f'/ticket/{reg_id}')
    page = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-ticket-cancelled' in page and 'Duplicate' in page
    assert 'Awaiting Confirmation' not in page
    assert 'Scan at venue entry' not in page


def _room(admin_c, db):
    campus = _unique('campus').lower()
    admin_c.post('/admin/venues/campus/create', data={'name': campus})
    block = _unique('Block')
    admin_c.post('/admin/venues/building/create', data={'campus_id': campus, 'name': block})
    building = 'bldg_' + block.lower().replace(' ', '-')
    name = _unique('Hall')
    admin_c.post('/admin/venues/room/create', data={'building_id': building, 'name': name, 'capacity': '60'})
    return [r.id for r in db.collection('rooms').stream() if (r.to_dict() or {}).get('name') == name][0]


def test_a_room_with_bookings_is_not_deleted_with_them(real_app):
    flask_app, db = real_app
    _, admin_c = _admin(flask_app, db)
    room_id = _room(admin_c, db)
    booking = _unique('bk')
    db.collection('venue_bookings').document(booking).set({'room_id': room_id, 'status': 'confirmed',
                                                          'date': '2027-01-10', 'start': '10:00', 'end': '12:00'})
    resp = admin_c.post(f'/admin/venues/room/{room_id}/delete', follow_redirects=True)
    assert 'This room has 1 booking' in resp.get_data(as_text=True)   # it told to use the calendar, which can't (UPG-842)
    assert db.collection('rooms').document(room_id).get().exists
    assert db.collection('venue_bookings').document(booking).get().exists
    # once the booking is cancelled the room can go
    db.collection('venue_bookings').document(booking).update({'status': 'cancelled'})
    admin_c.post(f'/admin/venues/room/{room_id}/delete')
    assert not db.collection('rooms').document(room_id).get().exists


def test_the_showcase_signs_before_it_issues_certificates():
    seed = pathlib.Path(__file__).resolve().parent.parent / 'seeds' / 'showcase.py'
    text = seed.read_text()
    signs, issues = text.index('services_signatories.add('), text.index('/spoc/bulk_certs/')
    assert signs < issues
