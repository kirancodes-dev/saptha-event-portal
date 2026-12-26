"""
tests/test_home_event_pages.py — UPG-605: the home page links each event's own
public page (stage running order, athletics results, chess standings, tech
scoreboards), links the tech events page, and shows an act that is on stage
right now in the live strip, beside any live match.
"""
import datetime

import pytest

import services_athletics
import services_chess

from tests.test_integration_flow import _create_event, _login, _unique, _user


@pytest.fixture
def pages(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('evpagespoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(flask_app, spoc, 'ClubSPOC')
    soon = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
    ids = {}
    dance_title = _unique('Group Dance')
    ids['dance'] = _create_event(client, db, dance_title, soon, team=True)
    db.collection('events').document(ids['dance']).update({
        'status': 'registration_open', 'category': 'Cultural',
        'stage': {'acts': [{'id': 'r1', 'name': 'Team Nritya', 'slot': '10:00', 'status': 'done'},
                           {'id': 'r2', 'name': 'Rhythm Riders', 'slot': '10:10', 'status': 'on_stage'},
                           {'id': 'r3', 'name': 'Step Up Crew', 'slot': '10:20', 'status': 'waiting'}]}})
    ids['meet'] = _create_event(client, db, _unique('Track Meet'), soon, team=False)
    db.collection('events').document(ids['meet']).update({
        'status': 'registration_open', 'category': 'Sports',
        'athletics': services_athletics.setup({'r1': {'name': 'Asha'}}, ['100 m'])})
    ids['chess'] = _create_event(client, db, _unique('Rapid Chess'), soon, team=False)
    db.collection('events').document(ids['chess']).update({
        'status': 'registration_open', 'category': 'Sports',
        'chess': services_chess.setup([{'id': f'p{i}', 'name': n, 'team': ''}
                                       for i, n in enumerate(('Asha', 'Ravi', 'Meera', 'Kiran'))])})
    ids['ctf'] = _create_event(client, db, _unique('Campus CTF'), soon, team=True)
    db.collection('events').document(ids['ctf']).update({
        'status': 'registration_open', 'category': 'Technical',
        'tech': {'challenges': {'items': [{'id': 'c1', 'title': 'Warm-up', 'points': 100}]},
                 'quizmaster': {'teams': [{'id': 't1', 'name': 'Bytes'}]}}})
    ids['hidden'] = _create_event(client, db, _unique('Private Board CTF'), soon, team=True)
    db.collection('events').document(ids['hidden']).update({
        'status': 'registration_open', 'category': 'Technical',
        'tech': {'challenges': {'items': [{'id': 'c1', 'title': 'Warm-up', 'points': 100}],
                                'settings': {'scoreboard_public': False}}}})
    ids['plain'] = _create_event(client, db, _unique('Plain Seminar'), soon, team=False)
    db.collection('events').document(ids['plain']).update({'status': 'registration_open'})
    page = flask_app.test_client().get('/').get_data(as_text=True)
    yield page, ids, dance_title
    for eid in ids.values():
        db.collection('events').document(eid).delete()


def _card(page, eid):
    card = page[page.index(f'data-id="{eid}"'):]
    return card[:card.index('ev-footer')]


def _section(page, sid):
    start = page.index(f'id="{sid}"')
    return page[start:page.index('</section>', start)]


def test_each_card_links_its_own_public_page(pages):
    page, ids, _ = pages
    assert f'href="/cultural/lineup/{ids["dance"]}"' in _card(page, ids['dance'])
    assert 'Running order' in _card(page, ids['dance'])
    assert f'href="/athletics/results/{ids["meet"]}"' in _card(page, ids['meet'])
    assert f'href="/chess/standings/{ids["chess"]}"' in _card(page, ids['chess'])
    ctf = _card(page, ids['ctf'])
    assert f'href="/tech/{ids["ctf"]}/scoreboard"' in ctf and f'href="/tech/{ids["ctf"]}/stage/board"' in ctf
    # Every such link stops the card's own click from opening the popup
    assert ctf.count('data-h-click="index:19"') >= 2


def test_no_link_to_a_page_the_event_does_not_have(pages):
    page, ids, _ = pages
    plain = _card(page, ids['plain'])
    for path in ('/cultural/lineup/', '/athletics/results/', '/chess/standings/', '/scoreboard', '/tournament/fixtures/'):
        assert path not in plain
    # A scoreboard the coordinator keeps private is not linked
    assert '/scoreboard' not in _card(page, ids['hidden'])


def test_tech_events_page_is_linked_from_the_categories(pages):
    page, _, _ = pages
    cats = _section(page, 'categories')
    assert 'href="/tech"' in cats


def test_act_on_stage_shows_live_with_a_link_to_the_running_order(pages):
    page, ids, title = pages
    live = _section(page, 'live-now')
    assert 'data-live="true"' in live and 'Live now' in live
    assert 'Rhythm Riders' in live and title in live
    assert f'href="/cultural/lineup/{ids["dance"]}"' in live
    # Acts that are done or still waiting are not shown as live
    assert 'Team Nritya' not in live and 'Step Up Crew' not in live
    assert 'Live now' in _card(page, ids['dance'])
    assert 'href="#live-now"' in page


def test_the_linked_public_pages_open_without_login(real_app, pages):
    flask_app, _ = real_app
    page, ids, _ = pages
    anon = flask_app.test_client()
    for path in ('/tech', f'/cultural/lineup/{ids["dance"]}', f'/athletics/results/{ids["meet"]}',
                 f'/chess/standings/{ids["chess"]}', f'/tech/{ids["ctf"]}/scoreboard'):
        resp = anon.get(path)
        assert resp.status_code == 200, (path, resp.status_code)
