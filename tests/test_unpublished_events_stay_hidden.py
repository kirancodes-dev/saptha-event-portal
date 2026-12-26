"""
tests/test_unpublished_events_stay_hidden.py — UPG-638: an event that isn't
published answers "not found" on every page anyone can open, to everyone but
its staff, so nobody learns of it from an address.
"""
import json

import pytest

from services_event_visibility import PAGES
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_student_staff import _look


@pytest.fixture
def event(real_app):
    app, db = real_app
    spoc, student = f"{_unique('hidespoc')}@test.edu", f"{_unique('hidestudent')}@test.edu"
    _user(db, spoc, 'ClubSPOC', name='Hide Spoc')
    _user(db, student, 'Student', name='Curious Student')
    title = _unique('Surprise')
    event_id = _create_event(_login(app, spoc, 'ClubSPOC'), db, title, '2031-05-01', team=False)
    ref = db.collection('events').document(event_id)
    ref.update({'allow_self_checkin': True, 'leaderboard_public': True})

    def status(value):
        ref.update({'status': value})
    yield {'app': app, 'db': db, 'id': event_id, 'title': title, 'status': status, 'spoc': spoc, 'student': student}
    ref.delete()
    for email in (spoc, student):
        db.collection('users').document(email).delete()


def _pages(c):
    for rule in c['app'].url_map.iter_rules():
        if 'GET' in rule.methods and rule.arguments == {'event_id'}:
            yield rule.endpoint, rule.rule.replace('<event_id>', c['id']).replace('<string:event_id>', c['id'])


@pytest.mark.parametrize('status', ['draft', 'pending_approval', 'rejected'])
def test_no_page_tells_a_visitor_or_a_student_of_it(event, status):
    event['status'](status)
    seen = {}
    for who in (event['app'].test_client(), _login(event['app'], event['student'], 'Student')):
        for endpoint, path in _pages(event):
            got, words = _look(who, path)
            if got == 200 and (event['title'] in words or event['title'] in words.encode().decode('unicode_escape', 'ignore')):
                seen.setdefault(endpoint, path)
            elif endpoint in PAGES and got != 404 and '/login' not in words:
                seen.setdefault(endpoint, (path, got))
    assert not seen, json.dumps(seen, indent=1, default=str)


def test_a_project_of_an_unpublished_event_is_not_found(event):
    event['status']('draft')
    db, reg, project = event['db'], _unique('REG'), _unique('SUB')
    db.collection('registrations').document(reg).set({'event_id': event['id'], 'lead_name': 'Lead', 'status': 'confirmed',
                                                      'lead_email': f'{reg}@test.edu'})
    db.collection('project_submissions').document(project).set({'event_id': event['id'], 'registration_id': reg,
                                                                'project_title': 'Secret Project'})
    path, spoc = f'/hackathon/project/{project}', _login(event['app'], event['spoc'], 'ClubSPOC')
    assert event['app'].test_client().get(path).status_code == 404
    assert spoc.get(path).status_code == 200
    event['status']('active')
    assert event['app'].test_client().get(path).status_code == 200
    for name, key in (('project_submissions', project), ('registrations', reg)):
        db.collection(name).document(key).delete()


def test_its_spoc_opens_them_and_everyone_does_once_it_is_published(event):
    event['status']('draft')
    pages = [(e, p) for e, p in _pages(event) if e in PAGES]
    assert len(pages) > 20
    spoc, visitor = _login(event['app'], event['spoc'], 'ClubSPOC'), event['app'].test_client()
    staff = {e: _look(spoc, p)[0] for e, p in pages}
    assert staff['event_details'] == staff['sports.fixtures'] == staff['tech_stage.board'] == 200, staff
    assert staff['checkin.self_checkin_page'] == _look(spoc, f"/forms/register/{event['id']}")[0] == 200, staff
    event['status']('active')
    published = {e: _look(visitor, p)[0] for e, p in pages}
    assert {e for e, got in published.items() if got == 404} <= {'tech_challenges.public_scoreboard',
                                                                 'tech_challenges.public_scoreboard_json'}, published


def test_its_registration_page_says_closed_without_a_name(event):
    event['status']('pending_approval')
    got, words = _look(event['app'].test_client(), f"/forms/register/{event['id']}")
    assert got == 200 and 'Registration Closed' in words and event['title'] not in words


def test_every_page_named_in_the_rule_exists(event):
    assert PAGES <= {rule.endpoint for rule in event['app'].url_map.iter_rules()}
