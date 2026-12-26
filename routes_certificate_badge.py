"""
routes_certificate_badge.py — the digital badges of certificates (UPG-823).

/badges/<number> is the badge's page, for anybody who has the certificate's
number or link: the same people who can open /verify/<number>, with the same
facts. The other addresses are the ones that stand inside a badge, for the
programs that read and check it. Without BADGE_SIGNING_KEY all of them are 404,
but the public keys that were used stay where they were.
"""
from functools import wraps
from urllib.parse import urlsplit

from flask import Blueprint, Response, abort, jsonify, redirect, render_template, request

import services_certificate_badge as badge
from extensions import limiter
from routes_verification import verify_rate

certificate_badge_bp = Blueprint('certificate_badge', __name__, url_prefix='/badges')
program_rate = limiter.shared_limit('240 per minute', scope='badge-programs')


def _on(view):
    @wraps(view)
    def do(*args, **kwargs):
        if not badge.ready():
            abort(404)
        return view(*args, **kwargs)
    return do


def _open(answer: Response, seconds: int = 0) -> Response:
    """For programs anywhere, also ones that run in a web page of somebody else."""
    answer.headers['Access-Control-Allow-Origin'] = '*'
    answer.headers['Cache-Control'] = f'public, max-age={seconds}' if seconds else 'no-cache'
    return answer


def _text(jws: str, seconds: int = 0, status: int = 200) -> Response:
    return _open(Response(jws, status=status, mimetype='text/plain'), seconds)


def _wants_page() -> bool:
    """A browser asks for HTML first; a program for JSON, or for anything."""
    return request.accept_mimetypes.best_match(['application/json', 'application/ld+json', 'text/html']) == 'text/html'


# ── For people ──────────────────────────────────────────────────────────────

@certificate_badge_bp.route('/<number>')
@verify_rate
@_on
def page(number):
    import services_certificates as certs
    view = certs.public_view(number)
    if not view:
        abort(404)
    cert = badge.current(number)
    if not cert:                                     # taken back: its public page says so
        return redirect(f"/verify/{view['number']}")
    from routes_certificates import _is_theirs
    given_for = badge.achievement(cert)
    return render_template('certificates/badge.html', view=view, badge=given_for, own=_is_theirs(cert),
                           picture=urlsplit(given_for['image']['id']).path, address=f"{badge.base()}/{view['number']}")


def _download(number: str, make, mimetype: str, ending: str) -> Response:
    """The badge as a file; its owner's own copy has the hash of their address in it."""
    from routes_certificates import _is_theirs, _note
    import services_certificates as certs
    cert = badge.current(number)
    if not cert:
        abort(410 if certs.by_number(str(number).strip().upper()) else 404)
    answer = Response(make(cert, _is_theirs(cert)), mimetype=mimetype, headers={
        'Content-Disposition': f"attachment; filename=Badge-{cert['number']}.{ending}", 'Cache-Control': 'private, no-store'})
    _note('downloaded', cert)
    return answer


@certificate_badge_bp.route('/<number>.png')
@verify_rate
@_on
def picture_file(number):
    return _download(number, badge.file_of, 'image/png', 'png')


@certificate_badge_bp.route('/<number>.jwt')
@verify_rate
@_on
def record_file(number):
    return _download(number, badge.signed, 'text/plain', 'jwt')


# ── For programs: the addresses inside a badge ──────────────────────────────

@certificate_badge_bp.route('/<number>/v<int:version>')
@verify_rate
@_on
def record(number, version):
    """The signed record, without anything about its owner's address."""
    import services_certificates as certs
    cert = badge.current(number)
    if cert and cert['version'] == version:
        return _text(badge.signed(cert))
    if not certs.by_number(str(number).strip().upper(), version):
        abort(404)
    return _text('This badge is no longer valid.', status=410)


@certificate_badge_bp.route('/issuer')
@program_rate
@_on
def issuer():
    profile = badge.issuer()
    if _wants_page():
        answer = Response(render_template('certificates/badge_issuer.html', issuer=profile,
                                          key=f'{badge.base()}/keys/{badge.key_name()}'))
    else:
        answer = _open(jsonify(dict({'@context': [badge.VC, badge.OB]}, **profile)), 3600)
    answer.vary.add('Accept')
    return answer


@certificate_badge_bp.route('/keys/<name>')
@program_rate
def key(name):
    found = badge.public_key(name)
    if not found:
        abort(404)
    return _open(jsonify(found), 3600)


@certificate_badge_bp.route('/status/<name>')
@program_rate
@_on
def status(name):
    jws = badge.status_list(name)
    if jws is None:
        abort(404)
    return _text(jws, badge.STATUS_SECONDS)


@certificate_badge_bp.route('/achievements/<event_id>/<slug>')
@program_rate
@_on
def achievement(event_id, slug):
    found = badge.achievement_at(event_id, slug)
    if not found:
        abort(404)
    return _open(jsonify(found), 3600)


@certificate_badge_bp.route('/achievements/<event_id>/<slug>.png')
@program_rate
@_on
def achievement_picture(event_id, slug):
    png = badge.picture_at(event_id, slug)
    if png is None:
        abort(404)
    return _open(Response(png, mimetype='image/png'), 3600)
