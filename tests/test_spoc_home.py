"""
tests/test_spoc_home.py — UPG-558: the SPOC console opens clean.

Kinnu found the landing page messy: two Create event buttons, six number tiles,
two charts, a live feed and an announcement form on first load, and every event
ever made in the list. Now the list starts with the events still to run,
soonest first, and Home shows those events with the next step for each. The
numbers, charts, announcements and activity are folded away underneath, and
Create event lives in the ⋮ menu.
"""
import re

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user


@pytest.fixture
def home(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('homespoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC', name='Asha Rao')
    client = _login(flask_app, spoc, 'ClubSPOC')
    tok = _unique('hm').replace('-', '')

    def event(name, date, status):
        event_id = _create_event(client, db, f'{tok} {name}', date, team=False)
        db.collection('events').document(event_id).update({'status': status})
        return event_id

    def page(query=''):
        resp = client.get('/spoc/dashboard' + query)
        assert resp.status_code == 200
        return resp.get_data(as_text=True)
    return {'db': db, 'client': client, 'event': event, 'page': page, 'tok': tok}


def _sidebar(html):
    """The event list. Since UPG-560 it is on Home, not in a side column."""
    return html[html.index('data-home-next'):html.index('data-home-numbers')]


def _home(html):
    return html[html.index('<div id="global-panel"'):html.index('<!-- Panel 2:')]


def _order(html, tok):
    return re.findall(rf'sidebar-event-title">{tok} ([A-Za-z]+)<', html)


def test_the_list_opens_on_events_still_to_run_soonest_first(home):
    h = home
    h['event']('Later', '2031-03-20', 'registration_open')
    h['event']('Sooner', '2031-01-05', 'registration_open')
    h['event']('Draft', '2031-02-10', 'draft')
    h['event']('Over', '2025-01-10', 'completed')
    h['event']('Earlier', '2024-06-01', 'certified')

    first = h['page']()
    assert _order(first, h['tok']) == ['Sooner', 'Draft', 'Later']            # nothing ended
    ended = h['page']('?status=completed')
    assert _order(ended, h['tok']) == ['Over', 'Earlier']                      # newest first
    every = h['page']('?status=all')
    assert sorted(_order(every, h['tok'])) == ['Draft', 'Earlier', 'Later', 'Over', 'Sooner']
    # The old ?status=active link still means "still to run"
    assert _order(h['page']('?status=active'), h['tok']) == ['Sooner', 'Draft', 'Later']

    pills = re.findall(r'class="filter-pill-btn( active)?" data-filter="(\w+)"[^>]*>([^<]+)<', first)
    assert [(label, bool(on)) for on, _, label in pills] == [('Coming up', True), ('Ended', False), ('All', False)]
    assert re.search(r'data-home-summary>[^<]*· 3 coming up · 2 ended<', first)


def test_home_lists_whats_coming_up_with_the_next_step_and_folds_the_rest(home):
    h = home
    open_id = h['event']('Open', '2031-01-05', 'registration_open')
    draft_id = h['event']('Draft', '2031-02-10', 'draft')
    h['event']('Over', '2025-01-10', 'completed')
    html = h['page']()
    panel = _home(html)

    assert re.search(r'id="page-title">Good (morning|afternoon|evening), ', panel)
    rows = re.findall(r'<li class="home-row[^"]*"[^>]*data-home-row.*?</li>', panel, re.S)
    assert len(rows) == 2 and f'data-h-a0="{open_id}"' in rows[0] and f'data-h-a0="{draft_id}"' in rows[1]
    assert 'Registration open' in rows[0] and f'href="/coordinator/registrations/{open_id}"' in rows[0]
    assert '>Draft<' in rows[1] and f'href="/spoc/event/{draft_id}/review"' in rows[1]
    assert 'Over' not in ''.join(rows)

    # The numbers, charts, announcement form and activity feed are still there, folded
    folds = re.findall(r'<details class="home-fold[^"]*" (data-home-\w+)>', panel)
    assert folds == ['data-home-numbers', 'data-home-announce', 'data-home-activity']
    assert '<details class="home-fold mb-3" data-home-numbers open' not in panel
    numbers = panel[panel.index('data-home-numbers'):panel.index('data-home-announce')]
    for marker in ('id="stat-total-events"', 'id="stat-total-regs"', 'id="stat-present"', 'id="regChart"',
                   'id="attChart"', 'id="stats-sync-icon"', 'href="/spoc/analytics"'):
        assert marker in numbers, marker
    assert 'id="ann-form"' in panel[panel.index('data-home-announce'):panel.index('data-home-activity')]
    assert 'id="live-activity-feed"' in panel[panel.index('data-home-activity'):]
    # Division is in the line under the greeting, not a tile
    assert 'stat-label">Division<' not in html
    # Every event's own panel is still on the page for the rows to open
    assert f'id="detail-panel-{open_id}"' in html and f'id="detail-panel-{draft_id}"' in html


def test_create_event_is_in_the_menu_not_on_the_page(home):
    h = home
    h['event']('Open', '2031-01-05', 'registration_open')
    html = h['page']()
    bar = html[html.index('<header class="app-bar'):html.index('</header>')]
    assert 'create_event' not in bar
    assert 'Create event' not in _home(html)
    menu = html[html.index('id="side-menu"'):]
    assert 'href="/spoc/create_event"' in menu


def test_the_empty_states(home, real_app):
    h = home
    fresh = h['page']()
    assert 'Create your first event' in _home(fresh) and 'You have no events yet.' in _sidebar(fresh)

    h['event']('Over', '2025-01-10', 'completed')
    only_ended = h['page']()
    assert 'Nothing coming up.' in _home(only_ended)
    assert 'href="/spoc/dashboard?status=completed"' in _sidebar(only_ended)
    # Looking at ended events, Home doesn't claim nothing is coming up
    # Looking at ended events, the list shows them
    assert re.search(r'sidebar-event-title">\w+ Over<', _home(h['page']('?status=completed')))


def test_the_list_says_the_status_in_plain_words(home):
    h = home
    h['event']('Open', '2031-01-05', 'registration_open')
    side = _sidebar(h['page']())
    assert 'Registration open' in side and 'Registration_open' not in side
    assert re.search(r'badge bg-success"[^>]*>\s*Registration open', side)
