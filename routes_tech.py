"""
routes_tech.py — the tech-events page and each tech event's tools page
(UPG-611, UPG-612).

- /tech: every listed technical event (hackathons, coding contests, quizzes,
  paper presentations, CTFs ...), soonest first, with links to live boards.
  No login.
- /tech/<event_id>/tools: the staff page that gathers the event's tech tools
  (submission portal, online test, challenge board, stage scoring), what each
  one holds, the links to give participants and the projector, and the
  contest-platform score import (a coding contest run on HackerRank,
  Codeforces or similar).
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session

import services_tech
from models import db
from utils import log_action, login_required

tech_bp = Blueprint('tech', __name__)


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=doc.id)


def _me():
    return str(session.get('user_id') or session.get('user_email') or '').strip().lower()


def _staff(event) -> bool:
    from services_permission import can
    return can(session, 'edit_event', event, db=db) or can(session, 'manage_registrations', event, db=db)


@tech_bp.route('/tech')
def listing():
    """Every listed technical event, soonest first (no login)."""
    role = str(session.get('role') or '')
    events = services_tech.listing(db, viewer_dept=str(session.get('department') or ''),
                                   is_admin=role in ('SuperAdmin', 'Admin'))
    boards = {e['id']: services_tech.public_links(e['event']) for e in events}
    return render_template('tech/index.html', events=events, boards=boards)


WINDOW_WORDS = {'unpublished': 'not published', 'not_set': 'times not set', 'before': 'opens later',
                'not_yet': 'opens later', 'open': 'open now', 'closed': 'closed'}


def _summary(event_id, event) -> dict:
    """What each tool holds, for the tools page."""
    out = {}
    tools = set(services_tech.tools(event))
    if 'submissions' in tools:
        import services_hackathon
        out['submissions'] = {'problems': len(services_hackathon.problems(event)),
                              'fields': len(services_hackathon.form(event).get('fields') or []),
                              'submitted': len(services_hackathon.submissions(db, event_id))}
    if 'test' in tools:
        import services_tech_test
        s = services_tech_test.settings(event)
        out['test'] = {'questions': len(services_tech_test.questions(event)), 'published': bool(s.get('published')),
                       'window': WINDOW_WORDS.get(services_tech_test.window(event), '')}
    if 'challenges' in tools:
        import services_tech_challenges
        items = services_tech_challenges.items(event)
        out['challenges'] = {'total': len(items), 'released': sum(1 for c in items if c.get('released')),
                             'window': WINDOW_WORDS.get(services_tech_challenges.window(event), '')}
    if 'quizmaster' in tools:
        import services_tech_quizmaster
        s = services_tech_quizmaster.state(event)
        out['quizmaster'] = {'status': s.get('status') or 'setup', 'teams': len(s.get('teams') or [])}
    return out


@tech_bp.route('/tech/<event_id>/tools')
@login_required
def tools(event_id):
    event = _event(event_id)
    if not _staff(event):
        abort(403)
    from services_event_types import get_type
    regs = services_tech.active_regs(db, event_id)
    imported = sum(1 for _rid, reg in regs if services_tech.SCORE_KEYS['scores_import'] in (reg.get('scores') or {}))
    return render_template('tech/tools.html', event=event, kind=get_type(str(event.get('event_type') or ''))['name'],
                           tools=services_tech.tools(event), labels=services_tech.TOOL_LABELS,
                           summary=_summary(event_id, event), public=services_tech.public_links(event),
                           participant=services_tech.participant_links(event), imported=imported, teams=len(regs))


@tech_bp.route('/tech/<event_id>/tools/import', methods=['POST'])
@login_required
def import_scores(event_id):
    """Scores from a contest platform become the event's scores (UPG-612)."""
    event = _event(event_id)
    if not _staff(event):
        abort(403)
    regs = services_tech.active_regs(db, event_id)
    scores, problems = services_tech.parse_import(request.form.get('rows', ''), regs)
    for p in problems[:8]:
        flash(p, 'warning')
    if len(problems) > 8:
        flash(f"…and {len(problems) - 8} more lines that didn't match.", 'warning')
    if not scores:
        flash("No scores were imported.", 'danger')
        return redirect(f'/tech/{event_id}/tools#import')
    written = services_tech.push_scores(db, event_id, event, 'scores_import', scores, actor=_me())
    log_action(db, 'TECH_SCORES_IMPORTED', _me(), f"{written} scores for event {event_id}")
    flash(f"Imported {written} score(s). They now count in the round panel, results and leaderboards.", 'success')
    return redirect(f'/tech/{event_id}/tools#import')
