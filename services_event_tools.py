"""
services_event_tools.py — one tick for each tool an event can use (UPG-583).

An event is registration, check-in, messages and certificates; everything else
is a tool the SPOC ticks: problem statements, submissions, an online test, a
challenge board, stage scoring, marks from another site, judges, rounds,
fixtures, a stage running order, a placement drive. Any kind of event can use
any of them. The kind only decides what is ticked to begin with
(DEFAULT_TOOLS).

The ticks are saved on the event as `tools`. The five older ticks (`features`,
UPG-531) are written next to them, so a reader of the old list still agrees.
An event with no `tools` list keeps the tools it had: its `features` list if it
has one, or else what its kind showed.

    event_tools(event)   the tools an event uses, in order
    uses(event, key)     whether it uses one
    offered(event)       the tools its card and console offer (UPG-709)
    chosen(event)        the saved list, or None for an event made before
    updates(keys)        what to save on the event for these ticks
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

# key, name on the tick, what it does, icon
TOOLS = (
    ('problems', 'Problem statements', 'Publish the problems; each team picks one', 'fa-lightbulb'),
    ('submissions', 'Submissions', 'Teams send files or links before a deadline', 'fa-upload'),
    ('test', 'Online test', 'Timed questions, marked by the portal', 'fa-list-check'),
    ('challenges', 'Challenge board', 'Puzzles or flags, with a live scoreboard', 'fa-flag-checkered'),
    ('quizmaster', 'Stage scoring', 'Points per team, on a big screen in the hall', 'fa-bullhorn'),
    ('scores_import', 'Marks from another site', 'Bring in marks from HackerRank or a spreadsheet', 'fa-file-import'),
    ('judging', 'Judges and marks', 'Judges score each entry on your criteria', 'fa-gavel'),
    ('rounds', 'Rounds', 'Prelims to final, and who goes through', 'fa-layer-group'),
    ('fixtures', 'Fixtures and match scores', 'Brackets, leagues and live scores', 'fa-medal'),
    ('running_order', 'Stage running order', 'Who performs when, with a timer', 'fa-masks-theater'),
    ('placement', 'Placement drive', 'A company, who can apply, its rounds and offers', 'fa-briefcase'),
)
TOOL_KEYS = tuple(t[0] for t in TOOLS)
NAMES = {t[0]: t[1] for t in TOOLS}

# The five older ticks, and what each one covers now
OLD_TICKS = {
    'hackathon': ('problems', 'submissions'),
    'rounds': ('rounds',),
    'sports': ('fixtures',),
    'cultural': ('running_order',),
    'placement': ('placement',),
}
_OLD_OF = {tool: old for old, tools in OLD_TICKS.items() for tool in tools}

# The tools that decide winners: the form asks for prizes when one is ticked
COMPETING = ('test', 'challenges', 'quizmaster', 'scores_import', 'judging', 'rounds', 'fixtures')

# What each kind starts with. A kind not listed starts with nothing ticked:
# a talk needs registration, check-in and certificates, and a custom event
# gets what its SPOC ticks.
DEFAULT_TOOLS: Dict[str, Tuple[str, ...]] = {
    'hackathon': ('problems', 'submissions', 'judging', 'rounds'),
    'coding_contest': ('test', 'challenges', 'scores_import', 'rounds'),
    'quiz': ('test', 'quizmaster', 'rounds'),
    'paper_presentation': ('submissions', 'judging', 'rounds'),
    'project_expo': ('submissions', 'judging'),
    'debate': ('judging', 'rounds'),
    'case_competition': ('problems', 'submissions', 'judging', 'rounds'),
    'robotics': ('quizmaster', 'judging', 'rounds'),
    'ctf': ('challenges',),
    'ideathon': ('problems', 'submissions', 'judging', 'rounds'),
    'design_challenge': ('submissions', 'judging'),
    'cultural_competition': ('judging', 'rounds', 'running_order'),
    'cultural_show': ('running_order',),
    'fun_event': ('quizmaster',),
    'sports_tournament': ('fixtures',),
    'athletics': ('fixtures',),
    'esports': ('fixtures',),
    'run_ride': ('fixtures',),
    'placement_drive': ('placement',),
}


def clean(keys: Optional[Iterable[str]]) -> List[str]:
    """Known tools only, each once, in the order the form shows them."""
    given = {str(k) for k in (keys or ())}
    return [k for k in TOOL_KEYS if k in given]


def chosen(event: Optional[dict]) -> Optional[List[str]]:
    """The saved ticks. None for an event made before them."""
    saved = (event or {}).get('tools')
    return clean(saved) if isinstance(saved, list) else None


def event_tools(event: Optional[dict]) -> List[str]:
    """The tools this event uses. Without saved ticks, the ones its console
    showed before: by its five older ticks or its kind. Judging had no tick,
    so every such event has it."""
    saved = chosen(event)
    if saved is not None:
        return saved
    import services_tech
    from services_spoc_panel import kinds
    shown = kinds(event or {})
    on = {'judging'} | {t for old, tools in OLD_TICKS.items() if shown.get(old) for t in tools}
    on |= {t for t in services_tech.tools(event or {}) if t != 'submissions'}
    return clean(on)


def uses(event: Optional[dict], key: str) -> bool:
    return key in event_tools(event)


def unticked(event: Optional[dict], key: str) -> bool:
    """The SPOC left this tool out. False for an event with no saved ticks that
    cover it: its page then works as it always did."""
    from services_event_types import ticked
    return ticked(event or {}, key) is False


def competing(keys: Iterable[str]) -> bool:
    return any(k in COMPETING for k in keys)


def has_prizes(event: Optional[dict]) -> bool:
    """Whether the public page shows prizes: not when the tools that decide
    winners were all unticked (what was typed stays saved)."""
    saved = chosen(event)
    return saved is None or competing(saved)


def default_tools(spec: Dict[str, Any]) -> List[str]:
    """What the wizard ticks for a kind of event."""
    return clean(DEFAULT_TOOLS.get(str((spec or {}).get('key') or ''), ()))


def old_ticks(keys: Iterable[str]) -> List[str]:
    """The five older ticks these tools amount to."""
    on = {_OLD_OF[k] for k in keys if k in _OLD_OF}
    return [old for old in OLD_TICKS if old in on]


def from_old(features: Iterable[str]) -> List[str]:
    return clean(t for f in (features or ()) for t in OLD_TICKS.get(f, ()))


def updates(keys: Iterable[str]) -> Dict[str, Any]:
    """What to save on an event for these ticks. `features` and `is_placement`
    always say the same as `tools`."""
    tools = clean(keys)
    return {'tools': tools, 'features': old_ticks(tools), 'is_placement': 'placement' in tools,
            'competitive': competing(tools)}


def drop_unasked(fields: Dict[str, Any]) -> Dict[str, Any]:
    """For an edit: leave out the answers of the tools that aren't ticked, so
    what the event already holds for them stays saved and comes back when the
    tool is ticked again."""
    tools = fields.get('tools')
    if not isinstance(tools, list):
        return fields
    unasked = set()
    if 'judging' not in tools:
        unasked.add('judging_criteria')
    if 'rounds' not in tools:
        unasked.add('total_rounds')
    if not competing(tools):
        unasked |= {'prizes', 'prize_pool'}
    return {k: v for k, v in fields.items() if k not in unasked}


def form_tools(event: Optional[dict]) -> List[str]:
    """The ticks the wizard opens with when an event is edited. An event made
    before the judging tick starts with it when it is judged: a competition
    that isn't a sport, or one with criteria or judges already."""
    saved = chosen(event)
    if saved is not None:
        return saved
    from services_event_types import get_type
    ev = event or {}
    spec = get_type(ev.get('event_type'))
    named = any(isinstance(s, dict) and s.get('role') == 'Judge' for s in ev.get('staff') or [])
    judged = bool(ev.get('judging_criteria') or ev.get('judges') or named
                  or (spec['competitive'] and spec['group'] != 'sports'))
    return [k for k in event_tools(ev) if k != 'judging' or judged]


def judged(event: Optional[dict]) -> bool:
    """Whether judges mark this event. The boards of one that nobody judges (its
    marks come from a test, the stage or nowhere) say nothing of judges (UPG-710)."""
    return 'judging' in form_tools(event)


# ── What its card and its console offer ─────────────────────────────────────

def offered(event: Optional[dict]) -> List[str]:
    """The tools the coordinator's card and the organiser's console offer for
    this event (UPG-709): its ticks. One made before the ticks is offered what
    its kind starts with, what an older tick asked for and what it already
    holds; one of no known kind is offered everything, as before."""
    saved = chosen(event)
    if saved is not None:
        return saved
    from services_event_steps import used
    from services_event_types import get_type
    ev = event or {}
    if get_type(str(ev.get('event_type') or ''))['key'] == 'custom':
        return event_tools(ev)
    return clean(used(ev) + (['judging'] if judged(ev) else []))


def takes_people(event: Optional[dict], registered: int = 0) -> bool:
    """False for a fest: people register for the events in it (UPG-685), so it
    has no list, door or rooms of its own. True for one that somehow has people."""
    return bool(registered) or not (event or {}).get('is_fest')


# The stages that belong to a tool. An event without the tool passes over them:
# a show has no "Audition prelims", a talk no "Start judging" (UPG-709)
STAGE_TOOL = {
    'audition_prelims': 'rounds', 'stage_performance': 'running_order', 'judge_deliberation': 'judging',
    'submission_open': 'submissions', 'judging_round_1': 'judging', 'pitch_finals': 'judging',
    'roster_verification': 'fixtures', 'bracket_fixtures_live': 'fixtures', 'knockout_rounds': 'fixtures',
    'finals': 'fixtures', 'evaluation': 'judging',
}


def stage_fits(event: Optional[dict], stage: str) -> bool:
    """Whether this event passes through a stage: always, unless it is a tool's
    and the event doesn't use the tool, or a fest's registration."""
    from services_event_types import get_type
    if stage == 'registration_closed' and (event or {}).get('is_fest'):
        return False   # nobody registers for a fest itself, so there is nothing to close (UPG-749)
    tool = STAGE_TOOL.get(str(stage or ''))
    if tool is None:
        return True
    if chosen(event) is None and get_type(str((event or {}).get('event_type') or ''))['key'] == 'custom':
        return True   # nothing says which tools it uses
    return tool in offered(event)


# ── Where each tool opens ───────────────────────────────────────────────────

def console_links(event: dict) -> List[Dict[str, str]]:
    """The organiser's page of each tool, for the event's panel."""
    ev = event or {}
    eid = str(ev.get('id') or '')
    tools = offered(ev)
    out: List[Dict[str, str]] = []

    def add(key, label, href, icon):
        out.append({'key': key, 'label': label, 'href': href, 'icon': icon})

    if 'problems' in tools and 'submissions' in tools:
        add('submissions', 'Submissions: problems, form, deadline', f'/spoc/hackathon/{eid}', 'fa-code')
    elif 'submissions' in tools:
        add('submissions', 'Submissions: form, deadline, ranking', f'/spoc/hackathon/{eid}', 'fa-upload')
    elif 'problems' in tools:
        add('problems', "Problem statements and each team's choice", f'/spoc/hackathon/{eid}', 'fa-lightbulb')
    if chosen(ev) is None:   # made before the ticks: one link to all its tech tools, as it had
        if {'test', 'challenges', 'quizmaster', 'scores_import'} & set(tools):
            add('tech', 'Tech tools: online test, challenges, stage scoring', f'/tech/{eid}/tools', 'fa-microchip')
    else:
        for key, label, href in (
                ('test', 'Online test: questions and results', f'/tech/{eid}/test/manage'),
                ('challenges', 'Challenge board: set it up and release', f'/tech/{eid}/challenges/manage'),
                ('quizmaster', 'Stage scoring: points and the hall screen', f'/tech/{eid}/stage'),
                ('scores_import', 'Bring in marks from another site', f'/tech/{eid}/tools#import')):
            if key in tools:
                add(key, label, href, next(t[3] for t in TOOLS if t[0] == key))
    if 'rounds' in tools:
        add('rounds', 'Rounds and who goes through', f'/spoc/round_panel/{eid}', 'fa-layer-group')
    if 'placement' in tools:
        add('placement', 'Placement drive: who can apply, and rounds', f'/placement/{eid}', 'fa-briefcase')
    if 'fixtures' in tools:
        kind = str(ev.get('event_type') or '')
        if kind != 'athletics':
            add('fixtures', 'Fixtures and standings', f'/tournament/{eid}', 'fa-medal')
        if kind in ('athletics', 'run_ride') or ev.get('athletics'):
            add('fixtures', 'Athletics: heats, finals and medals', f'/athletics/{eid}', 'fa-person-running')
        if (ev.get('details') or {}).get('sport') == 'Chess' or ev.get('chess'):
            add('fixtures', 'Chess: rounds and standings', f'/chess/{eid}', 'fa-chess')
    if 'running_order' in tools:
        add('running_order', 'Stage Manager: running order, timing and awards', f'/cultural/{eid}', 'fa-masks-theater')
    return out


def fixtures_page(event: dict) -> Optional[Dict[str, str]]:
    """The one page a coordinator scores this event on: its matches when it has
    a draw, or else its kind's own page (heats, chess). None without fixtures."""
    pages = [link for link in console_links(event) if link['key'] == 'fixtures']
    if (event or {}).get('tournament') and pages:
        return pages[0]
    return pages[-1] if pages else None


def public_pages(event: dict) -> List[Dict[str, str]]:
    """The pages of an event's tools that anyone can open now: fixtures, the
    running order, results and the boards. One list for the home page, the
    category pages and the event's own page."""
    import services_cultural
    import services_tech
    ev = event or {}
    eid = str(ev.get('id') or '')

    def held(field, part):
        value = services_cultural.stage_of(ev) if field == 'stage' else ev.get(field)   # a show's own acts (UPG-738)
        return isinstance(value, dict) and bool(value.get(part))

    pages = (('tournament', 'matches', 'fixtures', 'Fixtures, scores and table', f'/tournament/fixtures/{eid}', 'fa-trophy'),
             ('stage', 'acts', 'running_order', 'Running order', f'/cultural/lineup/{eid}', 'fa-list-ol'),
             ('athletics', 'disciplines', 'fixtures', 'Heats and results', f'/athletics/results/{eid}', 'fa-stopwatch'),
             ('chess', 'players', 'fixtures', 'Pairings and standings', f'/chess/standings/{eid}', 'fa-chess'))
    out = [{'label': label, 'href': href, 'icon': icon} for field, part, tool, label, href, icon in pages
           if held(field, part) and not unticked(ev, tool)]
    return out + services_tech.public_links(ev)


def players_page(event: Optional[dict]) -> Optional[dict]:
    """The page the ticket of someone playing in the event opens, once it is made:
    their team's tournament page (UPG-344), or the pairings of a chess event and
    the heats of an athletics meet (UPG-708). {'label', 'href', 'icon', 'say'}."""
    ev = event or {}
    eid = str(ev.get('id') or '')
    if unticked(ev, 'fixtures'):
        return None
    for field, part, label, href, icon, say in (
            ('tournament', 'matches', 'Tournament', f'/tournament/{eid}/team', 'fa-trophy', 'Your matches and results in'),
            ('chess', 'players', 'Pairings', f'/chess/standings/{eid}', 'fa-chess', 'Pairings and standings of'),
            ('athletics', 'disciplines', 'Heats and results', f'/athletics/results/{eid}', 'fa-stopwatch',
             'Heats and results of')):
        value = ev.get(field)
        if isinstance(value, dict) and value.get(part):
            return {'label': label, 'href': href, 'icon': icon, 'say': say}
    return None
