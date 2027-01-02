"""Event photo gallery (UPG-170).

Only the event's staff upload or remove photos. Each upload is re-encoded as
a JPEG of at most 2000 px, with no EXIF except the date taken: the GPS
position is removed from the file (and kept, for staff only, so the photo can
still be NAAC evidence). Photos sit in private storage and are shown through
links signed by the app that stop working after an hour.

Anyone who can see a photo can ask for it to be taken down. The organiser is
notified; accepting hides the photo at once.

Collections: ``event_photos`` and ``photo_takedowns``.
"""
from __future__ import annotations

import datetime
import io
import uuid

PHOTOS = 'event_photos'
TAKEDOWNS = 'photo_takedowns'
MAX_BYTES = 12 * 1024 * 1024
MAX_SIDE = 2000
LINK_SECONDS = 60 * 60
_SALT = 'event-photo'


class GalleryError(ValueError):
    """A request the gallery refuses, with a message for the person."""


def _now():
    return datetime.datetime.now()


def _exif_date_and_gps(image):
    date, gps = '', None
    try:
        exif = image.getexif()
        date = str(exif.get(36867) or exif.get(306) or '')   # DateTimeOriginal, else DateTime
        if not date:
            date = str(exif.get_ifd(0x8769).get(36867) or '')
        from services_naac import _geotag
        gps = _geotag(image)
    except Exception:
        pass
    return date, gps


def reencode(data: bytes):
    """(jpeg_bytes, date_taken, geotag): a clean JPEG, no metadata but the date."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if not data:
        raise GalleryError('Choose a photo to upload.')
    if len(data) > MAX_BYTES:
        raise GalleryError('A photo must be 12 MB or smaller.')
    try:
        image = Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP'))   # no other decoder is tried (UPG-851)
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise GalleryError('Upload a JPG or PNG photo.')
    if image.format not in ('JPEG', 'PNG', 'WEBP'):
        raise GalleryError('Upload a JPG or PNG photo.')
    date, gps = _exif_date_and_gps(image)
    image = ImageOps.exif_transpose(image)      # keep it the right way up once EXIF is gone
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    if image.mode not in ('RGB', 'L'):
        image = image.convert('RGB')
    out = io.BytesIO()
    kwargs = {'format': 'JPEG', 'quality': 85, 'optimize': True}
    if date:
        exif = Image.Exif()
        exif[306] = date[:19]                     # DateTime only
        kwargs['exif'] = exif.tobytes()
    image.save(out, **kwargs)
    return out.getvalue(), date[:19], gps


def _doc(db, coll, doc_id):
    d = db.collection(coll).document(str(doc_id)).get() if doc_id else None
    return dict(d.to_dict() or {}, id=d.id) if d is not None and d.exists else None


def get(db, photo_id):
    return _doc(db, PHOTOS, photo_id)


def add(db, event_id, data, caption='', by=''):
    from utils_storage import put_private
    clean, date, gps = reencode(data)
    photo_id = f"PH-{uuid.uuid4().hex[:12].upper()}"
    key = put_private(clean, f"gallery/{event_id}/{photo_id}.jpg", 'image/jpeg')
    row = {'event_id': str(event_id), 'key': key, 'caption': (caption or '').strip()[:200], 'taken_at': date,
           'geotag': gps, 'size': len(clean), 'hidden': False, 'evidence_file_id': '',
           'uploaded_by': by, 'uploaded_at': _now().isoformat(timespec='seconds')}
    db.collection(PHOTOS).document(photo_id).set(row)
    return dict(row, id=photo_id)


def photos_for(db, event_id, include_hidden=False):
    rows = [dict(d.to_dict() or {}, id=d.id) for d in db.collection(PHOTOS).where('event_id', '==', str(event_id)).stream()]
    if not include_hidden:
        rows = [r for r in rows if not r.get('hidden')]
    return sorted(rows, key=lambda r: str(r.get('uploaded_at') or ''))


def delete(db, photo_id):
    photo = get(db, photo_id)
    if not photo:
        return
    db.collection(PHOTOS).document(photo_id).delete()
    for t in db.collection(TAKEDOWNS).where('photo_id', '==', photo_id).stream():
        db.collection(TAKEDOWNS).document(t.id).delete()


def use_as_evidence(db, photo_id, by=''):
    """Add the photo to the event's NAAC report as a photo (UPG-144), once."""
    import services_naac
    from utils_storage import get_private
    photo = get(db, photo_id)
    if not photo:
        raise GalleryError('That photo no longer exists.')
    if photo.get('evidence_file_id'):
        return photo['evidence_file_id']
    entry = services_naac.add_file(db, photo['event_id'], 'photo', f"{photo_id}.jpg", get_private(photo['key']), by)
    if photo.get('geotag'):   # the position was taken off the gallery copy; the report keeps it
        report = services_naac.get_report(db, photo['event_id'])
        for f in report.get('files') or []:
            if f.get('id') == entry['id']:
                f['geotag'] = photo['geotag']
        db.collection(services_naac.REPORTS).document(photo['event_id']).set(report)
    db.collection(PHOTOS).document(photo_id).update({'evidence_file_id': entry['id']})
    return entry['id']


# ── signed links ────────────────────────────────────────────────────────

def _serializer():
    from flask import current_app
    from itsdangerous import URLSafeTimedSerializer
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt=_SALT)


def signed_link(photo_id, download=False) -> str:
    token = _serializer().dumps(photo_id)
    return f"/gallery/photo/{token}" + ('?download=1' if download else '')


def read_link(token):
    """The photo ID in a signed link, or None when it's forged or expired."""
    from itsdangerous import BadSignature, SignatureExpired
    try:
        return _serializer().loads(token, max_age=LINK_SECONDS)
    except (BadSignature, SignatureExpired):
        return None


# ── takedown requests ───────────────────────────────────────────────────

def request_takedown(db, photo_id, email, reason):
    photo = get(db, photo_id)
    if not photo or photo.get('hidden'):
        raise GalleryError('That photo is not shown any more.')
    reason = (reason or '').strip()[:500]
    if len(reason) < 5:
        raise GalleryError('Tell the organiser why the photo should come down.')
    req_id = f"TD-{uuid.uuid4().hex[:10].upper()}"
    row = {'photo_id': photo_id, 'event_id': photo['event_id'], 'email': str(email or '').lower(),
           'reason': reason, 'status': 'pending', 'requested_at': _now().isoformat(timespec='seconds')}
    db.collection(TAKEDOWNS).document(req_id).set(row)
    ev = _doc(db, 'events', photo['event_id']) or {}
    import services_naac
    organiser = services_naac.organiser_email(ev) or str(ev.get('created_by') or '').lower()
    if organiser:
        try:
            from routes_notifications_v2 import create_notification
            create_notification(db, user_email=organiser, notif_type='photo_takedown',
                                title='A photo takedown request',
                                message=f"Someone asked for a photo of {ev.get('title', 'your event')} to be taken down.",
                                link=f"/event/{photo['event_id']}/gallery/manage")
        except Exception:
            pass
    return dict(row, id=req_id, organiser=organiser)


def takedowns_for(db, event_id):
    rows = [dict(d.to_dict() or {}, id=d.id)
            for d in db.collection(TAKEDOWNS).where('event_id', '==', str(event_id)).stream()]
    return sorted(rows, key=lambda r: str(r.get('requested_at') or ''))


def decide_takedown(db, req_id, accept, by=''):
    req = _doc(db, TAKEDOWNS, req_id)
    if not req:
        raise GalleryError('That request no longer exists.')
    db.collection(TAKEDOWNS).document(req_id).update({'status': 'accepted' if accept else 'declined',
                                                      'decided_by': by})
    if accept and get(db, req['photo_id']):
        db.collection(PHOTOS).document(req['photo_id']).update({'hidden': True, 'hidden_by': by})
    return req
