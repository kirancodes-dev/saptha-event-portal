"""
services_certificate_later.py — certificates that go out at a chosen time, and
reminders to people who haven't opened theirs (UPG-822).

A plan is one document for an event: when, which certificates, who chose it. The
portal's timed job looks every 15 minutes (`begin_due`) and does what the "Issue
certificates" button does. Whoever takes the plan first begins it, so two jobs at
once make one batch. Is something missing at that time, then nothing is sent and
the person who planned it is told what.

A reminder goes to people whose certificate was emailed and never opened: by the
button (`remind`), or by itself where the organiser switched that on
(`remind_due`). It is claimed on the certificate before it is sent
(services_certificate_views.claim_reminder), so nobody gets one twice.
"""
import datetime
import logging
from typing import Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

import atomic_docs
import services_certificate_views as views
import services_certificates as certs
from services_hackathon import _tz, local_input, parse_iso, parse_local, show

logger = logging.getLogger(__name__)

PLANS, AUTOMATIC = 'certificate_schedules', 'certificate_reminders'
WHICH = ('participation', 'all')
FARTHEST = datetime.timedelta(days=366)
AGAIN = datetime.timedelta(minutes=10)      # a plan that was taken and never became a batch is taken again
LATE = datetime.timedelta(minutes=45)       # the timed job comes every 15 minutes: after this long it isn't running

MOST = 2                                    # reminders for one certificate
GAP = 3                                     # days between the email and a reminder, and between two of them
DAYS = (3, 7, 14)                           # what the automatic reminder can wait
OLDEST = datetime.timedelta(days=120)       # the automatic reminder leaves older certificates alone
HOURS = range(9, 20)                        # and comes in the daytime, where the event is
GIVE_UP = 3                                 # tries for an address that takes no email
IST = ZoneInfo('Asia/Kolkata')


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _iso(when: datetime.datetime) -> str:
    return when.isoformat(timespec='seconds')


def _practice() -> bool:
    from services_institution import is_practice
    return is_practice()


def _log(db, action: str, said: str) -> None:
    from utils import log_action
    log_action(db, action, said)


def when_text(at: str, event: dict) -> str:
    """'Monday, 28 Dec 2026, 9:00 AM IST'"""
    when = parse_iso(at)
    return f'{when.astimezone(_tz(event)):%A}, {show(at, event)}' if when else ''


# ── Planning ────────────────────────────────────────────────────────────────

def plan(db, event: dict, typed: str, which: str, by: str, by_name: str = '') -> str:
    """Send this event's certificates at the time `typed` (the event's own time).
    Gives that time in words. A plan that is there already is changed."""
    from sqlalchemy.exc import IntegrityError
    when, now = parse_local(typed, event), _utcnow()
    if not when:
        raise certs.CertificateError("Choose the day and the time when the certificates should go out.")
    if when <= now:
        raise certs.CertificateError("That time has passed already. Choose a later one, or press “Issue certificates” "
                                     "to send them now.")
    if when > now + FARTHEST:
        raise certs.CertificateError("That is more than a year away. Choose a day within the next 12 months.")
    new = {'at': _iso(when), 'which': which if which in WHICH else 'participation', 'by': by, 'by_name': by_name,
           'set_at': _iso(now), 'state': 'waiting'}
    for _ in range(5):
        row = atomic_docs.read(PLANS, event['id'])
        try:
            if row is None:
                atomic_docs.start(PLANS, event['id'], dict({'rev': 1}, **new))
                done = True
            else:
                _not_begun(row)
                done = atomic_docs.swap(PLANS, event['id'], row['rev'], dict({'rev': row['rev'] + 1}, **new))
        except IntegrityError:                # somebody else planned it at this moment
            done = False
        if done:
            _log(db, 'CERT_SEND_CHANGED' if row else 'CERT_SEND_PLANNED',
                 f"{by}: event {event['id']}, {new['which']} certificates at {new['at']}")
            return when_text(new['at'], event)
    raise certs.CertificateError("Somebody else is changing this at the moment. Open the page again.")


def cancel(db, event: dict, by: str) -> bool:
    """Take the plan away. True when it was still to come, False when it was one that didn't work."""
    for _ in range(5):
        row = atomic_docs.read(PLANS, event['id'])
        if row is None:
            raise certs.CertificateError("Nothing is planned for this event any more.")
        _not_begun(row)
        if atomic_docs.drop(PLANS, event['id'], row['rev']):
            _log(db, 'CERT_SEND_CANCELLED', f"{by}: event {event['id']}, planned for {row['at']}")
            return row['state'] == 'waiting'
    raise certs.CertificateError("Somebody else is changing this at the moment. Open the page again.")


def _not_begun(row: dict) -> None:
    if row['state'] == 'started':
        raise certs.CertificateError("The planned time has come and the certificates are being made now, "
                                     "so this can't be changed any more.")


def _kinds(event: dict, which: str) -> Optional[List[str]]:
    return None if which == 'all' else [certs.attendance_type(event)]


def in_the_way(event: dict, which: str, when: datetime.datetime, owed: List[dict]) -> str:
    """What would keep the certificates from going out at `when`, in plain words; '' when nothing does."""
    from services_signatories import missing_message
    kinds = _kinds(event, which)
    if str(event.get('status') or '').lower() == 'cancelled':
        return "The event is cancelled."
    if not certs.event_ended(event, when.astimezone(IST).date()):
        return ("The event isn't over at that time. Mark it as completed when it is over, or choose a day after its "
                "last day.")
    if not any(certs.can_issue_type(event, k) for k in (kinds or certs.TYPES)):
        return missing_message(event.get('cert_signatories') or [])
    if which == 'all' and _has_places(event) and not event.get('results_published'):
        return ("The results aren't published yet, so the winners aren't known. Publish them, or choose the "
                f"{kinds_word(event)} certificates only.")
    if not [r for r in owed if (not kinds or r['cert_type'] in kinds) and r['cert_type'] != 'organiser']:
        return "Nobody gets a certificate yet. Mark who was there, or add people from a list."
    return ''


def kinds_word(event: dict) -> str:
    return certs.attendance_type(event)


def _has_places(event: dict) -> bool:
    """Does this event end with winners?"""
    import services_event_tools
    import services_sports
    from services_event_types import get_type
    competes = event.get('competitive')
    if competes is None:
        competes = get_type(str(event.get('event_type') or ''))['competitive']
    return bool(competes or services_event_tools.judged(event) or services_sports.has_tournament(event))


def planned(event: dict, owed: List[dict]) -> Optional[dict]:
    """The event's plan for its page: when in words, who chose it, and what is missing for it now."""
    row = atomic_docs.read(PLANS, event['id'])
    if row is None:
        return None
    at = parse_iso(row['at'])
    return dict(row, text=when_text(row['at'], event), typed=local_input(row['at'], event),
                who=row.get('by_name') or row['by'], missed=row['state'] == 'missed',
                late=row['state'] == 'waiting' and _utcnow() - at > LATE,
                problem=row.get('problem') or in_the_way(event, row['which'], at, owed))


def suggested(event: dict) -> dict:
    """What the form starts with: nine in the morning after the event's last day, or tomorrow."""
    today = _utcnow().astimezone(_tz(event)).date()
    try:
        last = datetime.date.fromisoformat(str(event.get('end_date') or event.get('date') or '')[:10])
    except ValueError:
        last = today
    day, far = max(today, last) + datetime.timedelta(days=1), today + datetime.timedelta(days=365)
    return {'typed': f'{min(day, far)}T09:00', 'first': f'{today}T00:00', 'last': f'{far}T23:59'}


# ── When the time has come (the timed job) ──────────────────────────────────

def begin_due(db) -> Dict[str, int]:
    """Begin what was planned for now or earlier. Every 15 minutes; safe to run twice at once."""
    out = {'started': 0, 'missed': 0, 'failed': 0}
    if _practice():
        return out
    now = _utcnow()
    for event_id, row in atomic_docs.every(PLANS).items():
        if row['state'] == 'missed' or parse_iso(row['at']) > now:
            continue
        if row['state'] == 'started' and now - parse_iso(row['claimed_at']) < AGAIN:
            continue
        try:
            said = _begin(db, event_id, row)
        except Exception:                     # the next plan still gets its turn; this one is taken again later
            logger.exception("Planned certificates of %s did not begin", event_id)
            said = 'failed'
        if said in out:
            out[said] += 1
    return out


def _begin(db, event_id: str, row: dict) -> str:
    import services_certificate_check as check
    import services_certificate_runs as runs
    mine = dict(row, rev=row['rev'] + 1, state='started', claimed_at=_iso(_utcnow()))
    if not atomic_docs.swap(PLANS, event_id, row['rev'], mine):
        return 'taken'                        # by another job, or it was changed or cancelled just now
    if row['state'] == 'started' and any(r.get('reason') == 'scheduled' and parse_iso(r['started_at']) >= parse_iso(
            row['claimed_at']) for r in runs.for_event(db, event_id)):
        atomic_docs.drop(PLANS, event_id, mine['rev'])        # its batch was begun; only the plan stayed behind
        return 'taken'
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        atomic_docs.drop(PLANS, event_id, mine['rev'])
        return 'gone'
    event = dict(doc.to_dict() or {}, id=event_id)
    kinds, owed = _kinds(event, row['which']), certs.recipients(db, event_id, event)
    problem = in_the_way(event, row['which'], _utcnow(), owed)
    if not problem:
        left = [r for r in check.to_make(owed, certs.for_event(event_id)) if not kinds or r['cert_type'] in kinds]
        if not left:                          # somebody pressed the button before
            atomic_docs.drop(PLANS, event_id, mine['rev'])
            _log(db, 'CERT_SEND_NOT_NEEDED', f"event {event_id}: every certificate was made already")
            return 'done before'
        try:
            runs.start(db, event_id, row['by'], kinds=kinds, reason='scheduled')
        except certs.CertificateError as exc:
            problem = str(exc)
    if problem:
        if atomic_docs.swap(PLANS, event_id, mine['rev'],
                            dict(mine, rev=mine['rev'] + 1, state='missed', problem=problem)):
            _log(db, 'CERT_SEND_MISSED', f"event {event_id}, planned for {row['at']}: {problem}")
            _tell(db, event, row, problem)
        return 'missed'
    atomic_docs.drop(PLANS, event_id, mine['rev'])
    return 'started'


def _tell(db, event: dict, row: dict, problem: str) -> None:
    """The person who planned it hears that nothing went out, and why."""
    from routes_notifications_v2 import create_notification
    from utils_email import _base_url, send_email_notification
    if '@' not in str(row['by']):
        return
    name, link = event.get('title') or 'your event', f"/certificates/events/{event['id']}#send"
    title = f"Certificates not sent: {name}"
    said = (f"The certificates of {name} were planned for {when_text(row['at'], event)}. Nothing was sent to anybody, "
            f"because something is missing:\n\n{problem}\n\n"
            "When that is done, send them yourself or choose a new time")
    try:
        create_notification(db, user_email=row['by'], notif_type='announcement', title=title, message=said + '.',
                            link=link)
    except Exception:
        logger.exception("No notice about the planned certificates of %s", event['id'])
    try:
        send_email_notification(row['by'], title, f"{said}:\n{_base_url().rstrip('/')}{link}", event_name=name)
    except Exception:
        logger.exception("No email about the planned certificates of %s", event['id'])


# ── Reminders ───────────────────────────────────────────────────────────────

def _open(cert: dict) -> bool:
    """Was it emailed, and could one more reminder help?"""
    return bool(cert['status'] == 'valid' and cert.get('email') and cert.get('emailed_at') and cert['counted']
                and not cert['seen'] and cert['reminded'] < MOST)


def _from(cert: dict, days: int) -> datetime.datetime:
    """When the next reminder about this certificate may go out."""
    return max(filter(None, (views._time(cert['emailed_at']), cert['reminded_last']))) + datetime.timedelta(days=days)


def _person(cert: dict) -> str:
    return f"{cert['email'].strip().lower()}|{cert['name']}"


def _people(found: Iterable[dict]) -> Dict[str, dict]:
    people: Dict[str, dict] = {}
    for cert in found:
        one = people.setdefault(_person(cert), {'name': cert['name'], 'email': cert['email'], 'cert_type': 'Reminder',
                                                'certs': []})
        one['certs'].append(cert)
    return people


def to_remind(event_id: str, days: int, by_itself: bool = False) -> Dict[str, dict]:
    """Who gets a reminder now: a person for each address and name, with their unopened certificates."""
    now = _utcnow()
    found = [c for c in views.with_counts(certs.for_event(event_id)) if _open(c) and _from(c, days) <= now]
    if by_itself:
        found = [c for c in found if now - views._time(c['emailed_at']) < OLDEST and c['reminders_failed'] < GIVE_UP]
    return {key: dict(one, days=days) for key, one in _people(found).items()}


def remind_one(one: dict) -> str:
    """One email about all of a person's certificates that are still unopened: 'sent' or 'already'."""
    from utils_email import _base_url, send_certificate_reminder_email
    now, mine = _utcnow(), []
    for cert in one['certs']:
        latest = certs.by_number(cert['number'])          # it may have been taken back a moment ago
        if latest and latest['status'] == 'valid' and latest['email'] == cert['email'] and views.claim_reminder(
                cert['number'], now, MOST, datetime.timedelta(days=one['days'])):
            mine.append(dict(latest, reminded=cert['reminded'] + 1))
    if not mine:
        return 'already'
    try:
        ok = send_certificate_reminder_email(
            one['email'], one['name'], mine[0]['data'].get('event_title') or 'Event',
            [{'title': certs.TYPES.get(c['cert_type'], {}).get('title', 'Certificate'), 'number': c['number'],
              'url': certs.download_url(c)} for c in mine],
            f"{_base_url().rstrip('/')}/certificates/mine", certs.link_days(), all(c['reminded'] >= MOST for c in mine))
    except Exception:
        logger.warning("Reminder about %s failed", mine[0]['number'], exc_info=True)
        ok = False
    if not ok:
        for cert in mine:
            views.reminder_not_sent(cert['number'])
        raise certs.CertificateError("The reminder wasn't sent.")
    return 'sent'


def remind(db, event: dict, by: str) -> int:
    """The button: a reminder to everybody who may get one now. Gives how many people."""
    import services_certificate_runs as runs
    who = to_remind(event['id'], GAP)
    if not who:
        raise certs.CertificateError("Nobody needs a reminder just now: everybody has opened theirs, or got an email "
                                     f"in the last {GAP} days.")
    runs.remind(db, event['id'], by, who, GAP)
    return len(who)


def reminders(event: dict, now: List[dict]) -> dict:
    """For the page (`now`: the certificates with their counts): how many people the button would
    remind, how many can be reminded later and from when, and the automatic reminder."""
    moment, unopened = _utcnow(), [c for c in now if _open(c)]
    due = _people(c for c in unopened if _from(c, GAP) <= moment)
    later = [c for c in unopened if _person(c) not in due]
    auto = atomic_docs.read(AUTOMATIC, event['id'])
    return {'now': len(due), 'later': len(_people(later)),
            'from': min((_from(c, GAP) for c in later), default=moment).astimezone(_tz(event)).date().isoformat(),
            'enough': len(_people(c for c in now if c['status'] == 'valid' and c.get('email') and not c['seen']
                                  and c['reminded'] >= MOST)),
            'auto': auto and auto['days'], 'days': DAYS, 'most': MOST}


def automatic(db, event: dict, days, by: str) -> Optional[int]:
    """Switch the automatic reminder on (`days` after the email) or off (0)."""
    from sqlalchemy.exc import IntegrityError
    try:
        days = int(days or 0)
    except ValueError:
        days = -1
    if days not in (0,) + DAYS:
        raise certs.CertificateError("Choose after how many days the reminder goes out.")
    if not days:
        atomic_docs.drop(AUTOMATIC, event['id'])
        _log(db, 'CERT_REMINDERS_OFF', f"{by}: event {event['id']}")
        return None
    for _ in range(5):
        row = atomic_docs.read(AUTOMATIC, event['id'])
        new = {'days': days, 'by': by, 'set_at': _iso(_utcnow()), 'looked_at': (row or {}).get('looked_at', '')}
        try:
            if row is None:
                atomic_docs.start(AUTOMATIC, event['id'], dict({'rev': 1}, **new))
                done = True
            else:
                done = atomic_docs.swap(AUTOMATIC, event['id'], row['rev'], dict({'rev': row['rev'] + 1}, **new))
        except IntegrityError:
            done = False
        if done:
            _log(db, 'CERT_REMINDERS_ON', f"{by}: event {event['id']}, after {days} days")
            return days
    raise certs.CertificateError("Somebody else is changing this at the moment. Open the page again.")


def remind_due(db) -> Dict[str, int]:
    """The automatic reminders, at most one round a day for an event. Every hour; safe to run twice at once."""
    out = {'events': 0, 'people': 0, 'failed': 0}
    if _practice():
        return out
    for event_id, row in atomic_docs.every(AUTOMATIC).items():
        try:
            n = _remind_by_itself(db, event_id, row)
        except Exception:
            logger.exception("Automatic certificate reminders of %s failed", event_id)
            out['failed'] += 1
            continue
        out['events'] += bool(n)
        out['people'] += n
    return out


def _remind_by_itself(db, event_id: str, row: dict) -> int:
    import services_certificate_runs as runs
    now, before = _utcnow(), parse_iso(row.get('looked_at'))
    if before and now - before < datetime.timedelta(hours=20):
        return 0
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        atomic_docs.drop(AUTOMATIC, event_id, row['rev'])
        return 0
    event = doc.to_dict() or {}
    if now.astimezone(_tz(event)).hour not in HOURS or str(event.get('status') or '').lower() == 'cancelled':
        return 0
    who = to_remind(event_id, row['days'], by_itself=True)
    if not who or not atomic_docs.swap(AUTOMATIC, event_id, row['rev'],
                                       dict(row, rev=row['rev'] + 1, looked_at=_iso(now))):
        return 0                              # nobody, or another job is at it, or it was switched off just now
    runs.remind(db, event_id, row['by'], who, row['days'], reason='automatic reminder')
    return len(who)
