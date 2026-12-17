"""routes_approvals.py — multi-step event approval (UPG-503).

/approvals                  events waiting on the signed-in approver
/approvals/<id>/approve     approve the current step (the last one publishes)
/approvals/<id>/reject      send back to draft with a reason
/admin/approval_chain       SuperAdmin sets the steps and approvers
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session

from models import db
from utils import login_required, role_required
import services_approval

approvals_bp = Blueprint('approvals', __name__)

SUPER_ROLES = ['SuperAdmin', 'Super Admin', 'UniversityAdmin']
MAX_STEPS = 6


def _me():
    return (session.get('user_id') or '').lower(), session.get('role') or ''


@approvals_bp.route('/approvals')
@login_required
def queue():
    email, role = _me()
    rows = services_approval.queue_for(db, email, role)
    return render_template('approvals/queue.html', rows=rows, chain=services_approval.get_chain(db),
                           is_super=role in SUPER_ROLES)


def _decide(event_id, fn, *args):
    try:
        return fn(db, event_id, session, *args)
    except LookupError:
        abort(404)
    except PermissionError:
        abort(403)
    except ValueError as exc:
        flash(str(exc), 'warning')
    except Exception as exc:  # e.g. a room clash found while publishing
        flash(f"Couldn't finish that: {exc}", 'danger')
    return None


@approvals_bp.route('/approvals/<event_id>/approve', methods=['POST'])
@login_required
def approve(event_id):
    result = _decide(event_id, services_approval.approve, request.form.get('step'))
    if result == 'published':
        flash('Approved. The event is published.', 'success')
    elif result == 'next':
        flash('Approved. It moves to the next step.', 'success')
    return _back()


def _back():
    """Back to the page the decision came from, only when it's on this site."""
    from services_accounts import is_safe_next
    target = (request.form.get('next') or '').strip()
    return redirect(target if is_safe_next(target) else '/approvals')


@approvals_bp.route('/approvals/<event_id>/reject', methods=['POST'])
@login_required
def reject(event_id):
    if _decide(event_id, services_approval.reject, request.form.get('reason', ''), request.form.get('step')):
        flash('Sent back to the organiser with your reason.', 'info')
    return _back()


@approvals_bp.route('/admin/approval_chain', methods=['GET', 'POST'])
@login_required
@role_required(SUPER_ROLES)
def chain():
    steps = services_approval.get_chain(db)
    if request.method == 'POST':
        posted = [{'name': request.form.get(f'name_{i}', ''), 'approvers': request.form.get(f'approvers_{i}', '')}
                  for i in range(MAX_STEPS)]
        try:
            steps = services_approval.save_chain(db, posted, actor=session.get('user_id') or '')
            try:
                from utils import log_action
                log_action(db, 'APPROVAL_CHAIN_SAVED',
                           f"{session.get('user_id')} set {len(steps)} approval step(s)")
            except Exception:
                pass
            flash(f"Saved {len(steps)} approval step(s)." if steps
                  else "Saved. With no steps, SuperAdmins approve in one step.", 'success')
            return redirect('/admin/approval_chain')
        except ValueError as exc:
            flash(str(exc), 'warning')
            steps = posted
    rows = list(steps) + [{'name': '', 'approvers': []}] * (MAX_STEPS - len(steps))
    return render_template('approvals/chain.html', rows=rows[:MAX_STEPS])
