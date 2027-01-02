"""
services_privacy.py — privacy notice consent, a person's own data, and account
deletion (UPG-22, DPDP Act 2023).

- `PRIVACY_NOTICE_VERSION`: the notice's version; change it whenever
  templates/public/privacy.html changes, so new consents record what was shown.
- `consent_record()` / `record_consent()`: stored with the time and version on
  each registration and in the person's `user_consent` document.
- `own_data(db, email)`: everything held about one person, with other people's
  details (a team's other members) left out.
- `anonymise_account(db, email)`: what a processed deletion request does. The
  account goes (no login), and the person's name, email, phone, USN and answers
  are removed from registrations, team entries, form submissions and feedback
  responses (the rating stays, the comment goes), and from the records in
  services_privacy_records.py. What it does not reach is listed in
  docs/DATA_HANDLING.md.
  Kept, without personal data: the registration rows themselves (attendance
  and payment amounts feed the event reports). Kept as they are: payment orders
  (finance records) and the audit log; see "Decisions needed" (D-7).
- `process_due_deletions(db)`: runs requests whose 30-day grace period has
  passed (the cron `cleanup` job).
"""
import datetime
import hashlib
import logging

logger = logging.getLogger(__name__)

PRIVACY_NOTICE_VERSION = '2026-11-15'
CONSENT_FIELD = 'privacy_consent'
DELETED_NAME = 'Deleted user'


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def consent_given(form) -> bool:
    return (form.get(CONSENT_FIELD) or '').strip().lower() in ('yes', 'on', 'true', '1')


def consent_record() -> dict:
    return {'at': _now().isoformat(), 'version': PRIVACY_NOTICE_VERSION}


def record_consent(db, email: str, record: dict = None) -> None:
    """Keep the person's latest consent to the privacy notice."""
    record = record or consent_record()
    try:
        db.collection('user_consent').document(email).set({
            'accepted_privacy_policy': True,
            'privacy_notice_version': record['version'],
            'privacy_consent_at': record['at'],
            'consent_updated_at': record['at'],
        }, merge=True)
    except Exception:
        logger.exception("Could not record privacy consent for %s", email)


def _member_email(member) -> str:
    return str((member or {}).get('email') or '').strip().lower()


# What a team member may see of a registration someone else leads: nothing
# about the lead or the other members (the SQL layer also returns aliases such
# as leadEmail and student_email, so this is an allow-list).
_MEMBER_VIEW_KEYS = ('reg_id', 'event_id', 'event_title', 'team_name', 'status', 'attendance',
                     'registered_at', 'current_round', 'checkin_time', 'ticket_id', 'certificate_id')


# Left out of the lead's own copy too: who judged the team and what each judge
# gave, which a team never sees (UPG-336), nor who said they know it (UPG-166), and the codes in confirmation links (BLK-20)
_NOT_THEIRS = ('scores', 'final_score', 'assigned_judge_email', 'ai_summary', 'judge_conflicts')


def _own_view(reg: dict, email: str) -> dict:
    """A registration as one person may see it: their own entry only."""
    members = [m for m in reg.get('members') or [] if _member_email(m) == email]
    if (reg.get('lead_email') or '').lower() == email:
        out = {k: v for k, v in reg.items() if k not in _NOT_THEIRS}
    else:
        out = {k: reg[k] for k in _MEMBER_VIEW_KEYS if k in reg}
    if out.get('form_answers'):   # the lead's form says who the others are
        from services_privacy_records import own_answers
        out['form_answers'] = own_answers(out['form_answers'], email)
    out['members'] = [{k: v for k, v in m.items() if k != 'confirm_nonce'} if isinstance(m, dict) else m for m in members]
    return out


def registrations_of(db, email: str):
    """(doc_id, data) for every registration the person leads or is a member of."""
    try:
        from google.cloud.firestore_v1.base_query import FieldFilter
    except ImportError:  # pragma: no cover
        FieldFilter = None
    seen = {}
    for doc in db.collection('registrations').where(filter=FieldFilter('lead_email', '==', email)).stream():
        seen[doc.id] = doc.to_dict() or {}
    # Members aren't a queryable column; scan registrations that list members.
    for doc in db.collection('registrations').stream():
        if doc.id in seen:
            continue
        data = doc.to_dict() or {}
        if any(_member_email(m) == email for m in data.get('members') or []):
            seen[doc.id] = data
    return list(seen.items())


def own_data(db, email: str) -> dict:
    """Everything held about this person, as a download (DPDP right of access)."""
    from google.cloud.firestore_v1.base_query import FieldFilter
    export = {'export_date': _now().isoformat(), 'user_email': email,
              'privacy_notice_version': PRIVACY_NOTICE_VERSION, 'sections': {}}

    user_doc = db.collection('users').document(email).get()
    if user_doc.exists:
        profile = dict(user_doc.to_dict() or {})
        for secret in ('password_hash', 'password', 'totp_secret', 'totp_backup_codes', 'calendar_token'):
            profile.pop(secret, None)
        export['sections']['profile'] = profile

    regs = []
    for doc_id, data in registrations_of(db, email):
        view = _own_view(data, email)
        view['id'] = doc_id
        regs.append(view)
    export['sections']['registrations'] = regs

    def by_email(collection, field='email'):
        try:
            return [dict(d.to_dict() or {}, id=d.id) for d in
                    db.collection(collection).where(filter=FieldFilter(field, '==', email)).stream()]
        except Exception:
            return []

    import services_privacy_records
    export['sections']['form_submissions'] = [
        {**f, 'answers': services_privacy_records.own_answers(f.get('answers'), email)} for f in by_email('form_submissions')]
    # each person's feedback is its own document in `feedback_responses` (UPG-05);
    # `feedback` is where older ones were kept (UPG-274)
    export['sections']['feedback'] = by_email('feedback_responses') + by_email('feedback')
    export['sections']['certificates'] = _own_certificates(email)
    # Which website feedback rounds they answered; the answers aren't linked to them (UPG-304)
    try:
        from services_site_feedback import own_records
        export['sections']['website_feedback_answered'] = own_records(db, email)
    except Exception:
        logger.exception("Could not list website feedback rounds for a data export")
        export['sections']['website_feedback_answered'] = []
    export['sections']['notifications'] = by_email('notifications_v2', 'user_email')
    consent = db.collection('user_consent').document(email).get()
    export['sections']['consent'] = (consent.to_dict() or {}) if consent.exists else {}
    # tickets, waiting lists, votes, devices and the like (UPG-854)
    export['sections'].update(services_privacy_records.of(db, email, [r['id'] for r in regs]))
    return export


def _own_certificates(email: str) -> list:
    """The certificates issued to this person: what each one says, not its file."""
    try:
        from services_certificate_views import KINDS, with_counts
        from services_certificates import for_person
        return [{'number': c.get('number'), 'version': c.get('version'), 'status': c.get('status'),
                 'type': c.get('cert_type'), 'event_id': c.get('event_id'),
                 'name_on_certificate': c.get('name'), 'issued_at': str(c.get('issued_at') or ''),
                 **{f'times_{k}': c[k] for k in KINDS + ('reminded',)}, 'first_seen_at': str(c['seen_first'] or ''),
                 'last_seen_at': str(c['seen_last'] or '')}
                for c in with_counts(for_person([email]))]
    except Exception:
        logger.exception("Could not list certificates for a data export")
        return []


def _forget_feedback(db, email: str, gone: str) -> int:
    """A person's feedback responses without the person: the rating and tags
    stay for the event's report; the name, email and comment go. The document
    is written again under a new ID, because its ID holds the email."""
    from google.cloud.firestore_v1.base_query import FieldFilter
    done = 0
    for doc in db.collection('feedback_responses').where(filter=FieldFilter('email', '==', email)).stream():
        data = dict(doc.to_dict() or {})
        data.update({'name': DELETED_NAME, 'email': gone, 'comments': ''})
        new_id = str(doc.id).replace(email, gone) if email in str(doc.id) else f"{doc.id}-{gone.split('@')[0]}"
        db.collection('feedback_responses').document(new_id).set(data)
        db.collection('feedback_responses').document(doc.id).delete()
        done += 1
    return done


def _placeholder_email(email: str) -> str:
    return f"deleted-{hashlib.sha256(email.encode()).hexdigest()[:12]}@deleted.invalid"


def anonymise_account(db, email: str) -> dict:
    """Remove the person's account and personal data; returns what changed."""
    from google.cloud.firestore_v1.base_query import FieldFilter
    email = email.strip().lower()
    gone = _placeholder_email(email)
    counts = {'registrations': 0, 'memberships': 0, 'submissions': 0, 'feedback': 0, 'notifications': 0}

    import services_privacy_records
    mine = registrations_of(db, email)
    for doc_id, data in mine:
        update = {}
        if (data.get('lead_email') or '').lower() == email:
            # student_email is the SQL layer's alias of lead_email: same value
            update.update({'lead_name': DELETED_NAME, 'lead_email': gone, 'student_email': gone,
                           'lead_phone': '', 'phone': '', 'lead_usn': '', 'usn': '', 'form_answers': {}, 'feedback': {},
                           'signed_token': ''})   # the QR's text holds the name (UPG-854)
            counts['registrations'] += 1
        part = services_privacy_records.without_member(data, email, gone)   # and the answers about them (UPG-854)
        if 'members' in part:
            counts['memberships'] += 1
        update = {**part, **update}
        if update:
            db.collection('registrations').document(doc_id).update(update)

    for collection, field, key in (('form_submissions', 'email', 'submissions'),
                                   ('feedback', 'email', 'feedback')):
        try:
            for doc in db.collection(collection).where(filter=FieldFilter(field, '==', email)).stream():
                db.collection(collection).document(doc.id).update(
                    {'name': DELETED_NAME, 'email': gone, 'answers': {}, 'phone': ''})
                counts[key] += 1
        except Exception:
            logger.exception("Anonymising %s for a deletion failed", collection)
    try:
        counts['feedback'] += _forget_feedback(db, email, gone)
    except Exception:
        logger.exception("Anonymising feedback responses for a deletion failed")
    try:
        for doc in db.collection('notifications_v2').where(filter=FieldFilter('user_email', '==', email)).stream():
            db.collection('notifications_v2').document(doc.id).delete()
            counts['notifications'] += 1
    except Exception:
        logger.exception("Deleting notifications for a deletion failed")

    counts.update(services_privacy_records.forget(db, email, gone, [doc_id for doc_id, _data in mine]))
    try:   # which website feedback rounds they answered (UPG-304); the answers were never linked to them
        from services_site_feedback import forget
        counts['website_feedback'] = forget(db, email)
    except Exception:
        logger.exception("Removing website feedback records for a deletion failed")
    try:   # when they opened and shared their certificates (UPG-821); the certificates themselves are kept
        from services_certificate_views import forget
        from services_certificates import for_person
        forget(c['number'] for c in for_person([email]))
    except Exception:
        logger.exception("Removing the certificates' counts for a deletion failed")
    db.collection('user_consent').document(email).delete()
    db.collection('users').document(email).delete()   # no account: no login, no reset link
    import auth_jwt
    auth_jwt.revoke_subject(email)   # open sessions and API tokens end too (UPG-509)
    return counts


def process_due_deletions(db, now=None) -> int:
    """Carry out deletion requests whose grace period has ended."""
    from google.cloud.firestore_v1.base_query import FieldFilter
    now = now or _now()
    done = 0
    for doc in db.collection('deletion_requests').where(filter=FieldFilter('status', '==', 'pending')).stream():
        req = doc.to_dict() or {}
        try:
            due = datetime.datetime.fromisoformat(str(req.get('scheduled_deletion_at')))
        except ValueError:
            continue
        if due.tzinfo is None:
            due = due.replace(tzinfo=datetime.timezone.utc)
        if due > now or not req.get('email'):
            continue
        counts = anonymise_account(db, req['email'])
        db.collection('deletion_requests').document(doc.id).update({
            'status': 'completed', 'completed_at': now.isoformat(),
            'email': _placeholder_email(req['email']), 'reason': '', 'result': counts})
        try:
            from utils import log_action
            log_action(db, "ACCOUNT_DELETED", f"Deletion request {doc.id} carried out: {counts}")
        except Exception:
            pass
        done += 1
    return done
