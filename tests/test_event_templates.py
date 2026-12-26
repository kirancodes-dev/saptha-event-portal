"""tests/test_event_templates.py — UPG-586: templates and copies.

An event started from another one takes its set-up and nothing else: it is a
draft with no date, no people and no results, and it goes through the same
approval as an event made from scratch.
"""
import json
import re

import pytest

import services_approval
import services_event_steps
import services_event_templates as templates
import services_hackathon
from tests.test_event_tools import _day, portal  # noqa: F401  (fixture)
from tests.test_integration_flow import _login, _unique, _user

PRIVATE = 'zz-private-value'
STAGES = ['Prelims', 'Final']


@pytest.fixture(autouse=True)
def _clean(real_app):
    """Leave no approval steps or templates for other tests, which share the database."""
    _, db = real_app
    services_approval.save_chain(db, [])
    yield
    services_approval.save_chain(db, [])
    for d in list(db.collection(templates.COLLECTION).stream()):
        db.collection(templates.COLLECTION).document(d.id).delete()


@pytest.fixture
def used(portal):  # noqa: F811
    """An event that has been run: people, dates, fixtures, scores, results."""
    p = portal
    db = p['db']
    event_id = p['event']('hackathon', ['hackathon', 'rounds'], title=_unique('Code Sprint'), rules='Be on time.',
                          description='Thirty-six hours of building with mentors.',
                          reg_fee='100', tools_set='1', tools=['problems', 'submissions', 'judging', 'rounds'])
    db.collection('events').document(event_id).update({
        'plan': [{'id': 's1', 'name': STAGES[0], 'date': _day(20), 'time': '10:00'},
                 {'id': 's2', 'name': STAGES[1], 'date': _day(21), 'time': '15:00'}],
        'judging_criteria': [{'name': 'Idea', 'max_score': 10}, {'name': 'Demo', 'max_score': 20}],
        'ticket_types': [{'id': 'early', 'name': 'Early', 'price': 80, 'sale_start': _day(1), 'sale_end': _day(9)}],
        'details': {'speaker': PRIVATE, 'resource_persons': PRIVATE, 'abstract_deadline': _day(5), 'duration': '36'},
        'hackathon': {'evaluation_mode': 'judges', 'ai_criteria': [{'name': 'Idea', 'max': 10}],
                      'problem_statements': [{'id': 'p1', 'title': 'Smart campus', 'description': 'Save water.',
                                              'release_at': '2026-01-05T04:30:00+00:00', 'created_by': PRIVATE}],
                      'shortlist': {'before': [PRIVATE]}, 'ai_eval': {'calls': 9, 'by': PRIVATE},
                      'extensions': [{'reg': PRIVATE}], 'marks_upload': {'by': PRIVATE},
                      'marks_submitted': {PRIVATE: 1}, 'finale_open': True,
                      'updates': [{'text': PRIVATE}],
                      'submission_form': {'fields': [{'id': 'repo', 'label': 'Repo link'}],
                                          'opens_at': _day(20), 'closes_at': _day(21)}},
        'cert_design': {'image_key': 'certs/bg.png', 'uploaded_by': PRIVATE, 'uploaded_at': _day(0)},
        'participant_emails': 'all',
        'room_plan': {'rooms': [{'name': 'Lab 1', 'capacity': 40}], 'per': 'team', 'by_size': True,
                      'draft': {PRIVATE: 'Lab 1'}, 'final': {PRIVATE: 'Lab 1'}, 'told': {PRIVATE: {}}, 'final_by': PRIVATE},
        # everything below belongs to that one run
        'active_round': 2, 'shortlist_published': True, 'scoring_locked': True,
        'coordinators': [PRIVATE], 'judges': [PRIVATE], 'volunteers': [PRIVATE], 'sponsors': [{'name': PRIVATE}],
        'mentors': [{'name': PRIVATE}], 'contact': {'phone': PRIVATE}, 'support_email': PRIVATE,
        'cert_signatories': [{'name': PRIVATE}], 'tournament': {'matches': [{'team': PRIVATE}]},
        'athletics': {'entries': [PRIVATE]}, 'chess': {'players': [PRIVATE]}, 'stage': {'acts': [PRIVATE]},
        'winners': [{'team': PRIVATE}], 'results': [{'team': PRIVATE}], 'results_published': True,
        'leaderboard_public': True, 'registration_count': 42, 'upi_id': PRIVATE, 'online_link': PRIVATE,
        'budget': {'income': PRIVATE}, 'approval': {'history': [{'by': PRIVATE}]}, 'some_new_field': PRIVATE,
    })
    db.collection('event_forms').document(event_id).set({
        'event_id': event_id, 'created_by': PRIVATE, 'last_response': PRIVATE,
        'fields': [{'id': 'tshirt', 'label': 'T-shirt size', 'type': 'text'}]})
    p['student'](event_id)
    reg_id = _of(db, 'registrations', event_id)[0].id
    db.collection('project_submissions').document(_unique('SUB')).set(
        {'event_id': event_id, 'registration_id': reg_id, 'project_title': PRIVATE})
    db.collection('scores').document(_unique('SC')).set(
        {'event_id': event_id, 'registration_id': reg_id, 'judge_id': 'judge@test.edu', 'total_score': 9})
    return dict(p, eid=event_id)


def _of(db, collection, event_id):
    return [d for d in db.collection(collection).where('event_id', '==', event_id).stream()]


def _check_clean(u, new_id, *, title):
    """Criterion 1, for a copy and for a template's event."""
    db, ev = u['db'], u['ev'](new_id)
    assert ev['status'] == 'draft' and ev['title'] == title
    for field in ('date', 'time', 'end_date', 'end_time', 'reg_opens', 'reg_deadline'):
        assert not ev.get(field), field
    assert PRIVATE not in json.dumps(ev, default=str)
    assert int(ev.get('active_round') or 1) == 1   # round 1 again (UPG-301)
    for field in ('shortlist_published', 'scoring_locked', 'coordinators', 'judges', 'volunteers', 'winners', 'results', 'tournament', 'athletics', 'chess',
                  'stage', 'approval', 'budget', 'leaderboard_public', 'some_new_field'):
        assert not ev.get(field), field
    assert not ev.get('results_published') and not ev.get('registration_count')
    for collection in ('registrations', 'project_submissions', 'scores'):
        assert not _of(db, collection, new_id), collection
    # and what it is for: the set-up came along
    assert ev['event_type'] == 'hackathon'
    assert ev['tools'] == ['problems', 'submissions', 'judging', 'rounds']
    assert ev['rules'] == 'Be on time.' and ev['description'].startswith('Thirty-six hours')
    assert [(s['name'], s['date']) for s in ev['plan']] == [(n, '') for n in STAGES]
    assert [c['name'] for c in ev['judging_criteria']] == ['Idea', 'Demo']
    assert [(t['name'], t['sale_start'], t['sale_end']) for t in ev['ticket_types']] == [('Early', '', '')]
    assert ev['details'] == {'duration': '36'}
    assert ev['participant_emails'] == 'all'
    hackathon = {k: v for k, v in ev['hackathon'].items() if k != 'problem_statements'}
    assert hackathon == {'evaluation_mode': 'judges', 'ai_criteria': [{'name': 'Idea', 'max': 10}],
                         'submission_form': {'fields': [{'id': 'repo', 'label': 'Repo link'}]}}
    assert ev['cert_design'] == {'image_key': 'certs/bg.png'}
    form = db.collection('event_forms').document(new_id).get().to_dict()
    assert [f['label'] for f in form['fields']] == ['T-shirt size']
    assert PRIVATE not in json.dumps(form, default=str)
    return ev


def _template(u, name=None, client=None, event_id=None):
    name = name or _unique('Hack template')
    resp = (client or u['client']).post(f"/spoc/event/{event_id or u['eid']}/save_template", data={'name': name})
    assert resp.status_code == 302, resp.status_code
    return next(t for t in templates.all_templates(u['db']) if t['name'] == name)


def _use(client, template, **data):
    resp = client.post(f"/spoc/templates/{template['id']}/use", data=data)
    found = re.search(r'/spoc/event/([^/]+)/setup', resp.headers.get('Location', ''))
    assert found, (resp.status_code, resp.headers.get('Location'))
    return found.group(1)


def _spoc(u):
    email = f"{_unique('otherspoc')}@test.edu"
    _user(u['db'], email, 'ClubSPOC')
    return email, _login(u['app'], email, 'ClubSPOC')


def _admin(u):
    email = f"{_unique('tpladmin')}@test.edu"
    _user(u['db'], email, 'SuperAdmin')
    return _login(u['app'], email, 'SuperAdmin')


# ── Criterion 1: a clean draft ──────────────────────────────────────────────

def test_a_copy_is_a_draft_with_the_set_up_and_nothing_of_the_run(used):
    before = used['ev'](used['eid'])
    resp = used['client'].post(f"/spoc/clone_event/{used['eid']}")
    new_id = resp.headers['Location'].rsplit('/', 1)[1]
    ev = _check_clean(used, new_id, title=f"Copy of {before['title']}")
    assert used['ev'](used['eid']) == before   # the first event is as it was
    # Its own SPOC keeps the problem statements, unreleased, and the empty rooms (UPG-301)
    kept = ev['hackathon']['problem_statements']
    assert [(q['title'], q['release_at']) for q in kept] == [('Smart campus', '')]
    assert not services_hackathon.released_problems(ev) and not services_hackathon.next_release(ev)
    assert ev['room_plan'] == {'rooms': [{'name': 'Lab 1', 'capacity': 40}], 'per': 'team', 'by_size': True}
    page = used['client'].get(f'/spoc/hackathon/{new_id}').get_data(as_text=True)
    assert 'Smart campus' in page and 'Not released' in page
    services_hackathon.release_now(used['db'], new_id, used['ev'](new_id), 'p1')
    assert services_hackathon.released_problems(used['ev'](new_id))


def test_an_event_from_a_template_is_a_draft_with_nothing_of_the_run(used):
    template = _template(used)
    assert PRIVATE not in json.dumps(template, default=str)
    new_id = _use(used['client'], template)
    ev = _check_clean(used, new_id, title=template['name'])
    assert ev['org_unit_id'] and ev['organizer']['email'] == ev['spoc_id']
    assert 'problem_statements' not in ev['hackathon'] and not ev.get('room_plan')


def test_the_new_owner_is_whoever_used_it(used):
    template = _template(used)
    _admin(used).post(f"/admin/event_templates/{template['id']}/publish")
    email, other = _spoc(used)
    ev = used['ev'](_use(other, template))
    assert ev['spoc_id'] == email and ev['organizer']['email'] == email
    assert used['ev'](used['eid'])['spoc_id'] not in json.dumps(ev, default=str)


def test_the_rooms_name_does_not_come_along_but_a_typed_venue_does(used):
    kept = templates.blueprint({'venue': 'Main ground', 'map_link': 'https://maps.example/x'})
    assert kept == {'venue': 'Main ground', 'map_link': 'https://maps.example/x'}
    assert templates.blueprint({'venue': 'Room 204', 'room_name': 'Room 204', 'room_id': 'r1'}) == {}


def test_a_placement_copy_keeps_who_can_apply_but_not_the_company(used):
    kept = templates.blueprint({'event_type': 'placement_drive', 'placement': {
        'company': PRIVATE, 'role': PRIVATE, 'package': PRIVATE, 'jd_link': PRIVATE, 'branches': ['CSE'],
        'min_cgpa': 7, 'rounds': [{'id': 'r1', 'name': 'Aptitude', 'date': _day(3), 'panel': PRIVATE}]}})
    assert kept['placement'] == {'branches': ['CSE'], 'min_cgpa': 7, 'rounds': [{'id': 'r1', 'name': 'Aptitude'}]}


# ── No date until the SPOC chooses one ──────────────────────────────────────

def test_the_draft_cannot_go_out_until_it_has_a_date(used):
    client = used['client']
    new_id = client.post(f"/spoc/clone_event/{used['eid']}").headers['Location'].rsplit('/', 1)[1]
    assert client.get(f'/spoc/edit_event/{new_id}').headers['Location'].endswith(f'/spoc/event/{new_id}/setup#step-3')
    assert client.get(f'/spoc/event/{new_id}/setup').status_code == 200
    review = client.get(f'/spoc/event/{new_id}/review').get_data(as_text=True)
    assert 'No date yet' in review
    console = used['console'](new_id)
    assert 'Date not set' in console and 'data-choose-date' in console and 'data-stage-button' not in console
    assert services_event_steps.next_steps(new_id, used['ev'](new_id), 'draft')[0][1].endswith('/setup#step-3')
    assert 'Unknown Venue' not in review + console   # no invented place either

    page = client.post(f'/spoc/event/{new_id}/publish', follow_redirects=True).get_data(as_text=True)
    assert used['ev'](new_id)['status'] == 'draft' and 'date first' in page
    for state in ('pending_approval', 'published', 'registration_open'):
        client.post(f'/spoc/event/{new_id}/transition', data={'target_state': state})
        assert used['ev'](new_id)['status'] == 'draft', state

    form = used['form']('hackathon', ['hackathon', 'rounds'], title='Code Sprint 2')
    assert client.post(f'/spoc/event/{new_id}/setup', data=form).status_code == 302
    assert used['ev'](new_id)['date'] == form['date']
    assert 'data-choose-date' not in used['console'](new_id)
    client.post(f'/spoc/event/{new_id}/publish')
    assert used['ev'](new_id)['status'] != 'draft'


@pytest.mark.parametrize('path', ['/', '/events', '/calendar', '/admin/dashboard', '/admin/events', '/approvals',
                                  '/spoc/dashboard?status=all'])
def test_pages_open_while_a_draft_has_no_date(used, path):
    used['db'].collection('events').document(used['eid']).update({'venue': ''})
    used['client'].post(f"/spoc/clone_event/{used['eid']}")
    if path.startswith('/spoc'):
        client = used['client']
    else:
        client = _admin(used) if path.startswith(('/admin', '/approvals')) else used['app'].test_client()
    assert client.get(path).status_code == 200


# ── Criterion 2: who sees which ─────────────────────────────────────────────

def test_a_spoc_sees_their_own_and_the_published_ones_and_only_an_admin_publishes(used):
    template = _template(used)
    card, admin = f'data-template="{template["id"]}"', _admin(used)
    _, other = _spoc(used)

    def sees(client):
        return card in client.get('/spoc/create_event').get_data(as_text=True)

    assert sees(used['client']) and not sees(other)
    assert other.post(f"/spoc/templates/{template['id']}/use").status_code == 404

    for client in (used['client'], other):   # neither its owner nor another SPOC may publish it
        resp = client.post(f"/admin/event_templates/{template['id']}/publish")
        assert resp.status_code in (302, 403)
        assert client.get('/admin/event_templates').status_code in (302, 403)
        assert templates.find(used['db'], template['id'], admin=True)['published'] is False
    assert not sees(other)

    assert card in admin.get('/admin/event_templates').get_data(as_text=True)
    admin.post(f"/admin/event_templates/{template['id']}/publish")
    assert sees(other) and sees(used['client'])
    assert _use(other, template)

    admin.post(f"/admin/event_templates/{template['id']}/withdraw")
    assert sees(used['client']) and not sees(other)


def test_only_someone_who_may_edit_the_event_saves_it_as_a_template(used):
    _, other = _spoc(used)
    assert other.post(f"/spoc/event/{used['eid']}/save_template", data={'name': 'Theirs'}).status_code == 403
    assert templates.all_templates(used['db']) == []


def test_names_are_needed_and_not_repeated(used):
    _template(used, 'Yearly hackathon')
    for name in ('', '  ', 'yearly  HACKATHON'):
        used['client'].post(f"/spoc/event/{used['eid']}/save_template", data={'name': name})
    assert [t['name'] for t in templates.all_templates(used['db'])] == ['Yearly hackathon']


def test_a_spoc_deletes_their_own_until_it_is_for_everyone(used):
    first, second = _template(used), _template(used)
    _, other = _spoc(used)
    assert other.post(f"/spoc/templates/{first['id']}/delete").status_code == 404
    used['client'].post(f"/spoc/templates/{first['id']}/delete")
    admin = _admin(used)
    admin.post(f"/admin/event_templates/{second['id']}/publish")
    assert other.post(f"/spoc/templates/{second['id']}/delete").status_code == 404
    used['client'].post(f"/spoc/templates/{second['id']}/delete")
    assert [t['id'] for t in templates.all_templates(used['db'])] == [second['id']]
    made = _use(used['client'], second)
    admin.post(f"/admin/event_templates/{second['id']}/delete")
    assert templates.all_templates(used['db']) == [] and used['ev'](made)['title'] == second['name']


def test_a_template_stays_as_the_admin_read_it(used):
    template = _template(used)
    used['db'].collection('events').document(used['eid']).update({'rules': 'Changed since.'})
    assert used['ev'](_use(used['client'], template))['rules'] == 'Be on time.'


# ── Inside a fest ───────────────────────────────────────────────────────────

def test_a_template_used_inside_a_fest_joins_it_and_a_fest_does_not(used):
    client, db = used['client'], used['db']
    resp = client.post('/spoc/create_event', data=used['form']('fest', None, title=_unique('Fest'),
                                                               end_date=_day(22)))
    fest = re.search(r'/spoc/event/([^/]+)/review', resp.headers['Location']).group(1)
    template, whole = _template(used), _template(used, event_id=fest)
    page = client.get(f'/spoc/create_event?parent={fest}').get_data(as_text=True)
    assert template['id'] in page and whole['id'] not in page
    ev = used['ev'](_use(client, template, parent_event_id=fest))
    assert ev['parent_event_id'] == fest and ev['org_unit_id'] == used['ev'](fest)['org_unit_id']
    before = len(list(db.collection('events').where('parent_event_id', '==', fest).stream()))
    client.post(f"/spoc/templates/{whole['id']}/use", data={'parent_event_id': fest})
    assert len(list(db.collection('events').where('parent_event_id', '==', fest).stream())) == before


# ── Criterion 3: the same approval ──────────────────────────────────────────

def test_an_event_from_a_template_goes_through_the_approval_steps(used):
    hod = f"{_unique('hod')}@test.edu"
    _user(used['db'], hod, 'EventCoordinator')
    hod_client = _login(used['app'], hod, 'EventCoordinator')
    services_approval.save_chain(used['db'], [{'name': 'Head of department', 'approvers': [hod]}])
    template = _template(used)
    _admin(used).post(f"/admin/event_templates/{template['id']}/publish")   # published by the admin: still no shortcut
    new_id = _use(used['client'], template)
    used['client'].post(f'/spoc/event/{new_id}/setup', data=used['form']('hackathon', ['hackathon', 'rounds']))
    used['client'].post(f'/spoc/event/{new_id}/publish')
    assert used['ev'](new_id)['status'] == 'pending_approval'
    assert used['client'].post(f'/approvals/{new_id}/approve').status_code == 403
    assert used['ev'](new_id)['status'] == 'pending_approval'
    hod_client.post(f'/approvals/{new_id}/approve')
    assert used['ev'](new_id)['status'] == 'published'
