"""
routes_tech_stage.py — stage scoring for quiz finals and other on-stage
rounds (UPG-609).

/tech/<event_id>/stage is the quizmaster's page (the SPOC or an assigned
coordinator): choose the finalists, then tap points per team per question,
undo, change round, finish and turn the totals into the event's scores. Every
button is a small POST form, so it works on a phone with no script.

/tech/<event_id>/stage/board is the public projector board (no login) and
/tech/<event_id>/stage/board.json the same as JSON; both show team names and
totals only, never e-mail addresses.
"""
from urllib.parse import quote

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, session

import services_tech_quizmaster as qm
from models import db
from utils import log_action, login_required

tech_stage_bp = Blueprint('tech_stage', __name__, url_prefix='/tech/<event_id>/stage')


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=event_id)


def _board_event(event_id):
    """The event, for the public board: not found when stage scoring was unticked (UPG-583)."""
    from services_tech import hidden
    event = _event(event_id)
    if hidden(event, 'quizmaster'):
        abort(404)
    return event


def _staff_event(event_id):
    """The event, if the signed-in account may run its stage scoring (SPOC or assigned coordinator)."""
    from services_permission import can
    event = _event(event_id)
    if not (can(session, 'edit_event', event, db=db) or can(session, 'manage_registrations', event, db=db)):
        abort(403)
    return event


def _me():
    return str(session.get('user_id') or '')


def _back(event_id, anchor=''):
    return redirect(f'/tech/{event_id}/stage' + (f'#{quote(anchor, safe="-_")}' if anchor else ''))


def _run(event_id, step, ok_message='', anchor=''):
    """Run one step; flash its error or `ok_message`; back to the console at `anchor`."""
    try:
        result = step()
    except qm.StageError as exc:
        flash(str(exc), 'warning')
        return _back(event_id, anchor), None
    if ok_message:
        flash(ok_message, 'success')
    return _back(event_id, anchor), result


# ── The quizmaster's console ────────────────────────────────────────────────

@tech_stage_bp.route('')
@login_required
def console(event_id):
    from services_tech import active_regs, has_tool, team_name
    event = _staff_event(event_id)
    s = qm.state(event)
    if s['status'] == 'setup':
        regs = [{'id': rid, 'name': team_name(reg), 'chosen': rid in s['teams'],
                 'label': s['labels'].get(rid, '')} for rid, reg in active_regs(db, event_id)]
        regs.sort(key=lambda r: (not r['chosen'], r['name'].lower()))
        return render_template('tech/stage_setup.html', event=event, s=s, regs=regs,
                               offered=has_tool(event, 'quizmaster'),
                               min_teams=qm.MIN_TEAMS, max_teams=qm.MAX_TEAMS)
    rows = qm.totals(event)
    return render_template('tech/stage_console.html', event=event, s=s, rows=rows,
                           by_seat=sorted(rows, key=lambda r: r['seat']),
                           log=qm.recent(event, 15), round_name=qm.round_name(s), limit=qm.POINT_LIMIT)


@tech_stage_bp.route('/setup', methods=['POST'])
@login_required
def setup(event_id):
    event = _staff_event(event_id)
    teams = request.form.getlist('teams')
    labels = {rid: request.form.get(f'label_{rid}', '') for rid in teams}

    def step():
        s = qm.setup(db, event_id, event, teams, rounds_text=request.form.get('rounds', ''),
                     buttons_text=request.form.get('buttons', ''), title=request.form.get('title', ''),
                     labels=labels, by=_me())
        log_action(db, "STAGE_SETUP", f"{_me()} set up stage scoring for {event_id} with {len(s['teams'])} teams")
    return _run(event_id, step, "Finalists set. Scoring is live.")[0]


@tech_stage_bp.route('/change-teams', methods=['POST'])
@login_required
def change_teams(event_id):
    event = _staff_event(event_id)
    return _run(event_id, lambda: qm.back_to_setup(db, event_id, event, by=_me()))[0]


@tech_stage_bp.route('/points', methods=['POST'])
@login_required
def points(event_id):
    event = _staff_event(event_id)
    reg_id = str(request.form.get('reg_id', ''))
    return _run(event_id, lambda: qm.add_points(db, event_id, event, reg_id, request.form.get('points'),
                                                by=_me(), note=request.form.get('note', '')),
                anchor=f'team-{reg_id}' if reg_id else '')[0]


@tech_stage_bp.route('/undo', methods=['POST'])
@login_required
def undo(event_id):
    event = _staff_event(event_id)
    resp, entry = _run(event_id, lambda: qm.undo(db, event_id, event, by=_me()))
    if entry:
        name = qm.display_name(qm.state(event), str(entry.get('reg_id')))
        flash(f"Undone: {entry['points']:+d} for {name}.", 'info')
        return _back(event_id, f"team-{entry.get('reg_id')}")
    return resp


@tech_stage_bp.route('/round', methods=['POST'])
@login_required
def set_round(event_id):
    event = _staff_event(event_id)
    return _run(event_id, lambda: qm.set_round(db, event_id, event, request.form.get('round'), by=_me(),
                                               new_name=request.form.get('new_round', '')),
                anchor='rounds')[0]


@tech_stage_bp.route('/finish', methods=['POST'])
@login_required
def finish(event_id):
    event = _staff_event(event_id)

    def step():
        qm.finish(db, event_id, event, by=_me())
        log_action(db, "STAGE_FINISHED", f"{_me()} finished stage scoring for {event_id}")
    return _run(event_id, step, "Scoring finished. The board shows the final results.")[0]


@tech_stage_bp.route('/reopen', methods=['POST'])
@login_required
def reopen(event_id):
    event = _staff_event(event_id)
    return _run(event_id, lambda: qm.reopen(db, event_id, event, by=_me()), "Scoring reopened.")[0]


@tech_stage_bp.route('/push', methods=['POST'])
@login_required
def push(event_id):
    event = _staff_event(event_id)

    def step():
        n = qm.push(db, event_id, event, by=_me())
        log_action(db, "STAGE_SCORES_PUSHED", f"{_me()} used stage totals as scores for {event_id} ({n} teams)")
        return n
    resp, n = _run(event_id, step)
    if n is not None:
        flash(f"Stage totals saved as the event's scores for {n} team{'s' if n != 1 else ''}. "
              "Results and leaderboards now use them.", 'success')
    return resp


# ── The public projector board ──────────────────────────────────────────────

@tech_stage_bp.route('/board')
def board(event_id):
    """Public, no login: team names and totals only; reloads every 5 seconds."""
    event = _board_event(event_id)
    data = qm.board(event)
    return render_template('tech/stage_board.html', event=event, board=data,
                           podium=qm.podium(data['rows']) if data['status'] == 'finished' else [])


@tech_stage_bp.route('/board.json')
def board_json(event_id):
    data = qm.board(_board_event(event_id))
    return jsonify({'status': data['status'], 'round': data['round'], 'title': data['title'],
                    'rows': data['rows']})
