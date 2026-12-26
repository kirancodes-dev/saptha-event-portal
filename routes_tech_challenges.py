"""
routes_tech_challenges.py — the challenge board (UPG-608).

Staff (whoever may edit the event or manage its registrations):
  GET  /tech/<event_id>/challenges/manage            settings, challenges, solves, scoreboard
  POST /tech/<event_id>/challenges/settings
  POST /tech/<event_id>/challenges/add
  POST /tech/<event_id>/challenges/<cid>/update      (a blank flag keeps the old one)
  POST /tech/<event_id>/challenges/<cid>/release     (released=yes|no)
  POST /tech/<event_id>/challenges/<cid>/delete
  POST /tech/<event_id>/challenges/push              scoreboard → the round's scores
  POST /tech/<event_id>/challenges/shortlist         top N through to the next round
  GET  /tech/<event_id>/challenges/scoreboard.csv

Teams (lead or member of a registration):
  GET  /tech/<event_id>/challenges
  POST /tech/<event_id>/challenges/<cid>/submit      form field `flag`

Anyone (when the scoreboard is public; frozen after `freeze_at`):
  GET  /tech/<event_id>/scoreboard                   reloads itself every 20 s
  GET  /tech/<event_id>/scoreboard.json
"""
from flask import Blueprint, Response, abort, flash, jsonify, redirect, render_template, request, session, url_for

import services_own_entry
import services_tech
import services_tech_challenges as ch
from models import db
from utils import login_required

tech_challenges_bp = Blueprint('tech_challenges', __name__)


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=event_id)


def _me():
    return str(session.get('user_id') or session.get('user_email') or '').strip().lower()


def _staff(event) -> bool:
    from services_permission import can
    return can(session, 'edit_event', event, db=db) or can(session, 'manage_registrations', event, db=db)


def _staff_event(event_id):
    event = _event(event_id)
    if not _staff(event):
        abort(403)
    return event


def _manage(event_id, anchor=''):
    return redirect(url_for('tech_challenges.manage', event_id=event_id) + (f'#{anchor}' if anchor else ''))


def _offered(event) -> bool:
    return services_tech.has_tool(event, 'challenges') or (
        bool(ch.items(event)) and not services_tech.hidden(event, 'challenges'))   # unticked: off (UPG-583)


def _show(event):
    from services_hackathon import show
    return lambda value: show(value, event) if value else ''


# ── Staff ───────────────────────────────────────────────────────────────────

@tech_challenges_bp.route('/tech/<event_id>/challenges/manage')
@login_required
def manage(event_id):
    from services_hackathon import local_input
    event = _staff_event(event_id)
    b = ch.board(event)
    sb = ch.scoreboard(db, event_id, event)
    return render_template('tech/challenges_manage.html', event=event, settings=b['settings'], items=b['items'],
                           sb=sb, categories=ch.CATEGORIES, window=ch.window(event), frozen=ch.frozen(event),
                           show=_show(event), local=lambda v: local_input(v, event) if v else '',
                           teams=len(sb['rows']))


@tech_challenges_bp.route('/tech/<event_id>/challenges/settings', methods=['POST'])
@login_required
def save_settings(event_id):
    event = _staff_event(event_id)
    ok, message = ch.save_settings(db, event_id, event, request.form)
    flash(message, 'success' if ok else 'danger')
    return _manage(event_id, 'settings')


@tech_challenges_bp.route('/tech/<event_id>/challenges/add', methods=['POST'])
@login_required
def add(event_id):
    event = _staff_event(event_id)
    ok, message = ch.add(db, event_id, event, request.form, actor=_me())
    flash(message, 'success' if ok else 'danger')
    return _manage(event_id, 'challenges')


@tech_challenges_bp.route('/tech/<event_id>/challenges/<cid>/update', methods=['POST'])
@login_required
def update(event_id, cid):
    event = _staff_event(event_id)
    ok, message = ch.update(db, event_id, event, cid, request.form)
    flash(message, 'success' if ok else 'danger')
    return _manage(event_id, 'challenges')


@tech_challenges_bp.route('/tech/<event_id>/challenges/<cid>/release', methods=['POST'])
@login_required
def release(event_id, cid):
    event = _staff_event(event_id)
    ok, message = ch.set_released(db, event_id, event, cid, request.form.get('released', 'yes') != 'no')
    flash(message, 'success' if ok else 'danger')
    return _manage(event_id, 'challenges')


@tech_challenges_bp.route('/tech/<event_id>/challenges/<cid>/delete', methods=['POST'])
@login_required
def delete(event_id, cid):
    event = _staff_event(event_id)
    ok, message = ch.delete(db, event_id, event, cid)
    flash(message, 'success' if ok else 'danger')
    return _manage(event_id, 'challenges')


@tech_challenges_bp.route('/tech/<event_id>/challenges/push', methods=['POST'])
@login_required
def push(event_id):
    event = _staff_event(event_id)
    sb = ch.scoreboard(db, event_id, event)
    if not sb['rows']:
        flash("No teams are registered yet.", 'warning')
        return _manage(event_id, 'scoreboard')
    n = services_tech.push_scores(db, event_id, event, 'challenges', ch.scores_for_push(sb), actor=_me())
    flash(f"Challenge board points saved as the round's score for {n} team(s). "
          "Results, leaderboards and certificates now use them.", 'success')
    return _manage(event_id, 'scoreboard')


@tech_challenges_bp.route('/tech/<event_id>/challenges/shortlist', methods=['POST'])
@login_required
def shortlist(event_id):
    event = _staff_event(event_id)
    sb = ch.scoreboard(db, event_id, event)
    result = services_tech.shortlist(db, event_id, event, sb['rows'], request.form.get('top_n'), actor=_me())
    flash(result.get('message') or ('Done.' if result.get('ok') else 'Nothing changed.'),
          'success' if result.get('ok') else 'danger')
    return _manage(event_id, 'scoreboard')


@tech_challenges_bp.route('/tech/<event_id>/challenges/scoreboard.csv')
@login_required
def scoreboard_csv(event_id):
    event = _staff_event(event_id)
    text = ch.csv_text(ch.scoreboard(db, event_id, event), event)
    return Response(text, mimetype='text/csv', headers={
        'Content-Disposition': f'attachment; filename="scoreboard-{event_id}.csv"',
        'Cache-Control': 'private, no-store'})


# ── Teams ───────────────────────────────────────────────────────────────────

@tech_challenges_bp.route('/tech/<event_id>/challenges')
@login_required
def team_board(event_id):
    event = _event(event_id)
    reg_id, reg = services_tech.registration_for(db, event_id, _me())
    if not reg_id:
        if _staff(event):
            return redirect(url_for('tech_challenges.manage', event_id=event_id))
        due = services_own_entry.payment_due(db, event_id, _me())   # UPG-661
        if due:
            flash(due[0], 'warning')
            return redirect(due[1])
        flash("The challenge board is for teams registered for this event. "
              "Log in with the email you registered with.", 'warning')
        return redirect(f'/event/{event_id}')
    if not _offered(event):
        abort(404)
    live = ch.scoreboard(db, event_id, event)
    # a team sees its own solves live, but others' (places, solve counts) as the
    # public board shows them, so the freeze hides the same things from everyone
    sb = ch.scoreboard(db, event_id, event, public=True)
    mine = ch.team_row(live, reg_id)
    if mine:
        shown = ch.team_row(sb, reg_id) or {}
        mine = dict(mine, rank=shown.get('rank') if sb['frozen'] else mine['rank'])
    s = ch.settings(event)
    return render_template('tech/challenges_board.html', event=event, groups=ch.grouped(event),
                           mine=mine, team=ch.public_name(reg, reg_id),
                           first_blood=sb['first_blood'], per=sb['per_challenge'], teams=len(sb['rows']),
                           window=ch.window(event), settings=s, show=_show(event), reg_id=reg_id)


@tech_challenges_bp.route('/tech/<event_id>/challenges/<cid>/submit', methods=['POST'])
@login_required
def submit(event_id, cid):
    event = _event(event_id)
    reg_id, _reg = services_tech.registration_for(db, event_id, _me())
    if not reg_id:
        abort(403)
    if not _offered(event):
        abort(404)
    ok, message = ch.submit(db, event_id, event, reg_id, cid, request.form.get('flag', ''), actor=_me())
    flash(message, 'success' if ok else 'danger')
    return redirect(url_for('tech_challenges.team_board', event_id=event_id) + f'#c-{cid}')


# ── Public ──────────────────────────────────────────────────────────────────

def _public_event(event_id):
    event = _event(event_id)
    if not _offered(event) or not ch.settings(event).get('scoreboard_public'):
        abort(404)
    if str(event.get('status') or '').lower() in ('draft', 'deleted'):
        abort(404)
    return event


@tech_challenges_bp.route('/tech/<event_id>/scoreboard')
def public_scoreboard(event_id):
    """The projector board: team names, points and solves only. No login."""
    event = _public_event(event_id)
    sb = ch.scoreboard(db, event_id, event, public=True)
    return render_template('tech/challenges_scoreboard.html', event=event, rows=sb['rows'], frozen=sb['frozen'],
                           challenges=len(ch.released(event)), window=ch.window(event),
                           settings=ch.settings(event), show=_show(event))


@tech_challenges_bp.route('/tech/<event_id>/scoreboard.json')
def public_scoreboard_json(event_id):
    event = _public_event(event_id)
    sb = ch.scoreboard(db, event_id, event, public=True)
    return jsonify({'frozen': sb['frozen'], 'window': ch.window(event),
                    'rows': [{'rank': r['rank'], 'team': r['team'], 'points': r['score'], 'solves': r['solves'],
                              'first_bloods': r['first_bloods']} for r in sb['rows']]})
