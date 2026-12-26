"""
routes_tech_test.py — the online test with auto-marking (UPG-607).

Staff (whoever may edit the event or manage its registrations):
  GET  /tech/<event_id>/test/manage              settings, questions, results
  POST /tech/<event_id>/test/settings
  POST /tech/<event_id>/test/questions           add one
  POST /tech/<event_id>/test/questions/<qid>     edit one
  POST /tech/<event_id>/test/questions/<qid>/delete
  POST /tech/<event_id>/test/questions/<qid>/move   (direction=up|down)
  POST /tech/<event_id>/test/bulk                paste many
  POST /tech/<event_id>/test/publish             (action=publish|unpublish)
  POST /tech/<event_id>/test/scores              use the marks as the round's scores
  POST /tech/<event_id>/test/shortlist           send the top N through
  GET  /tech/<event_id>/test/results.csv

A registered team (lead or member; one attempt per team):
  GET  /tech/<event_id>/test                     intro, the running test or the result
  POST /tech/<event_id>/test/start
  POST /tech/<event_id>/test/save                one answer (JSON or form: qid, choice)
  POST /tech/<event_id>/test/submit
"""
from __future__ import annotations

import logging

from flask import (Blueprint, Response, abort, flash, jsonify, redirect, render_template, request, session,
                   url_for)

import services_own_entry
import services_tech
import services_tech_test as stt
from models import db
from utils import login_required

logger = logging.getLogger(__name__)

tech_test_bp = Blueprint('tech_test', __name__)


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = doc.to_dict() or {}
    event['id'] = doc.id
    return event


def _me():
    return str(session.get('user_id') or session.get('user_email') or '').strip().lower()


def _is_staff(event) -> bool:
    from services_permission import can
    return can(session, 'edit_event', event, db=db) or can(session, 'manage_registrations', event, db=db)


def _managed(event_id):
    event = _event(event_id)
    if not _is_staff(event):
        abort(403)
    return event


def _audit(action, detail):
    try:
        from utils import log_action
        log_action(db, action, detail)
    except Exception:
        logger.warning("Audit line %s failed", action, exc_info=True)


def _back(event_id, anchor=''):
    return redirect(url_for('tech_test.manage', event_id=event_id) + (f'#{anchor}' if anchor else ''))


def _helpers(event):
    from services_hackathon import local_input, show
    return {'show': lambda v: show(v, event), 'local': lambda v: local_input(v, event), 'num': stt.num,
            'letters': stt.LETTERS}


# ── Staff ───────────────────────────────────────────────────────────────────

@tech_test_bp.route('/tech/<event_id>/test/manage')
@login_required
def manage(event_id):
    from services_rounds import round_info
    event = _managed(event_id)
    stt.finish_all_due(db, event_id, event)
    rows = stt.ranking(db, event_id, event)
    report = session.pop('tech_test_bulk_report', None)
    return render_template(
        'tech/test_manage.html', event=event, s=stt.settings(event), questions=stt.questions(event),
        rows=rows, submitted=sum(1 for r in rows if r['rank']), state=stt.window(event),
        publish_problem=stt.publish_problem(event), max_score=stt.max_score(event),
        max_options=stt.MAX_OPTIONS, report=report, round=round_info(event)['current'],
        in_progress=sum(1 for r in rows if not r['rank']), **_helpers(event))


@tech_test_bp.route('/tech/<event_id>/test/settings', methods=['POST'])
@login_required
def save_settings(event_id):
    event = _managed(event_id)
    ok, message = stt.save_settings(db, event_id, event, request.form)
    if ok:
        _audit('TECH_TEST_SETTINGS', f"{_me()} saved the online test settings of {event_id}")
    flash(message, 'success' if ok else 'danger')
    return _back(event_id, 'settings')


@tech_test_bp.route('/tech/<event_id>/test/questions', methods=['POST'])
@login_required
def add_question(event_id):
    event = _managed(event_id)
    ok, message = stt.add_question(db, event_id, event, request.form)
    flash(message, 'success' if ok else 'danger')
    return _back(event_id, 'questions')


@tech_test_bp.route('/tech/<event_id>/test/questions/<qid>', methods=['POST'])
@login_required
def update_question(event_id, qid):
    event = _managed(event_id)
    ok, message = stt.update_question(db, event_id, event, qid, request.form)
    flash(message, 'success' if ok else 'danger')
    return _back(event_id, 'questions')


@tech_test_bp.route('/tech/<event_id>/test/questions/<qid>/delete', methods=['POST'])
@login_required
def delete_question(event_id, qid):
    event = _managed(event_id)
    ok, message = stt.delete_question(db, event_id, event, qid)
    flash(message, 'success' if ok else 'warning')
    return _back(event_id, 'questions')


@tech_test_bp.route('/tech/<event_id>/test/questions/<qid>/move', methods=['POST'])
@login_required
def move_question(event_id, qid):
    event = _managed(event_id)
    ok, message = stt.move_question(db, event_id, event, qid, request.form.get('direction', ''))
    if not ok:
        flash(message, 'warning')
    return _back(event_id, 'questions')


@tech_test_bp.route('/tech/<event_id>/test/bulk', methods=['POST'])
@login_required
def bulk(event_id):
    event = _managed(event_id)
    added, skipped = stt.import_bulk(db, event_id, event, request.form.get('text', ''))
    if added:
        _audit('TECH_TEST_BULK', f"{_me()} imported {added} question(s) into the online test of {event_id}")
    flash(f"{added} question{'' if added == 1 else 's'} added"
          + (f"; {len(skipped)} block{'' if len(skipped) == 1 else 's'} skipped (see below)." if skipped else "."),
          'success' if added and not skipped else ('warning' if added or skipped else 'danger'))
    session['tech_test_bulk_report'] = {'added': added, 'skipped': skipped[:50]}
    return _back(event_id, 'bulk')


@tech_test_bp.route('/tech/<event_id>/test/publish', methods=['POST'])
@login_required
def publish(event_id):
    event = _managed(event_id)
    on = request.form.get('action') != 'unpublish'
    ok, message = stt.set_published(db, event_id, event, on)
    if ok:
        _audit('TECH_TEST_PUBLISH', f"{_me()} {'published' if on else 'unpublished'} the online test of {event_id}")
    flash(message, 'success' if ok else 'danger')
    return _back(event_id, 'settings')


@tech_test_bp.route('/tech/<event_id>/test/scores', methods=['POST'])
@login_required
def use_scores(event_id):
    event = _managed(event_id)
    stt.finish_all_due(db, event_id, event)
    scores = stt.scores_of(stt.ranking(db, event_id, event))
    if not scores:
        flash("No submitted attempts yet, so there are no scores to use.", 'warning')
        return _back(event_id, 'results')
    n = services_tech.push_scores(db, event_id, event, 'test', scores, actor=_me())
    _audit('TECH_TEST_SCORES', f"{_me()} used the online test marks as the scores of {n} team(s) in {event_id}")
    flash(f"The test marks are now the round's scores for {n} team{'' if n == 1 else 's'}. "
          "Results, leaderboards and certificates rank on them.", 'success')
    return _back(event_id, 'results')


@tech_test_bp.route('/tech/<event_id>/test/shortlist', methods=['POST'])
@login_required
def shortlist(event_id):
    event = _managed(event_id)
    stt.finish_all_due(db, event_id, event)
    rows = stt.ranking(db, event_id, event)
    result = services_tech.shortlist(db, event_id, event, rows, request.form.get('top_n', ''), actor=_me())
    if result.get('ok'):
        _audit('TECH_TEST_SHORTLIST', f"{_me()} sent {len(result.get('advanced') or [])} team(s) through from "
                                      f"the online test of {event_id}")
    flash(result.get('message') or '', 'success' if result.get('ok') else 'warning')
    return _back(event_id, 'results')


@tech_test_bp.route('/tech/<event_id>/test/results.csv')
@login_required
def results_csv(event_id):
    event = _managed(event_id)
    stt.finish_all_due(db, event_id, event)
    body = stt.csv_text(stt.ranking(db, event_id, event), event)
    return Response(body, mimetype='text/csv', headers={
        'Content-Disposition': f'attachment; filename="online-test-{event_id}.csv"',
        'Cache-Control': 'private, no-store'})


# ── The participant ─────────────────────────────────────────────────────────

def _open_event(event_id):
    """The event, for a participant: not found when its test was unticked (UPG-583)."""
    event = _event(event_id)
    if services_tech.hidden(event, 'test'):
        abort(404)
    return event


def _team(event_id):
    return services_tech.registration_for(db, event_id, _me())


def _not_registered(event):
    due = services_own_entry.payment_due(db, event['id'], _me())   # UPG-661
    if due:
        flash(due[0], 'warning')
        return redirect(due[1])
    flash("The online test is for registered participants. Log in with the email you registered with "
          "(your team lead's or a member's).", 'warning')
    return redirect(url_for('event_details', event_id=event['id']))


@tech_test_bp.route('/tech/<event_id>/test')
@login_required
def take(event_id):
    event = _open_event(event_id)
    reg_id, reg = _team(event_id)
    if not reg_id:
        if _is_staff(event):
            return redirect(url_for('tech_test.manage', event_id=event_id))
        return _not_registered(event)
    s = stt.settings(event)
    attempt = stt.finish_if_due(db, event_id, event, reg_id, stt.get_attempt(db, event_id, reg_id))
    ctx = dict(event=event, s=s, reg=reg, team=services_tech.team_name(reg), **_helpers(event))
    if stt.is_submitted(attempt):
        return render_template('tech/test_result.html', attempt=attempt,
                               rows=stt.review(event, attempt) if s.get('show_score_after') else [], **ctx)
    if attempt:
        return render_template('tech/test_take.html', attempt=attempt, paper=stt.paper(event, attempt),
                               answered=len(attempt.get('answers') or {}),
                               server_now=services_tech.iso(services_tech.now()), **ctx)
    return render_template('tech/test_intro.html', state=stt.window(event), count=len(stt.questions(event)),
                           max_score=stt.max_score(event), **ctx)


@tech_test_bp.route('/tech/<event_id>/test/start', methods=['POST'])
@login_required
def start(event_id):
    event = _open_event(event_id)
    reg_id, _reg = _team(event_id)
    if not reg_id:
        abort(403)
    ok, message, _attempt = stt.start(db, event_id, event, reg_id, _me())
    flash(message, 'success' if ok else 'warning')
    return redirect(url_for('tech_test.take', event_id=event_id))


@tech_test_bp.route('/tech/<event_id>/test/save', methods=['POST'])
@login_required
def save(event_id):
    event = _open_event(event_id)
    reg_id, _reg = _team(event_id)
    if not reg_id:
        return jsonify({'ok': False, 'message': 'Not registered for this event.'}), 403
    data = request.get_json(silent=True) if request.is_json else None
    data = data if isinstance(data, dict) else request.form
    ok, message = stt.save_answer(db, event_id, event, reg_id, str(data.get('qid') or ''), data.get('choice'))
    return jsonify({'ok': ok, 'message': message}), (200 if ok else 409)


@tech_test_bp.route('/tech/<event_id>/test/submit', methods=['POST'])
@login_required
def submit(event_id):
    event = _open_event(event_id)
    reg_id, _reg = _team(event_id)
    if not reg_id:
        abort(403)
    posted = {key[2:]: value for key, value in request.form.items() if key.startswith('q_')}
    ok, message, _attempt = stt.submit(db, event_id, event, reg_id, posted,
                                       auto=request.form.get('auto') == '1')
    flash(message, 'success' if ok else 'warning')
    return redirect(url_for('tech_test.take', event_id=event_id))
