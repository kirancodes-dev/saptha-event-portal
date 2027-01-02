"""
tests/test_individual_ticket_links.py — UPG-708: the ticket of a chess player or
an athlete opens their event's own page, with the gold button a team's ticket
has for its tournament (UPG-344).
"""
import re

import pytest

from tests import headless
from tests.test_athletics_chess import meet_event  # noqa: F401  (an event of ten players, and its people's logins)
from tests.test_integration_flow import _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

CASES = {'chess': ('Pairings', '/chess/standings/{}'), 'athletics': ('Heats and results', '/athletics/results/{}')}


def _set_up(d, kind):
    """The chess or the meet made on the event, with its players."""
    events = d['db'].collection('events')
    ev = dict(events.document(d['event_id']).get().to_dict(), id=d['event_id'])
    d['owner'].post(f"/{kind}/{d['event_id']}/setup", data={'rounds': '4', 'events': '100 m'})
    after = events.document(d['event_id']).get().to_dict()
    assert after.get(kind) and not ev.get(kind)


@pytest.fixture
def player(meet_event):  # noqa: F811
    """One player of the event who also holds a ticket to a talk."""
    d = meet_event
    regs = d['db'].collection('registrations')
    snap = next(iter(regs.where('event_id', '==', d['event_id']).stream()))
    d['reg_id'], d['email'] = snap.id, snap.to_dict()['lead_email']
    _user(d['db'], d['email'], 'Student', name=snap.to_dict()['lead_name'])
    d['talk'] = _unique('talk')
    ev = d['db'].collection('events').document(d['event_id']).get().to_dict()
    d['db'].collection('events').document(d['talk']).set(
        {'title': 'A talk', 'status': 'active', 'date': ev['date'], 'time': '10:00', 'category': 'Technical'})
    regs.document(_unique('REG')).set({'event_id': d['talk'], 'event_title': 'A talk', 'lead_name': 'A player',
                                       'lead_email': d['email'], 'status': 'Confirmed'})
    return d


def _buttons(d):
    """Every gold page button on the player's tickets: [(where it goes, its words)]."""
    page = _login(d['app'], d['email'], 'Student').get('/participant/dashboard').get_data(as_text=True)
    assert 'A talk' in page
    return [(href, re.sub(r'<[^>]+>', '', words).strip()) for href, words in
            re.findall(r'<a href="([^"]+)"[^>]*data-tournament-page[^>]*>(.*?)</a>', page, re.S)]


@pytest.mark.parametrize('kind', sorted(CASES))
def test_a_players_ticket_opens_their_events_page_and_no_other_ticket_does(player, kind):
    d, (words, path) = player, CASES[kind]
    assert _buttons(d) == []                                           # nothing made yet
    _set_up(d, kind)
    link = (path.format(d['event_id']), words)
    assert _buttons(d) == [link]                                       # one: the talk's ticket has none
    assert d['app'].test_client().get(link[0]).status_code == 200
    regs, events = d['db'].collection('registrations'), d['db'].collection('events')
    regs.document(d['reg_id']).update({'status': 'Pending Payment'})
    assert _buttons(d) == []
    regs.document(d['reg_id']).update({'status': 'Confirmed'})
    events.document(d['event_id']).update({'status': 'completed'})     # over: under Past events, in words (UPG-732)
    assert _buttons(d) == [link]


def test_the_button_goes_when_the_organiser_leaves_fixtures_out(player, monkeypatch):
    _set_up(player, 'chess')
    with monkeypatch.context() as patch:
        patch.setattr('services_event_tools.unticked', lambda event, key: key == 'fixtures')
        assert _buttons(player) == []


@pytest.mark.parametrize('kind', sorted(CASES))
@pytest.mark.parametrize('size', [(360, 640), (375, 812)], ids=['360x640', '375x812'])
def test_on_a_phone_the_button_opens_a_page_that_fits(player, kind, size):
    d = player
    _set_up(d, kind)
    p, browser = headless.chromium()
    try:
        with headless.live_server(d['app']) as server:
            context = browser.new_context(viewport=dict(zip(('width', 'height'), size)))
            _routes(context, server.url)
            page = context.new_page()
            _login_in_browser(page, server.url, d['email'], 'Student')
            assert page.evaluate('document.documentElement.scrollWidth') <= size[0]
            with page.expect_navigation():
                page.click('[data-ticket-actions] [data-tournament-page]')
            assert page.url.endswith(CASES[kind][1].format(d['event_id']))
            assert page.evaluate('document.documentElement.scrollWidth') <= size[0]
    finally:
        browser.close()
        p.stop()
