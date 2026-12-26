"""
services_event_templates.py — start an event from another one (UPG-586).

"Make a copy" and "Save as template" carry over how an event is set up: its
kind, tools, texts, prices, registration form, judging, stage names and
certificate design. They never carry who took part, who ran it, when it was,
or anything that happened in it.

What is carried is a list of what to keep (KEEP), never a list of what to
drop, so a field added to events later stays behind until someone decides it
belongs here.

A template is kept in `event_templates`. Its SPOC sees it; once an admin
publishes it, every SPOC does. A template never changes after it is saved, so
what the admin read is what everyone gets.

    blueprint(event)          the parts of an event a new one may start with
    own_extras(event)         what a SPOC's copy of their own event keeps besides
    form_blueprint(form)      the same for its registration form
    start(db, …)              a new draft event from the two
    save(db, …)               keep an event as a template
    visible(db, email)        the templates a SPOC may use
    publish(db, …)            admin: for everyone, or only its owner again
"""
from __future__ import annotations

import copy
import datetime
import uuid
from typing import Any, Dict, List, Optional

COLLECTION = 'event_templates'
NAME_LENGTH = 80
MAX_OWN = 50

KEEP = (
    # the kind of event and its tools
    'event_type', 'template_id', 'category', 'kind_name', 'features', 'tools',
    'is_fest', 'is_placement', 'competitive',
    # what it says
    'visibility', 'description', 'rules', 'ticket_guidelines', 'banner_url',
    # who can take part, and how
    'event_mode', 'timezone', 'participation_type', 'is_team_event', 'capacity', 'limits',
    'allowed_participants', 'transfers_allowed', 'transfer_cutoff_hours', 'member_confirm',
    'allow_self_checkin', 'open_hall_mode', 'qa_moderated', 'participant_emails',
    # what it costs (never what was paid, nor the account it was paid to)
    'fees', 'pricing_type', 'currency',
    # judging and what people win
    'judging_criteria', 'total_rounds', 'prizes', 'prize_pool', 'form_schema',
    'activity_points', 'activity_hours', 'naac_category',
    'workflow_config', 'evaluation_config', 'notification_rules', 'certificate_config',
    # certificates
    'cert_style', 'cert_who', 'cert_min_attendance_pct', 'cert_auto_issue', 'cert_delivery',
    # the registration form's settings (its questions are in event_forms)
    'form_type', 'form_chosen', 'form_member_fields', 'form_title', 'form_desc',
)
# The kind's own questions that name people, a company or a date of that one event
RUN_DETAILS = ('speaker', 'speaker_designation', 'trainer', 'resource_persons', 'performers',
               'companies', 'partner', 'sponsored_by', 'batch', 'abstract_deadline')
FORM_KEEP = ('form_type', 'form_title', 'form_desc', 'fields')


class TemplateError(ValueError):
    """What to fix, in words for the person."""


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _filled(value: Any) -> bool:
    return value not in (None, '', [], {})


# ── What is carried over ────────────────────────────────────────────────────

def blueprint(event: Optional[dict]) -> Dict[str, Any]:
    """The parts of an event a new one may start with."""
    ev = event or {}
    out: Dict[str, Any] = {k: copy.deepcopy(ev[k]) for k in KEEP if _filled(ev.get(k))}
    # An event whose SPOC unticked every tool stays without tools
    for key in ('tools', 'features'):
        if isinstance(ev.get(key), list):
            out[key] = list(ev[key])
    details = {k: v for k, v in (ev.get('details') or {}).items() if k not in RUN_DETAILS and _filled(v)}
    if details:
        out['details'] = details
    # The room is booked per event; a venue that was only its name goes with it
    if _filled(ev.get('venue')) and ev.get('venue') != ev.get('room_name'):
        out['venue'] = ev['venue']
        if _filled(ev.get('map_link')):
            out['map_link'] = ev['map_link']
    stages = [{'id': s.get('id') or f's{i + 1}', 'name': s['name'], 'date': '', 'time': ''}
              for i, s in enumerate(ev.get('plan') or []) if isinstance(s, dict) and s.get('name')]
    if stages:
        out['plan'] = stages
    tickets = [dict(copy.deepcopy(t), sale_start='', sale_end='')
               for t in ev.get('ticket_types') or [] if isinstance(t, dict)]
    if tickets:
        out['ticket_types'] = tickets
    out.update(_placement(ev))
    out.update(_hackathon(ev))
    out.update(_certificate_design(ev))
    return out


def own_extras(event: Optional[dict]) -> Dict[str, Any]:
    """What a copy of one's own event keeps besides, and a template never does
    (UPG-301): the problem statements, none of them released, and the rooms
    with their seats, nobody placed in them."""
    ev, out = event or {}, {}
    problems = [{k: copy.deepcopy(p.get(k)) for k in ('id', 'title', 'description', 'track', 'pdf_key', 'pdf_name')}
                for p in ((ev.get('hackathon') or {}).get('problem_statements') or [])
                if isinstance(p, dict) and p.get('id') and p.get('title')]
    if problems:
        out['hackathon'] = {'problem_statements': [dict(p, release_at='') for p in problems]}
    plan = ev.get('room_plan')
    if isinstance(plan, dict) and plan.get('rooms'):
        out['room_plan'] = {k: copy.deepcopy(plan[k]) for k in ('rooms', 'per', 'by_size') if k in plan}
    return out


def _placement(ev: dict) -> Dict[str, Any]:
    """Who can apply and the rounds' names; not the company or its offer."""
    saved = ev.get('placement')
    if not isinstance(saved, dict):
        return {}
    kept = {k: copy.deepcopy(saved[k]) for k in ('branches', 'years', 'min_cgpa', 'max_backlogs')
            if _filled(saved.get(k))}
    rounds = [{'id': r.get('id') or f'r{i + 1}', 'name': r['name']}
              for i, r in enumerate(saved.get('rounds') or []) if isinstance(r, dict) and r.get('name')]
    if rounds:
        kept['rounds'] = rounds
    return {'placement': kept} if kept else {}


def _hackathon(ev: dict) -> Dict[str, Any]:
    """The submission form's questions and how entries are judged; not the
    problem statements, the opening times, the updates or anything sent in."""
    saved = ev.get('hackathon')
    if not isinstance(saved, dict):
        return {}
    kept = {k: copy.deepcopy(saved[k]) for k in ('evaluation_mode', 'ai_criteria') if _filled(saved.get(k))}
    questions = (saved.get('submission_form') or {}).get('fields')
    if questions:
        kept['submission_form'] = {'fields': copy.deepcopy(questions)}
    return {'hackathon': kept} if kept else {}


def _certificate_design(ev: dict) -> Dict[str, Any]:
    """The SPOC's own certificate design, without who made it. The picture is
    the same stored file: files are only ever added, never changed or deleted."""
    out: Dict[str, Any] = {}
    design = ev.get('cert_design')
    if isinstance(design, dict) and design.get('image_key'):
        out['cert_design'] = {k: copy.deepcopy(v) for k, v in design.items()
                              if k not in ('uploaded_by', 'uploaded_at')}
    slots = (ev.get('cert_studio') or {}).get('slots') if isinstance(ev.get('cert_studio'), dict) else None
    if slots:                    # the frozen designs, without the way to their owner's own (UPG-804)
        out['cert_studio'] = {'slots': {kind: {k: copy.deepcopy(v) for k, v in slot.items()
                                               if k not in ('by', 'at', 'design')} for kind, slot in slots.items()}}
    return out


def form_blueprint(form: Optional[dict]) -> Dict[str, Any]:
    """The registration form's questions, without who made it or answers."""
    form = form or {}
    if not form.get('fields'):
        return {}
    return {k: copy.deepcopy(form[k]) for k in FORM_KEEP if _filled(form.get(k))}


def form_of(db, event_id: str) -> Dict[str, Any]:
    doc = db.collection('event_forms').document(event_id).get()
    return form_blueprint(doc.to_dict() if doc.exists else None)


# ── A new event ─────────────────────────────────────────────────────────────

def start(db, event: dict, form: dict, *, owner: dict, unit: str, title: str,
          made_from: str, parent: Optional[dict] = None, extras: Optional[dict] = None) -> str:
    """A new draft with this set-up; returns its id. It has no date, so it
    can't be sent for approval or published until its SPOC chooses one."""
    data = blueprint(event)   # again, so nothing else can come in from a stored template
    if parent and data.get('is_fest'):
        raise TemplateError("A fest can't be added inside another fest.")
    for key, value in (extras or {}).items():
        data[key] = dict(data.get(key) or {}, **value)
    data.setdefault('venue', '')   # said to be empty, or the database fills in a name of its own
    data.update({
        'title': title.strip()[:200] or 'New event',
        'status': 'draft', 'made_from': made_from,
        'date': '', 'time': '', 'end_date': '', 'end_time': '', 'reg_opens': '', 'reg_deadline': '',
        'organization_id': 'default', 'org_unit_id': unit,
        'department': (parent or {}).get('department') or owner.get('department') or '',
        'spoc_id': owner['email'],
        'organizer': {'name': owner.get('name'), 'email': owner['email'],
                      'phone': owner.get('phone') or '', 'group_link': ''},
        'created_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'registration_count': 0, 'results_published': False, 'warnings': [],
    })
    if parent:
        data['parent_event_id'] = parent['id']
        data['visibility'] = parent.get('visibility') or data.get('visibility') or 'Public'
    questions = form_blueprint(form)
    data['has_custom_form'] = bool(questions)
    _, ref = db.collection('events').add(data)
    if questions:
        db.collection('event_forms').document(ref.id).set(dict(
            questions, event_id=ref.id, created_by=owner['email'], created_at=data['created_at'],
            source=made_from))
    return ref.id


# ── Templates ───────────────────────────────────────────────────────────────

def save(db, event: dict, *, name: str, owner_email: str, owner_name: str = '') -> str:
    """Keep an event's set-up as a template of its SPOC's own; returns its id."""
    owner_email = str(owner_email or '').lower()
    name = ' '.join(str(name or '').split())[:NAME_LENGTH]
    if not name:
        raise TemplateError('Give the template a name.')
    own = [t for t in _all(db) if t['owner'] == owner_email]
    if any(t['name'].lower() == name.lower() for t in own):
        raise TemplateError(f'You already have a template called "{name}". Choose another name, or delete that one first.')
    if len(own) >= MAX_OWN:
        raise TemplateError(f'You can keep {MAX_OWN} templates. Delete one you no longer use first.')
    template_id = uuid.uuid4().hex
    db.collection(COLLECTION).document(template_id).set({
        'name': name, 'owner': owner_email, 'owner_name': owner_name or '',
        'event': blueprint(event), 'form': form_of(db, event['id']),
        'published': False, 'created_at': _now(),
    })
    return template_id


def _read(doc) -> Optional[dict]:
    t = doc.to_dict() or {}
    if not (t.get('name') and isinstance(t.get('event'), dict)):
        return None
    return dict(t, id=doc.id, owner=str(t.get('owner') or '').lower(), published=t.get('published') is True)


def _all(db) -> List[dict]:
    return [t for d in db.collection(COLLECTION).stream() if (t := _read(d))]


def all_templates(db) -> List[dict]:
    """For the admin: every template, the ones not yet for everyone first."""
    rows = sorted(_all(db), key=lambda t: str(t.get('created_at') or ''), reverse=True)
    return sorted(rows, key=lambda t: t['published'])


def visible(db, email: str, *, fests: bool = True) -> List[dict]:
    """The templates this SPOC may use: their own, newest first, then the ones
    published for everyone by name."""
    email = str(email or '').lower()
    rows = [dict(t, mine=t['owner'] == email) for t in _all(db)
            if (t['published'] or t['owner'] == email) and (fests or not t['event'].get('is_fest'))]
    own = sorted((t for t in rows if t['mine']), key=lambda t: str(t.get('created_at') or ''), reverse=True)
    return own + sorted((t for t in rows if not t['mine']), key=lambda t: t['name'].lower())


def find(db, template_id: str, email: str = '', *, admin: bool = False) -> Optional[dict]:
    """The template, if this person may see it."""
    doc = db.collection(COLLECTION).document(template_id).get()
    t = _read(doc) if doc.exists else None
    if t and (admin or t['published'] or t['owner'] == str(email or '').lower()):
        return dict(t, mine=t['owner'] == str(email or '').lower())
    return None


def publish(db, template_id: str, on: bool, actor: str) -> None:
    db.collection(COLLECTION).document(template_id).update(
        {'published': bool(on), 'published_by': actor if on else '', 'published_at': _now() if on else ''})


def delete(db, template: dict, *, admin: bool = False) -> None:
    """Events already made from it are not touched."""
    if not admin and template['published']:
        raise TemplateError('This template is for everyone now. Ask an admin to delete it.')
    db.collection(COLLECTION).document(template['id']).delete()


def summary(template: dict) -> Dict[str, Any]:
    """What a template holds, for its card."""
    from services_event_tools import NAMES, event_tools
    from services_event_types import get_type, type_label
    event = template['event']
    return {'kind': type_label(event), 'icon': get_type(event.get('event_type')).get('icon', 'fa-calendar'),
            'tools': [] if event.get('is_fest') else [NAMES[k] for k in event_tools(event)],
            'questions': len((template.get('form') or {}).get('fields') or []),
            'criteria': len(event.get('judging_criteria') or []),
            'stages': [s['name'] for s in event.get('plan') or []],
            'design': bool(event.get('cert_design') or event.get('cert_studio'))}
