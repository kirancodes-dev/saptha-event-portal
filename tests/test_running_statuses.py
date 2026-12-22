"""tests/test_running_statuses.py — UPG-626: an event is live from publishing to
its last day, whatever its status is called. `active` is only the oldest name;
an event published through the workflow is `registration_open`, and it had lost
its self check-in, most of its coordinator's tools, "Mark as finished", and its
place in the sitemap and in what the chat assistant knows.
"""
import datetime
import re

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user

RUNNING = ('active', 'registration_open', 'registration_closed', 'in_progress', 'evaluation')
NOT_YET = ('draft', 'pending_approval', 'published', 'cancelled')


@pytest.fixture
def run(real_app):
    app, db = real_app
    spoc, coord = f"{_unique('runspoc')}@test.edu", f"{_unique('runcoord')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    _user(db, coord, 'EventCoordinator')
    client = _login(app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=9)).isoformat()
    title = _unique('Running Event')
    event_id = _create_event(client, db, title, day, team=False)
    client.post(f'/spoc/assign_coordinator/{event_id}', data={'coordinator_email': coord, 'coordinator_name': 'Cora'})

    def put(status, **fields):
        db.collection('events').document(event_id).update(dict(fields, status=status))

    def status():
        return db.collection('events').document(event_id).get().to_dict()['status']

    def panel():
        page = client.get('/spoc/dashboard?status=all').get_data(as_text=True)
        start = page.index(f'id="detail-panel-{event_id}"')
        return page[start:page.index('<!-- /event-detail-panel -->', start)]
    yield {'app': app, 'db': db, 'client': client, 'id': event_id, 'title': title, 'put': put, 'status': status,
           'panel': panel, 'coord': lambda: _login(app, coord, 'EventCoordinator')}
    db.collection('events').document(event_id).delete()
    for email in (spoc, coord):   # the users page shows 25 at a time; leave none behind
        db.collection('users').document(email).delete()


# ── Criterion 1: never a way round approval ─────────────────────────────────

@pytest.mark.parametrize('status', NOT_YET)
def test_an_event_that_has_not_run_can_not_be_opened_or_ended_this_way(run, status):
    run['put'](status)
    assert f"/spoc/toggle_status/{run['id']}" not in run['panel']()
    for move in ({}, {'move': 'reopen'}, {'move': 'finish'}):
        run['client'].post(f"/spoc/toggle_status/{run['id']}", data=move)
        assert run['status']() == status
    page = run['client'].get('/spoc/dashboard').get_data(as_text=True)
    assert 'Only an event that is running can be finished' in page


@pytest.mark.parametrize('status', ('draft', 'pending_approval', 'cancelled'))
def test_ending_with_certificates_needs_an_event_that_ran(run, status):
    run['put'](status)
    run['client'].post(f"/spoc/end_event/{run['id']}", data={'template_id': '1'})
    assert run['status']() == status


# ── Criterion 2: the button that fits ───────────────────────────────────────

@pytest.mark.parametrize('status', RUNNING)
def test_a_running_event_is_finished_and_opened_again(run, status):
    run['put'](status)
    panel = run['panel']()
    assert 'Mark as finished' in panel and 'Open it again' not in panel
    assert 'End the event and send certificates' in panel
    run['client'].post(f"/spoc/toggle_status/{run['id']}", data={'move': 'finish'})
    assert run['status']() == 'completed'
    run['client'].post(f"/spoc/toggle_status/{run['id']}", data={'move': 'finish'})   # a second press changes nothing
    assert run['status']() == 'completed'
    panel = run['panel']()
    assert 'Open it again' in panel and 'Mark as finished' not in panel
    run['client'].post(f"/spoc/toggle_status/{run['id']}", data={'move': 'reopen'})
    assert run['status']() == 'active'


# ── Criterion 3: the tools stay on for the whole run ────────────────────────

@pytest.mark.parametrize('status', RUNNING + ('published',))
def test_the_spoc_and_the_coordinator_keep_their_tools(run, status):
    run['put'](status)
    assert f"/checkin/toggle/{run['id']}" in run['panel']()
    page = run['coord']().get('/coordinator/dashboard').get_data(as_text=True)
    card = re.search(rf'data-event-card="{run["id"]}"(.*?)<!-- ── MODALS', page, re.S).group(1)
    for tool in (f"/coordinator/runsheet/{run['id']}", f"/ticket/badges/{run['id']}.pdf", f"/interact/{run['id']}/host",
                 'Broadcast message'):
        assert tool in card, tool


def test_the_admins_report_counts_every_live_event(run):
    db, admin = run['db'], f"{_unique('runadmin')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    client = _login(run['app'], admin, 'SuperAdmin')

    def active():
        page = client.get('/admin/report').get_data(as_text=True)
        return int(re.search(r'sum-sub">(\d+) active', page).group(1)), page
    run['put']('completed')
    before, _ = active()
    run['put']('registration_open')
    after, page = active()
    assert after == before + 1 and 'Registration open' in page and 'Registration_open' not in page
    db.collection('users').document(admin).delete()


# ── Criterion 4: what the public hears of ───────────────────────────────────

@pytest.fixture
def prompts(monkeypatch):
    import zoho_zia
    seen = []
    monkeypatch.setattr(zoho_zia, 'ask_zia_chatbot', lambda message, prompt: seen.append(prompt) or 'ok')
    return seen


def _heard(run, prompts):
    guest = run['app'].test_client()
    del prompts[:]
    guest.post('/chatbot/ask', json={'message': 'Which events are open?'})
    return (f"/event/{run['id']}<" in guest.get('/sitemap.xml').get_data(as_text=True), run['title'] in prompts[0])


@pytest.mark.parametrize('status', ('registration_open', 'registration_closed', 'in_progress', 'active', 'published'))
def test_the_sitemap_and_the_assistant_know_every_listed_event(run, prompts, status):
    run['put'](status, visibility='Public')
    assert _heard(run, prompts) == (True, True)


@pytest.mark.parametrize('fields', ({'status': 'draft'}, {'status': 'cancelled'},
                                    {'status': 'active', 'visibility': 'Private'},
                                    {'status': 'registration_open', 'visibility': 'Members'}))
def test_neither_tells_of_an_event_people_can_not_see(run, prompts, fields):
    run['put'](**fields)
    assert _heard(run, prompts) == (False, False)


def test_a_students_public_page_lists_what_is_coming_up(run):
    db, usn = run['db'], _unique('1SN').upper()
    email = f"{_unique('portfolio')}@test.edu"
    _user(db, email, 'Student')
    db.collection('users').document(email).update({'usn': usn})
    db.collection('registrations').document(_unique('REG')).set({
        'event_id': run['id'], 'lead_email': email, 'lead_name': 'Asha', 'status': 'Confirmed', 'attendance': 'Pending'})
    guest = run['app'].test_client()
    for status, shown in (('registration_open', True), ('in_progress', True), ('completed', False), ('cancelled', False)):
        run['put'](status)
        assert ('Upcoming Events' in guest.get(f'/u/{usn}').get_data(as_text=True)) is shown, status


def test_an_odd_event_does_not_silence_the_assistant(run, prompts):
    """UPG-641: a judge without a name, or a list saved as something else, on
    one event stopped every answer for everyone."""
    run['put']('registration_open', visibility='Public', rooms=['Hall 1', None], agenda='To be announced',
               staff=[{'role': 'Judge', 'email': 'j1@test.edu'}, {'role': 'Judge', 'name': 'Dr Rao'}, 'someone'])
    assert _heard(run, prompts) == (True, True)
    assert 'Dr Rao' in prompts[0]
