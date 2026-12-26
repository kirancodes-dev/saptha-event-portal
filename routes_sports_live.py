"""
routes_sports_live.py — live scoring from the ground for every sport that
isn't scored in sets (UPG-613), and cricket's results and ball-by-ball scorer
(UPG-614).

/tournament/<event>/match/<match>/live is the scorer for the SPOC and the
event's assigned coordinators (whoever may manage its registrations): big
buttons that work on a phone with no script. Goals and points sports get +1
(and +2, +3 where the sport scores so: basketball), Undo and End match; cricket gets the toss, 0 1 2 3 4 6, wicket, wide, no-ball, Undo and
End innings, and works out overs, the target and the result by itself.
Every tap is saved at once and shows on the public fixtures page.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session

from models import db
from utils import log_action, login_required

sports_live_bp = Blueprint('sports_live', __name__, url_prefix='/tournament')


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=event_id)


def _staff_event(event_id):
    from services_permission import can
    event = _event(event_id)
    if not any(can(session, p, event, db=db) for p in ('edit_event', 'manage_registrations')):
        abort(403)
    return event


def _live_url(event_id, match_id):
    return f'/tournament/{event_id}/match/{match_id}/live'


def _score_url(event_id, match_id):
    """Cricket's page opens at the score, so a phone needs no scrolling between balls (UPG-677)."""
    return _live_url(event_id, match_id) + '#score'


def _apply(event_id, match_id, change, back=None, typed=False):
    """Run `change(tournament)` on the tournament as saved now, under its lock (UPG-354:
    two taps at once both count), and go back to the scorer; a refused tap is explained.
    `typed`: a refused result form keeps what was typed (UPG-728)."""
    import services_sports
    _staff_event(event_id)
    notes = []
    try:
        t = services_sports.change(db, event_id, lambda cur, _event: change(cur), notes)
    except services_sports.TournamentError as exc:
        flash(str(exc), "warning")
        if typed:
            from routes_sports import keep_typed
            keep_typed(event_id, match_id, exc)
        return redirect(back or _live_url(event_id, match_id))
    for note in notes:                         # the knockout was drawn again (UPG-688)
        flash(note, "info")
    m = services_sports._find(t['matches'], match_id)
    if m.get('status') == 'played':
        names = services_sports.names(t)
        text = 'no result, the points are shared' if m.get('no_result') else (m.get('cricket') or {}).get('summary') or (
            f"{names.get(m['winner'], m['winner'])} win {m['home_score']}-{m['away_score']}"
            if m.get('winner') else f"Drawn {m['home_score']}-{m['away_score']}")
        log_action(db, "MATCH_RESULT", f"{session.get('user_id')} finished {match_id} of {event_id} live: {text}")
        flash(f"Match over: {text}.", "success")
    return redirect(back or _live_url(event_id, match_id))


@sports_live_bp.route('/<event_id>/match/<match_id>/live')
@login_required
def live(event_id, match_id):
    import services_sport_cricket
    import services_sport_live
    import services_sport_rules
    import services_sports
    event = _staff_event(event_id)
    t = event.get('tournament') or {}
    try:
        m = services_sports._find(t.get('matches') or [], match_id)
    except services_sports.TournamentError:
        abort(404)
    rules = services_sports.rules_of(t)
    if rules['kind'] == 'sets' or not t.get('rules'):      # sets sports, and kabaddi, have their own scorers
        return redirect(f'/tournament/{event_id}/match/{match_id}/score')
    names = services_sports.names(t)
    knockout = services_sports.knockout_match(t, m)
    if services_sport_rules.is_cricket(rules):
        c = m.get('cricket') or {}
        state = services_sport_cricket.replay(rules, c['first'], c.get('log') or []) if c.get('first') else None
        recent = [e for e in (c.get('log') or []) if not e.get('end')][-12:]
        return render_template('spoc/tournament_cricket.html', event=event, t=t, m=m, rules=rules, c=c,
                               state=state, names=names, knockout=knockout, recent=recent,
                               show_overs=services_sport_cricket.show_overs, other=services_sport_cricket.other)
    return render_template('spoc/tournament_live.html', event=event, t=t, m=m, rules=rules, names=names,
                           steps=services_sport_rules.increments(rules), knockout=knockout,
                           taps=services_sport_live.taps(m))


# ── Goals and points sports ─────────────────────────────────────────────────

@sports_live_bp.route('/<event_id>/match/<match_id>/live/add', methods=['POST'])
@login_required
def live_add(event_id, match_id):
    import services_sport_live
    return _apply(event_id, match_id, lambda t: services_sport_live.add(
        t, match_id, request.form.get('side', ''), request.form.get('n', '1')))


@sports_live_bp.route('/<event_id>/match/<match_id>/live/undo', methods=['POST'])
@login_required
def live_undo(event_id, match_id):
    import services_sport_live
    return _apply(event_id, match_id, lambda t: services_sport_live.undo(t, match_id))


@sports_live_bp.route('/<event_id>/match/<match_id>/live/finish', methods=['POST'])
@login_required
def live_finish(event_id, match_id):
    import services_sport_live
    return _apply(event_id, match_id, lambda t: services_sport_live.finish(t, match_id, request.form.get('winner', '')))


# ── Cricket ────────────────────────────────────────────────────────────────

@sports_live_bp.route('/<event_id>/match/<match_id>/cricket/start', methods=['POST'])
@login_required
def cricket_start(event_id, match_id):
    import services_sport_cricket
    return _apply(event_id, match_id, lambda t: services_sport_cricket.start(t, match_id, request.form.get('first', '')),
                  back=_score_url(event_id, match_id))


@sports_live_bp.route('/<event_id>/match/<match_id>/cricket/ball', methods=['POST'])
@login_required
def cricket_ball(event_id, match_id):
    import services_sport_cricket
    return _apply(event_id, match_id, lambda t: services_sport_cricket.ball(
        t, match_id, request.form.get('runs', '0'), request.form.get('extra', ''),
        request.form.get('wicket') == 'yes'), back=_score_url(event_id, match_id))


@sports_live_bp.route('/<event_id>/match/<match_id>/cricket/undo', methods=['POST'])
@login_required
def cricket_undo(event_id, match_id):
    import services_sport_cricket
    return _apply(event_id, match_id, lambda t: services_sport_cricket.undo(t, match_id),
                  back=_score_url(event_id, match_id))


@sports_live_bp.route('/<event_id>/match/<match_id>/cricket/end-innings', methods=['POST'])
@login_required
def cricket_end_innings(event_id, match_id):
    import services_sport_cricket
    return _apply(event_id, match_id, lambda t: services_sport_cricket.end_innings(t, match_id),
                  back=_score_url(event_id, match_id))


@sports_live_bp.route('/<event_id>/match/<match_id>/cricket/finish', methods=['POST'])
@login_required
def cricket_finish(event_id, match_id):
    import services_sport_cricket
    return _apply(event_id, match_id, lambda t: services_sport_cricket.finish_tie(
        t, match_id, request.form.get('winner', '')), back=_score_url(event_id, match_id))


@sports_live_bp.route('/<event_id>/match/<match_id>/cricket/no-result', methods=['POST'])
@login_required
def cricket_no_result(event_id, match_id):
    """Rain ended a league or group match for good: the points are shared (UPG-745)."""
    import services_sport_cricket
    return _apply(event_id, match_id, lambda t: services_sport_cricket.no_result(t, match_id),
                  back=f'/tournament/{event_id}#{match_id}')


@sports_live_bp.route('/<event_id>/match/<match_id>/cricket/result', methods=['POST'])
@login_required
def cricket_result(event_id, match_id):
    """The result form: each side's runs, wickets and overs, who batted first."""
    import services_sport_cricket as ck
    import services_sports

    def change(t):
        rules = services_sports.rules_of(t)
        if not rules.get('scoring') == 'cricket':
            raise services_sports.TournamentError("This tournament isn't cricket.")
        inns = {side: ck.innings(rules, request.form.get(f'{side}_runs'), request.form.get(f'{side}_wickets'),
                                 request.form.get(f'{side}_overs')) for side in ('home', 'away')}
        first = request.form.get('first', '')
        # Correcting a match whose first innings the scorer ended early: it stays ended (UPG-676)
        was = services_sports._find(t.get('matches') or [], match_id).get('cricket') or {}
        ended = ck.ended_early(was) and was.get('first') == first
        return ck.record(t, match_id, first, inns['home'], inns['away'], winner=request.form.get('winner', ''),
                         reduced=request.form.get('reduced') == 'yes', ended=ended)
    return _apply(event_id, match_id, change, back=f'/tournament/{event_id}#{match_id}', typed=True)
