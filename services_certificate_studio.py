"""
services_certificate_studio.py — certificate designs kept, shared and used (UPG-800, UPG-804).

A design is two records: `certificate_designs` says whose it is and what it is
called, and `certificate_design_docs` holds the document with `rev`, which
grows by one with each save. A save names the rev it started from and is done
in one statement, so two people never overwrite each other without knowing.
Earlier states are kept as versions in private storage.

Using a design at an event freezes it: the document with its shapes, artwork,
pictures, fonts and logo goes into private storage under its SHA-256, and the
event's `cert_studio` field says which certificates it is for: `all`, or one
kind (winner, volunteer, …), which comes before `all`. A certificate keeps the
fingerprint it was issued with. Changing a design, the library or the logo
later never changes a certificate, and changes an event only when the design
is used again.
"""
import datetime
import hashlib
import json
import logging
import os
import re
import uuid
from functools import lru_cache
from typing import Any, Dict, List, Optional

import atomic_docs
import services_certificate_assets as assets
from certstudio import document
from certstudio.document import DesignError

logger = logging.getLogger(__name__)

DESIGNS, DOCS = 'certificate_designs', 'certificate_design_docs'
FIELD = 'cert_studio'
STATIC = '/static/certstudio/'
ALL = 'all'
KEEP_VERSIONS = 30
QUIET = datetime.timedelta(minutes=10)     # after this pause the state before is kept as a version
MAX_DESIGNS = 300
MAX_DOC_BYTES = 2 * 1024 * 1024
UPLOADED = 'uploaded'                      # a slot that says: the picture uploaded on the certificate page


class StudioError(ValueError):
    """Something to put right; `status` is the answer's number."""
    def __init__(self, text: str, status: int = 400):
        super().__init__(text)
        self.status = status


class Conflict(StudioError):
    """Somebody saved since: by whom, when, and the rev that is there now."""
    def __init__(self, row: dict):
        super().__init__(f"{row.get('name') or 'Somebody'} saved this design since you opened it.", 409)
        self.row = row


class Refused(StudioError):
    """The design can't be used as it is."""
    def __init__(self, problems: List[dict]):
        super().__init__(next(p['text'] for p in problems if p['level'] == 'stop'), 422)
        self.problems = problems


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=False)


def email_of(user) -> str:
    return str(user.get('user_id') or user.get('email') or '').strip().lower()


def _full_name(user) -> str:
    return str(user.get('name') or user.get('user_name') or email_of(user).split('@')[0])


# ── The documents, saved in one statement ───────────────────────────────────

def _row(design_id: str) -> Optional[dict]:
    return atomic_docs.read(DOCS, design_id)


def _start(design_id: str, row: dict) -> None:
    atomic_docs.start(DOCS, design_id, row)


def _swap(design_id: str, rev: int, row: dict) -> bool:
    """Put `row` in the place of the state numbered `rev`; False when that isn't the latest any more."""
    return atomic_docs.swap(DOCS, design_id, rev, row)


def _state(rev: int, doc: dict, user) -> dict:
    return {'rev': rev, 'by': email_of(user), 'name': _full_name(user), 'at': _now(), 'doc': doc}


def _forget(design_id: str) -> None:
    atomic_docs.drop(DOCS, design_id)


# ── Who may do what ─────────────────────────────────────────────────────────

def may_design(db, user) -> bool:
    """Whoever makes events, or helps to organise one."""
    from services_permission import ROLE_MAP, ROLE_PERMISSIONS, can
    if not email_of(user):
        return False
    if any(can(user, p, db=db) for p in ('create_event', 'edit_event', 'issue_certificates')):
        return True
    for d in db.collection('role_assignments').where('user_id', '==', email_of(user)).stream():
        role = str((d.to_dict() or {}).get('role') or '')
        if ROLE_PERMISSIONS.get(ROLE_MAP.get(role.lower(), role), set()) & {'edit_event', 'issue_certificates'}:
            return True
    return False


def may_share(db, user) -> bool:
    """The university's own designs are chosen by those who approve events."""
    from services_permission import can
    return can(user, 'approve_event', db=db)


def _event(db, event_id: str) -> Optional[dict]:
    if not event_id:
        return None
    doc = db.collection('events').document(event_id).get()
    return dict(doc.to_dict() or {}, id=event_id) if doc.exists else None


def may_edit(db, user, record: dict) -> bool:
    """Its owner, whoever may edit the event it was made for, and the admin."""
    from services_permission import can
    if record.get('owner') == email_of(user) or may_share(db, user):
        return True
    event = _event(db, record.get('event') or '')
    return bool(event) and can(user, 'edit_event', event, db=db)


def may_open(db, user, record: dict, event: Optional[dict] = None) -> bool:
    """Also everybody who designs, when it is the university's, and the
    organisers of an event that uses it (`event`, one they may edit)."""
    if record.get('shared') or may_edit(db, user, record):
        return True
    return bool(event) and any(s.get('design') == record['id'] for s in _slots(event).values())


# ── Designs ─────────────────────────────────────────────────────────────────

def find(db, design_id: str) -> Optional[dict]:
    if not re.fullmatch(r'[0-9a-f]{32}', str(design_id or '')):
        return None
    doc = db.collection(DESIGNS).document(design_id).get()
    return dict(doc.to_dict() or {}, id=design_id) if doc.exists else None


def _opened(db, user, design_id: str, change: bool = False, event: Optional[dict] = None) -> dict:
    record = find(db, design_id)
    if record is None or not may_open(db, user, record, event):
        raise StudioError("This design isn't there any more, or it is somebody else's.", 404)
    if change and not may_edit(db, user, record):
        raise StudioError("This design is the university's. Make a copy to change it.", 403)
    return record


def cleaned(db, raw: Any) -> dict:
    """What the browser sent as a design with only what a design may hold."""
    from certificate_pdf import FACES
    known: Dict[str, bool] = {}

    def font_ok(key: str) -> bool:
        if key in FACES:
            return True
        if key not in known:
            known[key] = bool(assets.fonts_of(db, [key]))
        return known[key]
    doc = document.clean(raw, font_ok)
    if len(_json(doc).encode()) > MAX_DOC_BYTES:
        raise DesignError("The design is too large to save. Remove some of its drawings.")
    return doc


def _title(name, default: str = 'Untitled design') -> str:
    return ' '.join(re.sub(r'[\x00-\x1f\x7f]', ' ', str(name or '')).split())[:100] or default


def create(db, user, name: str, raw: Any, *, event_id: str = '', kind: str = '') -> dict:
    """A new design of this person; `event_id` the event it is made for."""
    doc = cleaned(db, raw)
    mine = [d for d in db.collection(DESIGNS).where('owner', '==', email_of(user)).stream()]
    if len(mine) >= MAX_DESIGNS:
        raise StudioError(f"You have {MAX_DESIGNS} designs. Delete some you no longer need.")
    design_id = uuid.uuid4().hex
    state = _state(1, doc, user)
    _start(design_id, state)
    record = {'name': _title(name), 'owner': email_of(user), 'owner_name': _full_name(user), 'page': doc['page'],
              'event': event_id or '', 'kind': kind or '', 'shared': False, 'rev': 1, 'created_at': state['at'],
              'updated_at': state['at'], 'updated_by': state['name'], 'versions': []}
    db.collection(DESIGNS).document(design_id).set(record)
    return dict(record, id=design_id)


def load(db, user, design_id: str, event: Optional[dict] = None) -> dict:
    """The design as the editor opens it."""
    record = _opened(db, user, design_id, event=event)
    row = _row(design_id)
    if row is None:
        raise StudioError("This design isn't there any more.", 404)
    return {'id': design_id, 'name': record['name'], 'rev': row['rev'], 'doc': row['doc'],
            'mine': record.get('owner') == email_of(user), 'shared': bool(record.get('shared')),
            'can_edit': may_edit(db, user, record)}


def save(db, user, design_id: str, rev: Any, *, raw: Any = None, name: Optional[str] = None, force: bool = False,
         keep: bool = False) -> int:
    """Save a design that was at `rev`; its new number. Conflict when somebody
    saved since, unless `force`. `keep` keeps this state as a version."""
    record = _opened(db, user, design_id, change=True)
    if raw is None:
        if name is not None:
            db.collection(DESIGNS).document(design_id).update({'name': _title(name, record['name'])})
        return (_row(design_id) or {}).get('rev', record.get('rev', 1))
    doc = cleaned(db, raw)
    row = _row(design_id)
    if row is None:
        raise StudioError("This design was deleted meanwhile. Save it as a new one.", 404)
    for _ in range(5):
        if row['doc'] == doc and row['by'] == email_of(user):
            state = row                       # the same again: an answer that got lost on the way
            break
        if not force and str(rev) != str(row['rev']):
            raise Conflict(row)
        state = _state(row['rev'] + 1, doc, user)
        if _swap(design_id, row['rev'], state):
            break
        row = _row(design_id) or row
    else:
        raise Conflict(row)
    changes = {'rev': state['rev'], 'page': doc['page'], 'updated_at': state['at'], 'updated_by': state['name']}
    if name is not None:
        changes['name'] = _title(name, record['name'])
    versions = record.get('versions') or []
    if state is not row and _worth_keeping(row, state):
        versions = _with_version(design_id, versions, row)
    if keep:
        versions = _with_version(design_id, versions, state)
    if versions is not record.get('versions'):
        changes['versions'] = versions
    db.collection(DESIGNS).document(design_id).update(changes)
    return state['rev']


def _worth_keeping(before: dict, after: dict) -> bool:
    """The state somebody else left, or one from before a pause, is kept."""
    then, now = (datetime.datetime.fromisoformat(x['at']) for x in (before, after))
    return before['by'] != after['by'] or now - then > QUIET


def _with_version(design_id: str, versions: List[dict], row: dict) -> List[dict]:
    from utils_storage import put_private
    data = _json(row['doc']).encode()
    digest = hashlib.sha256(data).hexdigest()
    if versions and versions[0].get('sha256') == digest:
        return versions
    key = put_private(data, f'certificate_designs/{design_id}/{digest}.json', 'application/json')
    number = max((v['n'] for v in versions), default=0) + 1
    return ([{'n': number, 'at': row['at'], 'by': row['name'], 'key': key, 'sha256': digest}] + versions)[:KEEP_VERSIONS]


def versions(db, user, design_id: str) -> List[dict]:
    record = _opened(db, user, design_id, change=True)
    return [{k: v.get(k) for k in ('n', 'at', 'by')} for v in record.get('versions') or []]


def version(db, user, design_id: str, number: int) -> dict:
    """The document of an earlier version, to look at or to bring back."""
    record = _opened(db, user, design_id, change=True)
    entry = next((v for v in record.get('versions') or [] if v.get('n') == number), None)
    if entry is None:
        raise StudioError("That version isn't kept any more.", 404)
    from utils_storage import get_private
    return cleaned(db, json.loads(get_private(entry['key'])))


def restore(db, user, design_id: str, number: int) -> dict:
    """Bring a version back; the state it replaces becomes a version."""
    doc = version(db, user, design_id, number)
    row, record = _row(design_id), find(db, design_id)
    db.collection(DESIGNS).document(design_id).update(
        {'versions': _with_version(design_id, record.get('versions') or [], row)})
    rev = save(db, user, design_id, row['rev'], raw=doc, force=True)
    return {'rev': rev, 'doc': doc}


def copy(db, user, design_id: str, name: str = '', event: Optional[dict] = None) -> dict:
    """The person's own copy of a design they may open."""
    opened = load(db, user, design_id, event)
    return create(db, user, name or f"{opened['name']} (copy)", opened['doc'], event_id=(event or {}).get('id', ''))


def delete(db, user, design_id: str) -> None:
    """The design is gone; events that use it and certificates keep theirs."""
    from utils import log_action
    record = _opened(db, user, design_id, change=True)
    db.collection(DESIGNS).document(design_id).delete()
    _forget(design_id)
    log_action(db, 'CERT_DESIGN_DELETED', f"{email_of(user)}: {record['name']} ({design_id})")


def share(db, user, design_id: str, on: bool) -> None:
    """Make a design the university's, for every organiser, or stop that."""
    from utils import log_action
    if not may_share(db, user):
        raise StudioError("Only the admin can make a design the university's.", 403)
    record = _opened(db, user, design_id, change=True)
    db.collection(DESIGNS).document(design_id).update({'shared': bool(on)})
    log_action(db, 'CERT_DESIGN_SHARED' if on else 'CERT_DESIGN_UNSHARED',
               f"{email_of(user)}: {record['name']} ({design_id})")


def listing(db, user, event: Optional[dict] = None) -> List[dict]:
    """The person's designs, the university's, and (for an event they may edit)
    those made for it: the latest first."""
    me, out = email_of(user), []
    event_id = (event or {}).get('id') or ''
    for d in db.collection(DESIGNS).stream():
        r = d.to_dict() or {}
        mine = r.get('owner') == me
        if not (mine or r.get('shared') or (event_id and r.get('event') == event_id)):
            continue
        query = f'?design={d.id}' if event_id else ''
        out.append({'id': d.id, 'name': r.get('name') or 'Untitled design', 'page': r.get('page') or 'landscape',
                    'by': 'You' if mine else r.get('owner_name') or '', 'mine': mine, 'shared': bool(r.get('shared')),
                    'updated': r.get('updated_at') or '', 'rev': r.get('rev') or 1,
                    'thumb': f"/certificates/studio/designs/{d.id}/thumb.webp?v={r.get('rev') or 1}",
                    'url': f'/certificates/events/{event_id}/designer{query}' if event_id
                    else f'/certificates/studio/d/{d.id}'})
    return sorted(out, key=lambda x: x['updated'], reverse=True)


# ── What a design is drawn with ─────────────────────────────────────────────

def _pictures_in(doc: dict) -> List[str]:
    return sorted({i['src'][6:] for i in doc['items'] if i['t'] == 'image' and i['src'].startswith('asset:')})


def _drawn_with(db, doc: dict) -> dict:
    """The uploaded fonts and pictures of a design, for the PDF engine."""
    pictures = {}
    for asset_id in _pictures_in(doc):
        record = assets.find(db, asset_id)
        if record:
            try:
                pictures[asset_id] = assets.stored(record['key'])
            except Exception as exc:
                logger.warning("Certificate picture %s not read: %s", asset_id, exc)
    return {'own_fonts': assets.fonts_of(db, assets.font_keys(doc)), 'pictures': pictures}


def thumbnail(db, user, design_id: str) -> bytes:
    """A design's small picture (WebP), made when it is first asked for."""
    from certstudio import build
    from utils_storage import put_private
    record = _opened(db, user, design_id)
    row = _row(design_id)
    if row is None:
        raise StudioError("This design isn't there any more.", 404)
    kept = record.get('thumb') or {}
    if kept.get('rev') == row['rev']:
        try:
            return assets.stored(kept['key'])
        except Exception:
            logger.warning("Thumbnail of design %s is made again", design_id)
    data = build.picture(row['doc'], **_drawn_with(db, row['doc']))
    key = put_private(data, f"certificate_designs/{design_id}/{hashlib.sha256(data).hexdigest()}.webp", 'image/webp')
    db.collection(DESIGNS).document(design_id).update({'thumb': {'rev': row['rev'], 'key': key}})
    return data


# ── A certificate's details ─────────────────────────────────────────────────

def _number_text(value) -> str:
    try:
        return f'{float(value):g}' if float(value) else ''
    except (TypeError, ValueError):
        return str(value or '')


def values(data: dict, name: str, number: str = '', issued_on=None) -> Dict[str, str]:
    """What stands in a design for each detail, from what a certificate keeps
    (services_certificates.wording)."""
    import certificate_pdf
    import services_certificate_design as old
    from services_certificates import _ordinal
    from utils_email import _base_url
    brand = certificate_pdf.branding()
    position = data.get('position')
    out = {k: str(data.get(k) or '') for k in ('title', 'phrase', 'team', 'usn', 'designation', 'role', 'topic', 'grade',
                                               'course', 'note', 'department', 'venue')}
    out.update(name=str(name or ''), event=str(data.get('event_title') or ''), date=old.date_text(data),
               position=f'{_ordinal(int(position))} place' if position else '', college=str(data.get('institution') or ''),
               hours=_number_text(data.get('hours')), points=_number_text(data.get('points')), university=brand['name'],
               issued_on=old.nice_date(_day(issued_on)), number=number,
               link=re.sub(r'^https?://', '', _base_url()).rstrip('/') + '/verify', **document.title_parts(out['title']))
    return out


def _day(moment) -> str:
    """The day at the university (IST) of a moment; other words stay as they are."""
    if not hasattr(moment, 'astimezone'):
        return str(moment or '')
    from services_registration_state import IST
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment.astimezone(IST).date().isoformat()


def person_values(event: dict, recipient: dict) -> Dict[str, str]:
    """The details of a certificate that isn't issued yet, for a preview."""
    import services_certificates as certs
    return values(certs.wording(event, recipient), recipient.get('name') or '', document.samples()['number'],
                  datetime.datetime.now(datetime.timezone.utc))


def example(event: Optional[dict], kind: str = ALL) -> Dict[str, str]:
    """Example details, with the event's own title, date and wording for the kind."""
    import services_certificates as certs
    given = document.samples()
    if event is None:
        return given
    kind = kind if kind in certs.TYPES else certs.attendance_type(event)
    real = person_values(event, {'cert_type': kind, 'name': given['name'], 'position':
                                 {'winner': 1, 'runner_up': 2, 'position': 3}.get(kind),
                                 'hours': event.get('activity_hours'), 'points': event.get('activity_points')})
    return {k: real.get(k) or ('' if k in ('position', 'venue', 'department') else v) for k, v in given.items()}


@lru_cache(maxsize=64)
def _signature(key: str) -> tuple:
    import io
    from PIL import Image
    data = assets.stored(key)
    image = Image.open(io.BytesIO(data))
    return data, image.width / max(1, image.height)


def signers(signatories: List[dict]) -> List[dict]:
    """The signatories as the engine draws them; one whose picture can't be read keeps the line."""
    out = []
    for s in sorted(signatories or [], key=lambda x: x.get('order', 0)):
        person = {'name': s.get('name') or '', 'title': s.get('title') or '', 'image': None, 'ar': 3}
        if s.get('image_key'):
            try:
                person['image'], person['ar'] = _signature(s['image_key'])
            except Exception as exc:
                logger.warning("Signature %s not read: %s", s.get('id'), exc)
        out.append(person)
    return out


def check(db, doc: dict, event: Optional[dict] = None, kind: str = ALL, look: bool = True) -> List[dict]:
    """What to put right before this design prints certificates (certstudio/checks.py),
    with the event's own title, longest name and signatories."""
    from certstudio import checks
    given: Dict[str, Any] = {}
    if event is not None:
        import services_certificates as certs
        people = certs.registered_people(db, event['id'])
        longest = max((p['name'] or '' for p in people), key=len, default='')
        given = {'values': example(event, kind), 'longest': max(longest, checks.LONG_NAME, key=len)}
        if event.get('cert_signatories'):
            given['people'] = signers(event['cert_signatories'])
    problems = checks.problems(doc, look=look, **given, **_drawn_with(db, doc))
    if event is not None and has_signs(doc) and not _signed(event):
        problems.append({'level': 'warn', 'item': next(i['id'] for i in doc['items'] if i['t'] == 'signs'),
                         'text': "This event has no signature yet. Add who signs on the certificate page; "
                                 "no certificate is made before that."})
    return problems


def _signed(event: dict) -> bool:
    from services_signatories import ready
    return ready(event.get('cert_signatories') or [])


def has_signs(doc: dict) -> bool:
    return any(i['t'] == 'signs' and not i.get('hide') for i in doc['items'])


def proof(db, doc: dict, event: Optional[dict] = None, kind: str = ALL, given: Optional[dict] = None, *,
          letter: bool = False, margin: bool = False) -> bytes:
    """The design as a PDF with example details, or with those `given`; on A4,
    or US `letter` paper, with a blank edge for the printer or without."""
    from certstudio import build, pdf
    from services_certificates import verify_url
    shown = example(event, kind)
    shown.update({k: str(v)[:300] for k, v in (given or {}).items() if k in document.MERGE and isinstance(v, (str, int, float))})
    people = signers((event or {}).get('cert_signatories') or []) or build.EXAMPLE_PEOPLE
    return pdf.render(doc, shown, people=people, verify_url=verify_url(shown['number']), title='Certificate (proof)',
                      letter=letter, margin=margin, **_drawn_with(db, doc))


# ── Designs an event uses ───────────────────────────────────────────────────

def _slots(event: Optional[dict]) -> Dict[str, dict]:
    kept = ((event or {}).get(FIELD) or {}).get('slots')
    return {k: v for k, v in kept.items() if isinstance(v, dict)} if isinstance(kept, dict) else {}


def slot(event: Optional[dict], kind: str) -> Optional[dict]:
    """The design this kind of certificate is printed on: its own, else the one
    for all; None when it is the uploaded picture or the built-in page."""
    slots_ = _slots(event)
    found = slots_.get(kind) or slots_.get(ALL)
    return found if found and found.get('key') else None


def freeze(db, doc: dict) -> dict:
    """Store all a design is drawn with, for good: {'key', 'sha256'}."""
    from certstudio import library, logos
    from utils_storage import put_private
    pictures, marks = {}, {}
    for asset_id in _pictures_in(doc):
        record = assets.find(db, asset_id)
        if record:
            pictures[asset_id] = record['key']
    made = logos.pictures()
    for name in sorted({i['src'] for i in doc['items'] if i['t'] == 'image' and i['src'] in document.LOGOS} & set(made)):
        png, ratio = made[name]
        digest = hashlib.sha256(png).hexdigest()
        marks[name] = [put_private(png, f'certificate_designs/logos/{digest}.png', 'image/png'), ratio]
    data = _json({'v': 1, 'doc': library.freeze(doc), 'pictures': pictures, 'logos': marks,
                  'fonts': assets.fonts_of(db, assets.font_keys(doc))}).encode()
    digest = hashlib.sha256(data).hexdigest()
    return {'key': put_private(data, f'certificate_designs/frozen/{digest}.json', 'application/json'), 'sha256': digest}


@lru_cache(maxsize=32)
def frozen(key: str, sha256: str) -> dict:
    """A frozen design. One that was changed in the storage is refused."""
    data = assets.stored(key)
    if hashlib.sha256(data).hexdigest() != sha256:
        raise StudioError("The stored certificate design was changed. Use the design again on the certificate page.")
    return json.loads(data)


def use(db, user, event: dict, design_id: str, kinds: List[str], rev: Any = None) -> List[dict]:
    """Print the event's certificates of these kinds (`all`, or some) on this
    design from now on. Refused when something stops it; the warnings come back."""
    from certstudio import build
    from services_certificates import TYPES
    from utils import log_action
    from utils_storage import put_private
    kinds = [k for k in dict.fromkeys(kinds or []) if k == ALL or k in TYPES]
    if not kinds:
        raise StudioError("Choose which certificates use this design.")
    kinds = [ALL] if ALL in kinds else kinds
    record = _opened(db, user, design_id, event=event)
    row = _row(design_id)
    if row is None:
        raise StudioError("This design isn't there any more.", 404)
    if rev is not None and str(rev) != str(row['rev']):
        raise Conflict(row)
    problems = check(db, row['doc'], event, kinds[0])
    if any(p['level'] == 'stop' for p in problems):
        raise Refused(problems)
    kept = freeze(db, row['doc'])
    picture = build.picture(row['doc'], **_drawn_with(db, row['doc']))
    thumb = put_private(picture, f"certificate_designs/thumbs/{hashlib.sha256(picture).hexdigest()}.webp", 'image/webp')
    entry = dict(kept, design=design_id, name=record['name'], rev=row['rev'], page=row['doc']['page'], thumb=thumb,
                 signs=has_signs(row['doc']), at=_now(), by=email_of(user))
    slots_ = {k: v for k, v in _slots(event).items() if not (kinds == [ALL] and UPLOADED in v)}
    slots_.update({k: entry for k in kinds})
    _keep_slots(db, event, slots_)
    versions_ = _with_version(design_id, record.get('versions') or [], row)
    if versions_ is not record.get('versions') and may_edit(db, user, record):
        db.collection(DESIGNS).document(design_id).update({'versions': versions_})
    log_action(db, 'CERT_DESIGN_USED', f"{email_of(user)}: {record['name']} ({design_id}) for event {event['id']} "
                                       f"({', '.join(kinds)}; {kept['sha256'][:12]})")
    return problems


def _keep_slots(db, event: dict, slots_: Dict[str, dict]) -> None:
    db.collection('events').document(event['id']).update({FIELD: {'slots': slots_} if slots_ else None})
    event[FIELD] = {'slots': slots_} if slots_ else None


def unuse(db, user, event: dict, kind: str) -> None:
    """Back to the design before it in line: the one for all, else the
    uploaded picture, else the built-in page."""
    from utils import log_action
    slots_ = _slots(event)
    gone = slots_.pop(kind, None)
    if gone is None:
        return
    _keep_slots(db, event, slots_)
    log_action(db, 'CERT_DESIGN_UNUSED', f"{email_of(user)}: {gone.get('name') or 'uploaded picture'} for event "
                                         f"{event['id']} ({kind})")


def prefer_upload(db, event_id: str) -> None:
    """The picture just uploaded on the certificate page is the one to print on,
    for the certificate it covers, whatever design the event used before."""
    from services_certificates import attendance_type
    event = _event(db, event_id)
    slots_ = _slots(event)
    if slots_:
        slots_[attendance_type(event)] = {UPLOADED: True}
        _keep_slots(db, event, slots_)


def forget_upload(db, event_id: str) -> None:
    """The uploaded picture is gone, and so is the choice of it."""
    event = _event(db, event_id)
    slots_ = _slots(event)
    left = {k: v for k, v in slots_.items() if UPLOADED not in v}
    if left != slots_:
        _keep_slots(db, event, left)


def used(event: dict) -> bool:
    """Whether the event prints any certificate on a design of the studio."""
    return any(kept.get('key') for kept in _slots(event).values())


def slots(event: dict, db=None) -> List[dict]:
    """The designs an event uses, for its certificate page: the one for all
    first. With `db`, `changed` says that a design was saved since."""
    from services_certificates import TYPES
    out, event_id = [], event.get('id') or ''
    for kind, kept in sorted(_slots(event).items(), key=lambda kv: (kv[0] != ALL, list(TYPES).index(kv[0]) if kv[0] in TYPES else 99)):
        if not kept.get('key'):
            continue
        out.append({'kind': kind, 'title': 'Every certificate' if kind == ALL else kind_title(kind),
                    'name': kept.get('name') or 'Design', 'design': kept.get('design') or '',
                    'url': f'/certificates/events/{event_id}/designer?kind={kind}', 'signs': bool(kept.get('signs')),
                    'thumb': f"/certificates/events/{event_id}/designer/{kind}.webp?v={kept['sha256'][:12]}",
                    'changed': bool(db) and (find(db, kept.get('design') or '') or kept).get('rev') != kept.get('rev')})
    return out


KIND_NAMES = {'participation': 'Participation', 'completion': 'Completion', 'extension': 'Service', 'winner': 'Winner',
              'runner_up': 'Runner-up', 'position': 'Other places', 'merit': 'Merit', 'special_mention': 'Special mention',
              'volunteer': 'Volunteer', 'coordinator': 'Coordinator', 'organiser': 'Organiser', 'judge': 'Judge',
              'speaker': 'Speaker'}


def kind_title(kind: str) -> str:
    """'Winner', 'Volunteer', …: a kind of certificate in one word."""
    return KIND_NAMES.get(kind, kind.replace('_', ' ').capitalize())


def kinds_of(event: dict) -> List[dict]:
    """Every kind of certificate the event can give and what it is printed on now."""
    import services_certificate_design as old
    from services_certificates import ATTENDED_TYPES, TYPES, attendance_type
    base, slots_, out = attendance_type(event), _slots(event), []
    for kind in TYPES:
        if kind in ATTENDED_TYPES and kind != base:
            continue
        found = slot(event, kind)
        uses = found['name'] if found else 'Uploaded picture' if old.covers(event, kind) else 'Built-in design'
        out.append({'key': kind, 'title': kind_title(kind), 'uses': uses, 'own': bool((slots_.get(kind) or {}).get('key'))})
    return out


def for_event(event: dict, kind: str) -> Optional[dict]:
    """The document this kind of certificate is printed on, or None."""
    found = slot(event, kind)
    return frozen(found['key'], found['sha256'])['doc'] if found else None


def fonts_for_event(event: dict, kind: str) -> List[dict]:
    """The uploaded fonts of that document, for drawing it in the browser."""
    found = slot(event, kind)
    return assets.for_browser(frozen(found['key'], found['sha256'])['fonts']) if found else []


def snapshot(event: dict, kind: str) -> Optional[dict]:
    """What a certificate keeps of the design it is issued with."""
    found = slot(event, kind)
    return {'studio': 1, **{k: found.get(k) for k in ('key', 'sha256', 'design', 'name')}} if found else None


def made_before(event: dict, certs: List[dict], kinds: Optional[List[str]] = None) -> int:
    """How many of these certificates (of these kinds) were made before their
    kind got the design it has now: a certificate keeps the one it was made on."""
    now = {kind: found['sha256'] for kind in {c['cert_type'] for c in certs} if (found := slot(event, kind))}
    return sum(1 for c in certs if c['status'] == 'valid' and c['cert_type'] in now
               and (not kinds or ALL in kinds or c['cert_type'] in kinds)
               and (c['data'].get('design') or {}).get('sha256') != now[c['cert_type']])


def render(*, number: str, name: str, data: dict, verify_url: str, issued=None) -> bytes:
    """The certificate's PDF on the frozen design it was issued with."""
    from certstudio import pdf
    kept = frozen(data['design']['key'], data['design']['sha256'])
    pictures = {}
    for asset_id, key in kept['pictures'].items():
        pictures[asset_id] = assets.stored(key)
    logos = {mark: (assets.stored(key), ratio) for mark, (key, ratio) in kept['logos'].items()}
    shown = values(data, name, number, issued)
    return pdf.render(kept['doc'], shown, people=signers(data.get('signatories') or []), verify_url=verify_url,
                      own_fonts=kept['fonts'], pictures=pictures, logos=logos, title=f"{shown['title'] or 'Certificate'}: {name}",
                      author=shown['university'], subject=f'Certificate {number}')


# ── Drawing a design in a page (static/js/certstudio/draw.js) ───────────────

def _marked(name: str) -> str:
    """A file of the studio with the mark that changes when the file does."""
    from services_website import mark
    found = mark(f'certstudio/{name}')
    return f'{STATIC}{name}' + (f'?v={found}' if found else '')


def files() -> dict:
    """Where the fonts, shapes, artwork and templates are."""
    from certstudio import library
    folder = os.path.join(library.FOLDER, 'art')
    art = sorted(n for n in (os.listdir(folder) if os.path.isdir(folder) else []) if n.endswith('.json'))
    return {'fonts': _marked('fonts.json'), 'names': _marked('font-names.webp'), 'shapes': _marked('shapes.json'), 'art': [_marked(f'art/{n}') for n in art],
            'pictures': _marked('pictures.json'), 'picture': f'{STATIC}pictures/', 'templates': _marked('templates/index.json'), 'template': f'{STATIC}templates/', 'thumbs': f'{STATIC}thumbs/'}


def logo_links() -> dict:
    from certstudio import logos
    return {name: {'url': f'/certificates/studio/logo/{name}.png?v={hashlib.sha256(png).hexdigest()[:12]}', 'ar': ratio}
            for name, (png, ratio) in logos.pictures().items()}


def _mark(key: str) -> str:
    """Another one for another picture at the same address."""
    return hashlib.sha256(key.encode()).hexdigest()[:8]


def signs(event: dict) -> List[dict]:
    """The event's signatories; only its own staff can load the signatures."""
    kept = sorted(event.get('cert_signatories') or [], key=lambda s: s.get('order', 0))
    return [{'id': sig['id'], 'name': drawn['name'], 'title': drawn['title'], 'ar': drawn['ar'],
             'image': f"/certificates/events/{event['id']}/signatories/{sig['id']}/image?v={_mark(sig['image_key'])}"
             if drawn['image'] else None}
            for sig, drawn in zip(kept, signers(kept))]


def drawing(event: dict) -> dict:
    """What a page needs to draw this event's certificates with CertDraw."""
    from certstudio import layout
    from services_certificates import verify_url
    own = {f['key']: f for kind in _slots(event) for f in fonts_for_event(event, kind)}
    return {'signs': signs(event), 'qr': layout.qr_rows(verify_url(document.samples()['number'])), 'logos': logo_links(),
            'files': files(), 'ownFonts': list(own.values()), 'assets': '/certificates/studio/assets/'}


# ── Opening an event in the studio ──────────────────────────────────────────

def opened_for(db, user, event: dict, kind: str) -> Optional[dict]:
    """The design to open for this event and kind: the one in use, else the
    picture uploaded or made in the old designer as the first state of a new
    design; None to start with a template."""
    slots_ = _slots(event)
    kept = slots_.get(kind) or {}
    if not kept.get('key') and UPLOADED not in kept:
        kept = slots_.get(ALL) or kept
    if kept.get('key'):
        try:
            return load(db, user, kept.get('design') or '', event)
        except StudioError:                       # deleted, or somebody else's (an event made from a template)
            doc = cleaned(db, frozen(kept['key'], kept['sha256'])['doc'])
            return {'id': None, 'name': kept.get('name') or 'Design', 'rev': 0, 'doc': doc, 'mine': True, 'shared': False,
                    'can_edit': True}
    doc = from_upload(db, user, event)
    return {'id': None, 'name': _title(event.get('title'), 'Certificate'), 'rev': 0, 'doc': doc, 'mine': True,
            'shared': False, 'can_edit': True} if doc else None


def from_upload(db, user, event: dict) -> Optional[dict]:
    """The event's uploaded picture with its boxes (UPG-206) as a design: the
    picture locked at the back, each box a text, the QR code where it was."""
    import certificate_pdf
    import services_certificate_design as old
    design = old.get(event)
    if design is None:
        return None
    for font in design['fonts']:
        if not assets.find(db, font['id']):
            assets.keep_font(db, email_of(user), font)
    mark = f"old-{design['sha256'][:32]}"
    if not assets.find(db, mark):
        w, h = design.get('width') or 3508, design.get('height') or 2480
        assets.keep_stored(db, email_of(user), design['image_key'], design['sha256'],
                           {'mime': 'image/jpeg', 'w': w, 'h': h}, _title(design.get('filename'), 'Uploaded design'), mark)
    page = 'portrait' if design.get('orientation') == 'portrait' else 'landscape'
    width, height = document.PAGES[page]
    items = [{'id': 'page', 't': 'image', 'nm': 'Uploaded design', 'src': f'asset:{mark}', 'x': 0, 'y': 0, 'w': width,
              'h': height, 'lock': 1}]
    for key in old.FIELDS:
        box = design['fields'][key]
        if not box['on']:
            continue
        high = min(box['size'] * 2.6, 150)
        items.append({'id': key, 't': 'text', 'text': '{{%s}}' % key, 'x': width * box['x'] / 100, 'w': width * box['w'] / 100,
                      'y': height * box['y'] / 100 - high / 2, 'h': high, 'size': box['size'], 'font': box['font'],
                      'fill': box['color'], 'al': box['align'][0], 'va': 'm', 'lh': 1.15, 'b': 1 if box['bold'] else 0, 'one': 1})
    qr = design['qr']
    if qr.get('corner') == old.PLACE:
        side, left, bottom = certificate_pdf.placed_qr(qr, width, height)
    else:
        left, bottom, side = certificate_pdf.qr_place(qr, width, height)
    top = height - bottom - side
    if qr.get('corner') != old.PLACE:
        items.append({'id': 'qr-paper', 't': 'shape', 'shape': 'rect', 'fill': '#ffffff', 'x': left - 8, 'y': top - 3,
                      'w': side + 16, 'h': side + 15})
        if not design['fields']['number']['on']:
            items.append({'id': 'qr-number', 't': 'text', 'text': 'No. {{number}}', 'x': left - 8, 'y': top + side, 'w': side + 16,
                          'h': 11, 'size': 7, 'font': 'noto', 'fill': '#333a4d', 'al': 'c', 'va': 'm', 'one': 1})
    items.append({'id': 'qr', 't': 'qr', 'x': left, 'y': top, 'w': side, 'h': side, 'fg': '#000000', 'bg': '#ffffff', 'pad': 1})
    return cleaned(db, dict(document.blank(page), bg='#ffffff', items=items))
