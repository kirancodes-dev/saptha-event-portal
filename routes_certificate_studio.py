"""
routes_certificate_studio.py — the certificate designer's addresses (UPG-801, UPG-804).

The pages: /certificates/studio (designs and templates), /certificates/studio/d/<design>
(the editor) and /certificates/events/<event>/designer (the editor for an event).
The rest answers the editor in JSON; certstudio/README.md lists it all. Every
address is for people who organise events (services_certificate_studio.may_design);
what touches an event, also who signs its certificates (UPG-814), needs edit_event on it.
"""
import json
from functools import wraps

from flask import Blueprint, Response, abort, jsonify, render_template, request, session

import services_certificate_assets as assets
import services_certificate_import as importing
import services_certificate_studio as studio
from certstudio import document, layout, logos
from models import db
from utils import login_required

certificate_studio_bp = Blueprint('certificate_studio', __name__, url_prefix='/certificates')

MAX_BODY = 3 * 1024 * 1024            # a design as JSON; services_certificate_studio checks it closer
PREVIEW_PEOPLE = 60
SIGNED_OUT = "You are signed out. Sign in again in another tab, then come back to this one and save."


def _organiser(f):
    """A page for people who organise events."""
    @wraps(f)
    @login_required
    def page(*args, **kwargs):
        if not studio.may_design(db, session):
            abort(403)
        return f(*args, **kwargs)
    return page


def _up_to(size: int):
    """How large what is sent to this address may be."""
    def marked(f):
        f.most = size
        return f
    return marked


def _api(f):
    """An answer for the editor: JSON always, with what to do when it is refused."""
    @wraps(f)
    def answer(*args, **kwargs):
        from services_signatories import SignatoryError
        from utils_storage import StorageError
        if 'user_id' not in session:
            return jsonify(ok=False, signed_out=True, error=SIGNED_OUT), 401
        if not studio.may_design(db, session):
            return jsonify(ok=False, error="Certificate designs are for people who organise events."), 403
        most = getattr(f, 'most', None)
        if (request.content_length or 0) > (most or (assets.MAX_BYTES + 1024 * 1024 if request.files else MAX_BODY)):
            return jsonify(ok=False, error="That file is too large. It must be 25 MB or smaller." if most else
                           "That is too large. Use fewer or smaller drawings and pictures."), 413
        try:
            made = f(*args, **kwargs)
        except studio.Conflict as exc:
            return jsonify(ok=False, conflict=True, error=str(exc), by=exc.row.get('name'), at=exc.row.get('at'),
                           rev=exc.row.get('rev')), 409
        except studio.Refused as exc:
            return jsonify(ok=False, error=str(exc), problems=exc.problems), exc.status
        except studio.StudioError as exc:
            return jsonify(ok=False, error=str(exc)), exc.status
        except (document.DesignError, assets.AssetError, SignatoryError) as exc:
            return jsonify(ok=False, error=str(exc)), 400
        except StorageError:
            return jsonify(ok=False, error="The file store didn't answer. Try again in a minute."), 503
        if isinstance(made, dict):
            made = jsonify(ok=True, **made)
            made.headers['Cache-Control'] = 'private, no-store'
        return made
    return answer


def _file(data: bytes, mime: str, days: int = 30) -> Response:
    """A picture whose address changes when it does."""
    return Response(data, mimetype=mime, headers={'Cache-Control': f'private, max-age={days * 86400}',
                                                  'X-Content-Type-Options': 'nosniff'})


def _event(event_id, *permissions, required: bool = False):
    """The event, when this person may edit it (or has one of `permissions`)."""
    from services_permission import can
    event_id = str(event_id or '')
    if not event_id and not required:
        return None
    doc = db.collection('events').document(event_id).get() if event_id else None
    if doc is None or not doc.exists:
        raise studio.StudioError("This event isn't there any more.", 404)
    event = dict(doc.to_dict() or {}, id=event_id)
    if not any(can(session, p, event, db=db) for p in permissions or ('edit_event',)):
        raise studio.StudioError("You can't change this event's certificates.", 403)
    return event


def _event_page(event_id, *permissions):
    try:
        return _event(event_id, *permissions, required=True)
    except studio.StudioError as exc:
        abort(exc.status)


def _body() -> dict:
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise studio.StudioError("The design couldn't be read. Open the page again and try once more.")
    return body


def _kind(value) -> str:
    from services_certificates import TYPES
    return value if value in TYPES else studio.ALL


# ── Pages ───────────────────────────────────────────────────────────────────

def _urls(event=None) -> dict:
    root = '/certificates/studio'
    return {'designs': f'{root}/designs', 'check': f'{root}/check', 'use': f'{root}/use', 'unuse': f'{root}/unuse',
            'proof': f'{root}/proof.pdf', 'assets': f'{root}/assets', 'fonts': f'{root}/fonts', 'open': f'{root}/d/',
            'new': f'{root}/d/new', 'studio': root + (f"?event={event['id']}" if event else ''),
            'import': f'{root}/import', 'file': f'{root}/file',
            'signs': f"{root}/signs/{event['id']}" if event else '',
            'back': f"/certificates/events/{event['id']}" if event else root}


def _kinds(event) -> list:
    """What a design can be used for at this event, all together first."""
    everything = next((s['name'] for s in studio.slots(event) if s['kind'] == studio.ALL), 'Built-in design')
    return [{'key': studio.ALL, 'title': 'Every certificate', 'uses': everything, 'own': False}] + studio.kinds_of(event)


def _people(event, kind: str) -> list:
    """Real people to look at the design with: those who get this kind first."""
    import services_certificates as certs
    owed = certs.recipients(db, event['id'], event)
    owed.sort(key=lambda r: r['cert_type'] != kind)
    if not owed:
        base = certs.attendance_type(event)
        owed = [dict(p, cert_type=base) for p in certs.registered_people(db, event['id'])]
    longest = max(owed, key=lambda r: len(r.get('name') or ''), default=None)
    chosen = owed[:PREVIEW_PEOPLE]
    if longest and longest not in chosen:
        chosen.append(longest)
    out = []
    for r in chosen:
        given = studio.person_values(event, r)
        out.append({'label': f"{given['name']} · {studio.kind_title(r['cert_type'])}", 'kind': r['cert_type'],
                    'longest': r is longest, 'values': given})
    return out


# What the organiser said about the event that tells which templates suit it: the sport, the art form, the cause …
_SAYS = ('sport', 'sport_other', 'discipline', 'disciplines', 'robo_event', 'design_kind', 'kind', 'style', 'game', 'run_kind', 'cause',
         'unit', 'activity', 'topic', 'club', 'fest_kind')


def _about(event):
    """What the pages say of the event; its type, details and category find the templates that suit it."""
    if not event:
        return event
    from certstudio.shelves import EVENTS
    from services_event_types import get_type
    said = event.get('details') if isinstance(event.get('details'), dict) else {}
    about = ' '.join(str(said[key]) for key in _SAYS if said.get(key) and said[key] != 'Other')
    return {'id': event['id'], 'title': event.get('title') or 'Event', 'type': event.get('event_type') or '', 'about': about,
            'category': event.get('category') or '', 'url': f"/certificates/events/{event['id']}",
            **EVENTS[get_type(event.get('event_type'))['key']]}


def _editor(design, event=None, kind: str = studio.ALL):
    from flask_wtf.csrf import generate_csrf
    from services_certificates import verify_url
    given = studio.example(event, kind)
    own = assets.font_keys(design['doc']) if design else []
    data = {
        'design': design, 'event': _about(event),
        'kind': kind, 'kinds': _kinds(event) if event else [], 'values': given,
        'people': _people(event, kind) if event else [], 'signs': studio.signs(event) if event else [],
        'qr': layout.qr_rows(verify_url(given['number'])),
        'fields': [[key, label, given.get(key) or example] for key, (label, example) in document.MERGE.items()],
        'logos': studio.logo_links(), 'files': studio.files(), 'ownFonts': assets.fonts(db, studio.email_of(session), own),
        'urls': _urls(event), 'limits': {'items': document.MAX_ITEMS, 'pictureBytes': assets.MAX_BYTES,
                                         'pictures': assets.MAX_PICTURES, 'versions': studio.KEEP_VERSIONS},
        'template': str(request.args.get('template') or '')[:60], 'me': session.get('name') or '',
        'page': 'portrait' if request.args.get('page') == 'portrait' else 'landscape', 'bring': 'bring' in request.args and not design,
        'can_share': studio.may_share(db, session), 'csrf': generate_csrf()}
    page = Response(render_template('certificates/studio.html', studio=data, event=event))
    page.headers['Cache-Control'] = 'private, no-store'
    return page


@certificate_studio_bp.route('/studio')
@_organiser
def home():
    event = _event_page(request.args['event']) if request.args.get('event') else None
    return render_template('certificates/studio_home.html', event=event, home={
        'designs': studio.listing(db, session, event), 'kinds': _kinds(event) if event else [],
        'event': _about(event),
        'files': studio.files(), 'urls': _urls(event), 'can_share': studio.may_share(db, session)})


@certificate_studio_bp.route('/studio/d/new')
@_organiser
def new_design():
    return _editor(None)


@certificate_studio_bp.route('/studio/d/<design_id>')
@_organiser
def edit_design(design_id):
    try:
        return _editor(studio.load(db, session, design_id))
    except studio.StudioError as exc:
        abort(exc.status)


@certificate_studio_bp.route('/events/<event_id>/designer')
@login_required
def event_designer(event_id):
    """The editor for an event: the design in use for this kind, a chosen one
    (?design=), a template (?template=), or a new page (?new=1)."""
    event = _event_page(event_id)
    kind, wanted = _kind(request.args.get('kind')), request.args.get('design')
    try:
        if wanted:
            opened = studio.load(db, session, wanted, event)
        elif request.args.get('template') or request.args.get('new'):
            opened = None
        else:
            opened = studio.opened_for(db, session, event, kind)
    except studio.StudioError as exc:
        abort(exc.status)
    return _editor(opened, event, kind)


@certificate_studio_bp.route('/events/<event_id>/designer/<kind>.webp')
@login_required
def slot_picture(event_id, kind):
    """The small picture of a design the event uses."""
    from utils_storage import StorageError
    event = _event_page(event_id, 'edit_event', 'issue_certificates')
    kept = studio.slot(event, kind)
    if not kept or not kept.get('thumb'):
        abort(404)
    try:
        return _file(assets.stored(kept['thumb']), 'image/webp')
    except StorageError:
        abort(404)


# ── Designs ─────────────────────────────────────────────────────────────────

@certificate_studio_bp.route('/studio/designs')
@_api
def designs():
    event = _event(request.args.get('event'))
    return {'designs': studio.listing(db, session, event)}


@certificate_studio_bp.route('/studio/designs', methods=['POST'])
@_api
def create():
    body = _body()
    event = _event(body.get('event'))
    made = studio.create(db, session, body.get('name'), body.get('doc'), event_id=event['id'] if event else '',
                         kind=_kind(body.get('kind')) if event else '')
    return {'id': made['id'], 'rev': made['rev'], 'name': made['name']}


@certificate_studio_bp.route('/studio/designs/<design_id>')
@_api
def design(design_id):
    return studio.load(db, session, design_id, _event(request.args.get('event')))


@certificate_studio_bp.route('/studio/designs/<design_id>', methods=['POST'])
@_api
def save(design_id):
    body = _body()
    name = body.get('name')
    return {'rev': studio.save(db, session, design_id, body.get('rev'), raw=body.get('doc'),
                               name=name if isinstance(name, str) else None, force=body.get('force') is True,
                               keep=body.get('keep') is True)}


@certificate_studio_bp.route('/studio/designs/<design_id>/copy', methods=['POST'])
@_api
def copy(design_id):
    body = request.get_json(silent=True) or {}
    event = _event(body.get('event'))
    made = studio.copy(db, session, design_id, body.get('name') or '', event)
    return {'id': made['id'], 'rev': made['rev'], 'name': made['name']}


@certificate_studio_bp.route('/studio/designs/<design_id>/delete', methods=['POST'])
@_api
def delete(design_id):
    studio.delete(db, session, design_id)
    return {}


@certificate_studio_bp.route('/studio/designs/<design_id>/share', methods=['POST'])
@_api
def share(design_id):
    on = _body().get('on') is True
    studio.share(db, session, design_id, on)
    return {'shared': on}


@certificate_studio_bp.route('/studio/designs/<design_id>/versions')
@_api
def versions(design_id):
    return {'versions': studio.versions(db, session, design_id)}


@certificate_studio_bp.route('/studio/designs/<design_id>/versions/<int:number>')
@_api
def version(design_id, number):
    return {'doc': studio.version(db, session, design_id, number)}


@certificate_studio_bp.route('/studio/designs/<design_id>/versions/<int:number>/restore', methods=['POST'])
@_api
def restore(design_id, number):
    return studio.restore(db, session, design_id, number)


@certificate_studio_bp.route('/studio/designs/<design_id>/thumb.webp')
@_api
def thumbnail(design_id):
    return _file(studio.thumbnail(db, session, design_id), 'image/webp')


# ── Checking, using and printing ────────────────────────────────────────────

@certificate_studio_bp.route('/studio/check', methods=['POST'])
@_api
def check():
    body = _body()
    event = _event(body.get('event'))
    return {'problems': studio.check(db, studio.cleaned(db, body.get('doc')), event, _kind(body.get('kind')))}


@certificate_studio_bp.route('/studio/use', methods=['POST'])
@_api
def use():
    import services_certificates as certs
    body = _body()
    event = _event(body.get('event'), required=True)
    kinds = body.get('kinds') if isinstance(body.get('kinds'), list) else []
    problems = studio.use(db, session, event, str(body.get('design') or ''), [k for k in kinds if isinstance(k, str)],
                          body.get('rev'))
    return {'problems': problems, 'kinds': _kinds(event),
            'made': studio.made_before(event, certs.for_event(event['id']), kinds)}


@certificate_studio_bp.route('/studio/unuse', methods=['POST'])
@_api
def unuse():
    body = _body()
    event = _event(body.get('event'), required=True)
    studio.unuse(db, session, event, str(body.get('kind') or ''))
    return {'kinds': _kinds(event)}


@certificate_studio_bp.route('/studio/proof.pdf', methods=['POST'])
@_api
def proof():
    body = _body()
    event = _event(body.get('event'))
    given = body.get('values') if isinstance(body.get('values'), dict) else None
    made = studio.proof(db, studio.cleaned(db, body.get('doc')), event, _kind(body.get('kind')), given,
                        letter=body.get('paper') == 'letter', margin=bool(body.get('margin')))
    return Response(made, mimetype='application/pdf',
                    headers={'Cache-Control': 'private, no-store',
                             'Content-Disposition': 'attachment; filename="certificate-proof.pdf"'})


# ── Who signs (UPG-814) ─────────────────────────────────────────────────────

@certificate_studio_bp.route('/studio/signature', methods=['POST'])
@_api
def clean_signature():
    """A photo of a signature without its paper, as large as it came: the window for
    signatures (static/js/certstudio/signature.js) lays its pen and eraser over it."""
    import services_signatories as sigs
    upload = request.files.get('file')
    try:
        strength = int(request.form.get('strength') or 50)
    except ValueError:
        strength = 50
    made = sigs.clean_signature(upload.read() if upload else b'', strength, trim=False)
    return Response(made, mimetype='image/png', headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


def _signed_by(event_id) -> dict:
    return {'signs': studio.signs(_event(event_id, required=True))}


@certificate_studio_bp.route('/studio/signs/<event_id>', methods=['POST'])
@_api
def add_signer(event_id):
    import services_signatories as sigs
    _event(event_id, required=True)
    upload = request.files.get('signature')
    sigs.add(db, event_id, name=request.form.get('name', ''), title=request.form.get('title', ''),
             image=upload.read() if upload else b'', actor=studio.email_of(session))
    return _signed_by(event_id)


@certificate_studio_bp.route('/studio/signs/<event_id>/order', methods=['POST'])
@_api
def order_signers(event_id):
    import services_signatories as sigs
    _event(event_id, required=True)
    ids = _body().get('ids')
    sigs.reorder(db, event_id, [str(i) for i in ids] if isinstance(ids, list) else [], actor=studio.email_of(session))
    return _signed_by(event_id)


@certificate_studio_bp.route('/studio/signs/<event_id>/<sig_id>', methods=['POST'])
@_api
def change_signer(event_id, sig_id):
    import services_signatories as sigs
    _event(event_id, required=True)
    upload = request.files.get('signature')
    sigs.change(db, event_id, sig_id, name=request.form.get('name', ''), title=request.form.get('title', ''),
                image=upload.read() if upload else b'', actor=studio.email_of(session))
    return _signed_by(event_id)


@certificate_studio_bp.route('/studio/signs/<event_id>/<sig_id>/delete', methods=['POST'])
@_api
def remove_signer(event_id, sig_id):
    import services_signatories as sigs
    _event(event_id, required=True)
    sigs.remove(db, event_id, sig_id, actor=studio.email_of(session))
    return _signed_by(event_id)


# ── A design from a file, and as a file (UPG-815) ───────────────────────────

@certificate_studio_bp.route('/studio/import', methods=['POST'])
@_api
@_up_to(importing.MAX_OWN + 1024 * 1024)
def open_file():
    """What is in a file (`step` look), or its design (`step` take). The browser sends the file both
    times, so that nothing is kept of a file nobody opened."""
    upload, form = request.files.get('file'), request.form
    data, name = (upload.read() if upload else b''), (getattr(upload, 'filename', '') or '')
    page = min(max(int(form.get('page')), 1), 9999) if str(form.get('page') or '').isdecimal() else 1
    if form.get('step') != 'take':
        return importing.look(db, session, data, name, page, form.get('code') == 'keep')
    try:
        words = json.loads(form.get('words') or 'null')
    except ValueError:
        words = None
    return importing.take(db, session, data, name, page, words, form.get('code') == 'keep')


@certificate_studio_bp.route('/studio/file', methods=['POST'])
@_api
def design_file():
    """The open design as a file of its own, to keep or to open in another portal."""
    body = _body()
    made = importing.keep(db, str(body.get('name') or ''), studio.cleaned(db, body.get('doc')))
    return Response(made, mimetype='application/json', headers={'Cache-Control': 'private, no-store',
                                                                'Content-Disposition': 'attachment; filename="certificate-design.json"'})


# ── Pictures, fonts and the logo ────────────────────────────────────────────

@certificate_studio_bp.route('/studio/assets')
@_api
def pictures():
    return {'assets': assets.pictures(db, studio.email_of(session))}


@certificate_studio_bp.route('/studio/assets', methods=['POST'])
@_api
def add_picture():
    upload = request.files.get('file')
    made = assets.add_picture(db, studio.email_of(session), upload.read() if upload else b'',
                              getattr(upload, 'filename', '') or '', use=request.form.get('use') or '')
    return {'asset': dict(assets.shown(made), mine=True)}


@certificate_studio_bp.route('/studio/assets/<asset_id>', methods=['POST'])
@_api
def change_picture(asset_id):
    """{use?, name?}: its folder and its name, for the person who added it."""
    found, body = assets.find(db, asset_id), _body()
    if not found or found.get('gone') or found.get('kind') != 'picture' or found.get('owner') != studio.email_of(session):
        raise studio.StudioError("You can change only what you added yourself.", 404)
    return {'asset': dict(assets.shown(assets.change(db, found, body.get('use'), body.get('name'))), mine=True)}


@certificate_studio_bp.route('/studio/assets/<asset_id>')
@_api
def picture(asset_id):
    found = assets.find(db, asset_id)
    if not found or found.get('kind') != 'picture':
        raise studio.StudioError("This picture isn't there any more.", 404)
    return _file(assets.stored(found['key']), found.get('mime') or 'image/jpeg')


def _remove(asset_id: str, kind: str) -> dict:
    found = assets.find(db, asset_id)
    if not found or found.get('kind') != kind or (found.get('owner') != studio.email_of(session)
                                                  and not studio.may_share(db, session)):
        raise studio.StudioError("You can remove only what you uploaded yourself.", 404)
    assets.remove(db, found)
    return {}


@certificate_studio_bp.route('/studio/assets/<asset_id>/delete', methods=['POST'])
@_api
def remove_picture(asset_id):
    return _remove(asset_id, 'picture')


@certificate_studio_bp.route('/studio/fonts', methods=['POST'])
@_api
def add_font():
    upload = request.files.get('file')
    made = assets.add_font(db, studio.email_of(session), upload.read() if upload else b'',
                           getattr(upload, 'filename', '') or '')
    return {'font': assets.for_browser(assets.fonts_of(db, [made['id']]))[0]}


@certificate_studio_bp.route('/studio/fonts/<font_id>.ttf')
@_api
def font_file(font_id):
    found = assets.fonts_of(db, [font_id]).get(font_id)
    if not found:
        raise studio.StudioError("This font isn't there any more.", 404)
    return _file(assets.stored(found['key']), 'font/ttf')


@certificate_studio_bp.route('/studio/fonts/<font_id>/delete', methods=['POST'])
@_api
def remove_font(font_id):
    return _remove(font_id, 'font')


@certificate_studio_bp.route('/studio/logo/<name>.png')
@_api
def logo(name):
    made = logos.pictures().get(name)
    if not made:
        raise studio.StudioError("There is no such logo.", 404)
    return _file(made[0], 'image/png')
