"""
tests/test_tech_events.py — UPG-610 to UPG-612: which tools each kind of tech
event gets, the tech-events page, each event's tools page, links on the SPOC
and participant dashboards, the submission page for a paper presentation, and
contest-platform scores becoming the event's scores.
"""
import uuid

import pytest

import services_leaderboard
import services_spoc_panel
import services_tech
from tests.test_integration_flow import _create_event, _login, _unique, _user


@pytest.mark.parametrize('kind,expected', [
    ('hackathon', {'submissions', 'test', 'challenges'}),
    ('coding_contest', {'test', 'challenges', 'scores_import'}),
    ('quiz', {'test', 'quizmaster'}),
    ('paper_presentation', {'submissions'}),
    ('ctf', {'challenges'}),
    ('robotics', {'quizmaster'}),
    ('cultural_competition', set()),
    ('sports_tournament', set()),
])
def test_each_kind_of_event_gets_its_tools(kind, expected):
    assert set(services_tech.tools({'event_type': kind})) == expected


def test_a_custom_event_gets_every_tool_only_when_it_is_technical():
    assert set(services_tech.tools({'event_type': 'custom', 'category': 'Technical'})) == set(services_tech.ALL_TOOLS)
    assert services_tech.tools({'event_type': 'custom', 'category': 'Cultural'}) == ()


def test_the_spoc_panel_offers_tech_tools_and_the_submission_page_for_a_paper_presentation():
    paper = services_spoc_panel.kinds({'event_type': 'paper_presentation'})
    assert paper['hackathon'] and paper['tech']
    dance = services_spoc_panel.kinds({'event_type': 'cultural_competition'})
    assert not dance['hackathon'] and not dance['tech']


def test_import_matches_emails_members_and_team_names_and_reports_the_rest():
    regs = [('r1', {'lead_email': 'a@x.edu', 'team_name': 'Rocket', 'members': [{'email': 'm@x.edu'}]}),
            ('r2', {'lead_email': 'b@x.edu', 'lead_name': 'Bea'})]
    text = "handle,score\nA@x.edu,40\nrocket,55\nbea\t12.5\nnobody@x.edu,9\nb@x.edu,abc\nm@x.edu,-3"
    scores, problems = services_tech.parse_import(text, regs)
    assert scores == {'r1': 55.0, 'r2': 12.5}
    assert len(problems) == 3
    assert any('nobody@x.edu' in p for p in problems) and any('abc' in p for p in problems)


def _setup(real_app, kind):
    flask_app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    spoc_client = _login(flask_app, spoc, 'ClubSPOC')
    eid = _create_event(spoc_client, db, _unique('Tech'), '2030-03-03')
    db.collection('events').document(eid).update({'event_type': kind, 'category': 'Technical'})
    return flask_app, db, spoc_client, eid


def _reg(db, eid, lead, team, members=()):
    db.collection('registrations').document(str(uuid.uuid4())).set({
        'event_id': eid, 'lead_email': lead, 'lead_name': team + ' lead', 'team_name': team,
        'members': [{'name': 'Mate', 'email': m} for m in members], 'status': 'confirmed'})
    rid, _reg_doc = services_tech.registration_for(db, eid, lead)
    return rid


def test_the_tech_events_page_lists_tech_events_only_and_needs_no_login(real_app):
    flask_app, db, _spoc, eid = _setup(real_app, 'ctf')
    title = db.collection('events').document(eid).get().to_dict()['title']
    _f, _d, _s, other = _setup(real_app, 'cultural_competition')
    db.collection('events').document(other).update({'category': 'Cultural'})
    other_title = db.collection('events').document(other).get().to_dict()['title']
    page = flask_app.test_client().get('/tech')
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert title in html and other_title not in html
    assert 'Capture the flag' in html


def test_the_tools_page_is_for_staff_and_links_every_tool(real_app):
    flask_app, db, spoc_client, eid = _setup(real_app, 'quiz')
    page = spoc_client.get(f'/tech/{eid}/tools')
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert f'/tech/{eid}/test/manage' in html and f'/tech/{eid}/stage' in html
    assert f'/tech/{eid}/challenges/manage' not in html          # a quiz has no challenge board
    student = f"{_unique('stu')}@test.edu"
    _user(db, student, 'Student')
    client = _login(flask_app, student, 'Student')
    assert client.get(f'/tech/{eid}/tools').status_code == 403
    assert client.post(f'/tech/{eid}/tools/import', data={'rows': 'x,1'}).status_code == 403


def test_the_spoc_console_links_the_tech_tools(real_app):
    _flask_app, _db, spoc_client, eid = _setup(real_app, 'coding_contest')
    html = spoc_client.get('/spoc/dashboard').get_data(as_text=True)
    assert f'/tech/{eid}/tools' in html


def test_imported_platform_scores_become_the_events_scores(real_app):
    _flask_app, db, spoc_client, eid = _setup(real_app, 'coding_contest')
    a = _reg(db, eid, f"{_unique('a')}@test.edu", 'Alpha')
    b = _reg(db, eid, f"{_unique('b')}@test.edu", 'Beta')
    resp = spoc_client.post(f'/tech/{eid}/tools/import', data={'rows': 'team,score\nAlpha,300\nBeta,450\nGhost,10'})
    assert resp.status_code == 302
    regs = {r.id: r.to_dict() for r in db.collection('registrations').where('event_id', '==', eid).stream()}
    assert regs[a]['scores']['tech-imported']['total'] == 300
    rows = services_leaderboard.for_event(db, eid)
    assert [r['id'] for r in rows] == [b, a]
    # importing again replaces the old scores, and a team left out loses its entry
    spoc_client.post(f'/tech/{eid}/tools/import', data={'rows': 'Alpha,500'})
    regs = {r.id: r.to_dict() for r in db.collection('registrations').where('event_id', '==', eid).stream()}
    assert regs[a]['scores']['tech-imported']['total'] == 500
    assert 'tech-imported' not in (regs[b].get('scores') or {})


def test_push_keeps_the_judges_scores(real_app):
    _flask_app, db, _spoc, eid = _setup(real_app, 'quiz')
    a = _reg(db, eid, f"{_unique('a')}@test.edu", 'Alpha')
    db.collection('registrations').document(a).update({'scores': {'judge@test.edu': {'total': 8, 'judge_name': 'J'}}})
    event = dict(db.collection('events').document(eid).get().to_dict(), id=eid)
    services_tech.push_scores(db, eid, event, 'test', {a: 6})
    scores = db.collection('registrations').document(a).get().to_dict()['scores']
    assert scores['judge@test.edu']['total'] == 8 and scores['tech-online-test']['total'] == 6
    services_tech.push_scores(db, eid, event, 'test', {})
    scores = db.collection('registrations').document(a).get().to_dict()['scores']
    assert set(scores) == {'judge@test.edu'}


def test_a_member_sees_the_online_test_on_their_dashboard_once_it_is_published(real_app):
    flask_app, db, _spoc, eid = _setup(real_app, 'quiz')
    lead, mate = f"{_unique('lead')}@test.edu", f"{_unique('mate')}@test.edu"
    _reg(db, eid, lead, 'Quizzers', members=[mate])
    _user(db, mate, 'Student')
    client = _login(flask_app, mate, 'Student')
    assert f'/tech/{eid}/test' not in client.get('/participant/dashboard').get_data(as_text=True)
    db.collection('events').document(eid).update({'tech': {'test': {'settings': {'published': True}}}})
    html = client.get('/participant/dashboard').get_data(as_text=True)
    assert f'href="/tech/{eid}/test"' in html


def test_a_paper_presentation_team_lead_gets_the_submission_page(real_app):
    flask_app, db, _spoc, eid = _setup(real_app, 'paper_presentation')
    lead = f"{_unique('lead')}@test.edu"
    _reg(db, eid, lead, 'Papers')
    _user(db, lead, 'Student')
    client = _login(flask_app, lead, 'Student')
    assert f'href="/hackathon/{eid}"' in client.get('/participant/dashboard').get_data(as_text=True)
    page = client.get(f'/hackathon/{eid}')
    assert page.status_code == 200
    assert '— Paper presentation' in page.get_data(as_text=True)
