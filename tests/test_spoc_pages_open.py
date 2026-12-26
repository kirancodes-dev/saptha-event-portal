"""
tests/test_spoc_pages_open.py — UPG-562: every organiser page opens, for every
kind of event, without an error, and shows its "How this page works".

Kinnu asked that "all the field need to win without an error". This is the
click-through in code: the SPOC creates one event of each kind in the wizard,
then opens every organiser page that takes an event (the paths come from the
app's own route list, so a new page is covered the day it is added) and the
pages that take none. Each must answer without a server error. One more event
is past its date but still marked open, the case Kinnu found.
"""
import datetime
import re
import uuid
from html import unescape

import pytest

from services_event_types import TYPES
from tests.test_event_creation import _create, _event_id, _form, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _unique

PREFIXES = ('/spoc/', '/coordinator/registrations/', '/certificates/events/', '/forms/builder/',
            '/forms/responses/', '/budgets/', '/tournament/', '/sports/fixtures/', '/cultural/',
            '/feedback/analytics/', '/feedback/summary/', '/feedback/view/', '/results/')
# Not pages: live streams, files and feeds, which tests of their own cover
SKIP = ('stream', 'export', '.json', '.png', '.jpg', '.pdf', '.csv', '.xlsx', 'download', '/api/',
        'scan-hud', 'nfc-verify', 'announcements/')
NO_EVENT_PAGES = ('/spoc/dashboard', '/spoc/dashboard?status=completed', '/spoc/dashboard?status=all',
                  '/spoc/create_event', '/spoc/analytics', '/spoc/budgets', '/spoc/profile')


def _event_pages(app):
    out = set()
    for rule in app.url_map.iter_rules():
        path = rule.rule
        if 'GET' not in rule.methods or not path.startswith(PREFIXES) or any(s in path for s in SKIP):
            continue
        if re.findall(r'<[^>]+>', path) != ['<event_id>']:
            continue
        out.add(path)
    return sorted(out)


@pytest.fixture
def events(spoc):  # noqa: F811
    client, db = spoc['client'], spoc['db']
    ids = {}
    for key in sorted(TYPES):
        ids[key] = _event_id(_create(client, _form(key, f"{_unique('open')} {key}")))
    # Past its last day but still marked open (Kinnu's badminton event)
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    stale = _event_id(_create(client, _form('sports_tournament', f"{_unique('stale')} past",
                                            date=yesterday, end_date=yesterday, reg_deadline=yesterday)))
    db.collection('events').document(stale).update({'status': 'registration_open', 'date': yesterday,
                                                    'end_date': yesterday})
    ids['past but open'] = stale
    return ids


def test_every_organiser_page_opens_for_every_kind_of_event(spoc, events):  # noqa: F811
    client = spoc['client']
    pages = _event_pages(spoc['app'])
    assert len(pages) >= 25, pages          # the route list really was read
    errors, no_help = [], []

    def check(kind, url):
        resp = client.get(url)
        if resp.status_code >= 500:
            errors.append((kind, url, resp.status_code))
        html = resp.get_data().decode('utf-8', 'replace')
        # Every organiser page on the app layout says how it works (UPG-561)
        if resp.status_code == 200 and 'class="app-main"' in html and 'data-page-help=' not in html:
            no_help.append(url)
    for path in NO_EVENT_PAGES:
        check('no event', path)
    for kind, event_id in events.items():
        for path in pages:
            check(kind, path.replace('<event_id>', event_id))
    assert errors == []
    assert sorted(set(re.sub(r'/[0-9a-f-]{36}', '/<id>', u) for u in no_help)) == []


def test_key_pages_say_how_they_work(spoc, events):  # noqa: F811
    client = spoc['client']
    event_id = events['technical_competition'] if 'technical_competition' in events else next(iter(events.values()))
    for url, words in [
        ('/spoc/dashboard', 'Your events, soonest first'),
        ('/spoc/create_event', 'Start a new event'),
        (f'/spoc/event/{event_id}/review', 'before it goes live'),
        (f'/coordinator/registrations/{event_id}', 'Everyone who registered'),
        (f'/certificates/events/{event_id}', 'certificates for this event'),
    ]:
        resp = client.get(url)
        assert resp.status_code == 200, url
        html = resp.get_data(as_text=True)
        box = re.search(r'<details class="page-help" data-page-help="[\w-]+">(.*?)</details>', html, re.S)
        assert box, url
        assert 'How this page works' in box[1] and words in box[1], url
        assert len(re.findall(r'<li>', box[1])) >= 1
    assert '/static/js/page-help.js' in client.get('/spoc/dashboard').get_data(as_text=True)


def test_the_help_names_only_what_is_on_its_page(spoc, events):  # noqa: F811
    """UPG-670: these five told the SPOC to do things their page doesn't have
    ("Pick the winner for each place, then save"). Every button and section the
    help names must be on the page itself."""
    client, db = spoc['client'], spoc['db']
    event_id = next(iter(events.values()))
    reg_id = str(uuid.uuid4())
    db.collection('registrations').document(reg_id).set({
        'event_id': event_id, 'team_name': 'Owls', 'lead_name': 'Asha', 'lead_email': 'asha-help@test.edu',
        'status': 'confirmed', 'attendance': 'Present', 'stay': {'status': 'requested', 'gender': 'female'},
        'members': [{'role': 'Lead', 'name': 'Asha', 'email': 'asha-help@test.edu'}],
        'scores': {'judge@test.edu': {'raw_total': 40, 'total': 40, 'judge_name': 'J'}}})
    for path, names, gone in [
        ('/spoc/room_allocation/{}', ('Save rooms', 'Auto-fill the draft', 'Final check & allocate'), 'for each group'),
        ('/spoc/event/{}/od', ('Print', 'CSV'), 'issue the letters'),
        ('/spoc/event/{}/stay', ('Offer a stay', 'Save', 'Allot'), 'Add the rooms you have'),
        ('/spoc/results/{}', ('Not scored yet', 'Publish results'), 'Pick the winner'),
        ('/spoc/judging/audit/{}', ('Change a mark',), 'Look for missing scores'),
    ]:
        resp = client.get(path.format(event_id))
        assert resp.status_code == 200, path
        html = resp.get_data(as_text=True)
        box = re.search(r'<details class="page-help".*?</details>', html, re.S)[0]
        rest = unescape(re.sub(r'<!--.*?-->|<title>.*?</title>', '', html.replace(box, ''), flags=re.S))
        text = unescape(box)
        for name in names:
            assert name in text, (path, name)
            assert re.search(rf'>\s*{re.escape(name)}\s*<', rest), (path, name)
        assert gone not in text, path
