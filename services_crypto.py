"""
services_crypto.py — personal data encrypted at rest (UPG-534).

    encrypt('9876543210')  -> 'enc:v1:gAAAAAB…'   (Fernet: AES-128-CBC + HMAC-SHA256)
    decrypt('enc:v1:…')    -> '9876543210'        (a value saved before encryption reads as it is)
    lookup_hash('123456789012') -> 'a3f1…'        (HMAC-SHA256: find or de-duplicate without decrypting)
    mask('123456789012')   -> '••••••••9012'

The key is DATA_ENCRYPTION_KEY (a Fernet key) when set. Otherwise it is
derived from SECRET_KEY with HKDF, so encryption works on every install with
no extra setting; setting DATA_ENCRYPTION_KEY separately means rotating
SECRET_KEY (which signs sessions) never makes stored data unreadable. Lookup
hashes use their own derived key, so a hash says nothing without the key.
"""
import base64
import hashlib
import hmac
import os
from functools import lru_cache

PREFIX = 'enc:v1:'


def _secret() -> bytes:
    value = os.environ.get('SECRET_KEY', '')
    if not value:
        try:
            from flask import current_app
            value = current_app.config.get('SECRET_KEY') or current_app.secret_key or ''
        except RuntimeError:
            value = ''
    if not value:   # outside a request: the app's own configured key
        try:
            from config import Config
            value = Config.SECRET_KEY or ''
        except Exception:
            value = ''
    if not value:
        raise RuntimeError('SECRET_KEY (or DATA_ENCRYPTION_KEY) is needed to encrypt personal data')
    return value.encode() if isinstance(value, str) else value


def _derive(info: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b'sapthaevent', info=info).derive(_secret())


@lru_cache(maxsize=4)
def _fernet(explicit: str, secret_fingerprint: str):
    from cryptography.fernet import Fernet
    key = explicit.encode() if explicit else base64.urlsafe_b64encode(_derive(b'pii-encryption-v1'))
    return Fernet(key)


def _cipher():
    """Encrypts with DATA_ENCRYPTION_KEY when set, else the SECRET_KEY-derived
    key. Decrypts with either, so setting DATA_ENCRYPTION_KEY after data was
    stored never makes it unreadable."""
    explicit = os.environ.get('DATA_ENCRYPTION_KEY', '').strip()
    try:
        derived = _fernet('', hashlib.sha256(_secret()).hexdigest())
    except RuntimeError:
        if not explicit:
            raise
        derived = None
    if not explicit:
        return derived
    from cryptography.fernet import MultiFernet
    return MultiFernet([k for k in (_fernet(explicit, ''), derived) if k is not None])


def encrypt(value) -> str:
    """The value encrypted for storage; '' and None stay as they are."""
    if value is None or value == '':
        return value
    text = str(value)
    if text.startswith(PREFIX):
        return text
    return PREFIX + _cipher().encrypt(text.encode()).decode()


def decrypt(value) -> str:
    """The stored value as text. A value saved before encryption reads as it
    is; one that can't be decrypted (a wrong key) reads as ''."""
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    from cryptography.fernet import InvalidToken
    try:
        return _cipher().decrypt(value[len(PREFIX):].encode()).decode()
    except InvalidToken:
        return ''


def is_encrypted(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def lookup_hash(value, kind: str = 'generic') -> str:
    """A keyed hash to find or de-duplicate a value without decrypting it."""
    text = ''.join(str(value or '').split()).upper()
    key = _derive(b'pii-lookup-v1:' + kind.encode())
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def mask(value, keep: int = 4) -> str:
    text = str(decrypt(value) or '')
    if len(text) <= keep:
        return text
    return '•' * (len(text) - keep) + text[-keep:]


# ── Sensitive form answers (UPG-534) ────────────────────────────────────────
# Health notes, emergency contacts and dates of birth are encrypted wherever
# answers are stored (registrations' form_answers, form_submissions' answers).
# The database layer encrypts them on write and decrypts them on read
# (db_adapter), so every screen and export reads them as before while a copy
# of the database, a backup or a stray SQL query shows only ciphertext.
import re as _re

SENSITIVE_ANSWER = _re.compile(r'allerg|medical|health|emergency|guardian|birth|(^|_)dob(_|$)|blood|disab',
                               _re.IGNORECASE)
ANSWER_KEYS = ('form_answers', 'answers')
ANSWER_COLLECTIONS = ('registrations', 'form_submissions', 'waitlists')


def _each_answers(collection: str, data: dict, fn) -> dict:
    if collection not in ANSWER_COLLECTIONS or not isinstance(data, dict):
        return data
    # a waiting list entry keeps the whole registration, answers and all (UPG-855)
    if collection == 'waitlists' and isinstance(data.get('reg_data'), dict):
        data = dict(data, reg_data=_each_answers('registrations', data['reg_data'], fn))
    if not any(isinstance(data.get(k), dict) for k in ANSWER_KEYS):
        return data
    out = dict(data)
    for key in ANSWER_KEYS:
        answers = out.get(key)
        if isinstance(answers, dict):
            out[key] = {k: (fn(v) if SENSITIVE_ANSWER.search(str(k)) and isinstance(v, str) else v)
                        for k, v in answers.items()}
    return out


def protect_answers(collection: str, data: dict) -> dict:
    """Sensitive answers encrypted, for writing. Never blocks a write: with no
    key available they are stored as given."""
    try:
        return _each_answers(collection, data, encrypt)
    except RuntimeError:
        return data


def reveal_answers(collection: str, data: dict) -> dict:
    """Sensitive answers decrypted, for reading."""
    try:
        return _each_answers(collection, data, decrypt)
    except RuntimeError:
        return data
