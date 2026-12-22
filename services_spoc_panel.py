"""
services_spoc_panel.py — what the SPOC's event panel on /spoc/dashboard puts
first (UPG-253).

The panel kept every tool, about 30 of them in five tabs, for every kind of
event; Registrations, the page used most, sat in "Judges & Certs". Now:

- a top row with the numbers that matter (registered of the limit, waiting,
  members not confirmed, checked in) and the three main buttons;
- a "What to do now" card for the event's stage (`stage`, `next_steps`);
- the other tools in labelled groups, with the hackathon, round, sports and
  placement tools only on those kinds of event (`kinds`);
- a one-line meaning under each "Advance to …" button (`MEANING`).
"""
import datetime

# What moving the event to each state does, under its button
MEANING = {
    'draft': "Back to editing; participants can't see it.",
    'pending_approval': "Sends it for approval; not public yet.",
    'published': "The event page goes up; registration stays shut.",
    'registration_open': "People can register.",
    'registration_closed': "No new registrations; registered teams stay.",
    'in_progress': "The event is on: check-in and judging.",
    'evaluation': "Judges finish scoring; results aren't out yet.",
    'completed': "The event is over: results and certificates.",
    'certified': "Certificates are done.",
    'archived': "Kept for records, off the lists.",
    'cancelled': "Calls the event off.",
    'active': "Live: open for registration.",
    'inactive': "Hidden from participants.",
}

# UPG-559: what each move's button says, in plain words; a stage of the event's
# own (a sports workflow's "roster_verification") reads "Move to Roster verification"
ACTION = {
    'draft': "Back to draft",
    'pending_approval': "Send for approval",
    'published': "Publish the event page",
    'registration_open': "Open registration",
    'registration_closed': "Close registration",
    'in_progress': "Start the event",
    'evaluation': "Start judging",
    'completed': "Mark as finished",
    'certified': "Mark certificates done",
    'archived': "Archive",
    'cancelled': "Cancel event",
    'active': "Make it live",
    'inactive': "Hide it",
    'roster_verification': "Check team rosters",
    'bracket_fixtures_live': "Put the fixtures live",
    'knockout_rounds': "Start the knockout rounds",
    'finals': "Start the finals",
}

# Moves that go back or end the event: under "More", not beside the next step
QUIET = ('draft', 'cancelled', 'archived', 'inactive')

STATUS_WORDS = {
    'draft': "Draft", 'pending': "Waiting for approval", 'pending_approval': "Waiting for approval",
    'changes_requested': "Changes asked for", 'rejected': "Not approved", 'published': "Page published",
    'registration_open': "Registration open", 'registration_closed': "Registration closed",
    'in_progress': "Happening now", 'evaluation': "Judging", 'completed': "Finished",
    'certified': "Certificates done", 'archived': "Archived", 'cancelled': "Cancelled",
    'active': "Live", 'inactive': "Hidden",
}


def action_label(state: str) -> str:
    state = str(state or '').strip().lower()
    return ACTION.get(state) or "Move to " + state.replace('_', ' ').capitalize()


def status_badge(event: dict, current: str = '') -> tuple:
    """(words, tone) for an event's status badge. An event past its last day
    that is still marked open reads "Event over" (UPG-559)."""
    status = str(event.get('status') or '').strip().lower()
    current = current or stage(event)
    if current == 'after' and status not in ('completed', 'certified', 'archived', 'evaluation'):
        return "Event over", 'warning'
    words = STATUS_WORDS.get(status) or status.replace('_', ' ').capitalize() or "Draft"
    if status in ('registration_open', 'in_progress', 'active'):
        return words, 'success'
    if status in ('cancelled', 'rejected'):
        return words, 'danger'
    if current == 'draft':
        return words, 'warning'
    return words, 'secondary'


STAGE_TITLE = {
    'draft': "Get it ready and publish",
    'open': "Registration is open",
    'closed': "Registration has closed",
    'day': "It's the event day",
    'after': "The event is over",
    'cancelled': "This event is cancelled",
}

# UPG-563: the stages an event passes through, in order, for the step line on its panel
STAGE_LINE = (('draft', 'Draft'), ('open', 'Registration open'), ('closed', 'Registration closed'),
              ('day', 'Event day'), ('after', 'After the event'))


def stage_line(current: str) -> list:
    """Each stage with 'done', 'now' or 'next'. A cancelled event has no place on the line."""
    keys = [k for k, _ in STAGE_LINE]
    at = keys.index(current) if current in keys else -1
    return [{'key': k, 'label': label,
             'state': 'next' if at < 0 or i > at else ('now' if i == at else 'done')}
            for i, (k, label) in enumerate(STAGE_LINE)]


def first_event(events) -> bool:
    """UPG-566: True while the SPOC has no event past draft, so the console shows how an event runs."""
    return not any(stage(e) != 'draft' for e in (events or []))


_DRAFT = ('draft', 'pending', 'pending_approval', 'changes_requested', 'published', 'inactive')


def _today() -> datetime.date:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).date()


def _date(value):
    try:
        return datetime.date.fromisoformat(str(value or '')[:10])
    except ValueError:
        return None


def stage(event: dict) -> str:
    """'draft', 'open', 'closed', 'day', 'after' or 'cancelled'."""
    from routes_forms import registration_closed
    from services_certificates import event_ended
    status = str(event.get('status') or '').strip().lower()
    if status in ('cancelled', 'rejected'):
        return 'cancelled'
    if status in _DRAFT:
        return 'draft'
    if status in ('evaluation', 'certified') or event_ended(event):
        return 'after'
    first = _date(event.get('date'))
    last = max([d for d in (first, _date(event.get('end_date')), _date(event.get('end_datetime'))) if d],
               default=None)
    if status == 'in_progress' or (first and last and first <= _today() <= last):
        return 'day'
    if status == 'registration_closed' or registration_closed(event):
        return 'closed'
    return 'open'


def kinds(event: dict) -> dict:
    """Which kind-specific tools the panel shows. An event of no known type
    (made before types, or "custom") shows them all, as before."""
    import services_event_tools
    import services_tech
    from services_event_types import TYPES, get_type
    ticks = services_event_tools.chosen(event)
    if ticks is not None:   # UPG-583: a tick for each tool
        old = services_event_tools.old_ticks(ticks)
        return dict({k: k in old for k in services_event_tools.OLD_TICKS},
                    tech=any(t != 'submissions' for t in services_tech.tools(event)))
    spec = get_type(str(event.get('event_type') or ''))
    unknown = spec is TYPES['custom']
    tech = services_tech.tools(event)   # UPG-611: tech tools, and the submission portal for every type that takes one
    chosen = event.get('features')
    if isinstance(chosen, list):   # UPG-531: the SPOC picked the tools; the type was only a preset
        on = set(chosen)
        return {
            'hackathon': 'hackathon' in on,
            'tech': bool(tech),
            'rounds': 'rounds' in on,
            'sports': 'sports' in on,
            'placement': 'placement' in on,
            'cultural': 'cultural' in on,
        }   # the student pages and emails read the same list (services_event_types.ticked, UPG-582)
    return {
        'hackathon': unknown or spec is TYPES['hackathon'] or 'submissions' in tech,
        'tech': bool(tech),
        'rounds': unknown or bool(spec.get('competitive')) or spec.get('group') in ('competition', 'cultural'),
        'sports': spec.get('group') == 'sports' or event.get('category') == 'Sports' or bool(event.get('tournament')),
        'placement': bool(spec.get('placement')) or bool(event.get('is_placement')),
        # The stage manager (UPG-598): a cultural competition, or any event with a running order
        'cultural': spec is TYPES['cultural_competition'] or bool(event.get('stage')),
    }


def numbers(db, event_id: str, event: dict, regs: list) -> dict:
    """{'waiting': people on the waitlist, 'unconfirmed': team members who
    haven't confirmed, 'checked_in': registrations checked in}."""
    import services_team_confirm as confirm
    from services_waitlist import waiting
    unconfirmed = 0
    if confirm.enabled(event):
        unconfirmed = sum(1 for r in regs if confirm.active(r)
                          for _, st in confirm.summary(r) if st['key'] != 'confirmed')
    try:
        on_waitlist = len(waiting(db, event_id))
    except Exception:
        on_waitlist = 0
    return {'waiting': on_waitlist, 'unconfirmed': unconfirmed,
            'checked_in': sum(1 for r in regs if str(r.get('attendance') or '').strip().lower() == 'present')}


def next_steps(event_id: str, event: dict, current: str) -> list:
    """[(label, href, why)] for the "What to do now" card."""
    from routes_forms import team_limits
    regs = f"/coordinator/registrations/{event_id}"
    team = team_limits(event)[1] > 1
    status = str(event.get('status') or '').strip().lower()
    if current == 'draft':
        return [('Open registration' if status == 'published' else 'Review and publish',
                 f"/spoc/event/{event_id}/review", "Check every detail, then make it live."),
                ('Edit the details', f"/spoc/event/{event_id}/setup", "Date, venue, limits, fees."),
                ('Build the registration form', f"/forms/builder/{event_id}", "The questions people answer.")]
    if current == 'open':
        return [('Registrations', regs, "Who has registered, and their teams."),
                ('Waitlist', f"{regs}#waitlist", "People waiting for a seat."),
                ('Share the link', f"/spoc/event/{event_id}/share", "Links and QR codes to post.")]
    if current == 'closed':
        steps = []
        if team:
            steps.append(('Let teams add members', f"{regs}#add-members-window",
                          "Open a time window for registered teams."))
            steps.append(('Documents for teams', f"{regs}#documents", "An undertaking form, instructions."))
        steps.append(('Entry list', f"{regs}#entry-list", "Choose who may attend, if seats are short."))
        steps.append(('Registrations', regs, "Check details before the day."))
        return steps
    if current == 'day':
        return [('Scan tickets', f"/spoc/scan/{event_id}", "Check people in at the door."),
                ("Who's checked in", regs, "Attendance, team by team.")]
    if current == 'after':
        return [('Results', f"/spoc/results/{event_id}", "Scores and winners."),
                ('Certificates', f"/certificates/events/{event_id}", "Design and send them."),
                ('Event report', f"/spoc/event_report/{event_id}", "The Excel report."),
                ('Feedback', f"/feedback/analytics/{event_id}", "What people said.")]
    return []


def panel(db, event_id: str, event: dict, regs: list) -> dict:
    """Everything the template needs for one event."""
    current = stage(event)
    badge, tone = status_badge(event, current)
    import services_event_tools as event_tools
    ev = dict(event, id=event_id)
    return {'links': event_tools.console_links(ev), 'judged': not event_tools.unticked(ev, 'judging'),   # UPG-583
            'stage': current, 'stage_title': STAGE_TITLE[current], 'steps': next_steps(event_id, event, current),
            'badge': badge, 'tone': tone, 'line': stage_line(current),
            'kinds': kinds(event), **numbers(db, event_id, event, regs)}
