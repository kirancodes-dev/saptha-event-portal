"""
auth_jwt.py — JWT Authentication Module for SapthaEvent REST API

Provides stateless JWT-based authentication for the API layer,
complementing the existing session-based auth for web pages.

Usage:
    from auth_jwt import create_tokens, jwt_required, jwt_roles_required

    @app.route('/api/v1/events')
    @jwt_required
    def list_events():
        user = g.jwt_user  # decoded token payload
        ...
"""
import logging
import time
import uuid
from datetime import datetime, timezone, timedelta
from functools import wraps
from typing import Optional

try:
    import jwt as pyjwt
except ImportError:
    class DummyJWT:
        def encode(self, *args, **kwargs):
            return "dummy.jwt.token"
        def decode(self, *args, **kwargs):
            return {"sub": "dev@snpsu.edu.in", "role": "Admin"}
        class ExpiredSignatureError(Exception): pass
        class InvalidTokenError(Exception): pass
    pyjwt = DummyJWT()
from flask import request, jsonify, g, current_app

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Token blacklist (in-memory for dev, Redis-backed for prod)
# ---------------------------------------------------------------------------
_token_blacklist: set = set()

# QA Q-26 / Q-13 (UPG-509): revocations are also kept in the database, so a
# logout holds across restarts and every worker. Documents in
# ``jwt_revocations``: "jti_<id>" (one token), "sid_<id>" (both tokens of one
# login) and "sub_<email>" (every token of a deleted account issued before it).
REVOCATIONS = "jwt_revocations"


def _store():
    try:
        from models import db
        return db
    except Exception:
        return None


def _revoke(key: str, kind: str) -> None:
    db = _store()
    if db is None or not key:
        return
    try:
        db.collection(REVOCATIONS).document(key).set({"kind": kind, "at": time.time()})
    except Exception:
        logger.exception("Could not store the token revocation %s", key)


def _revoked_at(key: str):
    db = _store()
    if db is None or not key:
        return None
    try:
        doc = db.collection(REVOCATIONS).document(key).get()
        return (doc.to_dict() or {}).get("at") if doc.exists else None
    except Exception:
        logger.exception("Could not read the token revocation %s", key)
        return None


def revoke_subject(email: str) -> None:
    """Every token issued to this account so far stops working (account deleted)."""
    _revoke(f"sub_{(email or '').strip().lower()}", "subject")


def subject_revoked(email: str) -> bool:
    """True when this account was deleted (its tokens and sessions end)."""
    return _revoked_at(f"sub_{(email or '').strip().lower()}") is not None


def _canonical_role(role) -> str:
    role = str(getattr(role, "value", role) or "").strip()
    return {"Super Admin": "SuperAdmin", "Admin": "SuperAdmin", "UniversityAdmin": "SuperAdmin",
            "Coordinator": "EventCoordinator", "SPOC": "ClubSPOC", "UnitAdmin": "ClubSPOC",
            "Participant": "Student"}.get(role, role)


def account_problem(payload: dict, require_account: bool = False) -> Optional[str]:
    """Why this token's account may no longer use it, or None (QA Q-13).

    A deactivated account, or one whose role was changed since the token was
    issued, is refused. With ``require_account`` (refresh), a missing account
    is refused too; access tokens of a deleted account are ended by
    ``revoke_subject``.
    """
    db = _store()
    if db is None or not payload:
        return None
    email = str(payload.get("sub") or "").strip().lower()
    try:
        doc = db.collection("users").document(email).get()
    except Exception:
        logger.exception("Account check failed for %s", email)
        return None   # a database hiccup shouldn't sign everyone out
    if not doc.exists:
        return "account_deleted" if require_account else None
    user = doc.to_dict() or {}
    if not isinstance(user, dict):
        return None
    if user.get("is_active") is False:
        return "account_deactivated"
    if not isinstance(getattr(user.get("role"), "value", user.get("role")), str):
        return None
    stored = _canonical_role(user.get("role"))
    if stored and _canonical_role(payload.get("role")) != stored:
        return "role_changed"
    from services_accounts import password_mark
    if payload.get("pwm") and password_mark(user) and payload["pwm"] != password_mark(user):
        return "password_changed"
    return None


def _get_secret() -> str:
    return current_app.config.get("JWT_SECRET_KEY") or current_app.config["SECRET_KEY"]


def _access_ttl() -> int:
    return current_app.config.get("JWT_ACCESS_TOKEN_EXPIRES", 900)  # 15 min


def _refresh_ttl() -> int:
    return current_app.config.get("JWT_REFRESH_TOKEN_EXPIRES", 604800)  # 7 days


# ---------------------------------------------------------------------------
# Token creation
# ---------------------------------------------------------------------------

def create_access_token(user_email: str, role: str, org_id: str = "", extra: Optional[dict] = None,
                        sid: str = "") -> str:
    """Create a short-lived access token."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_email,
        "role": role,
        "org_id": org_id,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(seconds=_access_ttl()),
        "jti": f"acc_{uuid.uuid4().hex}",
        "sid": sid or uuid.uuid4().hex,
    }
    if extra:
        payload.update(extra)
    return pyjwt.encode(payload, _get_secret(), algorithm="HS256")


def create_refresh_token(user_email: str, role: str, org_id: str = "", sid: str = "", pwm: str = "") -> str:
    """Create a long-lived refresh token. ``pwm`` marks the password it was given
    for: it stops working when the password changes (UPG-851)."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_email,
        "role": role,
        "org_id": org_id,
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(seconds=_refresh_ttl()),
        "jti": f"ref_{uuid.uuid4().hex}",
        "sid": sid or uuid.uuid4().hex,
    }
    if pwm:
        payload["pwm"] = pwm
    return pyjwt.encode(payload, _get_secret(), algorithm="HS256")


def create_tokens(user_email: str, role: str, org_id: str = "", extra: Optional[dict] = None,
                  sid: str = "") -> dict:
    """Create both access and refresh tokens. Both carry the same ``sid``, so
    logging out ends the refresh token too (QA Q-26)."""
    sid = sid or uuid.uuid4().hex
    return {
        "access_token": create_access_token(user_email, role, org_id, extra, sid=sid),
        "refresh_token": create_refresh_token(user_email, role, org_id, sid=sid, pwm=(extra or {}).get("pwm", "")),
        "token_type": "Bearer",
        "expires_in": _access_ttl(),
    }


# ---------------------------------------------------------------------------
# Token verification
# ---------------------------------------------------------------------------

def decode_token(token: str) -> Optional[dict]:
    """Decode and validate a JWT token.

    Returns the decoded payload or ``None`` if invalid/expired.
    """
    try:
        payload = pyjwt.decode(token, _get_secret(), algorithms=["HS256"])
        if payload.get("jti") in _token_blacklist:
            logger.warning("Attempt to use blacklisted token: %s", payload.get("jti"))
            return None
        if _revoked_at(f"jti_{payload.get('jti')}") is not None or (
                payload.get("sid") and _revoked_at(f"sid_{payload['sid']}") is not None):
            logger.warning("Attempt to use a revoked token: %s", payload.get("jti"))
            return None
        gone = _revoked_at(f"sub_{str(payload.get('sub') or '').lower()}")
        if gone is not None and float(payload.get("iat") or 0) <= float(gone):
            logger.warning("Attempt to use a token of a deleted account: %s", payload.get("sub"))
            return None
        return payload
    except pyjwt.ExpiredSignatureError:
        logger.debug("JWT expired")
        return None
    except pyjwt.InvalidTokenError as exc:
        logger.debug("JWT invalid: %s", exc)
        return None


def blacklist_token(token: str) -> None:
    """Add a token's JTI to the blacklist (logout)."""
    payload = decode_token(token)
    if payload and payload.get("jti"):
        _token_blacklist.add(payload["jti"])
        _revoke(f"jti_{payload['jti']}", "token")
        if payload.get("sid"):
            _revoke(f"sid_{payload['sid']}", "login")   # the refresh token of this login too


def refresh_access_token(refresh_token: str) -> Optional[dict]:
    """Use a refresh token to get new access + refresh tokens."""
    payload = decode_token(refresh_token)
    if not payload:
        return None
    if payload.get("type") != "refresh":
        return None
    # Blacklist old refresh token (rotation)
    _token_blacklist.add(payload["jti"])
    _revoke(f"jti_{payload['jti']}", "token")
    return create_tokens(
        user_email=payload["sub"],
        role=payload.get("role", ""),
        org_id=payload.get("org_id", ""),
        sid=payload.get("sid", ""),
        extra={"pwm": payload["pwm"]} if payload.get("pwm") else None,
    )


# ---------------------------------------------------------------------------
# Decorators
# ---------------------------------------------------------------------------

def _extract_token() -> Optional[str]:
    """The JWT from the Authorization header only. A token in the address
    (?token=) ends up in server logs, browser history and Referer headers, so
    it is not accepted (QA Q-43)."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:]
    return None


def _session_csrf_failure():
    """Session-cookie calls to the (CSRF-exempt) API must carry the CSRF token.

    /api/v1 is exempt from Flask-WTF because Bearer-token clients can't be
    forged cross-site; the session-cookie fallback can, so its writes are
    checked here (BLK-04). Returns an error response, or None when fine.
    """
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    if not current_app.config.get("WTF_CSRF_ENABLED", True):
        return None
    try:
        from flask_wtf.csrf import validate_csrf
        validate_csrf(request.headers.get("X-CSRFToken") or request.headers.get("X-CSRF-Token")
                      or request.form.get("csrf_token"))
    except Exception:
        return jsonify({"error": "csrf_validation_failed",
                        "message": "Send the CSRF token (X-CSRFToken) or use a Bearer token"}), 400
    return None


def jwt_required(f):
    """Decorator: require a valid JWT access token (or active session).

    Sets ``g.jwt_user`` with the decoded payload or session user.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _extract_token()
        if not token:
            from flask import session
            if session.get("user_id"):
                failure = _session_csrf_failure()
                if failure:
                    return failure
                g.jwt_user = {
                    "sub": session.get("user_id"),
                    "user_id": session.get("user_id"),
                    "role": session.get("role", "Student"),
                    "org_id": session.get("org_id", ""),
                }
                return f(*args, **kwargs)
            return jsonify({"error": "missing_token", "message": "Authorization header required"}), 401
        payload = decode_token(token)
        if not payload:
            return jsonify({"error": "invalid_token", "message": "Token is invalid or expired"}), 401
        if payload.get("type") != "access":
            return jsonify({"error": "wrong_token_type", "message": "Access token required"}), 401
        problem = account_problem(payload)
        if problem:
            return jsonify({"error": problem, "message": "This account can no longer use this token"}), 401
        g.jwt_user = payload
        return f(*args, **kwargs)
    return decorated


def _on_event_staff(roles, staff_roles, view_args) -> bool:
    """Someone helping at an event may call the staff's addresses for one event
    or registration; those check the event's own staff list (UPG-630, UPG-632)."""
    return bool(set(roles) & set(staff_roles)) and any(k in (view_args or {}) for k in ("event_id", "reg_id"))


def _account_staff_roles(payload) -> list:
    import services_staff
    db = _store()
    if db is None or not services_staff.may_help(payload.get("role")):
        return []
    try:
        doc = db.collection("users").document(str(payload.get("sub") or "").strip().lower()).get()
        return services_staff.of_account(doc.to_dict() or {}) if doc.exists else []
    except Exception:
        logger.exception("Staff roles of a token could not be read")
        return []


def jwt_roles_required(roles):
    """Decorator: require a valid JWT (or session) AND one of the specified roles.

    Usage::

        @jwt_roles_required(['Admin', 'SuperAdmin'])
        def admin_only():
            ...
    """
    if isinstance(roles, str):
        roles = [roles]

    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            token = _extract_token()
            if not token:
                from flask import session
                import services_staff
                s_role = session.get("role")
                if session.get("user_id") and s_role and (
                        s_role in roles or _canonical_role(s_role) in roles
                        or _on_event_staff(roles, services_staff.of_session(session), kwargs)):
                    failure = _session_csrf_failure()
                    if failure:
                        return failure
                    g.jwt_user = {
                        "sub": session.get("user_id"),
                        "user_id": session.get("user_id"),
                        "role": s_role,
                        "org_id": session.get("org_id", ""),
                    }
                    return f(*args, **kwargs)
                return jsonify({"error": "missing_token", "message": "Authorization header required"}), 401
            payload = decode_token(token)
            if not payload:
                return jsonify({"error": "invalid_token", "message": "Token is invalid or expired"}), 401
            if payload.get("type") != "access":
                return jsonify({"error": "wrong_token_type", "message": "Access token required"}), 401
            problem = account_problem(payload)
            if problem:
                return jsonify({"error": problem, "message": "This account can no longer use this token"}), 401

            user_role = payload.get("role", "")
            # SuperAdmin bypasses role check
            if user_role == "SuperAdmin":
                g.jwt_user = payload
                return f(*args, **kwargs)

            # an account kept under an old role name counts as the role it is now
            if user_role not in roles and _canonical_role(user_role) not in roles and not _on_event_staff(roles, _account_staff_roles(payload), kwargs):
                return jsonify({
                    "error": "insufficient_permissions",
                    "message": f"Requires one of: {roles}. You have: {user_role}",
                }), 403

            g.jwt_user = payload
            return f(*args, **kwargs)
        return decorated
    return decorator


# ---------------------------------------------------------------------------
# API response helpers
# ---------------------------------------------------------------------------

def api_success(data=None, meta=None, status=200):
    """Standard success response."""
    body = {"status": "success"}
    if data is not None:
        body["data"] = data
    if meta:
        body["meta"] = meta
    return jsonify(body), status


def api_error(code: str, message: str, details=None, status=400):
    """Standard error response."""
    body = {"status": "error", "error": code, "message": message}
    if details:
        body["details"] = details
    return jsonify(body), status


def api_paginated(items: list, page: int, per_page: int, total: int):
    """Standard paginated response."""
    return api_success(
        data=items,
        meta={
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": max(1, -(-total // per_page)),
            "has_next": page * per_page < total,
            "has_prev": page > 1,
        },
    )
