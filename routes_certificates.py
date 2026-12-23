"""
routes_certificates.py — an event's certificates, for its organisers (UPG-123 onwards).

/certificates/events/<event_id> is the event's certificate page: its
signatories (1 to 3, with signature images), the template, and a live preview
with the real signatories and sample data. Whoever may edit the event manages
the signatories and the template (services_permission: edit_event); the
signature images are served only to the event's staff, never at a public URL.
"""
from flask import Blueprint, Response, abort, flash, redirect, render_template, jsonify, request, session

from models import db
from utils import login_required

certificates_bp = Blueprint('certificates', __name__, url_prefix='/certificates')

SAMPLE = {'name': 'Sample Recipient', 'number': 'SE-SAMP-LE00-0000-0'}


def _event_or_abort(event_id, *permissions):
    """The event, if the person holds one of these permissions on it; else 404/403."""
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = dict(doc.to_dict() or {}, id=event_id)
    if not any(can(session, p, event, db=db) for p in permissions):
        abort(403)
    return event


def _is_staff(event) -> bool:
    from services_permission import can
    email = (session.get('user_id') or '').lower()
    if any(can(session, p, event, db=db) for p in ('edit_event', 'issue_certificates', 'check_in')):
        return True
    return any(str(s.get('email') or '').lower() == email for s in event.get('staff') or [])


def _own_events_with_signatories(event_id):
    """The person's other events that have signatories (to copy from)."""
    from services_permission import can
    out = []
    for doc in db.collection('events').stream():
        if doc.id == event_id:
            continue
        ev = dict(doc.to_dict() or {}, id=doc.id)
        if ev.get('cert_signatories') and can(session, 'edit_event', ev, db=db):
            out.append({'id': doc.id, 'title': ev.get('title', 'Event'), 'date': ev.get('date', ''),
                        'count': len(ev['cert_signatories'])})
    return sorted(out, key=lambda e: str(e['date']), reverse=True)


@certificates_bp.route('/events/<event_id>')
@login_required
def manage(event_id):
    import certificate_pdf
    import services_signatories as sigs
    import services_certificate_changes as changes
    import services_certificate_runs as runs
    import services_certificates as certs
    event = _event_or_abort(event_id, 'edit_event', 'issue_certificates')
    signatories = sigs.listing(db, event_id, event)
    issued = {(c['person_key'], c['cert_type']): c for c in certs.for_event(event_id)}
    owed = certs.recipients(db, event_id, event)
    people = [dict(r, pair=f"{r['person_key']}|{r['cert_type']}", cert=issued.get((r['person_key'], r['cert_type'])),
                   type_title=certs.TYPES[r['cert_type']]['title'], blocked=not certs.can_issue_type(event, r['cert_type']))
              for r in owed]
    owed_keys = {(r['person_key'], r['cert_type']) for r in owed}
    # Awards, given by hand, and certificates issued earlier to people who are no longer owed one
    others = [dict(c, type_title=certs.TYPES.get(c['cert_type'], {}).get('title', c['cert_type']),
                   why=(c.get('data') or {}).get('phrase') or 'award' if c['cert_type'] in certs.AWARD_TYPES
                   else 'given by hand, or no longer owed') for key, c in issued.items() if key not in owed_keys]
    event_runs = [dict(runs.progress(r), id=r['id'], started_at=r.get('started_at', ''), reason=r.get('reason', ''))
                  for r in runs.for_event(db, event_id)[:5]]
    return render_template('certificates/manage.html', event=event, signatories=signatories,
                           ready=sigs.ready(signatories), missing=sigs.missing_message(signatories),
                           styles=certificate_pdf.STYLES, style=event.get('cert_style') or 'classic',
                           copy_sources=_own_events_with_signatories(event_id),
                           can_edit=_can(event, 'edit_event'), max_signatories=sigs.MAX_SIGNATORIES,
                           can_issue=_can(event, 'issue_certificates'), issue_problem=runs.ready_to_issue(event),
                           auto_issue=event.get('cert_auto_issue') is not False, runs=event_runs,
                           cert_who=certs.who_gets(event), cert_whos=certs.WHO, cert_deliveries=certs.DELIVERY,
                           days_choices=certs.days_choices(event), event_days=certs.event_days(event),
                           cert_delivery=certs.delivery(event) or ('email' if certs.emails_certificates(event_id) else 'portal'),
                           has_form=_has_form(event),
                           running=any(r['status'] in ('queued', 'running') for r in event_runs),
                           people=people, others=others, issued_count=len(issued),
                           base_title=certs.attendance_type(event).capitalize(),
                           base_owed=sum(1 for p in people if p['cert_type'] == certs.attendance_type(event)),
                           corrections=changes.for_event(db, event_id),
                           certs_out_of_date=changes.out_of_date(db, event_id, event, owed)
                           if _can(event, 'issue_certificates') else [],
                           registered=certs.registered_people(db, event_id),
                           base_kind=certs.attendance_type(event),
                           award_problem=runs.ready_to_issue(event, certs.AWARD_TYPES + (certs.attendance_type(event),)),
                           **_design_context(event))


def _design_context(event):
    """The own-design card (UPG-206)."""
    import services_certificate_design as design
    import services_certificates as certs
    kind = certs.attendance_type(event)
    return {'design': design.get(event), 'design_type': certs.TYPES[kind]['title'], 'design_fields': design.FIELDS,
            'design_labels': design.LABELS, 'design_corners': design.CORNERS, 'design_best': design.BEST,
            'design_max_mb': design.MAX_BYTES // (1024 * 1024), 'sample_values': _sample_values(event),
            'font_choices': design.font_choices(design.get(event), event['id']), 'max_fonts': design.MAX_FONTS}


def _sample_values(event):
    """What the preview prints: the longest registered name (so the organiser sees
    the hardest case fit), and real or sample values for the other boxes."""
    import services_certificate_design as design
    import services_certificates as certs
    people = certs.registered_people(db, event['id'])
    longest = max(people, key=lambda p: len(p['name'] or ''), default=None)
    pick = (lambda k: max((str(p.get(k) or '') for p in people), key=len, default='') or design.SAMPLES[k])
    return {'name': longest['name'] if longest else SAMPLE['name'], 'team': pick('team'), 'usn': pick('usn'),
            'college': pick('institution') if any(p.get('institution') for p in people) else design.SAMPLES['college'],
            'event': event.get('title') or design.SAMPLES['event'],
            'date': design.date_text(event) or design.SAMPLES['date'], 'number': SAMPLE['number']}


def _can(event, permission):
    from services_permission import can
    return can(session, permission, event, db=db)


def _has_form(event):
    import services_hackathon
    return services_hackathon.has_form(event)


def _back(event_id):
    return redirect(f'/certificates/events/{event_id}')


@certificates_bp.route('/events/<event_id>/signatories', methods=['POST'])
@login_required
def add_signatory(event_id):
    import services_signatories as sigs
    _event_or_abort(event_id, 'edit_event')
    upload = request.files.get('signature')
    try:
        order = int(request.form.get('order') or 0) or None
    except ValueError:
        order = None
    try:
        entry = sigs.add(db, event_id, name=request.form.get('name', ''), title=request.form.get('title', ''),
                         image=upload.read() if upload else b'', order=order, actor=session.get('user_id', ''))
        flash(f"{entry['name']} added as a signatory.", 'success')
    except sigs.SignatoryError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/signatories/<sig_id>/delete', methods=['POST'])
@login_required
def remove_signatory(event_id, sig_id):
    import services_signatories as sigs
    _event_or_abort(event_id, 'edit_event')
    try:
        sigs.remove(db, event_id, sig_id, actor=session.get('user_id', ''))
        flash("Signatory removed. Certificates already issued keep their signatures.", 'success')
    except sigs.SignatoryError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/signatories/order', methods=['POST'])
@login_required
def order_signatories(event_id):
    import services_signatories as sigs
    _event_or_abort(event_id, 'edit_event')
    current = sigs.listing(db, event_id)

    def place(sig):
        try:
            return int(request.form.get(f"order_{sig['id']}") or sig.get('order', 0))
        except ValueError:
            return sig.get('order', 0)
    try:
        sigs.reorder(db, event_id, [s['id'] for s in sorted(current, key=place)], actor=session.get('user_id', ''))
        flash("Signatory order saved (left to right).", 'success')
    except sigs.SignatoryError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/signatories/copy', methods=['POST'])
@login_required
def copy_signatories(event_id):
    import services_signatories as sigs
    _event_or_abort(event_id, 'edit_event')
    source_id = (request.form.get('source_event_id') or '').strip()
    _event_or_abort(source_id, 'edit_event')            # only from an event they may edit
    try:
        n = sigs.copy_from(db, event_id, source_id, actor=session.get('user_id', ''))
        flash(f"Copied {n} signator{'y' if n == 1 else 'ies'}.", 'success')
    except sigs.SignatoryError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/signatories/<sig_id>/image')
@login_required
def signature_image(event_id, sig_id):
    """A signature, for the event's own staff only (never a public URL)."""
    import services_signatories as sigs
    from utils_storage import StorageError, get_private
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = dict(doc.to_dict() or {}, id=event_id)
    if not _is_staff(event):
        abort(403)
    sig = next((s for s in sigs.listing(db, event_id, event) if s.get('id') == sig_id), None)
    if not sig or not sig.get('image_key'):
        abort(404)
    try:
        data = get_private(sig['image_key'])
    except StorageError:
        abort(404)
    return Response(data, mimetype='image/png', headers={'Cache-Control': 'private, no-store'})


@certificates_bp.route('/events/<event_id>/style', methods=['POST'])
@login_required
def choose_style(event_id):
    import certificate_pdf
    from utils import log_action
    _event_or_abort(event_id, 'edit_event')
    style = request.form.get('style', '')
    if style not in certificate_pdf.STYLES:
        flash("Choose one of the templates.", 'danger')
    else:
        db.collection('events').document(event_id).update({'cert_style': style})
        log_action(db, "CERT_TEMPLATE_CHOSEN", f"{session.get('user_id')}: {style} for event {event_id}")
        flash("Template saved.", 'success')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/preview.png')
@login_required
def preview(event_id):
    """The certificate as it will look: the real signatories, sample data."""
    import certificate_pdf
    import services_certificates as certs
    import services_signatories as sigs
    event = _event_or_abort(event_id, 'edit_event', 'issue_certificates')
    kind = request.args.get('type') or certs.attendance_type(event)
    if kind not in certs.TYPES:
        kind = 'participation'
    sample = {'name': SAMPLE['name'], 'cert_type': kind, 'position': 1 if kind == 'position' else None,
              'designation': '', 'institution': '', 'hours': float(event.get('activity_hours') or 0) or None,
              'points': float(event.get('activity_points') or 0) or None}
    data = certs.wording(event, sample)
    if data.get('design'):           # the organiser's own design (UPG-206), with the longest real name
        import services_certificate_design as design
        values = _sample_values(event)
        data = dict(data, team=values['team'], usn=values['usn'], institution=values['college'])
        pdf = certificate_pdf.render_design(number=SAMPLE['number'], name=values['name'], data=data,
                                            design=data['design'], image=design.image(data['design']),
                                            verify_url=certs.verify_url(SAMPLE['number']))
        return Response(certificate_pdf.to_png(pdf, scale=1.4), mimetype='image/png',
                        headers={'Cache-Control': 'private, no-store'})
    signatories = sigs.listing(db, event_id, event)
    pdf = certificate_pdf.render(number=SAMPLE['number'], name=SAMPLE['name'], data=data, cert_type=kind,
                                 signatories=signatories, verify_url=certs.verify_url(SAMPLE['number']),
                                 issued_on='(issue date)', style=event.get('cert_style') or 'classic',
                                 signature_bytes=sigs.image_bytes(signatories))
    return Response(certificate_pdf.to_png(pdf, scale=1.4), mimetype='image/png',
                    headers={'Cache-Control': 'private, no-store'})


# ── The organiser's own design (UPG-206) ────────────────────────────────────

@certificates_bp.route('/events/<event_id>/design', methods=['POST'])
@login_required
def upload_design(event_id):
    import services_certificate_design as design
    _event_or_abort(event_id, 'edit_event')
    upload = request.files.get('design')
    try:
        saved = design.upload(db, event_id, upload.read() if upload else b'',
                              filename=getattr(upload, 'filename', '') or '', actor=session.get('user_id', ''))
        flash("Design uploaded. Now place the name on it and save.", 'success')
        if saved['low_res']:
            flash(f"This design is {saved['width']} × {saved['height']} px and may print blurry; "
                  f"{design.BEST[0]} × {design.BEST[1]} px is best.", 'warning')
    except design.DesignError as exc:
        flash(str(exc), 'danger')
    return redirect(f'/certificates/events/{event_id}#design')


@certificates_bp.route('/events/<event_id>/design/settings', methods=['POST'])
@login_required
def design_settings(event_id):
    import services_certificate_design as design
    event = _event_or_abort(event_id, 'edit_event')
    try:
        design.save_settings(db, event_id, event, request.form, actor=session.get('user_id', ''))
        flash("Placement saved. Certificates issued from now on use it.", 'success')
    except design.DesignError as exc:
        flash(str(exc), 'danger')
    return redirect(f'/certificates/events/{event_id}#design')


@certificates_bp.route('/events/<event_id>/design/delete', methods=['POST'])
@login_required
def remove_design(event_id):
    import services_certificate_design as design
    _event_or_abort(event_id, 'edit_event')
    design.remove(db, event_id, actor=session.get('user_id', ''))
    flash("Your design is removed; the built-in template is used again. Certificates already issued keep theirs.",
          'success')
    return redirect(f'/certificates/events/{event_id}#design')


# ── The certificate designer (UPG-532) ──────────────────────────────────────

@certificates_bp.route('/events/<event_id>/designer')
@login_required
def designer(event_id):
    """Build the certificate in the portal: text, logos, shapes, crop, erase,
    shadows and outlines, layers, group, and name placeholders."""
    import services_certificate_design as design
    import services_certificates as certs
    event = _event_or_abort(event_id, 'edit_event')
    about = {'event_title': event.get('title') or '', 'date': event.get('date') or '',
             'end_date': event.get('end_date') or ''}
    people = [design.values(p.get('name') or '', dict(p, **about))
              for p in certs.registered_people(db, event_id)[:500]]
    meta = event.get(design.LAYOUT_FIELD) or {}
    return render_template('certificates/designer.html', event=event, people=people,
                           has_layout=bool(meta.get('layout_key')), saved_at=meta.get('saved_at') or '',
                           has_design=design.get(event) is not None, labels=design.LABELS,
                           samples=_sample_values(event))


@certificates_bp.route('/events/<event_id>/designer/layout.json')
@login_required
def designer_layout(event_id):
    """The layout last saved, or ?version=<id> for an earlier one (UPG-555)."""
    import services_certificate_design as design
    event = _event_or_abort(event_id, 'edit_event')
    layout = design.saved_layout(event, str(request.args.get('version') or '')[:64])
    if layout is None:
        abort(404)
    resp = jsonify(layout)
    resp.headers['Cache-Control'] = 'private, no-store'
    return resp


@certificates_bp.route('/events/<event_id>/designer/versions.json')
@login_required
def designer_versions(event_id):
    """The designs saved from the designer, newest first (UPG-555)."""
    import services_certificate_design as design
    event = _event_or_abort(event_id, 'edit_event')
    out = [{'id': v['id'], 'saved_at': v.get('saved_at', ''), 'saved_by': _name_of(v.get('saved_by', ''))}
           for v in design.versions(event)]
    resp = jsonify(versions=out)
    resp.headers['Cache-Control'] = 'private, no-store'
    return resp


def _name_of(user_id: str) -> str:
    """Who saved a version: their name, else the account id."""
    if not user_id:
        return ''
    try:
        doc = db.collection('users').document(user_id).get()
        return ((doc.to_dict() or {}).get('name') if doc.exists else '') or user_id
    except Exception:
        return user_id


@certificates_bp.route('/events/<event_id>/designer/proof.pdf', methods=['POST'])
@login_required
def designer_proof(event_id):
    """The page as it looks in the designer, as a PDF to print and check (UPG-556):
    A4 edge to edge, or with a print-safe margin, or fitted on US Letter."""
    import services_certificate_design as design
    _event_or_abort(event_id, 'edit_event')
    if (request.content_length or 0) > 20 * 1024 * 1024:
        return jsonify(ok=False, error="The page is too large to export."), 413
    body = request.get_json(silent=True) or {}
    try:
        pdf = design.proof_pdf(body.get('page'), str(body.get('paper') or 'a4'), bool(body.get('margin')))
    except design.DesignError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    return Response(pdf, mimetype='application/pdf',
                    headers={'Cache-Control': 'private, no-store',
                             'Content-Disposition': 'attachment; filename="certificate-proof.pdf"'})


@certificates_bp.route('/events/<event_id>/designer', methods=['POST'])
@login_required
def designer_save(event_id):
    import services_certificate_design as design
    _event_or_abort(event_id, 'edit_event')
    if (request.content_length or 0) > 20 * 1024 * 1024:
        return jsonify(ok=False, error="The design is too large to save. Use smaller pictures."), 413
    try:
        design.save_from_designer(db, event_id, request.get_json(silent=True) or {},
                                  actor=session.get('user_id', ''))
    except design.DesignError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    return jsonify(ok=True, next=f'/certificates/events/{event_id}#design')


@certificates_bp.route('/events/<event_id>/design/fonts', methods=['POST'])
@login_required
def upload_font(event_id):
    """The organiser's own font, to match their design's lettering (UPG-330)."""
    import services_certificate_design as design
    event = _event_or_abort(event_id, 'edit_event')
    upload = request.files.get('font')
    try:
        entry = design.upload_font(db, event_id, event, upload.read() if upload else b'',
                                   filename=getattr(upload, 'filename', '') or '', actor=session.get('user_id', ''))
        flash(f"{entry['name']} is uploaded. Pick it in a box's Font list, then save the placement.", 'success')
    except design.DesignError as exc:
        flash(str(exc), 'danger')
    return redirect(f'/certificates/events/{event_id}#design')


@certificates_bp.route('/events/<event_id>/design/fonts/<font_id>/delete', methods=['POST'])
@login_required
def remove_font(event_id, font_id):
    import services_certificate_design as design
    event = _event_or_abort(event_id, 'edit_event')
    entry = design.remove_font(db, event_id, event, font_id, actor=session.get('user_id', ''))
    if entry:
        flash(f"{entry['name']} is removed; boxes that used it print in Noto Sans. "
              "Certificates already issued keep their font.", 'success')
    return redirect(f'/certificates/events/{event_id}#design')


@certificates_bp.route('/events/<event_id>/design/fonts/<font_id>.ttf')
@login_required
def font_file(event_id, font_id):
    """An uploaded font, for the placement preview: the event's organisers only."""
    import services_certificate_design as design
    from utils_storage import StorageError
    event = _event_or_abort(event_id, 'edit_event', 'issue_certificates')
    try:
        data = design.font_file(design.get(event) or {}, font_id)
    except StorageError:
        data = None
    if not data:
        abort(404)
    return Response(data, mimetype='font/ttf', headers={'Cache-Control': 'private, no-store'})


@certificates_bp.route('/events/<event_id>/design.jpg')
@login_required
def design_image(event_id):
    """The uploaded design, for the event's organisers only (never a public URL)."""
    import services_certificate_design as design
    from utils_storage import StorageError
    event = _event_or_abort(event_id, 'edit_event', 'issue_certificates')
    current = design.get(event)
    if current is None:
        abort(404)
    try:
        data = design.image(current)
    except StorageError:
        abort(404)
    return Response(data, mimetype='image/jpeg', headers={'Cache-Control': 'private, no-store'})


# ── Issuing (UPG-124) ───────────────────────────────────────────────────────

@certificates_bp.route('/events/<event_id>/issue', methods=['POST'])
@login_required
def issue(event_id):
    """Issue the certificates in the background, in chunks: only the
    participation (or completion) certificates, or every type the event owes (UPG-331)."""
    import services_certificate_runs as runs
    import services_certificates as certs
    event = _event_or_abort(event_id, 'issue_certificates')
    which = request.form.get('which', 'all')    # the page's list starts on participation
    kinds = None if which == 'all' else [certs.attendance_type(event)]
    try:
        run = runs.start(db, event_id, session.get('user_id', ''), kinds=kinds)
        what = 'certificates' if kinds is None else f"{kinds[0]} certificates"
        flash(f"Issuing {run['total']} {what} in the background. This page shows the progress.", 'success')
    except certs.CertificateError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/runs/<run_id>')
@login_required
def run_progress(event_id, run_id):
    import services_certificate_runs as runs
    _event_or_abort(event_id, 'issue_certificates', 'edit_event')
    run = runs.get(db, run_id)
    if not run or run.get('event_id') != event_id:
        abort(404)
    return dict(runs.progress(run), id=run_id)


@certificates_bp.route('/events/<event_id>/runs/<run_id>/retry', methods=['POST'])
@login_required
def retry_run(event_id, run_id):
    import services_certificate_runs as runs
    import services_certificates as certs
    _event_or_abort(event_id, 'issue_certificates')
    run = runs.get(db, run_id)
    if not run or run.get('event_id') != event_id:
        abort(404)
    try:
        runs.retry(db, run_id, session.get('user_id', ''))
        flash("Retrying the certificates that failed.", 'success')
    except certs.CertificateError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/issue_one', methods=['POST'])
@login_required
def issue_one(event_id):
    """Issue one person's certificate by hand (e.g. after a late attendance fix)."""
    import services_certificate_runs as runs
    import services_certificates as certs
    from utils import log_action
    event = _event_or_abort(event_id, 'issue_certificates')
    pair = request.form.get('pair', '')
    owed = next((r for r in certs.recipients(db, event_id, event) if f"{r['person_key']}|{r['cert_type']}" == pair), None)
    problem = runs.ready_to_issue(event, [owed['cert_type']] if owed else None)
    if problem:
        flash(problem, 'danger')
        return _back(event_id)
    if owed is None:
        flash("That person isn't owed that certificate (check their attendance first).", 'danger')
        return _back(event_id)
    try:
        cert = certs.issue_one(event_id, event, owed, session.get('user_id', ''))
    except Exception as exc:
        flash(f"The certificate couldn't be made: {exc}", 'danger')
        return _back(event_id)
    if cert is None:
        flash(f"{owed['name']} already has this certificate.", 'info')
    else:
        log_action(db, "CERT_ISSUED_BY_HAND", f"{session.get('user_id')}: {cert['number']} "
                                              f"({owed['cert_type']}) to {owed['name']} for event {event_id}")
        flash(f"Certificate {cert['number']} issued to {owed['name']}.", 'success')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/auto', methods=['POST'])
@login_required
def auto_issue(event_id):
    """Switch the automatic issue on published results on or off."""
    from utils import log_action
    _event_or_abort(event_id, 'issue_certificates')
    on = request.form.get('auto') == 'on'
    db.collection('events').document(event_id).update({'cert_auto_issue': on})
    log_action(db, "CERT_AUTO_ISSUE", f"{session.get('user_id')}: {'on' if on else 'off'} for event {event_id}")
    flash("Position certificates will be issued when results are published." if on else
          "Position certificates won't be issued automatically.", 'success')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/participation', methods=['POST'])
@login_required
def participation(event_id):
    """Who gets the participation certificate, on how many of a multi-day event's
    days they must come (UPG-343), and the portal only or email too (UPG-310)."""
    from utils import log_action
    import services_certificates as certs
    event = _event_or_abort(event_id, 'issue_certificates')
    who = request.form.get('who', '')
    how = request.form.get('delivery', '')
    days = request.form.get('days', '') if certs.event_days(event) > 1 else ''
    if who not in certs.WHO or how not in certs.DELIVERY or (days and days not in certs.DAYS_NEEDED):
        flash("Choose who gets the certificate and how it reaches them.", 'danger')
        return _back(event_id)
    chosen = {'cert_who': who, 'cert_delivery': how}
    if days:
        chosen['cert_min_attendance_pct'] = certs.DAYS_NEEDED[days]
    db.collection('events').document(event_id).update(chosen)
    on_days = certs.days_text(dict(event, **chosen)) if who == 'present' else ''
    log_action(db, "CERT_PARTICIPATION", f"{session.get('user_id')}: {' '.join((who, on_days)).strip()}, {how} "
                                         f"for event {event_id}")
    flash(f"Participation certificates: {' '.join((certs.WHO[who].lower(), on_days)).strip()}, "
          f"{certs.DELIVERY[how].lower()}.", 'success')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/check_files', methods=['POST'])
@login_required
def check_files(event_id):
    """Check every stored PDF against the SHA-256 on its record."""
    import services_certificates as certs
    _event_or_abort(event_id, 'issue_certificates', 'edit_event')
    results = {c['number']: certs.file_check(c) for c in certs.for_event(event_id)}
    bad = sorted(n for n, r in results.items() if r != 'ok')
    if bad:
        flash(f"{len(bad)} of {len(results)} certificate files don't match their record: {', '.join(bad[:20])}", 'danger')
    else:
        flash(f"All {len(results)} certificate files match their records.", 'success')
    return _back(event_id)


# ── Delivery (UPG-125) ──────────────────────────────────────────────────────

def _may_download(cert) -> bool:
    """The certificate's own person, or the event's staff who manage certificates."""
    viewer = (session.get('user_id') or '').strip().lower()
    if viewer and viewer == (cert.get('email') or '').lower():
        return True
    doc = db.collection('events').document(cert['event_id']).get()
    event = dict(doc.to_dict() or {}, id=cert['event_id']) if doc.exists else {'id': cert['event_id']}
    return _can(event, 'issue_certificates') or _can(event, 'edit_event')


def _stored_pdf(cert):
    """The stored PDF, if it still matches its record; else abort."""
    import services_certificates as certs
    from utils_storage import get_private
    state = certs.file_check(cert)
    if state != 'ok':
        abort(404 if state == 'missing' else 409)
    return get_private(cert['pdf_key'])


def _pdf_response(cert):
    return Response(_stored_pdf(cert), mimetype='application/pdf', headers={
        'Content-Disposition': f"attachment; filename=Certificate-{cert['number']}.pdf",
        'Cache-Control': 'private, no-store'})


@certificates_bp.route('/mine')
@login_required
def mine():
    """The signed-in person's certificates (students and faculty)."""
    import services_certificates as certs
    import services_certificate_changes as changes
    rows = [dict(c, type_title=certs.TYPES.get(c['cert_type'], {}).get('title', 'Certificate'),
                 event_title=(c['data'] or {}).get('event_title') or 'Event', verify=certs.verify_url(c['number']),
                 pending=changes.pending_for(db, c['number']))
            for c in certs.for_person([session.get('user_id', '')])]
    for c in rows:
        phrase = (c['data'] or {}).get('phrase')
        own_words = c['cert_type'] in certs.AWARD_TYPES and phrase != certs.TYPES[c['cert_type']]['phrase']
        c['award_line'] = phrase if own_words else ''      # which award, when there are two (UPG-698)
        # a revoked one has nothing to add (UPG-575)
        c['linkedin_add'] = certs.linkedin_add_url(c, c['type_title'], c['event_title']) if c['status'] == 'valid' else ''
    return render_template('certificates/mine.html', certificates=rows)


def _own(number):
    import services_certificates as certs
    cert = certs.by_number(str(number).strip().upper())
    if not cert:
        abort(404)
    if not _may_download(cert):
        abort(403)
    if cert['status'] != 'valid':
        abort(410)                    # revoked (UPG-127)
    return cert


@certificates_bp.route('/c/<number>/pdf')
@login_required
def own_pdf(number):
    return _pdf_response(_own(number))


@certificates_bp.route('/c/<number>/png')
@login_required
def own_png(number):
    """The certificate as an image, to post on LinkedIn."""
    import certificate_pdf
    cert = _own(number)
    return Response(certificate_pdf.to_png(_stored_pdf(cert), scale=2.0), mimetype='image/png', headers={
        'Content-Disposition': f"attachment; filename=Certificate-{cert['number']}.png",
        'Cache-Control': 'private, no-store'})


@certificates_bp.route('/download/<token>')
def signed_download(token):
    """The emailed link: signed, and it expires (CERT_LINK_DAYS)."""
    import services_certificates as certs
    from itsdangerous import BadSignature, SignatureExpired
    try:
        claim = certs.read_token(token)
    except SignatureExpired:
        return render_template('certificates/link_problem.html', expired=True), 410
    except BadSignature:
        return render_template('certificates/link_problem.html', expired=False), 404
    cert = certs.by_number(claim.get('n', ''), claim.get('v'))
    if not cert:
        abort(404)
    if not cert['is_current'] or cert['status'] != 'valid':
        return render_template('certificates/link_problem.html', expired=False, replaced=True,
                               number=cert['number']), 410
    return _pdf_response(cert)


# ── Corrections and revocation (UPG-127) ────────────────────────────────────

@certificates_bp.route('/c/<number>/correction', methods=['POST'])
@login_required
def ask_correction(number):
    """The certificate's own person asks for their name to be corrected."""
    import services_certificate_changes as changes
    try:
        changes.request_correction(db, str(number).strip().upper(), session.get('user_id', ''),
                                   request.form.get('new_name', ''), request.form.get('reason', ''))
        flash("Your correction was sent to the event's organiser.", 'success')
    except changes.ChangeError as exc:
        flash(str(exc), 'danger')
    return redirect('/certificates/mine')


@certificates_bp.route('/events/<event_id>/corrections/<request_id>/<decision>', methods=['POST'])
@login_required
def decide_correction(event_id, request_id, decision):
    import services_certificate_changes as changes
    _event_or_abort(event_id, 'issue_certificates')
    if decision not in ('approve', 'reject'):
        abort(404)
    actor = session.get('user_id', '')
    try:
        if decision == 'approve':
            cert = changes.approve(db, event_id, request_id, actor)
            flash(f"Corrected: {cert['number']} is now version {cert['version']} in the name {cert['name']}.", 'success')
        else:
            changes.reject(db, event_id, request_id, actor, request.form.get('note', ''))
            flash("Correction rejected; the certificate is unchanged.", 'success')
    except changes.ChangeError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/revoke', methods=['POST'])
@login_required
def revoke(event_id):
    import services_certificate_changes as changes
    import services_certificates as certs
    _event_or_abort(event_id, 'issue_certificates')
    cert = certs.by_number(str(request.form.get('number', '')).strip().upper())
    if not cert or cert['event_id'] != event_id:
        abort(404)
    try:
        changes.revoke(db, cert['number'], session.get('user_id', ''), request.form.get('reason', ''))
        flash(f"Certificate {cert['number']} revoked.", 'success')
    except changes.ChangeError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/restore', methods=['POST'])
@login_required
def restore(event_id):
    """Make a revoked certificate valid again (UPG-360)."""
    import services_certificate_changes as changes
    import services_certificates as certs
    _event_or_abort(event_id, 'issue_certificates')
    cert = certs.by_number(str(request.form.get('number', '')).strip().upper())
    if not cert or cert['event_id'] != event_id:
        abort(404)
    try:
        changes.restore(db, cert['number'], session.get('user_id', ''))
        flash(f"Certificate {cert['number']} of {cert['name']} is valid again.", 'success')
    except changes.ChangeError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)


@certificates_bp.route('/events/<event_id>/match_results', methods=['POST'])
@login_required
def match_results(event_id):
    """Take back the certificates a corrected result left wrong and issue the right ones (UPG-750)."""
    import services_certificate_changes as changes
    import services_certificates as certs
    _event_or_abort(event_id, 'issue_certificates')
    try:
        taken, issued = changes.match_results(db, event_id, session.get('user_id', ''))
        flash(f"{taken} certificate{'' if taken == 1 else 's'} taken back, {issued} issued for the corrected results.", 'success')
    except (changes.ChangeError, certs.CertificateError) as exc:
        flash(str(exc), 'warning')
    return _back(event_id)


# ── Lists, exports and counts (UPG-128) ─────────────────────────────────────

SEARCH_FIELDS = ('name', 'number', 'type_title', 'cert_type')


def _filtered(event_id):
    import services_certificates as certs
    from utils_pagination import matches
    q = (request.args.get('q') or '').strip()
    return [r for r in certs.list_rows(event_id) if matches(r, q, SEARCH_FIELDS)]


@certificates_bp.route('/events/<event_id>/list')
@login_required
def event_list(event_id):
    """Every certificate the event issued: search and pages (25 a page)."""
    import services_certificates as certs
    from utils_pagination import paginate_items
    event = _event_or_abort(event_id, 'edit_event', 'issue_certificates')
    page = paginate_items(certs.list_rows(event_id), search_fields=SEARCH_FIELDS)
    return render_template('certificates/list.html', event=event, page=page)


@certificates_bp.route('/events/<event_id>/export.<kind>')
@login_required
def event_export(event_id, kind):
    """The same rows as the list (with its search), as CSV or XLSX."""
    import services_certificates as certs
    import services_export
    event = _event_or_abort(event_id, 'edit_event', 'issue_certificates')
    rows = certs.export_rows(_filtered(event_id))
    from routes_spoc import _export_name
    if kind == 'csv':
        return Response(services_export.to_csv(rows, certs.EXPORT_COLUMNS), mimetype='text/csv', headers={
            'Content-Disposition': f"attachment; filename={_export_name(event, 'Certificates.csv')}"})
    if kind == 'xlsx':
        return Response(services_export.to_xlsx([('Certificates', certs.EXPORT_COLUMNS, rows)]),
                        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers={
                            'Content-Disposition': f"attachment; filename={_export_name(event, 'Certificates.xlsx')}"})
    abort(404)


@certificates_bp.route('/reports/counts')
@login_required
def college_counts():
    """Certificates per department, event type and month, college-wide (admins)."""
    import services_certificates as certs
    import services_export
    if session.get('role') not in ('SuperAdmin', 'Super Admin', 'UniversityAdmin'):
        abort(403)
    rows = certs.college_counts(db)
    if request.args.get('format') == 'csv':
        return Response(services_export.to_csv([[r['department'], r['event_type'], r['month'], r['certificates']]
                                                for r in rows], ['Department', 'Event type', 'Month', 'Certificates']),
                        mimetype='text/csv', headers={'Content-Disposition': 'attachment; filename=certificate-counts.csv'})
    return render_template('certificates/counts.html', rows=rows, total=sum(r['certificates'] for r in rows))


@certificates_bp.route('/events/<event_id>/award', methods=['POST'])
@login_required
def award(event_id):
    """Award a merit or special-mention certificate to a registered person (UPG-142)."""
    import services_certificates as certs
    _event_or_abort(event_id, 'issue_certificates')
    kind, person = request.form.get('kind', ''), request.form.get('person', '')
    note = ' '.join(request.form.get('note', '').split())
    try:
        # A second award for something else is a certificate of its own (UPG-739)
        another = kind in certs.AWARD_TYPES and note and certs.current(event_id, person, kind)
        cert = certs.award(db, event_id, person, kind, note, session.get('user_id', ''), title=note if another else '')
        title = certs.TYPES.get(kind, {}).get('title', 'Certificate')
        flash(f"{title} {cert['number']} issued to {cert['name']}." if cert else
              "That person already has this certificate. For another award, type what it is for under Wording."
              if kind in certs.AWARD_TYPES else "That person already has this certificate.",
              'success' if cert else 'info')
    except certs.CertificateError as exc:
        flash(str(exc), 'danger')
    return _back(event_id)
