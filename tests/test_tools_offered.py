"""
tests/test_tools_offered.py — UPG-709: an event's card and console offer only
the tools its kind of event uses. The coordinator's card offered judges, rooms
for judges, rounds and judging criteria at a talk; a fest's console offered
scanning, rooms and scores; a show's offered rounds and "Audition prelims".
Both pages go by one list, services_event_tools.offered.
"""
import re

import pytest

import services_event_tools as event_tools
from services_event_types import TYPES
from services_workflow import WorkflowEngine
from tests.test_coordinator_refused_buttons import someone  # noqa: F401  (fixture: people who may do everything)
from tests.test_running_statuses import run  # noqa: F401  (fixture: a SPOC's event with one event coordinator)

# What on each page belongs to a tool ('people': to an event people register
# for; 'competing': to one that somebody can win)
CONSOLE = {
    'submissions': ['/spoc/hackathon/{e}'],   # with the problem statements: a kind with those collects work too
    'test': ['/tech/{e}/test/manage'], 'challenges': ['/tech/{e}/challenges/manage'],
    'quizmaster': ['/tech/{e}/stage'], 'scores_import': ['/tech/{e}/tools#import'],
    'judging': ['data-add-judges', '/spoc/toggle_openhall/{e}', '/spoc/judging/audit/{e}'],
    'rounds': ['/spoc/round_panel/{e}'], 'fixtures': ['/tournament/{e}', '/athletics/{e}', '/chess/{e}'],
    'running_order': ['/cultural/{e}'], 'placement': ['/placement/{e}'],
    'competing': ['/spoc/results/{e}'],
    'people': ['/spoc/scan/{e}', '/spoc/room_allocation/{e}', '/coordinator/registrations/{e}', '/ticket/badges/{e}.pdf',
               '/certificates/events/{e}', 'data-email-everyone', 'End the event and send certificates'],
}
CARD = {
    'judging': ['/ai/match_page/{e}', 'allocateModal{e}', '/coordinator/allocate_rooms/{e}', 'name="criteria"',
                'value="Judge"', 'staff / judges'],
    'rounds': ['eliminateModal{e}', '/coordinator/promote_round/{e}'],
    'fixtures': ['/tournament/{e}', '/athletics/{e}'], 'competing': ['publishModal{e}', '/coordinator/publish_results/{e}'],
    'people': ['/coordinator/registrations/{e}', '/ticket/badges/{e}.pdf', 'broadcastModal{e}'],
}
STAGES = {   # the stages of an event's life that belong to a tool
    'rounds': ['audition_prelims'], 'running_order': ['stage_performance'], 'submissions': ['submission_open'],
    'judging': ['judge_deliberation', 'judging_round_1', 'pitch_finals', 'evaluation'],
    'fixtures': ['roster_verification', 'bracket_fixtures_live', 'knockout_rounds', 'finals'],
}
ONE_IS_ENOUGH = ('fixtures',)   # heats, chess and a draw each have their own page


def _uses(kind):
    tools = set(event_tools.DEFAULT_TOOLS.get(kind, ()))
    return tools | ({'competing'} if event_tools.competing(tools) else set()) | ({'people'} if kind != 'fest' else set())


def _card(client, event_id):
    """The event's card and its windows on the coordinator's dashboard."""
    page = client.get('/coordinator/dashboard?q=Running').get_data(as_text=True)
    return page[page.index(f'data-event-card="{event_id}"'):page.index('</div><!-- /row -->')]


def _check(html, table, uses, event_id, kind):
    for tool, marks in table.items():
        there = [m for m in marks if re.search(re.escape(m.format(e=event_id)) + r'(?![\w/-])', html)]
        if tool not in uses:
            assert not there, f'{kind} does not use {tool}, but offers {there}'
        elif tool in ONE_IS_ENOUGH:
            assert there, f'{kind} uses {tool}, but does not offer it'
        else:
            assert there == marks, f'{kind} uses {tool}, but offers only {there}'


def _become(run, kind, **more):  # noqa: F811
    """The event as the wizard saves this kind."""
    spec = TYPES[kind]
    run['put']('registration_open', event_type=kind, category=spec['category'], is_fest=spec['fest'],
               **dict(event_tools.updates(event_tools.default_tools(spec)), **more))


@pytest.mark.parametrize('kind', TYPES)
def test_the_console_and_the_card_offer_only_the_tools_of_the_kind(run, kind):  # noqa: F811
    _become(run, kind)
    _check(run['panel'](), CONSOLE, _uses(kind), run['id'], kind)
    _check(_card(run['client'], run['id']), CARD, _uses(kind), run['id'], kind)


def test_a_fest_leads_to_its_events_at_every_stage(run):  # noqa: F811
    e = run['id']
    for status in ('registration_open', 'registration_closed', 'in_progress', 'completed'):
        _become(run, 'fest')
        run['put'](status)
        panel = run['panel']()
        assert f'href="/spoc/event/{e}/review"' in panel and 'Events in this fest' in panel, status
        assert f'/spoc/scan/{e}' not in panel and f'/spoc/results/{e}' not in panel, status
        assert sorted(re.findall(r'data-tab="([a-z]+)"', panel)) == sorted(re.findall(r'data-tab-pane="([a-z]+)"', panel))
    # one that does have a tool of its own keeps it in reach
    run['put']('registration_open', **event_tools.updates(['fixtures']))
    panel = run['panel']()
    assert f'/tournament/{e}' in panel and 'data-tab="certs"' in panel and f'/certificates/events/{e}' not in panel
    assert f'href="/event/{e}"' in _card(run['client'], e)


@pytest.mark.parametrize('kind,gone', (('cultural_show', ['/spoc/round_panel/{e}', '/spoc/judging/audit/{e}']),
                                       ('sports_tournament', ['/spoc/round_panel/{e}', '/spoc/judging/audit/{e}']),
                                       ('guest_lecture', ['/spoc/results/{e}', '/spoc/judging/audit/{e}'])))
def test_an_event_made_before_the_ticks_goes_by_its_kind(run, kind, gone):  # noqa: F811
    run['put']('registration_open', event_type=kind, category=TYPES[kind]['category'], tools=None, features=None)
    panel = run['panel']()
    assert [g for g in gone if g.format(e=run['id']) in panel] == []
    # what it holds already stays in reach
    run['put']('registration_open', staff=[{'role': 'Judge', 'name': 'Jo', 'email': 'jo@test.edu'}])
    assert f"/spoc/judging/audit/{run['id']}" in run['panel']() and f"/spoc/results/{run['id']}" in run['panel']()


# ── The stages ───────────────────────────────────────────────────────────────

def _road(kind, tools=None):
    """Every stage an event of this kind can be moved to, from "registration open" on."""
    from services_event_types import apply_preset
    spec = TYPES[kind]
    event = event_tools.updates(event_tools.default_tools(spec) if tools is None else tools)
    event.update(event_type=kind, is_fest=spec['fest'])
    apply_preset(event, spec)
    seen, waiting = set(), ['registration_open']
    while waiting:
        now = waiting.pop()
        for state in WorkflowEngine.get_allowed_transitions(event, now):
            if state not in seen | {'cancelled', 'archived'}:
                seen.add(state)
                waiting.append(state)
    return seen


@pytest.mark.parametrize('kind', TYPES)
def test_no_kind_is_offered_a_stage_of_a_tool_it_lacks_and_each_can_finish(kind):
    road = _road(kind)
    lacks = [tool for tool in STAGES if tool not in event_tools.DEFAULT_TOOLS.get(kind, ())]
    assert [stage for tool in lacks for stage in STAGES[tool] if stage in road] == []
    assert 'completed' in road


def test_a_show_has_no_audition_and_a_competition_has(run):  # noqa: F811
    assert 'audition_prelims' not in _road('cultural_show') and 'judge_deliberation' not in _road('cultural_show')
    assert {'audition_prelims', 'stage_performance', 'judge_deliberation'} <= _road('cultural_competition')
    assert 'audition_prelims' in _road('cultural_show', ['rounds', 'running_order'])      # its SPOC added rounds
    assert 'evaluation' not in _road('nss_ncc') and 'evaluation' in _road('debate')
    # an event of no known kind keeps every stage; one already in such a stage can leave it
    assert 'evaluation' in WorkflowEngine.get_allowed_transitions({'status': 'in_progress'})
    show = dict(event_tools.updates(['running_order']), event_type='cultural_show', status='audition_prelims',
                workflow_config={'stages': ['draft', 'registration_open', 'audition_prelims', 'stage_performance', 'completed']})
    assert WorkflowEngine.get_allowed_transitions(show)[0] == 'stage_performance'
    from services_event_types import apply_preset
    _become(run, 'cultural_show')
    saved = {}
    apply_preset(saved, TYPES['cultural_show'])
    run['put']('registration_open', workflow_config=saved['workflow_config'])
    panel = run['panel']()
    assert 'Audition prelims' not in panel and 'Start the auditions' not in panel
    assert 'Start the performances' in panel               # in plain words since BLK-21
