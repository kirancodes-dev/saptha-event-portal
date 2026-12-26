"""
routes_cultural.py — running a cultural competition (UPG-598 to UPG-602).

/cultural/<event_id> is the stage manager. The SPOC (whoever may edit the
event) makes the running order (a draw of lots, registration order or by
hand) with each act's slot, sets the time penalty and names the special
awards. The SPOC or an assigned coordinator (whoever may manage the event's
registrations) runs the stage from backstage: on stage, done, no-show, and
moves acts up or down; the time on stage and any penalty are recorded.

/cultural/<event_id>/score-sheet is the judges' printable sheet, act by act in
running order with the event's criteria; judges assigned to the event and
staff may open it. /cultural/<event_id>/entry/<registration id> is where a
performer says what they perform. /cultural/lineup/<event_id> is the public
running order with who is on stage now and who is next (it refreshes itself
while the show is on), and the special awards once the organiser shows them.

For a show (a concert, a play) the acts are the performers the organiser types
on /cultural/<event_id>; the people who registered are its audience (UPG-692).
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session

from models import db
from utils import log_action, login_required

cultural_bp = Blueprint('cultural', __name__, url_prefix='/cultural')


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=event_id)


def _allowed(event, *permissions):
    from services_permission import can
    return any(can(session, p, event, db=db) for p in permissions)


def _save(event_id, stage):
    db.collection('events').document(event_id).update({'stage': stage})


def _back(event_id, anchor=''):
    return redirect(f'/cultural/{event_id}' + (f'#{anchor}' if anchor else ''))


def _set_penalty(event, reg_id, penalty):
    import services_cultural as sc
    if sc.is_show(event):   # its acts aren't registrations, and nobody marks them
        return
    db.collection('registrations').document(reg_id).update({'penalty': float(penalty or 0)})


def _not_checked_in(event, stage, people):
    """The acts the judges can't mark yet, because they see only entries that
    are checked in (routes_judge.judge_teams): backstage is told (UPG-696).
    None before the event's first day, when nobody can be checked in, nor where
    judges don't mark or don't need it."""
    import services_cultural as sc
    from routes_judge import finale_round, submission_round
    from services_event_tools import unticked
    from services_registration_state import checkin_window
    if (sc.is_show(event) or unticked(event, 'judging') or event.get('results_published')
            or checkin_window(event)['key'] == 'before' or finale_round(event) or submission_round(event)):
        return set()
    absent = {p['id'] for p in people if p['attendance'] != 'Present'}
    return {a['id'] for a in stage.get('acts') or [] if a['id'] in absent and a['status'] != 'no_show'}


@cultural_bp.route('/<event_id>')
@login_required
def manage(event_id):
    import services_cultural as sc
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'manage_registrations'):
        abort(403)
    stage = sc.stage_of(event)
    people = sc.acts_from(db, event)
    in_order = {a['id'] for a in stage.get('acts') or []}
    not_in_order = [p for p in people if p['id'] not in in_order]
    import services_event_tools
    judged = services_event_tools.judged(event) and not sc.is_show(event)
    return render_template('spoc/stage.html', event=event, judged=judged, stage=stage, sc=sc,
                           performers={p['id']: p for p in people},
                           not_in_order=not_in_order, show=sc.is_show(event),
                           show_names='\n'.join(p['name'] for p in (stage.get('acts') or []) + not_in_order),
                           missing=[a for a in stage.get('acts') or [] if a['id'] not in {p['id'] for p in people}],
                           not_checked_in=_not_checked_in(event, stage, people),
                           scanner=('/coordinator' if session.get('role') == 'EventCoordinator' else '/spoc')
                                   + f'/scan/{event_id}',
                           nn=sc.now_next(stage), limit=sc.time_limit_seconds(event),
                           discipline=sc.discipline(event),
                           can_setup=_allowed(event, 'edit_event'),
                           can_certify=_allowed(event, 'issue_certificates'))


@cultural_bp.route('/<event_id>/order', methods=['POST'])
@login_required
def make_order(event_id):
    import services_cultural as sc
    event = _event(event_id)
    if not _allowed(event, 'edit_event'):
        abort(403)
    if sc.is_show(event):
        return _show_order(event)
    old = event.get('stage') or {}
    if old.get('acts') and request.form.get('confirm_replace') != 'yes':
        flash("There is a running order already. Tick the box to replace it.", "warning")
        return _back(event_id, 'setup')
    if any(a.get('status') in ('on_stage', 'done') for a in old.get('acts') or []) \
            and request.form.get('confirm_replace') == 'yes' and request.form.get('confirm_started') != 'yes':
        flash("Some acts have performed already. Tick both boxes to start the order again.", "warning")
        return _back(event_id, 'setup')
    try:
        stage = sc.build(sc.performers(db, event_id), request.form.get('method', ''),
                         seed=request.form.get('seed', ''), date=request.form.get('date') or event.get('date') or '',
                         start=request.form.get('start', ''),
                         minutes=request.form.get('minutes') or (sc.time_limit_seconds(event) / 60 or 0),
                         changeover=request.form.get('changeover', 2), old=old)
    except sc.StageError as exc:
        flash(str(exc), "warning")
        return _back(event_id, 'setup')
    for a in old.get('acts') or []:            # a fresh order starts with no penalties
        if a.get('penalty'):
            _set_penalty(event, a['id'], 0)
    _save(event_id, stage)
    how = sc.ORDER_METHODS[stage['order_method']].lower()
    log_action(db, "STAGE_ORDER", f"{session.get('user_id')} made the running order of {event_id} by {how}"
                                  + (f" (draw {stage['seed']})" if stage.get('seed') else ''))
    flash(f"Running order made for {len(stage['acts'])} acts by {how}."
          + (f" Draw number {stage['seed']}: the same number always gives the same order." if stage.get('seed')
             else ''), "success")
    return _back(event_id, 'order')


def _show_order(event):
    """Save who performs at a show, in the order typed (UPG-692)."""
    import services_cultural as sc
    details = event.get('details') or {}
    try:
        text, stage = sc.show_order(event, request.form.get('performers', details.get('performers') or ''),
                                    date=request.form.get('date') or event.get('date') or '',
                                    start=request.form.get('start', ''), minutes=request.form.get('minutes', 0))
    except sc.StageError as exc:
        flash(str(exc), "warning")
        return _back(event['id'], 'setup')
    db.collection('events').document(event['id']).update({'details': dict(details, performers=text), 'stage': stage})
    log_action(db, "STAGE_ORDER", f"{session.get('user_id')} saved who performs at {event['id']}")
    n = len(stage['acts'])
    flash(f"Saved: {n} act{'' if n == 1 else 's'} in the running order.", "success")
    return _back(event['id'], 'order')


@cultural_bp.route('/<event_id>/times', methods=['POST'])
@login_required
def times(event_id):
    import services_cultural as sc
    event = _event(event_id)
    if not _allowed(event, 'edit_event'):
        abort(403)
    stage = sc.stage_of(event)
    if not stage.get('acts'):
        flash("Make the running order first.", "warning")
        return _back(event_id, 'setup')
    try:
        stage = sc.schedule(stage, date=request.form.get('date', ''), start=request.form.get('start', ''),
                            minutes=request.form.get('minutes', 0), changeover=request.form.get('changeover', 2))
    except sc.StageError as exc:
        flash(str(exc), "warning")
        return _back(event_id, 'setup')
    _save(event_id, stage)
    flash("Slots updated." if stage.get('start') else "Slots cleared.", "success")
    return _back(event_id, 'order')


@cultural_bp.route('/<event_id>/sync', methods=['POST'])
@login_required
def sync(event_id):
    import services_cultural as sc
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'manage_registrations'):
        abort(403)
    stage, added, removed = sc.sync(sc.stage_of(event), sc.acts_from(db, event))
    _save(event_id, stage)
    parts = []
    if added:
        parts.append(f"Added at the end: {', '.join(added)}.")
    if removed:
        parts.append(f"Taken out (cancelled): {', '.join(removed)}.")
    flash(' '.join(parts) or ("The running order has every performer." if sc.is_show(event) else
                              "The running order already matches the registrations."), "success")
    return _back(event_id, 'order')


@cultural_bp.route('/<event_id>/rules', methods=['POST'])
@login_required
def rules(event_id):
    import services_cultural as sc
    event = _event(event_id)
    if not _allowed(event, 'edit_event'):
        abort(403)
    stage = sc.set_rules(sc.stage_of(event), request.form.get('grace_seconds'),
                         request.form.get('penalty_per_minute'))
    _save(event_id, stage)
    flash("Time rules saved. They apply to acts that finish from now on.", "success")
    return _back(event_id, 'setup')


@cultural_bp.route('/<event_id>/act/<act_id>/<action>', methods=['POST'])
@login_required
def act(event_id, act_id, action):
    import services_cultural as sc
    event = _event(event_id)
    if action not in ('start', 'finish', 'no-show', 'reset', 'move'):
        abort(404)
    if not _allowed(event, 'edit_event', 'manage_registrations'):
        abort(403)
    stage = sc.stage_of(event)
    limit = sc.time_limit_seconds(event)
    who = session.get('user_id')
    try:
        if action == 'start':
            stage, finished = sc.start_act(stage, act_id, limit)
            if finished:
                _set_penalty(event, finished['id'], finished.get('penalty', 0))
            name = stage['acts'][sc.position_of(stage, act_id) - 1]['name']
            msg = f"{name} is on stage." + (f" {finished['name']} finished in "
                                            f"{sc.duration_text(finished['seconds'])}." if finished else '')
        elif action == 'finish':
            stage, done = sc.finish_act(stage, act_id, limit)
            _set_penalty(event, act_id, done.get('penalty', 0))
            msg = f"{done['name']} finished in {sc.duration_text(done['seconds'])}."
            if done.get('penalty'):
                msg += f" Over the time limit by {sc.duration_text(done['overrun'])}: {done['penalty']:g} points off."
        elif action == 'no-show':
            stage = sc.no_show(stage, act_id)
            _set_penalty(event, act_id, 0)
            msg = "Marked as a no-show."
        elif action == 'reset':
            stage = sc.reset(stage, act_id)
            _set_penalty(event, act_id, 0)
            msg = "Act set back to waiting."
        else:
            position = request.form.get('position', '')
            current = sc.position_of(stage, act_id) or 1
            target = {'up': current - 1, 'down': current + 1}.get(request.form.get('direction', ''))
            if target is None:
                try:
                    target = int(position)
                except ValueError:
                    raise sc.StageError("Enter the act's new place as a number.")
            stage = sc.move(stage, act_id, target)
            msg = "Running order updated."
    except sc.StageError as exc:
        flash(str(exc), "warning")
        return _back(event_id, f'act-{act_id}')
    _save(event_id, stage)
    log_action(db, "STAGE_ACT", f"{who} {action} {act_id} at {event_id}")
    flash(msg, "success")
    return _back(event_id, 'now' if action in ('start', 'finish') else f'act-{act_id}')


@cultural_bp.route('/<event_id>/awards', methods=['POST'])
@login_required
def awards(event_id):
    import services_cultural as sc
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'publish_results'):
        abort(403)
    stage = sc.stage_of(event)
    if request.form.get('show') in ('yes', 'no'):
        stage = dict(stage, awards_public=request.form.get('show') == 'yes')
        flash("Special awards are now on the public line-up." if stage['awards_public']
              else "Special awards are hidden from the public line-up.", "success")
    else:
        try:
            stage = sc.set_award(stage, request.form.get('title', ''), request.form.get('act', ''))
        except sc.StageError as exc:
            flash(str(exc), "warning")
            return _back(event_id, 'awards')
        flash("Award saved." if request.form.get('act') else "Award removed.", "success")
    _save(event_id, stage)
    return _back(event_id, 'awards')


@cultural_bp.route('/<event_id>/awards/certificates', methods=['POST'])
@login_required
def award_certificates(event_id):
    """Special-mention certificates, naming the award, for everyone on the act that won it."""
    import services_certificates as certs
    import services_cultural as sc
    event = _event(event_id)
    if not _allowed(event, 'issue_certificates'):
        abort(403)
    title = request.form.get('title', '')
    award = next((a for a in sc.awards_named(sc.stage_of(event)) if a['title'] == title), None)
    if award is None:
        flash("Choose an award that has been given.", "warning")
        return _back(event_id, 'awards')
    issued, had, problems = 0, 0, []
    for person in certs.registered_people(db, event_id):
        if person['reg_id'] != award['id']:
            continue
        try:
            cert = certs.award(db, event_id, person['person_key'], 'special_mention',
                               f"for {award['title']} in", session.get('user_id', ''), title=award['title'])
        except certs.CertificateError as exc:
            problems.append(str(exc))
            break
        if cert:
            issued += 1
        else:
            had += 1
    if problems:
        flash(problems[0], "warning")
    else:
        flash(f"{award['title']}: {issued} certificate(s) issued and emailed"
              + (f", {had} already had one." if had else "."), "success")
    return _back(event_id, 'awards')


@cultural_bp.route('/<event_id>/score-sheet')
@login_required
def score_sheet(event_id):
    import services_cultural as sc
    event = _event(event_id)
    if not _allowed(event, 'edit_event', 'manage_registrations', 'score'):
        abort(403)
    stage = sc.stage_of(event)
    people = {p['id']: p for p in sc.acts_from(db, event)}
    acts = [a for a in stage.get('acts') or [] if a['status'] != 'no_show'] or \
           [sc._act(p) for p in people.values()]
    criteria = sc.criteria(event, db)
    return render_template('spoc/stage_score_sheet.html', event=event, acts=acts, performers=people,
                           criteria=criteria, discipline=sc.discipline(event),
                           total=sum(top for _, top in criteria), limit=sc.time_limit_seconds(event))


def _outcome(event, reg):
    """What the show gave this performer: their place once results are out, and
    whether the signed-in person has a certificate for it (UPG-348)."""
    import services_certificates as certs
    return {'place': reg.get('final_rank') if event.get('results_published') else None,
            'certified': any(str(c['event_id']) == str(event['id']) and c['status'] == 'valid'
                             for c in certs.for_person([session.get('user_id', '')]))}


@cultural_bp.route('/<event_id>/entry/<reg_id>', methods=['GET', 'POST'])
@login_required
def entry(event_id, reg_id):
    import services_cultural as sc
    event = _event(event_id)
    if sc.is_show(event):   # its audience has nothing to perform (UPG-692)
        return redirect(f'/cultural/lineup/{event_id}')
    doc = db.collection('registrations').document(reg_id).get()
    reg = doc.to_dict() or {} if doc.exists else None
    if reg is None or reg.get('event_id') != event_id:
        abort(404)
    if not (sc.can_edit_entry(reg, session.get('user_id')) or _allowed(event, 'edit_event', 'manage_registrations')):
        abort(403)
    limit = sc.time_limit_seconds(event)
    stage = event.get('stage') or {}
    act_ = next((a for a in stage.get('acts') or [] if a['id'] == reg_id), None)
    if request.method == 'POST':
        if act_ and act_.get('status') in ('on_stage', 'done'):
            flash("You have performed already, so these details can't change now.", "warning")
            return redirect(f'/cultural/{event_id}/entry/{reg_id}')
        try:
            performance = sc.performance_from_form(request.form, limit)
        except sc.StageError as exc:
            flash(str(exc), "warning")
            return render_template('participant/stage_entry.html', event=event, reg=reg, reg_id=reg_id,
                                   p=request.form, limit=limit, act=act_, sc=sc,
                                   position=sc.position_of(stage, reg_id), **_outcome(event, reg)), 400
        db.collection('registrations').document(reg_id).update({'performance': performance})
        log_action(db, "STAGE_ENTRY", f"{session.get('user_id')} saved the performance of {reg_id} at {event_id}")
        flash("Performance details saved. The organisers can see them now.", "success")
        return redirect(f'/cultural/{event_id}/entry/{reg_id}')
    return render_template('participant/stage_entry.html', event=event, reg=reg, reg_id=reg_id,
                           p=reg.get('performance') or {}, limit=limit, act=act_, sc=sc,
                           position=sc.position_of(stage, reg_id), **_outcome(event, reg))


@cultural_bp.route('/lineup/<event_id>')
def lineup(event_id):
    """The public running order: no login needed."""
    import services_cultural as sc
    event = _event(event_id)
    if str(event.get('status') or '').lower() in ('draft', 'pending_approval', 'rejected'):
        abort(404)
    from services_event_tools import unticked
    if unticked(event, 'running_order'):   # unticked by the SPOC; the order stays saved (UPG-583)
        abort(404)
    stage = sc.stage_of(event)
    nn = sc.now_next(stage)
    return render_template('public/stage_lineup.html', event=event, stage=stage, nn=nn, sc=sc,
                           live=bool(nn['on_stage']) or (0 < nn['done'] < nn['total']),
                           awards=sc.awards_named(stage) if stage.get('awards_public') else [],
                           discipline=sc.discipline(event))
