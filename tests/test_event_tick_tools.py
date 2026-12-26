"""
tests/test_event_tick_tools.py — UPG-583: one tick for each tool.

An event with work saved in every tool shows only the ticked ones, on the
organiser's console and to students; the create form asks only what the ticked
tools need; tools can be added or removed at any time and nothing saved is
lost; an event saved with the five older ticks (UPG-531) shows what it did.
"""
import datetime
import re

import pytest

import services_event_tools as event_tools
import services_tech
from services_event_types import TYPES, parse_form, ticked
from tests.test_event_tools import _dashboard, portal  # noqa: F401  (fixture)
from tests.test_integration_flow import _login, _unique, _user

ALL = list(event_tools.TOOL_KEYS)


def _day(n=20):
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


def _everything():
    """What an event holds once every tool has been set up."""
    return {
        'judging_criteria': [{'name': 'Idea', 'max_score': 10}], 'total_rounds': 3, 'prizes': {'1st': '5000'},
        'hackathon': {'problem_statements': [{'id': 'ps1', 'title': 'Smart parking', 'description': 'Find a slot',
                                              'release_at': '2026-01-01T00:00:00+00:00'}]},
        'tournament': {'format': 'knockout', 'sport': 'volleyball',
                       'teams': [{'id': 'ra', 'name': 'CSE Smashers'}, {'id': 'rb', 'name': 'ECE Spikers'}],
                       'matches': [{'id': 'm1', 'round': 1, 'stage': 'knockout', 'label': 'Final', 'home': 'ra',
                                    'away': 'rb', 'date': datetime.date.today().isoformat(), 'time': '10:00',
                                    'venue': 'Court 1', 'home_score': 1, 'away_score': 0, 'winner': None,
                                    'sets': [{'home': 25, 'away': 21}], 'status': 'live'}]},
        'stage': {'acts': [{'id': 'a1', 'name': 'Nritya', 'status': 'on_stage', 'minutes': 5, 'seconds': 0,
                            'started_at': '', 'ended_at': '', 'overrun': 0}]},
        'tech': {'test': {'settings': {'published': True, 'title': 'Round 1 test'},
                          'questions': [{'id': 'q1', 'kind': 'mcq', 'text': 'Two plus two?', 'options': ['3', '4'],
                                         'answer': [1], 'points': 1}]},
                 'challenges': {'settings': {'title': 'Capture the flag'},
                                'items': [{'id': 'c1', 'title': 'Warm-up', 'released': True, 'points': 50}]},
                 'quizmaster': {'title': 'Quiz final', 'teams': ['r1'], 'status': 'live'}},
    }


# What each tool puts on the console, and the pages students and visitors open for it
CONSOLE = {
    'problems': '/spoc/hackathon/{id}', 'submissions': '/spoc/hackathon/{id}', 'test': '/tech/{id}/test/manage',
    'challenges': '/tech/{id}/challenges/manage', 'quizmaster': '/tech/{id}/stage',
    'scores_import': '/tech/{id}/tools#import', 'judging': '/spoc/judging/audit/{id}',
    'rounds': '/spoc/round_panel/{id}', 'fixtures': '/tournament/{id}', 'running_order': '/cultural/{id}',
    'placement': '/placement/{id}'}
STUDENT = {
    'problems': ['/hackathon/{id}'], 'submissions': ['/hackathon/{id}'], 'test': ['/tech/{id}/test'],
    'challenges': ['/tech/{id}/challenges', '/tech/{id}/scoreboard'], 'quizmaster': ['/tech/{id}/stage/board'],
    'fixtures': ['/tournament/fixtures/{id}', '/tournament/screen/{id}', '/tournament/live/{id}/m1'],
    'running_order': ['/cultural/lineup/{id}']}


@pytest.fixture
def ready(portal):  # noqa: F811
    """An event with every tool set up; `show(tools)` ticks exactly these."""
    p = portal
    event_id = p['event']('custom', [])
    ref = p['db'].collection('events').document(event_id)
    ref.update(_everything())
    student = p['student'](event_id)

    def show(tools):
        updates = event_tools.updates(tools)
        if 'placement' in tools:
            updates['placement'] = {'company': 'Acme'}
        ref.update(updates)
        return event_id
    yield dict(p, event_id=event_id, ref=ref, student=student, show=show)
    ref.delete()   # its match is live today: other tests count the live matches


# ── Criterion 1: each tick alone shows its tool and nothing else ────────────

@pytest.mark.parametrize('tool', ALL)
def test_one_tick_shows_that_tool_alone_on_the_console_and_to_students(ready, tool):
    r = ready
    event_id = r['show']([tool])
    panel = r['console'](event_id)
    hrefs = set(re.findall(r'href="([^"]+)"', panel))
    mine = CONSOLE[tool].format(id=event_id)
    assert mine in hrefs
    others = {u.format(id=event_id) for u in CONSOLE.values()} - {mine}
    assert not hrefs & others

    student = r['student']
    opens = {u.format(id=event_id) for u in STUDENT.get(tool, [])}
    for path in sorted({u.format(id=event_id) for urls in STUDENT.values() for u in urls}):
        code = student.get(path).status_code
        assert (code == 200) == (path in opens), (tool, path, code)

    # The event's public page and the home page name only this tool's pages
    page = student.get(f'/event/{event_id}').get_data(as_text=True)
    home = r['app'].test_client().get('/').get_data(as_text=True)
    for other, urls in STUDENT.items():
        if other == tool:
            continue
        for url in (u.format(id=event_id) for u in urls if u.format(id=event_id) not in opens):
            assert f'href="{url}"' not in page and f'href="{url}"' not in home, (tool, url)
    assert ('5,000' in page) == event_tools.competing([tool])          # prizes only when a tool decides winners


def test_problems_alone_give_the_team_problems_to_read_and_nothing_to_send_in(ready):
    r = ready
    event_id = r['show'](['problems'])
    page = r['student'].get(f'/hackathon/{event_id}').get_data(as_text=True)
    assert 'Smart parking' in page and f'/hackathon/{event_id}/submit' not in page
    r['student'].post(f'/hackathon/{event_id}/submit', data={'x': 'y'})
    assert not list(r['db'].collection('project_submissions').where('event_id', '==', event_id).stream())
    dashboard = _dashboard(r['student'])
    assert 'Problem statements' in dashboard and 'Submission page' not in dashboard

    r['show'](['submissions'])
    page = r['student'].get(f'/hackathon/{event_id}').get_data(as_text=True)
    assert 'Smart parking' not in page


def test_judges_have_the_event_only_while_judging_is_ticked(ready):
    r = ready
    judge = f"{_unique('tickjudge')}@test.edu"
    _user(r['db'], judge, 'Judge')
    r['ref'].update({'staff': [{'email': judge, 'name': 'Jo', 'role': 'Judge'}], 'judges': [judge]})
    client = _login(r['app'], judge, 'Judge')
    [reg] = r['db'].collection('registrations').where('event_id', '==', r['event_id']).stream()
    body = {'scores': {'Idea': 7}, 'remarks': ''}

    r['show'](['rounds'])
    assert r['ev'](r['event_id'])['title'] not in client.get('/judge/dashboard').get_data(as_text=True)
    refused = client.post(f'/judge/score_inline/{reg.id}', json=body)
    assert refused.status_code == 409 and 'switched judging off' in refused.get_json()['message']

    r['show'](['judging'])
    assert r['ev'](r['event_id'])['title'] in client.get('/judge/dashboard').get_data(as_text=True)
    assert client.post(f'/judge/score_inline/{reg.id}', json=body).status_code == 200


def test_nothing_ticked_leaves_registration_check_in_and_certificates(ready):
    r = ready
    event_id = r['show']([])
    panel = r['console'](event_id)
    for tool, url in CONSOLE.items():
        assert f'href="{url.format(id=event_id)}"' not in panel, tool
    for always in (f'/coordinator/registrations/{event_id}', f'/spoc/scan/{event_id}', f'/certificates/events/{event_id}',
                   f'/spoc/event/{event_id}/tools'):
        assert always in panel
    assert 'uses registration, check-in and certificates only' in panel


# ── Criterion 2: the form asks only what the ticked tools need ──────────────

def _asked(page, tool, block=''):
    """Whether the form asks the part tied to this tool (its box isn't hidden)."""
    tags = [t for t in re.findall(r'<div[^>]*data-tool-part="[^"]*"[^>]*>', page)
            if tool in re.search(r'data-tool-part="([^"]*)"', t).group(1).split() and (not block or f'id="{block}"' in t)]
    assert tags, tool
    return not any(' hidden' in t for t in tags)


def _rounds_asked(page):
    box = page[:page.index('name="total_rounds"')].rsplit('<div', 1)[1]
    assert 'data-tool-part="rounds"' in box
    return ' hidden' not in box.split('>', 1)[0]


@pytest.mark.parametrize('kind', ['custom', 'workshop', 'hackathon', 'sports_tournament', 'cultural_show'])
@pytest.mark.parametrize('tools,judging,prizes', [
    (['judging'], True, True), (['rounds'], False, True), (['fixtures'], False, True), (['running_order'], False, False), ([], False, False)])
def test_the_form_shows_judging_and_prizes_for_their_tools_on_any_kind(portal, kind, tools, judging, prizes):  # noqa: F811
    p = portal
    data = p['form'](kind, None, tools_set='1', features_set='1', tools=tools, title='')     # no title: it comes back
    page = p['client'].post('/spoc/create_event', data=data).get_data(as_text=True)
    assert _asked(page, 'judging', 'judging-block') is judging and _asked(page, 'fixtures', 'prizes-block') is prizes
    assert ('name="total_rounds"' in page) and _rounds_asked(page) is ('rounds' in tools)
    ticks = re.findall(r'<input class="form-check-input" type="checkbox" name="tools" value="(\w+)"[^>]*checked', page)
    assert ticks == tools


def test_what_the_form_sends_for_an_unticked_tool_is_not_used(portal):  # noqa: F811
    p = portal
    sent = p['form']('workshop', None, tools_set='1', features_set='1', tools=['rounds'], total_rounds='3',
                     prize_1='5000', criteria_name=['Idea'], criteria_max=['10'])
    from werkzeug.datastructures import MultiDict
    fields, errors, _ = parse_form(MultiDict([(k, x) for k, v in sent.items() for x in (v if isinstance(v, list) else [v])]))
    assert not errors and fields['tools'] == ['rounds'] and fields['total_rounds'] == 3
    assert fields['features'] == ['rounds'] and fields['competitive'] is True


def test_ticking_a_tool_in_a_browser_shows_its_questions_at_once(portal):  # noqa: F811
    """The same in Chromium: a tick shows the questions, the kind's own ticks
    come with the kind, and nothing overflows a phone screen."""
    from tests import headless
    p = portal
    cookie = p['client'].get_cookie('session')
    p_wright, browser = headless.chromium()
    try:
        with headless.live_server(p['app']) as server:
            context = browser.new_context(viewport={'width': 390, 'height': 844})
            context.add_cookies([{'name': 'session', 'value': cookie.value, 'url': server.url}])
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f"{server.url}/spoc/create_event", wait_until='load')
            asked = '''() => ['rounds', 'judging', 'fixtures'].map(k =>
                Array.from(document.querySelectorAll('[data-tool-part]'))
                    .filter(n => n.dataset.toolPart.split(' ').includes(k)).every(n => !n.hidden))'''
            ticks = '''() => Array.from(document.querySelectorAll('input[name=tools]:checked')).map(n => n.value)'''
            tick = '''([key, on]) => { const n = document.querySelector(`input[name=tools][value=${key}]`);
                if (n.checked !== on) n.click(); }'''
            page.evaluate("() => document.querySelector('input[name=event_type][value=workshop]').click()")
            assert page.evaluate(ticks) == [] and page.evaluate(asked) == [False, False, False]
            page.evaluate("() => document.querySelector('input[name=event_type][value=sports_tournament]').click()")
            assert 'fixtures' in page.evaluate(ticks)
            page.evaluate("() => document.querySelector('input[name=event_type][value=workshop]').click()")
            page.evaluate(tick, ['judging', True])
            assert page.evaluate(asked)[1] is True and page.evaluate(asked)[0] is False
            page.evaluate(tick, ['rounds', True])
            page.evaluate(tick, ['judging', False])
            assert page.evaluate(asked)[:2] == [True, False]
            page.evaluate("() => document.querySelector('input[name=event_type][value=hackathon]').click()")
            assert page.evaluate(ticks) == ['rounds']                    # the organiser's own ticks stay
            assert page.evaluate('() => document.documentElement.scrollWidth') <= 390
            assert not errors
    finally:
        browser.close()
        p_wright.stop()


# ── Criterion 3: tools added later work, and nothing saved is lost ──────────

def test_a_tool_added_after_publishing_works_and_unticking_keeps_what_was_saved(ready):
    r = ready
    event_id = r['show'](['judging'])
    page = f'/spoc/event/{event_id}/tools'
    before = r['ev'](event_id)
    assert r['client'].get(page).status_code == 200
    assert r['student'].get(f'/tournament/fixtures/{event_id}').status_code == 404

    resp = r['client'].post(page, data={'tools': ['judging', 'fixtures', 'running_order']})
    assert resp.status_code == 302
    after = r['ev'](event_id)
    assert after['tools'] == ['judging', 'fixtures', 'running_order'] and after['features'] == ['sports', 'cultural']
    assert after['status'] == before['status'] == 'registration_open'
    assert r['student'].get(f'/tournament/fixtures/{event_id}').status_code == 200
    assert 'CSE Smashers' in r['student'].get(f'/tournament/fixtures/{event_id}').get_data(as_text=True)
    assert 'Added: Fixtures and match scores, Stage running order.' in r['client'].get(page).get_data(as_text=True)

    # Everything unticked: every page is hidden, and every saved field is as it was
    assert r['client'].post(page, data={}).status_code == 302
    bare = r['ev'](event_id)
    assert bare['tools'] == []
    for field in ('judging_criteria', 'total_rounds', 'prizes', 'hackathon', 'tournament', 'stage', 'tech'):
        assert bare[field] == before[field], field
    assert r['student'].get(f'/tournament/fixtures/{event_id}').status_code == 404


def test_the_wizard_edit_keeps_an_unticked_tools_answers(ready):
    r = ready
    event_id = r['show'](['judging', 'rounds'])
    data = r['form']('custom', None, tools_set='1', features_set='1', tools=['running_order'])
    assert r['client'].post(f'/spoc/event/{event_id}/setup', data=data).status_code == 302
    ev = r['ev'](event_id)
    assert ev['tools'] == ['running_order'] and ev['total_rounds'] == 3
    assert ev['judging_criteria'] and ev['prizes'] == {'1st': '5000'}


def test_adding_a_placement_drive_asks_for_the_company(ready):
    r = ready
    event_id = r['show']([])
    page = f'/spoc/event/{event_id}/tools'
    r['ref'].update({'placement': {}})
    refused = r['client'].post(page, data={'tools': ['placement']})
    assert refused.status_code == 400 and 'company' in refused.get_data(as_text=True)
    assert r['ev'](event_id)['tools'] == []
    r['client'].post(page, data={'tools': ['placement'], 'placement_company': 'Acme'})
    ev = r['ev'](event_id)
    assert ev['tools'] == ['placement'] and ev['is_placement'] is True and ev['placement']['company'] == 'Acme'


def test_only_the_events_own_organiser_changes_its_tools(ready):
    r = ready
    event_id = r['show'](['rounds'])
    other = f"{_unique('otherspoc')}@test.edu"
    _user(r['db'], other, 'ClubSPOC')
    client = _login(r['app'], other, 'ClubSPOC')
    assert client.get(f'/spoc/event/{event_id}/tools').status_code == 403
    assert client.post(f'/spoc/event/{event_id}/tools', data={'tools': ALL}).status_code == 403
    assert r['student'].post(f'/spoc/event/{event_id}/tools', data={'tools': ALL}).status_code in (302, 403)
    assert r['ev'](event_id)['tools'] == ['rounds']


# ── Criterion 4: a list saved before shows the same tools ───────────────────

@pytest.mark.parametrize('old,shown,gone', [
    (['hackathon'], ['submissions'], ['rounds', 'fixtures', 'running_order', 'placement']),
    (['rounds', 'sports'], ['rounds', 'fixtures'], ['submissions', 'running_order', 'placement']),
    (['cultural'], ['running_order'], ['submissions', 'rounds', 'fixtures', 'placement']),
    (['placement'], ['placement'], ['submissions', 'rounds', 'fixtures', 'running_order']),
])
def test_a_list_saved_with_the_five_older_ticks_shows_the_same_tools(portal, old, shown, gone):  # noqa: F811
    p = portal
    extra = {'placement_company': 'Acme'} if 'placement' in old else {}
    event_id = p['event']('custom', old, **extra)
    p['db'].collection('events').document(event_id).update({'tools': None})       # as saved before this item
    ev = p['ev'](event_id)
    assert event_tools.chosen(ev) is None and ev['features'] == old
    panel = p['console'](event_id)
    for tool in shown:
        assert f'href="{CONSOLE[tool].format(id=event_id)}"' in panel, tool
    for tool in gone:
        assert f'href="{CONSOLE[tool].format(id=event_id)}"' not in panel, tool
    assert f'/spoc/judging/audit/{event_id}' in panel                               # judging had no tick: still there
    assert ticked(ev, 'judging') is None and not event_tools.unticked(ev, 'judging')
    assert ticked(ev, 'problems') is ('hackathon' in old)


def test_the_old_ticks_and_the_new_ones_say_the_same():
    for old, tools in event_tools.OLD_TICKS.items():
        assert event_tools.old_ticks(event_tools.from_old([old])) == [old]
        assert set(event_tools.from_old([old])) == set(tools)
    for kind in TYPES:
        assert set(event_tools.DEFAULT_TOOLS.get(kind, ())) <= set(ALL), kind
    assert services_tech.has_tool({'tools': ['test'], 'event_type': 'workshop'}, 'test')
