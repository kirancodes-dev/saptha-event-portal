"""
services_api_code.py — an emailed one-time code for API logins with admin
rights (UPG-512, decision D-15, owner's choice on 2026-12-17).

The web login asks a Super Admin for the master key; the API used to hand out
tokens on a password alone. Now a correct password for an admin account gets
a challenge and a six-digit code emailed to the account; POST the two to
/api/v1/auth/login/code for the tokens. Only the newest code works, for ten
minutes and five tries. The code is stored hashed.
"""
import datetime
import hmac
import logging
import secrets

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

logger = logging.getLogger(__name__)

SALT = 'sapthaevent-api-code'
MAX_AGE = 10 * 60
MAX_TRIES = 5
ROLES = frozenset({'SuperAdmin', 'Admin'})


def needed(role: str) -> bool:
    return role in ROLES


def _serializer():
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt=SALT)


def start(db, email: str, name: str = '') -> tuple:
    """Email a fresh code. Returns (challenge, 'sent' / 'limit' / 'failed')."""
    import services_email_quota as quota
    from utils_email import _e, _html_wrapper, _send
    code = f"{secrets.randbelow(1_000_000):06d}"
    nonce = secrets.token_urlsafe(12)
    db.collection('users').document(email).update({
        'api_code_hash': generate_password_hash(code, method='pbkdf2:sha256'),
        'api_code_nonce': nonce,
        'api_code_tries': 0,
        'api_code_sent_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    })
    challenge = _serializer().dumps({'e': email, 'n': nonce})
    if not quota.available():
        return challenge, 'limit'
    html = _html_wrapper(f"""
        <p style="color:#475569;">Hi <strong>{_e(name or 'there')}</strong>,</p>
        <p style="color:#475569;">Your SapthaEvent API login code is:</p>
        <p style="text-align:center;font-size:28px;letter-spacing:6px;font-weight:700;color:#1a2557;">{code}</p>
        <p style="color:#64748b;font-size:12px;">It works once, for 10 minutes. If you didn't just log in
           to the SapthaEvent API, someone has your password: change it now.</p>
    """, "Your API login code")
    try:
        ok = _send(email, "Your SapthaEvent API login code", html)
    except Exception as exc:
        logger.warning("API login code to %s failed: %s", email, exc)
        ok = False
    return challenge, ('sent' if ok else 'failed')


def finish(db, challenge: str, code: str) -> tuple:
    """(email, '') for a good code, else (None, 'expired' / 'invalid' / 'wrong_code' / 'too_many_tries')."""
    try:
        data = _serializer().loads(challenge or '', max_age=MAX_AGE)
    except SignatureExpired:
        return None, 'expired'
    except BadSignature:
        return None, 'invalid'
    email = str((data or {}).get('e') or '').lower()
    ref = db.collection('users').document(email) if email else None
    doc = ref.get() if ref is not None else None
    user = (doc.to_dict() or {}) if doc is not None and doc.exists else {}
    stored = str(user.get('api_code_hash') or '')
    if not stored or not hmac.compare_digest(str(user.get('api_code_nonce') or ''), str(data.get('n') or '')):
        return None, 'invalid'        # used already, or a newer code was sent
    tries = int(user.get('api_code_tries') or 0)
    if tries >= MAX_TRIES:
        return None, 'too_many_tries'
    if not check_password_hash(stored, str(code or '').strip()):
        ref.update({'api_code_tries': tries + 1})
        return None, ('too_many_tries' if tries + 1 >= MAX_TRIES else 'wrong_code')
    ref.update({'api_code_hash': '', 'api_code_nonce': '', 'api_code_tries': 0})
    return email, ''
