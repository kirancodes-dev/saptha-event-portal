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


def _certs_out_of_date(event_id, event):
    """The certificates a corrected result left wrong, for whoever may put them right (UPG-750)."""
    if not _can(event, 'issue_certificates'):
        return []
    import services_certificate_changes as changes
    return changes.out_of_date(db, event_id, event)


def _registrations(event_id):
    """[(id, registration)] confirmed, in registration order (as the tournament takes teams)."""
    import services_sports
    keep = {t['id'] for t in services_sports.confirmed_teams(db, event_id)}
    regs = [(d.id, d.to_dict() or {}) for d in db.collection('registrations').where('event_id', '==', event_id).stream()]
    return [(rid, r) for rid, r in sorted(regs, key=lambda x: str(x[1].get('registered_at') or '')) if rid in keep]


def _change(event_id, key, fn):
    """Apply fn to the event's saved 'athletics' or 'chess' and save it, one
    change at a time: two officials saving together both count (UPG-733)."""
    import services_sports
    with services_sports.one_at_a_time(event_id):
        ref = db.collection('events').document(event_id)
        value = fn((ref.get().to_dict() or {}).get(key) or {})
        ref.update({key: value})
    return value


def _what_changed(typed, was, saved):
    """What one person's form does to a box: 'keep' what is saved when they left it
    alone, 'set' it, or 'clash' when somebody else changed it while their page was
    open (UPG-733). `was` is what the box held when the page was made, or None."""
    if was is None:
        return 'set'
    if typed in (was, saved):
        return 'keep'
    return 'set' if saved == was else 'clash'


def _kept(name, saved):
    """Told to the person whose change was not taken."""
    stays = f"{saved} is kept" if saved else "it stays empty"
    return (f"{name}: {stays}. It was entered by someone else while this page was open. "
            "Change it now if it's wrong.")


# ── Athletics ──────────────────────────────────────────────────────────────

def _a_back(event_id, anchor=''):
    return redirect(f'/athletics/{event_id}' + (f'#{anchor}' if anchor else ''))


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
                           unfinished=ath.unfinished(meet) if meet else [],
                           certs_out_of_date=_certs_out_of_date(event_id, event) if meet else [])


@sport_events_bp.route('/athletics/<event_id>/setup', methods=['POST'])
@login_required
def athletics_setup(event_id):
    import services_athletics as ath
    from services_sports import TournamentError
    _staff(event_id, 'edit_event')
    people = ath.people_from(_registrations(event_id))
    try:
        meet = _change(event_id, 'athletics',
                       lambda m: ath.setup(people, ath.parse_disciplines(request.form.get('events')), m))
    except (ath.AthleticsError, TournamentError) as exc:
        flash(str(exc), "warning")
        return _a_back(event_id)
    log_action(db, "ATHLETICS_SETUP", f"{session.get('user_id')} set up {len(meet['disciplines'])} events for {event_id}")
    flash(f"{len(meet['disciplines'])} events set up for {len(meet['people'])} athletes.", "success")
    return _a_back(event_id)


def _a_change(event_id, disc_id, change, permissions=('edit_event',), message=''):
    import services_athletics as ath
    from services_sports import TournamentError
    _staff(event_id, *permissions)
    try:
        _change(event_id, 'athletics', change)
    except (ath.AthleticsError, TournamentError) as exc:
        flash(str(exc), "warning")
        return _a_back(event_id, disc_id)
    if message:
        flash(message, "success")
    return _a_back(event_id, disc_id)


@sport_events_bp.route('/athletics/<event_id>/<disc_id>/settings', methods=['POST'])
@login_required
def athletics_settings(event_id, disc_id):
    import services_athletics as ath
    entrants = request.form.getlist('entrant') if request.form.get('set_entrants') == 'yes' else None
    notes = []

    def change(m):
        out, note = ath.follow_heats(ath.settings(
            m, disc_id, request.form.get('lanes'), request.form.get('advance_place'), request.form.get('advance_time'),
            entrants), disc_id)                # the final follows who goes through (UPG-729)
        notes.append(note)
        return out
    page = _a_change(event_id, disc_id, change, message="Event settings saved.")
    for note in filter(None, notes):
        flash(note, "info")
    return page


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
    marks = {x: (request.form.get(f'mark_{x}', '').strip(), request.form.get(f'status_{x}', '')) for x in ids}
    before = {x: (request.form[f'was_mark_{x}'], request.form.get(f'was_status_{x}', ''))
              for x in ids if f'was_mark_{x}' in request.form}
    notes, clashes = [], []

    def change(m):
        d = ath.find(m, disc_id)
        saved = {e['id']: ath.typed_as(e, d['kind']) for r in d['rounds'][round_index:round_index + 1]
                 for h in r['heats'] if h['no'] == heat_no for e in h['entries']}
        does = {x: _what_changed(marks[x], before.get(x), saved.get(x)) for x in ids}
        clashes.extend(_kept(m['people'].get(x, {}).get('name', 'This athlete'), ' '.join(filter(None, saved[x])))
                       for x in ids if does[x] == 'clash')
        out = ath.record_marks(m, disc_id, round_index, heat_no, {x: marks[x] for x in ids if does[x] == 'set'})
        d = ath.find(out, disc_id)
        if d['rounds'][round_index]['stage'] == 'heats':
            out, note = ath.follow_heats(out, disc_id)          # the final is still the heats' (UPG-702)
            notes.append(note)
        log_action(db, "ATHLETICS_MARKS", f"{session.get('user_id')} entered {d['name']} round {round_index + 1} "
                   f"heat {heat_no} of {event_id}")
        return out
    page = _a_change(event_id, disc_id, change, permissions=('edit_event', 'manage_registrations'),
                     message="Marks saved.")
    for note in filter(None, notes):
        flash(note, "info")
    for clash in clashes:
        flash(clash, "warning")
    return page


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
        issued, had = certs.award_medals(db, event_id, ath.medal_wording(meet), session.get('user_id', ''))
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
                           people=ath.people_from(regs), can_setup=_can(event, 'edit_event'),
                           certs_out_of_date=_certs_out_of_date(event_id, event) if c else [])


@sport_events_bp.route('/chess/<event_id>/setup', methods=['POST'])
@login_required
def chess_setup(event_id):
    import services_athletics as ath
    import services_chess
    from services_sports import TournamentError
    _staff(event_id, 'edit_event')
    people = ath.people_from(_registrations(event_id))
    order = request.form.get('seeding', '').split(',') if request.form.get('seeding') else list(people)
    players = [{'id': x, 'name': people[x]['name'], 'team': people[x]['team']} for x in order if x in people]

    def change(now):
        if now.get('rounds') and request.form.get('confirm_replace') != 'yes':
            raise services_chess.ChessError("Rounds have been paired. Tick the box to start again and lose them.")
        return services_chess.setup(players, int(request.form.get('rounds') or 0))
    try:
        c = _change(event_id, 'chess', change)
    except (services_chess.ChessError, TournamentError, ValueError) as exc:
        flash(str(exc), "warning")
        return _c_back(event_id)
    log_action(db, "CHESS_SETUP", f"{session.get('user_id')} set up a {c['rounds_planned']}-round Swiss of "
               f"{len(c['players'])} players for {event_id}")
    flash(f"{len(c['players'])} players, {c['rounds_planned']} rounds. Pair round 1 when they're seated.", "success")
    return _c_back(event_id)


@sport_events_bp.route('/chess/<event_id>/pair', methods=['POST'])
@login_required
def chess_pair(event_id):
    import services_chess
    from services_sports import TournamentError
    _staff(event_id, 'edit_event', 'manage_registrations')
    try:
        c = _change(event_id, 'chess', lambda now: services_chess.pair_next(
            now or {'players': [], 'rounds': [], 'rounds_planned': 0}))
    except (services_chess.ChessError, TournamentError) as exc:
        flash(str(exc), "warning")
        return _c_back(event_id)
    flash(f"Round {len(c['rounds'])} is paired." + (" There was no way left without a second meeting of some players."
                                                    if services_chess.met_before(c) else ""), "success")
    return _c_back(event_id, f"round-{len(c['rounds'])}")


@sport_events_bp.route('/chess/<event_id>/player', methods=['POST'])
@login_required
def chess_player(event_id):
    """Take a player out of the next rounds, or let them back in (UPG-744)."""
    import services_chess
    from services_sports import TournamentError
    _staff(event_id, 'edit_event', 'manage_registrations')
    pid, back = request.form.get('player', ''), request.form.get('back') == '1'
    try:
        c = _change(event_id, 'chess', lambda now: services_chess.withdraw(now, pid, back))
    except (services_chess.ChessError, TournamentError) as exc:
        flash(str(exc), "warning")
        return _c_back(event_id)
    name = next(p['name'] for p in c['players'] if p['id'] == pid)
    log_action(db, "CHESS_PLAYER", f"{session.get('user_id')} {'let' if back else 'took'} {name} "
               f"{'back into' if back else 'out of'} {event_id}")
    if back:
        flash(f"{name} is back and is paired from the next round on.", "success")
    else:
        now_playing = bool(c['rounds']) and any(pid in (g['white'], g.get('black')) and g.get('black') and not g.get('result')
                                                for g in c['rounds'][-1]['pairings'])
        flash(f"{name} has withdrawn: no more rounds, and their points stay."
              + (" Enter the result of the game they are in; if they left it, the other player wins."
                 if now_playing else ""), "success")
    return _c_back(event_id, 'who-plays' if c['rounds'] else 'players')


@sport_events_bp.route('/chess/<event_id>/result', methods=['POST'])
@login_required
def chess_result(event_id):
    import services_chess
    from services_sports import TournamentError
    event = _staff(event_id, 'edit_event', 'manage_registrations')
    rnd = request.form.get('round', '0')
    clashes = []
    fix = request.form.get('fix_board')          # one result of an earlier round, corrected (UPG-744)

    def change(c):
        if fix is not None:
            return services_chess.record(c, rnd, fix, request.form.get('fix_result', ''))
        saved = {str(g['board']): g.get('result') or '' for r in c.get('rounds') or [] if str(r['no']) == rnd
                 for g in r['pairings']}
        for board in [key[6:] for key in request.form if key.startswith('board_')]:
            typed = request.form.get(f'board_{board}', '')
            does = _what_changed(typed, request.form.get(f'was_board_{board}'), saved.get(board))
            if does == 'set':
                c = services_chess.record(c, rnd, board, typed)
            elif does == 'clash':
                clashes.append(_kept(f'Board {board}', saved.get(board)))
        return c
    try:
        _change(event_id, 'chess', change)
    except (services_chess.ChessError, TournamentError) as exc:
        flash(str(exc), "warning")
        return _c_back(event_id, f'round-{rnd}')
    if fix is not None:
        log_action(db, "CHESS_RESULTS", f"{session.get('user_id')} corrected round {rnd}, board {fix} of {event_id} "
                   f"to {request.form.get('fix_result', '')}")
        flash(f"Round {rnd}, board {fix} is corrected. The table follows; the rounds already paired stay as they are.",
              "success")
    else:
        log_action(db, "CHESS_RESULTS", f"{session.get('user_id')} entered round {rnd} of {event_id}")
        flash(f"Round {rnd} results saved.", "success")
    if event.get('results_published'):          # the places everyone sees follow (UPG-742)
        import services_leaderboard
        if services_leaderboard.save_places(db, event_id):
            flash("The published places changed with it.", "info")
    for clash in clashes:
        flash(clash, "warning")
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
