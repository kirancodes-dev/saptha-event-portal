"""
tests/test_public_calendar_feed.py — UPG-292: one address holds every event a
visitor sees in the catalogue and nothing else, in a form calendar apps read
whatever an organiser typed.
"""
import datetime

import services_registration_state as rs
from services_venue import generate_calendar_feed_ics, generate_event_ics
from tests.test_integration_flow import _login, _unique, _user


def _events(db):
    day = (rs.today() + datetime.timedelta(days=12)).isoformat()
    made = {}
    for name, fields in {
            'open': {}, 'over': {'status': 'completed', 'date': '2026-01-10'}, 'draft': {'status': 'draft'},
            'waiting': {'status': 'pending_approval'}, 'cancelled': {'status': 'cancelled'},
            'department': {'visibility': 'Department', 'department': 'CSE'}, 'members': {'visibility': 'Members'},
            'private': {'visibility': 'Private'}}.items():
        made[name] = _unique(name)
        db.collection('events').document(made[name]).set(dict({
            'title': f'Feed {made[name]}', 'status': 'active', 'date': day, 'time': '10:00', 'venue': 'Main Hall',
            'visibility': 'Public', 'description': 'Talks', 'contact_email': 'someone@test.edu'}, **fields))
    return made


def test_the_feed_holds_the_catalogues_events_and_no_other(real_app):
    app, db = real_app
    made = _events(db)
    admin = f"{_unique('admin')}@test.edu"
    _user(db, admin, 'SuperAdmin', 'Asha Rao')
    visitor = app.test_client()
    shown = visitor.get('/events').get_data(as_text=True)
    for client in (visitor, _login(app, admin, 'SuperAdmin')):       # the same for whoever asks
        answer = client.get('/calendar/public.ics')
        feed = answer.get_data(as_text=True).replace('\r\n ', '')
        assert answer.status_code == 200 and answer.mimetype == 'text/calendar'
        for name, title in made.items():
            inside = f'SUMMARY:Feed {title}' in feed
            assert inside is (name == 'open') and inside is (f'Feed {title}' in shown), name
        entry = feed[feed.index(f"SUMMARY:Feed {made['open']}"):].split('END:VEVENT')[0]
        ref, = [d.id for d in db.collection('events').where('title', '==', f"Feed {made['open']}").stream()]
        assert f'/event/{ref}\r\n' in entry and 'someone@test.edu' not in feed


def test_what_an_organiser_typed_cant_break_the_file():
    event = {'id': 'e1', 'title': 'Dance, Music; Drama \\o/\rBEGIN:VEVENT', 'date': '2027-03-01', 'time': '10:00', 'venue': 'Hall A, Block 2',
             'description': 'First line\r\nATTACH:https://bad.example/x\n' + 'ಸ್ವಾಗತ ' * 60}
    for ics in (generate_event_ics(event), generate_calendar_feed_ics([event])):
        lines = ics.split('\r\n')
        assert ics.count('\r') == ics.count('\n') == len(lines) - 1          # no loose line breaks
        assert all(len(line.encode()) <= 75 for line in lines)               # long lines go on in the next
        whole = ics.replace('\r\n ', '')
        assert whole.count('\r\nBEGIN:VEVENT') == 1 and '\r\nATTACH' not in whole
        assert 'SUMMARY:Dance\\, Music\\; Drama \\\\o/ BEGIN:VEVENT' in whole and 'LOCATION:Hall A\\, Block 2' in whole
        assert ('ಸ್ವಾಗತ ' * 60).strip() in whole


def test_the_calendar_page_offers_it_to_everybody(real_app):
    app, _ = real_app
    page = app.test_client().get('/calendar').get_data(as_text=True)
    assert 'See every campus event in my own calendar' in page
    assert 'href="webcal://' in page and 'calendar.google.com/calendar/render?cid=webcal' in page and '/calendar/public.ics"' in page
