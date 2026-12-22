"""routes_event_templates.py — templates to start an event from (UPG-586).

/spoc/event/<id>/save_template    keep this event's set-up as a template
/spoc/templates/<id>/use          a new draft event from one
/spoc/templates/<id>/delete       its owner, while only they see it
/admin/event_templates            every template; publish for everyone, withdraw, delete
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session

import services_event_templates as event_templates
from models import db
from utils import log_action, login_required, role_required

event_templates_bp = Blueprint('event_templates', __name__)

SUPER_ROLES = ['SuperAdmin', 'Super Admin', 'UniversityAdmin']


def _me():
    return (session.get('user_id') or '').lower()


@event_templates_bp.route('/spoc/event/<event_id>/save_template', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def save_template(event_id):
    from routes_spoc import _event_or_abort
    event = _event_or_abort(event_id, 'edit_event')
    try:
        event_templates.save(db, dict(event, id=event_id), name=request.form.get('name', ''),
                             owner_email=_me(), owner_name=session.get('name') or '')
    except event_templates.TemplateError as exc:
        flash(str(exc), 'warning')
        return redirect(f'/spoc/dashboard#event-{event_id}')
    log_action(db, 'EVENT_TEMPLATE_SAVED', f"{_me()} saved event {event_id} as a template")
    flash("Saved as a template. It is in the list at the top of Create event; "
          "an admin can publish it for every SPOC.", 'success')
    return redirect('/spoc/create_event#templates')


@event_templates_bp.route('/spoc/templates/<template_id>/use', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def use_template(template_id):
    from routes_spoc import _fest_for, _owner, _owner_unit
    template = event_templates.find(db, template_id, _me())
    if not template:
        abort(404)
    parent, problem = _fest_for((request.form.get('parent_event_id') or '').strip())
    if problem:
        flash(problem, 'danger')
        return redirect('/spoc/dashboard')
    try:
        event_id = event_templates.start(
            db, template['event'], template.get('form') or {}, owner=_owner(),
            unit=(parent or {}).get('org_unit_id') or _owner_unit(),
            title=template['name'], made_from='template', parent=parent)
    except event_templates.TemplateError as exc:
        flash(str(exc), 'danger')
        return redirect(f"/spoc/create_event?parent={parent['id']}")
    log_action(db, 'EVENT_CREATED', f"{session.get('user_id')} created draft {event_id} from template {template_id}")
    flash(f"Draft made from '{template['name']}'. Give it its own title and dates, then save.", 'success')
    return redirect(f'/spoc/event/{event_id}/setup#step-2')


@event_templates_bp.route('/spoc/templates/<template_id>/delete', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def delete_own(template_id):
    template = event_templates.find(db, template_id, _me())
    if not template or not template['mine']:
        abort(404)
    try:
        event_templates.delete(db, template)
        log_action(db, 'EVENT_TEMPLATE_DELETED', f"{_me()} deleted template {template_id}")
        flash("Template deleted. Events made from it stay as they are.", 'success')
    except event_templates.TemplateError as exc:
        flash(str(exc), 'warning')
    return redirect('/spoc/create_event#templates')


@event_templates_bp.route('/admin/event_templates')
@login_required
@role_required(SUPER_ROLES)
def admin_list():
    rows = [dict(t, holds=event_templates.summary(t)) for t in event_templates.all_templates(db)]
    return render_template('admin/event_templates.html', rows=rows)


@event_templates_bp.route('/admin/event_templates/<template_id>/<action>', methods=['POST'])
@login_required
@role_required(SUPER_ROLES)
def admin_change(template_id, action):
    template = event_templates.find(db, template_id, admin=True)
    if not template or action not in ('publish', 'withdraw', 'delete'):
        abort(404)
    if action == 'delete':
        event_templates.delete(db, template, admin=True)
        flash("Template deleted. Events made from it stay as they are.", 'success')
    else:
        event_templates.publish(db, template_id, action == 'publish', actor=_me())
        flash(f"'{template['name']}' is " + ('now in every SPOC\'s list.' if action == 'publish'
                                             else 'only in its owner\'s list again.'), 'success')
    log_action(db, f'EVENT_TEMPLATE_{action.upper()}', f"{_me()}: template {template_id} ({template['name']})")
    return redirect('/admin/event_templates')
