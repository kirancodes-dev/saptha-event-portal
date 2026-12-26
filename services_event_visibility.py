"""
services_event_visibility.py — which pages of an unpublished event exist (UPG-638).

An event is its organisers' business until it's published. The event's own
page always said "not found" until then; the pages around it (its fixtures,
check-in, stage board, registration form and so on) opened for anyone who had
the address, and gave away its name.
"""
HIDDEN_STATUSES = ('draft', 'pending_approval', 'rejected', 'deleted')

# Every page of one event that opens without being on its staff.
# tests/test_unpublished_events_stay_hidden.py asks every address of the app,
# so a new page that shows an unpublished event fails there until it's added.
# The registration form isn't here: it says "Registration Closed", without a name.
PAGES = frozenset((
    'event_details', 'forms.get_schema', 'dynamic_pricing.get_dynamic_price',
    'sports.fixtures', 'sports.screen', 'sports.screen_body', 'sports.screen_qr', 'sports.live_board',
    'sports.live_state', 'sports.score_sheet', 'sport_events.athletics_results', 'sport_events.chess_standings',
    'tech_stage.board', 'tech_stage.board_json', 'tech_challenges.public_scoreboard',
    'tech_challenges.public_scoreboard_json', 'hackathon.kanban_pipeline', 'hackathon.problem_pdf',
    'checkin.self_checkin_page', 'interact.attendee_page', 'spoc.public_announcements',
    'live.leaderboard_page', 'live.sse_stream', 'participant.leaderboard',
    'api_v1.api_leaderboard', 'api_v1.api_event_leaderboard',
))


# What anyone may read of a published event as data (BLK-20): what its own page
# shows. The stored record also holds the staff's addresses, the meeting link,
# problem statements before their release, challenge answers and notes, so a
# public answer is built from this list, never by leaving fields out.
PUBLIC_FIELDS = (
    'id', 'slug', 'title', 'name', 'description', 'short_description', 'overview', 'category', 'event_type',
    'kind_name', 'status', 'visibility', 'department', 'date', 'end_date', 'time', 'end_time', 'start_datetime',
    'end_datetime', 'timezone', 'deadline', 'reg_deadline', 'reg_opens', 'venue', 'room_name', 'map_link',
    'event_mode', 'mode', 'participation_type', 'is_team_event', 'team_min', 'team_max', 'capacity',
    'max_participants', 'registration_count', 'entry_fee', 'fee', 'fees', 'currency', 'pricing_type', 'rules',
    'prizes', 'prize_pool', 'details', 'agenda', 'sponsors', 'banner_url', 'poster_url', 'is_fest', 'parent_event_id',
    'results_published', 'reg_state', 'is_closed',
)


def public_facts(event: dict) -> dict:
    """The event as anyone may read it."""
    return {k: event[k] for k in PUBLIC_FIELDS if k in (event or {})}


# What a student may read of their own registration as data (BLK-20). The record
# also holds the judges' names and marks, which a team never sees (UPG-336).
OWN_FIELDS = (
    'id', 'registration_id', 'event_id', 'event_title', 'event_date', 'event_start', 'event_venue', 'event_category',
    'event_status', 'banner_url', 'slug', 'status', 'registered_at', 'created_at', 'updated_at', 'team_name',
    'lead_name', 'lead_email', 'student_name', 'student_email', 'participant_type', 'attendance', 'checked_in',
    'is_checked_in', 'checkin_time', 'payment_status', 'amount_paid', 'amount', 'fee', 'ticket_type', 'ticket_id',
    'ticket_code', 'ticket', 'signed_token', 'has_certificate', 'certificate_issued', 'certificate_url',
    'certificate_id', 'google_calendar_url', 'ics_url', 'waitlist_position', 'cancel_reason',
)
MEMBER_FIELDS = ('name', 'email', 'usn', 'role', 'attendance', 'confirmed_at')


def own_facts(reg: dict, event: dict, email: str) -> dict:
    """A registration as the student who is in it may read it: the place once
    the results are out, and the form's answers only for the lead who gave them."""
    out = {k: reg[k] for k in OWN_FIELDS if k in reg}
    out['members'] = [{k: m[k] for k in MEMBER_FIELDS if k in m} for m in reg.get('members') or [] if isinstance(m, dict)]
    out['final_rank'] = reg.get('final_rank') if (event or {}).get('results_published') else None
    if str(reg.get('lead_email') or '').strip().lower() == str(email or '').strip().lower():
        out['form_answers'] = reg.get('form_answers') or {}
    return out


def is_hidden(event: dict) -> bool:
    return str((event or {}).get('status') or '').strip().lower() in HIDDEN_STATUSES


def file_hidden_from(db, event, user) -> bool:
    """Whether the event's calendar file is kept from this person (UPG-276): the
    event page's own rules (published, a club's members-only event), and a
    department-only event is for that department, its staff and admins. A
    private event's file, like its page, opens for whoever has the link."""
    import services_clubs
    import services_leaderboard
    from services_event_types import is_listed
    if hidden_from(db, event.get('id'), user, event) or not services_clubs.may_join_event(db, event, user):
        return True
    scope = str(event.get('visibility') or '').strip().lower()
    if scope not in ('department', 'department_only') and event.get('department_only') is not True:
        return False
    user = user or {}
    dept = (user.get('user') or {}).get('department') if isinstance(user.get('user'), dict) else ''
    if not dept and user.get('user_id'):
        doc = db.collection('users').document(user['user_id']).get()
        dept = (doc.to_dict() or {}).get('department') if doc.exists else ''
    return not (is_listed(dict(event, status='active'), viewer_dept=dept or '')
                or services_leaderboard.is_staff(event, user, db=db))


def hidden_from(db, event_id, user, event=None) -> bool:
    """Whether this event is unpublished and the person isn't on its staff."""
    import services_leaderboard
    if event is None:
        doc = db.collection('events').document(str(event_id)).get()
        if not doc.exists:
            return False                # the page answers for an event that isn't there
        event = dict(doc.to_dict() or {}, id=event_id)
    return is_hidden(event) and not services_leaderboard.is_staff(event, user, db=db)
