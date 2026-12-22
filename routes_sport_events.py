"""
routes_sport_events.py — individual sports events: an athletics meet with
heats, finals and a medal table (UPG-615), and a Swiss-system chess
tournament (UPG-616).

Staff pages (/athletics/<event>, /chess/<event>): the SPOC (whoever may edit
the event) sets the meet or the tournament up from the confirmed
registrations, draws heats and pairs rounds; the SPOC or an assigned
coordinator (whoever may manage the event's registrations) enters marks and
results. Public pages (/athletics/results/<event>, /chess/standings/<event>)
need no login and refresh themselves while an event is under way.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session

from models import db
from utils import log_action, login_required

sport_events_bp = Blueprint('sport_events', __name__)


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=event_id)


def _public_event(event_id):
    """The event, for a page anyone can open: not found when the SPOC unticked
    fixtures (UPG-583)."""
    from services_event_tools import unticked
    event = _event(event_id)
    if unticked(event, 'fixtures'):
        abort(404)
    return event


def _can(event, *permissions):
    from services_permission import can
    return any(can(session, p, event, db=db) for p in permissions)


def _staff(event_id, *permissions):
    event = _event(event_id)
    if not _can(event, *permissions):
        abort(403)
    return event


def _registrations(event_id):
    """[(id, registration)] confirmed, in registration order (as the tournament takes teams)."""
    import services_sports
    keep = {t['id'] for t in services_sports.confirmed_teams(db, event_id)}
    regs = [(d.id, d.to_dict() or {}) for d in db.collection('registrations').where('event_id', '==', event_id).stream()]
    return [(rid, r) for rid, r in sorted(regs, key=lambda x: str(x[1].get('registered_at') or '')) if rid in keep]


# ── Athletics ──────────────────────────────────────────────────────────────

def _a_back(event_id, anchor=''):
    return redirect(f'/athletics/{event_id}' + (f'#{anchor}' if anchor else ''))


def _a_save(event_id, meet):
    db.collection('events').document(event_id).update({'athletics': meet})


@sport_events_bp.route('/athletics/<event_id>')
@login_required
def athletics(event_id):
    import services_athletics as ath
    event = _staff(event_id, 'edit_event', 'manage_registrations')
    meet = event.get('athletics') or {}
    details = event.get('details') or {}
    return render_template('spoc/athletics.html', event=event, meet=meet, ath=ath,
                           people=meet.get('people') or {}, registered=len(_registrations(event_id)),
                           suggested=', '.join(ath.parse_disciplines(details.get('disciplines'))) or
                           '100 m, 200 m, 400 m, 4x100 m relay, Long jump, High jump, Shot put',
                           medals=ath.medal_table(meet) if meet else [],
                           can_setup=_can(event, 'edit_event'), can_certify=_can(event, 'issue_certificates'),
                           unfinished=ath.unfinished(meet) if meet else [])


@sport_events_bp.route('/athletics/<event_id>/setup', methods=['POST'])
@login_required
def athletics_setup(event_id):
    import services_athletics as ath
    event = _staff(event_id, 'edit_event')
    try:
        meet = ath.setup(ath.people_from(_registrations(event_id)), ath.parse_disciplines(request.form.get('events')),
                         event.get('athletics'))
    except ath.AthleticsError as exc:
        flash(str(exc), "warning")
        return _a_back(event_id)
    _a_save(event_id, meet)
    log_action(db, "ATHLETICS_SETUP", f"{session.get('user_id')} set up {len(meet['disciplines'])} events for {event_id}")
    flash(f"{len(meet['disciplines'])} events set up for {len(meet['people'])} athletes.", "success")
    return _a_back(event_id)


def _a_change(event_id, disc_id, change, permissions=('edit_event',), message=''):
    import services_athletics as ath
    event = _staff(event_id, *permissions)
    try:
        meet = change(event.get('athletics') or {})
    except ath.AthleticsError as exc:
        flash(str(exc), "warning")
        return _a_back(event_id, disc_id)
    _a_save(event_id, meet)
    if message:
        flash(message, "success")
    return _a_back(event_id, disc_id)


@sport_events_bp.route('/athletics/<event_id>/<disc_id>/settings', methods=['POST'])
@login_required
def athletics_settings(event_id, disc_id):
    import services_athletics as ath
    entrants = request.form.getlist('entrant') if request.form.get('set_entrants') == 'yes' else None
    return _a_change(event_id, disc_id, lambda m: ath.settings(
        m, disc_id, request.form.get('lanes'), request.form.get('advance_place'), request.form.get('advance_time'),
        entrants), message="Event settings saved.")


@sport_events_bp.route('/athletics/<event_id>/<disc_id>/draw', methods=['POST'])
@login_required
def athletics_draw(event_id, disc_id):
    import services_athletics as ath
    return _a_change(event_id, disc_id, lambda m: ath.draw(m, disc_id), message="Drawn.")


@sport_events_bp.route('/athletics/<event_id>/<disc_id>/final', methods=['POST'])
@login_required
def athletics_final(event_id, disc_id):
    import services_athletics as ath
    return _a_change(event_id, disc_id, lambda m: ath.make_final(m, disc_id),
                     message="The final is drawn from the heats: Q by place, q by time.")


@sport_events_bp.route('/athletics/<event_id>/<disc_id>/<int:round_index>/<int:heat_no>/marks', methods=['POST'])
@login_required
def athletics_marks(event_id, disc_id, round_index, heat_no):
    import services_athletics as ath
    ids = request.form.getlist('athlete')
    marks = {x: (request.form.get(f'mark_{x}', ''), request.form.get(f'status_{x}', '')) for x in ids}

    def change(m):
        out = ath.record_marks(m, disc_id, round_index, heat_no, marks)
        d = ath.find(out, disc_id)
        log_action(db, "ATHLETICS_MARKS", f"{session.get('user_id')} entered {d['name']} round {round_index + 1} "
                   f"heat {heat_no} of {event_id}")
        return out
    return _a_change(event_id, disc_id, change, permissions=('edit_event', 'manage_registrations'),
                     message="Marks saved.")


@sport_events_bp.route('/athletics/<event_id>/certificates', methods=['POST'])
@login_required
def athletics_certificates(event_id):
    """A merit certificate for every medal winner, naming the events they won (UPG-346)."""
    import services_athletics as ath
    import services_certificates as certs
    event = _staff(event_id, 'issue_certificates')
    meet = event.get('athletics') or {}
    waiting = ath.unfinished(meet)
    if waiting or not meet.get('disciplines'):
        flash("Enter every final first: a winner's certificate names all their medals. "
              f"Still open: {', '.join(waiting) or 'the meet is not set up'}.", "warning")
        return _a_back(event_id, 'medals')
    try:
        issued, had = certs.award_entries(db, event_id, ath.medal_wording(meet), 'merit', session.get('user_id', ''))
    except certs.CertificateError as exc:
        flash(str(exc), "warning")
        return _a_back(event_id, 'medals')
    flash(f"{issued} medal certificate(s) issued and emailed" + (f", {had} already had one." if had else "."), "success")
    return _a_back(event_id, 'medals')


@sport_events_bp.route('/athletics/results/<event_id>')
def athletics_results(event_id):
    """Public results, heats, finals and the medal table (no login)."""
    import services_athletics as ath
    event = _public_event(event_id)
    meet = event.get('athletics') or {}
    live = any(ath.progress(d) in ('Heats', 'Final') for d in meet.get('disciplines') or [])
    return render_template('public/athletics_results.html', event=event, meet=meet, ath=ath,
                           people=meet.get('people') or {}, medals=ath.medal_table(meet) if meet else [], live=live)


# ── Chess ──────────────────────────────────────────────────────────────────

def _c_back(event_id, anchor=''):
    return redirect(f'/chess/{event_id}' + (f'#{anchor}' if anchor else ''))


def _c_save(event_id, chess):
    db.collection('events').document(event_id).update({'chess': chess})


@sport_events_bp.route('/chess/<event_id>')
@login_required
def chess(event_id):
    import services_athletics as ath
    import services_chess
    event = _staff(event_id, 'edit_event', 'manage_registrations')
    c = event.get('chess') or {}
    regs = _registrations(event_id)
    return render_template('spoc/chess.html', event=event, c=c, chess=services_chess,
                           names={p['id']: p['name'] for p in c.get('players') or []},
                           table=services_chess.standings(c) if c else [],
                           registered=len(regs), suggested=services_chess.suggested_rounds(len(regs)),
                           people=ath.people_from(regs), can_setup=_can(event, 'edit_event'))


@sport_events_bp.route('/chess/<event_id>/setup', methods=['POST'])
@login_required
def chess_setup(event_id):
    import services_athletics as ath
    import services_chess
    event = _staff(event_id, 'edit_event')
    if (event.get('chess') or {}).get('rounds') and request.form.get('confirm_replace') != 'yes':
        flash("Rounds have been paired. Tick the box to start again and lose them.", "warning")
        return _c_back(event_id)
    people = ath.people_from(_registrations(event_id))
    order = request.form.get('seeding', '').split(',') if request.form.get('seeding') else list(people)
    players = [{'id': x, 'name': people[x]['name'], 'team': people[x]['team']} for x in order if x in people]
    try:
        c = services_chess.setup(players, int(request.form.get('rounds') or 0))
    except (services_chess.ChessError, ValueError) as exc:
        flash(str(exc), "warning")
        return _c_back(event_id)
    _c_save(event_id, c)
    log_action(db, "CHESS_SETUP", f"{session.get('user_id')} set up a {c['rounds_planned']}-round Swiss of "
               f"{len(c['players'])} players for {event_id}")
    flash(f"{len(c['players'])} players, {c['rounds_planned']} rounds. Pair round 1 when they're seated.", "success")
    return _c_back(event_id)


@sport_events_bp.route('/chess/<event_id>/pair', methods=['POST'])
@login_required
def chess_pair(event_id):
    import services_chess
    event = _staff(event_id, 'edit_event', 'manage_registrations')
    try:
        c = services_chess.pair_next(event.get('chess') or {'players': [], 'rounds': [], 'rounds_planned': 0})
    except services_chess.ChessError as exc:
        flash(str(exc), "warning")
        return _c_back(event_id)
    _c_save(event_id, c)
    flash(f"Round {len(c['rounds'])} is paired.", "success")
    return _c_back(event_id, f"round-{len(c['rounds'])}")


@sport_events_bp.route('/chess/<event_id>/result', methods=['POST'])
@login_required
def chess_result(event_id):
    import services_chess
    event = _staff(event_id, 'edit_event', 'manage_registrations')
    rnd = request.form.get('round', '0')
    try:
        c = event.get('chess') or {}
        for key in request.form:
            if key.startswith('board_'):
                c = services_chess.record(c, rnd, key[6:], request.form.get(key, ''))
    except services_chess.ChessError as exc:
        flash(str(exc), "warning")
        return _c_back(event_id, f'round-{rnd}')
    _c_save(event_id, c)
    log_action(db, "CHESS_RESULTS", f"{session.get('user_id')} entered round {rnd} of {event_id}")
    flash(f"Round {rnd} results saved.", "success")
    return _c_back(event_id, f'round-{rnd}')


@sport_events_bp.route('/chess/standings/<event_id>')
def chess_standings(event_id):
    """Public pairings and standings (no login)."""
    import services_chess
    event = _public_event(event_id)
    c = event.get('chess') or {}
    return render_template('public/chess_standings.html', event=event, c=c, chess=services_chess,
                           names={p['id']: p['name'] for p in c.get('players') or []},
                           table=services_chess.standings(c) if c else [],
                           live=bool(c.get('rounds')) and not services_chess.finished(c))
