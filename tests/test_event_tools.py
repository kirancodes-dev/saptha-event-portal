"""
tests/test_event_tools.py — UPG-582: the ticked tools decide every page.

The SPOC ticks the tools an event uses (UPG-531). The console, the student's
pages, the emails and the placement rules all read that one list; an event
saved without a list keeps working from its kind.
"""
import datetime
import re

import pytest

import services_cultural
import services_hackathon as hk
import services_placement
import services_rounds
import services_tech
import utils_email
from services_event_types import FEATURE_KEYS, TYPES, default_features, form_values, ticked
from services_spoc_panel import kinds
from tests.test_integration_flow import _login, _unique, _user

SUBMIT, STAGE = 'Submission page', 'data-stage-entry'


def _day(n=20):
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


@pytest.fixture
def portal(real_app, monkeypatch):
    flask_app, db = real_app
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html, *a, **k: sent.append(
        {'to': to, 'subject': subject}) or True)
    spoc = f"{_unique('toolspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(flask_app, spoc, 'ClubSPOC')

    def form(kind, features, **extra):
        data = {'event_type': kind, 'title': _unique('Tools'), 'category': TYPES[kind]['category'],
                'description': 'd', 'date': _day(), 'time': '10:00', 'reg_deadline': _day(15), 'venue': 'Hall A',
                'participation_type': 'Individual', 'team_min': '1', 'team_max': '1', 'max_participants': '50',
                'reg_fee': '0', 'visibility': 'Public'}
        for f in TYPES[kind]['details']:
            if f['required']:
                data[f"detail_{kind}__{f['name']}"] = f['options'][0] if f['kind'] == 'select' else '2'
        if features is not None:
            data.update(features_set='1', features=features)
        return dict(data, **extra)

    def event(kind, features, **extra):
        """An event made in the wizard with these ticks, open for registration."""
        resp = client.post('/spoc/create_event', data=form(kind, features, **extra))
        found = re.search(r'/spoc/event/([^/]+)/review', resp.headers.get('Location', ''))
        assert found, resp.get_data(as_text=True)[:400]
        db.collection('events').document(found.group(1)).update({'status': 'registration_open'})
        return found.group(1)

    def ev(event_id):
        return dict(db.collection('events').document(event_id).get().to_dict(), id=event_id)

    def student(event_id, **reg):
        lead = f"{_unique('toollead')}@test.edu"
        _user(db, lead, 'Student', name='Asha Lead')
        reg_id = _unique('REG')
        db.collection('registrations').document(reg_id).set(dict({
            'event_id': event_id, 'lead_email': lead, 'lead_name': 'Asha Lead', 'team_name': 'Alpha',
            'status': 'Confirmed', 'payment_status': 'Free', 'attendance': 'Pending', 'current_round': 1,
            'is_eliminated': False, 'members': []}, **reg))
        return _login(flask_app, lead, 'Student')

    def console(event_id):
        page = client.get('/spoc/dashboard').get_data(as_text=True)
        start = page.index(f'id="detail-panel-{event_id}"')
        return page[start:page.index('<!-- /event-detail-panel -->', start)]

    return {'app': flask_app, 'db': db, 'client': client, 'form': form, 'event': event, 'ev': ev,
            'student': student, 'console': console, 'sent': sent}


def _dashboard(client):
    resp = client.get('/participant/dashboard')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


# ── Criterion 1: submissions ────────────────────────────────────────────────

@pytest.mark.parametrize('kind', ['workshop', 'cultural_competition', 'custom'])
def test_submissions_ticked_on_any_kind_reach_the_console_and_the_student(portal, kind):
    p = portal
    event_id = p['event'](kind, ['hackathon'])
    assert f'href="/spoc/hackathon/{event_id}"' in p['console'](event_id)
    student = p['student'](event_id)
    page = _dashboard(student)
    assert SUBMIT in page and f'href="/hackathon/{event_id}"' in page
    assert student.get(f'/hackathon/{event_id}').status_code == 200


def test_a_hackathon_keeps_its_page_when_submissions_are_ticked(portal):
    p = portal
    event_id = p['event']('hackathon', ['hackathon', 'rounds'])
    page = _dashboard(p['student'](event_id))
    assert 'data-hackathon-page' in page and SUBMIT not in page   # one link, not two


def test_submissions_unticked_on_a_hackathon_leave_no_page_and_take_no_work(portal):
    p = portal
    event_id = p['event']('hackathon', ['rounds'])
    assert f'href="/spoc/hackathon/{event_id}"' not in p['console'](event_id)
    student = p['student'](event_id)
    page = _dashboard(student)
    assert 'data-hackathon-page' not in page and SUBMIT not in page
    calls = [student.get(f'/hackathon/{event_id}'), student.post(f'/hackathon/{event_id}/submit', data={'x': 'y'}),
             student.get(f'/hackathon/submit/{event_id}'),
             student.post(f'/hackathon/submit/{event_id}', data={'project_title': 'T', 'solution_overview': 'S'})]
    for resp in calls:
        assert resp.status_code == 302 and resp.headers['Location'].endswith('/participant/dashboard')
    assert "take project submissions" in _dashboard(student)
    assert not list(p['db'].collection('project_submissions').where('event_id', '==', event_id).stream())


# ── Criterion 2: emails ─────────────────────────────────────────────────────

def test_the_email_mode_follows_the_submissions_tick():
    on, off = {'event_type': 'hackathon', 'features': ['hackathon']}, {'event_type': 'hackathon', 'features': []}
    assert hk.email_mode(on) == 'portal' and hk.registration_instructions(on, 'e1')
    assert hk.email_mode(off) == 'all' and hk.registration_instructions(off, 'e1') is None
    # Portal-only was chosen, then submissions were unticked: there's no page to read notices on
    assert hk.email_mode(dict(off, participant_emails='portal')) == 'all'
    assert hk.email_mode(dict(on, participant_emails='all')) == 'all'
    # Ticking submissions on another kind never cuts its emails by itself
    assert hk.email_mode({'event_type': 'workshop', 'features': ['hackathon']}) == 'all'
    assert hk.email_mode({'event_type': 'workshop', 'features': ['hackathon'], 'participant_emails': 'portal'}) == 'portal'


def test_a_room_email_goes_out_once_submissions_are_unticked(portal):
    p = portal
    for features, emails in ((['hackathon'], 0), ([], 1)):
        event_id = p['event']('hackathon', features)
        p['student'](event_id)
        # Rooms go out with "Allocate final" (UPG-306): sent here with the ticks the page opens with
        p['client'].post(f'/spoc/setup_rooms/{event_id}', data={
            'room_name[]': ['Lab 4'], 'capacity[]': ['30'], 'action': 'allocate'})
        review = p['client'].get(f'/spoc/room_allocation/{event_id}/review').get_data(as_text=True)
        ticks = {name: '1' for name in ('email', 'website')
                 if re.search(rf'name="{name}" value="1"\s+checked', review)}
        p['sent'].clear()
        p['client'].post(f'/spoc/room_allocation/{event_id}/final', data=ticks)
        assert len(p['sent']) == emails, features


# ── Criterion 3: the stage and rounds ───────────────────────────────────────

def test_the_running_order_tick_reaches_the_console_and_the_student(portal):
    p = portal
    event_id = p['event']('custom', ['cultural'])   # the only tool ticked
    assert f'href="/cultural/{event_id}"' in p['console'](event_id)
    assert STAGE in _dashboard(p['student'](event_id))

    off = p['event']('cultural_competition', ['rounds'])
    assert f'href="/cultural/{off}"' not in p['console'](off)
    assert STAGE not in _dashboard(p['student'](off))


def test_unticked_rounds_show_the_student_no_round():
    reg = {'current_round': 1}
    event = {'event_type': 'hackathon', 'total_rounds': 3}
    assert services_rounds.status_for(dict(event, features=['rounds']), reg)['label'] == 'Round 1 of 3'
    assert services_rounds.status_for(dict(event, features=[]), reg) is None


# ── Criterion 4: placement ──────────────────────────────────────────────────

def test_the_placement_tick_on_any_kind_asks_for_the_company_and_applies_the_rules(portal):
    p = portal
    refused = p['client'].post('/spoc/create_event', data=p['form']('exhibition', ['placement']))
    assert refused.status_code == 400 and 'Name the company for the placement drive.' in refused.get_data(as_text=True)

    event_id = p['event']('exhibition', ['placement'], placement_company='Infosys', placement_min_cgpa='7')
    event = p['ev'](event_id)
    assert event['is_placement'] is True and event['placement']['company'] == 'Infosys'
    assert f'href="/placement/{event_id}"' in p['console'](event_id)
    assert p['client'].get(f'/placement/{event_id}').status_code == 200

    email = f"{_unique('lowcgpa')}@test.edu"
    _user(p['db'], email, 'Student')
    p['db'].collection('users').document(email).update({'cgpa': 6.1})
    page = _login(p['app'], email, 'Student').post(f'/forms/submit/{event_id}', data={
        'privacy_consent': 'yes', 'full_name': 'Low', 'email': email, 'phone': '9876543210'},
        follow_redirects=True).get_data(as_text=True)
    assert 'needs a CGPA of at least 7' in page
    assert not list(p['db'].collection('registrations').where('event_id', '==', event_id).stream())


def test_a_placement_drive_with_placement_unticked_has_no_rules_or_page(portal):
    p = portal
    event_id = p['event']('placement_drive', [])   # no company asked for
    assert not services_placement.is_placement(p['ev'](event_id))
    assert p['client'].get(f'/placement/{event_id}').status_code == 404


def test_the_edit_pages_placement_box_and_the_tick_stay_in_step(portal):
    p = portal
    event_id = p['event']('workshop', ['rounds'])
    edit = f'/spoc/edit_event/{event_id}'
    p['client'].post(edit, data={'placement_sent': '1', 'is_placement': 'yes', 'placement_company': 'TCS'})
    assert p['ev'](event_id)['features'] == ['rounds', 'placement']
    assert services_placement.is_placement(p['ev'](event_id))
    box = re.search(r'<input[^>]*id="is_placement"[^>]*>', p['client'].get(edit).get_data(as_text=True)).group(0)
    assert 'checked' in box
    # Editing in the wizard with it still ticked keeps the rounds added since
    p['client'].post(f'/placement/{event_id}/rounds', data={'name': 'Aptitude'})
    p['client'].post(f'/spoc/event/{event_id}/setup',
                     data=p['form']('workshop', ['rounds', 'placement'], placement_company='TCS'))
    assert [r['name'] for r in p['ev'](event_id)['placement']['rounds']] == ['Aptitude']
    p['client'].post(edit, data={'placement_sent': '1', 'placement_company': 'TCS'})
    assert p['ev'](event_id)['features'] == ['rounds'] and not services_placement.is_placement(p['ev'](event_id))


def test_the_wizard_ties_the_company_fields_to_the_placement_tick(portal):
    page = portal['client'].get('/spoc/create_event?type=workshop').get_data(as_text=True)
    assert 'data-for-type="placement_drive" data-for-tool="placement"' in page
    js = open('static/js/pages/spoc__create_event.js', encoding='utf-8').read()
    assert 'fs.dataset.forTool' in js


# ── Criterion 5: events with no saved list ──────────────────────────────────

def test_an_event_with_no_saved_list_goes_by_its_kind():
    assert ticked({'event_type': 'hackathon'}, 'hackathon') is None and ticked(None, 'rounds') is None
    hack = {'event_type': 'hackathon', 'total_rounds': 2}
    assert services_tech.tools(hack) == services_tech.TOOLS_BY_TYPE['hackathon']
    assert hk.email_mode(hack) == 'portal' and not hk.submissions_off(hack)
    assert hk.email_mode({'event_type': 'workshop', 'participant_emails': 'portal'}) == 'portal'
    assert services_tech.tools({'event_type': 'custom', 'category': 'Cultural'}) == ()
    assert services_rounds.status_for(hack, {'current_round': 1})['label'] == 'Round 1 of 2'
    assert services_cultural.is_cultural({'event_type': 'cultural_competition'})
    assert services_cultural.is_cultural({'event_type': 'workshop', 'stage': {'acts': [{'id': 'a'}]}})
    assert not services_cultural.is_cultural({'event_type': 'workshop'})
    assert services_placement.is_placement({'event_type': 'workshop', 'is_placement': True})
    assert not services_placement.is_placement({'event_type': 'workshop'})


def test_opening_an_older_event_in_the_wizard_ticks_what_it_shows_now():
    fees = {'fees': {'regular': 0}}
    for key, spec in TYPES.items():
        plain = dict(fees, event_type=key, category=spec['category'])
        assert form_values(plain)['features'] == default_features(spec), key
    grown = dict(fees, event_type='workshop', is_placement=True, stage={'acts': [{'id': 'a'}]},
                 tournament={'matches': [{'id': 'm1'}]})
    assert form_values(grown)['features'] == [k for k in FEATURE_KEYS if kinds(grown)[k]] == ['sports', 'cultural', 'placement']
    assert form_values(dict(grown, features=['rounds']))['features'] == ['rounds']
