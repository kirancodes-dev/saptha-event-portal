"""
services_event_steps.py — what the SPOC does next, and where the student stands (UPG-585).

Both come from one place: the tools the event uses (services_event_tools). A
tournament's SPOC is sent to the fixtures, a hackathon's to the submissions, a
cultural evening's to the running order, a talk's to the scanner. The student's
line has a step for each of those tools and none for the others.

    used(event)                                 the tools this event really uses, main one first
    made(event, tool)                           whether that tool has been set up
    judges_see_nobody(event, regs)              whether the entries still have to be given to the judges
    next_steps(event_id, event, stage, regs)    [(label, href, why)] for "What to do now"
    student_line(event, reg, submission, now)   [{key, label, name, state, note, when, ...}]
    here_and_next(line)                         (the current step or None, the one after or None)
"""
from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional, Tuple

import services_payment_state as payment_state

ADD_JUDGES = '#add-judges'      # the console opens its "Add judges" window for this one
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UNKNOWN = object()              # student_line: whether the team submitted wasn't looked up

# The tool that leads the event comes first: it is the day's main work
LEAD = ('fixtures', 'running_order', 'placement', 'submissions', 'problems', 'test', 'challenges',
        'quizmaster', 'rounds', 'judging', 'scores_import')
MOST_TOOLS = 4                  # steps for tools on one card; the rest stay in the groups below it

Step = Tuple[str, str, str]


# ── What the event uses ─────────────────────────────────────────────────────

def used(event: dict) -> List[str]:
    """The tools this event uses, the main one first. One made before the ticks
    may show tools its SPOC never meant to use (a workshop's console offers an
    online test), so there a tool counts when its kind starts with it, an older
    tick asked for it, or it holds something."""
    from services_event_tools import chosen, default_tools, form_tools, from_old
    from services_event_types import get_type
    ev = event or {}
    tools = form_tools(ev)
    if chosen(ev) is None:
        meant = set(default_tools(get_type(str(ev.get('event_type') or ''))))
        if isinstance(ev.get('features'), list):
            meant |= set(from_old(ev['features']))
        tools = [t for t in tools if t in meant or made(ev, t)]
    return [t for t in LEAD if t in tools]


def _holds(event: dict, field: str, part: str) -> bool:
    value = event.get(field)
    return isinstance(value, dict) and bool(value.get(part))


def made(event: dict, tool: str) -> bool:
    """Whether the SPOC has set this tool up yet."""
    import services_hackathon as hk
    import services_tech as tech
    ev = event or {}
    if tool == 'problems':
        return bool(hk.problems(ev))
    if tool == 'submissions':
        return hk.window(ev) != 'not_set'
    if tool == 'test':
        return bool(tech.part(ev, 'test').get('questions'))
    if tool == 'challenges':
        return bool(tech.part(ev, 'challenges').get('items'))
    if tool == 'quizmaster':
        return bool(tech.part(ev, 'quizmaster').get('teams'))
    if tool == 'fixtures':
        return (_holds(ev, 'tournament', 'matches') or _holds(ev, 'athletics', 'disciplines')
                or _holds(ev, 'chess', 'players'))
    if tool == 'running_order':
        import services_cultural
        return bool(services_cultural.stage_of(ev).get('acts'))
    if tool == 'placement':
        return bool(ev.get('placement'))
    if tool == 'judging':
        return bool(ev.get('judges')) or any(isinstance(s, dict) and s.get('role') == 'Judge'
                                             for s in ev.get('staff') or [])
    if tool == 'rounds':
        from services_rounds import round_info
        return round_info(ev)['multi']
    return False      # marks from another site: nothing to set up beforehand


# ── What the SPOC does next ─────────────────────────────────────────────────

def _pages(event: dict) -> Dict[str, str]:
    """Each tool's organiser page. Heats and chess have their own; they win
    over the general fixtures page."""
    from services_event_tools import console_links
    eid = event['id']
    pages: Dict[str, str] = {'judging': f'/spoc/judging/audit/{eid}'}
    for link in console_links(event):
        pages[link['key']] = link['href']      # the last link of a tool is its most specific one
    hackathon = f'/spoc/hackathon/{eid}'
    for key, href in (('problems', hackathon), ('submissions', hackathon),
                      ('test', f'/tech/{eid}/test/manage'), ('challenges', f'/tech/{eid}/challenges/manage'),
                      ('quizmaster', f'/tech/{eid}/stage'), ('scores_import', f'/tech/{eid}/tools#import')):
        pages[key] = href
    return pages


# The step that sets a tool up: name, why, and from which stage it can be done.
# Fixtures and a running order are drawn from the people who registered.
_SET_UP = {
    'problems': ('Add the problem statements', "Write them now; teams see each one at the time you set.", 'draft'),
    'submissions': ('Set up submissions', "What teams send in, and by when.", 'draft'),
    'test': ('Write the online test', "Its questions, time limit and opening time.", 'draft'),
    'challenges': ('Add the challenges', "Puzzles or flags, and their points.", 'draft'),
    'placement': ('Set up the drive', "The company, who can apply, and the rounds.", 'draft'),
    'judging': ('Add the judges', "They score on your criteria.", 'open'),
    'fixtures': ('Make the fixtures', "Draw the matches from those who registered.", 'closed'),
    'running_order': ('Make the running order', "Put the acts in order, with a time each.", 'closed'),
    'quizmaster': ('Set up stage scoring', "Pick who is on stage, then give points.", 'closed'),
}
_ORDER = ('draft', 'open', 'closed', 'day')
_PART_OF_PAGE = {'problems': '#problems', 'submissions': '#form'}      # two tools on one page


def _set_up(event: dict, tools: List[str], stage: str, pages: Dict[str, str]) -> List[Tuple[str, Step]]:
    """The tools still to set up that can be set up at this stage."""
    out = []
    for tool in tools:
        if tool not in _SET_UP or made(event, tool):
            continue
        label, why, since = _SET_UP[tool]
        if _ORDER.index(stage) >= _ORDER.index(since):
            href = ADD_JUDGES if tool == 'judging' else pages[tool] + _PART_OF_PAGE.get(tool, '')
            out.append((tool, (label, href, why)))
    return out


def _submissions(event: dict) -> str:
    import services_hackathon as hk
    state = hk.window(event)
    if state == 'open':
        return f"Open until {hk.show(hk.form(event)['closes_at'], event)}. See who has sent theirs."
    if state == 'not_open':
        return f"They open {hk.show(hk.form(event)['opens_at'], event)}."
    return "Closed. See what each team sent."


def _on_the_day(event: dict, tool: str, pages: Dict[str, str]) -> Step:
    """The step for a tool that is ready."""
    import services_hackathon as hk
    if tool == 'fixtures':
        if pages[tool].startswith('/athletics/'):
            return 'Enter the marks', pages[tool], "Heats, finals and medals."
        if pages[tool].startswith('/chess/'):
            return 'Enter the results', pages[tool], "Board by board, then pair the next round."
        return 'Score the matches', pages[tool], "Start each match and enter its score."
    if tool == 'submissions':
        return 'Submissions', pages[tool], _submissions(event)
    if tool == 'problems':
        waiting = hk.next_release(event)
        return 'Problem statements', pages[tool], ("The next one is released " + hk.show(hk._iso(waiting), event) + "."
                                                   if waiting else "See what each team chose.")
    return {
        'running_order': ('Running order', pages.get(tool, ''), "Who is on stage now, and who is next."),
        'placement': ('Placement rounds', pages.get(tool, ''), "Move students through the rounds."),
        'test': ('Online test', pages.get(tool, ''), "Open it, and see who has finished."),
        'challenges': ('Challenge board', pages.get(tool, ''), "Release challenges and watch the scores."),
        'quizmaster': ('Stage scoring', pages.get(tool, ''), "Give points, and show the hall screen."),
        'rounds': ('Rounds', pages.get(tool, ''), "Choose who goes through."),
        'judging': ("Judges' marks", pages.get(tool, ''), "Who has scored, and how the marks compare."),
        'scores_import': ('Bring in the marks', pages.get(tool, ''), "From another site or a spreadsheet."),
    }[tool]


def judges_see_nobody(event: dict, regs) -> bool:
    """Judges are added, but no entry of this round was given to one and "Every
    judge scores every entry" is off, so each judge's page is empty (UPG-846).
    Not once a mark is in, nor in a round that every judge sees by itself."""
    from routes_judge import finale_round, submission_round
    from services_registration_state import taking_part
    from services_rounds import _int, round_info
    ev = event or {}
    if not made(ev, 'judging') or ev.get('open_hall_mode') or ev.get('results_published'):
        return False
    current = round_info(ev)['current']
    entries = [r for r in regs if not r.get('is_eliminated') and taking_part(r)
               and _int(r.get('current_round'), 1) == current]
    if not entries or any(r.get('assigned_judge_email') or r.get('scores') for r in entries):
        return False
    return not finale_round(ev) and submission_round(ev) is None


def next_steps(event_id: str, event: dict, current: str, registered=()) -> List[Step]:
    """[(label, href, why)] for the "What to do now" card, the first one first.
    `registered`: the event's registrations, to see whether its judges have anybody."""
    from routes_forms import team_limits
    from services_event_tools import competing, offered
    from services_event_types import LISTED_STATUSES
    ev = dict(event or {}, id=event_id)
    regs = f"/coordinator/registrations/{event_id}"
    tools = used(ev)
    pages = _pages(ev)
    if current in _ORDER:
        to_do = _set_up(ev, tools, current, pages)
        set_up = [step for _, step in to_do]
        waiting = {tool for tool, _ in to_do}

    from services_payments import nobody_can_pay
    pay = [('Choose how people pay', f"/payment/upi/settings/{event_id}",
            "It has a fee, and nobody can pay it yet. Add the club's UPI ID.")
           ] if current in ('draft', 'open') and not ev.get('is_fest') and nobody_can_pay(ev) else []   # UPG-852

    if ev.get('is_fest') and current == 'after':   # its list, door, marks and certificates are its events' (UPG-709)
        return [('Events in this fest', f"/spoc/event/{event_id}/review", "Each one has its own results and certificates.")]
    if ev.get('is_fest') and current in ('draft', 'open', 'closed', 'day') and ev.get('status') in LISTED_STATUSES:
        # UPG-685: a fest has no registration to open; its events have
        return [('Events in this fest', f"/spoc/event/{event_id}/review", "Add its events, and publish each one."),
                ('Share the link', f"/spoc/event/{event_id}/share", "Links and QR codes to post."),
                ('Edit the details', f"/spoc/event/{event_id}/setup", "Name, dates and place.")]
    if current == 'draft':
        published = str(ev.get('status') or '').strip().lower() == 'published'
        undated = 'date' in ev and not str(ev['date'] or '').strip()   # a copy or a template's event (UPG-586)
        choose = [('Choose the date and place', f"/spoc/event/{event_id}/setup#step-3",
                   "It can go live once it has a date.")] if undated else []
        return [*choose, *pay,
                ('Open registration' if published else 'Review and publish',
                 f"/spoc/event/{event_id}/review", "Check every detail, then make it live."),
                ('Edit the details', f"/spoc/event/{event_id}/setup", "Date, venue, limits, fees."),
                *([] if ev.get('is_fest') else
                  [('Build the registration form', f"/forms/builder/{event_id}", "The questions people answer.")]),
                *set_up[:MOST_TOOLS]]
    if current == 'open':
        return [*pay, ('Registrations', regs, "Who has registered, and their teams."),
                *set_up[:MOST_TOOLS],
                ('Waitlist', f"{regs}#waitlist", "People waiting for a seat."),
                ('Share the link', f"/spoc/event/{event_id}/share", "Links and QR codes to post.")]
    if current == 'closed':
        steps = set_up[:MOST_TOOLS]
        if 'submissions' in tools and 'submissions' not in waiting:   # the work often comes in before the day
            steps.append(_on_the_day(ev, 'submissions', pages))
        if team_limits(ev)[1] > 1:
            steps.append(('Let teams add members', f"{regs}#add-members-window",
                          "Open a time window for registered teams."))
            steps.append(('Documents for teams', f"{regs}#documents", "An undertaking form, instructions."))
        steps.append(('Entry list', f"{regs}#entry-list", "Choose who may attend, if seats are short."))
        steps.append(('Registrations', regs, "Check details before the day."))
        return steps
    if current == 'day':
        door = [('Scan tickets', f"/spoc/scan/{event_id}", "Check people in at the door."),
                ("Who's checked in", regs, "Attendance, team by team.")]
        made_ready = dict(to_do)
        work = [made_ready.get(tool) or _on_the_day(ev, tool, pages) for tool in tools
                if tool != 'problems' or 'submissions' not in tools][:MOST_TOOLS]   # one page holds both
        # Nothing on the day said where the marks become results (UPG-840)
        finish = [('Publish the results', f"/spoc/results/{event_id}",
                   "Once the last score is in. Then send the certificates.")] if competing(offered(ev)) else []
        # Judges with an empty page come out when they sit down, so this is first (UPG-846)
        give = [('Give the judges their entries', f"#event-{event_id}/certs",
                 "Until then they see nobody. Let every judge score everyone, or share the entries out.")
                ] if 'judging' in tools and judges_see_nobody(ev, registered) else []
        return give + work[:1] + door[:1] + work[1:] + door[1:] + finish
    if current == 'after':
        steps = [('Certificates', f"/certificates/events/{event_id}", "Design and send them."),
                 ('Event report', f"/spoc/event_report/{event_id}", "The Excel report."),
                 ('Feedback', f"/feedback/analytics/{event_id}", "What people said.")]
        if 'placement' in tools:
            steps.insert(0, ('Offers', pages['placement'], "Who was selected, and for what."))
        if competing(offered(ev)):
            steps.insert(0, ('Results', f"/spoc/results/{event_id}", "Scores and winners."))
        return steps
    return []


# ── Where the student stands ────────────────────────────────────────────────

# What the event's own day is called, by its main tool
_DAY = {'fixtures': 'Matches', 'running_order': 'On stage', 'placement': 'Selection rounds'}


def _day_text(event: dict) -> str:
    first, last = _dates(event)
    if first is None:
        return ''
    text = f"{first.day} {first:%b %Y}"
    if last and last != first:
        return f"{text} to {last.day} {last:%b %Y}"
    clock = str(event.get('time') or '')[:5]
    return f"{text}, {clock}" if clock else text


def _dates(event: dict):
    def day(value):
        try:
            return datetime.date.fromisoformat(str(value or '')[:10])
        except ValueError:
            return None
    first = day(event.get('date'))
    return first, max([d for d in (first, day(event.get('end_date'))) if d], default=None)


def _step(key: str, label: str, state: str, note: str = '', when: str = '', countdown_to: str = '') -> Dict[str, Any]:
    return {'key': key, 'label': label, 'name': label, 'state': state, 'note': note, 'when': when,
            'countdown_to': countdown_to}


def _test_step(event: dict, now: datetime.datetime) -> Dict[str, Any]:
    import services_hackathon as hk
    import services_tech as tech
    import services_tech_test as online_test
    s = online_test.settings(event)
    opens, closes = tech.parse_iso(s.get('opens_at')), tech.parse_iso(s.get('closes_at'))
    if closes and now >= closes:
        return _step('test', 'Online test', 'done')
    if not s.get('published') or (opens and now < opens):
        when = hk.show(hk._iso(opens), event) if opens and s.get('published') else ''
        return _step('test', 'Online test', 'upcoming', f"Opens {when}." if when else "The time will be shown here.",
                     when)
    return _step('test', 'Online test', 'current',
                 f"Open until {hk.show(hk._iso(closes), event)}." if closes else "Open now.")


def _day_step(event: dict, tools: List[str], reg: dict, now: datetime.datetime, over: bool) -> Dict[str, Any]:
    """The event itself: the matches, the stage, the selection rounds or simply the day."""
    from services_rounds import status_for
    from services_workflow import acts_as
    lead = next((t for t in tools if t in _DAY), '')
    label = _DAY.get(lead, 'Event day')
    first, _ = _dates(event)
    round_now = status_for(event, reg)
    state = ('done' if over else
             'current' if acts_as(event.get('status')) == 'in_progress' or (first and now.astimezone(IST).date() >= first)
             else 'upcoming')
    note = round_now['label'] + '.' if round_now and state != 'upcoming' else ''
    if lead and state == 'upcoming':
        import services_cultural
        ready, watching = made(event, lead), services_cultural.is_show(event)   # a show's audience has no turn (UPG-692)
        note = {'fixtures': "The fixtures are out." if ready else "The fixtures will be shown on the event's page.",
                'running_order': "The running order is out." if ready else
                                 "The running order will be shown on the event's page." if watching else
                                 "Your turn is shown once the order is made.",
                }.get(lead, '')
    return _step('day', label, state, note, _day_text(event))


def _hackathon_steps(event: dict, reg: dict, submission: Any, now: datetime.datetime) -> List[Dict[str, Any]]:
    """Problem statements, submissions and what follows them, as the team's page shows."""
    import services_hackathon as hk
    asked = submission is not UNKNOWN
    out = []
    for s in hk.stages(event, reg, submission if asked else None, now):
        if s['key'] == 'registration':
            continue
        note = s['note'] if asked or s['key'] != 'submission' else ''   # not looked up: say nothing about it
        out.append(_step(s['key'], s['label'], s['state'], note,
                         hk.show(s['countdown_to'], event) if s['countdown_to'] else '', s['countdown_to']))
    return out


def student_line(event: dict, reg: Optional[dict] = None, submission: Any = UNKNOWN,
                 now: Optional[datetime.datetime] = None, own: bool = True,
                 certificate: bool = False) -> List[Dict[str, Any]]:
    """The student's progress through this event: only the steps it has.
    `own` puts a custom event's own stages (UPG-584) in place of its day;
    `certificate` says theirs has been issued."""
    import services_event_stages
    import services_hackathon as hk
    from services_certificates import event_ended
    from services_event_tools import competing
    ev, reg = event or {}, reg or {}
    now = now or services_event_stages._now()
    tools, over = used(ev), event_ended(ev)
    published = bool(ev.get('results_published'))

    pay = payment_state.status(reg)
    unpaid = pay in ('pending', 'unpaid') or pay.startswith('upi')   # UPG-642
    wait = "The organiser is checking your payment." if pay.startswith('upi paid') else "Waiting for your payment."
    closes = hk._reg_closes(ev)
    line = [_step('registration', 'Registration', 'current' if unpaid else 'done',
                  wait if unpaid else
                  f"Registration closes {hk.show(hk._iso(closes), ev)}." if closes and now < closes else "Registered.")]
    plan = services_event_stages.stages(ev, now) if own else []
    team_page = 'submissions' in tools or 'problems' in tools
    if team_page:
        line += _hackathon_steps(ev, reg, submission, now)
    if 'test' in tools:
        line.insert(1, _test_step(ev, now))
    if plan:
        dated = [_step(s['id'], s['name'], s['state'], '', s['when']) for s in plan]
        at = next((i for i, s in enumerate(line) if s['key'] in ('judging', 'shortlist', 'finale', 'results')), len(line))
        line[at:at] = dated
    elif not any(s['key'] == 'finale' for s in line):   # a finale is the event's day
        at = next((i for i, s in enumerate(line) if s['key'] in ('judging', 'shortlist', 'results')), len(line))
        line.insert(at, _day_step(ev, tools, reg, now, over))
    if not team_page and competing(tools):
        line.append(_step('results', 'Results', 'done' if published else 'upcoming',
                          "Results are out." if published else "Shown here once they are announced."))
    line.append(_step('certificate', 'Certificate', 'done' if certificate else 'upcoming',
                      "Under My certificates." if certificate else "Under My certificates, once it is issued."))
    return line


def here_and_next(line: List[Dict[str, Any]]) -> Tuple[Optional[dict], Optional[dict]]:
    """(the step the student is at, the first one still to come). Two steps can
    be open at once, like a test and a submission: the later one counts."""
    here = next((s for s in reversed(line) if s['state'] == 'current'), None)
    at = line.index(here) if here else -1
    return here, next((s for s in line[at + 1:] if s['state'] == 'upcoming'), None)
