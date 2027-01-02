"""
tests/test_event_steps.py — UPG-585: "What to do now" and the student's line
come from the tools the event uses.

On the event's day a tournament's SPOC is sent to the matches, a hackathon's to
the submissions, a cultural competition's to the running order and a talk's to
the scanner. Before the day the card asks for what is still to be set up. The
student's line has a step for each tool the event has, and none for the rest.
"""
import datetime
import re

import pytest

import services_event_steps as steps
import services_event_tools as event_tools
from services_event_types import TYPES
from tests.test_event_tick_tools import _everything
from tests.test_event_tools import _dashboard, portal  # noqa: F401  (fixture)
from tests.test_integration_flow import _login, _unique, _user

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NOW = datetime.datetime.now(IST)
STAGES = ('draft', 'open', 'closed', 'day', 'after')


def _iso(**ago):
    return (NOW + datetime.timedelta(**ago)).astimezone(datetime.timezone.utc).isoformat()


def _date(n=0):
    return (NOW.date() + datetime.timedelta(days=n)).isoformat()


def _event(kind, tools=None, **fields):
    """An event of a kind with its own first ticks, or these."""
    ev = {'id': 'e1', 'event_type': kind, 'category': TYPES[kind]['category'], 'date': _date(), 'end_date': _date(),
          'time': '10:00', 'reg_deadline': _date(-1), 'status': 'in_progress'}
    ev.update(event_tools.updates(event_tools.default_tools(TYPES[kind]) if tools is None else tools))
    return dict(ev, **fields)


def _hrefs(event, stage='day'):
    return [href for _, href, _ in steps.next_steps('e1', event, stage)]


def _labels(event, stage='day'):
    return [label for label, _, _ in steps.next_steps('e1', event, stage)]


# ── Criterion 1: the first step on the day ─────────────────────────────────

@pytest.mark.parametrize('kind, first', [
    ('sports_tournament', '/tournament/e1'), ('esports', '/tournament/e1'), ('athletics', '/athletics/e1'),
    ('hackathon', '/spoc/hackathon/e1'), ('ideathon', '/spoc/hackathon/e1'), ('project_expo', '/spoc/hackathon/e1'),
    ('cultural_competition', '/cultural/e1'), ('cultural_show', '/cultural/e1'),
    ('placement_drive', '/placement/e1'), ('ctf', '/tech/e1/challenges/manage'), ('quiz', '/tech/e1/test/manage'),
    ('guest_lecture', '/spoc/scan/e1'), ('workshop', '/spoc/scan/e1'), ('seminar', '/spoc/scan/e1')])
def test_the_first_step_on_the_day_is_the_events_main_work(kind, first):
    event = _event(kind)
    ready = dict(event, **_everything())                           # and once everything is set up
    for ev in (event, ready):
        assert _hrefs(ev)[0].split('#')[0] == first
        assert '/spoc/scan/e1' in _hrefs(ev)[:2]                    # people are checked in at every event


@pytest.mark.parametrize('kind, first', [('sports_tournament', '/tournament/e1'), ('hackathon', '/spoc/hackathon/e1'),
                                         ('guest_lecture', '/spoc/scan/e1')])
def test_an_event_made_before_the_ticks_gets_the_same_first_step(kind, first):
    event = {k: v for k, v in _event(kind).items() if k not in ('tools', 'features')}
    assert _hrefs(event)[0].split('#')[0] == first


def test_a_tool_an_older_event_never_used_is_not_named():
    """An older workshop's console offers an online test; that isn't a plan to hold one."""
    old = {k: v for k, v in _event('workshop').items() if k not in ('tools', 'features')}
    assert 'test' in event_tools.event_tools(old) and steps.used(old) == []
    assert 'test' in steps.used(dict(old, tech=_everything()['tech']))
    assert steps.used({'title': 'No kind, no ticks', 'date': _date()}) == []
    assert 'rounds' in steps.used(dict(old, features=['rounds']))


def test_chess_goes_to_its_own_page_and_the_steps_ask_for_what_is_missing():
    chess = _event('sports_tournament', details={'sport': 'Chess'})
    assert steps.next_steps('e1', chess, 'day')[0][:2] == ('Make the fixtures', '/chess/e1')
    chess['chess'] = {'players': [{'id': 'p1'}]}
    assert steps.next_steps('e1', chess, 'day')[0][:2] == ('Enter the results', '/chess/e1')

    match = _event('sports_tournament')
    assert _labels(match, 'open') == ['Registrations', 'Waitlist', 'Share the link']     # nobody to draw yet
    assert _labels(match, 'closed')[0] == 'Make the fixtures'
    match['tournament'] = _everything()['tournament']
    assert 'Make the fixtures' not in _labels(match, 'closed') and _labels(match)[0] == 'Score the matches'

    hack = _event('hackathon')
    for stage in ('draft', 'open', 'closed'):
        assert {'Add the problem statements', 'Set up submissions'} <= set(_labels(hack, stage)), stage
    assert 'Add the judges' in _labels(hack, 'open') and 'Add the judges' not in _labels(hack, 'draft')
    hack.update(_everything(), judges=['j@test.edu'])
    assert 'Add the problem statements' not in _labels(hack, 'open') and 'Add the judges' not in _labels(hack, 'open')

    stage = _event('cultural_competition')
    assert _labels(stage, 'closed')[0] == 'Make the running order' and _labels(stage)[0] == 'Make the running order'
    assert _labels(dict(stage, stage=_everything()['stage']))[0] == 'Running order'


def test_a_talk_is_never_asked_for_results_and_a_contest_is():
    assert _hrefs(_event('guest_lecture'), 'after')[0] == '/certificates/events/e1'
    assert '/spoc/results/e1' not in _hrefs(_event('guest_lecture'), 'after')
    assert _hrefs(_event('hackathon'), 'after')[0] == '/spoc/results/e1'
    assert _hrefs(_event('placement_drive'), 'after')[0] == '/placement/e1'


def test_every_kind_has_steps_at_every_stage_and_no_step_for_a_tool_it_lacks():
    pages = {'fixtures': ('/tournament/', '/athletics/', '/chess/'), 'running_order': ('/cultural/',),
             'placement': ('/placement/',), 'rounds': ('/spoc/round_panel/',), 'judging': ('/spoc/judging/', '#add-judges')}
    for kind in TYPES:
        event = _event(kind)
        for stage in STAGES:
            hrefs = _hrefs(event, stage)
            assert hrefs and len(hrefs) == len(set(hrefs)) <= 10, (kind, stage, hrefs)
            for tool, starts in pages.items():
                if tool not in event['tools']:
                    assert not [h for h in hrefs if h.startswith(starts)], (kind, stage, tool)
        assert steps.next_steps('e1', event, 'cancelled') == []


def test_the_console_shows_the_steps_and_every_one_opens(portal):  # noqa: F811
    p = portal
    for kind, words in (('sports_tournament', 'Make the fixtures'), ('hackathon', 'Set up submissions'),
                        ('cultural_competition', 'Make the running order'), ('seminar', 'Scan tickets')):
        event_id = p['event'](kind, None, tools_set='1', tools=event_tools.default_tools(TYPES[kind]))
        p['db'].collection('events').document(event_id).update(
            {'date': _date(), 'end_date': _date(), 'reg_deadline': _date(-1), 'status': 'in_progress'})
        panel = p['console'](event_id)
        card = panel[panel.index('data-next-steps'):]
        card = card[:card.index('</section>')]
        first = re.search(r'data-next-step.*?<span class="fw-semibold">([^<]+)', card, re.S).group(1)
        assert 'data-stage="day"' in card and first == words, kind
        for href in re.findall(r'<a href="([^"#]+)[^"]*" class="next-step"', card):
            assert p['client'].get(href).status_code == 200, (kind, href)
        if 'judging' in event_tools.default_tools(TYPES[kind]):      # opens the window that is already on the page
            assert re.search(r'<button type="button" class="next-step"[^>]*data-h-a6="' + event_id, card), kind
        p['db'].collection('events').document(event_id).delete()     # on today: other tests count what is on


# ── UPG-846: judges who see nobody ──────────────────────────────────────────

GIVE = 'Give the judges their entries'
JUDGE = {'staff': [{'name': 'Arun', 'email': 'arun@test.edu', 'role': 'Judge'}]}


def _first(regs, stage='day', **fields):
    return steps.next_steps('e1', _event('cultural_competition', **dict(JUDGE, **fields)), stage, regs)[0]


def test_the_organiser_is_told_while_the_judges_have_nobody_to_mark():
    came, registered = {'status': 'Confirmed', 'attendance': 'Present'}, {'status': 'Confirmed'}
    label, href, why = _first([came, registered])
    assert (label, href) == (GIVE, '#event-e1/certs') and 'see nobody' in why
    assert _first([registered])[0] == GIVE                               # it can be done before the first one comes
    event = _event('cultural_competition', **JUDGE)
    rest = steps.next_steps('e1', event, 'day')
    assert steps.next_steps('e1', event, 'day', [came])[1:] == rest      # the other steps stay as they are


@pytest.mark.parametrize('regs, fields', [
    ([{'assigned_judge_email': 'arun@test.edu'}, {}], {}),               # shared out
    ([{'scores': {'arun@test.edu': {'total': 60}}}, {}], {}),            # a mark is in
    ([{}], {'open_hall_mode': True}),                                    # every judge scores every entry
    ([{}], {'results_published': True}),
    ([{}], {'staff': []}),                                               # no judges: the step is to add them
    ([], {}), ([{'status': 'Cancelled'}, {'is_eliminated': True}], {}),  # nobody to give
], ids=['shared out', 'marked', 'the switch', 'published', 'no judges', 'no entries', 'none taking part'])
def test_the_step_goes_once_the_judges_have_somebody(regs, fields):
    regs = [dict({'status': 'Confirmed'}, **r) for r in regs]
    assert GIVE not in [s[0] for s in steps.next_steps('e1', _event('cultural_competition', **dict(JUDGE, **fields)), 'day', regs)]


def test_the_step_comes_back_in_the_next_round_and_only_on_the_day():
    """Starting a round takes the entries away from their judges (services_rounds)."""
    second = {'active_round': 2, 'total_rounds': 2}
    out = {'status': 'Confirmed', 'is_eliminated': True, 'assigned_judge_email': 'arun@test.edu'}
    assert _first([{'status': 'Confirmed', 'current_round': 2}, out], **second)[0] == GIVE
    for stage in ('draft', 'open', 'closed', 'after'):
        assert _first([{'status': 'Confirmed'}], stage)[0] != GIVE, stage
    assert _first([{'status': 'Confirmed', 'current_round': 'Prelims'}])[0] == GIVE   # an old record breaks nothing


def test_a_talk_or_a_round_every_judge_sees_never_asks_for_it(monkeypatch):
    import routes_judge
    regs = [{'status': 'Confirmed'}]
    assert GIVE not in [s[0] for s in steps.next_steps('e1', _event('guest_lecture', **JUDGE), 'day', regs)]
    monkeypatch.setattr(routes_judge, 'finale_round', lambda event: True)
    assert _first(regs)[0] != GIVE
    monkeypatch.setattr(routes_judge, 'finale_round', lambda event: False)
    monkeypatch.setattr(routes_judge, 'submission_round', lambda event: {'open': False})
    assert _first(regs)[0] != GIVE


# ── Criterion 2: the student's line ────────────────────────────────────────

def _keys(event, **more):
    return [s['key'] for s in steps.student_line(event, {'payment_status': 'Free'}, now=NOW, **more)]


@pytest.mark.parametrize('kind, keys', [
    ('seminar', ['registration', 'day', 'certificate']),
    ('workshop', ['registration', 'day', 'certificate']),
    ('sports_tournament', ['registration', 'day', 'results', 'certificate']),
    ('cultural_show', ['registration', 'day', 'certificate']),
    ('cultural_competition', ['registration', 'day', 'results', 'certificate']),
    ('quiz', ['registration', 'test', 'day', 'results', 'certificate']),
    ('project_expo', ['registration', 'submission', 'day', 'judging', 'results', 'certificate']),
    ('paper_presentation', ['registration', 'submission', 'shortlist', 'finale', 'results', 'certificate']),
    ('hackathon', ['registration', 'problems', 'submission', 'shortlist', 'finale', 'results', 'certificate'])])
def test_the_line_names_only_the_steps_the_event_has(kind, keys):
    assert _keys(_event(kind)) == keys


def test_the_event_day_is_called_what_it_is():
    def day(kind, **fields):
        return next(s for s in steps.student_line(_event(kind, **fields), {}, now=NOW) if s['key'] == 'day')
    assert day('sports_tournament')['label'] == 'Matches' and day('cultural_show')['label'] == 'On stage'
    assert day('placement_drive')['label'] == 'Selection rounds' and day('seminar')['label'] == 'Event day'
    assert day('seminar')['state'] == 'current'
    soon = day('sports_tournament', date=_date(3), end_date=_date(4), status='registration_open')
    assert soon['state'] == 'upcoming' and 'will be shown' in soon['note'] and ' to ' in soon['when']
    assert day('seminar', date=_date(-3), end_date=_date(-3), status='completed')['state'] == 'done'


def test_the_line_follows_the_payment_the_test_the_results_and_the_certificate():
    quiz = _event('quiz', date=_date(5), end_date=_date(5), status='registration_open', reg_deadline=_date(3))
    waiting = steps.student_line(quiz, {'payment_status': 'Pending'}, now=NOW)
    assert waiting[0]['state'] == 'current' and 'payment' in waiting[0]['note']

    def test_state(**settings):
        event = dict(quiz, tech={'test': {'settings': settings, 'questions': [{'id': 'q'}]}})
        return next(s for s in steps.student_line(event, {}, now=NOW) if s['key'] == 'test')['state']
    assert test_state(published=False, opens_at=_iso(hours=-1)) == 'upcoming'
    assert test_state(published=True, opens_at=_iso(hours=1), closes_at=_iso(hours=2)) == 'upcoming'
    assert test_state(published=True, opens_at=_iso(hours=-1), closes_at=_iso(hours=2)) == 'current'
    assert test_state(published=True, opens_at=_iso(hours=-3), closes_at=_iso(hours=-2)) == 'done'

    over = steps.student_line(dict(quiz, results_published=True, status='completed'), {}, now=NOW, certificate=True)
    assert {s['key']: s['state'] for s in over}['results'] == 'done' and over[-1]['state'] == 'done'


def test_a_dashboard_that_did_not_look_up_the_submission_says_nothing_about_it():
    hack = _event('hackathon', hackathon={'submission_form': {'fields': [{'id': 'f1', 'kind': 'text', 'label': 'Idea'}],
                                                   'opens_at': _iso(hours=-3), 'closes_at': _iso(hours=-1)}})
    note = {s['key']: s['note'] for s in steps.student_line(hack, {}, now=NOW)}['submission']
    assert note == ''
    note = {s['key']: s['note'] for s in steps.student_line(hack, {}, None, now=NOW)}['submission']
    assert 'Not submitted.' in note


def test_now_and_next():
    line = [steps._step(k, k, s) for k, s in (('a', 'done'), ('b', 'current'), ('c', 'current'), ('d', 'upcoming'))]
    here, following = steps.here_and_next(line)
    assert here['key'] == 'c' and following['key'] == 'd'
    assert steps.here_and_next([steps._step('a', 'a', 'done')]) == (None, None)


def test_the_student_sees_the_line_on_the_dashboard_and_the_same_one_on_the_team_page(portal):  # noqa: F811
    p = portal
    talk = p['event']('seminar', None, tools_set='1', tools=[])
    page = _dashboard(p['student'](talk))
    line = page[page.index('data-event-stage-line'):]
    line = line[:line.index('</details>')]
    names = re.findall(r'class="ev-stage__name">([^<]+)<', line)
    assert names == ['Registration', 'Event day', 'Certificate'] and line.count('ev-line__seg ') == 3
    assert 'Next: <strong>Event day</strong>' in line
    for word in ('Problem', 'Submission', 'Finale', 'Results'):
        assert word not in line, word

    hack = p['event']('hackathon', None, tools_set='1', tools=['submissions', 'judging', 'test'])
    page = p['student'](hack).get(f'/hackathon/{hack}').get_data(as_text=True)
    assert re.findall(r'data-stage="(\w+)"', page) == \
        ['registration', 'test', 'submission', 'day', 'judging', 'results', 'certificate']


def test_the_line_opens_on_a_phone_and_fits(portal):  # noqa: F811
    from tests import headless
    p = portal
    event_id = p['event']('quiz', None, tools_set='1', tools=['test', 'rounds'])
    lead = f"{_unique('linelead')}@test.edu"
    _user(p['db'], lead, 'Student', name='Asha Lead')
    p['db'].collection('registrations').document(_unique('REG')).set({
        'event_id': event_id, 'lead_email': lead, 'lead_name': 'Asha Lead', 'team_name': 'Alpha', 'members': [],
        'status': 'Confirmed', 'payment_status': 'Free', 'attendance': 'Pending', 'current_round': 1})
    cookie = _login(p['app'], lead, 'Student').get_cookie('session')
    play, browser = headless.chromium()
    try:
        with headless.live_server(p['app']) as server:
            ctx = browser.new_context(viewport={'width': 375, 'height': 812})
            ctx.add_cookies([{'name': 'session', 'value': cookie.value, 'url': server.url}])
            page = ctx.new_page()
            page.goto(server.url + '/participant/dashboard', wait_until='load')
            line = page.locator('[data-event-stage-line]').first
            assert not line.locator('.ev-stages').is_visible()
            summary = line.locator('summary')
            assert summary.bounding_box()['height'] >= 44
            summary.click()
            assert line.locator('.ev-stages').is_visible()
            assert page.evaluate('document.documentElement.scrollWidth') <= 375
    finally:
        browser.close()
        play.stop()
