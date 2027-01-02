# routes_verification.py — Cryptographic Certificate & Registration Verification Blueprint
#
# /verify/<number> is the public page of a certificate number (UPG-126): valid,
# revoked or replaced, with the name, event, date, type and college, never
# personal data; /verify/<number>/v<n> shows one version. Older IDs (the
# verified_certificates hashes and registration IDs printed on earlier
# certificates) keep their own pages at the same address. Every lookup is
# rate-limited per address (VERIFY_RATE_LIMIT, default 30 a minute).
import logging
import os

from flask import Blueprint, redirect, render_template

from extensions import limiter

verification_bp = Blueprint('verification', __name__)
logger = logging.getLogger(__name__)


def verify_limit() -> str:
    return os.environ.get('VERIFY_RATE_LIMIT') or '30 per minute'


verify_rate = limiter.shared_limit(verify_limit, scope='certificate-verify')


def _number_page(number, version=None):
    import services_certificate_badge as badge
    import services_certificates as certs
    view = certs.public_view(number, version)
    if view:
        _count_check(view['number'])
    return render_template('certificates/verify.html', view=view, number=str(number).strip().upper(),
                           has_badge=bool(view and view['state'] == 'valid' and badge.ready() and badge.current(number))), (200 if view else 404)


def _count_check(number):
    """Somebody checks a certificate; its own person and the event's staff aren't counted (UPG-821)."""
    from flask import request, session
    import services_certificate_views as views
    import services_certificates as certs
    from routes_certificates import _may_download
    if views.by_a_person(request) and not (session.get('user_id') and _may_download(certs.by_number(number))):
        views.count('checked', number)


@verification_bp.route('/verify/<number>/file', methods=['POST'])
@verify_rate
def verify_file(number):
    """Is the PDF someone holds the current version of this number? (UPG-127)"""
    from flask import request
    import services_certificate_changes as changes
    import services_certificates as certs
    upload = request.files.get('file')
    data = upload.read(5 * 1024 * 1024 + 1) if upload else b''
    result = changes.check_file(number, data) if data and len(data) <= 5 * 1024 * 1024 else {'state': 'unknown'}
    view = certs.public_view(number, result.get('version')) if result.get('version') else certs.public_view(number)
    return render_template('certificates/verify.html', view=view, number=str(number).strip().upper(),
                           file_check=result), (200 if view else 404)


@verification_bp.route('/verify/<number>/v<int:version>')
@verify_rate
def verify_version(number, version):
    """One version of a certificate: a replaced one says so (UPG-126)."""
    return _number_page(number, version)

def _db():
    try:
        import app as app_module
        if hasattr(app_module, 'db') and app_module.db is not None:
            return app_module.db
    except Exception:
        pass
    try:
        from models import db
        return db
    except Exception:
        return None


def _registration(db_conn, reg_id):
    """(registration, its event) for the older addresses that carry a registration's
    id: the page, the preview and the PDF show the same. The registration is None
    when there is none with this id, and has no place or score before the event's
    results are out (UPG-851)."""
    doc = db_conn.collection('registrations').document(reg_id).get()
    if not doc.exists:
        return None, {}
    reg = doc.to_dict() or {}
    found = db_conn.collection('events').document(str(reg.get('event_id') or '')).get() if reg.get('event_id') else None
    event = (found.to_dict() or {}) if found is not None and found.exists else {}
    if not event.get('results_published'):
        reg = dict(reg, final_rank=None, final_score=None)
    return reg, event


def _took_part(reg) -> bool:
    """Only somebody who came has a certificate to check, see or download."""
    from services_registration_state import taking_part
    return reg.get('attendance') == 'Present' and taking_part(reg)


def _taken_back(reg, reg_id) -> str:
    """The number of this person's certificate for the event when each one they
    were given was taken back, else ''. Its own page says so (UPG-851)."""
    import services_certificates as certs
    key = certs.person_key(reg.get('lead_email'), reg.get('lead_usn'), reg.get('lead_name'), reg_id)
    theirs = [c for c in certs.for_event(str(reg.get('event_id') or '')) if c['person_key'] == key]
    return theirs[0]['number'] if theirs and all(c['status'] == 'revoked' for c in theirs) else ''


@verification_bp.route('/verify/<cert_hash>')
@verify_rate
def verify_certificate(cert_hash):
    import services_certificates as certs
    if certs.looks_like_number(cert_hash):
        return _number_page(cert_hash)
    db_conn = _db()
    if not db_conn:
        return render_template('public/verify_certificate.html',
                               success=False,
                               error="The portal can't check certificates just now. Please try again in a few minutes."), 500

    try:
        # 1. Try to find in verified_certificates (cryptographic hash)
        doc = db_conn.collection('verified_certificates').document(cert_hash).get()
        if doc.exists:
            cert_data = doc.to_dict()
            return render_template('public/verify_certificate.html',
                                   success=True,
                                   cert=cert_data)

        # 2. Otherwise try to find in registrations (legacy verification by ID)
        data, event = _registration(db_conn, cert_hash)
        if data is not None:
            if not _took_part(data):
                return render_template('public/verify_fail.html',
                                       reg_id=cert_hash, reason='Absent'), 400
            if number := _taken_back(data, cert_hash):
                return redirect(f'/verify/{number}')

            student_usn = None
            lead_email = data.get('lead_email')
            if lead_email:
                user_doc = db_conn.collection('users').document(lead_email).get()
                if user_doc.exists:
                    student_usn = (user_doc.to_dict() or {}).get('usn')

            return render_template(
                'public/verify_success.html',
                data=data, event=event, student_usn=student_usn)

        # 3. Not found in either (Invalid Hash/ID -> return 404 for REST compliance and testing)
        return render_template('public/verify_certificate.html',
                               success=False, unknown=True,
                               error="No certificate has this number. Check it against the printed one, or scan the certificate's QR code."), 404
    except Exception as exc:
        logger.error("Verification error: %s", exc)
        return render_template('public/verify_certificate.html',
                               success=False,
                               error="Something went wrong while checking. Please try again in a few minutes."), 500


@verification_bp.route('/verify/<cert_hash>/preview')
@verify_rate
def verify_certificate_preview(cert_hash):
    db_conn = _db()
    if not db_conn:
        return "Database connection unavailable", 500

    try:
        # Try finding in verified_certificates (cryptographic hash)
        doc = db_conn.collection('verified_certificates').document(cert_hash).get()
        if doc.exists:
            cert_data = doc.to_dict()
            student_name = cert_data.get('student_name', 'Participant')
            event_title = cert_data.get('event_title', 'Event')
            cert_type = cert_data.get('cert_type', 'participation')
            rank = cert_data.get('rank', 0)
            score = cert_data.get('score', 0)
            source = {}
            if cert_data.get('event_id'):
                source_doc = db_conn.collection('events').document(cert_data['event_id']).get()
                source = source_doc.to_dict() or {} if source_doc.exists else {}
            event = dict(source, title=event_title, date=cert_data.get('issued_at', '')[:10])
            return render_template('public/certificate_preview_embed.html',
                                   student_name=student_name,
                                   event=event,
                                   cert_type=cert_type,
                                   rank=rank,
                                   score=score)

        # Otherwise find in registrations (legacy verification by ID)
        data, event = _registration(db_conn, cert_hash)
        if data is not None and _took_part(data) and not _taken_back(data, cert_hash):
            student_name = data.get('lead_name', 'Participant')
            cert_type = 'winner' if data.get('final_rank') else 'participation'
            rank = data.get('final_rank') or 0
            score = data.get('final_score') or 0
            event = event or {'title': 'Event'}

            return render_template('public/certificate_preview_embed.html',
                                   student_name=student_name,
                                   event=event,
                                   cert_type=cert_type,
                                   rank=rank,
                                   score=score)

        return "Certificate not found", 404
    except Exception as exc:
        logger.error("Preview certificate error: %s", exc)
        return "Internal server error", 500


@verification_bp.route('/verify/<cert_hash>/download')
@verify_rate
def verify_certificate_download(cert_hash):
    db_conn = _db()
    if not db_conn:
        return "Database connection unavailable", 500

    try:
        # 1. Fetch info
        doc = db_conn.collection('verified_certificates').document(cert_hash).get()
        if doc.exists:            # this certificate again, with its own ID in the QR code and footer (UPG-06)
            kept = doc.to_dict()
            name, title = kept.get('student_name') or 'Participant', kept.get('event_title') or 'Event'
            kind, rank = kept.get('cert_type', 'participation'), kept.get('rank', 0)
            day, issued = '', str(kept.get('issued_at') or '')[:10]
            college = kept.get('college_name', '')
        else:
            data, event = _registration(db_conn, cert_hash)
            if data is None or not _took_part(data) or _taken_back(data, cert_hash):
                return "Certificate not found", 404
            name, title = data.get('lead_name') or 'Participant', event.get('title') or 'Event'
            kind, rank = 'winner' if data.get('final_rank') else 'participation', data.get('final_rank') or 0
            day, issued, college = event.get('date', ''), '', ''

        # 2. Draw it
        from flask import send_file
        import io
        import services_certificate_older as older

        pdf_bytes = older.pdf(number=cert_hash, name=name, event_title=title, cert_type=kind, rank=rank,
                              day=day, issued=issued, college=college)
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f"Certificate_{name.replace(' ', '_')}_{cert_hash}.pdf"
        )
    except Exception as exc:
        logger.error("Download certificate error: %s", exc)
        return "Internal server error generating PDF", 500

