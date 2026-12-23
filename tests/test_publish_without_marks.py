"""
tests/test_publish_without_marks.py — UPG-710: results went out with nobody
marked, and an event without judges was told its ranking came from the judges'
marks. With no mark at all, publishing now asks for a tick first, and the
pages of an event that nobody judges say nothing of judges.
"""
import re

import pytest

from tests import headless
from tests.test_coordinator_refused_buttons import someone  # noqa: F401  (fixture: each kind of person who may publish)
from tests.test_marks_and_totals import _text
from tests.test_running_statuses import run  # noqa: F401  (fixture: a SPOC's event with one event coordinator)

TICK = 'name="no_marks"'


@pytest.fixture
def event(run):  # noqa: F811
    """The SPOC's running event with two entries, and what a tool or a judge writes as a mark."""
    db, event_id = run['db'], run['id']
    run['put']('in_progress')
    ids = [db.collection('registrations').add({
        'event_id': event_id, 'lead_email': f'{name.lower()}-{event_id[:8]}@test.edu', 'lead_name': name,
        'status': 'Confirmed', 'attendance': 'Present'})[1].id for name in ('Asha', 'Bina')]

    def mark(i, value, by='j@test.edu'):
        db.collection('registrations').document(ids[i]).update({'scores': {by: {'raw_total': value, 'total': value}}})
    yield {**run, 'mark': mark, 'now': lambda: db.collection('events').document(event_id).get().to_dict()}
    for reg in ids:
        db.collection('registrations').document(reg).delete()


# ── The tick ─────────────────────────────────────────────────────────────────

PLACES = {'the results page': ('/spoc/results/{e}', '/spoc/publish_results/{e}'),
          "the coordinator's card": ('/coordinator/dashboard?q=Running', '/coordinator/publish_results/{e}')}


def _form(client, page, action):
    """The publish form on a page: its HTML."""
    html = client.get(page).get_data(as_text=True)
    return re.search(rf'<form[^>]*action="{re.escape(action)}".*?</form>', html, re.S).group(0)


@pytest.mark.parametrize('where', PLACES)
def test_publishing_with_nothing_marked_needs_the_tick(event, where):
    page, action = (p.format(e=event['id']) for p in PLACES[where])
    form = _form(event['client'], page, action)
    assert TICK in form and 'required' in form and 'disabled' not in form
    told = _text(event['client'].post(action, follow_redirects=True))
    assert 'Nobody has a mark yet' in told
    assert not event['now']().get('results_published') and event['now']()['status'] == 'in_progress'
    event['client'].post(action, data={'no_marks': 'yes'})
    assert event['now']()['results_published'] is True and event['now']()['status'] == 'completed'


@pytest.mark.parametrize('where', PLACES)
def test_with_one_mark_nothing_is_asked(event, where):
    page, action = (p.format(e=event['id']) for p in PLACES[where])
    event['mark'](0, 80)
    assert TICK not in _form(event['client'], page, action)
    event['client'].post(action)
    assert event['now']()['results_published'] is True


@pytest.mark.parametrize('who', ('an admin', 'a coordinator given the organiser role'))
def test_whoever_is_refused_lands_where_the_tick_is(event, someone, who):  # noqa: F811
    resp = someone(who).post(f"/coordinator/publish_results/{event['id']}", follow_redirects=True)
    assert resp.status_code == 200 and TICK in resp.get_data(as_text=True)


# ── An event that nobody judges ──────────────────────────────────────────────

# a kind, its ticks (None: made before the ticks), and what wrote the marks
UNJUDGED = {'a coding contest': ('coding_contest', ['test', 'challenges', 'rounds'], 'online-test'),
            'a quiz': ('quiz', ['quizmaster', 'rounds'], 'stage-scoring'),
            'a show': ('cultural_show', ['running_order'], 'x'),
            'a talk': ('guest_lecture', [], 'x'),
            'a workshop from before the ticks': ('workshop', None, 'x')}


def _of_kind(event, kind, marked):
    event_type, tools, by = UNJUDGED[kind]
    event['put']('in_progress', event_type=event_type, total_rounds=2, active_round=1, leaderboard_public=True,
                 judging_criteria=[], **({} if tools is None else {'tools': tools}))
    if marked:
        event['mark'](0, 80, by)
        event['mark'](1, 60, by)


@pytest.mark.parametrize('marked', (True, False), ids=('marked', 'nothing marked'))
@pytest.mark.parametrize('kind', UNJUDGED)
def test_an_event_without_judging_is_never_told_about_judges(event, kind, marked):
    _of_kind(event, kind, marked)
    for path in ('/spoc/results/{e}', '/spoc/round_panel/{e}', '/spoc/ai_report/{e}', '/participant/leaderboard/{e}',
                 '/cultural/{e}'):
        resp = event['client'].get(path.format(e=event['id']), headers={'Accept': 'text/html'})
        assert resp.status_code == 200, path
        content = _text(resp)
        assert not re.search(r'judg', content, re.I), (path, re.findall(r'.{40}judg.{40}', content, re.I))
    refused = event['client'].post(f"/spoc/advance_round/{event['id']}", data={'mode': 'top_n', 'top_n': '1'},
                                   follow_redirects=True)
    assert 'judge' not in _text(refused).lower()


def test_a_judged_event_still_names_its_judges(event):
    event['put']('in_progress', event_type='debate', tools=['judging', 'rounds'], total_rounds=2, active_round=1)
    event['mark'](0, 80)
    results, rounds = (_text(event['client'].get(f"/spoc/{page}/{event['id']}")) for page in ('results', 'round_panel'))
    assert '1 judge' in results and "average of its judges' scores" in results
    assert 'judges can score participants' in rounds and '1 judge' in rounds


@pytest.mark.parametrize('tools,named', ((['quizmaster'], False), (['judging'], True)))
def test_the_big_screen_counts_judges_only_when_there_are_any(event, tools, named):
    event['put']('in_progress', event_type='quiz', tools=tools, leaderboard_public=True)
    event['mark'](0, 80)
    play, browser = headless.chromium()
    try:
        with headless.live_server(event['app']) as server:
            page = browser.new_page(viewport={'width': 1280, 'height': 720})
            page.goto(f"{server.url}/live/{event['id']}", wait_until='domcontentloaded')
            card = page.locator('.podium-card', has_text='Asha').first
            card.wait_for(timeout=8000)
            assert ('judge' in card.inner_text().lower()) is named
    finally:
        browser.close()
        play.stop()
