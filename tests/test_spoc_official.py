"""
tests/test_spoc_official.py — round 9 of Kinnu's SPOC console feedback.

UPG-563: each event panel shows where the event is, on one line: Draft,
Registration open, Registration closed, Event day, After the event. Earlier
stages are ticked and the current one is marked.

UPG-564: the tools on the event panel have plain names, and the ones used now
and then (CSV download, NFC test, old certificate templates, bulk send) sit
under "More tools".

UPG-565: a formal look. No frosted glass or bounce on the console, dates read
"Mon, 28 Dec 2026" (the ISO date stays in <time datetime>), the event's kind
and venue sit on one quiet line, and the "%100;" typo is gone.

UPG-566: a SPOC whose events are all drafts (or who has none) sees "How an
event runs" in five steps on Home.
"""
import re

import pytest

import services_spoc_panel
from app import _nice_date
from tests.test_integration_flow import _create_event, _login, _unique, _user


@pytest.fixture
def console(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('offspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC', name='Asha Rao')
    client = _login(flask_app, spoc, 'ClubSPOC')
    tok = _unique('of').replace('-', '')

    def event(name, date, status, **more):
        event_id = _create_event(client, db, f'{tok} {name}', date, team=False)
        db.collection('events').document(event_id).update(dict({'status': status}, **more))
        return event_id

    def page(path='/spoc/dashboard?status=all'):
        resp = client.get(path)
        assert resp.status_code == 200, path
        return resp.get_data(as_text=True)
    return {'db': db, 'event': event, 'page': page}


def _panel(html, event_id):
    start = html.index(f'id="detail-panel-{event_id}"')
    nxt = html.find('id="detail-panel-', start + 10)
    return html[start:nxt if nxt > 0 else len(html)]


def _text(fragment):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', fragment)).strip()


# ── UPG-563: the stage line ─────────────────────────────────────────────────

def test_stage_line_marks_done_now_and_next():
    line = services_spoc_panel.stage_line('closed')
    assert [s['label'] for s in line] == ['Draft', 'Registration open', 'Registration closed',
                                          'Event day', 'After the event']
    assert [s['state'] for s in line] == ['done', 'done', 'now', 'next', 'next']
    assert [s['state'] for s in services_spoc_panel.stage_line('draft')][0] == 'now'
    assert all(s['state'] == 'next' for s in services_spoc_panel.stage_line('cancelled'))


def test_each_event_panel_shows_where_it_is(console):
    c = console
    open_id = c['event']('Debate', '2031-04-01', 'registration_open')
    gone_id = c['event']('Relay', '2031-04-02', 'cancelled')
    html = c['page']()

    line = re.search(r'<nav class="stage-line[^>]*data-stage-line.*?</nav>', _panel(html, open_id), re.S)[0]
    assert re.search(r'class="stage-done" data-stage-step="draft"', line)
    assert re.search(r'class="stage-now" data-stage-step="open" aria-current="step"', line)
    assert re.search(r'class="stage-next" data-stage-step="after"', line)
    assert line.count('aria-current="step"') == 1

    gone = _panel(html, gone_id)
    assert 'data-stage-cancelled' in gone and 'aria-current="step"' not in gone


# ── UPG-564: plain names, rare tools folded ─────────────────────────────────

OLD_NAMES = ('Staff Count', 'Registration Capacity Meter', 'Assigned Coordinators', 'Assign Coordinator',
             'Export Registrations', 'QR Ticket Scanner', 'NFC Check-in Simulator', 'Rooms &amp; Capacities',
             'Auto-Allocated', 'AI Schedule Optimizer', 'Info Priority', 'Bulk Email Broadcast',
             'Manage Judges', 'OpenHall', 'Live Leaderboard', 'Strictness Audit', 'Elimination Manager',
             'Visual Cert Templates', 'Bulk Send Certs', 'Feedback Summary', 'Confirm &amp; End Event',
             'AI Copywriter', 'Onboarding Tour', 'Sync Live Stats', 'Share Links &amp; Sources')


def test_event_tools_use_plain_names(console):
    c = console
    eid = c['event']('Quiz Bowl', '2031-05-01', 'registration_open')
    html = c['page']()
    for old in OLD_NAMES:
        assert old not in html, old
    panel = _text(_panel(html, eid))
    for new in ('Download the list (Excel)', 'Share links and QR codes', 'Check people in (QR scanner)',
                'Set up rooms', 'Email everyone who registered', 'Add judges', 'Scores and leaderboard',
                'Certificates', 'Download the event report (Excel)', 'How full it is', 'Add a coordinator'):
        assert new in panel, new
    assert re.search(r'<option value="info">Information</option>', html)
    assert 'Post notice' in html


def test_rare_tools_sit_under_more_tools(console):
    c = console
    eid = c['event']('Hack Night', '2031-05-02', 'registration_open')
    panel = _panel(c['page'](), eid)
    folds = re.findall(r'<details class="more-tools" data-more-tools><summary>More tools</summary>(.*?)</details>',
                       panel, re.S)
    folded = ' '.join(folds)
    for href in (f'/spoc/export_csv/{eid}', f'/spoc/ticket/nfc-verify/{eid}', f'/spoc/bulk_certs/{eid}'):
        assert href in folded, href
    # The main tools stay in view
    for href in (f'/spoc/export_excel/{eid}', f'/spoc/scan/{eid}', f'/certificates/events/{eid}"'):
        assert href not in folded and href in panel, href


# ── UPG-565: formal look ────────────────────────────────────────────────────

def test_nice_date_reads_like_a_letter():
    assert _nice_date('2026-12-28') == 'Mon, 28 Dec 2026'
    assert _nice_date('2031-01-05T10:00') == 'Sun, 5 Jan 2031'
    assert _nice_date('') == 'Date not set'
    assert _nice_date('Next week') == 'Next week'


def test_console_looks_formal(console):
    c = console
    eid = c['event']('Robotics Expo', '2031-06-14', 'registration_open', venue='Main Hall')
    html = c['page']()
    panel = _panel(html, eid)
    assert '<time datetime="2031-06-14">Sat, 14 Jun 2031</time>' in panel
    meta = re.search(r'<div class="event-meta" data-event-meta>(.*?)</div>', panel, re.S)[1]
    assert 'Main Hall' in _text(meta) and 'Venue:' not in panel
    assert '%100;' not in html
    # The override that removes the frosted glass and the lift on hover
    assert 'UPG-565: a formal look' in html
    assert re.search(r'backdrop-filter: none !important', html)
    assert re.search(r'transform: none !important', html)


# ── UPG-566: how an event runs ──────────────────────────────────────────────

def test_first_event_guide_until_one_is_live(console):
    c = console
    html = c['page']()
    guide = re.search(r'<section[^>]*data-first-guide.*?</section>', html, re.S)
    assert guide, 'no guide for a SPOC with no events'
    steps = re.findall(r'<li>', guide[0])
    assert len(steps) == 5 and 'href="/spoc/create_event"' in guide[0]

    c['event']('Draft Fest', '2031-07-01', 'draft')
    assert 'data-first-guide' in c['page']()
    c['event']('Live Fest', '2031-07-02', 'registration_open')
    assert 'data-first-guide' not in c['page']()


def test_first_event_helper():
    assert services_spoc_panel.first_event([])
    assert services_spoc_panel.first_event([{'status': 'draft', 'date': '2031-01-01'}])
    assert not services_spoc_panel.first_event([{'status': 'registration_open', 'date': '2031-01-01'}])
