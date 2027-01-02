"""
services_certificate_changes.py — correcting and revoking certificates (UPG-127).

Corrections: the certificate's own person asks for their name to be
corrected (one request open per certificate, `certificate_corrections/<id>`);
whoever may issue the event's certificates approves or rejects it. Approving
makes a new version with the same number and the new name: the old version
stops being current (status "superseded"), the new one is drawn, stored with
its SHA-256 and emailed. A rejected request changes nothing.

Revocation: a reason is required; the certificate stays current with status
"revoked", and the verification page shows it revoked with the date. Whoever
may revoke it can restore it (UPG-360).

A result corrected after the certificates are out: `out_of_date` names the ones
that no longer match and `match_results` puts them right (UPG-750).

`check_file` tells a verifier whether a PDF they hold is the current version
of its number, a replaced one, or not one of ours. Every issue (UPG-124),
correction and revocation is audit-logged.
"""
import datetime
import hashlib
import logging
import uuid
from typing import Optional

logger = logging.getLogger(__name__)

COLLECTION = 'certificate_corrections'


class ChangeError(ValueError):
    pass


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _audit(db, action: str, details: str) -> None:
    from utils import log_action
    log_action(db, action, details)


# ── Corrections ─────────────────────────────────────────────────────────────

def pending_for(db, number: str) -> Optional[dict]:
    for doc in db.collection(COLLECTION).where('number', '==', number).stream():
        row = doc.to_dict() or {}
        if row.get('status') == 'pending':
            return dict(row, id=doc.id)
    return None


def for_event(db, event_id: str, status: Optional[str] = 'pending') -> list:
    rows = [dict(d.to_dict() or {}, id=d.id) for d in db.collection(COLLECTION).where('event_id', '==', event_id).stream()]
    return sorted((r for r in rows if status is None or r.get('status') == status),
                  key=lambda r: r.get('created_at') or '')


def request_correction(db, number: str, requester: str, new_name: str, reason: str = '') -> dict:
    """The certificate's own person asks for a corrected name."""
    import services_certificates as certs
    cert = certs.by_number(number)
    requester = (requester or '').strip().lower()
    if not cert or (cert.get('email') or '').lower() != requester or not requester:
        raise ChangeError("Only the person a certificate was issued to can ask for a correction.")
    if cert['status'] != 'valid':
        raise ChangeError("This certificate was revoked and can't be corrected.")
    new_name = ' '.join(str(new_name or '').split())[:300]
    if not new_name or new_name == cert['name']:
        raise ChangeError("Give the name as it should appear on the certificate.")
    if pending_for(db, cert['number']):
        raise ChangeError("A correction for this certificate is already waiting for the organiser.")
    request_id = uuid.uuid4().hex
    row = {'number': cert['number'], 'cert_id': cert['id'], 'event_id': cert['event_id'], 'requested_by': requester,
           'old_name': cert['name'], 'new_name': new_name, 'reason': str(reason or '').strip()[:500],
           'status': 'pending', 'created_at': _now().isoformat()}
    db.collection(COLLECTION).document(request_id).set(row)
    _audit(db, "CERT_CORRECTION_REQUESTED", f"{requester}: {cert['number']} from '{cert['name']}' to '{new_name}'")
    return dict(row, id=request_id)


def _get_request(db, event_id: str, request_id: str) -> dict:
    doc = db.collection(COLLECTION).document(request_id).get()
    row = (doc.to_dict() or {}) if doc.exists else {}
    if not row or row.get('event_id') != event_id:
        raise ChangeError("No such correction request.")
    if row.get('status') != 'pending':
        raise ChangeError("That request was already decided.")
    return dict(row, id=request_id)


def reject(db, event_id: str, request_id: str, actor: str, note: str = '') -> None:
    row = _get_request(db, event_id, request_id)
    db.collection(COLLECTION).document(request_id).update({
        'status': 'rejected', 'decided_by': actor, 'decided_at': _now().isoformat(), 'note': str(note or '')[:500]})
    _audit(db, "CERT_CORRECTION_REJECTED", f"{actor}: {row['number']} stays '{row['old_name']}'")


def approve(db, event_id: str, request_id: str, actor: str) -> dict:
    """A new version of the certificate with the corrected name."""
    row = _get_request(db, event_id, request_id)
    cert = new_version(row['number'], actor, name=row['new_name'])
    db.collection(COLLECTION).document(request_id).update({
        'status': 'approved', 'decided_by': actor, 'decided_at': _now().isoformat(), 'version': cert['version']})
    _audit(db, "CERT_CORRECTED", f"{actor}: {cert['number']} version {cert['version']}, "
                                 f"'{row['old_name']}' to '{row['new_name']}' (event {event_id})")
    return cert


def new_version(number: str, actor: str, name: str) -> dict:
    """Replace the current version of `number` by a new one with this name:
    the same number, the next version, drawn, stored and emailed. Its file is
    there before it takes the old one's place, so a design or a storage that
    fails leaves the certificate as it was (UPG-809)."""
    import services_certificates as certs
    old = certs.by_number(number)
    if not old or old['status'] != 'valid':
        raise ChangeError("Only a valid, current certificate can be corrected.")
    draft = dict(old, version=old['version'] + 1, name=name[:300], issued_at=_now())
    # a key of its own: two people correcting at once must not write into one file
    key = certs.pdf_key(draft['event_id'], number, draft['version'])[:-len('.pdf')] + f'-{uuid.uuid4().hex[:8]}.pdf'
    try:
        file = certs.keep_pdf(draft, certs.render(_event(draft['event_id']), draft), key)
    except Exception:
        logger.exception("The corrected certificate %s couldn't be made", number)
        raise ChangeError("The corrected certificate couldn't be made just now, so the name on it is as it was. "
                          "Try again in a few minutes.") from None
    cert = certs.next_version(old, 'valid', actor, name=name, file=file)
    if cert is None:
        raise ChangeError("The certificate changed meanwhile; try again.")
    certs.deliver(cert)
    return cert


def _event(event_id: str) -> dict:
    from models import db
    doc = db.collection('events').document(event_id).get()
    return (doc.to_dict() or {}) if doc.exists else {}


# ── Revocation ──────────────────────────────────────────────────────────────

def revoke(db, number: str, actor: str, reason: str) -> dict:
    import services_certificates as certs
    reason = ' '.join(str(reason or '').split())[:500]
    if not reason:
        raise ChangeError("Give a reason for revoking the certificate.")
    cert = certs.by_number(number)
    if not cert:
        raise ChangeError("No such certificate.")
    if cert['status'] == 'revoked':
        raise ChangeError("That certificate is already revoked.")
    certs.update(cert['id'], status='revoked', revoked_at=_now(), revoked_by=actor, revoked_reason=reason)
    _audit(db, "CERT_REVOKED", f"{actor}: {cert['number']} ({cert['name']}, {cert['cert_type']}, "
                               f"event {cert['event_id']}): {reason}")
    return certs.by_number(number)


def restore(db, number: str, actor: str) -> dict:
    """Make a revoked certificate valid again: the same version, the same file
    (UPG-360). A place the published results no longer give stays revoked."""
    import services_certificate_badge as badge
    import services_certificates as certs
    cert = certs.by_number(number)
    if not cert:
        raise ChangeError("No such certificate.")
    if cert['status'] != 'revoked':
        raise ChangeError("That certificate isn't revoked.")
    if cert['cert_type'] in certs.POSITION_TYPES and not any(
            (r['person_key'], r['cert_type'], r.get('position')) == (cert['person_key'], cert['cert_type'], cert['position'])
            for r in certs.recipients(db, cert['event_id'])):
        raise ChangeError(f"The results don't give {cert['name']} this place now, so the certificate stays revoked.")
    reason = cert.get('revoked_reason') or ''
    certs.update(cert['id'], status='valid', revoked_at=None, revoked_by=None, revoked_reason=None)
    badge.made_valid_again(cert['number'], cert['version'])
    _audit(db, "CERT_RESTORED", f"{actor}: {cert['number']} ({cert['name']}, {cert['cert_type']}, "
                                f"event {cert['event_id']}), revoked before because: {reason}")
    return certs.by_number(number)


# ── Certificates a corrected result left behind (UPG-750) ───────────────────

def _line(cert: dict) -> str:
    return (cert.get('data') or {}).get('phrase') or ''


def out_of_date(db, event_id: str, event: dict, owed: Optional[list] = None) -> list:
    """The valid winner's, place and medal certificates the event's results no
    longer give: [{'number', 'name', 'cert_type', 'was', 'now'}], `now` '' for a
    person with no place left. [] while the results or places aren't known, and for
    a tournament, whose corrected results replace them when published (UPG-359).
    `owed`: the event's recipients, when the caller has them already."""
    import services_athletics as ath
    import services_certificates as certs
    import services_sports
    if services_sports.has_tournament(event):
        return []
    valid = [c for c in certs.for_event(event_id) if c['status'] == 'valid']
    places = [c for c in valid if c['cert_type'] in certs.POSITION_TYPES]
    medals = [c for c in valid if c['cert_type'] == 'merit' and ath.MEDAL_LINE.match(_line(c))]
    out = []

    def add(cert, was, now):
        out.append({'number': cert['number'], 'name': cert['name'], 'cert_type': cert['cert_type'], 'was': was, 'now': now})

    if places:
        owed = [r for r in (certs.recipients(db, event_id, event) if owed is None else owed)
                if r['cert_type'] in certs.POSITION_TYPES]
        given = {(r['person_key'], r['cert_type'], r['position']) for r in owed}
        now = {r['person_key']: r for r in owed if not r.get('listed')}     # one added by hand says nothing of the results
        for c in places if now else []:
            if (c['person_key'], c['cert_type'], c['position']) not in given:
                r = now.get(c['person_key'])
                add(c, _place(c['position'], c['cert_type']), _place(r['position'], r['cert_type']) if r else '')
    meet = event.get('athletics') or {}
    if medals and meet.get('disciplines') and not ath.unfinished(meet):
        lines = ath.medal_wording(meet)
        for c in medals:
            line = lines.get(c['reg_id'], '')
            if line[:160] != _line(c):
                add(c, _medals(_line(c)), _medals(line))
    return out


def _place(position, cert_type: str) -> str:
    from services_leaderboard import PLACE_TEXT
    return PLACE_TEXT.get(position or {'winner': 1, 'runner_up': 2}.get(cert_type), 'A place')


def _medals(line: str) -> str:
    """'for winning gold in Long jump at' → 'gold in Long jump'."""
    return line.removeprefix('for winning ').removesuffix(' at')


def match_results(db, event_id: str, actor: str) -> tuple:
    """Take back the certificates in `out_of_date` and issue the ones the results
    give now: (taken back, being issued). Nothing is taken back while the event
    can't issue. Nobody else's certificate changes."""
    import services_athletics as ath
    import services_certificate_runs as runs
    import services_certificates as certs
    event = _event(event_id)
    wrong = out_of_date(db, event_id, event)
    if not wrong:
        raise ChangeError("Every certificate matches the results already.")
    kinds = {c['cert_type'] for c in wrong}
    medals, places = 'merit' in kinds, kinds - {'merit'}
    problem = (places and runs.ready_to_issue(event, certs.POSITION_TYPES)) or (medals and runs.ready_to_issue(event, ['merit']))
    if problem:
        raise ChangeError(problem)
    taken = issued = 0
    for c in wrong:
        try:
            revoke(db, c['number'], actor, certs.RESULT_CORRECTED[0])
            taken += 1
        except ChangeError:                       # pressed twice, or revoked by someone else meanwhile
            continue
    if places:
        held = {(c['person_key'], c['cert_type']) for c in certs.for_event(event_id)
                if not certs.taken_back_by_a_correction(c)}
        runs.start(db, event_id, actor, kinds=certs.POSITION_TYPES, reason='results corrected')
        issued += sum(1 for r in certs.recipients(db, event_id, event) if r['cert_type'] in certs.POSITION_TYPES
                      and (r['person_key'], r['cert_type']) not in held)
    if medals:
        issued += certs.award_medals(db, event_id, ath.medal_wording(event.get('athletics') or {}), actor)[0]
    return taken, issued


# ── Checking a file ─────────────────────────────────────────────────────────

def check_file(number: str, data: bytes) -> dict:
    """Which version of `number` this PDF is: {'state': 'current' | 'replaced' |
    'revoked' | 'unknown', 'version': n}."""
    import services_certificates as certs
    digest = hashlib.sha256(data or b'').hexdigest()
    match = next((c for c in certs.versions(str(number).strip().upper()) if c.get('pdf_sha256') == digest), None)
    if not match:
        return {'state': 'unknown', 'version': None}
    if match['status'] == 'revoked':
        return {'state': 'revoked', 'version': match['version']}
    return {'state': 'current' if match['is_current'] else 'replaced', 'version': match['version']}
