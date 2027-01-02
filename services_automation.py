"""
services_automation.py — Event-Driven Notification Engine & Workflow Automations

Features:
1. Event-Trigger Rule Engine:
   - on_registration_created: Ticket pass link + confirmation
   - on_payment_success: Payment receipt + active badge
   - on_checkin_verified: Gate welcome + agenda schedule
   - on_round_advanced: Advancement notice + next round guidelines
   - on_score_submitted: Evaluation confirmation
   - on_leaderboard_published: Final results & rankings broadcast
   - on_certificate_issued: Download link & verification hash
   - on_event_reminder: Scheduled event countdown notice
2. Multi-channel dispatching (In-App, Email, WhatsApp, Push).
3. Dynamic string template interpolation with safe fallback:
   {{recipient_name}}, {{event_title}}, {{ticket_code}}, {{ticket_url}},
   {{venue_name}}, {{start_time}}, {{rank}}, {{score}}, {{certificate_url}}.
4. User preference enforcement (opt-out of channels) & idempotency keys.
"""

import re
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# Default System Automated Notification Rules
SYSTEM_DEFAULT_RULES = {
    "on_registration_created": {
        "title": "Registration Confirmed: {{event_title}}",
        "message": "Hi {{recipient_name}}, your registration for {{event_title}} is confirmed! Access your digital ticket: {{ticket_url}}",
        "notif_type": "registration_confirmed",
        "channels": ["in_app", "email"],
    },
    "on_payment_success": {
        "title": "Payment Received for {{event_title}}",
        "message": "Payment verified. Your ticket tier {{ticket_type}} is now active with code {{ticket_code}}.",
        "notif_type": "payment_received",
        "channels": ["in_app", "email"],
    },
    "on_checkin_verified": {
        "title": "Welcome to {{event_title}}!",
        "message": "You are checked in at {{venue_name}} (Gate: {{gate_assignment}}). Enjoy the event!",
        "notif_type": "event_reminder",
        "channels": ["in_app", "whatsapp"],
    },
    "on_round_advanced": {
        "title": "Congratulations! You've Advanced in {{event_title}}",
        "message": "Hi {{recipient_name}}, you have successfully qualified for Round {{round_num}}!",
        "notif_type": "achievement_earned",
        "channels": ["in_app", "email", "push"],
    },
    "on_leaderboard_published": {
        "title": "Results Published: {{event_title}}",
        "message": "The official rankings and scores for {{event_title}} are now live. Your rank: #{{rank}}.",
        "notif_type": "score_published",
        "channels": ["in_app", "email"],
    },
    "on_certificate_issued": {
        "title": "Your Certificate is Ready: {{event_title}}",
        "message": "Congratulations {{recipient_name}}! Your {{certificate_title}} has been issued. View & download: {{certificate_url}}",
        "notif_type": "achievement_earned",
        "channels": ["in_app", "email"],
    },
    "on_event_reminder": {
        "title": "Upcoming Event Reminder: {{event_title}}",
        "message": "Reminder: {{event_title}} starts at {{start_time}} at {{venue_name}}. Don't forget your digital badge: {{ticket_url}}",
        "notif_type": "event_reminder",
        "channels": ["in_app", "email", "whatsapp", "push"],
    },
}


class NotificationAutomationEngine:
    """
    Central coordinator for trigger-based multi-channel automated notifications.
    """

    @staticmethod
    def render_template(template_str: str, context: Dict[str, Any]) -> str:
        """
        Interpolate {{variable_name}} tokens in template string using context dictionary.
        Leaves unknown tokens intact or cleans them safely.
        """
        if not template_str:
            return ""

        def replace_match(match):
            key = match.group(1).strip()
            val = context.get(key)
            if val is not None:
                return str(val)
            return match.group(0)

        pattern = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")
        return pattern.sub(replace_match, template_str)

    @classmethod
    def check_user_preferences(
        cls,
        db,
        user_email: str,
        channel: str,
        notif_type: str,
    ) -> bool:
        """
        Check if user has allowed notifications on the requested channel and category.
        """
        try:
            doc = db.collection("notification_preferences").document(user_email.strip().lower()).get()
            if not doc.exists:
                # Default preferences; push reaches only browsers the user
                # subscribed, which is its opt-in (UPG-157)
                return True if channel in ("in_app", "email", "push") else False

            prefs = doc.to_dict() or {}
            # Channel enable flags
            if channel == "email" and not prefs.get("email_enabled", True):
                return False
            if channel == "push" and not prefs.get("push_enabled", True):
                return False
            if channel == "whatsapp" and not prefs.get("whatsapp_enabled", False):
                return False

            # Type enable flags
            if notif_type == "event_reminder" and not prefs.get("event_reminders", True):
                return False
            if notif_type == "score_published" and not prefs.get("score_updates", True):
                return False
            if notif_type == "marketing" and not prefs.get("marketing", False):
                return False

            return True
        except Exception as e:
            logger.warning("Could not check preferences for %s: %s", user_email, e)
            return True

    @classmethod
    def dispatch_trigger(
        cls,
        db,
        *,
        trigger_name: str,
        context: Dict[str, Any],
        custom_rule: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Process and dispatch an event trigger across configured channels.
        """
        recipient_email = context.get("recipient_email") or context.get("lead_email")
        if not recipient_email:
            return {"status": "skipped", "reason": "No recipient_email specified"}

        clean_email = recipient_email.strip().lower()

        # Deduplication / Idempotency check
        if idempotency_key:
            dedup_doc = db.collection("notification_dedup").document(idempotency_key).get()
            if dedup_doc.exists:
                return {"status": "skipped", "reason": f"Already dispatched with key {idempotency_key}"}

        # Resolve rule configuration (custom event rule or system default)
        rule = custom_rule or SYSTEM_DEFAULT_RULES.get(trigger_name)
        if not rule:
            return {"status": "error", "reason": f"No rule found for trigger '{trigger_name}'"}

        title = cls.render_template(rule.get("title", ""), context)
        message = cls.render_template(rule.get("message", ""), context)
        notif_type = rule.get("notif_type", "announcement")
        channels = rule.get("channels", ["in_app"])

        dispatched_channels = []
        skipped_channels = []

        # 1. In-App Notification
        if "in_app" in channels:
            try:
                from routes_notifications_v2 import create_notification
                notif_id = create_notification(
                    db,
                    user_email=clean_email,
                    notif_type=notif_type,
                    title=title,
                    message=message,
                    link=context.get("link") or context.get("ticket_url") or "",
                    metadata=context,
                )
                dispatched_channels.append("in_app")
            except Exception as e:
                logger.error("Failed to create in-app notification: %s", e)

        # 2. Email Dispatch (not for a portal-only event: the in-app notice is it, UPG-195)
        portal_only = False
        if "email" in channels and context.get("event_id"):
            import services_hackathon
            portal_only = not services_hackathon.email_allowed_for(context["event_id"], "change", db=db)
            if portal_only:
                skipped_channels.append("email (portal-only event)")
        if "email" in channels and not portal_only:
            if cls.check_user_preferences(db, clean_email, "email", notif_type):
                try:
                    from utils_email import send_email_notification
                    # Attempt background or synchronous send
                    send_email_notification(
                        to_email=clean_email,
                        subject=title,
                        message=message,
                        event_name=context.get("event_title", "SapthaEvent"),
                    )
                    dispatched_channels.append("email")
                except Exception as e:
                    # Fallback / graceful catch
                    logger.info("Email simulated or logged: %s", e)
                    dispatched_channels.append("email_fallback")
            else:
                skipped_channels.append("email (opted-out)")

        # 3. WhatsApp Dispatch
        if "whatsapp" in channels:
            from utils_whatsapp import send_whatsapp_message, whatsapp_configured
            phone = context.get("phone") or context.get("whatsapp_number")
            if not whatsapp_configured():
                # No Twilio settings: the channel is off, not a fallback (UPG-49)
                skipped_channels.append("whatsapp (not configured)")
            elif phone and cls.check_user_preferences(db, clean_email, "whatsapp", notif_type):
                if send_whatsapp_message(phone, message, consented=True):   # their own opt-in (UPG-147)
                    dispatched_channels.append("whatsapp")
                else:
                    logger.warning("WhatsApp to %s failed for %s", clean_email, notif_type)
                    skipped_channels.append("whatsapp (failed)")
            else:
                skipped_channels.append("whatsapp (disabled or missing phone)")

        # 4. Web Push Notification
        if "push" in channels:
            import services_push
            if not services_push.configured():
                skipped_channels.append("push (not configured)")
            elif cls.check_user_preferences(db, clean_email, "push", notif_type):
                # A copy of the notice to the user's browsers (UPG-157)
                if services_push.send(clean_email, title, message,
                                      context.get("link") or context.get("ticket_url") or "/"):
                    dispatched_channels.append("push")
                else:
                    skipped_channels.append("push (no subscription)")
            else:
                skipped_channels.append("push (opted-out)")

        # Record idempotency key if provided
        if idempotency_key:
            try:
                db.collection("notification_dedup").document(idempotency_key).set({
                    "idempotency_key": idempotency_key,
                    "trigger_name": trigger_name,
                    "recipient_email": clean_email,
                    "dispatched_at": _utcnow_iso(),
                    "channels": dispatched_channels,
                })
            except Exception:
                pass

        return {
            "status": "success",
            "trigger_name": trigger_name,
            "recipient_email": clean_email,
            "title": title,
            "message": message,
            "dispatched_channels": dispatched_channels,
            "skipped_channels": skipped_channels,
            "dispatched_at": _utcnow_iso(),
        }

    # What a request may add to a notice: details of the message. Who gets it, the
    # event, the venue, the time and the ticket come from the portal (UPG-667).
    DETAILS = ("gate_assignment", "round_num", "ticket_type", "certificate_title")
    LINKS = ("link", "certificate_url")

    @classmethod
    def from_request(cls, context: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """The part of a request's `context` a notice may carry: short plain
        details, and links that stay on this site."""
        from services_accounts import is_safe_next
        given = context if isinstance(context, dict) else {}
        out = {k: " ".join(str(given[k]).split())[:80] for k in cls.DETAILS if given.get(k) not in (None, "")}
        for key in cls.LINKS:
            if given.get(key):
                if not is_safe_next(str(given[key])):
                    raise ValueError(f"{key} must be a page of this site, such as /events")
                out[key] = str(given[key])
        return out

    @staticmethod
    def participant_context(event_id: str, event: Dict[str, Any], reg_id: str, reg: Dict[str, Any]) -> Dict[str, Any]:
        """What the portal itself knows about one registration, for a notice."""
        from services_registration_state import event_when
        venue = event.get("venue")
        return {
            "event_id": event_id,
            "event_title": event.get("title", ""),
            "venue_name": venue.get("name") if isinstance(venue, dict) else str(venue or ""),
            "start_time": event_when(event),
            "recipient_name": reg.get("lead_name") or reg.get("name") or "Participant",
            "recipient_email": reg.get("lead_email") or reg.get("email"),
            "ticket_code": reg.get("ticket_code") or f"REG-{reg_id[:8]}",
            "ticket_url": f"/tickets/{reg.get('ticket_id') or reg_id}/pass",
            "rank": reg.get("rank", "N/A"),
        }

    @classmethod
    def context_for(cls, db, event_id: str, event: Dict[str, Any], email: str) -> Optional[Dict[str, Any]]:
        """The notice's facts for somebody registered for the event (a team's
        lead or member, not cancelled) or on its staff; None for anybody else."""
        import services_entry
        email = str(email or "").strip().lower()
        if not email:
            return None
        for doc in db.collection("registrations").where("event_id", "==", event_id).stream():
            reg = doc.to_dict() or {}
            if services_entry.inactive(reg):
                continue
            facts = cls.participant_context(event_id, event, doc.id, reg)
            if str(facts["recipient_email"] or "").strip().lower() == email:
                return dict(facts, recipient_email=email)
            for member in reg.get("members") or []:
                if isinstance(member, dict) and str(member.get("email") or "").strip().lower() == email:
                    return dict(facts, recipient_email=email, recipient_name=member.get("name") or "Participant")
        for person in event.get("staff") or []:
            if isinstance(person, dict) and str(person.get("email") or "").strip().lower() == email:
                facts = cls.participant_context(event_id, event, "", {})
                return {**{k: facts[k] for k in ("event_id", "event_title", "venue_name", "start_time")},
                        "recipient_email": email, "recipient_name": person.get("name") or "Colleague",
                        "link": f"/event/{event_id}"}
        return None

    @classmethod
    def broadcast_event_trigger(
        cls,
        db,
        *,
        event_id: str,
        trigger_name: str,
        extra_context: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Broadcast a trigger to all attendees of an event (e.g. results published, reminder).
        """
        event_doc = db.collection("events").document(event_id).get()
        if not event_doc.exists:
            raise ValueError(f"Event '{event_id}' not found")
        event_data = event_doc.to_dict()

        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
        except ImportError:
            FieldFilter = None

        if FieldFilter:
            docs = db.collection("registrations").where(filter=FieldFilter("event_id", "==", event_id)).stream()
        else:
            docs = db.collection("registrations").where("event_id", "==", event_id).stream()

        import services_entry
        extra = cls.from_request(extra_context)
        results = []
        for d in docs:
            r = d.to_dict()
            if services_entry.inactive(r) or services_entry.left_out(event_data, r or {}):   # cancelled, or not on the SPOC's entry list (UPG-214)
                continue
            ctx = {**extra, **cls.participant_context(event_id, event_data, d.id, r)}

            # Unique key per attendee per broadcast
            dedup = f"broadcast:{event_id}:{trigger_name}:{d.id}"
            res = cls.dispatch_trigger(db, trigger_name=trigger_name, context=ctx, idempotency_key=dedup)
            results.append(res)

        return results
