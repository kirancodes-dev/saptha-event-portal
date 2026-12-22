"""routes_gallery.py — event photo gallery (UPG-170).

/event/<event_id>/gallery                 the photos (anyone who can see the event)
/event/<event_id>/gallery/manage          upload, remove, NAAC evidence, takedown requests (staff)
/event/<event_id>/gallery/upload          POST, staff only
/gallery/<photo_id>/delete|evidence       POST, staff only
/gallery/<photo_id>/takedown              POST, anyone signed in
/gallery/takedown/<req_id>/<accept|decline>  POST, staff only
/gallery/photo/<signed token>             the image, through a link that expires
"""
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, session

from models import db
from utils import login_required, log_action
import services_gallery as sg

gallery_bp = Blueprint('gallery', __name__)

ADMIN_ROLES = ('SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin')


def _event(event_id):
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    return dict(doc.to_dict() or {}, id=doc.id)


def _is_staff(ev) -> bool:
    if not session.get('user_id'):
        return False
    if session.get('role') in ADMIN_ROLES:
        return True
    from services_permission import can
    return can(session, 'edit_event', ev, db=db) or can(session, 'manage_registrations', ev, db=db)


def _visible(ev) -> bool:
    if str(ev.get('status') or '').lower() in ('draft', 'pending_approval', 'rejected'):
        return _is_staff(ev)
    return True


def _staff_event(event_id):
    ev = _event(event_id)
    if not _is_staff(ev):
        abort(403)
    return ev


@gallery_bp.route('/event/<event_id>/gallery')
def gallery(event_id):
    ev = _event(event_id)
    if not _visible(ev):
        abort(404)
    photos = sg.photos_for(db, event_id)
    for p in photos:
        p['src'], p['download'] = sg.signed_link(p['id']), sg.signed_link(p['id'], download=True)
    return render_template('gallery/gallery.html', ev=ev, photos=photos, staff=_is_staff(ev))


@gallery_bp.route('/event/<event_id>/gallery/manage')
@login_required
def manage(event_id):
    ev = _staff_event(event_id)
    photos = sg.photos_for(db, event_id, include_hidden=True)
    for p in photos:
        p['src'] = sg.signed_link(p['id'])
    by_id = {p['id']: p for p in photos}
    requests_ = sg.takedowns_for(db, event_id)
    for r in requests_:
        r['photo'] = by_id.get(r.get('photo_id'), {})
    return render_template('gallery/manage.html', ev=ev, photos=photos, takedowns=requests_)


@gallery_bp.route('/event/<event_id>/gallery/upload', methods=['POST'])
@login_required
def upload(event_id):
    _staff_event(event_id)
    files = request.files.getlist('photos')
    added, problems = 0, []
    for f in files[:30]:
        try:
            sg.add(db, event_id, f.read(), request.form.get('caption', ''), by=session.get('user_id', ''))
            added += 1
        except sg.GalleryError as exc:
            problems.append(f"{f.filename}: {exc}")
    if added:
        log_action(db, 'GALLERY_UPLOAD', f"{session.get('user_id')} added {added} photo(s) to {event_id}")
        flash(f"{added} photo{'s' if added != 1 else ''} added.", 'success')
    for p in problems[:5]:
        flash(p, 'warning')
    if not files:
        flash('Choose photos to upload.', 'warning')
    return redirect(f'/event/{event_id}/gallery/manage')


def _staff_photo(photo_id):
    photo = sg.get(db, photo_id)
    if not photo:
        abort(404)
    _staff_event(photo['event_id'])
    return photo


@gallery_bp.route('/gallery/<photo_id>/delete', methods=['POST'])
@login_required
def delete(photo_id):
    photo = _staff_photo(photo_id)
    sg.delete(db, photo_id)
    log_action(db, 'GALLERY_DELETE', f"{session.get('user_id')} removed photo {photo_id} from {photo['event_id']}")
    flash('Photo removed.', 'info')
    return redirect(f"/event/{photo['event_id']}/gallery/manage")


@gallery_bp.route('/gallery/<photo_id>/evidence', methods=['POST'])
@login_required
def evidence(photo_id):
    photo = _staff_photo(photo_id)
    try:
        sg.use_as_evidence(db, photo_id, by=session.get('user_id', ''))
        flash('Added to the NAAC report as a photo.', 'success')
    except Exception as exc:   # NAAC refuses (size, type) or storage failed
        flash(f"Couldn't add it to the NAAC report: {exc}", 'warning')
    return redirect(f"/event/{photo['event_id']}/gallery/manage")


@gallery_bp.route('/gallery/<photo_id>/takedown', methods=['POST'])
@login_required
def takedown(photo_id):
    photo = sg.get(db, photo_id)
    if not photo or not _visible(_event(photo['event_id'])):
        abort(404)
    try:
        sg.request_takedown(db, photo_id, session.get('user_id'), request.form.get('reason', ''))
        log_action(db, 'GALLERY_TAKEDOWN_REQUEST', f"{session.get('user_id')} asked to remove photo {photo_id}")
        flash('Thank you. The organiser has your request.', 'success')
    except sg.GalleryError as exc:
        flash(str(exc), 'warning')
    return redirect(f"/event/{photo['event_id']}/gallery")


@gallery_bp.route('/gallery/takedown/<req_id>/<action>', methods=['POST'])
@login_required
def decide(req_id, action):
    req = sg._doc(db, sg.TAKEDOWNS, req_id)
    if not req or action not in ('accept', 'decline'):
        abort(404)
    _staff_event(req['event_id'])
    sg.decide_takedown(db, req_id, action == 'accept', by=session.get('user_id', ''))
    log_action(db, 'GALLERY_TAKEDOWN_' + action.upper(), f"{session.get('user_id')}: request {req_id}")
    flash('Photo hidden.' if action == 'accept' else 'Request declined; the photo stays.', 'info')
    return redirect(f"/event/{req['event_id']}/gallery/manage")


@gallery_bp.route('/gallery/photo/<token>')
def photo(token):
    from utils_storage import StorageError, get_private
    photo_id = sg.read_link(token)
    photo = sg.get(db, photo_id) if photo_id else None
    if not photo:
        abort(404)
    if photo.get('hidden') and not _is_staff(_event(photo['event_id'])):
        abort(404)
    try:
        body = get_private(photo['key'])
    except StorageError:
        abort(404)
    headers = {'Cache-Control': 'private, max-age=600'}
    if request.args.get('download'):
        headers['Content-Disposition'] = f'attachment; filename="{photo_id}.jpg"'
    return Response(body, mimetype='image/jpeg', headers=headers)
