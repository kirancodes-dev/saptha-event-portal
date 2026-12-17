"""Multi-step event approval (UPG-503).

An admin sets the steps once at /admin/approval_chain: each step has a name and
the emails of the people who approve at that step, in order (for example
Head of department, then Dean, then IQAC). A SPOC's "Publish" then sends the
event to pending_approval; each approver sees it at /approvals and approves or
rejects it with a reason. The last approval publishes the event. A rejection
sends it back to draft and tells the SPOC why.

With no steps set, nothing changes: SuperAdmins approve in one step, as before.
Every decision is written to the audit log and kept on the event.
"""
from __future__ import annotations

import datetime

CHAIN_DOC = ('approval_chains', 'default')
SUPER = ('SuperAdmin', 'Super Admin', 'UniversityAdmin')


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _emails(raw):
    if isinstance(raw, str):
        raw = raw.replace(';', ',').replace('\n', ',').split(',')
    out = []
    for e in raw or []:
        e = str(e).strip().lower()
        if e and '@' in e and e not in out:
            out.append(e)
    return out


def get_chain(db):
    """The configured steps: [{'name', 'approvers': [emails]}]. [] when unset."""
    doc = db.collection(CHAIN_DOC[0]).document(CHAIN_DOC[1]).get()
    if not doc.exists:
        return []
    steps = (doc.to_dict() or {}).get('steps') or []
    return [{'name': str(s.get('name') or f'Step {i + 1}').strip(), 'approvers': _emails(s.get('approvers'))}
            for i, s in enumerate(steps) if isinstance(s, dict)]


def save_chain(db, steps, actor=''):
    """Store the steps, dropping empty ones. A step needs at least one approver email."""
    clean = []
    for s in steps:
        name = str(s.get('name') or '').strip()
        approvers = _emails(s.get('approvers'))
        if not name and not approvers:
            continue
        if not approvers:
            raise ValueError(f"Step '{name or len(clean) + 1}' needs at least one approver email.")
        clean.append({'name': name or f'Step {len(clean) + 1}', 'approvers': approvers})
    db.collection(CHAIN_DOC[0]).document(CHAIN_DOC[1]).set(
        {'id': CHAIN_DOC[1], 'steps': clean, 'updated_by': actor, 'updated_at': _now()})
    return clean


def _approval(ev):
    a = ev.get('approval')
    return dict(a) if isinstance(a, dict) else {}


def current_step(db, ev, chain=None):
    """(index, step) of the step the event waits on, or (None, None) with no chain."""
    chain = get_chain(db) if chain is None else chain
    if not chain:
        return None, None
    idx = int(_approval(ev).get('step') or 0)
    idx = min(max(idx, 0), len(chain) - 1)
    return idx, chain[idx]


def can_decide(db, ev, user_email, role, chain=None):
    """SuperAdmins can always decide; otherwise only the approvers of the current step."""
    if role in SUPER:
        return True
    _idx, step = current_step(db, ev, chain)
    return bool(step and (user_email or '').lower() in step['approvers'])


def queue_for(db, user_email, role):
    """Events waiting on this person, oldest event date first."""
    chain = get_chain(db)
    rows = []
    for d in db.collection('events').where('status', '==', 'pending_approval').stream():
        ev = dict(d.to_dict() or {}, id=d.id)
        if not can_decide(db, ev, user_email, role, chain):
            continue
        idx, step = current_step(db, ev, chain)
        ev['step_label'] = f"Step {idx + 1} of {len(chain)}: {step['name']}" if step else 'Admin approval'
        ev['step_index'] = idx or 0
        ev['history'] = _approval(ev).get('history') or []
        rows.append(ev)
    return sorted(rows, key=lambda e: str(e.get('date') or ''))


def uses_chain(db):
    return bool(get_chain(db))


def _record(db, event_id, ev, entry, **extra):
    a = _approval(ev)
    a['history'] = list(a.get('history') or []) + [entry]
    a.update(extra)
    db.collection('events').document(event_id).update({'approval': a})
    return a


def _audit(db, action, details):
    try:
        from utils import log_action
        log_action(db, action, details)
    except Exception:  # audit must never block a decision
        pass


def _tell_spoc(db, ev, title, message):
    org = ev.get('organizer') if isinstance(ev.get('organizer'), dict) else {}
    email = str(ev.get('spoc_id') or org.get('email') or ev.get('created_by') or ev.get('spoc_email') or '')
    email = email.strip().lower()
    if not email or '@' not in email:
        return
    link = f"/spoc/event/{ev.get('id')}/review"
    try:
        from routes_notifications_v2 import create_notification
        create_notification(db, user_email=email, notif_type='event_approval', title=title,
                            message=message, link=link)
    except Exception:
        pass
    try:
        from utils_email import send_email_notification
        send_email_notification(email, title, message, event_name=ev.get('title') or 'SapthaEvent')
    except Exception:
        pass


def _load(db, event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        raise LookupError('Event not found.')
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if str(ev.get('status') or '').lower() != 'pending_approval':
        raise ValueError('This event is not waiting for approval.')
    return ev


def _check_decider(db, ev, email, role, chain, seen_step):
    """Refuse a decision by someone who isn't an approver of this step, by the
    event's own organiser (unless a SuperAdmin), or on a step that someone
    else decided since the page was opened (a double click or two approvers
    at once)."""
    if not can_decide(db, ev, email, role, chain):
        raise PermissionError('You are not an approver for this step.')
    from services_permission import _owns_event
    if role not in SUPER and _owns_event(ev, email):
        raise ValueError("You organise this event, so another approver decides this step.")
    idx, _step = current_step(db, ev, chain)
    if seen_step not in (None, '') and str(seen_step).strip() != str(idx or 0):
        raise ValueError('Someone decided this step a moment ago. Here is where it stands now.')


def approve(db, event_id, actor, seen_step=None):
    """Approve the current step. Returns 'next' (moved to the next step) or 'published'."""
    from services_workflow import WorkflowEngine
    ev = _load(db, event_id)
    email = (actor.get('user_id') or '').lower()
    role = actor.get('role') or ''
    chain = get_chain(db)
    _check_decider(db, ev, email, role, chain, seen_step)
    idx, step = current_step(db, ev, chain)
    entry = {'step': (idx or 0) + 1, 'step_name': step['name'] if step else 'Admin approval',
             'by': email, 'decision': 'approved', 'at': _now()}
    if chain and idx < len(chain) - 1:
        _record(db, event_id, ev, entry, step=idx + 1)
        _audit(db, 'EVENT_APPROVAL_STEP', f"{email} approved step {idx + 1} ({step['name']}) of {event_id}")
        nxt = chain[idx + 1]
        _tell_spoc(db, ev, f"Step {idx + 1} approved: {ev.get('title')}",
                   f"{step['name']} approved your event. It now waits on {nxt['name']}.")
        return 'next'
    _record(db, event_id, ev, entry, step=idx or 0, chain_done=bool(chain))
    WorkflowEngine.transition_event(db, event_id=event_id, target_state='published', actor_id=email,
                                    actor=actor, metadata={'source': 'approval_chain' if chain else 'admin_approval'})
    _audit(db, 'EVENT_APPROVED', f"{email} gave the final approval for {event_id}; published")
    _tell_spoc(db, ev, f"Approved: {ev.get('title')}",
               "Your event was approved and is published. Open registration when you're ready.")
    return 'published'


def reject(db, event_id, actor, reason, seen_step=None):
    """Send the event back to draft with a reason the SPOC can read."""
    from services_workflow import WorkflowEngine
    reason = (reason or '').strip()
    if not reason:
        raise ValueError('Please say why, so the organiser knows what to change.')
    ev = _load(db, event_id)
    email = (actor.get('user_id') or '').lower()
    role = actor.get('role') or ''
    chain = get_chain(db)
    _check_decider(db, ev, email, role, chain, seen_step)
    idx, step = current_step(db, ev, chain)
    entry = {'step': (idx or 0) + 1, 'step_name': step['name'] if step else 'Admin approval',
             'by': email, 'decision': 'rejected', 'reason': reason[:1000], 'at': _now()}
    _record(db, event_id, ev, entry, step=0, chain_done=False, last_rejection=entry)
    WorkflowEngine.transition_event(db, event_id=event_id, target_state='draft', actor_id=email,
                                    actor=actor, reason=reason[:1000], metadata={'source': 'approval_rejected'})
    _audit(db, 'EVENT_REJECTED', f"{email} sent {event_id} back to draft: {reason[:200]}")
    _tell_spoc(db, ev, f"Changes needed: {ev.get('title')}",
               f"{entry['step_name']} sent your event back to draft.\nReason: {reason}")
    return entry


def start(db, event_id):
    """Called when a SPOC submits: begin at step 1 and keep earlier history."""
    doc = db.collection('events').document(event_id).get()
    ev = dict(doc.to_dict() or {}, id=doc.id) if doc.exists else {}
    a = _approval(ev)
    a.update({'step': 0, 'chain_done': False, 'submitted_at': _now()})
    db.collection('events').document(event_id).update({'approval': a})
    chain = get_chain(db)
    if chain:
        first = chain[0]
        for email in first['approvers']:
            try:
                from routes_notifications_v2 import create_notification
                create_notification(db, user_email=email, notif_type='event_approval',
                                    title=f"Event to approve: {ev.get('title')}",
                                    message=f"Waiting on you as {first['name']}.", link='/approvals')
            except Exception:
                pass
