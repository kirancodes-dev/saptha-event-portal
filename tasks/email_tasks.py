"""
tasks/email_tasks.py — Async email delivery
============================================
All email sends go through these tasks so the web workers return
immediately (fire-and-forget) and the Celery email worker handles
retries, back-off, and delivery tracking.

Queued on: 'email'
"""

from __future__ import annotations

import logging
from celery_app import celery
from services_registration_state import day_text

logger = logging.getLogger(__name__)


@celery.task(
    bind=True,
    queue='email',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=5,
    name='tasks.email_tasks.send_ticket_email_task',
)
def send_ticket_email_task(self, to_email: str, name: str, event_title: str,
                            reg_id: str, event_date: str = '', venue: str = '',
                            is_new_user: bool = False, raw_password: str = '',
                            with_qr: bool = False, last_day: str = ''):
    """Send the ticket email; with_qr attaches the entry QR (the day before)."""
    try:
        from utils_email import send_ticket_email
        send_ticket_email(
            cancel_url=_cancel_url(reg_id),
            to_email=to_email,
            name=name,
            event_title=event_title,
            reg_id=reg_id,
            qr_bytes=ticket_qr_png(reg_id) if with_qr else None,
            event_date=event_date,
            last_day=last_day,
            venue=venue,
            is_new_user=is_new_user,
            raw_password=raw_password,
        )
        logger.info("ticket email sent to %s reg=%s", to_email, reg_id)
    except Exception as exc:
        logger.warning("ticket email failed to %s: %s — retry %d", to_email, exc, self.request.retries)
        raise


@celery.task(
    bind=True,
    queue='email',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=5,
    name='tasks.email_tasks.send_reminder_email_task',
)
def send_reminder_email_task(self, to_email: str, name: str, event_title: str,
                              event_date: str, venue: str, reg_id: str):
    """Send a 24-hour event reminder email."""
    try:
        from utils_email import _base_url, _send
        base_url = _base_url()
        ticket_url = f"{base_url}/ticket/{reg_id}"
        html = _reminder_html(name, event_title, event_date, venue, reg_id, ticket_url)
        _send(to_email, f"⏰ Reminder: {event_title} is Tomorrow!", html)
        logger.info("reminder email sent to %s for %s", to_email, event_title)
    except Exception as exc:
        logger.warning("reminder email failed to %s: %s — retry %d", to_email, exc, self.request.retries)
        raise


@celery.task(
    bind=True,
    queue='email',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=5,
    name='tasks.email_tasks.send_generic_email_task',
)
def send_generic_email_task(self, to_email: str, subject: str,
                             body_text: str = '', body_html: str = '',
                             body: str = ''):
    """Generic fire-and-forget email for announcements, password resets, etc."""
    try:
        from utils_email import _send
        # ``body`` is retained as a compatibility alias for older callers;
        # new callers should use the explicit ``body_text`` name.
        body_text = body_text or body
        html = body_html or f"<pre style='font-family:sans-serif'>{body_text}</pre>"
        _send(to_email, subject, html)
        logger.info("generic email sent to %s subject=%r", to_email, subject)
    except Exception as exc:
        logger.warning("generic email failed to %s: %s — retry %d",
                       to_email, exc, self.request.retries)
        raise


@celery.task(
    bind=True,
    queue='email',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=5,
    name='tasks.email_tasks.send_payment_receipt_email_task',
)
def send_payment_receipt_email_task(self, to_email: str, name: str, event_title: str, amount,
                                    reg_id: str, payment_id: str = ''):
    """The payment receipt (UPG-30)."""
    from utils_email import send_payment_receipt_email
    send_payment_receipt_email(to_email, name, event_title, amount, reg_id, payment_id)
    logger.info("receipt email sent to %s reg=%s", to_email, reg_id)


def _cancel_url(reg_id: str) -> str:
    """The 'Not you?' link for a registration made without logging in (UPG-97)."""
    try:
        from models import db
        from services_accounts import cancel_url_for
        doc = db.collection('registrations').document(reg_id).get()
        return cancel_url_for(doc.to_dict() or {}) if doc.exists else ''
    except Exception as exc:
        logger.warning("cancel link for %s failed: %s", reg_id, exc)
        return ''


def ticket_qr_png(reg_id: str) -> bytes | None:
    """The entry QR the ticket page shows (a signed token the scanners
    accept, routes_ticket), as PNG bytes; None if it can't be made."""
    try:
        import base64
        from models import db
        from routes_ticket import _base_url, ticket_token_for
        from utils_qr import generate_qr_base64
        doc = db.collection('registrations').document(reg_id).get()
        reg = (doc.to_dict() or {}) if doc.exists else {}
        if not reg:
            return None
        token = ticket_token_for(reg_id, reg)
        return base64.b64decode(generate_qr_base64(f"{_base_url()}/ticket/verify/{token}"))
    except Exception as exc:
        logger.warning("ticket QR for %s failed: %s", reg_id, exc)
        return None


# ── HTML template helper ──────────────────────────────────

def _reminder_html(name, event_title, event_date, venue, reg_id, ticket_url):
    from utils_email import _html_wrapper
    content = f"""
    <h3 style="color:#0f172a; font-size:20px; font-weight:700; margin-top:0; margin-bottom:16px;">⏰ Your Event is Tomorrow!</h3>
    <p style="margin-bottom: 20px;">
      Hello <strong>{name}</strong>, get ready! <strong>{event_title}</strong> is happening tomorrow.
    </p>

    <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 12px; padding: 20px; margin: 24px 0; font-size: 14px;">
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse: collapse;">
        <tr>
          <td style="padding: 8px 0; color: #94a3b8; text-transform: uppercase; font-size: 11px; font-weight: 700;">Event</td>
          <td style="padding: 8px 0; color: #1a2557; font-weight: 700; text-align: right;">{event_title}</td>
        </tr>
        <tr>
          <td style="padding: 8px 0; color: #94a3b8; text-transform: uppercase; font-size: 11px; font-weight: 700;">Date</td>
          <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right;">📅 {day_text(event_date)}</td>
        </tr>
        <tr>
          <td style="padding: 8px 0; color: #94a3b8; text-transform: uppercase; font-size: 11px; font-weight: 700;">Venue</td>
          <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right;">📍 {venue}</td>
        </tr>
        <tr>
          <td style="padding: 8px 0; color: #94a3b8; text-transform: uppercase; font-size: 11px; font-weight: 700;">Ticket ID</td>
          <td style="padding: 8px 0; font-family: monospace; color: #1a2557; font-weight: 700; text-align: right;">{reg_id}</td>
        </tr>
      </table>
    </div>

    <div style="text-align: center; margin: 30px 0;">
      <a href="{ticket_url}" style="background-color: #c9a45e; color: #ffffff; padding: 14px 32px; border-radius: 8px; text-decoration: none; font-weight: 700; display: inline-block; box-shadow: 0 4px 12px rgba(201, 164, 94, 0.25);">
        🎫 View My QR Ticket
      </a>
    </div>

    <p>Please report to the venue on time with your ticket ID or QR code ready for scanning.</p>
    """
    return _html_wrapper(content, f"Event Reminder — {event_title}")



@celery.task(
    bind=True,
    queue='email',
    max_retries=3,
    default_retry_delay=300,
    name='tasks.email_tasks.send_certificate_email',
)
def send_certificate_email(self, cert_id: str):
    """Email one certificate's download link, once (UPG-125)."""
    import services_certificates
    try:
        return services_certificates.email_once(cert_id)
    except Exception as exc:
        logger.warning("Certificate email %s not sent: %s", cert_id, exc)
        raise self.retry(exc=exc)
