"""UPG-506: on-duty letters for students and the OD list for organisers."""
from tests.test_integration_flow import _user, _login, _unique, _create_event


def _setup(real_app):
    flask_app, db = real_app
    spoc, other, lead, member, outsider = (f"{_unique(p)}@test.edu" for p in ('spoc', 'oth', 'lead', 'mem', 'out'))
    _user(db, spoc, 'ClubSPOC')
    _user(db, other, 'ClubSPOC')
    for e in (lead, member, outsider):
        _user(db, e, 'Student')
    c = {'spoc': _login(flask_app, spoc, 'ClubSPOC'), 'other': _login(flask_app, other, 'ClubSPOC'),
         'lead': _login(flask_app, lead, 'Student'), 'member': _login(flask_app, member, 'Student'),
         'outsider': _login(flask_app, outsider, 'Student')}
    title = _unique('OD hack')
    eid = _create_event(c['spoc'], db, title, '2031-06-02')
    rid = _unique('REG')
    db.collection('registrations').document(rid).set({
        'reg_id': rid, 'event_id': eid, 'event_title': title, 'team_name': 'Byte Me', 'status': 'Confirmed',
        'lead_email': lead, 'lead_name': 'Asha Rao', 'lead_usn': '1AB21CS001', 'attendance': 'Present',
        'members': [{'name': 'Asha Rao', 'email': lead, 'usn': '1AB21CS001', 'role': 'Team Leader'},
                    {'name': 'Ravi K', 'email': member, 'usn': '1ab21cs002', 'attendance': 'Absent'}],
    })
    regs = [d for d in db.collection('registrations').where('event_id', '==', eid).stream()]
    return db, c, eid, title, regs[0].id


def test_student_sees_and_opens_their_letter(real_app):
    db, c, eid, title, rid = _setup(real_app)
    page = c['lead'].get('/participant/od').get_data(as_text=True)
    assert title in page and f'/participant/od/{rid}' in page
    letter = c['lead'].get(f'/participant/od/{rid}').get_data(as_text=True)
    assert 'Asha Rao' in letter and '1AB21CS001' in letter and 'took part in' in letter
    # A team member gets their own letter, worded for their own attendance
    m = c['member'].get(f'/participant/od/{rid}').get_data(as_text=True)
    assert 'Ravi K' in m and '1AB21CS002' in m and 'is registered to take part in' in m


def test_no_letter_for_someone_else_or_after_cancelling(real_app):
    db, c, eid, title, rid = _setup(real_app)
    assert c['outsider'].get(f'/participant/od/{rid}').status_code == 404
    assert title not in c['outsider'].get('/participant/od').get_data(as_text=True)
    db.collection('registrations').document(rid).update({'status': 'cancelled'})
    assert title not in c['lead'].get('/participant/od').get_data(as_text=True)


def test_organiser_od_list_and_csv(real_app):
    db, c, eid, title, rid = _setup(real_app)
    page = c['spoc'].get(f'/spoc/event/{eid}/od').get_data(as_text=True)
    assert '1AB21CS001' in page and '1AB21CS002' in page and 'Byte Me' in page
    assert page.index('1AB21CS001') < page.index('1AB21CS002')
    csv_resp = c['spoc'].get(f'/spoc/event/{eid}/od?format=csv')
    assert csv_resp.mimetype == 'text/csv'
    lines = csv_resp.get_data(as_text=True).strip().splitlines()
    assert lines[0] == 'Roll number,Name,Email,Team,Attendance' and len(lines) == 3
    assert c['other'].get(f'/spoc/event/{eid}/od').status_code == 403
    assert c['lead'].get(f'/spoc/event/{eid}/od').status_code == 403
