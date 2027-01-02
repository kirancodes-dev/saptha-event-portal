from flask import Blueprint, render_template, request, redirect, session, flash, Response, jsonify, current_app, abort
from models import FirebaseWrapper
import datetime
import csv
import re
import io
import json
from utils import login_required, role_required, log_action
import services_gemini
import services_registration_state as registration_state   # check-in days (UPG-378)
from extensions import limiter
import services_staff
from services_accounts import create_unverified_account, send_set_password_link

XLSX_MIMETYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

class DynamicDBProxy:
    def __getattr__(self, name):
        try:
            import app as app_module
            if hasattr(app_module, 'db') and app_module.db is not None:
                return getattr(app_module.db, name)
        except Exception:
            pass
        try:
            from models import db as models_db
            return getattr(models_db, name)
        except Exception:
            raise AttributeError(f"No DB available for attribute '{name}'")

db = DynamicDBProxy()

spoc_bp = Blueprint('spoc', __name__, url_prefix='/spoc')


def _event_or_abort(event_id, permission):
    """The event, if the logged-in user holds `permission` on it (BLK-17).

    Call it first in a route, before any try block, so the 404/403 isn't
    swallowed. A SPOC acts only on events they own or hold a unit grant for
    (BLK-04 decision); sharing a category grants nothing.
    """
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = doc.to_dict() or {}
    event['id'] = event_id
    if not can(session, permission, event, db=db):
        abort(403)
    return event


def _on_console(event_id, event):
    """The event opened on the console. A finished or cancelled one isn't in the list the
    console opens with, so it is asked for by name (UPG-840)."""
    from utils_pagination import event_over
    ended = event_over(event) or str(event.get('status') or '').lower() == 'cancelled'
    return f"/spoc/dashboard{f'?event={event_id}' if ended else ''}#event-{event_id}"


# --- 1. SPOC DASHBOARD ---
WHOLE_PANELS = 2    # the events the console opens with have their panel in the page; the others' are fetched (UPG-833)


def _with_panel(event_id, data, regs, waiting):
    """`data`, an event, with what its panel on the console shows."""
    import services_spoc_panel
    from routes_forms import _paid_event
    from services_insights import paid_amount
    data['registration_count'] = len(regs)
    # What was actually received, shown for a paid event only (UPG-254)
    data['paid_event'] = _paid_event(data)
    data['paid_total'] = sum(paid_amount(r) for r in regs)
    # The panel's top row, "What to do now" and which tools fit the event (UPG-253)
    data['panel'] = services_spoc_panel.panel(db, event_id, data, regs, waiting=sum(
        1 for w in waiting if w.get('status') == 'waiting'))
    try:
        from services_workflow import WorkflowEngine
        data['allowed_transitions'] = WorkflowEngine.get_allowed_transitions(data, data.get('status', 'active'))
    except Exception:
        data['allowed_transitions'] = []
    return FirebaseWrapper(event_id, data)


def _panel_words():
    """What every panel needs besides its event."""
    import services_spoc_panel
    return {'stage_meanings': services_spoc_panel.meanings,    # under each stage button (UPG-253)
            'stage_action': services_spoc_panel.action_label,  # the button's words (UPG-559)
            'stage_quiet': services_spoc_panel.QUIET}          # back to draft, cancel, archive: under More


@spoc_bp.route('/event/<event_id>/panel')
@login_required
@role_required('ClubSPOC')
def event_panel(event_id):
    """One event's panel, for the console to put in when the event is opened (UPG-833)."""
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    data = dict(doc.to_dict() or {}, id=event_id) if doc.exists else None
    if data is None or not can(session, 'view_analytics', data, db=db):    # as on the console itself
        abort(404)
    regs, waiting = ([d.to_dict() or {} for d in db.collection(name).where('event_id', '==', event_id).stream()]
                     for name in ('registrations', 'waitlists'))
    return render_template('spoc/_event_panel.html', event=_with_panel(event_id, doc.to_dict(), regs, waiting),
                           **_panel_words())


@spoc_bp.route('/dashboard')
@login_required
@role_required('ClubSPOC')
def dashboard():
    from services_permission import can
    spoc_id = session.get('user_id')
    # Filter events strictly to what the user may see
    import services_batch   # one read for all the events' records, not one per event (UPG-619)
    all_events = list(db.collection('events').stream())
    query = []
    roles_once = services_batch.remembering(db, 'role_assignments')
    for doc in all_events:
        data = doc.to_dict() or {}
        data['id'] = doc.id
        if can(session, 'view_analytics', data, db=roles_once):
            query.append(doc)
    regs_of = services_batch.by_field(db, 'registrations', 'event_id', [doc.id for doc in query])
    waiting_of = services_batch.by_field(db, 'waitlists', 'event_id', [doc.id for doc in query])

    events = []
    total_regs = 0
    present_count = 0
    total_revenue = 0
    unique_staff: set = set()
    chart_labels = []
    chart_regs = []

    from services_insights import build as _insights, paid_amount
    insight_events, insight_regs = [], []
    for doc in query:
        data = doc.to_dict()
        # Counted from the registrations, not the cached counter, which can be
        # stale; revenue is what was actually paid (UPG-81)
        regs = [r for _, r in regs_of[doc.id]]
        reg_count = len(regs)
        p_count   = sum(1 for r in regs if r.get('attendance') == 'Present')
        insight_events.append(dict(data, id=doc.id))
        insight_regs.extend(dict(r, event_id=doc.id) for r in regs)
        total_regs    += reg_count
        present_count += p_count
        total_revenue += sum(paid_amount(r) for r in regs)
        for s in data.get('staff', []):
            if s.get('email'):
                unique_staff.add(s['email'])
        events.append(_with_panel(doc.id, data, regs, [w for _, w in waiting_of[doc.id]]))
        chart_labels.append(data.get('title', doc.id)[:20])
        chart_regs.append(reg_count)

    user_doc_data = {}
    try:
        if spoc_id:
            u = db.collection('users').document(spoc_id).get()
            if u.exists:
                user_doc_data = u.to_dict() or {}
    except Exception:
        pass
    import datetime
    last_updated = datetime.datetime.now().strftime('%d/%m/%Y  %I:%M %p')

    from utils_pagination import paginate_events, filter_events, past_but_open
    import services_spoc_panel
    # UPG-558: the console opens on the events still to run, soonest first;
    # ended ones are a tap away, newest first
    status_filter = (request.args.get('status') or '').strip().lower()
    events.sort(key=lambda e: (not str(e.get('date') or ''), str(e.get('date') or '')))
    if status_filter == 'completed':
        events.reverse()
    ist_hour = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)).hour
    # UPG-560: the next events go in the ⋮ menu, so any page can jump to one
    coming = filter_events(sorted(events, key=lambda e: (not str(e.get('date') or ''), str(e.get('date') or ''))), '', 'active')
    session['spoc_menu_events'] = [
        {'id': e.get('id'), 'title': str(e.get('title') or '')[:60], 'date': str(e.get('date') or ''),
         'badge': (e.get('panel') or {}).get('badge', '')}
        for e in coming[:8] if e.get('id')]
    # Past their last day but never moved on: on Home until the SPOC closes them, newest first
    still_open = [] if (status_filter or request.args.get('q')) else past_but_open(events)[::-1][:10]
    page = paginate_events(events, default_status='active')   # sidebar and panels: 25 a page; stats use every event (UPG-19)
    listed = {e.get('id') for e in [*page.items, *still_open]}
    asked_for = [e for e in events if e.get('id') == request.args.get('event') and e.get('id') not in listed]   # UPG-840
    whole_panels = {e.get('id') for e in [*page.items, *still_open][:WHOLE_PANELS]} | {request.args.get('event')}
    return render_template(
        'spoc/dashboard.html',
        events=events,
        whole_panels=whole_panels,
        still_open=still_open,
        asked_for=asked_for,
        **_panel_words(),
        page=page,
        status_filter=status_filter,
        first_event_guide=services_spoc_panel.first_event(events),   # UPG-566: how an event runs, until one is live
        now_count=len(filter_events(events, '', 'active')),
        ended_count=len(filter_events(events, '', 'completed')),
        greeting='Good morning' if ist_hour < 12 else ('Good afternoon' if ist_hour < 17 else 'Good evening'),
        stats={
            'total_events':  len(events),
            'total_regs':    total_regs,
            'present_count': present_count,
            'total_revenue': total_revenue,
            'staff_count':   len(unique_staff),
        },
        category=session.get('category', 'General'),
        chart_labels=chart_labels,
        chart_regs=chart_regs,
        # Per-event breakdown for the dashboard charts (UPG-83)
        breakdown=_insights(insight_events, insight_regs, period='all')['events'],
        user_name=session.get('name') or user_doc_data.get('name', 'Club SPOC'),
        user_email=spoc_id,
        user_profile=user_doc_data,
        last_updated=last_updated,
    )

# --- 2. CREATE EVENT (DYNAMIC BUILDER) ---
# ── Event creation (UPG-73, UPG-74) ──────────────────────────────────────────
# Every kind of event goes through one wizard and services_event_types: the
# event is saved as a draft, the SPOC checks it on the review page and then
# publishes it (or sends it for approval when their unit needs that).

def _rooms():
    return [dict(r.to_dict() or {}, id=r.id) for r in db.collection('rooms').stream()] if db else []


def _owner_unit():
    """The unit an event created now belongs to: the SPOC's scoped unit, else their department."""
    unit = session.get('org_unit_id')
    if not unit:
        try:
            for ra in db.collection('role_assignments').where(
                    'user_id', '==', session.get('user_id', '').lower().strip()).stream():
                rad = ra.to_dict() or {}
                if rad.get('scope_type') == 'unit' and rad.get('scope_id'):
                    unit = rad['scope_id']
                    break
        except Exception:
            pass
    if not unit:
        u_doc = db.collection('users').document(session.get('user_id', '')).get()
        if u_doc.exists:
            unit = (u_doc.to_dict() or {}).get('department')
    # Only a real org unit: a department name that isn't one used to break the
    # save with a foreign-key error (UPG-73)
    if unit and str(unit).lower() not in ('central', 'none'):
        try:
            if not db.collection('org_units').document(str(unit)).get().exists:
                unit = None
        except Exception:
            unit = None
    return unit or 'central'


def _owner():
    """Who an event started now belongs to (UPG-586)."""
    email = session.get('user_id', '')
    doc = db.collection('users').document(email).get()
    user = (doc.to_dict() or {}) if doc.exists else {}
    return {'email': email, 'name': session.get('name') or user.get('name') or '',
            'phone': user.get('phone') or '', 'department': user.get('department') or ''}


def _fest_for(parent_id, need_edit=True):
    """The fest a sub-event is added to, if it exists and the SPOC may edit it."""
    if not parent_id:
        return None, ''
    doc = db.collection('events').document(parent_id).get()
    if not doc.exists:
        return None, 'That fest no longer exists.'
    fest = dict(doc.to_dict() or {}, id=doc.id)
    if not fest.get('is_fest') and fest.get('event_type') != 'fest':
        return None, 'Events can only be added to a fest.'
    from services_permission import can
    if need_edit and not can(session, 'edit_event', fest, db=db):
        return None, "You can't add events to this fest."
    return fest, ''


def _my_fests():
    """Fests this SPOC can add events to, for the wizard's "part of a fest" choice."""
    from services_permission import can
    fests = []
    try:
        for d in db.collection('events').where('is_fest', '==', True).stream():
            ev = dict(d.to_dict() or {}, id=d.id)
            if str(ev.get('status') or '').lower() in ('cancelled', 'completed', 'archived'):
                continue
            if can(session, 'edit_event', ev, db=db):
                fests.append(ev)
    except Exception:
        pass
    return sorted(fests, key=lambda e: str(e.get('date') or ''))


def _step6_form(form):
    """Step 6 of the wizard's registration form (UPG-219): {'fields', 'member_fields',
    'problem'}, name and email first and fixed, then the SPOC's questions as listed;
    None when the request carries no step-6 list (the API, older scripts)."""
    if form.get('form_step6') != '1':
        return None
    from routes_forms import FIXED_IDENTITY, chosen_form_fields, stored_member_fields
    members = stored_member_fields({'usn': form.get('member_usn'), 'phone': form.get('member_phone'),
                                    'jersey_name': form.get('member_jersey_name')})
    try:
        raw = json.loads(form.get('form_step6_json') or '[]')
    except json.JSONDecodeError:
        raw = None
    if not isinstance(raw, list):
        return {'fields': [], 'member_fields': members, 'problem': "the questions couldn't be read; please add them again."}
    fixed_ids = {fid for ids, _ in FIXED_IDENTITY for fid in ids}
    asked = [f for f in raw if isinstance(f, dict) and str(f.get('id') or '') not in fixed_ids
             and str(f.get('label') or '').strip()]
    if len(asked) > 60:
        return {'fields': [], 'member_fields': members, 'problem': 'a form can have at most 60 questions.'}
    fields, problem = chosen_form_fields([dict(f) for _, f in FIXED_IDENTITY] + asked)
    return {'fields': fields, 'member_fields': members, 'problem': problem}


def _form_outline(ev):
    """An event's registration form as step 6 lists it when editing (UPG-219):
    the questions in the page's order and what each team member is asked."""
    from routes_forms import (_get_form, _simple_schema_fallback, form_sections, member_settings,
                              player_details, sports_team_details, team_limits, LAYOUT_TYPES, MEMBER_DETAILS)
    schema = _get_form(ev['id'], ev) or dict(_simple_schema_fallback(), member_fields=ev.get('form_member_fields'))
    sections = form_sections(schema.get('fields'), bool(schema.get('chosen')))
    questions = [{'label': f.get('label') or f.get('id'), 'required': bool(f.get('required'))}
                 for f in sections['participant'] + sections['details']
                 if f.get('type') not in LAYOUT_TYPES and f.get('id') != 'team_name']
    members = []
    if team_limits(ev)[1] > 1:
        settings = member_settings(schema)
        members = ['Name', 'Email'] + [f"{label} ({settings[key]})" for key, label, _ in MEMBER_DETAILS
                                       if settings[key] != 'off']
        # What the portal asks a sports team by itself (UPG-405, UPG-423), so the outline is the whole form (UPG-428)
        team, player = sports_team_details(ev), player_details(ev)
        if team['logo']:
            questions.append({'label': 'Team logo (asked of every sports team)', 'required': True})
        members += (['Jersey number (required)'] if team['jersey'] else []) \
            + (['Date of birth (optional)'] if player['dob'] else []) \
            + (['Position (optional)'] if player['positions'] else [])
    return {'questions': questions, 'members': members}


def _posted_tools(data):
    """The ticks of a form that has to be shown again. None (the kind's own
    ticks) when it sent none."""
    from services_event_tools import from_old
    if isinstance(data.get('tools'), list):
        return data['tools']
    return from_old(data['features']) if isinstance(data.get('features'), list) else None


def _render_wizard(values=None, errors=None, parent=None, status=200, editing=None):
    import services_event_tools as event_tools
    from services_event_types import get_type, grouped, suggested_questions, CATEGORIES, TYPES
    profile = {}
    try:
        u_doc = db.collection('users').document(session.get('user_id', '')).get()
        profile = (u_doc.to_dict() or {}) if u_doc.exists else {}
    except Exception:
        pass
    suggestions = {} if editing else {k: q for k, t in TYPES.items() if (q := suggested_questions(t))}
    # The ticks: what was posted or saved, else the chosen kind's own
    kind = (values or {}).get('event_type')
    spec = get_type(kind) if kind or not parent else {'key': '', 'fest': False}
    picked = (values or {}).get('tools')
    on_tools = event_tools.clean(picked) if isinstance(picked, list) else event_tools.default_tools(spec)
    templates = []
    if not (editing or errors):   # start from a saved set-up instead (UPG-586)
        import services_event_templates as event_templates
        templates = [dict(t, holds=event_templates.summary(t)) for t in
                     event_templates.visible(db, session.get('user_id', ''), fests=not parent)]
    return render_template('spoc/create_event.html', templates=templates,
                           rooms=_rooms(), groups=grouped(), types=TYPES,
                           categories=CATEGORIES, values=values or {}, errors=errors or [],
                           parent=parent, fests=[] if editing else _my_fests(), editing=editing,
                           profile_phone=profile.get('phone', ''),
                           suggestions=suggestions,                                   # UPG-219
                           tools=event_tools.TOOLS, on_tools=on_tools,                # UPG-583
                           tool_defaults={k: event_tools.default_tools(t) for k, t in TYPES.items()},
                           prize_tools=' '.join(event_tools.COMPETING), is_fest=spec['fest'],
                           form_outline=_form_outline(editing) if editing else None,  # UPG-219
                           today=datetime.date.today().isoformat()), status


@spoc_bp.route('/event-picture', methods=['POST'])
@login_required
@role_required('ClubSPOC')
@limiter.limit("120 per hour", key_func=lambda: f"picture:{session.get('user_id')}")
def event_picture():
    """Keep a picture chosen for an event and say its address; the form that asked saves it (UPG-867)."""
    import services_event_picture as pictures
    upload = request.files.get('picture')
    try:
        url = pictures.store(upload.read(pictures.MAX_BYTES + 1) if upload else b'')
    except pictures.PictureError as exc:
        return jsonify(success=False, error=str(exc)), 400
    return jsonify(success=True, url=url)


@spoc_bp.route('/create_event', methods=['GET', 'POST'])
@login_required
@role_required('ClubSPOC')
def create_event():
    from services_event_types import parse_form, get_type
    parent_id = (request.values.get('parent_event_id') or request.args.get('parent') or '').strip()
    parent, parent_error = _fest_for(parent_id)
    if parent_id and not parent:
        flash(parent_error, 'danger')
        return redirect('/spoc/dashboard')

    if request.method == 'GET':
        values = {}
        if request.args.get('type'):
            values['event_type'] = request.args.get('type')
        return _render_wizard(values=values, parent=parent)

    data, errors, warnings = parse_form(request.form, parent=parent)
    spec = get_type(data['event_type'])
    values = request.form.to_dict()
    values['allowed_participants'] = request.form.getlist('allowed_participants')
    values['allowed_years'] = request.form.getlist('allowed_years')
    values['ticket_types'] = data.get('ticket_types') or []   # UPG-155
    values['tools'] = _posted_tools(data)   # UPG-583

    # Room conflict check on create (UPG-09)
    room_id = (request.form.get('room_id') or '').strip()
    start_time_val = (data['start_datetime'] or '').replace('T', ' ')[:16]
    end_time_val = (data['end_datetime'] or start_time_val).replace('T', ' ')[:16]
    if room_id and start_time_val and not errors:
        from services_venue import check_room_conflict
        has_clash, clash_info = check_room_conflict(db, room_id=room_id, start_time=start_time_val,
                                                    end_time=end_time_val)
        if has_clash:
            errors.append((clash_info or {}).get('message', 'That room is already booked at that time.'))

    # Step 6's questions are the registration form, exactly as listed (UPG-219)
    step6 = _step6_form(request.form) if not spec['fest'] else None
    if step6 and step6['problem']:
        errors.append(f"Registration form: {step6['problem']}")

    if errors:
        if request.is_json or 'json' in request.headers.get('Accept', ''):
            return jsonify({'status': 'error', 'errors': errors}), 400
        return _render_wizard(values=values, errors=errors, parent=parent, status=400)

    try:
        unit = (parent or {}).get('org_unit_id') or _owner_unit()
        profile_phone = ''
        u_doc = db.collection('users').document(session.get('user_id', '')).get()
        if u_doc.exists:
            profile_phone = (u_doc.to_dict() or {}).get('phone', '') or ''
        contact = data.pop('contact')
        event_data = dict(data)
        department = ''
        try:
            dep_doc = db.collection('users').document(session.get('user_id', '')).get()
            department = ((dep_doc.to_dict() or {}).get('department') or '') if dep_doc.exists else ''
        except Exception:
            pass
        event_data.update({
            'organization_id': 'default',
            'org_unit_id': unit,
            'department': (parent or {}).get('department') or department,
            'status': 'draft',
            'spoc_id': session['user_id'],
            'organizer': {
                'name': session.get('name'),
                'email': session.get('user_id'),
                # The box shows the profile's number; emptied, no number is shown (UPG-749)
                'phone': contact.get('phone') or ('' if 'contact_phone' in request.form else profile_phone),
                'group_link': contact.get('group_link', ''),
            },
            'created_at': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'results_published': False,
            'warnings': warnings,
        })
        if event_data['is_placement']:   # the kind, or the SPOC's tick on any kind (UPG-582)
            event_data['placement'] = __import__('services_placement').from_form(request.form)
        if room_id:
            event_data['room_id'] = room_id
            rdoc = db.collection('rooms').document(room_id).get()
            if rdoc.exists:
                event_data['room_name'] = (rdoc.to_dict() or {}).get('name')
                if not event_data.get('venue'):
                    event_data['venue'] = event_data['room_name']

        # The catalogue preset's workflow, judging and certificate settings; never its prices
        from services_event_types import apply_preset
        preset_fields = apply_preset(event_data, spec)

        _, new_ref = db.collection('events').add(event_data)
        new_event_id = new_ref.id
        services_staff.refresh(db, *services_staff.people(event_data))   # a student named coordinator (UPG-630)

        if room_id and start_time_val:
            from services_venue import create_or_update_venue_booking
            try:
                create_or_update_venue_booking(db, room_id=room_id, start_time=start_time_val,
                                               end_time=end_time_val, event_id=new_event_id, status="tentative",
                                               notes=f"Tentative booking for event '{event_data['title']}'")
            except Exception as b_exc:
                current_app.logger.warning("Tentative room booking failed: %s", b_exc)

        if step6:
            # The SPOC's form from step 6, and nothing else (UPG-219)
            db.collection('event_forms').document(new_event_id).set({
                'event_id': new_event_id, 'form_type': 'custom', 'fields': step6['fields'],
                'created_by': session.get('user_id'),
                'created_at': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'source': 'wizard',
            })
            db.collection('events').document(new_event_id).update({
                'has_custom_form': True, 'form_type': 'custom', 'form_chosen': True,
                'form_member_fields': step6['member_fields'],
            })
        else:
            # Without step 6's list (the API, older scripts): the posted fields, else the preset's
            form_fields = []
            source = ''
            try:
                form_fields = json.loads(request.form.get('auto_form_json', '').strip() or '[]')
                source = 'wizard'
            except json.JSONDecodeError:
                form_fields = []
            if not (isinstance(form_fields, list) and form_fields) and preset_fields:
                form_fields = preset_fields
                source = 'template'
            if isinstance(form_fields, list) and form_fields:
                db.collection('event_forms').document(new_event_id).set({
                    'event_id': new_event_id, 'form_type': 'custom', 'fields': form_fields,
                    'created_by': session.get('user_id'),
                    'created_at': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    'source': source,
                })
                db.collection('events').document(new_event_id).update({'has_custom_form': True})

        log_action(db, "EVENT_CREATED", f"{session.get('user_id')} created draft '{event_data['title']}' "
                                        f"({event_data['event_type']}) {new_event_id}")
        flash(f"Draft saved: '{event_data['title']}'. Check it below, then publish.", "success")
        return redirect(f'/spoc/event/{new_event_id}/review')
    except Exception as e:
        current_app.logger.exception("Event creation failed")
        if request.is_json or 'json' in request.headers.get('Accept', ''):
            return jsonify({'status': 'error', 'errors': ["The event couldn't be saved. Please try again."]}), 500
        return _render_wizard(values=values, errors=["The event couldn't be saved. Please try again."],
                              parent=parent, status=500)


def _review_checklist(ev, sub_events):
    """What a SPOC should fix or know before publishing: (level, message) pairs."""
    from services_event_types import get_type
    spec = get_type(ev.get('event_type'))
    items = [('warning', w) for w in (ev.get('warnings') or [])]
    if not ev.get('date'):   # a copy or a template's event (UPG-586)
        items.append(('warning', 'No date yet. Choose it with Edit, step 3; the event can go live after that.'))
    if any(isinstance(s, dict) and s.get('name') and not s.get('date') for s in ev.get('plan') or []):
        items.append(('info', "Some stages have no date yet. Add them with Edit, step 3."))
    if ev.get('made_from') and str(ev.get('status') or '').lower() == 'draft':
        items.append(('info', 'Started from another event: check the description, rules and banner for old names and dates.'))
    if not ev.get('banner_url'):
        items.append(('info', 'No banner image: the event card will show its category icon.'))
    if len((ev.get('description') or '').strip()) < 40 and not spec['fest']:
        items.append(('warning', 'The description is very short. Say what happens and who it is for.'))
    if spec['fest']:
        if not sub_events:
            items.append(('warning', 'This fest has no events yet. Add the competitions and shows it holds.'))
    else:
        from services_event_tools import chosen
        ticks = chosen(ev)
        judged = (ev.get('competitive') and spec['group'] != 'sports') if ticks is None else 'judging' in ticks
        from services_event_types import act_size_problem
        if act_size_problem(ev):   # UPG-684
            items.append(('warning', act_size_problem(ev)))
        if judged and not ev.get('judging_criteria'):
            from services_cultural import standard_criteria
            usual = ', '.join(c['name'] for c in standard_criteria(ev))   # UPG-701
            items.append(('info', f'No judging criteria typed, so judges mark on the usual set: {usual}.') if usual
                         else ('warning', 'No judging criteria yet: judges will score without a rubric.'))
        named = (ev.get('details') or {})
        if spec['group'] == 'learning' and not (named.get('speaker') or named.get('trainer')
                                                or named.get('resource_persons')) and spec['details']:
            items.append(('warning', 'No speaker or trainer named yet. Participants like to know who is presenting.'))
        if not ev.get('coordinators'):
            items.append(('info', 'No coordinators added. You can appoint staff from the console later.'))
        if not ev.get('has_custom_form'):
            items.append(('info', 'Registrations will use the standard form (name, email, phone, USN).'))
        if (ev.get('event_mode') in ('online', 'hybrid')) and not ev.get('online_link'):
            items.append(('warning', 'No online meeting link yet. Add it before the event day.'))
        if not (ev.get('organizer') or {}).get('phone'):
            sees = 'your email and the group link' if (ev.get('organizer') or {}).get('group_link') else 'your email'
            items.append(('info', f'No contact phone: participants see {sees}, and no number to call.'))
    return items


@spoc_bp.route('/event/<event_id>/review')
@login_required
@role_required('ClubSPOC')
def review_event(event_id):
    from services_permission import can
    from services_event_types import get_type, id_variants
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if not can(session, 'edit_event', ev, db=db):
        abort(403)
    sub_events = []
    if ev.get('is_fest'):
        sub_events = sorted([dict(d.to_dict() or {}, id=d.id) for d in
                             db.collection('events').where('parent_event_id', 'in', id_variants(doc.id)).stream()],
                            key=lambda e: (str(e.get('date') or ''), str(e.get('time') or '')))
    parent = None
    if ev.get('parent_event_id'):
        p_doc = db.collection('events').document(ev['parent_event_id']).get()
        parent = dict(p_doc.to_dict() or {}, id=p_doc.id) if p_doc.exists else None
    from services_event_types import type_label
    from services_spoc_panel import own_stage_labels
    import services_approval
    import services_event_tools as event_tools
    import services_reach
    # A list the organiser typed that couldn't be saved comes back to be fixed (UPG-270)
    typed = session.pop('invited_typed', None) or {}
    from services_payments import nobody_can_pay
    return render_template('spoc/review_event.html', ev=ev, nobody_can_pay=nobody_can_pay(ev), own_stages=own_stage_labels(), spec=get_type(ev.get('event_type')),
                           type_label=type_label, invited_text=services_reach.invited_text(ev),
                           invited_typed=typed.get('text') if typed.get('event_id') == event_id else None,
                           checklist=_review_checklist(ev, sub_events), sub_events=sub_events,
                           parent=parent, approval_chain=services_approval.get_chain(db),
                           tools=[t[1] for t in event_tools.TOOLS if t[0] in (event_tools.chosen(ev) or ())])   # UPG-583


@spoc_bp.route('/event/<event_id>/setup', methods=['GET', 'POST'])
@login_required
@role_required('ClubSPOC')
def event_setup(event_id):
    """Edit any event in the same wizard it was created with (UPG-73). Status,
    owner, unit, registrations and the registration form are left alone."""
    from services_permission import can
    from services_event_types import parse_form, form_values, get_type
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if not can(session, 'edit_event', ev, db=db):
        abort(403)
    parent, _ = _fest_for(ev.get('parent_event_id'), need_edit=False)

    if request.method == 'GET':
        return _render_wizard(values=form_values(ev), parent=parent, editing=ev)

    data, errors, warnings = parse_form(request.form, parent=parent)
    if get_type(data['event_type'])['fest'] != bool(ev.get('is_fest')):
        errors.append("A fest can't become a single event, or the other way round.")
    room_id = (request.form.get('room_id') or '').strip()
    start = (data['start_datetime'] or '').replace('T', ' ')[:16]
    end = (data['end_datetime'] or start).replace('T', ' ')[:16]
    if room_id and start and not errors:
        from services_venue import check_room_conflict
        clash, info = check_room_conflict(db, room_id=room_id, start_time=start, end_time=end,
                                          exclude_event_id=event_id)
        if clash:
            errors.append((info or {}).get('message', 'That room is already booked at that time.'))
    if errors:
        values = request.form.to_dict()
        values['allowed_participants'] = request.form.getlist('allowed_participants')
        values['allowed_years'] = request.form.getlist('allowed_years')
        values['ticket_types'] = data.get('ticket_types') or []   # UPG-155
        values['tools'] = _posted_tools(data)   # UPG-583
        return _render_wizard(values=values, errors=errors, parent=parent, editing=ev, status=400)

    contact = data.pop('contact')
    data.pop('parent_event_id', None)
    organizer = dict(ev.get('organizer') or {})
    organizer.update(phone=contact.get('phone') or ('' if 'contact_phone' in request.form else organizer.get('phone', '')),
                     group_link=contact.get('group_link', ''))
    from services_event_tools import drop_unasked
    if 'features' in data and 'tools' not in data:   # a form with the five older ticks: they decide
        data['tools'] = None
    updates = drop_unasked(dict(data, organizer=organizer, warnings=warnings, room_id=room_id or None))
    if data['is_placement']:   # the kind, or the SPOC's tick on any kind (UPG-582)
        from services_placement import from_form as placement_from_form, settings as placement_settings
        updates['placement'] = placement_from_form(request.form, placement_settings(ev))
    if room_id:
        rdoc = db.collection('rooms').document(room_id).get()
        if rdoc.exists:
            updates['room_name'] = (rdoc.to_dict() or {}).get('name')
            if not updates.get('venue'):
                updates['venue'] = updates['room_name']
    from services_cultural import moved_stage
    updates.update(moved_stage(ev, updates))   # the running order goes with the event (UPG-699)
    db.collection('events').document(event_id).update(updates)
    if sorted(updates.get('coordinators') or []) != sorted(ev.get('coordinators') or []):   # UPG-630
        services_staff.refresh(db, *services_staff.people(ev), *services_staff.people(updates))
    from services_venue import move_booking, notify_event_details_changed
    not_moved = move_booking(db, event_id, {**ev, **updates})   # the room goes with the event (UPG-651)
    if not_moved:
        flash(not_moved, "warning")
    try:
        notify_event_details_changed(db, event_id=event_id, previous_data=ev, new_data={**ev, **updates})
    except Exception as exc:
        current_app.logger.warning("Change notice failed for %s: %s", event_id, exc)
    log_action(db, "EVENT_UPDATED", f"{session.get('user_id')} updated {event_id} in the wizard")
    flash("Changes saved.", "success")
    return redirect(f'/spoc/event/{event_id}/review')


@spoc_bp.route('/event/<event_id>/tools', methods=['GET', 'POST'])
@login_required
@role_required('ClubSPOC')
def event_tools_page(event_id):
    """Add or remove the event's tools at any time, published or not (UPG-583).
    Only the ticks change: an unticked tool is hidden and keeps what it holds."""
    import services_event_tools as event_tools
    event = _event_or_abort(event_id, 'edit_event')
    if event.get('is_fest'):
        flash("A fest has no tools of its own. Choose the tools on each of its events.", "info")
        return redirect(f'/spoc/event/{event_id}/review')
    on = before = event_tools.form_tools(event)
    placement = event.get('placement') if isinstance(event.get('placement'), dict) else {}
    company, errors = str(placement.get('company') or ''), []
    if request.method == 'POST':
        on = event_tools.clean(request.form.getlist('tools'))
        company = (request.form.get('placement_company') or company).strip()[:200]
        if 'placement' in on and not company:
            errors.append("Type the company's name for the placement drive.")
        if not errors:
            updates = event_tools.updates(on)
            if 'placement' in on:
                updates['placement'] = dict(placement, company=company)
            db.collection('events').document(event_id).update(updates)
            added = [event_tools.NAMES[k] for k in on if k not in before]
            removed = [event_tools.NAMES[k] for k in before if k not in on]
            log_action(db, "EVENT_TOOLS", f"{session.get('user_id')} set the tools of {event_id}: {', '.join(on) or 'none'}")
            said = [f"Added: {', '.join(added)}." if added else '', f"Hidden: {', '.join(removed)}." if removed else '']
            flash(' '.join(s for s in said if s) or "Nothing changed.", "success")
            return redirect(f'/spoc/event/{event_id}/tools')
    saved = event_tools.event_tools(event)
    return render_template('spoc/event_tools.html', event=event, tools=event_tools.TOOLS, on=on, errors=errors,
                           company=company, links=event_tools.console_links(event),
                           asks_more=event_tools.competing(saved) and not errors), 400 if errors else 200


@spoc_bp.route('/event/<event_id>/publish', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def publish_event(event_id):
    """Draft → published → registration open; a unit event that needs approval
    goes to pending_approval instead. Fests are published without registration."""
    from services_permission import can
    from services_workflow import WorkflowEngine, WorkflowError
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if not can(session, 'edit_event', ev, db=db):
        abort(403)
    status = str(ev.get('status') or 'draft').lower()
    if status not in ('draft', 'published'):
        flash("This event is already published.", "info")
        return redirect(f'/spoc/event/{event_id}/review')
    actor = session.get('user_id')
    try:
        if status == 'draft':
            unit = str(ev.get('org_unit_id') or '').lower()
            import services_approval
            chain = services_approval.get_chain(db)
            needs_approval = bool(chain) or (
                unit not in ('', 'central', 'none') and not can(session, 'approve_event', ev, db=db))
            if needs_approval:
                WorkflowEngine.transition_event(db, event_id=event_id, target_state='pending_approval',
                                                actor_id=actor, actor=session, metadata={'source': 'review'})
                services_approval.start(db, event_id)
                if chain:
                    flash(f"Sent for approval. {len(chain)} step(s), starting with {chain[0]['name']}.", "success")
                else:
                    flash("Sent for approval. It goes live once your unit approves it.", "success")
                return redirect(f'/spoc/event/{event_id}/review')
            WorkflowEngine.transition_event(db, event_id=event_id, target_state='published',
                                            actor_id=actor, actor=session, metadata={'source': 'review'})
        if not ev.get('is_fest'):
            WorkflowEngine.transition_event(db, event_id=event_id, target_state='registration_open',
                                            actor_id=actor, actor=session, metadata={'source': 'review'})
            flash(f"Published. Registration for '{ev.get('title')}' is open.", "success")
        else:
            flash(f"Fest '{ev.get('title')}' is published. Publish each of its events when ready.", "success")
        log_action(db, "EVENT_PUBLISHED", f"{actor} published {event_id}")
    except WorkflowError as exc:
        flash(str(exc), "danger")
    return redirect(f'/spoc/event/{event_id}/review')


# --- 2B. TRANSITION EVENT STATE (UNIVERSAL WORKFLOW) ---
@spoc_bp.route('/event/<event_id>/transition', methods=['POST'])
@spoc_bp.route('/transition_event/<event_id>', methods=['POST'], endpoint='transition_event_legacy')
@login_required
@role_required('ClubSPOC')
def transition_event(event_id):
    import services_spoc_panel
    target_state = request.form.get('target_state')
    actor_id = session.get('user_id')

    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    ev_data = doc.to_dict() or {}
    ev_data['id'] = event_id

    from services_permission import can
    if not can(session, 'edit_event', ev_data, db=db):
        flash("Not authorised to modify this event.", "danger")
        return redirect('/spoc/dashboard')

    try:
        from services_workflow import WorkflowEngine
        WorkflowEngine.transition_event(
            db,
            event_id=event_id,
            target_state=target_state,
            actor_id=actor_id,
            metadata={'source': 'spoc_ui'}
        )
        words = services_spoc_panel.status_badge(dict(ev_data, status=target_state))[0]
        flash(f"Done. The event now shows as: {words}.", "success")
        if target_state == 'cancelled' and any(
                float((r.to_dict() or {}).get('amount_paid') or 0) > 0
                for r in db.collection('registrations').where('event_id', '==', event_id).stream()):
            flash(f"This event has paid registrations. Refund them at /admin/events/{event_id}/refunds.", "warning")
        ev_data['status'] = target_state
    except Exception as e:
        flash(str(e), "warning")

    return redirect(_on_console(event_id, ev_data))

# --- 3. EXPORTS AND THE EVENT REPORT (one service, UPG-03) ---
# Anyone with export_data on the event: its owner, unit admins, assigned
# coordinators; everyone else gets 403.
def _export_name(event, suffix):
    title = re.sub(r'[^A-Za-z0-9_-]+', '_', str(event.get('title', 'Event'))).strip('_') or 'Event'
    return f"{title}_{suffix}"


@spoc_bp.route('/export_csv/<event_id>')
@login_required
def export_csv(event_id):
    import services_export
    event = _event_or_abort(event_id, 'export_data')
    columns, rows = services_export.registration_table(db, event_id)   # read once: columns follow the data (UPG-222)
    return Response(services_export.to_csv(rows, columns), mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename={_export_name(event, "Registrations.csv")}'})


@spoc_bp.route('/export_excel/<event_id>')
@login_required
def export_excel(event_id):
    import services_export
    event = _event_or_abort(event_id, 'export_data')
    return Response(services_export.registrations_xlsx(db, event_id), mimetype=XLSX_MIMETYPE,
                    headers={'Content-Disposition': f'attachment; filename={_export_name(event, "Registrations.xlsx")}'})


@spoc_bp.route('/event_report/<event_id>')
@login_required
def event_report(event_id):
    """Registrations against attendance by department and year, feedback and winners."""
    import services_export
    event = _event_or_abort(event_id, 'export_data')
    log_action(db, "EVENT_REPORT", f"{session.get('user_id')} downloaded the report for event {event_id}")
    return Response(services_export.event_report_xlsx(db, event_id), mimetype=XLSX_MIMETYPE,
                    headers={'Content-Disposition': f'attachment; filename={_export_name(event, "Report.xlsx")}'})


@spoc_bp.route('/export/department_activity')
@spoc_bp.route('/export/activity_points')
@login_required
@role_required('ClubSPOC')
def spoc_export_department_activity():
    user_doc = db.collection('users').document(session.get('user_id', '')).get()
    dept = request.args.get('department') or (user_doc.to_dict().get('department') if user_doc.exists else None)
    fmt = request.args.get('format', 'csv').lower()
    from flask import Response
    import services_export
    if fmt == 'xlsx':
        data = services_export.department_activity_xlsx(db, dept, request.args.get('participant_type'))
        return Response(
            data,
            mimetype=XLSX_MIMETYPE,
            headers={'Content-Disposition': f'attachment; filename="activity_ledger_{dept or "all"}.xlsx"'}
        )
    data = services_export.department_activity_csv(db, dept, request.args.get('participant_type'))
    return Response(
        data,
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="activity_ledger_{dept or "all"}.csv"'}
    )


# --- 4. RESULTS DASHBOARD ---
@spoc_bp.route('/analytics')
@login_required
@role_required('ClubSPOC')
def analytics():
    """The SPOC's own events on the analytics page (UPG-83)."""
    from services_insights import build
    from services_permission import can
    events = []
    for e in db.collection('events').stream():
        d = e.to_dict() or {}
        d['id'] = e.id
        if can(session, 'view_analytics', d, db=db):
            events.append(d)
    ids = {e['id'] for e in events}
    regs = [r.to_dict() or {} for r in db.collection('registrations').stream()]
    regs = [r for r in regs if str(r.get('event_id') or '') in ids]
    data = build(events, regs, period=request.args.get('period', '30'),
                 category=(request.args.get('category') or '').strip())
    return render_template('analytics/hub.html', data=data, scope='spoc', action_url='/spoc/analytics')


@spoc_bp.route('/results/<event_id>')
@login_required
@role_required('ClubSPOC')
def event_results(event_id):
    from services_permission import can
    # 1. Fetch Event
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    event = event_doc.to_dict() or {}
    event['id'] = event_id
    if not can(session, 'publish_results', event, db=db) and not can(session, 'view_analytics', event, db=db):
        abort(403)

    # 2. One ranking for every board (UPG-84): scored teams ranked, the rest listed apart
    from services_leaderboard import for_event, no_places, podium
    rows = for_event(db, event_id, include_unscored=True)
    leaderboard = [r for r in rows if r['rank'] is not None]
    event['unplaced'] = '' if leaderboard else no_places(event, [])
    unscored = [r for r in rows if r['rank'] is None]
    scores = [r['score'] for r in leaderboard]
    summary = {
        'scored': len(leaderboard), 'unscored': len(unscored),
        'top': leaderboard[0]['score_text'] if leaderboard else '—',
        'average': round(sum(scores) / len(scores), 2) if scores else None,
        'judges': max((r['judges'] for r in leaderboard), default=0),
        'max': max(scores, default=0),
    }
    import services_event_tools
    return render_template('spoc/results.html', event=event, leaderboard=leaderboard, judged=services_event_tools.judged(event),
                           unscored=unscored, podium=podium(leaderboard), summary=summary)


# --- 5. QR SCANNER PAGE ---
@spoc_bp.route('/scan/<event_id>')
@login_required
@role_required('ClubSPOC')
def scan_page(event_id):
    import services_sessions
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    event = event_doc.to_dict() or {}
    event['id'] = event_id
    if not can(session, 'check_in', event, db=db):
        abort(403)

    regs_query = db.collection('registrations').where('event_id', '==', event_id).stream()
    registrations = []
    for r in regs_query:
        d = r.to_dict()
        registrations.append({
            'id': r.id,
            'reg_id': d.get('reg_id') or r.id,  # the ID in the ticket, which a scan reports (UPG-02)
            'lead_name': d.get('lead_name', ''),
            'lead_email': d.get('lead_email', ''),
            'team_name': registration_state.own_team(d.get('team_name')),
            'attendance': d.get('attendance', 'Absent'),
            'checkin_time': d.get('checkin_time', ''),
            'delivery_status': d.get('delivery_status') or d.get('email_status') or 'Unknown'
        })

    total_count = len(registrations)
    present_count = sum(1 for r in registrations if r.get('attendance') == 'Present')
    today_str      = datetime.datetime.now().strftime('%Y-%m-%d')
    event_date_str = str(event.get('date', ''))[:10]
    # First day to last day, in India; after it the SPOC marks people present by hand (UPG-378)
    window = registration_state.checkin_window(event)
    return render_template(
        'spoc/scan.html',
        event=FirebaseWrapper(event_id, event),
        event_id=event_id,
        present_count=present_count,
        total_count=total_count,
        event_date=event_date_str,
        today=today_str,
        scanning_open=(window['key'] == 'open'),
        checkin=window,
        registrations=registrations,
        sessions=services_sessions.sessions_for(event),   # session mode (UPG-159)
    )


# --- 6. QR CHECK-IN API ---
@spoc_bp.route('/api/checkin/<event_id>/<reg_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def api_checkin(event_id, reg_id):
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        return jsonify({'status': 'invalid', 'message': 'Event not found'}), 404
    event = event_doc.to_dict() or {}
    event['id'] = event_id
    if not can(session, 'check_in', event, db=db):
        return jsonify({'status': 'unauthorized', 'message': 'Not your event'}), 403

    # From the event's first day to its last, in India (UPG-378); it was only the
    # first day, by the server's clock, so day two of a two-day event was refused
    window = registration_state.checkin_window(event)
    body = request.get_json(silent=True) or {}
    late = window['key'] == 'over' and str(body.get('late') or '').lower() in ('1', 'true', 'yes')
    if window['key'] == 'before':
        return jsonify({'status': 'locked', 'message': f"Check-in opens on {window['first']}."}), 403
    if window['key'] == 'over' and not late:
        return jsonify({'status': 'locked', 'message': f"The event ended on {window['last']}. "
                        "Use Mark present on the list for someone who came but wasn't scanned."}), 403

    reg_doc = db.collection('registrations').document(reg_id).get()
    if not reg_doc.exists:
        return jsonify({'status': 'invalid', 'message': 'Ticket not found'}), 404

    reg = reg_doc.to_dict()
    if reg.get('event_id') != event_id:
        return jsonify({'status': 'invalid', 'message': 'Ticket is for a different event'}), 400
    if late:
        return _late_checkin(event_id, event, reg_id, reg,
                             override=str(body.get('override_entry_list') or '').lower() in ('1', 'true', 'yes'))

    round_to_scan = 1
    try:
        if request.is_json:
            round_to_scan = int(request.json.get('round', 1))
        elif request.args.get('round'):
            round_to_scan = int(request.args.get('round', 1))
    except Exception:
        pass

    # The same refusals as every other scanner (routes_ticket.check_in)
    reg_status = str(reg.get('status') or '').strip().lower()
    if reg_status in ('cancelled', 'refunded'):
        return jsonify({'status': 'cancelled', 'message': f'This registration was {reg_status}; no entry.'}), 409
    if reg_status in ('waitlisted', 'pending', 'pending_payment'):
        return jsonify({'status': 'not_confirmed', 'message': 'This registration is not confirmed yet; no entry.'}), 409
    from routes_ticket import payment_allows_entry
    import services_entry
    if not payment_allows_entry(reg, event):
        return jsonify({'status': 'unpaid', 'message': 'Payment pending; entry cannot be granted.'}), 402
    if not services_entry.may_enter(event, reg):
        return jsonify({'status': 'not_selected', 'message': services_entry.REFUSED}), 409

    if reg.get('is_eliminated'):
        return jsonify({
            'status': 'eliminated',
            'message': 'Participant is eliminated and cannot progress to subsequent rounds.'
        }), 403

    days = services_entry.days_with_today(event, reg)
    if reg.get('attendance') == 'Present' and (reg.get('current_round') or 1) >= round_to_scan:
        before = sorted(reg.get('attendance_days') or [])
        if days != before:
            # Another day of the event (UPG-379). One checked in before days were
            # recorded counts today as that day, as the shared check-in does.
            db.collection('registrations').document(reg_id).update({'attendance_days': days})
            if before:
                log_action(db, "CHECKIN", f"Reg {reg_id} checked in for another day, {days[-1]} (spoc)")
                return jsonify({
                    'status':       'success',
                    'message':      f'Entry granted (day {len(days)}).',
                    'name':         reg.get('lead_name', ''),
                    'team':         registration_state.own_team(reg.get('team_name')),
                    'members':      len(reg.get('members') or []),
                    'checkin_time': reg.get('checkin_time', ''),
                }), 200
        return jsonify({
            'status':       'already_in',
            'message':      f'Already checked in for Round {round_to_scan}',
            'name':         reg.get('lead_name', ''),
            'team':         registration_state.own_team(reg.get('team_name')),
            'checkin_time': reg.get('checkin_time', ''),
        }), 200

    checkin_time = datetime.datetime.now().strftime("%H:%M:%S")
    db.collection('registrations').document(reg_id).update({
        'attendance':   'Present',
        'checkin_time': checkin_time,
        'attendance_days': days,
        'current_round': round_to_scan,
    })

    # Award +150 XP for check-in
    try:
        from routes_gamification import award_xp
        award_xp(reg.get('lead_email'), 150)
    except Exception as e:
        pass

    return jsonify({
        'status':       'success',
        'message':      'Entry granted',
        'name':         reg.get('lead_name', ''),
        'team':         registration_state.own_team(reg.get('team_name')),
        'members':      len(reg.get('members') or []),
        'checkin_time': checkin_time,
    }), 200


def _late_checkin(event_id, event, reg_id, reg, override=False):
    """After the event: the SPOC marks someone who came but wasn't scanned as
    present, so the certificates count them (UPG-378). Not a cancelled team. A
    team the entry list leaves out (not selected, or out in a round) only once
    the SPOC confirms it came (UPG-380); who marked whom is kept."""
    import services_entry
    if services_entry.inactive(reg):
        return jsonify({'status': 'invalid', 'message': "This registration is cancelled: it can't be marked present."}), 409
    name, team = reg.get('lead_name', ''), registration_state.own_team(reg.get('team_name'))
    off_list = not services_entry.may_enter(event, reg)
    if off_list and not override:
        why = 'was out of the competition in a round' if reg.get('is_eliminated') else "isn't on the entry list"
        return jsonify({'status': 'not_selected', 'can_override': True, 'name': name, 'team': team,
                        'message': f"{registration_state.team_label(team) or name} {why}. "
                                   "Mark present anyway? Only if you're sure they came."}), 409
    if str(reg.get('attendance') or '').lower() == 'present':
        return jsonify({'status': 'already_in', 'message': 'Already marked present', 'name': name, 'team': team,
                        'checkin_time': reg.get('checkin_time', '')}), 200
    who = session.get('user_id', '')
    stamp = datetime.datetime.now(registration_state.IST).strftime('%Y-%m-%d %H:%M')
    members = [dict(m, attendance='Present') if isinstance(m, dict) else m for m in reg.get('members') or []]
    # the SPOC says they came: every day of the event, so a multi-day event's
    # certificate (80% of its days) counts them
    first = registration_state._day(event.get('date') or event.get('start_datetime'))
    last = registration_state._day(event.get('end_date') or event.get('end_datetime')) or first
    days = ([(first + datetime.timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
            if first and last and last >= first else [])
    updates = {'attendance': 'Present', 'attended': True, 'checkin_time': stamp,
               'checkin_late': True, 'checked_in_by': who}
    if off_list:
        updates['checkin_off_list'] = True          # the SPOC overrode the entry list (UPG-380)
    if days:
        updates['attendance_days'] = sorted(set(list(reg.get('attendance_days') or []) + days))
    if members:
        updates['members'] = members
    db.collection('registrations').document(reg_id).update(updates)
    log_action(db, "LATE_CHECKIN", f"{who} marked {reg_id} ({team or name}) present after the event"
                                   + (" (not on the entry list)" if off_list else ""))
    try:
        _points_for_latecomers(event_id)       # the others have theirs since the event ended (UPG-751)
    except Exception:
        current_app.logger.exception("Points for %s, marked present late, weren't given", reg_id)
    return jsonify({'status': 'success', 'message': 'Marked present after the event', 'name': name, 'team': team,
                    'members': len(members), 'checkin_time': stamp}), 200


# --- 7. END EVENT (send certificates + award achievements) ---
@spoc_bp.route('/end_event/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def end_event(event_id):
    from services_idempotency import claim_submission
    from services_workflow import points_due
    from utils_pagination import ENDED_STATUSES
    before = _event_or_abort(event_id, 'edit_event') or {}  # BLK-17
    status = str(before.get('status') or '').lower()
    if status in ('draft', 'pending_approval', 'cancelled'):
        flash("This event hasn't run, so it can't be ended.", "warning")   # UPG-626
        return redirect(f'/spoc/dashboard#event-{event_id}')
    late = points_due(before)      # finished by its results or by hand, so its points are still to come (UPG-734)
    if status in ENDED_STATUSES and not late:   # an old tab or a second click (UPG-704)
        flash("This event is over already, so nothing was changed.", "info")
        return redirect(f'/spoc/dashboard#event-{event_id}')
    try:
        template_id = request.form.get('template_id', 1)
        try:
            template_id = int(template_id)
        except ValueError:
            template_id = 1
        issued_by = request.form.get('issued_by', '').strip() or 'Dean of Student Affairs'

        db.collection('events').document(event_id).update({
            'status': status if late else 'completed',
            'ended_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'cert_template_id': template_id,
            'cert_issued_by': issued_by,
        })
        # Certificates go out through the one issuing path, in the background (UPG-138)
        import services_certificate_runs
        import services_certificates
        try:
            run = services_certificate_runs.start(db, event_id, session.get('user_id', ''), reason='event ended')
            note, unsent = f" {run['total']} certificates are being issued.", ''
        except services_certificates.CertificateError as exc:
            note, unsent = '', f"Certificates weren't issued: {exc}"
        # Points are given once, also when the event was opened again by mistake or two requests cross (UPG-704)
        if not before.get('ended_at') and claim_submission(f'event-points:{event_id}'):
            db.collection('events').document(event_id).update({'points_by_person': True})
            _award_achievements(event_id)
            flash(f"{'Points and badges are given' if late else 'Event ended and achievements awarded'}.{note}", "success")
        else:
            more = _points_for_latecomers(event_id)
            flash("Event ended. Points and badges were given the first time"
                  + (f"; {more} {'person' if more == 1 else 'people'} checked in since got theirs now" if more else '')
                  + f".{note}", "success")
        if unsent:      # it was the end of a green message, and nobody saw it (UPG-840); it is put right on this page
            flash(unsent, "warning")
            return redirect(f'/certificates/events/{event_id}')
    except Exception as e:
        flash(f"Error ending event: {e}", "danger")
    return redirect(_on_console(event_id, dict(before, status='completed')))   # and not to the list, without it (UPG-840)


def _points_for_latecomers(event_id: str) -> int:
    """People marked present after the event's points were given get theirs (UPG-751).
    An event ended before each entry kept whether it had its points is left as it is."""
    event = db.collection('events').document(event_id).get().to_dict() or {}
    return _award_achievements(event_id) if event.get('points_by_person') else 0


def _award_achievements(event_id: str) -> int:
    """
    Compute final rankings and write XP + badges to each participant's
    user document, once for each entry (UPG-751). Returns how many got theirs now.
    """
    from services_idempotency import claim_submission
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        return 0
    given = 0

    def due(entry):
        """Not given yet, and no other request is giving them at this moment."""
        return not entry['given'] and claim_submission(f"points:{entry['id']}")

    event = event_doc.to_dict() or {}
    category = event.get('category', 'General')

    regs = list(db.collection('registrations')
                  .where('event_id', '==', event_id).stream())

    # The places everyone sees (UPG-681): the published ones, else the boards' own ranking
    from services_export import _ranks
    from services_leaderboard import played_places, score_of
    from services_cultural import marked_on
    entries = [(r.id, r.to_dict() or {}) for r in regs]
    places = _ranks(entries) or played_places(db, event_id, event)   # matches, chess games and finals too (UPG-743)
    out_of = sum(c['max_score'] for c in marked_on(dict(event, id=event_id), db)) or 100
    scored = []
    for reg_id, d in entries:
        score = score_of(d)[0]
        if (score is None and not places.get(reg_id)) or d.get('attendance') != 'Present':
            continue
        scored.append({'email': d.get('lead_email', ''), 'score': score, 'rank': places.get(reg_id),
                       'id': reg_id, 'given': d.get('points_given')})

    top_10_pct_idx = max(1, int(len(scored) * 0.1))

    _CAT_BADGE = {
        'Technical':  ('🔬', 'Technical Champion'),
        'Cultural':   ('🎭', 'Cultural Champion'),
        'Sports':     ('🏅', 'Sports Champion'),
        'Management': ('💼', 'Management Champion'),
    }

    for entry in scored:
        rank = entry['rank']       # None: knocked out, or not placed in the published results
        email = entry['email']
        if not email or not due(entry):
            continue

        xp = 100  # base for attending + scored
        new_badges = []

        if rank == 1:
            xp += 500
            new_badges += [('🏆', 'Event Winner')]
            if category in _CAT_BADGE:
                new_badges.append(_CAT_BADGE[category])
        elif rank == 2:
            xp += 300
            new_badges.append(('🥈', 'Runner Up'))
        elif rank == 3:
            xp += 200
            new_badges.append(('🥉', 'Bronze Finish'))
        elif rank and rank <= top_10_pct_idx + 3:
            xp += 150
            new_badges.append(('⭐', 'Top Performer'))

        if entry['score'] is not None and entry['score'] >= 0.99 * out_of:
            new_badges.append(('🎯', 'Perfect Score'))

        user_ref  = db.collection('users').document(email)
        user_snap = user_ref.get()
        existing  = user_snap.to_dict() if user_snap.exists else {}

        total_xp       = int(existing.get('xp', 0) or 0) + xp
        events_attended = int(existing.get('events_attended', 0) or 0) + 1
        existing_badges = existing.get('badges', [])

        if events_attended >= 5:
            new_badges.append(('🎖️', 'Event Veteran'))
        if events_attended >= 1 and not any(b[1] == 'Rising Star' for b in existing_badges):
            new_badges.append(('🌟', 'Rising Star'))

        # Merge — avoid duplicate badge labels
        existing_labels = {b[1] for b in existing_badges}
        for badge in new_badges:
            if badge[1] not in existing_labels:
                existing_badges.append(badge)
                existing_labels.add(badge[1])

        user_ref.set({
            'xp':              total_xp,
            'events_attended': events_attended,
            'badges':          existing_badges,
        }, merge=True)
        db.collection('registrations').document(entry['id']).update({'points_given': True})
        given += 1

    # Award participation XP to attendees who weren't scored
    marked = {e['email'] for e in scored}
    for reg_id, d in entries:
        if d.get('attendance') != 'Present':
            continue
        email = d.get('lead_email', '')
        if not email or email in marked or not due({'id': reg_id, 'given': d.get('points_given')}):
            continue
        user_ref = db.collection('users').document(email)
        snap = user_ref.get()
        ex   = snap.to_dict() if snap.exists else {}
        user_ref.set({
            'xp':              int(ex.get('xp', 0) or 0) + 50,
            'events_attended': int(ex.get('events_attended', 0) or 0) + 1,
        }, merge=True)
        db.collection('registrations').document(reg_id).update({'points_given': True})
        given += 1
    return given


# --- 8. LIVE ANNOUNCEMENTS ---
@spoc_bp.route('/announce/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def post_announcement(event_id):
    _event_or_abort(event_id, 'edit_event')  # BLK-17
    message  = request.form.get('message', '').strip()
    priority = request.form.get('priority', 'info')
    if not message:
        flash("Announcement cannot be empty.", "warning")
        return redirect('/spoc/dashboard')
    try:
        event_doc = db.collection('events').document(event_id).get()
        event_title = (event_doc.to_dict() or {}).get('title', '') if event_doc.exists else ''
        db.collection('announcements').add({
            'event_id':    event_id,
            'event_title': event_title,
            'message':     message,
            'priority':    priority,
            'spoc_email':  session.get('user_id', ''),
            'timestamp':   datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
        flash("Announcement posted!", "success")
    except Exception as e:
        flash(f"Error: {e}", "danger")
    return redirect('/spoc/dashboard')


@spoc_bp.route('/announcements/feed')
@login_required
@role_required('ClubSPOC')
def announcements_feed():
    """JSON feed of recent announcements for SPOC's events."""
    spoc_id = session.get('user_id')
    event_ids = [
        e.id for e in db.collection('events').where('spoc_id', '==', spoc_id).stream()
    ]
    items = []
    for doc in (db.collection('announcements')
                  .order_by('timestamp', direction='DESCENDING')
                  .limit(20).stream()):
        d = doc.to_dict()
        if d.get('event_id') in event_ids:
            items.append({
                'id':          doc.id,
                'message':     d.get('message', ''),
                'priority':    d.get('priority', 'info'),
                'event_title': d.get('event_title', ''),
                'timestamp':   d.get('timestamp', ''),
            })
    return jsonify(items)


# --- 9b. PUBLIC ANNOUNCEMENTS FEED (participants poll this) ---
@spoc_bp.route('/announcements/public/<event_id>')
def public_announcements(event_id):
    """Public JSON feed of announcements for a given event (no auth needed)."""
    try:
        from google.cloud.firestore_v1.base_query import FieldFilter
    except Exception:
        google = None
    items = []
    for doc in (db.collection('announcements')
                  .where(filter=FieldFilter('event_id', '==', event_id))
                  .limit(20).stream()):
        d = doc.to_dict()
        items.append({
            'id':       doc.id,
            'message':  d.get('message', ''),
            'priority': d.get('priority', 'info'),
            'ts':       d.get('timestamp', ''),
        })
    items.sort(key=lambda x: x['ts'], reverse=True)
    return jsonify(items[:10])


# --- 10. EVENT AGENDA / SCHEDULE BUILDER ---
@spoc_bp.route('/agenda/<event_id>', methods=['GET', 'POST'])
@login_required
@role_required('ClubSPOC')
def manage_agenda(event_id):
    _event_or_abort(event_id, 'edit_event')  # BLK-17
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    import services_runsheet as runsheet
    import services_sessions
    event = event_doc.to_dict() or {}
    event['id'] = event_id
    problems, typed = [], None
    dates = services_sessions.event_dates(event)      # more than one: an item can have a day (UPG-285)

    if request.method == 'POST':
        # Each item is a session with an ID, and optionally an end, room,
        # capacity and hours, for session check-in (UPG-159); and a status,
        # an owner and a staff note for the run sheet (UPG-272)
        rows = []
        agenda = services_sessions.parse_agenda(request.form, rows, days=len(dates))
        fields = runsheet.read_staff_fields(request.form, agenda, rows)
        problems, warnings = runsheet.check(agenda, fields, one_day=not runsheet.multi_day(event), days=len(dates))
        if not problems:
            actor = session.get('user_id', '')
            warnings += runsheet.elsewhere(db, event_id, event, agenda)
            sentences = runsheet.changes(services_sessions.dated(event), services_sessions.dated(event, agenda))
            db.collection('events').document(event_id).update({'agenda': agenda})
            runsheet.save_staff_fields(db, event_id, fields, actor)
            flash("Schedule saved!", "success")
            for warning in warnings[:8]:
                flash("Check this: " + warning['message'], "warning")
            if sentences and request.form.get('announce') == '1':
                told = runsheet.announce(db, event_id, event, sentences, actor)
                flash(f"The change was posted to the event's announcements and sent to {told} registered "
                      f"{'person' if told == 1 else 'people'} as a notification: " + ' '.join(sentences), "info")
            elif sentences:
                flash("Participants were not told about this change (the box was not ticked): " + ' '.join(sentences), "info")
            return redirect(f'/spoc/agenda/{event_id}')
        # nothing is saved; the page comes back with what was typed
        typed = [dict(item, **fields.get(item['id'], {})) for item in agenda]

    fields = runsheet.staff_fields(db, event_id)
    items = typed if typed is not None else [dict(i, **fields.get(str(i.get('id') or ''), {}))
                                             for i in event.get('agenda') or [] if isinstance(i, dict)]
    if typed is None:      # day by day; a day the event no longer has is still shown, to be changed
        items.sort(key=lambda i: i.get('day') or len(dates) + 1)
    wrong = {sid for p in problems for sid in p['ids']}
    people = sorted({str(m.get('name') or m.get('email') or '').strip() for m in event.get('staff') or []
                     if isinstance(m, dict)} - {''})
    return render_template('spoc/agenda.html', event=event, items=items, problems=problems, wrong=wrong,
                           statuses=[(k, runsheet.STATUS_LABELS[k]) for k in services_sessions.STATUSES],
                           people=people, multi_day=runsheet.multi_day(event),
                           days=[(n, services_sessions.day_label(n, day)) for n, day in enumerate(dates, 1)]
                           if len(dates) > 1 else []), (400 if problems else 200)


# --- 11. PUBLISH RESULTS ---
@spoc_bp.route('/leaderboard_visibility/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def leaderboard_visibility(event_id):
    """The organiser shows the event's leaderboard to the public, or hides it
    again (UPG-300). Until then the public boards say it isn't public yet."""
    import services_leaderboard
    _event_or_abort(event_id, 'publish_results')
    public = request.form.get('public') == '1'
    services_leaderboard.set_public(db, event_id, public, session.get('user_id', ''))
    log_action(db, "LEADERBOARD_PUBLIC" if public else "LEADERBOARD_HIDDEN",
               f"{session.get('user_id')} {'showed' if public else 'hid'} the leaderboard of {event_id}")
    flash("The leaderboard is public: anyone with the link and the projector screen see the scores."
          if public else "The leaderboard is hidden: the public sees \"Not public yet\"; staff still see the scores.",
          'success' if public else 'info')
    back = {'rounds': f'/spoc/round_panel/{event_id}', 'hackathon': f'/spoc/hackathon/{event_id}#ranking'}
    return redirect(back.get(request.form.get('back', ''), f'/spoc/results/{event_id}'))


@spoc_bp.route('/publish_results/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def publish_results(event_id):
    _event_or_abort(event_id, 'publish_results')  # BLK-17
    import services_sports
    event = db.collection('events').document(event_id).get().to_dict() or {}
    if services_sports.has_tournament(event):   # a tournament publishes its places (UPG-342)
        try:
            for note in services_sports.publish(db, event_id, session.get('user_id', '')):
                flash(note, 'success')
        except services_sports.TournamentError as exc:
            flash(str(exc), 'warning')
        return redirect(f'/spoc/results/{event_id}')
    import services_leaderboard
    waits = services_leaderboard.needs_tick(db, event_id, request.form)
    if waits:
        flash(waits, 'warning')
        return redirect(f'/spoc/results/{event_id}')
    try:
        # Mark event as "Ended" and "Results Published"
        db.collection('events').document(event_id).update({
            'status': 'completed',
            'results_published': True
        })
        flash("Results have been published to the student portal!", "success")
        from services_workflow import points_due
        if points_due(db.collection('events').document(event_id).get().to_dict()):
            flash("One thing is left: points, badges and certificates. Press “Go to certificates”, then "
                  "“Give points and send certificates”.", "info")
        # Places on each registration, judge-scored or played (a tournament's podium)
        from services_leaderboard import for_event
        for row in for_event(db, event_id):
            if row['rank'] is not None:
                db.collection('registrations').document(row['id']).update({'final_rank': row['rank']})
        _push_results(event_id)
        import services_hackathon
        event = db.collection('events').document(event_id).get().to_dict() or {}
        if services_hackathon.portal_only(event):   # ranks on the page, one email per team lead (UPG-194)
            import services_hackathon_eval
            flash(services_hackathon_eval.publish_results(db, event_id, {**event, 'id': event_id},
                                                          session.get('user_id', ''))['message'], 'info')
        from services_certificate_runs import on_results_published   # position certificates (UPG-124)
        note = on_results_published(db, event_id, session.get('user_id', ''))
        if note:
            flash(note, 'info')
    except Exception as e:
        flash(f"Error: {e}", "danger")

    return redirect(f'/spoc/results/{event_id}')


def _push_results(event_id):
    """Results are out: a push to each registrant's browsers, once (UPG-157).
    None when there is nothing to go and see: no places, and no chess or
    athletics table (UPG-740)."""
    try:
        import services_push
        from services_event_tools import players_page
        from services_leaderboard import for_event
        ev = dict(db.collection('events').document(event_id).get().to_dict() or {}, id=event_id)
        page = players_page(ev)
        if not page and not any(row['rank'] is not None for row in for_event(db, event_id)):
            return
        title = ev.get('title', 'Event')
        services_push.push_to_registrants(db, event_id, 'results', f"Results are out: {title}",
                                          "See where you placed.", page['href'] if page else f"/event/{event_id}")
    except Exception:
        current_app.logger.warning("Results push failed for %s", event_id, exc_info=True)


# --- 12. AI EVENT INTELLIGENCE REPORT ---
@spoc_bp.route('/ai_report/<event_id>')
@login_required
@role_required('ClubSPOC')
def ai_report(event_id):
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    event       = event_doc.to_dict() or {}
    event['id'] = event_id

    if event.get('spoc_id') != session.get('user_id'):
        flash("Not authorised.", "danger")
        return redirect('/spoc/dashboard')

    # ── Build stats ──────────────────────────────────────────────────
    regs = list(db.collection('registrations')
                  .where('event_id', '==', event_id).stream())

    registered  = len(regs)
    attended    = sum(1 for r in regs if r.to_dict().get('attendance') == 'Present')
    att_pct     = round(attended / registered * 100) if registered else 0

    # The shared ranking (UPG-84)
    from services_leaderboard import rank as _rank, score_text
    judge_emails = set()
    for r in regs:
        judge_emails.update(((r.to_dict() or {}).get('scores') or {}).keys())
    scored_rows = [{'team': row['team'], 'lead': row['lead_name'], 'score': row['score'],
                    'score_text': row['score_text'], 'penalty_text': row['penalty_text'], 'tied': row['tied'],
                    'judges': row['judges'], 'attended': row['attended'], 'rank': row['rank']}
                   for row in _rank([dict(r.to_dict() or {}, id=r.id) for r in regs])]
    max_sc = scored_rows[0]['score'] if scored_rows else 100
    for row in scored_rows:
        row['score_pct'] = int(row['score'] / max_sc * 100) if max_sc else 0

    avg_sc  = round(sum(r['score'] for r in scored_rows) / len(scored_rows), 1) if scored_rows else 0
    top_sc  = scored_rows[0]['score'] if scored_rows else 0
    top3    = scored_rows[:3]

    stats = {
        'registered':    registered,
        'attended':      attended,
        'attendance_pct': att_pct,
        'judges_count':  len(judge_emails),
        'avg_score':     score_text(avg_sc),   # as the boards write them, "83" (UPG-756)
        'top_score':     score_text(top_sc),
    }

    # ── Gemini narrative ─────────────────────────────────────────────
    narrative = _generate_ai_narrative(event, stats, scored_rows[:10])

    generated_at = datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    ).strftime('%d %b %Y, %I:%M %p IST')

    import services_event_tools
    return render_template(
        'spoc/ai_report.html',
        event=event, judged=services_event_tools.judged(event),
        stats=stats,
        top3=top3,
        leaderboard=scored_rows,
        narrative=narrative,
        generated_at=generated_at,
    )


def _paragraphs_only(text: str) -> str:
    """The report's words as HTML in which only <p> and <strong> are tags (UPG-851):
    the page shows them as they are, and a team may be called anything."""
    from markupsafe import escape
    safe = str(escape(text))
    for tag in ('p', 'strong'):
        safe = safe.replace(f'&lt;{tag}&gt;', f'<{tag}>').replace(f'&lt;/{tag}&gt;', f'</{tag}>')
    return safe


def _generate_ai_narrative(event: dict, stats: dict, top10: list) -> str:
    """Ask Gemini to write a human-like event debrief."""
    from flask import current_app
    from html import escape as html_escape
    from services_event_tools import judged
    api_key = current_app.config.get('GEMINI_API_KEY', '')
    top_names = ', '.join(r['team'] for r in top10[:5]) if top10 else 'N/A'

    fallback = (
        f"<p><strong>{html_escape(event.get('title') or 'Event')}</strong> concluded with "
        f"<strong>{stats['attended']}</strong> participants present out of "
        f"{stats['registered']} registered ({stats['attendance_pct']}% attendance). "
        f"The event saw strong competition across all teams, with an average score of "
        f"<strong>{stats['avg_score']}</strong> and a top score of "
        f"<strong>{stats['top_score']}</strong>.</p>"
        f"<p>Standout performers included: <strong>{html_escape(top_names)}</strong>.</p>"
        f"<p>Overall the event was a success. The organisers are encouraged to review "
        f"the score distribution and gather feedback to improve future editions.</p>"
    )

    if not api_key:
        return fallback

    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        prompt = (
            f"You are an event analyst writing a concise post-event debrief for "
            f"a college event management report. Write 3 paragraphs in HTML "
            f"(only <p> and <strong> tags). Be specific and data-driven. "
            f"Do not use headings or bullet points.\n\n"
            f"Event: {event.get('title','')}\n"
            f"Category: {event.get('category','')}\n"
            f"Date: {registration_state.day_text(event.get('date'))}\nVenue: {event.get('venue','')}\n"
            f"Registered: {stats['registered']}, Attended: {stats['attended']} "
            f"({stats['attendance_pct']}%)\n"
            f"Scores — Average: {stats['avg_score']}, Top: {stats['top_score']}"
            f"{', Judges: ' + str(stats['judges_count']) if judged(event) else ''}\n"
            f"Top performers: {top_names}\n\n"
            f"Paragraph 1: Summarise the event and overall participation. "
            f"Paragraph 2: Analyse the scoring — competitiveness, standout teams, patterns. "
            f"Paragraph 3: Key takeaway and one actionable recommendation for next edition."
        )
        resp = services_gemini.ask(client, prompt)
        text = (resp.text or '').strip()
        if '<p>' not in text:
            text = ''.join(f'<p>{para.strip()}</p>' for para in text.split('\n\n') if para.strip())
        return _paragraphs_only(text) or fallback
    except Exception:
        return fallback


def _blast_html(event, name, subject, body) -> str:
    """The blast email, the same in the preview and when sent. The lead's name,
    the subject and the message are text, never markup (UPG-200)."""
    from utils_email import _e, _html_wrapper
    return _html_wrapper(f"""
        <p style="color:#475569;">Hello <strong>{_e(name)}</strong>,</p>
        <div style="font-size:14px;color:#334155;line-height:1.75;white-space:pre-wrap;">{_e(body)}</div>
    """, f"{_e(event.get('title', 'Event'))} — {_e(subject)}")


def _blast_people(event_id, event, audience):
    """(email, name) of everyone the email goes to. The question before sending
    counts the same people (UPG-840)."""
    import services_entry
    people = []
    for r in db.collection('registrations').where('event_id', '==', event_id).stream():
        d = r.to_dict() or {}
        if audience != 'all' and str(d.get('status') or '').lower() not in ('confirmed', 'paid', 'free'):
            continue
        if services_entry.left_out(event, d):   # not on the SPOC's entry list (UPG-214)
            continue
        if d.get('lead_email'):
            people.append((d['lead_email'], d.get('lead_name', 'Participant')))
    return people


@spoc_bp.route('/blast_preview/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def blast_preview(event_id):
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        return jsonify({'error': 'Event not found'}), 404

    event = event_doc.to_dict() or {}
    if event.get('spoc_id') != session.get('user_id'):
        return jsonify({'error': 'Not authorized'}), 403

    data = request.get_json(silent=True) or {}
    subject = data.get('subject', '').strip()
    body = data.get('body', '').strip()

    if not subject or not body:
        return jsonify({'error': 'Subject and body are required'}), 400

    import services_hackathon
    posted = not services_hackathon.email_allowed(event, 'broadcast')
    return jsonify({'html': _blast_html(event, '[Participant Name]', subject, body),
                    'posted_on': services_hackathon.page_name(event) if posted else '',
                    'people': len(_blast_people(event_id, event, data.get('audience', 'confirmed')))})


# =========================================================
# 13. BULK EMAIL BLAST — SPOC sends custom email to all registrants
# =========================================================
@spoc_bp.route('/blast_email/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def blast_email(event_id):
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    event = event_doc.to_dict() or {}
    if event.get('spoc_id') != session.get('user_id'):
        flash("Not authorised.", "danger")
        return redirect('/spoc/dashboard')

    subject  = request.form.get('subject', '').strip()
    body     = request.form.get('body', '').strip()
    audience = request.form.get('audience', 'confirmed')  # 'confirmed' | 'all'

    if not subject or not body:
        flash("Subject and message body are required.", "warning")
        return redirect(_on_console(event_id, event))   # back to the event, not the list (UPG-840)

    if len(body) > 5000:
        flash("Message body too long (max 5000 characters).", "warning")
        return redirect(_on_console(event_id, event))

    import services_hackathon
    if not services_hackathon.email_allowed(event, 'broadcast'):   # an update on the portal (UPG-195)
        services_hackathon.post_update(db, event_id, event, subject, body, kind='announcement',
                                       by=session.get('user_id', ''))
        log_action(db, "BLAST_EMAIL", f"SPOC {session.get('user_id')} posted '{subject}' to the "
                                      f"portal of event {event_id} (portal-only emails)")
        flash("This event sends no bulk email: your message is posted as an update on the "
              f"{services_hackathon.page_name(event)}.", "success")
        return redirect(_on_console(event_id, event))

    from utils_email import _send

    sent   = 0
    failed = 0

    for email, name in _blast_people(event_id, event, audience):
        html = _blast_html(event, name, subject, body)

        try:
            _send(email, subject, html)
            sent += 1
        except Exception as exc:
            print(f"[blast_email] failed to {email}: {exc}")
            failed += 1

    log_action(db, "BLAST_EMAIL",
               f"SPOC {session.get('user_id')} blasted '{subject}' — "
               f"{sent} sent, {failed} failed for event {event_id}")
    msg = f"✅ Email sent to {sent} registrant{'s' if sent != 1 else ''}."
    if failed:
        msg += f" ({failed} failed — check email credentials.)"
    flash(msg, "success" if sent else "warning")
    return redirect(_on_console(event_id, event))


# =========================================================
# 14. CLONE EVENT — duplicate an existing event
# =========================================================
@spoc_bp.route('/clone_event/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def clone_event(event_id):
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    src = event_doc.to_dict() or {}
    if src.get('spoc_id') != session.get('user_id'):
        flash("Not authorised to clone this event.", "danger")
        return redirect('/spoc/dashboard')

    # Only how it is set up, as a draft: never people, dates, scores or results (UPG-586)
    import services_event_templates as event_templates
    parent, _ = _fest_for(src.get('parent_event_id'))
    today = datetime.datetime.now(registration_state.IST).date().isoformat()
    if parent and str(parent.get('end_date') or parent.get('date') or today)[:10] < today:
        parent = None   # a fest's event stays in it until the fest is over
    new_id = event_templates.start(db, src, event_templates.form_of(db, event_id), owner=_owner(),
                                   unit=(parent or {}).get('org_unit_id') or _owner_unit(),
                                   title=f"Copy of {src.get('title', 'Event')}", made_from='copy', parent=parent,
                                   extras=event_templates.own_extras(src))

    log_action(db, "EVENT_CLONED",
               f"SPOC {session.get('user_id')} cloned event {event_id} → {new_id}")
    flash("Copied as a draft. Registrations, dates, staff and results stay with the first event. "
          "Choose the new dates, then save.", "success")
    return redirect(f'/spoc/edit_event/{new_id}')


# =========================================================
# 15. TOGGLE OPEN-HALL MODE
# =========================================================
@spoc_bp.route('/toggle_openhall/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def toggle_openhall(event_id):
    _event_or_abort(event_id, 'edit_event')  # BLK-17
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    current = doc.to_dict().get('open_hall_mode', False)
    db.collection('events').document(event_id).update({'open_hall_mode': not current})
    flash("Judges now score only the entries given to them." if current
          else "Every judge now scores every entry.", "success")
    return redirect(f'/spoc/dashboard#event-{event_id}')


# =========================================================
# 16. EDIT EVENT (basic field updates)
# =========================================================
EDITED = ('title', 'description', 'rules', 'venue', 'room_id', 'date', 'time', 'start_datetime', 'end_datetime',
          'reg_deadline', 'banner_url')


@spoc_bp.route('/edit_event/<event_id>', methods=['GET', 'POST'])
@login_required
@role_required('ClubSPOC')
def edit_event(event_id):
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    event = doc.to_dict() or {}
    event['id'] = event_id

    if not can(session, 'edit_event', event, db=db):
        abort(403)

    if request.method == 'GET':
        if event.get('status') == 'draft' and not event.get('date'):
            # A copy: the wizard asks for every date it needs, this form for one (UPG-586)
            return redirect(f'/spoc/event/{event_id}/setup#step-3')
        from services_placement import is_placement
        return render_template('spoc/edit_event.html', event=dict(event, is_placement=is_placement(event)))

    updates = {}
    picture = (request.form.get('banner_url') or '').strip()
    if picture and picture != (event.get('banner_url') or ''):
        from services_event_picture import ADDRESS_WORDS, address_ok
        if not address_ok(picture):
            flash(f"{ADDRESS_WORDS} Nothing was saved yet.", "danger")
            typed = {k: v.strip() for k, v in request.form.items() if k in EDITED and k != 'banner_url' and v.strip()}
            return render_template('spoc/edit_event.html', event=dict(event, **typed))
    elif not picture and request.form.get('banner_sent') and event.get('banner_url'):
        updates['banner_url'] = ''                # taken away on the form (UPG-867)
    for field in EDITED:
        val = request.form.get(field, '').strip()
        if val:
            updates[field] = val
    if request.form.get('contact_sent'):   # the ticket's guidelines and the support email (UPG-242)
        import services_event_contact as contact
        support = (request.form.get('support_email') or '').strip().lower()
        if not contact.valid_email(support):
            flash("The support email isn't a valid email address, so nothing was saved.", "danger")
            return render_template('spoc/edit_event.html', event=dict(event, **{
                'support_email': support, 'ticket_guidelines': request.form.get('ticket_guidelines', '')}))
        updates['support_email'] = support
        updates['ticket_guidelines'] = contact.clean_guidelines(request.form.get('ticket_guidelines', ''))
    if request.form.get('placement_sent'):   # the edit form's placement section (UPG-57); rounds are kept
        from services_placement import from_form as placement_from_form, settings as placement_settings
        updates['is_placement'] = request.form.get('is_placement') == 'yes'
        from services_event_tools import chosen, updates as tick_updates
        ticks = chosen(event)
        if ticks is not None:   # one tick for each tool (UPG-583)
            updates.update(tick_updates([k for k in ticks if k != 'placement']
                                        + (['placement'] if updates['is_placement'] else [])))
        elif isinstance(event.get('features'), list):   # this box and the tool ticks say the same (UPG-582)
            updates['features'] = ([k for k in event['features'] if k != 'placement']
                                   + (['placement'] if updates['is_placement'] else []))
        updates['placement'] = placement_from_form(request.form, placement_settings(event))
    if request.form.get('allowed_participants_sent'):   # the edit form's "who can register" (UPG-12)
        from services_participants import from_form
        updates['allowed_participants'] = from_form(request.form.getlist('allowed_participants'))
    for num_field in ['activity_points', 'activity_hours']:
        val = request.form.get(num_field, '').strip()
        if val != '':
            try:
                updates[num_field] = float(val)
            except ValueError:
                pass

    if updates:
        # A new day or time moves the stored start and end and the room with it (UPG-651)
        from services_venue import clash_after, move_booking, moved_times, notify_event_details_changed
        from services_cultural import moved_stage
        updates = {**moved_times(event, updates), **moved_stage(event, updates), **updates}   # and the running order (UPG-699)
        clash = clash_after(db, event_id, event, updates)
        if clash:
            flash(clash, 'danger')
            return redirect(f'/spoc/dashboard#event-{event_id}')

        db.collection('events').document(event_id).update(updates)
        if any(k in updates for k in ('room_id', 'start_datetime')):
            not_moved = move_booking(db, event_id, {**event, **updates})
            if not_moved:
                flash(not_moved, "warning")
        # Automatically trigger change notifications for registered participants
        notify_event_details_changed(db, event_id=event_id, previous_data=event, new_data={**event, **updates})
        flash("Event details updated.", "success")
    return redirect(f'/spoc/dashboard#event-{event_id}')


# =========================================================
# 17. DELETE EVENT
# =========================================================
@spoc_bp.route('/delete_event/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def delete_event(event_id):
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    event = doc.to_dict() or {}
    event['id'] = event_id
    if not can(session, 'edit_event', event, db=db):
        abort(403)

    # Delete registrations, then event document
    regs = db.collection('registrations').where('event_id', '==', event_id).stream()
    for r in regs:
        r.reference.delete()
    db.collection('events').document(event_id).delete()
    services_staff.refresh(db, *services_staff.people(event))   # UPG-630
    flash("Event and all registrations deleted.", "success")
    return redirect('/spoc/dashboard')


# =========================================================
# 18. ASSIGN COORDINATOR
# =========================================================
@spoc_bp.route('/assign_coordinator/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def assign_coordinator(event_id):
    from utils_email import send_appointment_email

    data = _event_or_abort(event_id, 'edit_event')  # 404 / 403 for someone else's event (UPG-29)

    email = request.form.get('coordinator_email', '').strip().lower()
    name  = request.form.get('coordinator_name', '').strip() or email.split('@')[0].title()
    if not email:
        flash("Please enter a coordinator email.", "warning")
        return redirect(f'/spoc/dashboard#event-{event_id}')

    event_title = data.get('title', 'Event')

    # Check if user already exists
    user_docs = list(db.collection('users').where('email', '==', email).stream())

    if not user_docs:
        # New EventCoordinator account, opened with a one-time set-password
        # link; no password is ever emailed (UPG-33)
        create_unverified_account(db, email, name, role='EventCoordinator')
        send_set_password_link(db, email, name,
                               reason=f"when you were appointed as Event Coordinator for {event_title}")
        account_msg = f"Account created; a link to set the password was emailed to {email}."
    else:
        user_data = user_docs[0].to_dict()
        user_role = user_data.get('role', '')
        student = services_staff.is_student(user_role)   # stays a student, and coordinates this event (UPG-630)
        if not student and user_role not in ('EventCoordinator', 'Coordinator', 'ClubSPOC', 'SuperAdmin'):
            flash(f"{email} is registered as '{user_role}', not a Coordinator.", "warning")
            return redirect(f'/spoc/dashboard#event-{event_id}')
        name = user_data.get('name', name)
        try:
            send_appointment_email(email, name, 'Coordinator', event_title, student=student)
        except Exception:
            pass
        account_msg = f"Appointment email sent to {email}." + (
            " They keep their student account; this event's pages are in their menu." if student else '')

    coords = data.get('coordinators', [])
    if email in coords:
        flash(f"{email} is already assigned as a coordinator.", "info")
        return redirect(f'/spoc/dashboard#event-{event_id}')

    coords.append(email)

    # Also add to staff list so scanner and judge views recognise the coordinator
    staff = data.get('staff', [])
    if not any(s.get('email') == email for s in staff):
        staff.append({'name': name, 'email': email, 'role': 'EventCoordinator'})

    db.collection('events').document(event_id).update({
        'coordinators': coords,
        'staff':        staff,
    })
    services_staff.refresh(db, email)
    log_action(db, "COORDINATOR_ASSIGNED", f"SPOC {session.get('user_id')} assigned {email} to event {event_id}")
    flash(f"✅ {email} assigned as coordinator. {account_msg}", "success")
    return redirect(f'/spoc/dashboard#event-{event_id}')


# =========================================================
# 18b. REMOVE STAFF — undo a coordinator or judge assignment (UPG-29)
# =========================================================
@spoc_bp.route('/remove_staff/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def remove_staff(event_id):
    """Every permission on an event comes from its staff and coordinators
    lists (services_permission.can), so leaving both ends the person's access
    to its registrations, check-in and scoring. Their account stays."""
    event = _event_or_abort(event_id, 'edit_event')
    email = request.form.get('email', '').strip().lower()
    staff = event.get('staff') or []
    coords = event.get('coordinators') or []
    kept_staff = [s for s in staff if (s.get('email') or '').lower() != email]
    kept_coords = [c for c in coords if (c or '').lower() != email]
    if not email or (len(kept_staff) == len(staff) and len(kept_coords) == len(coords)):
        flash(f"{email or 'That person'} isn't on this event's staff.", "warning")
        return redirect(f'/spoc/dashboard#event-{event_id}')
    db.collection('events').document(event_id).update({'staff': kept_staff, 'coordinators': kept_coords})
    services_staff.refresh(db, email)   # a student is a plain student again (UPG-630)
    log_action(db, "STAFF_REMOVED", f"SPOC {session.get('user_id')} removed {email} from event {event_id}")
    flash(f"{email} removed from this event's staff.", "success")
    return redirect(f'/spoc/dashboard#event-{event_id}')


# =========================================================
# 19. CERTIFICATE TEMPLATE UPLOAD (moved to the certificate design page)
# =========================================================
@spoc_bp.route('/upload_cert_templates/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def upload_cert_templates(event_id):
    _event_or_abort(event_id, 'issue_certificates')  # BLK-17
    # What was sent here was never printed (UPG-628). An open page or an old link
    # still arrives, and is shown the page that does the job.
    flash("Nothing was saved: a certificate's background and the place of the name are set on this page now.", "info")
    return redirect(f'/certificates/events/{event_id}#design')


# =========================================================
# 19. JUDGE CSV UPLOAD + SINGLE ADD
# =========================================================
@spoc_bp.route('/upload_judges_csv/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def upload_judges_csv(event_id):
    _event_or_abort(event_id, 'edit_event')  # BLK-17

    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    f = request.files.get('judges_csv')
    if not f or f.filename == '':
        flash("No CSV file provided.", "warning")
        return redirect(f'/spoc/dashboard#event-{event_id}')

    import services_own_entry
    event = dict(doc.to_dict() or {}, id=event_id)
    content = f.read().decode('utf-8-sig', errors='ignore')   # Excel puts a mark before the first heading
    reader = csv.DictReader(io.StringIO(content))
    counts = {'new': 0, 'added': 0, 'there': 0}
    emails, refused, notes = [], [], []

    for row in reader:
        name  = (row.get('name') or row.get('Name') or '').strip()
        email = (row.get('email') or row.get('Email') or '').strip().lower()
        expertise = (row.get('expertise') or row.get('Expertise') or '').strip()
        if not name and not email:
            continue   # an empty line
        if not name or not email:
            refused.append(f"Line {reader.line_num} ({name or email}): the {'email' if name else 'name'} is missing.")
            continue

        # The same as "Add judge": the same checks, on the staff list once (UPG-636)
        result, message = _put_judge_on_event(event_id, event, name, email, expertise)
        if result == 'refused':
            refused.append(f"{name}: {message}")
        else:
            counts[result] += 1
            emails.append(email)
            note = services_own_entry.note_for_spoc(db, event_id, email, name)   # UPG-633
            if note:
                notes.append(note)

    services_staff.refresh(db, *emails)
    said = [f"{counts['new']} new" if counts['new'] else '', f"{counts['added']} with an account already" if counts['added'] else '',
            f"{counts['there']} were on it before" if counts['there'] else '']
    on_it = sum(counts.values())
    flash(f"{on_it} judge{'' if on_it == 1 else 's'} from the list on this event's staff"
          + (f" ({', '.join(x for x in said if x)})" if on_it else '') + ".", "success" if on_it else "warning")
    for message in [f"Left out — {r}" for r in refused[:10]] + notes[:5]:
        flash(message, "warning")
    if len(refused) > 10:
        flash(f"{len(refused) - 10} more rows were left out.", "warning")
    return redirect(f'/spoc/dashboard#event-{event_id}')


JUDGE_ACCOUNT_ROLES = {'Judge', 'ClubSPOC', 'SPOC', 'UnitAdmin', 'EventOrganizer', 'EventCoordinator',
                       'Coordinator', 'SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin'}


def _put_judge_on_event(event_id, event, name, email, expertise=''):
    """One judge onto the event's staff list, once: ('new', 'added', 'there' or
    'refused', what to say). `event` is kept up to date for the next one."""
    if '@' not in email:
        return 'refused', f"{email} isn't an email address."
    existing = list(db.collection('users').where('email', '==', email).limit(1).stream())
    if not existing:
        by_id = db.collection('users').document(email).get()
        existing = [by_id] if by_id.exists else []
    if existing:
        # QA Q-21 (UPG-510): like assign_coordinator, only staff accounts can judge;
        # a student (who would then get a judge certificate) is refused.
        user = existing[0].to_dict() or {}
        user_role = str(getattr(user.get('role', ''), 'value', user.get('role', '')) or '')
        if user_role not in JUDGE_ACCOUNT_ROLES:
            return 'refused', (f"{email} is registered as '{user_role or 'no role'}', so they can't be a judge. "
                               "Ask the Super Admin to change their role first.")
        name = user.get('name', name)
        result, message = 'added', (f"✅ {name} ({email}) is now a judge for this event. They have an account already, "
                                    "so no email was sent: tell them to sign in.")   # it worked, so no warning (UPG-840)
    else:
        # New judge: a one-time set-password link, never a password (UPG-33)
        create_unverified_account(db, email, name, role='Judge', expertise=expertise)
        send_set_password_link(db, email, name, reason=(
            f"when you were appointed as a judge for {event.get('title', 'an event')}"))
        result, message = 'new', f"✅ Judge {name} created; a link to set their password was emailed."
    staff = event.get('staff') or []
    # Someone already on the staff in another role becomes a judge as well (UPG-632)
    if any(s.get('email') == email and s.get('role') == 'Judge' for s in staff):
        return 'there', f"{name} ({email}) was already a judge for this event."
    event['staff'] = staff + [{'name': name, 'email': email, 'role': 'Judge'}]
    db.collection('events').document(event_id).update({'staff': event['staff']})
    return result, message


@spoc_bp.route('/add_judge/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def add_judge(event_id):
    _event_or_abort(event_id, 'edit_event')  # BLK-17

    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    name      = request.form.get('judge_name', '').strip()
    email     = request.form.get('judge_email', '').strip().lower()
    expertise = request.form.get('expertise', '').strip()

    if not name or not email:
        flash("Name and email are required.", "warning")
        return redirect(f'/spoc/dashboard#event-{event_id}')

    event = dict(doc.to_dict() or {}, id=event_id)
    result, message = _put_judge_on_event(event_id, event, name, email, expertise)
    flash(message, {'new': 'success', 'added': 'success', 'refused': 'warning'}.get(result, 'info'))
    if result == 'refused':
        return redirect(f'/spoc/dashboard#event-{event_id}')
    services_staff.refresh(db, email)   # their judge panel opens beside their own pages (UPG-632)
    import services_own_entry
    note = services_own_entry.note_for_spoc(db, event_id, email, name)   # UPG-633
    if note:
        flash(note, "warning")

    return redirect(f'/spoc/dashboard#event-{event_id}')


# =========================================================
# 20. ROOMS: DRAFT, FINAL CHECK, ALLOCATE FINAL (UPG-306)
# =========================================================
# The SPOC's rooms and the draft live on the event (services_rooms); nothing
# reaches a registration, so nobody else sees a room, until "Allocate final".

def _room_regs(event_id):
    return [dict(d.to_dict() or {}, id=d.id)
            for d in db.collection('registrations').where('event_id', '==', event_id).stream()]


@spoc_bp.route('/setup_rooms/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def setup_rooms(event_id):
    event = _event_or_abort(event_id, 'manage_registrations')  # BLK-17
    import services_rooms
    rooms = services_rooms.parse_rooms(request.form.getlist('room_name[]'), request.form.getlist('capacity[]'),
                                       request.form.getlist('team_size[]'))   # "Teams of 4" (UPG-316)
    if not rooms:
        flash("Add at least one room with a capacity of 1 or more.", "warning")
        return redirect(f'/spoc/room_allocation/{event_id}')
    regs = _room_regs(event_id)
    services_rooms.save_rooms(db, event_id, event, regs, rooms, by=session.get('user_id', ''),
                              unit=request.form.get('per'),   # a seat is a person or a team (UPG-312)
                              by_size=request.form.get('by_size') == '1')   # sizes kept apart (UPG-316)
    if request.form.get('action') == 'allocate':
        services_rooms.fill(db, event_id, event, regs, by=session.get('user_id', ''))
        log_action(db, "ROOMS_DRAFTED", f"SPOC {session.get('user_id')} saved {len(rooms)} rooms and "
                                        f"auto-filled a draft for event {event_id}")
        flash(f"✅ {len(rooms)} room(s) saved and a draft made. Nobody sees it until you press "
              f"Allocate final.", "success")
    else:
        flash(f"✅ {len(rooms)} room(s) saved.", "success")
    return redirect(f'/spoc/room_allocation/{event_id}')


@spoc_bp.route('/room_allocation/<event_id>/autofill', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def room_autofill(event_id):
    event = _event_or_abort(event_id, 'manage_registrations')
    import services_rooms
    try:
        services_rooms.fill(db, event_id, event, _room_regs(event_id), by=session.get('user_id', ''))
        flash("✅ Draft made, each team kept together in one room. Nobody sees it yet.", "success")
    except services_rooms.RoomError as exc:
        flash(str(exc), "warning")
    return redirect(f'/spoc/room_allocation/{event_id}')


@spoc_bp.route('/room_allocation/<event_id>')
@login_required
@role_required('ClubSPOC')
def room_allocation(event_id):
    event = _event_or_abort(event_id, 'manage_registrations')
    import services_rooms
    regs = _room_regs(event_id)
    summary = services_rooms.summary(event, regs)
    return render_template('spoc/room_allocation.html', event=event, summary=summary, plan=summary['plan'],
                           registrations=summary['teams'], rooms=summary['plan']['rooms'],
                           size=services_rooms.size,
                           size_choices=services_rooms.size_choices(summary['plan']['rooms'], regs))


@spoc_bp.route('/reassign_room/<event_id>/<reg_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def reassign_room(event_id, reg_id):
    event = _event_or_abort(event_id, 'manage_registrations')  # BLK-17
    reg_doc = db.collection('registrations').document(reg_id).get()
    if not reg_doc.exists or (reg_doc.to_dict() or {}).get('event_id') != event_id:
        abort(404)  # only this event's registrations
    import services_rooms
    body = request.get_json(silent=True) or {}
    room = str(body.get('room') or '').strip()
    regs = _room_regs(event_id)
    try:   # a room typed by hand joins the list if it's new (UPG-313)
        p = services_rooms.move(db, event_id, event, regs, reg_id, room, by=session.get('user_id', ''),
                                typed=bool(body.get('typed')))
    except services_rooms.RoomError as exc:
        return jsonify(status='error', message=str(exc)), 400
    # The draft only: teams see nothing until Allocate final (UPG-306)
    return jsonify(dict(services_rooms.counts(event, regs), status='ok', room=p['room'], added=p['added'] or ''))


@spoc_bp.route('/room_allocation/<event_id>/review')
@login_required
@role_required('ClubSPOC')
def room_review(event_id):
    event = _event_or_abort(event_id, 'manage_registrations')
    import services_hackathon
    import services_rooms
    summary = services_rooms.summary(event, _room_regs(event_id))
    plan = summary['plan']
    return render_template('spoc/room_review.html', event=event, summary=summary, plan=plan, size=services_rooms.size,
                           # The first time, email starts ticked unless this event tells its teams on the
                           # portal only (UPG-582); the SPOC's own tick decides either way (UPG-306)
                           email_ticked=plan.get('email') if plan.get('final')
                           else not services_hackathon.portal_only(event))


@spoc_bp.route('/room_allocation/<event_id>/export.csv')
@login_required
@role_required('ClubSPOC')
def room_export(event_id):
    event = _event_or_abort(event_id, 'manage_registrations')
    import services_export
    import services_rooms
    body = services_export.to_csv(services_rooms.rows(event, _room_regs(event_id)), services_rooms.CSV_COLUMNS)
    return Response(body, mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename=rooms_{event_id}.csv'})


@spoc_bp.route('/room_allocation/<event_id>/final', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def room_final(event_id):
    event = _event_or_abort(event_id, 'manage_registrations')
    import services_rooms
    email, website = request.form.get('email') == '1', request.form.get('website') == '1'
    try:
        done = services_rooms.finalize(db, event_id, event, _room_regs(event_id), email=email, website=website,
                                       anyway=request.form.get('anyway') == '1', by=session.get('user_id', ''))
    except services_rooms.RoomError as exc:
        flash(str(exc), "warning")
        return redirect(f'/spoc/room_allocation/{event_id}/review')
    how = ' and '.join(w for w, on in (('email to team leads', email), ('the website', website)) if on)
    log_action(db, "ROOMS_ALLOCATED",
               f"SPOC {session.get('user_id')} allocated rooms final for {done['teams']} teams of event "
               f"{event_id} by {how}: {done['emailed']} emails, {done['noticed']} teams noticed, "
               f"{done['withdrawn']} withdrawn")
    told = []
    if email:
        told.append(f"{done['emailed']} lead email(s)")
    if website:
        told.append(f"{done['noticed']} team(s) told on the website")
    if done['withdrawn']:
        told.append(f"{done['withdrawn']} team(s) told their room was withdrawn")
    flash(f"✅ Rooms allocated final for {done['teams']} team(s): " + ', '.join(told) + '.', "success")
    return redirect(f'/spoc/room_allocation/{event_id}')


@spoc_bp.route('/send_room_emails/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def send_room_emails(event_id):
    _event_or_abort(event_id, 'manage_registrations')
    # Rooms go out with "Allocate final" now, after the final check (UPG-306)
    flash("Rooms are sent from the final check: choose email, website or both, then Allocate final.", "info")
    return redirect(f'/spoc/room_allocation/{event_id}/review')


# =========================================================
# ROUND MANAGEMENT PANEL
# =========================================================
@spoc_bp.route('/round_panel/<event_id>')
@login_required
@role_required('ClubSPOC')
def round_panel(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    event = doc.to_dict() or {}
    event['id'] = event_id
    if event.get('spoc_id') != session.get('user_id'):
        flash("Not authorised.", "danger")
        return redirect('/spoc/dashboard')

    import services_rounds   # the round, its teams and earlier rounds (UPG-149)
    import services_hackathon_eval
    info           = services_rounds.round_info(event)
    cur_round      = info['current']
    scoring_locked = event.get('scoring_locked', False)

    # The places, ties and penalties the results page shows (UPG-712)
    from services_leaderboard import rank
    regs = {str(t['id']): t['reg'] for t in services_rounds.round_teams(db, event_id, event)}
    leaderboard = []
    for row in rank([dict(reg, id=reg_id) for reg_id, reg in regs.items()], include_unscored=True):
        d = regs[row['id']]
        leaderboard.append({
            **row,
            'assigned_room': d.get('assigned_room', '—'),
            'attendance':    d.get('attendance', 'Pending'),
            'judge_count':   row['judges'],
            'marks':         services_hackathon_eval.judge_marks(d),   # the SPOC changes them here too (UPG-337)
        })

    import services_event_tools
    return render_template('spoc/round_panel.html',
                           event=event, judged=services_event_tools.judged(event),
                           leaderboard=leaderboard,
                           cur_round=cur_round,
                           round_info=info,
                           past_rounds=services_rounds.history(db, event_id),
                           scoring_locked=scoring_locked)


@spoc_bp.route('/lock_scoring/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def lock_scoring(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    event = doc.to_dict() or {}
    if event.get('spoc_id') != session.get('user_id'):
        flash("Not authorised.", "danger")
        return redirect('/spoc/dashboard')
    current = event.get('scoring_locked', False)
    db.collection('events').document(event_id).update({'scoring_locked': not current})
    state = "locked" if not current else "unlocked"
    log_action(db, "SCORING_LOCKED" if not current else "SCORING_UNLOCKED",
               f"SPOC {session.get('user_id')} {state} scoring for event {event_id}")
    flash(f"✅ Scoring {state} for Round {event.get('active_round', 1)}.", "success")
    return redirect(f'/spoc/round_panel/{event_id}')


@spoc_bp.route('/advance_round/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def advance_round(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    event = doc.to_dict() or {}
    if event.get('spoc_id') != session.get('user_id'):
        flash("Not authorised.", "danger")
        return redirect('/spoc/dashboard')

    # One rule for every round advance, kept history and all (UPG-149)
    import services_rounds
    result = services_rounds.advance(
        db, event_id=event_id, event=event,
        mode=request.form.get('mode', 'top_n'),
        top_n=request.form.get('top_n', 0), cutoff=request.form.get('cutoff'),
        expected_round=request.form.get('round'),
        eliminate_unscored=request.form.get('eliminate_unscored') == 'yes',
        actor=session.get('user_id', ''))
    if not result['ok']:
        flash(result['message'], "warning")
        return redirect(f'/spoc/round_panel/{event_id}')
    log_action(db, "ROUND_ADVANCED",
               f"SPOC {session.get('user_id')} advanced event {event_id} to Round {result['round']}: "
               f"{len(result['advanced'])} promoted, {len(result['eliminated'])} eliminated")
    flash(result['message'], "success")
    return redirect(f'/spoc/round_panel/{event_id}')


# =========================================================
# 21. TOGGLE EVENT STATUS (Active ↔ Completed)
# =========================================================
@spoc_bp.route('/toggle_status/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def toggle_status(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')
    data = doc.to_dict() or {}
    if data.get('spoc_id') != session.get('user_id'):
        flash("Not authorised.", "danger")
        return redirect('/spoc/dashboard')
    from services_workflow import finish_move
    move = finish_move(data)   # UPG-626: never a way round approval
    if not move or request.form.get('move', move) != move:
        flash("This event is already finished." if move == 'reopen' else "This event is already open." if move
              else "Only an event that is running can be finished, and only a finished one opened again. "
                   "Use Review to publish it.", "warning")
        return redirect(f'/spoc/dashboard#event-{event_id}')
    new_status = 'completed' if move == 'finish' else 'active'
    db.collection('events').document(event_id).update({'status': new_status})
    log_action(db, "STATUS_TOGGLED",
               f"SPOC {session.get('user_id')} set event {event_id} → {new_status}")
    flash("The event is marked as finished." if move == 'finish' else "The event is open again.", "success")
    return redirect(f'/spoc/dashboard#event-{event_id}')


# =========================================================
# 22. SPOC PROFILE (view / edit)
# =========================================================
@spoc_bp.route('/profile', methods=['GET', 'POST'])
@login_required
@role_required('ClubSPOC')
def profile():
    spoc_id  = session.get('user_id')
    user_doc = db.collection('users').document(spoc_id).get()
    user     = user_doc.to_dict() or {}
    user['id'] = spoc_id

    if request.method == 'POST':
        updates = {}
        for field in ['name', 'phone', 'whatsapp_link', 'club_name']:
            val = request.form.get(field, '').strip()
            if val:
                updates[field] = val
        if updates:
            db.collection('users').document(spoc_id).update(updates)
            if 'name' in updates:
                session['name'] = updates['name']
            log_action(db, "PROFILE_UPDATED", f"SPOC {spoc_id} updated their profile")
            flash("Profile updated successfully!", "success")
        return redirect('/spoc/profile')

    return render_template('spoc/profile.html', user=user)


# =========================================================
# 23. API — LIVE STATS (called every 30 s by dashboard JS)
# =========================================================
@spoc_bp.route('/api/stats')
@login_required
@role_required('ClubSPOC')
def api_stats():
    spoc_id    = session.get('user_id')
    event_docs = list(db.collection('events').where('spoc_id', '==', spoc_id).stream())
    total_regs    = 0
    present_count = 0
    event_stats   = []
    all_regs      = []

    for doc in event_docs:
        event_title = doc.to_dict().get('title', 'Unknown Event')
        regs      = list(db.collection('registrations').where('event_id', '==', doc.id).stream())
        rc        = len(regs)
        pc        = sum(1 for r in regs if r.to_dict().get('attendance') == 'Present')
        total_regs    += rc
        present_count += pc
        # Refresh cache so next dashboard load is instant
        db.collection('events').document(doc.id).update({
            'registration_count': rc,
            'attendance_count':   pc,
        })
        event_stats.append({'id': doc.id, 'reg_count': rc, 'attend_count': pc})
        for r in regs:
            all_regs.append((event_title, r.to_dict()))

    recent_activity = []

    # Checked-in items
    checkins = [r for r in all_regs if r[1].get('attendance') == 'Present']
    # Attendance marked by hand has no check-in time (UPG-83)
    checkins.sort(key=lambda x: str(x[1].get('checkin_time') or ''), reverse=True)
    for event_title, r_data in checkins[:5]:
        recent_activity.append({
            'type': 'checkin',
            'name': r_data.get('lead_name', 'Student'),
            'event': event_title,
            'time': r_data.get('checkin_time') or 'TBA',
            'details': f"Checked in for Round {r_data.get('current_round', 1)}"
        })

    # Registered items
    regs_sorted = sorted(all_regs, key=lambda x: str(x[1].get('registered_at') or ''), reverse=True)
    for event_title, r_data in regs_sorted[:5]:
        recent_activity.append({
            'type': 'registration',
            'name': r_data.get('lead_name', 'Student'),
            'event': event_title,
            'time': r_data.get('registered_at', 'TBA')[11:19] if r_data.get('registered_at') else 'TBA',
            'details': f"Registered team: {registration_state.own_team(r_data.get('team_name')) or 'Solo'}"
        })

    # Sort recent activity by time descending
    recent_activity.sort(key=lambda x: str(x['time'] or ''), reverse=True)

    return jsonify({
        'total_events':  len(event_docs),
        'total_regs':    total_regs,
        'present_count': present_count,
        'events':        event_stats,
        'recent_activity': recent_activity[:8],
    })


# =========================================================
# 24. API — COORDINATOR LIST (for datalist autocomplete)
# =========================================================
@spoc_bp.route('/api/coordinators')
@login_required
@role_required('ClubSPOC')
def api_coordinators():
    docs   = db.collection('users').where('role', '==', 'EventCoordinator').stream()
    result = [{'email': (doc.to_dict() or {}).get('email', doc.id),
               'name':  (doc.to_dict() or {}).get('name', '')}
              for doc in docs]
    return jsonify(result)


# =========================================================
# 25. BULK PARTICIPATION CERTIFICATES
# =========================================================
@spoc_bp.route('/bulk_certs/<event_id>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def bulk_certs(event_id):
    _event_or_abort(event_id, 'issue_certificates')
    attended = [r for r in db.collection('registrations').where('event_id', '==', event_id).stream()
                if (r.to_dict() or {}).get('attendance') == 'Present']
    if not attended:
        flash("No checked-in attendees found. Mark attendance via QR Scanner first.", "warning")
        return redirect(f'/spoc/dashboard#event-{event_id}')

    # The same issuing path as ending the event (UPG-138); repeats issue nothing twice
    import services_certificate_runs
    import services_certificates
    try:
        run = services_certificate_runs.start(db, event_id, session.get('user_id', ''), reason='bulk button')
        log_action(db, "BULK_CERTS", f"SPOC {session.get('user_id')} started certificates for event {event_id}")
        progress = services_certificate_runs.progress(services_certificate_runs.get(db, run['id']) or run)
        flash(f"Certificates: {progress['issued']} issued, {progress['done'] - progress['issued']} already had one, "
              f"{progress['failed']} failed (of {run['total']}). Progress and retries: the event's certificate page.",
              "warning" if progress['failed'] else "success")
    except services_certificates.CertificateError as exc:
        flash(f"Certificates weren't issued: {exc}", "warning")

    return redirect(f'/spoc/dashboard#event-{event_id}')


# =========================================================
# 26. JUDGES' MARKS (UPG-669: counted, never invented or adjusted)
# =========================================================
def _judges_of(event) -> list:
    """[{'email', 'name'}] of the event's judges, each once."""
    out = {}
    for entry in event.get('staff') or []:
        if isinstance(entry, dict) and entry.get('role') == 'Judge' and entry.get('email'):
            out[str(entry['email']).strip().lower()] = str(entry.get('name') or '').strip()
    for email in event.get('judges') or []:
        out.setdefault(str(email).strip().lower(), '')
    return [{'email': email, 'name': name} for email, name in out.items() if email]


@spoc_bp.route('/judging/audit/<event_id>')
@login_required
@role_required('ClubSPOC')
def judging_audit(event_id):
    _event_or_abort(event_id, 'view_analytics')  # BLK-17
    import services_marks_check
    from routes_judge import judge_teams
    from services_cultural import marked_on
    from services_registration_state import entry_word
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    event = dict(doc.to_dict() or {}, id=event_id)
    regs = [dict(r.to_dict() or {}, id=r.id)
            for r in db.collection('registrations').where('event_id', '==', event_id).stream()]
    judges = _judges_of(event)
    import services_judge_conflicts
    from routes_judge import finale_round, submission_round
    everyone = bool(finale_round(event) or event.get('open_hall_mode'))
    to_score = {j['email']: [reg_id for reg_id, _ in judge_teams(event_id, event, j['email'])] for j in judges}
    out_of = sum(c['max_score'] for c in marked_on(event, db))
    conflicts = services_judge_conflicts.for_organiser(
        db, regs, judges, everyone=everyone, if_free=submission_round(event) is not None)
    stranded = [c['id'] for c in conflicts if c['here'] and not c['markers']]
    return render_template('spoc/judging_audit.html', event=FirebaseWrapper(event_id, event),
                           check=services_marks_check.compare(regs, judges, to_score, out_of, stranded),
                           conflicts=conflicts, word=entry_word(event))


@spoc_bp.route('/judging/conflict/<event_id>/<step>', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def judge_conflict(event_id, step):
    """An entry a judge said they know (UPG-166): `give` it to another judge, or
    `remove` a conflict noted by mistake."""
    event = _event_or_abort(event_id, 'manage_registrations')
    if step not in ('give', 'remove'):
        abort(404)
    import services_judge_conflicts
    entry, judge = request.form.get('entry'), request.form.get('judge')
    if event.get('results_published'):
        done, message = False, "The results are out, so this can't be changed now."
    elif step == 'give':
        done, message = services_judge_conflicts.hand_over(db, event_id, event, _judges_of(event), entry, judge)
    else:
        done, message = services_judge_conflicts.take_back(db, event_id, event, entry, judge)
    if done:
        log_action(db, 'JUDGE_CONFLICT_HANDED_OVER' if step == 'give' else 'JUDGE_CONFLICT_REMOVED',
                   f"Entry {entry} in event {event_id}: {judge}")
    flash(message, "success" if done else "warning")
    return redirect(f'/spoc/judging/audit/{event_id}')


# =========================================================
# 27. TIMETABLE CLASHES (UPG-629: counted, never invented)
# =========================================================
@spoc_bp.route('/schedule/optimize/<event_id>')
@login_required
@role_required('ClubSPOC')
def schedule_optimize(event_id):
    event = _event_or_abort(event_id, 'edit_event')  # BLK-17
    import services_timetable
    return render_template('spoc/schedule_optimizer.html', event=event, plan=services_timetable.plan(db, event_id, event))


# =========================================================
# 28. NFC WRISTBAND SCANNER SIMULATOR
# =========================================================
@spoc_bp.route('/ticket/nfc-verify/<event_id>')
@login_required
@role_required('ClubSPOC')
def nfc_verify(event_id):
    _event_or_abort(event_id, 'check_in')  # BLK-17
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        flash("Event not found.", "danger")
        return redirect('/spoc/dashboard')

    event = doc.to_dict() or {}

    # Fetch registrations for scanner dropdown selection
    regs = list(db.collection('registrations').where('event_id', '==', event_id).stream())
    regs_list = []
    for r in regs:
        rd = r.to_dict()
        regs_list.append({
            'id': r.id,
            'name': rd.get('lead_name', 'Student'),
            'email': rd.get('lead_email', 'unknown@email.com'),
            'attendance': rd.get('attendance', 'Pending')
        })

    return render_template(
        'spoc/nfc_scanner.html',
        event=FirebaseWrapper(event_id, event),
        registrations=regs_list
    )


# =========================================================
# AI JUDGING PARTNER MATCHMAKER REDIRECT
# =========================================================
@spoc_bp.route('/judging/matchmaker/<event_id>')
@login_required
@role_required('ClubSPOC')
def spoc_judge_matchmaker(event_id):
    _event_or_abort(event_id, 'edit_event')  # BLK-17
    return redirect(f'/ai/match_page/{event_id}')


# =========================================================
# AI MARKETING COPYWRITER ASSISTANT
# =========================================================
@spoc_bp.route('/marketing/copywriter', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def spoc_marketing_copywriter():
    data = request.get_json(silent=True) or {}
    prompt_desc = data.get('prompt', '').strip()
    event_id = data.get('event_id', '').strip()

    if not prompt_desc or not event_id:
        return jsonify({'error': 'Prompt and event_id are required'}), 400

    event_doc = db.collection('events').document(event_id).get()
    event = event_doc.to_dict() if event_doc.exists else {}
    event_title = event.get('title', 'Event')

    api_key = current_app.config.get('GEMINI_API_KEY', '')
    subject = f"Exciting Update: {event_title}"
    body = (
        f"Hello students,\n\n"
        f"We are excited to share an update regarding {event_title}! "
        f"Based on your request: '{prompt_desc}', we are happy to announce details shortly.\n\n"
        f"Make sure to complete your registration profiles and prepare for the event.\n\n"
        f"Best regards,\n"
        f"Organising Team"
    )

    if api_key:
        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            prompt = (
                f"You are a professional email copywriter for university fests. The fest event is '{event_title}'.\n"
                f"The organizer wants to write an email blast with this request prompt: '{prompt_desc}'.\n"
                f"Generate a professional, engaging subject line and a structured email body.\n"
                f"Return ONLY a JSON object with this exact structure (no markdown fences, no prose):\n"
                f"{{\n"
                f"  \"subject\": \"...\",\n"
                f"  \"body\": \"...\"\n"
                f"}}\n"
            )
            response = services_gemini.ask(client, prompt)
            raw = response.text.strip()
            if raw.startswith('```'):
                raw = raw.split('\n', 1)[1] if '\n' in raw else raw[3:]
                raw = raw.rsplit('```', 1)[0].strip()
            res = json.loads(raw)
            subject = res.get('subject', subject)
            body = res.get('body', body)
        except Exception as e:
            current_app.logger.error("Error generating marketing copy: %s", e)

    return jsonify({'subject': subject, 'body': body})


@spoc_bp.route('/marketing/event_writer', methods=['POST'])
@login_required
@role_required('ClubSPOC')
def spoc_marketing_event_writer():
    from flask import current_app
    data = request.get_json(silent=True) or {}
    event_title = data.get('title', '').strip()
    prompt_desc = data.get('prompt', '').strip()

    if not event_title:
        return jsonify({'error': 'Event title is required'}), 400

    api_key = current_app.config.get('GEMINI_API_KEY', '')

    description = (
        f"Join us for our upcoming event, {event_title}! "
        f"This event is designed to bring students together to showcase their skills, "
        f"collaborate, and compete. More details will be shared soon."
    )
    rules = (
        "1. Standard code of conduct applies to all participants.\n"
        "2. Inter-departmental participation is permitted.\n"
        "3. Details regarding schedule and formatting will be briefed on-spot."
    )

    if api_key:
        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            prompt = (
                f"You are a professional university fest organizer writing details for a new event.\n"
                f"The event title is: '{event_title}'.\n"
                f"The organizer wants to write event details with this custom theme request: '{prompt_desc}'.\n"
                f"Generate a professional event description and a list of rules/guidelines.\n"
                f"Return ONLY a JSON object with this exact structure (no markdown fences, no prose):\n"
                f"{{\n"
                f"  \"description\": \"...\",\n"
                f"  \"rules\": \"...\"\n"
                f"}}\n"
            )
            response = services_gemini.ask(client, prompt)
            raw = response.text.strip()
            if raw.startswith('```'):
                raw = raw.split('\n', 1)[1] if '\n' in raw else raw[3:]
                raw = raw.rsplit('```', 1)[0].strip()
            res = json.loads(raw)
            description = res.get('description', description)
            rules = res.get('rules', rules)
        except Exception as e:
            current_app.logger.error("Error generating event details: %s", e)

    return jsonify({'description': description, 'rules': rules})






# =========================================================
# 27. SHARE LINKS: WHERE REGISTRATIONS COME FROM (UPG-162)
# =========================================================
def _share_url(event_id, code):
    from utils_email import _base_url
    return f"{_base_url()}/event/{event_id}" + (f"?src={code}" if code else '')


@spoc_bp.route('/event/<event_id>/share')
@login_required
def share_links(event_id):
    """The event's named share links, a poster QR for each, and registrations
    and conversion per source."""
    event = _event_or_abort(event_id, 'view_analytics')
    from services_permission import can
    import services_share
    rows = services_share.report(db, event_id, event)
    links = [dict(link, url=_share_url(event_id, link['code'])) for link in services_share.links_for(event)]
    from services_event_visibility import is_hidden
    return render_template('spoc/share_links.html', event=event, links=links, rows=rows,
                           plain_url=_share_url(event_id, ''), hidden=is_hidden(event),   # UPG-840
                           most=max([r['registrations'] for r in rows] + [1]),
                           can_edit=can(session, 'edit_event', event, db=db))


@spoc_bp.route('/event/<event_id>/share', methods=['POST'])
@login_required
def share_links_save(event_id):
    event = _event_or_abort(event_id, 'edit_event')
    import services_share
    if request.form.get('action') == 'remove':
        services_share.remove_link(db, event_id, event, (request.form.get('code') or '').strip().lower())
        flash("Link removed. Registrations that came through it keep their source.", "success")
    else:
        try:
            code = services_share.add_link(db, event_id, event, request.form.get('label', ''),
                                           request.form.get('code', ''))
            log_action(db, "SHARE_LINK_ADDED", f"Event {event_id}: link {code}")
            flash("Link added: share it, or print its QR on the poster.", "success")
        except services_share.ShareError as exc:
            flash(str(exc), "warning")
    return redirect(f'/spoc/event/{event_id}/share')


@spoc_bp.route('/event/<event_id>/share/<code>/qr.png')
@login_required
def share_link_qr(event_id, code):
    event = _event_or_abort(event_id, 'view_analytics')
    import services_share
    if not any(link['code'] == code for link in services_share.links_for(event)):
        abort(404)
    from utils_qr import generate_qr_response
    resp = generate_qr_response(_share_url(event_id, code), box_size=12, border=3)
    resp.headers['Content-Disposition'] = f'inline; filename="{event_id}-{code}-qr.png"'
    return resp
