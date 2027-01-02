"""
services_email_check.py — a self sign-up proves its email before it sees
anything tied to that address (UPG-522, QA Q-47, decision D-23).

Anyone could sign up with an address that was never theirs, for example a
team member's whose certificates were issued to that address. A self sign-up
now starts with `email_check_pending` set: the person can sign in, read the
public pages and fix their own profile, but registering, certificates and every
other page wait until they open the one-time link emailed to them. Accounts
made any other way (an organiser, the roster import, a registration's
set-password link) never carry the flag, so nothing changes for them.
"""
import datetime
import logging

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

logger = logging.getLogger(__name__)

SALT = 'sapthaevent-email-check'
MAX_AGE = 48 * 3600          # the link works for 48 hours
RESEND_GAP = 60              # one resend a minute

# What a signed-in account with an unconfirmed email may still open: the public
# pages (to read), the email check itself, logging out and its own profile.
ANY_METHOD = frozenset({'/logout', '/profile/update', '/profile/security', '/profile/avatar'})
ANY_METHOD_PREFIXES = ('/static/', '/verify_email', '/lang/')
READ_ONLY = frozenset({'/', '/events', '/open-events', '/calendar', '/results', '/clubs', '/login',
                       '/register', '/verify', '/favicon.ico', '/health', '/health/ready'})
READ_ONLY_PREFIXES = ('/event/', '/clubs/', '/results/', '/forms/register/')


def pending(user) -> bool:
    return bool(isinstance(user, dict) and user.get('email_check_pending'))


def is_open(path: str, method: str) -> bool:
    """May an account waiting on its email check open this page?"""
    if path in ANY_METHOD or path.startswith(ANY_METHOD_PREFIXES):
        return True
    return method in ('GET', 'HEAD') and (path in READ_ONLY or path.startswith(READ_ONLY_PREFIXES))


def _serializer():
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt=SALT)


def make_token(email: str, sent_at: str, onward: str = '') -> str:
    """Bound to the moment it was sent, so only the newest link works. `onward`
    is the page they signed up for, opened after it (UPG-828)."""
    return _serializer().dumps(dict({'e': email, 's': sent_at}, **({'n': onward} if onward else {})))


def page_after(token: str) -> str:
    """The page a good link leads on to, or ''. Signed, so nobody else can set it;
    the caller still opens only this site's own pages."""
    try:
        return str((_serializer().loads(token, max_age=MAX_AGE) or {}).get('n') or '')
    except BadSignature:
        return ''


def not_sent(user) -> bool:
    """Whether the last link never left the portal, so no page says it was sent (UPG-828)."""
    return bool(isinstance(user, dict) and user.get('email_check_not_sent'))


def read_token(token: str, db):
    """(email, '') when the link is good, else (None, 'expired' or 'invalid')."""
    try:
        data = _serializer().loads(token, max_age=MAX_AGE)
    except SignatureExpired:
        return None, 'expired'
    except BadSignature:
        return None, 'invalid'
    email = str((data or {}).get('e') or '').lower()
    doc = db.collection('users').document(email).get() if email else None
    user = (doc.to_dict() or {}) if doc is not None and doc.exists else {}
    if not user:
        return None, 'invalid'
    if not pending(user):
        return email, ''          # already confirmed: opening it again is harmless
    if str(user.get('email_check_sent_at') or '') != str(data.get('s') or ''):
        return None, 'replaced'   # a newer link was sent
    return email, ''


def send(db, email: str, name: str = '', onward: str = '') -> str:
    """Email a fresh link. Returns 'sent', 'wait' (one a minute), 'limit' or 'failed'.
    Sign-ups can't use up the emails kept for tickets and passwords (UPG-869)."""
    import services_email_quota as quota
    with quota.for_a_signup():
        return _send_link(db, email, name, onward)


def _send_link(db, email: str, name: str, onward: str) -> str:
    import services_email_quota as quota
    from utils_email import _base_url, _e, _html_wrapper, _log_link_without_mail, _send
    ref = db.collection('users').document(email)
    user = (ref.get().to_dict() or {})
    now = datetime.datetime.now(datetime.timezone.utc)
    last = str(user.get('email_check_sent_at') or '')
    try:
        if last and (now - datetime.datetime.fromisoformat(last)).total_seconds() < RESEND_GAP:
            return 'wait'
    except ValueError:
        pass
    if not quota.available():
        ref.update({'email_check_not_sent': True})
        return 'limit'
    sent_at = now.isoformat()
    ref.update({'email_check_sent_at': sent_at, 'email_check_not_sent': False})
    url = f"{_base_url()}/verify_email/{make_token(email, sent_at, onward)}"
    html = _html_wrapper(f"""
        <p style="color:#475569;">Hi <strong>{_e(name or user.get('name') or 'there')}</strong>,</p>
        <p style="color:#475569;">Please confirm that this is your email address, so you can register for
           events and see your certificates on SapthaEvent. The link works once, for 48 hours.</p>
        <p style="text-align:center;margin:24px 0;">
          <a href="{_e(url)}" style="background:#1a2557;color:#fff;padding:12px 32px;border-radius:8px;
             text-decoration:none;font-weight:700;display:inline-block;">Confirm my email</a>
        </p>
        <p style="color:#64748b;font-size:12px;">If the button doesn't work, copy this link into your browser:<br>
          <span style="word-break:break-all;color:#1a2557;">{_e(url)}</span></p>
        <p style="color:#64748b;font-size:12px;">Didn't sign up? Ignore this email: nothing happens without it.</p>
    """, "Confirm your email")
    _log_link_without_mail('email check', email, url)
    try:
        ok = _send(email, "Confirm your email for SapthaEvent", html)
    except Exception as exc:   # never fail a sign-up because mail is down
        logger.warning("Email check to %s failed: %s", email, exc)
        ok = False
    if not ok:
        ref.update({'email_check_not_sent': True})
    return 'sent' if ok else ('limit' if not quota.available() else 'failed')


def confirm(db, email: str) -> bool:
    """The address is proved. False when the account's USN went off it, because
    somebody else holds it by now (UPG-871)."""
    from services_accounts import usn_given_up
    gone = usn_given_up(db, email)
    db.collection('users').document(email).update({
        'email_check_pending': False, 'email_verified': True,
        'email_checked_at': datetime.datetime.now(datetime.timezone.utc).isoformat(), **gone,
    })
    return not gone
