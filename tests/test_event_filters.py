"""
tests/test_event_filters.py — UPG-654: the events page and the calendar offered
six old names as the Type, most of which no event matched, and left out quizzes,
debates, marathons and the rest. On a phone the filter filled the first screen.
UPG-655: a fest's programme headed its days with the stored date.
UPG-656: a team member's calendar left out the events their team is in.
"""
import datetime
import re

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user

KINDS = {'quiz': 'Technical', 'run_ride': 'Sports', 'cultural_show': 'Cultural', 'hackathon': 'Technical'}


@pytest.fixture
def d(real_app):
    app, db = real_app
    spoc = f"{_unique('filter-spoc')}@test.local"
    _user(db, spoc, 'ClubSPOC', name='Filter SPOC')
    client = _login(app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    made = {}
    for kind, category in KINDS.items():
        title = _unique(f"Filter-{kind.replace('_', '-')}")
        event = _create_event(client, db, title, day)
        db.collection('events').document(event).update({'status': 'active', 'event_type': kind, 'category': category})
        made[kind] = (event, title)
    yield {'app': app, 'db': db, 'made': made}
    for event, _ in made.values():
        db.collection('events').document(event).delete()
    db.collection('users').document(spoc).delete()


def _found(d, address, **query):
    """Which of the four events a page shows, by the kind each one is."""
    page = d['app'].test_client().get(address, query_string=query)
    assert page.status_code == 200
    text = page.get_data(as_text=True)
    return {kind for kind, (_, title) in d['made'].items() if title in text}


def _choices(page, select):
    block = page.split(f'id="{select}"', 1)[1].split('</select>', 1)[0]
    return dict(re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)</option>', block))


@pytest.mark.parametrize('address,select,name', [('/events', 'ev-type', 'type'), ('/calendar', 'filter-type', 'event_type')])
def test_every_choice_of_type_finds_something(d, address, select, name):
    visitor = d['app'].test_client()
    page = visitor.get(address).get_data(as_text=True)
    offered = _choices(page, select)
    assert set(KINDS) <= set(offered)
    for key in KINDS:                                          # one kind shows that kind only
        assert _found(d, address, **{name: key}) == {key}
    # a group's name, a category's name and the old names still work
    assert _found(d, address, **{name: 'sports'}) == {'run_ride'}
    assert _found(d, address, **{name: 'cultural'}) == {'cultural_show'}
    assert _found(d, address, **{name: 'Technical'}) == {'quiz', 'hackathon'}
    assert _found(d, address, **{name: ''}) == set(KINDS)


def test_the_choice_made_stays_chosen(d):
    page = d['app'].test_client().get('/events?type=quiz').get_data(as_text=True)
    assert re.search(r'<option value="quiz" selected>', page)
    odd = d['app'].test_client().get('/events?type=chess_boxing').get_data(as_text=True)   # one no event is of
    assert re.search(r'<option value="chess_boxing" selected>Chess boxing<', odd) and 'No events match' in odd


def test_no_category_comes_up_empty(d):
    visitor = d['app'].test_client()
    offered = [c for c in _choices(visitor.get('/events').get_data(as_text=True), 'ev-cat') if c]
    assert {'Technical', 'Sports', 'Cultural'} <= set(offered)
    for category in offered:
        assert visitor.get('/events', query_string={'category': category, 'format': 'json'}).get_json()['count'] > 0


def test_a_team_member_has_the_event_in_their_calendar(d):
    db, (event, title) = d['db'], d['made']['quiz']
    lead, mate = f"{_unique('cal-lead')}@test.local", f"{_unique('cal-mate')}@test.local"
    for email in (lead, mate):
        _user(db, email, 'Student', name='Calendar Student')
    reg = _unique('cal-reg')
    db.collection('registrations').document(reg).set({'event_id': event, 'lead_email': lead, 'status': 'confirmed',
                                                      'members': [{'name': 'Mate', 'email': mate}]})
    try:
        for email in (lead, mate):
            client = _login(d['app'], email, 'Student')
            assert client.get('/calendar/feed.ics').get_data(as_text=True).count('BEGIN:VEVENT') == 1
            page = client.get('/calendar?my_events=1').get_data(as_text=True)
            assert title in page and d['made']['hackathon'][1] not in page
        db.collection('registrations').document(reg).update({'status': 'cancelled'})
        assert 'BEGIN:VEVENT' not in _login(d['app'], mate, 'Student').get('/calendar/feed.ics').get_data(as_text=True)
    finally:
        db.collection('registrations').document(reg).delete()
        for email in (lead, mate):
            db.collection('users').document(email).delete()
    # a visitor has no events of their own to choose
    assert 'My events only' not in d['app'].test_client().get('/calendar').get_data(as_text=True)


def test_a_fest_heads_its_days_in_words(d):
    db, (event, title), (fest, _) = d['db'], d['made']['quiz'], d['made']['cultural_show']
    db.collection('events').document(fest).update({'event_type': 'fest', 'is_fest': True})
    db.collection('events').document(event).update({'parent_event_id': fest, 'date': '2027-01-09'})
    page = d['app'].test_client().get(f'/event/{fest}').get_data(as_text=True)
    programme = page.split('id="programme"', 1)[1].split('</section>', 1)[0]
    assert title in programme and 'Sat, 9 Jan 2027</h3>' in programme and '2027-01-09' not in programme


def test_on_a_phone_the_first_event_shows_under_the_filter(d):
    from tests.headless import chromium, live_server
    p, browser = chromium()
    try:
        with live_server(d['app']) as server:
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.goto(server.url + '/events', wait_until='load')
            box = page.locator('.filter-bar').bounding_box()
            top = page.locator('.ev-card').first.bounding_box()['y']
            wide = page.evaluate('document.documentElement.scrollWidth')
    finally:
        browser.close()
        p.stop()
    assert box['height'] < 260 and top < 600 and wide <= 390
