"""
services_email_trouble.py — emails have stopped going out, and who is told (UPG-794).

From 22 to 24 December 2026 every email service refused its password or key,
and only the server's log knew. Now:

  * the senders in utils_email call ``refused(service)`` when a service says no
    to the password or the key itself, whoever the email is for;
  * ``utils_email._send`` calls ``after(ok)``. When no service was left that
    could send (each one refused, or is at its limit and at least one refused),
    ``settings/email_trouble`` keeps since when and which. The next email that
    goes out takes it away;
  * the Super Admin's first page shows ``notice(db)``, and "Forgot password"
    asks ``stopped(db)`` before it promises anybody a link.

One address that bounces, a service that doesn't answer for a moment, and a
full daily limit by itself are not trouble. Nothing here may stop an email:
whatever goes wrong is logged and left.
"""
import datetime
import hashlib
import hmac
import logging
import os
import threading

import services_email_quota as quota

logger = logging.getLogger(__name__)

COLLECTION, DOCUMENT = 'settings', 'email_trouble'
GMAIL, BREVO, BACKUP, RESEND = 'gmail', 'brevo', 'brevo_backup', 'resend'
REFUSED = {GMAIL: 'Gmail refused the password', BREVO: 'Brevo refused its key',
           BACKUP: 'the backup Brevo account refused its key', RESEND: 'Resend refused its key'}
SETTING = {GMAIL: 'MAIL_PASS', BREVO: 'BREVO_API_KEY', BACKUP: 'BREVO_BACKUP_API_KEY', RESEND: 'RESEND_API_KEY'}
_SETTINGS = ('BREVO_API_KEY', 'RESEND_API_KEY', 'MAIL_SERVER', 'MAIL_USER', 'MAIL_PASS', 'BREVO_BACKUP_API_KEY')
CANT_SEND = "Emails can't be sent right now, so a password link can't reach you. Please ask your event's organiser for help"

_this_send = threading.local()


def start() -> None:
    """A new email: nobody has refused it yet."""
    _this_send.refused = set()


def refused(service: str) -> None:
    """The service said no to the password or the key itself."""
    if not hasattr(_this_send, 'refused'):
        start()
    _this_send.refused.add(service)


def _services() -> list:
    """The services that are set up, in the order _send tries them, each with
    the daily count it goes by."""
    has = lambda name: bool(os.environ.get(name, '').strip())   # noqa: E731
    found = []
    if has('BREVO_API_KEY'):
        found.append((BREVO, 'main'))
    elif has('RESEND_API_KEY'):
        found.append((RESEND, 'main'))
    elif has('MAIL_USER') and has('MAIL_PASS'):
        found.append((GMAIL, 'main'))
    if quota.smtp_fallback_configured():
        found.append((GMAIL, quota.SMTP))
    if quota.backup_configured():
        found.append((BACKUP, quota.BACKUP))
    return found


def _none_can_send(refusing) -> bool:
    """Every service that is set up refuses, or is at its limit; one at least refuses."""
    services = _services()
    return (any(name in refusing for name, _ in services)
            and all(name in refusing or not quota.has_room(account=account) for name, account in services))


def _settings_id() -> str:
    """Changes when a mail setting does. Keyed and cut short, so it says nothing about them."""
    try:
        from flask import current_app
        secret = current_app.config.get('SECRET_KEY')
    except RuntimeError:        # outside an app context
        secret = os.environ.get('SECRET_KEY')
    values = '\n'.join(os.environ.get(name, '').strip() for name in _SETTINGS)
    return hmac.new(str(secret or '').encode(), values.encode(), hashlib.sha256).hexdigest()[:16]


def _ref(db):
    return db.collection(COLLECTION).document(DOCUMENT)


def read(db) -> dict:
    try:
        doc = _ref(db).get()
        return (doc.to_dict() or {}) if doc.exists else {}
    except Exception:
        logger.exception("Email trouble: could not be read")
        return {}


def after(ok: bool, db=None) -> None:
    """An email went out, or none of the services sent it."""
    try:
        if db is None:
            from models import db
        if db is None:
            return
        kept = read(db)
        if ok:
            if kept:
                _ref(db).delete()
                logger.info("Emails go out again (they had stopped since %s)", kept.get('since'))
            return
        refusing = sorted(getattr(_this_send, 'refused', ()))
        if not _none_can_send(refusing):
            return
        now = {'since': kept.get('since') or datetime.datetime.now(datetime.timezone.utc).isoformat(),
               'refused': refusing, 'settings': _settings_id()}
        if now != kept:
            _ref(db).set(now, merge=False)
            logger.error("EMAILS ARE NOT GOING OUT: %s", _why(refusing))
    except Exception:
        logger.exception("Email trouble: could not be kept")


def none_set_up() -> bool:
    """No email service is set up at all, so no email can go out (UPG-862). A
    practice copy shows the real portal's screens and sends nothing."""
    from services_institution import is_practice
    return not _services() and not is_practice()


def stopped(db) -> bool:
    """Can nobody be sent an email just now? No longer once a mail setting was
    changed or a service has room that didn't refuse: then it is tried again."""
    kept = read(db)
    try:
        return bool(kept) and kept.get('settings') == _settings_id() and _none_can_send(kept.get('refused') or ())
    except Exception:
        logger.exception("Email trouble: could not be checked")
        return False


def _why(refusing) -> str:
    said = [REFUSED[name] for name in (GMAIL, BREVO, RESEND, BACKUP) if name in refusing]
    return ', and '.join(said)


def notice(db) -> dict:
    """What the Super Admin reads: since when, why, and how to put it right; {} when emails go out."""
    kept = read(db)
    refusing = [name for name in (GMAIL, BREVO, RESEND, BACKUP) if name in (kept.get('refused') or ())]
    if not refusing:
        return {}
    first = refusing[0]     # one that works is enough: every email then goes out through it
    return {'since': kept.get('since'), 'why': _why(refusing), 'service': first, 'setting': SETTING[first],
            'sender': os.environ.get('MAIL_USER', '').strip() if first == GMAIL else ''}


def message(db) -> str:
    """"Forgot password", for every address alike: nothing is promised, and whom to ask."""
    from services_institution import profile
    try:
        support = profile(db).get('support_email') or ''
    except Exception:
        support = ''
    return f"{CANT_SEND}, or write to {support}." if support else f"{CANT_SEND}."
