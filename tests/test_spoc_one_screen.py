"""
tests/test_spoc_one_screen.py — round 8 of Kinnu's SPOC console feedback.

UPG-559: an event past its date was still "Registration open" and listed under
Coming up, while its own panel said it was over. Now it reads "Event over",
sits under Ended, and its panel says to move it on. The stage buttons use plain
words ("Close registration", not "Advance to Registration closed"), and the
moves people rarely want (cancel, back to draft, archive) sit quietly under the
event's ⋮ with a confirm, never as a blue button.

UPG-560: no side list. The console is one column: the event list is on Home,
an open event has "All events" to go back, and the next events are in the ⋮
side menu on every page.
"""
import datetime
import re

import pytest

import services_menu
import services_page_help
from tests.test_integration_flow import _create_event, _login, _unique, _user
from utils_pagination import event_over, filter_events

YESTERDAY = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()


@pytest.fixture
def console(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('onespoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC', name='Ravi Kumar')
    client = _login(flask_app, spoc, 'ClubSPOC')
    tok = _unique('os').replace('-', '')

    def event(name, date, status, **more):
        event_id = _create_event(client, db, f'{tok} {name}', date, team=False)
        db.collection('events').document(event_id).update(dict({'status': status}, **more))
        return event_id

    def page(path='/spoc/dashboard'):
        resp = client.get(path)
        assert resp.status_code == 200, path
        return resp.get_data(as_text=True)
    return {'db': db, 'event': event, 'page': page, 'tok': tok}


def _list(html):
    return html[html.index('data-home-next'):html.index('data-home-numbers')]


def _panel(html, event_id):
    start = html.index(f'id="detail-panel-{event_id}"')
    nxt = html.find('id="detail-panel-', start + 10)
    return html[start:nxt if nxt > 0 else len(html)]


# ── UPG-559: past events ──────────────────────────────────────────────────────

def test_an_event_past_its_date_is_not_coming_up(console):
    c = console
    past = c['event']('Badminton', YESTERDAY, 'registration_open', end_date=YESTERDAY)
    soon = c['event']('Chess', '2031-01-05', 'registration_open')

    coming = _list(c['page']())
    assert f'id="card-{soon}"' in coming and f'id="card-{past}"' not in coming
    assert re.search(r'data-home-summary>[^<]*· 1 coming up · 1 ended<', c['page']())

    ended = c['page']('/spoc/dashboard?status=completed')
    row = re.search(rf'<li[^>]*id="card-{past}".*?</li>', ended, re.S)[0]
    assert re.search(r'badge bg-warning text-dark">Event over<', row)
    assert 'Registration open' not in row

    panel = _panel(ended, past)
    assert re.search(r'data-status-badge>\s*Event over', panel)
    assert 'data-still-open' in panel and 'still marked <strong>registration open</strong>' in panel


def test_event_over_and_the_filters():
    assert event_over({'status': 'completed', 'date': '2031-01-01'})
    assert event_over({'status': 'registration_open', 'date': YESTERDAY, 'end_date': YESTERDAY})
    assert not event_over({'status': 'registration_open', 'date': '2031-01-01'})
    assert not event_over({'status': 'draft', 'date': ''})
    evs = [{'id': 'a', 'title': 'A', 'status': 'registration_open', 'date': YESTERDAY},
           {'id': 'b', 'title': 'B', 'status': 'registration_open', 'date': '2031-01-01'},
           {'id': 'c', 'title': 'C', 'status': 'cancelled', 'date': '2031-01-01'}]
    assert [e['id'] for e in filter_events(evs, '', 'active')] == ['b']
    assert [e['id'] for e in filter_events(evs, '', 'completed')] == ['a']


# ── UPG-559: plain-word buttons, quiet cancel ────────────────────────────────

def test_stage_buttons_use_plain_words_and_cancel_is_quiet(console):
    c = console
    eid = c['event']('Quiz', '2031-02-01', 'registration_open')
    panel = _panel(c['page'](), eid)
    head = panel[:panel.index('data-still-open') if 'data-still-open' in panel else len(panel)]

    assert 'Advance to' not in panel
    forward = re.findall(r'<form[^>]*data-stage-button>(.*?)</form>', head, re.S)
    assert forward, 'no forward stage button'
    labels = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', f)).strip() for f in forward]
    assert any(label.startswith('Close registration') for label in labels), labels
    for f in forward:
        assert 'value="cancelled"' not in f and 'value="draft"' not in f

    more = re.search(r'<div class="dropdown" data-more-moves>.*?</ul>', head, re.S)[0]
    cancel = re.search(r'value="cancelled">\s*<button[^>]*>', more)[0]
    assert 'text-danger' in cancel and 'btn-primary' not in cancel
    assert re.search(r'data-confirm="Cancel event: [^"]*Quiz\?', cancel)
    assert 'Cancel event' in more


# ── UPG-560: one column, events in the ⋮ menu ───────────────────────────────

def test_the_console_is_one_column_with_a_way_back(console):
    c = console
    eid = c['event']('Hackathon', '2031-03-01', 'registration_open')
    html = c['page']()
    assert 'class="sidebar-column"' not in html and 'LEFT COLUMN' not in html
    assert 'Back to Events List' not in html
    back = re.search(r'<button[^>]*id="tour-global-btn"[^>]*>(.*?)</button>', html, re.S)
    assert back and 'All events' in back[1] and 'back-to-list active' in back[0]
    # Search, filters and the list are all on Home
    home = _list(html)
    for marker in ('id="event-search"', 'class="filter-pill-btn', f'id="card-{eid}"', 'sidebar-events-list'):
        assert marker in home, marker


def test_the_menu_lists_the_next_events_on_every_page(console):
    c = console
    soon = c['event']('Robotics', '2031-01-10', 'registration_open')
    past = c['event']('Football', YESTERDAY, 'registration_open', end_date=YESTERDAY)
    c['page']()                                   # the console saves the list
    for path in ('/spoc/dashboard', '/spoc/analytics'):
        html = c['page'](path)
        menu = html[html.index('id="side-menu"'):html.index('</aside>', html.index('id="side-menu"'))]
        assert 'Your events' in menu, path
        assert f'href="/spoc/dashboard#event-{soon}"' in menu
        assert f'#event-{past}"' not in menu
        assert menu.index('Your events') < menu.index('Discover')


def test_with_events_caps_and_skips_bad_entries():
    base = services_menu.menu_for('ClubSPOC', True)
    assert services_menu.with_events(base, None) == base
    assert services_menu.with_events(base, [{'title': 'no id'}]) == base
    many = [{'id': f'e{i}', 'title': f'Event {i}', 'date': '2031-01-01', 'badge': 'Draft'} for i in range(12)]
    out = services_menu.with_events(base, many)
    section = out[1]
    assert section['title'] == 'Your events' and len(section['items']) == 8
    assert section['items'][0] == {'href': '/spoc/dashboard#event-e0', 'icon': 'fa-calendar-day',
                                   'label': 'Event 0', 'detail': '2031-01-01 · Draft'}
    assert out[0] == base[0] and out[2:] == base[1:]


def test_page_help_is_for_organisers_only():
    assert services_page_help.help_for('/spoc/dashboard', 'ClubSPOC')['key'] == 'console'
    assert services_page_help.help_for('/certificates/events/x1/designer', 'ClubSPOC')['key'] == 'cert-designer'
    assert services_page_help.help_for('/certificates/events/x1', 'EventCoordinator')['key'] == 'certificates'
    assert services_page_help.help_for('/spoc/dashboard', 'Student') is None
    assert services_page_help.help_for('/spoc/dashboard', '') is None
    assert services_page_help.help_for('/participant/dashboard', 'ClubSPOC') is None
    for key, _, purpose, steps in services_page_help.PAGES:
        assert purpose.endswith('.') and 1 <= len(steps) <= 3, key
        assert all(len(s) <= 140 for s in steps), key


def test_pages_for_performers_and_the_audience_never_show_the_organisers_steps():
    """UPG-668: a student who also coordinates an event was told to "set the
    running order" on their own performance page."""
    def told(path):
        found = services_page_help.help_for(path, 'EventCoordinator')
        return found['key'], ' '.join([found['purpose']] + found['steps'])
    for path, key, own in (('/cultural/x1/entry/r1', 'performance', 'before the turn comes'),
                           ('/cultural/lineup/x1', 'lineup', 'who is next'),
                           ('/tournament/fixtures/x1', 'fixtures', 'points table'),
                           ('/sports/fixtures/x1', 'fixtures', 'points table')):
        got, text = told(path)
        assert got == key and own in text, path
        assert 'set the running order' not in text and 'put the fixtures live' not in text, path
    # the organiser's own pages keep theirs
    assert 'set the running order' in told('/cultural/x1')[1]
    assert 'set the running order' in told('/cultural/x1/score-sheet')[1]
    assert 'put the fixtures live' in told('/tournament/x1')[1]
    assert told('/tournament/x1/match/m1/live')[0] == told('/tournament/x1/match/m1/score')[0] == 'tournament-match'
