"""
services_certificate_older.py — certificates made before the portal's present
store (services_certificates): the IDs, links and PDFs people already hold keep
working (UPG-806). Nothing new is issued here.

Two kinds are out there: the web's (the `verified_certificates` hashes and the
registration IDs printed on the first certificates, at /verify/<id>), and the
IDs API v1 gave out ("cert_…", with a hash over ID, event and email).
"""
import hashlib
import os
from typing import Any, Dict, Optional, Tuple


def pdf(*, number: str, name: str, event_title: str, cert_type: str = 'participation', rank: Any = 0,
        day: str = '', issued: str = '', college: str = '') -> bytes:
    """An older certificate, drawn again in the portal's own design with its own ID."""
    import certificate_pdf
    import services_certificates as certs
    from services_certificate_design import nice_date
    place = int(rank) if str(rank or '').isdigit() else 0
    if cert_type in ('winner', 'runner_up', 'position'):
        kind = {0: cert_type, 1: 'winner', 2: 'runner_up'}.get(place, 'position')
    else:
        kind = {'participant': 'participation'}.get(cert_type, cert_type)
    words = certs.wording({'title': event_title, 'date': nice_date(day)},
                          {'cert_type': kind if kind in certs.TYPES else 'participation', 'position': place or None})
    if college and college != certificate_pdf.branding()['name']:
        words['institution'] = college
    return certificate_pdf.render(number=number, name=name, data=words, cert_type=kind, signatories=[],
                                  verify_url=certs.verify_url(number), issued_on=nice_date(issued or day))


def api_hash(cert_id: str, event_id: str, email: str) -> str:
    """API v1's verification hash: the first 24 hex characters of a SHA-256
    of the certificate ID, event, email and the secret joined together. It
    is not an HMAC. The web's certificates (services_certificates) carry a
    random number instead, checked at /verify/<number> (UPG-126)."""
    secret = os.environ.get('CERT_SECRET_KEY') or os.environ.get('SECRET_KEY') or 'saptha-cert-cryptographic-salt-2026'
    return hashlib.sha256(f"{cert_id}:{event_id}:{email.strip().lower()}:{secret}".encode()).hexdigest()[:24]


def api_check(db, cert_id: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Is this ID from the older API a certificate, unchanged and not taken back?"""
    doc = db.collection('certificates').document(cert_id).get()
    if not doc.exists:
        return False, 'Certificate not found in database', None
    data = dict(doc.to_dict() or {}, id=doc.id)
    if data.get('status') == 'revoked':
        return False, 'Certificate has been officially revoked by the issuing authority', data
    known = data.get('verification_hash')
    if known and known != api_hash(cert_id, data.get('event_id') or '', data.get('recipient_email') or ''):
        return False, 'Cryptographic integrity verification failed (tampered record)', data
    return True, 'Certificate is authentic and verified', data
