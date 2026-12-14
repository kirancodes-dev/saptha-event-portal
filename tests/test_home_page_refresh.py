"""
tests/test_home_page_refresh.py — UPG-281: the home page shows live volleyball
(and any sport) scores from each event's tournament, today's fixtures, upcoming
counts per category, a three-step guide and a fixtures link on tournament cards;
it still invents nothing and needs no inline script.
"""
import datetime
import os
import re

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tournament(today, live=True):
    teams = [{'id': 'ra', 'name': 'CSE Smashers'}, {'id': 'rb', 'name': 'ECE Spikers'},
             {'id': 'rc', 'name': 'MBA Blockers'}, {'id': 'rd', 'name': 'Civil Diggers'}]
    m1 = {'id': 'm1', 'round': 1, 'stage': 'knockout', 'label': 'Semi-final', 'home': 'ra', 'away': 'rb',
          'date': today, 'time': '10:00', 'venue': 'Court 1', 'home_score': 1, 'away_score': 0,
          'winner': None, 'sets': [{'home': 25, 'away': 21}, {'home': 14, 'away': 11}],
          'status': 'live' if live else 'played'}
    m2 = {'id': 'm2', 'round': 1, 'stage': 'knockout', 'label': 'Semi-final', 'home': 'rc', 'away': 'rd',
          'date': today, 'time': '16:30', 'venue': 'Court 2', 'home_score': None, 'away_score': None,
          'winner': None, 'sets': [], 'status': 'scheduled'}
    return {'format': 'knockout', 'sport': 'volleyball', 'teams': teams, 'matches': [m1, m2]}


@pytest.fixture
def home(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('homespoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(flask_app, spoc, 'ClubSPOC')
    today = datetime.date.today().isoformat()
    later = (datetime.date.today() + datetime.timedelta(days=9)).isoformat()
    vb_title = _unique('Inter-dept Volleyball')
    vb = _create_event(client, db, vb_title, today, team=True)
    db.collection('events').document(vb).update({
        'status': 'registration_open', 'category': 'Sports', 'tournament': _tournament(today)})
    tech = _create_event(client, db, _unique('Code Sprint'), later, team=False)
    db.collection('events').document(tech).update({'status': 'registration_open'})
    page = flask_app.test_client().get('/').get_data(as_text=True)
    yield flask_app, db, page, vb, vb_title
    for eid in (vb, tech):
        db.collection('events').document(eid).delete()


def _section(page, sid):
    start = page.index(f'id="{sid}"')
    return page[start:page.index('</section>', start)]


def test_live_matches_show_set_scores_and_link_to_the_fixtures(home):
    _, _, page, vb, title = home
    live = _section(page, 'live-now')
    assert 'data-live="true"' in live and 'Live now' in live
    assert 'CSE Smashers' in live and 'ECE Spikers' in live and title in live
    # Sets won (1-0) beside the running score of the current set (14-11)
    hidden = r'(?:<span class="visually-hidden">[^<]*</span>)?'
    assert re.search(r'live-card__sets[^>]*>1</span>' + hidden + '14', live)
    assert re.search(r'live-card__sets[^>]*>0</span>' + hidden + '11', live)
    assert 'Set 2' in live and f'href="/tournament/fixtures/{vb}"' in live
    # Today's next match on court follows, with its start time and no score
    assert 'MBA Blockers' in live and '16:30' in live
    assert live.index('CSE Smashers') < live.index('MBA Blockers')
    # The navigation, hero button and the event's card point at the live scores
    assert 'href="#live-now"' in page
    assert re.search(r'<strong>1</strong><span>match live</span>', page)
    card = page[page.index(f'data-id="{vb}"'):]
    card = card[:card.index('ev-footer')]
    assert 'Live now' in card and f'href="/tournament/fixtures/{vb}"' in card


def test_no_live_strip_without_live_or_todays_matches(real_app):
    flask_app, db = real_app
    page = flask_app.test_client().get('/').get_data(as_text=True)
    if 'live-card--live' not in page and 'id="live-now"' in page:
        pytest.skip('another test left a tournament with matches today in the shared database')
    if 'id="live-now"' not in page:
        assert 'Live scores' not in page and 'match live' not in page


def test_category_tiles_count_upcoming_events_and_use_the_existing_filter(home):
    _, _, page, _, _ = home
    cats = _section(page, 'categories')
    for name, key in (('Technical', 'index:2'), ('Cultural', 'index:3'), ('Sports', 'index:4'), ('Management', 'index:5')):
        assert re.search(rf'data-h-click="{key}">\s*<span class="cat-tile__icon"', cats), name
        assert f'cat-tile__name">{name}<' in cats
    assert re.search(r'cat-tile--sports.*?(\d+) upcoming', cats, re.S)
    assert re.search(r'cat-tile--technical.*?(\d+) upcoming', cats, re.S)
    assert 'data-h-click="index:60"' in cats
    with open(os.path.join(ROOT, 'static/js/handlers/index.js'), encoding='utf-8') as fh:
        handlers = fh.read()
    assert '"index:60"' in handlers and "setCategoryFilter('all'" in handlers


def test_three_steps_and_the_page_still_invents_nothing(home):
    _, _, page, _, _ = home
    join = _section(page, 'join')
    for step in ('Find an event', 'Register online', 'Walk in with your QR'):
        assert step in join
    for gone in ('How It Works', 'Under 60 Seconds', 'data-count=', 'stat-counter', 'href="/calendar"'):
        assert gone not in page, gone
    assert not re.search(r'\b\d+(\.\d+)?\s?[KkM]\+|\b\d+\+\s+(colleges|universities|students|events)', page)
    assert page.count('<footer') == 1


def test_the_home_page_adds_no_inline_script_and_loads_its_own_files(home):
    _, _, page, _, _ = home
    assert '/static/css/home.css' in page and '/static/js/pages/home.js' in page
    assert not re.search(r'\son[a-z]+="', page)                     # no inline handlers
    for path in ('static/css/home.css', 'static/js/pages/home.js'):
        assert os.path.isfile(os.path.join(ROOT, path)), path
    with open(os.path.join(ROOT, 'static/js/pages/home.js'), encoding='utf-8') as fh:
        js = fh.read()
    assert "getElementById('live-now')" in js and 'document.hidden' in js and 'innerHTML = freshList.innerHTML' in js
    assert 'eval(' not in js and 'showToast' not in js


def test_coming_up_items_carry_a_countdown_date(home):
    _, _, page, _, _ = home
    hero = page[page.index('id="hero"'):page.index('id="live-now"')]
    for d in re.findall(r'data-starts="([^"]*)"', hero):
        assert re.fullmatch(r'\d{4}-\d{2}-\d{2}', d)


def test_a_finished_match_leaves_only_todays_fixtures(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('homespoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(flask_app, spoc, 'ClubSPOC')
    today = datetime.date.today().isoformat()
    eid = _create_event(client, db, _unique('Volleyball done'), today, team=True)
    db.collection('events').document(eid).update({
        'status': 'registration_open', 'category': 'Sports', 'tournament': _tournament(today, live=False)})
    try:
        page = flask_app.test_client().get('/').get_data(as_text=True)
        live = _section(page, 'live-now')
        mine = live[live.index('MBA Blockers') - 600:] if 'MBA Blockers' in live else ''
        assert 'MBA Blockers' in live and '16:30' in live
        assert 'CSE Smashers' not in mine
    finally:
        db.collection('events').document(eid).delete()
