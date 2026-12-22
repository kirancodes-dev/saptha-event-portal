"""
routes_sports.py — running a sports tournament (UPG-13, UPG-589 to UPG-593)

/tournament/<event_id> is the staff page: the SPOC (whoever may edit the event)
generates the fixtures from the confirmed teams, for the event's sport, as a
knockout, a league or groups then a knockout, with its table points; sets
dates, times and courts by hand or all at once; and draws the knockout after
the groups. The SPOC or an assigned coordinator (whoever may manage the
event's registrations) enters each result (each set's score in volleyball),
scores a sets match point by point from the court
(/tournament/<event_id>/match/<match_id>/score) and keeps each team's
player list (jersey numbers, captain, liberos).

The public fixtures page and the event page show fixtures, live scores,
results and tables, no login needed (templates/includes/tournament.html); the
fixtures page refreshes itself while a match is live.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session

from models import db
from utils import log_action, login_required

sports_bp = Blueprint('sports', __name__, url_prefix='/tournament')

FORMAT_FROM_WIZARD = {'Knockout': 'knockout', 'League': 'league', 'League then knockout': 'groups'}


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=event_id)


def _allowed(event, *permissions):
    from services_permission import can
    return any(can(session, p, event, db=db) for p in permissions)


def _int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _save(event_id, t):
    db.collection('events').document(event_id).update({'tournament': t})


def _back(event_id, anchor=''):
    return redirect(f'/tournament/{event_id}' + (f'#{anchor}' if anchor else ''))


def _defaults(event):
    """What the generate form starts with: the sport and format the wizard saved."""
    import services_sport_rules
    details = event.get('details') or {}
    sport = details.get('sport_other') if details.get('sport') == 'Other' else details.get('sport')
    return {'sport': services_sport_rules.sport_key(sport),
            'format': FORMAT_FROM_WIZARD.get(details.get('format'), 'knockout')}


@sports_bp.route('/<event_id>')
@login_required
def manage(event_id):
    import services_sport_rules
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'manage_registrations'):
        abort(403)
    t = event.get('tournament') or {}
    rules = services_sports.rules_of(t) if t else services_sport_rules.rules_for(_defaults(event)['sport'])
    return render_template('spoc/tournament.html', event=event, t=t, rules=rules,
                           teams=services_sports.confirmed_teams(db, event_id),
                           names=services_sports.names(t),
                           table=services_sports.standings(t) if t and t.get('format') == 'league' else [],
                           group_tables=services_sports.group_tables(t) if t.get('format') == 'groups' else [],
                           group_done=services_sports.group_stage_done(t) if t else False,
                           champion=services_sports.champion(t) if t else None,
                           podium=services_sports.podium(t) if t else {},
                           roster_problems=services_sports.roster_problems(t) if t else {},
                           players=services_sports.registered_players(db, event_id) if t else {},
                           sports=services_sport_rules.choices(), profiles=services_sport_rules.PROFILES,
                           formats=services_sports.FORMAT_NAMES, defaults=_defaults(event),
                           can_generate=_allowed(event, 'edit_event'))


@sports_bp.route('/<event_id>/generate', methods=['POST'])
@login_required
def generate(event_id):
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event'):
        abort(403)
    if event.get('tournament') and request.form.get('confirm_replace') != 'yes':
        flash("Fixtures exist already. Tick the box to replace them and their results.", "warning")
        return _back(event_id)
    points = {k: _int(request.form.get(f'points_{k}'), services_sports.DEFAULT_POINTS[k])
              for k in ('win', 'draw', 'loss')}
    choices = {k: request.form.get(k) for k in ('best_of', 'set_points', 'decider_points', 'cap', 'points_system',
                                                   'overs', 'wickets')
               if request.form.get(k) not in (None, '')}
    sport = request.form.get('sport') or _defaults(event)['sport']
    try:
        t = services_sports.generate(services_sports.confirmed_teams(db, event_id),
                                     request.form.get('format', ''), points, sport=sport, rule_choices=choices,
                                     groups=_int(request.form.get('groups'), 2),
                                     advance=_int(request.form.get('advance'), 2),
                                     third_place=request.form.get('third_place') == 'yes')
    except services_sports.TournamentError as exc:
        flash(str(exc), "warning")
        return _back(event_id)
    old = event.get('tournament') or {}
    if old.get('rosters'):              # player lists outlive a new draw for the same teams
        ids = {x['id'] for x in t['teams']}
        t['rosters'] = {k: v for k, v in old['rosters'].items() if k in ids}
    _save(event_id, t)
    log_action(db, "TOURNAMENT_GENERATED",
               f"{session.get('user_id')} generated a {t['format']} {t['sport']} tournament of "
               f"{len(t['teams'])} teams for {event_id}")
    flash(f"{len(t['matches'])} matches generated for {len(t['teams'])} teams.", "success")
    return _back(event_id)


def _sets_from_form():
    import services_sport_rules
    pairs = [(request.form.get(f'set{i}_home'), request.form.get(f'set{i}_away')) for i in range(1, 6)]
    return services_sport_rules.parse_sets(pairs)


@sports_bp.route('/<event_id>/match/<match_id>/result', methods=['POST'])
@login_required
def result(event_id, match_id):
    import services_sport_rules
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'manage_registrations'):
        abort(403)
    t = event.get('tournament') or {}
    live = request.form.get('live') == 'yes'
    try:
        sets = _sets_from_form() if services_sports.is_sets(t) else None
        t = services_sports.record_result(t, match_id,
                                          _int(request.form.get('home_score'), -1),
                                          _int(request.form.get('away_score'), -1),
                                          request.form.get('winner', ''), sets=sets, live=live)
    except (services_sports.TournamentError, services_sport_rules.RulesError) as exc:
        flash(str(exc), "warning")
        return _back(event_id, match_id)
    _save(event_id, t)
    m = services_sports._find(t['matches'], match_id)
    detail = (', '.join(f"{s['home']}-{s['away']}" for s in m.get('sets') or [])
              or f"{m.get('home_score')}-{m.get('away_score')}")
    log_action(db, "MATCH_RESULT", f"{session.get('user_id')} entered {match_id} of {event_id}: {detail}")
    flash("Live score saved." if m['status'] == 'live' else "Result saved.", "success")
    return _back(event_id, match_id)


@sports_bp.route('/<event_id>/match/<match_id>/score')
@login_required
def scorer(event_id, match_id):
    """The courtside scorer: big buttons for each rally point (sets sports)."""
    import services_sport_rules
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'manage_registrations'):
        abort(403)
    t = event.get('tournament') or {}
    try:
        m = services_sports._find(t.get('matches') or [], match_id)
    except services_sports.TournamentError:
        abort(404)
    rules = services_sports.rules_of(t)
    if rules['kind'] != 'sets':        # every other sport has its own live scorer (UPG-613, UPG-614)
        return redirect(f'/tournament/{event_id}/match/{match_id}/live')
    sets = m.get('sets') or []
    state = services_sport_rules.live_state(rules, sets)
    playing = state['current'] is not None
    current = sets[-1] if playing else {'home': 0, 'away': 0}
    set_no = (state['current'] if playing else len(sets)) + 1
    target = services_sport_rules.target(rules, set_no - 1) if set_no <= rules['best_of'] else None
    return render_template('spoc/tournament_scorer.html', event=event, t=t, m=m, rules=rules, state=state,
                           current=current, set_no=set_no, target=target, names=services_sports.names(t),
                           finished=[s for s in (sets[:-1] if playing else sets)])


@sports_bp.route('/<event_id>/match/<match_id>/point', methods=['POST'])
@login_required
def point(event_id, match_id):
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'manage_registrations'):
        abort(403)
    try:
        t = services_sports.score_point(event.get('tournament') or {}, match_id, request.form.get('side', ''),
                                        undo=request.form.get('undo') == 'yes')
    except services_sports.TournamentError as exc:
        flash(str(exc), "warning")
        return redirect(f'/tournament/{event_id}/match/{match_id}/score')
    _save(event_id, t)
    m = services_sports._find(t['matches'], match_id)
    if m['status'] == 'played':
        log_action(db, "MATCH_RESULT", f"{session.get('user_id')} finished {match_id} of {event_id} live: "
                   + ', '.join(f"{s['home']}-{s['away']}" for s in m['sets']))
        winner = services_sports.names(t).get(m['winner'], m['winner'])
        flash(f"Match over: {winner} win {max(m['home_score'], m['away_score'])}-"
              f"{min(m['home_score'], m['away_score'])}.", "success")
    return redirect(f'/tournament/{event_id}/match/{match_id}/score')


@sports_bp.route('/<event_id>/match/<match_id>/schedule', methods=['POST'])
@login_required
def schedule(event_id, match_id):
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event'):
        abort(403)
    try:
        t = services_sports.update_schedule(event.get('tournament') or {}, match_id, request.form.get('date', ''),
                                            request.form.get('time', ''), request.form.get('venue', ''))
    except services_sports.TournamentError as exc:
        flash(str(exc), "warning")
        return _back(event_id)
    _save(event_id, t)
    flash("Schedule saved.", "success")
    return _back(event_id, match_id)


@sports_bp.route('/<event_id>/auto-schedule', methods=['POST'])
@login_required
def auto_schedule(event_id):
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event'):
        abort(403)
    courts = (request.form.get('courts') or '').replace(',', '\n').splitlines()
    try:
        t = services_sports.auto_schedule(event.get('tournament') or {}, request.form.get('date', ''),
                                          request.form.get('start', ''), _int(request.form.get('minutes')),
                                          courts)
    except services_sports.TournamentError as exc:
        flash(str(exc), "warning")
        return _back(event_id)
    _save(event_id, t)
    n = len(t['schedule']['courts'])
    flash(f"Every match still to play now has a time and a court ({n} court{'s' if n != 1 else ''}).", "success")
    return _back(event_id)


@sports_bp.route('/<event_id>/knockout', methods=['POST'])
@login_required
def knockout(event_id):
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event'):
        abort(403)
    try:
        t = services_sports.make_knockout(event.get('tournament') or {})
    except services_sports.TournamentError as exc:
        flash(str(exc), "warning")
        return _back(event_id)
    _save(event_id, t)
    log_action(db, "TOURNAMENT_KNOCKOUT", f"{session.get('user_id')} drew the knockout of {event_id}")
    flash("The knockout is drawn from the group tables.", "success")
    return _back(event_id, 'knockout')


@sports_bp.route('/<event_id>/roster/<team_id>', methods=['POST'])
@login_required
def roster(event_id, team_id):
    import services_sports
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'manage_registrations'):
        abort(403)
    players = services_sports.roster_from_form(request.form.getlist('player_name'),
                                               request.form.getlist('player_number'),
                                               request.form.get('captain', ''), request.form.getlist('libero'))
    try:
        t, problems = services_sports.set_roster(event.get('tournament') or {}, team_id, players)
    except services_sports.TournamentError as exc:
        flash(str(exc), "warning")
        return _back(event_id)
    _save(event_id, t)
    team = services_sports.names(t).get(team_id, team_id)
    if problems:
        flash(f"Players saved for {team}. Still to fix: " + ' '.join(problems), "warning")
    else:
        flash(f"Players saved for {team}.", "success")
    return _back(event_id, f'roster-{team_id}')


@sports_bp.route('/fixtures/<event_id>')
def fixtures(event_id):
    """Public fixtures, live scores, results and tables — no login required (UPG-13, UPG-592)."""
    import services_sports
    event = _event(event_id)
    t = event.get('tournament') or {}
    return render_template(
        'public/tournament_fixtures.html',
        event=event,
        t=t,
        names=services_sports.names(t) if t else {},
        table=services_sports.standings(t) if t and t.get('format') == 'league' else [],
        group_tables=services_sports.group_tables(t) if t.get('format') == 'groups' else [],
        champion=services_sports.champion(t) if t else None,
        podium=services_sports.podium(t) if t else {},
        live=bool(services_sports.live_matches(t)) if t else False,
    )
