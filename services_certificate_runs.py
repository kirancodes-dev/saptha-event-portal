"""
services_certificate_runs.py — issuing an event's certificates in the
background, in chunks, with progress, a retry and a way on after a stop
(UPG-124, UPG-805).

A run is one bulk issue: who it covers is fixed when it starts (the people
the event owes certificates then, or only some types), split into chunks of
CHUNK_SIZE. The task `tasks.cert_tasks.issue_certificate_run` works through
the chunks. A chunk keeps the people still to do (`pairs`); about once a
second those that are done leave it and the counts are saved, so the organiser
sees them grow, and a run whose process stopped goes on with the next person,
not from the start. Each person's certificate is issued once whatever happens
(services_certificates.issue_one and the database's unique index).

One worker at a time per event: it holds the event's lease, a row in
`submission_keys` that it renews with each save. A lease not renewed for LEASE
is free again. Runs started meanwhile wait and are worked by the same worker.

Sending the emails of chosen certificates again (`send_again`) is a run too, with
`what` 'emails': the same chunks, bar, way on after a stop and one turn at a time.
So are the reminders (`remind`, services_certificate_later): `what` 'emails', `remind` True.

Without a broker the task runs inline under TASK_INLINE_TIMEOUT and carries
on in a thread past it. A run that stopped is picked up by the outbox's cron
job (UPG-18), or at once from the event's certificate page (`go_on`).
"""
import datetime
import logging
import os
import time
import uuid
from typing import Iterable, Optional

logger = logging.getLogger(__name__)

COLLECTION = 'certificate_runs'
LEASE = datetime.timedelta(seconds=90)     # longer than the slowest certificate takes
GRACE = datetime.timedelta(seconds=20)     # a queued run may wait this long for its worker
TURN = datetime.timedelta(hours=2)         # and this long for the run before it at the same event
SAVE_EVERY = 1.0                           # seconds between two saves of a run's progress
UNFINISHED = ('queued', 'running')
MAX_ERRORS = 50


class RunBusy(RuntimeError):
    """Another worker is at this event's certificates; the outbox tries again later."""


def chunk_size() -> int:
    return max(1, int(os.environ.get('CERT_CHUNK_SIZE', '100')))


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _now() -> str:
    return _utcnow().isoformat()


def _pair(r: dict) -> str:
    return f"{r['person_key']}|{r['cert_type']}"


def _event(db, event_id: str) -> dict:
    import services_certificates as certs
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        raise certs.CertificateError('Event not found.')
    return doc.to_dict() or {}


# ── The lease: one worker per event ─────────────────────────────────────────

def _lease_key(event_id: str) -> str:
    return f'cert-run:{event_id}'[:64]


def _session():
    from sqlalchemy.orm import Session
    from db_pg import get_engine
    return Session(get_engine())


def _take(event_id: str, worker: str) -> bool:
    """Take the event's lease: it is free, or its holder stopped renewing it."""
    from sqlalchemy import update
    from sqlalchemy.exc import IntegrityError
    from models_pg import SubmissionKey
    key, now = _lease_key(event_id), _utcnow()
    with _session() as s, s.begin():
        if s.execute(update(SubmissionKey).where(SubmissionKey.key == key, SubmissionKey.created_at <= now - LEASE)
                     .values(result=worker, created_at=now)).rowcount:
            return True
    try:
        with _session() as s, s.begin():
            s.add(SubmissionKey(key=key, result=worker, created_at=now))
        return True
    except IntegrityError:
        return False


def _renew(event_id: str, worker: str) -> None:
    from sqlalchemy import update
    from models_pg import SubmissionKey
    mine = (SubmissionKey.key == _lease_key(event_id), SubmissionKey.result == worker)
    with _session() as s, s.begin():
        held = s.execute(update(SubmissionKey).where(*mine).values(created_at=_utcnow())).rowcount
    if not held:
        raise RunBusy(f"Another worker took over the certificates of {event_id}.")


def _let_go(event_id: str, worker: str) -> None:
    from sqlalchemy import delete
    from models_pg import SubmissionKey
    mine = (SubmissionKey.key == _lease_key(event_id), SubmissionKey.result == worker)
    with _session() as s, s.begin():
        s.execute(delete(SubmissionKey).where(*mine))


def being_worked(event_id: str) -> bool:
    """Is somebody making this event's certificates right now?"""
    from sqlalchemy import select
    from models_pg import SubmissionKey
    held = (SubmissionKey.key == _lease_key(event_id), SubmissionKey.created_at > _utcnow() - LEASE)
    with _session() as s:
        return s.execute(select(SubmissionKey.key).where(*held)).first() is not None


# ── Starting ────────────────────────────────────────────────────────────────

def ready_to_issue(event: dict, kinds: Optional[Iterable[str]] = None) -> Optional[str]:
    """None when the event's certificates (or these types) can be issued, else
    what's missing. With the organiser's own design, its type needs no
    signatory (UPG-206)."""
    import services_certificates as certs
    from services_signatories import missing_message
    if not certs.event_ended(event):
        return "Certificates can be issued once the event has ended."
    if not any(certs.can_issue_type(event, k) for k in (kinds or certs.TYPES)):
        return missing_message(event.get('cert_signatories') or [])
    return None


def start(db, event_id: str, actor: str, kinds: Optional[Iterable[str]] = None, reason: str = 'bulk') -> dict:
    """Plan a run over everyone the event owes (or only these types) and queue it.
    Raises CertificateError when the event can't issue yet."""
    import services_certificates as certs
    from utils import log_action
    event = _event(db, event_id)
    problem = ready_to_issue(event, kinds)
    if problem:
        raise certs.CertificateError(problem)
    wanted = set(kinds) if kinds else None
    owed = [r for r in certs.recipients(db, event_id, event) if (not wanted or r['cert_type'] in wanted)
            and certs.can_issue_type(event, r['cert_type'])]     # without a signatory, only the own design's type
    _replace_stopped(db, event_id, wanted)
    run = _saved(db, event_id, actor, [_pair(r) for r in owed], kinds=sorted(wanted) if wanted else [], reason=reason)
    log_action(db, "CERT_RUN_STARTED", f"{actor}: event {event_id}, {len(owed)} certificates in {len(run['chunks'])} "
                                       f"chunks ({reason}{', ' + ', '.join(sorted(wanted)) if wanted else ''})")
    return _off(run)


def send_again(db, event_id: str, actor: str, numbers: Iterable[str]) -> dict:
    """Queue the email of these certificates once more, also at an event that keeps
    them in the portal only: the organiser chose them by hand."""
    import services_certificates as certs
    from utils import log_action
    wanted = set(numbers)
    chosen = [c for c in certs.for_event(event_id) if c['number'] in wanted and c['status'] == 'valid' and c['email']]
    if not chosen:
        raise certs.CertificateError("None of these certificates can be emailed: they have no email address or were "
                                     "taken back.")
    for cert in chosen:
        if cert['emailed_at']:
            certs.update(cert['id'], emailed_at=None)
    run = _saved(db, event_id, actor, [c['id'] for c in chosen], kinds=[], reason='emails', what='emails')
    log_action(db, "CERT_EMAILS_AGAIN", f"{actor}: {len(chosen)} for event {event_id}")
    return _off(run)


def remind(db, event_id: str, actor: str, who: Iterable[str], days: int, reason: str = 'reminder') -> dict:
    """Queue one reminder to each of these people (UPG-822). Who still needs it
    is looked at again when it is sent."""
    from utils import log_action
    who = sorted(who)
    run = _saved(db, event_id, actor, who, kinds=[], reason=reason, what='emails', remind=True, days=days)
    log_action(db, "CERT_REMINDERS", f"{actor}: {len(who)} people for event {event_id} ({reason})")
    return _off(run)


def _saved(db, event_id: str, actor: str, pairs: list, **more) -> dict:
    size, now = chunk_size(), _now()
    chunks = [{'pairs': pairs[i:i + size], 'size': len(pairs[i:i + size]), 'status': 'pending',
               'issued': 0, 'failed': 0, 'errors': []} for i in range(0, len(pairs), size)]
    run = dict({'event_id': event_id, 'status': 'queued' if chunks else 'done', 'total': len(pairs), 'chunks': chunks,
                'issued': 0, 'already': 0, 'failed': 0, 'started_by': actor, 'started_at': now, 'queued_at': now,
                'finished_at': '' if chunks else now}, **more)
    run_id = uuid.uuid4().hex
    db.collection(COLLECTION).document(run_id).set(run)
    return dict(run, id=run_id)


def _off(run: dict) -> dict:
    """To work. A worker already at this event takes it next; the run is saved
    before asking, because that worker looks once more after letting go."""
    if run['chunks'] and not being_worked(run['event_id']):
        _queue(run['id'])
    return run


def _replace_stopped(db, event_id: str, wanted: Optional[set]) -> None:
    """A run that stopped needs no going on when a new one covers all of it."""
    for run in for_event(db, event_id):
        covered = wanted is None or (run.get('kinds') and set(run['kinds']) <= wanted)
        if covered and run.get('what') != 'emails' and stopped(run):
            db.collection(COLLECTION).document(run['id']).update({'status': 'replaced', 'finished_at': _now()})


def _queue(run_id: str) -> None:
    from tasks.cert_tasks import issue_certificate_run
    try:
        issue_certificate_run.delay(run_id)
    except Exception as exc:       # no broker reachable: run it here
        logger.warning("Certificate run %s not queued (%s); running inline", run_id, exc)
        work(None, run_id)


# ── Looking ─────────────────────────────────────────────────────────────────

def get(db, run_id: str) -> Optional[dict]:
    doc = db.collection(COLLECTION).document(run_id).get()
    return dict(doc.to_dict() or {}, id=run_id) if doc.exists else None


def for_event(db, event_id: str) -> list:
    docs = db.collection(COLLECTION).where('event_id', '==', event_id).stream()
    runs = [dict(d.to_dict() or {}, id=d.id) for d in docs]
    return sorted(runs, key=lambda r: r.get('started_at') or '', reverse=True)


def _size(chunk: dict) -> int:
    return chunk.get('size', len(chunk.get('pairs') or []))     # before UPG-805 a chunk kept everybody


def _left(chunk: dict) -> int:
    """How many of a chunk's people nobody has tried yet."""
    if chunk.get('status') in ('done', 'failed'):
        return 0
    return max(0, len(chunk.get('pairs') or []) - chunk.get('failed', 0))


def _totals(run: dict) -> dict:
    chunks = run.get('chunks') or []
    issued, failed = (sum(c.get(k, 0) for c in chunks) for k in ('issued', 'failed'))
    return {'issued': issued, 'already': sum(_size(c) - _left(c) for c in chunks) - issued - failed, 'failed': failed,
            'chunks_done': sum(c.get('status') in ('done', 'failed') for c in chunks), 'chunks_total': len(chunks)}


def stopped(run: dict) -> bool:
    """Not finished, and nobody is at it: the server was restarted, say."""
    if run.get('status') not in UNFINISHED:
        return False
    return _since(run) > GRACE and not being_worked(run.get('event_id', ''))


def progress(run: dict) -> dict:
    """What the organiser sees: done and failed counts, and the failures."""
    t = _totals(run)
    errors = [e for c in run.get('chunks') or [] for e in c.get('errors') or []]
    return dict(t, status=run.get('status'), total=run.get('total', 0), done=t['issued'] + t['already'],
                errors=errors[:MAX_ERRORS], stopped=stopped(run), what=run.get('what') or 'certificates')


# ── Working ─────────────────────────────────────────────────────────────────

def work(db, run_id: str) -> dict:
    """Work through what is left of the run, then the event's runs that waited for
    it; return this run's progress. RunBusy while another worker is at the event."""
    import services_certificates as certs
    if db is None:
        from models import db
    run = get(db, run_id)
    if not run:
        raise certs.CertificateError('No such certificate run.')
    event_id, worker = run['event_id'], uuid.uuid4().hex
    todo = run if run.get('status') in UNFINISHED else None
    while todo:
        if not _take(event_id, worker):
            raise RunBusy(f"The certificates of {event_id} are being made already.")
        try:
            _drop_half_made(event_id)
            while todo:
                _work_through(db, todo, worker)
                todo = _waiting(db, event_id)
        finally:
            _let_go(event_id, worker)
        todo = _waiting(db, event_id)           # started in the moment before the lease was free
    return progress(get(db, run_id) or run)


def _since(run: dict) -> datetime.timedelta:
    """How long ago the run was queued."""
    try:
        return _utcnow() - datetime.datetime.fromisoformat(run.get('queued_at') or run.get('started_at') or '')
    except ValueError:
        return TURN


def _waiting(db, event_id: str) -> Optional[dict]:
    """The next run that waits for its turn. One that stopped long ago isn't
    started by itself: the organiser decides (`go_on`)."""
    return next((r for r in reversed(for_event(db, event_id))
                 if r.get('status') == 'queued' and _since(r) < TURN), None)


def _drop_half_made(event_id: str) -> None:
    """A certificate whose PDF was being made when the server stopped has a
    number and no file: it is dropped, so that it is made again now."""
    import services_certificates as certs
    for cert in certs.for_event(event_id):
        made = cert['issued_at']
        if cert['pdf_key'] or cert['version'] > 1 or not made:
            continue
        if _utcnow() - (made if made.tzinfo else made.replace(tzinfo=datetime.timezone.utc)) > LEASE:
            certs._release(cert['id'])


def _work_through(db, run: dict, worker: str) -> None:
    event_id, chunks = run['event_id'], run['chunks']
    ref = db.collection(COLLECTION).document(run['id'])
    ref.update({'status': 'running'})
    by_pair, do_one = _reminders(run) if run.get('remind') else _emails(event_id) if run.get('what') == 'emails' \
        else _certificates(db, run)

    def save(**more) -> float:
        _renew(event_id, worker)
        ref.update(dict({'chunks': chunks}, **_totals(run), **more))
        return time.monotonic()

    saved = save()
    for chunk in chunks:
        if chunk.get('status') == 'done':
            continue
        chunk.update(size=_size(chunk), status='pending', failed=0, errors=[])      # those that failed are tried again
        left, failed = list(chunk['pairs']), []
        while left:
            pair = left.pop(0)
            r = by_pair.get(pair)              # None: no longer owed (e.g. marked absent since)
            try:
                if r and do_one(r):
                    chunk['issued'] += 1
            except Exception as exc:
                logger.exception("Certificate %s at %s failed", pair, event_id)
                failed.append(pair)
                chunk['errors'].append({'name': r.get('name', ''), 'type': r['cert_type'], 'pair': pair,
                                        'error': str(exc)[:200]})
            chunk.update(pairs=failed + left, failed=len(failed))
            if left and time.monotonic() - saved >= SAVE_EVERY:
                saved = save()
        chunk['status'] = 'failed' if failed else 'done'
        saved = save()
    save(status='failed' if _totals(run)['failed'] else 'done', finished_at=_now())
    logger.info("Certificate run %s for %s: %s", run['id'], event_id, _totals(run))


def _certificates(db, run: dict) -> tuple:
    """(who the event owes certificates by pair, what makes one: truthy when it was made now)."""
    import services_certificates as certs
    event_id = run['event_id']
    event = _event(db, event_id)
    owed = {_pair(r): r for r in certs.recipients(db, event_id, event)}
    return owed, lambda r: certs.issue_one(event_id, event, r, run.get('started_by', ''))


def _emails(event_id: str) -> tuple:
    """The same for a run of emails. One that went out already isn't sent twice."""
    import services_certificates as certs
    valid = {c['id']: c for c in certs.for_event(event_id) if c['status'] == 'valid'}
    return valid, lambda c: certs.email_once(c['id']) == 'sent'


def _reminders(run: dict) -> tuple:
    """The same for reminders: by person, whoever still hasn't opened theirs."""
    import services_certificate_later as later
    return later.to_remind(run['event_id'], run['days']), lambda r: later.remind_one(r) == 'sent'


# ── Trying again, going on ──────────────────────────────────────────────────

def retry(db, run_id: str, actor: str) -> Optional[dict]:
    """Queue the run's failed certificates again (nothing already issued is issued twice)."""
    import services_certificates as certs
    run = get(db, run_id)
    if not run:
        raise certs.CertificateError('No such certificate run.')
    failed = _totals(run)['failed']
    if not failed:
        raise certs.CertificateError('Nothing in this run failed.')
    return _again(db, run, "CERT_RUN_RETRIED",
                  f"{actor}: run {run_id} of event {run['event_id']} ({failed} {run.get('what') or 'certificates'})")


def go_on(db, run_id: str, actor: str) -> Optional[dict]:
    """Go on with a run that stopped, where it stopped."""
    import services_certificates as certs
    run = get(db, run_id)
    if not run:
        raise certs.CertificateError('No such certificate run.')
    if not stopped(run):
        return run
    p = progress(run)
    return _again(db, run, "CERT_RUN_RESUMED",
                  f"{actor}: run {run_id} of event {run['event_id']}, {p['done']} of {p['total']} were done")


def _again(db, run: dict, action: str, details: str) -> Optional[dict]:
    import services_certificates as certs
    from utils import log_action
    problem = None if run.get('what') == 'emails' else ready_to_issue(_event(db, run['event_id']))
    if problem:
        raise certs.CertificateError(problem)
    db.collection(COLLECTION).document(run['id']).update({'status': 'queued', 'queued_at': _now()})
    log_action(db, action, details)
    if not being_worked(run['event_id']):
        _queue(run['id'])
    return get(db, run['id'])


def on_results_published(db, event_id: str, actor: str) -> Optional[str]:
    """Issue the position certificates when results are published, unless the
    organiser switched it off. Returns a note for the publisher, or None."""
    import services_certificates as certs
    try:
        event = _event(db, event_id)
        if event.get('cert_auto_issue') is False:
            return None
        problem = ready_to_issue(event, certs.POSITION_TYPES)
        if problem:
            return f"Position certificates weren't issued: {problem}"
        run = start(db, event_id, actor, kinds=certs.POSITION_TYPES, reason='results published')
        return f"Issuing {run['total']} position certificates." if run['total'] else None
    except Exception as exc:
        logger.exception("Automatic certificates for %s failed", event_id)
        return f"Position certificates weren't issued: {exc}"
