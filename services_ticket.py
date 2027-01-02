"""
services_ticket.py — Universal Multi-Tier Ticketing Engine for SapthaEvent

Features:
- Multi-tier ticket issuing (General, VIP, Speaker, Judge, Student, etc.).
- HMAC-SHA256 signed QR ticket tokens with timestamp, nonce, and anti-tamper verification.
- Anti-replay and double-entry protection.
- Offline-compatible cryptographic validation.
- Digital ticket wallet metadata generation.
"""

import hmac
import hashlib
import json
import base64
import secrets
import time
import uuid
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from utils_qr import generate_qr_base64
from services_payment_state import is_paid, status as status_of


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_signing_key() -> bytes:
    """The key tickets are signed with: the app's own secret. With none set,
    signing stops; a key written in the code could be used by anyone (UPG-290)."""
    from flask import current_app, has_app_context
    secret = (os.environ.get("SECRET_KEY") or os.environ.get("JWT_SECRET_KEY")
              or (current_app.config.get("SECRET_KEY") if has_app_context() else ""))
    if not secret:
        raise RuntimeError("SECRET_KEY must be set: tickets can't be signed without it.")
    return secret.encode("utf-8")


class TicketService:
    """
    Core ticketing engine managing ticket lifecycles, cryptographic signatures,
    and fraud-proof gate check-ins.
    """

    DEFAULT_TIERS = ["General", "VIP", "Speaker", "Judge", "Student"]

    # ------------------------------------------------------------------
    # Cryptographic Token Signing & Verification
    # ------------------------------------------------------------------

    @staticmethod
    def generate_signed_qr_token(
        *,
        ticket_id: str,
        registration_id: str,
        event_id: str,
        tier: str,
        lead_name: str,
        secret_key: Optional[bytes] = None,
        ticket_gen: int = 0,
    ) -> str:
        """
        Generate a tamper-proof HMAC-SHA256 signed token.
        Token format: <base64url_payload>.<signature_hex>
        `ticket_gen`: how often the registration changed hands (UPG-161).
        """
        key = secret_key or _get_signing_key()
        nonce = uuid.uuid4().hex[:12]
        timestamp = int(time.time())

        payload = {
            "tid": ticket_id,
            "rid": registration_id,
            "eid": event_id,
            "tier": tier,
            "name": lead_name,
            "ts": timestamp,
            "nonce": nonce,
        }
        if ticket_gen:
            payload["gen"] = int(ticket_gen)

        payload_bytes = json.dumps(payload, separators=(',', ':'), sort_keys=True).encode("utf-8")
        payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("utf-8").rstrip("=")

        sig = hmac.new(key, payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{payload_b64}.{sig}"

    @staticmethod
    def verify_signed_qr_token(
        token: str,
        *,
        max_age_seconds: Optional[int] = None,
        secret_key: Optional[bytes] = None,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """
        Verify an HMAC-SHA256 signed ticket token.
        Returns: (is_valid, message, payload)
        """
        if not token or "." not in token:
            return False, "Malformed ticket token format", None

        parts = token.split(".")
        if len(parts) != 2:
            return False, "Invalid token structure", None

        payload_b64, signature = parts
        key = secret_key or _get_signing_key()

        expected_sig = hmac.new(key, payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()

        # Constant-time comparison to prevent timing attacks
        if not hmac.compare_digest(signature, expected_sig):
            return False, "Cryptographic signature mismatch (tampered token)", None

        # Decode payload
        try:
            padded_b64 = payload_b64 + "=" * (-len(payload_b64) % 4)
            payload_bytes = base64.urlsafe_b64decode(padded_b64)
            payload = json.loads(payload_bytes.decode("utf-8"))
        except Exception as e:
            return False, f"Failed to decode token payload: {e}", None

        # Validate timestamp expiration if configured
        if max_age_seconds is not None:
            ts = payload.get("ts", 0)
            if time.time() - ts > max_age_seconds:
                return False, "Ticket QR token has expired", payload

        return True, "Token valid", payload

    @classmethod
    def verify_qr_token(cls, token: str, event_id: Optional[str] = None) -> Tuple[bool, str]:
        """Convenience wrapper to verify ticket token and validate matching event."""
        valid, msg, payload = cls.verify_signed_qr_token(token)
        if not valid:
            return False, msg
        if event_id and payload and payload.get("eid") != event_id:
            return False, "Wrong event ticket"
        return True, payload.get("rid", "")

    # ------------------------------------------------------------------
    # Ticket Issuance
    # ------------------------------------------------------------------

    # No 0/O or 1/I: the code is read out and typed in
    CODE_LETTERS = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"

    @classmethod
    def new_code(cls, event_id: str) -> str:
        """A ticket code nobody can guess: whoever has it may open the ticket's
        pass without signing in, and six characters could be tried out (UPG-768)."""
        return f"TKT-{event_id[:8].upper()}-" + "".join(secrets.choice(cls.CODE_LETTERS) for _ in range(10))

    @classmethod
    def free_code(cls, db, event_id: str) -> str:
        """A code no other ticket has; the database refuses a second one."""
        for _ in range(5):
            code = cls.new_code(event_id)
            if not list(db.collection("tickets").where("ticket_code", "==", code).limit(1).stream()):
                return code
        raise RuntimeError("no free ticket code after 5 tries")

    @classmethod
    def move_to_new_holder(cls, db, registration_id: str, reg: Dict[str, Any]) -> None:
        """After a transfer the registration's ticket belongs to the new holder,
        with a new code and QR; what the earlier holder kept opens nothing (UPG-189).
        `reg` is the registration as it is after the transfer."""
        for doc in list(db.collection("tickets").where("registration_id", "==", registration_id).stream()):
            ticket = doc.to_dict() or {}
            event_id = str(reg.get("event_id") or ticket.get("event_id") or "")
            token = cls.generate_signed_qr_token(
                ticket_id=doc.id, registration_id=registration_id, event_id=event_id,
                tier=ticket.get("ticket_type") or "General", lead_name=reg.get("lead_name") or "",
                ticket_gen=int(reg.get("ticket_gen") or 0))
            code = cls.free_code(db, event_id)
            db.collection("tickets").document(doc.id).update({
                "user_email": (reg.get("lead_email") or "").strip().lower(), "lead_name": reg.get("lead_name") or "",
                "ticket_code": code, "signed_token": token, "qr_token": token,
                "qr_token_hash": hashlib.sha256(token.encode("utf-8")).hexdigest()})
            if reg.get("ticket_id") in (None, "", doc.id):
                db.collection("registrations").document(registration_id).update(
                    {"ticket_code": code, "signed_token": token})

    @staticmethod
    def refusal(db, ticket: Dict[str, Any], payload: Optional[Dict[str, Any]]) -> Optional[str]:
        """Why this scanned ticket lets nobody in, in the words every other scanner
        uses; None when it does."""
        from routes_ticket import TRANSFERRED_MESSAGE, token_is_current
        reg_id = str(ticket.get("registration_id") or "")
        doc = db.collection("registrations").document(reg_id).get() if reg_id else None
        if doc is None or not doc.exists:
            return None
        reg = doc.to_dict() or {}
        if payload is not None and not token_is_current(reg, payload):
            return TRANSFERRED_MESSAGE   # passed on to somebody else (UPG-189)
        import services_entry
        if services_entry.inactive(reg):
            return services_entry.refusal(reg)   # cancelled or refunded (UPG-853)
        event_doc = db.collection("events").document(str(ticket.get("event_id") or "")).get()
        if event_doc.exists and not services_entry.may_enter(event_doc.to_dict() or {}, reg):
            return services_entry.REFUSED
        return None

    @classmethod
    def issue_ticket(
        cls,
        db,
        *,
        event_id: str,
        registration_id: Optional[str] = None,
        user_email: Optional[str] = None,
        user_id: Optional[str] = None,
        lead_name: Optional[str] = None,
        ticket_type: str = "General",
        price: float = 0.0,
        gate_assignment: str = "Gate 1",
        seat_assignment: Optional[str] = None,
        seat_info: Optional[Dict[str, Any]] = None,
        ticket_gen: int = 0,
    ) -> Dict[str, Any]:
        """
        Generate and persist a multi-tier ticket with signed QR code.
        """
        user_email = user_email or user_id or "attendee@event.org"
        registration_id = registration_id or f"reg-{uuid.uuid4().hex[:8]}"
        lead_name = lead_name or user_email.split("@")[0].capitalize()

        if seat_info and not seat_assignment:
            seat_assignment = f"{seat_info.get('hall', '')} {seat_info.get('row', '')}-{seat_info.get('seat', '')}".strip()

        ticket_id = f"tkt_{uuid.uuid4().hex[:12]}"
        ticket_code = cls.free_code(db, event_id)

        # Generate HMAC-SHA256 signed token
        signed_token = cls.generate_signed_qr_token(
            ticket_id=ticket_id,
            registration_id=registration_id,
            event_id=event_id,
            tier=ticket_type,
            lead_name=lead_name,
            ticket_gen=ticket_gen,
        )

        qr_token_hash = hashlib.sha256(signed_token.encode("utf-8")).hexdigest()

        now_str = _utcnow_iso()
        ticket_data = {
            "id": ticket_id,
            "ticket_id": ticket_id,
            "event_id": event_id,
            "registration_id": registration_id,
            "user_email": user_email.strip().lower(),
            "lead_name": lead_name,
            "ticket_type": ticket_type,
            "ticket_code": ticket_code,
            "signed_token": signed_token,
            "qr_token": signed_token,
            "qr_token_hash": qr_token_hash,
            "gate_assignment": gate_assignment,
            "seat_assignment": seat_assignment or "General Open",
            "price": price,
            "status": "active",
            "checked_in": False,
            "checked_in_at": None,
            "created_at": now_str,
        }


        # Persist to database
        db.collection("tickets").document(ticket_id).set(ticket_data)

        # Update registration with ticket code and status
        try:
            db.collection("registrations").document(registration_id).set({
                "ticket_id": ticket_id,
                "ticket_code": ticket_code,
                "ticket_type": ticket_type,
                "signed_token": signed_token,
            }, merge=True)
        except Exception:
            pass

        return ticket_data

    # ------------------------------------------------------------------
    # Ticket Check-In & Anti-Replay Verification
    # ------------------------------------------------------------------

    @classmethod
    def checkin_ticket(
        cls,
        db,
        token_or_ticket_id: str,
        *,
        actor_id: str = "scanner_guard",
        event_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Verify and check in a ticket token or ticket ID.
        Guarantees anti-replay protection. With `event_id`, a ticket for any
        other event is refused (a scanner set up for one event).
        """
        token_or_ticket_id = token_or_ticket_id.strip()

        ticket_doc = None
        ticket_data = None
        payload = None
        verified_offline = False

        # If it looks like a signed token (<b64>.<sig>)
        if "." in token_or_ticket_id:
            is_valid, msg, payload = cls.verify_signed_qr_token(token_or_ticket_id)
            if not is_valid:
                return {
                    "status": "invalid",
                    "message": msg,
                    "ticket": None,
                }
            ticket_id = payload["tid"]
            verified_offline = True
        else:
            ticket_id = token_or_ticket_id

        # Lookup ticket in database
        try:
            doc = db.collection("tickets").document(ticket_id).get()
            if doc.exists:
                ticket_doc = doc
                ticket_data = doc.to_dict()
                ticket_data["id"] = doc.id
        except Exception:
            pass

        # Fallback query by ticket_code or signed_token if not found by ID
        if not ticket_data:
            try:
                for doc in db.collection("tickets").where("ticket_code", "==", token_or_ticket_id).limit(1).stream():
                    ticket_data = doc.to_dict()
                    ticket_data["id"] = doc.id
                    break
            except Exception:
                pass

        if event_id:
            ticket_event = (ticket_data or {}).get("event_id") or (payload.get("eid") if verified_offline else None)
            if ticket_event != event_id:
                return {
                    "status": "invalid",
                    "message": "This ticket is for another event",
                    "ticket": None,
                }

        if not ticket_data:
            if verified_offline:
                # Cryptographically authentic token but DB record missing
                now_str = _utcnow_iso()
                return {
                    "status": "success",
                    "message": "Entry granted (Cryptographically Verified Offline)",
                    "ticket": {
                        "ticket_id": payload.get("tid"),
                        "lead_name": payload.get("name"),
                        "ticket_type": payload.get("tier"),
                        "event_id": payload.get("eid"),
                        "checked_in_at": now_str,
                    },
                }
            return {
                "status": "invalid",
                "message": "Ticket record not found",
                "ticket": None,
            }

        # Check anti-replay / already checked in
        if ticket_data.get("status") == "checked_in" or ticket_data.get("checked_in"):
            return {
                "status": "already_used",
                "message": f"Ticket already checked in at {ticket_data.get('checked_in_at')}",
                "ticket": ticket_data,
            }

        if ticket_data.get("status") == "cancelled":
            return {
                "status": "invalid",
                "message": "Ticket has been cancelled or refunded",
                "ticket": ticket_data,
            }

        refused = cls.refusal(db, ticket_data, payload)
        if refused:
            return {"status": "invalid", "message": refused, "ticket": ticket_data}

        # Check registration payment status
        reg_id = ticket_data.get("registration_id")
        if reg_id:
            try:
                reg_doc = db.collection("registrations").document(reg_id).get()
                if reg_doc.exists:
                    reg_info = reg_doc.to_dict()
                    fee = float(reg_info.get("fee", 0.0) or 0.0)
                    if fee > 0 and not is_paid(reg_info) and status_of(reg_info) not in ("exempt", "free"):
                        return {
                            "status": "unpaid",
                            "message": "Payment pending — entry cannot be granted",
                            "ticket": ticket_data,
                        }
            except Exception:
                pass

        # Perform check-in
        now_str = _utcnow_iso()
        updates = {
            "status": "checked_in",
            "checked_in": True,
            "checked_in_at": now_str,
            "checked_in_by": actor_id,
        }
        db.collection("tickets").document(ticket_data["id"]).set(updates, merge=True)
        ticket_data.update(updates)

        # Sync registration attendance
        if reg_id:
            try:
                db.collection("registrations").document(reg_id).set({
                    "attendance": "Present",
                    "status": "checked_in",
                    "checked_in": True,
                    "checked_in_at": now_str,
                    "checked_in_by": actor_id,
                }, merge=True)
            except Exception:
                pass

        return {
            "status": "success",
            "message": "Entry granted! Check-in verified.",
            "ticket": ticket_data,
        }

    @classmethod
    def record_checkin(
        cls,
        db,
        *,
        event_id: Optional[str] = None,
        ticket_id: str,
        scanned_by: str = "scanner_guard",
    ) -> Dict[str, Any]:
        """Check in ticket by ticket_id or token with success flag."""
        res = cls.checkin_ticket(db, ticket_id, actor_id=scanned_by)
        is_ok = res.get("status") in ("success", "checked_in")
        res["success"] = is_ok
        res["status"] = "checked_in" if is_ok else res.get("status")
        return res

    @classmethod
    def sync_offline_checkins(
        cls,
        db,
        event_id: str,
        scans: list,
        actor_id: str = "offline_scanner"
    ) -> Dict[str, Any]:
        """Process batch of offline scans with earliest timestamp wins conflict resolution."""
        synced = []
        duplicates = []
        errors = []
        sorted_scans = sorted(scans, key=lambda x: x.get("timestamp") or x.get("scanned_at") or "")
        for item in sorted_scans:
            token_or_id = item.get("ticket_id") or item.get("token_or_id") or item.get("ticket_code") or ""
            if not token_or_id:
                continue
            res = cls.checkin_ticket(db, token_or_id, actor_id=item.get("device_id") or actor_id)
            if res.get("status") in ("success", "checked_in"):
                synced.append(token_or_id)
            elif res.get("status") == "already_used":
                duplicates.append(token_or_id)
            else:
                errors.append(token_or_id)

        return {
            "success": True,
            "synced_count": len(synced),
            "duplicates_count": len(duplicates),
            "errors_count": len(errors),
            "synced": synced,
            "duplicates": duplicates
        }

    # ------------------------------------------------------------------
    # Digital Wallet Pass Details
    # ------------------------------------------------------------------

    @classmethod
    def get_wallet_pass(cls, db, ticket_id_or_code: str) -> Optional[Dict[str, Any]]:
        """
        Assemble comprehensive digital pass metadata for mobile wallets.
        """
        ticket = None
        # Try direct get
        doc = db.collection("tickets").document(ticket_id_or_code).get()
        if doc.exists:
            ticket = doc.to_dict()
            ticket["id"] = doc.id
        else:
            # Try query by ticket_code
            for d in db.collection("tickets").where("ticket_code", "==", ticket_id_or_code).limit(1).stream():
                ticket = d.to_dict()
                ticket["id"] = d.id
                break

        if not ticket:
            return None

        # Fetch associated event
        event_doc = db.collection("events").document(ticket.get("event_id", "")).get()
        event = event_doc.to_dict() if event_doc.exists else {}

        reg_id = str(ticket.get("registration_id") or "")
        reg_doc = db.collection("registrations").document(reg_id).get() if reg_id else None
        reg = (reg_doc.to_dict() or {}) if reg_doc is not None and reg_doc.exists else {}

        # No QR on the pass of a cancelled registration, as on its ticket (UPG-853)
        import services_entry
        refused = services_entry.refusal(reg)
        signed_token = ticket.get("signed_token") or ticket.get("ticket_code")
        qr_b64 = "" if refused else generate_qr_base64(signed_token)

        tier = ticket.get("ticket_type", "General")
        tier_colors = {
            "VIP": {"primary": "#eab308", "bg": "#1e1b4b", "text": "#ffffff"},
            "Speaker": {"primary": "#a855f7", "bg": "#1e1b4b", "text": "#ffffff"},
            "Judge": {"primary": "#ec4899", "bg": "#1e1b4b", "text": "#ffffff"},
            "Student": {"primary": "#10b981", "bg": "#064e3b", "text": "#ffffff"},
            "General": {"primary": "#3b82f6", "bg": "#0f172a", "text": "#ffffff"},
        }

        return {
            "ticket": ticket,
            "event": event,
            "registration": reg,
            "refused": refused,
            "qr_image_base64": qr_b64,
            "theme": tier_colors.get(tier, tier_colors["General"]),
            "is_valid": not refused and ticket.get("status") in ("active", "checked_in"),
        }

    # What the pass itself shows. The records behind it hold the holder's email,
    # the QR's text, and the event's staff with their addresses (UPG-853).
    PASS_TICKET = ("id", "ticket_code", "ticket_type", "lead_name", "gate_assignment", "seat_assignment",
                   "status", "checked_in", "checked_in_at")
    PASS_EVENT = ("id", "title", "date", "end_date", "time", "start_time", "end_time", "venue")

    @classmethod
    def public_pass(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        """The pass as its address answers it in JSON."""
        return {"ticket": {k: data["ticket"].get(k) for k in cls.PASS_TICKET},
                "event": {k: data["event"].get(k) for k in cls.PASS_EVENT},
                "qr_image_base64": data["qr_image_base64"], "theme": data["theme"],
                "is_valid": data["is_valid"], "refused": data["refused"]}
