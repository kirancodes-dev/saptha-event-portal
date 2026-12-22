"""
tests/test_transcript.py — UPG-179: the verified co-curricular transcript.

1. The transcript lists exactly the student's attended events, ledger hours and
   valid certificates.
2. Its verification URL shows valid and the same totals; a tampered number
   shows not found.
3. Another student can't download it (403).
"""
import datetime
import re

import pytest

import services_certificates as certs
import services_transcript as tr
from tests.test_integration_flow import _create_event, _login, _unique, _user

TODAY = datetime.date.today().isoformat()


@pytest.fixture
def record(real_app):
    flask_app, db = real_app
    spoc_email = f"{_unique('tspoc')}@test.edu"
    _user(db, spoc_email, 'ClubSPOC')
    spoc = _login(flask_app, spoc_email, 'ClubSPOC')
    student = f"{_unique('tstu')}@test.edu"
    _user(db, student, 'Student')
    attended = _create_event(spoc, db, _unique('Hackathon'), TODAY, fee=0, team=False)
    missed = _create_event(spoc, db, _unique('Workshop'), TODAY, fee=0, team=False)
    for ev in (attended, missed):
        db.collection('events').document(ev).update({'activity_hours': 3, 'activity_points': 5})
    db.collection('registrations').document(_unique('REG')).set(
        {'event_id': attended, 'lead_email': student, 'lead_name': 'Asha', 'attendance': 'Present', 'members': []})
    db.collection('registrations').document(_unique('REG')).set(
        {'event_id': missed, 'lead_email': student, 'lead_name': 'Asha', 'attendance': 'Absent', 'members': []})
    good = certs.claim(attended, {'person_key': certs.person_key(student), 'email': student, 'name': 'Asha',
                                  'cert_type': 'participation'}, {'event_title': 'Hackathon'})
    gone = certs.claim(missed, {'person_key': certs.person_key(student), 'email': student, 'name': 'Asha',
                                'cert_type': 'participation'}, {'event_title': 'Workshop'})
    certs.update(gone['id'], status='revoked')
    return {'app': flask_app, 'db': db, 'student': student, 'client': _login(flask_app, student, 'Student'),
            'attended': attended, 'missed': missed, 'good': good['number'], 'gone': gone['number']}


def _issued_number(resp):
    assert resp.status_code == 200 and resp.mimetype == 'application/pdf'
    return re.search(r'transcript-(TR-[0-9A-F]{10})\.pdf', resp.headers['Content-Disposition']).group(1)


def test_the_transcript_lists_exactly_attended_events_ledger_hours_and_valid_certificates(record):
    d = record
    body = tr.contents(d['db'], d['student'])
    titles = [r['title'] for r in body['rows']]
    assert len(titles) == 1 and 'Hackathon' in titles[0]
    assert [c['number'] for c in body['certificates']] == [d['good']]       # the revoked one is left out
    ledger = d['client'].get('/participant/api/ledger').get_json()
    assert body['totals']['hours'] == pytest.approx(float(ledger['total_hours'])) == 3
    assert body['totals']['points'] == pytest.approx(float(ledger['total_points'])) == 5
    page = d['client'].get('/participant/transcript').get_data(as_text=True)
    assert 'Hackathon' in page and 'Workshop' not in page and d['good'] in page and d['gone'] not in page
    assert '/participant/transcript' in d['client'].get('/participant/dashboard').get_data(as_text=True)


def test_the_verify_url_shows_valid_with_the_same_totals_and_a_tampered_number_is_not_found(record):
    d = record
    number = _issued_number(d['client'].get('/participant/transcript.pdf'))
    totals = tr.get(d['db'], number)['totals']
    anon = d['app'].test_client()
    page = anon.get(f'/transcript/verify/{number}')
    text = page.get_data(as_text=True)
    assert page.status_code == 200 and 'Valid transcript' in text
    for key in ('events', 'shifts', 'certificates'):
        assert f'data-total="{key}">{totals[key]}<' in text
    assert 'data-total="hours">3<' in text and d['student'] not in text      # no email on the public page
    # a changed number, and a record changed after issue, are both not found
    tampered = number[:-1] + ('0' if number[-1] != '0' else '1')
    assert anon.get(f'/transcript/verify/{tampered}').status_code == 404
    doc = d['db'].collection(tr.TRANSCRIPTS).document(number)
    rec = doc.get().to_dict()
    rec['totals']['hours'] = 99
    rec['body']['totals']['hours'] = 99
    doc.set(rec)
    gone = anon.get(f'/transcript/verify/{number}')
    assert gone.status_code == 404 and 'Transcript not found' in gone.get_data(as_text=True)


def test_another_student_cannot_download_it(record):
    d = record
    number = _issued_number(d['client'].get('/participant/transcript.pdf'))
    assert d['client'].get(f'/transcript/{number}.pdf').status_code == 200
    other = f"{_unique('tother')}@test.edu"
    _user(d['db'], other, 'Student')
    assert _login(d['app'], other, 'Student').get(f'/transcript/{number}.pdf').status_code == 403
