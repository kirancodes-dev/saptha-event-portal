"""
services_certificate_views.py — what happens to a certificate after it was
issued (UPG-821): opened, downloaded and shared by its owner, and checked by
somebody else through its QR code or link.

For each certificate number there is one small document with four counts, each
with its first and last time. Nothing about the visitor is kept: no address,
no device, no place, no name. The counts belong to the number, so a corrected
certificate keeps them.

Not counted: what the event's staff and admins look at, the small pictures in
a list, and programs that only fetch a link (a mail server that looks through
an email, the preview in a chat, a search engine). Counting never stops
anybody from getting the certificate: when it fails, it is only written in
the log.
"""
import datetime
import logging
import random
import re
import time
from typing import Iterable, List, Optional

import atomic_docs

logger = logging.getLogger(__name__)

COLLECTION = 'certificate_views'
KINDS = ('opened', 'downloaded', 'shared', 'checked')
BY_THE_OWNER = ('opened', 'downloaded', 'shared')      # whoever has downloaded it has seen it too
BEGAN = 'began'                                        # the document that says since when is counted
TRIES = 60

# Names that programs give themselves; CUBOT is a telephone
PROGRAMS = re.compile(r'(?<!cu)bot|crawl|spider|preview|scanner|monitor|headless|facebookexternalhit|whatsapp/|'
                      r'python|curl/|wget|java/|okhttp|go-http|node-fetch|axios', re.I)


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


# ── Counting ────────────────────────────────────────────────────────────────

def _change(number: str, new) -> bool:
    """Put `new(row)` in the place of a certificate's document, however many change it
    at this moment; `new` gives None to leave it as it is, and then this is False."""
    from sqlalchemy.exc import IntegrityError, OperationalError
    for _ in range(TRIES):
        try:
            row = atomic_docs.read(COLLECTION, number)
            put = new(row or {})
            if put is None:
                return False
            put = dict({'rev': (row or {}).get('rev', 0) + 1}, **{k: v for k, v in put.items() if k != 'rev'})
            if row is None:
                atomic_docs.start(COLLECTION, number, put)
                return True
            if atomic_docs.swap(COLLECTION, number, row['rev'], put):
                return True
        except (IntegrityError, OperationalError):     # somebody's first visit at this very moment, or a busy database
            pass
        time.sleep(random.uniform(0, 0.02))
    raise RuntimeError(f"{TRIES} tries")


def _added(row: dict, kind: str, now: str) -> dict:
    was = row.get(kind) or {'n': 0, 'first': now}
    return dict(row, **{kind: dict(was, n=was['n'] + 1, last=now)})


def count(kind: str, *numbers: str) -> None:
    """One more for each of these certificates. Never raises."""
    if kind not in KINDS:
        raise ValueError(kind)
    for number in numbers:
        try:
            _one_more(kind, number)
        except Exception:
            logger.warning("Certificate %s: '%s' was not counted", number, kind, exc_info=True)


def _one_more(kind: str, number: str) -> None:
    _change(number, lambda row: _added(row, kind, _now()))


def forget(numbers: Iterable[str]) -> None:
    """Drop the counts of these certificates: their person's account is deleted.
    What stays is a mark that nothing is known, so nobody is reminded."""
    for number in numbers:
        _change(number, lambda row: {'gone': True})


# ── Reminders (UPG-822) ─────────────────────────────────────────────────────

def claim_reminder(number: str, now: datetime.datetime, most: int, gap: datetime.timedelta) -> bool:
    """One reminder about this certificate, for whoever asks first: False when its owner has
    opened it meanwhile, when `most` went out, or when the last one is less than `gap` ago."""
    def new(row):
        sent = row.get('reminded') or {'n': 0, 'last': ''}
        early = sent['last'] and now - _time(sent['last']) < gap
        if row.get('gone') or any(row.get(k) for k in BY_THE_OWNER) or sent['n'] >= most or early:
            return None
        return dict(_added(row, 'reminded', now.isoformat(timespec='seconds')), before=sent['last'])
    return _change(number, new)


def reminder_not_sent(number: str) -> None:
    """The email couldn't be sent: the claim is given back."""
    def new(row):
        sent = row.get('reminded')
        if not sent:
            return None
        kept = dict({k: v for k, v in row.items() if k not in ('reminded', 'before')},
                    failed=row.get('failed', 0) + 1)
        return dict(kept, reminded=dict(sent, n=sent['n'] - 1, last=row.get('before') or sent['first'])) \
            if sent['n'] > 1 else kept
    _change(number, new)


def looked_ahead(request) -> bool:
    """The browser fetches a page that nobody has opened yet, or only asks whether it is there."""
    said = ' '.join(request.headers.get(k, '') for k in ('Sec-Purpose', 'Purpose', 'X-Moz')).lower()
    return request.method == 'HEAD' or 'prefetch' in said


def by_a_person(request) -> bool:
    """Did somebody open this page in a browser? Every browser of today says so
    itself (Sec-Fetch-Mode), except where the address isn't https."""
    if looked_ahead(request) or PROGRAMS.search(request.headers.get('User-Agent', '')):
        return False
    mode = request.headers.get('Sec-Fetch-Mode')
    if mode:
        return mode == 'navigate'
    return not request.is_secure and request.headers.get('User-Agent', '').startswith('Mozilla/')


# ── Since when ──────────────────────────────────────────────────────────────

_known = {}      # by database: when the counting began


def began() -> Optional[datetime.datetime]:
    """Since when is counted: a certificate issued before may have been opened without anybody noticing."""
    from sqlalchemy.exc import IntegrityError
    from db_pg import get_engine
    try:
        key = str(get_engine().url)
        if key not in _known:
            row = atomic_docs.read(COLLECTION, BEGAN)
            if row is None:
                row = {'rev': 1, 'at': _now()}
                try:
                    atomic_docs.start(COLLECTION, BEGAN, row)
                except IntegrityError:
                    row = atomic_docs.read(COLLECTION, BEGAN)
            _known[key] = _time(row['at'])
        return _known[key]
    except Exception:
        logger.warning("Since when certificates are counted isn't known", exc_info=True)
        return None


def _time(value) -> Optional[datetime.datetime]:
    if isinstance(value, str):
        value = datetime.datetime.fromisoformat(value) if value else None
    if value is not None and value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    return value


# ── Looking ─────────────────────────────────────────────────────────────────

def with_counts(certs: Iterable[dict]) -> List[dict]:
    """The certificates, each with `opened`, `downloaded`, `shared` and `checked`
    (how often), `seen` (has the owner had it in front of them?), `seen_first`,
    `seen_last`, `counted` (is that known at all?), `reminded` (how often),
    `reminded_last` and `reminders_failed`."""
    certs = list(certs)
    try:
        found, since = atomic_docs.read_many(COLLECTION, {c['number'] for c in certs}), began()
    except Exception:
        logger.warning("The counts of %s certificates can't be read", len(certs), exc_info=True)
        found, since = {}, None
    return [_with(c, found.get(c['number']) or {}, since) for c in certs]


def _with(cert: dict, row: dict, since: Optional[datetime.datetime]) -> dict:
    times = [row[k] for k in BY_THE_OWNER if row.get(k)]
    issued, reminded = _time(cert.get('issued_at')), row.get('reminded') or {}
    return dict(cert, **{k: (row.get(k) or {}).get('n', 0) for k in KINDS}, seen=bool(times),
                seen_first=_time(min((t['first'] for t in times), default='')),
                seen_last=_time(max((t['last'] for t in times), default='')),
                reminded=reminded.get('n', 0), reminded_last=_time(reminded.get('last') or ''),
                reminders_failed=row.get('failed', 0),
                counted=bool(times) or bool(since and issued and issued >= since and not row.get('gone')))
