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


def is_hidden(event: dict) -> bool:
    return str((event or {}).get('status') or '').strip().lower() in HIDDEN_STATUSES


def hidden_from(db, event_id, user, event=None) -> bool:
    """Whether this event is unpublished and the person isn't on its staff."""
    import services_leaderboard
    if event is None:
        doc = db.collection('events').document(str(event_id)).get()
        if not doc.exists:
            return False                # the page answers for an event that isn't there
        event = dict(doc.to_dict() or {}, id=event_id)
    return is_hidden(event) and not services_leaderboard.is_staff(event, user, db=db)
