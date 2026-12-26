"""
utils_email.py — SapthaEvent email, sent through the first provider configured.

Settings are environment variables; their values never belong in code (UPG-41):
  1. BREVO_API_KEY          → Brevo HTTP API (recommended: free tier, sends to
                              anyone, works where outbound SMTP is blocked)
  2. RESEND_API_KEY         → Resend HTTP API (free tier sends to verified
                              addresses only)
  3. MAIL_USER + MAIL_PASS  → SMTP login (MAIL_SERVER, default Gmail; for Gmail,
                              MAIL_PASS is an app password)

MAIL_FROM is the sender, e.g. "SapthaEvent <events@your-domain>", verified with
the provider. Without it the sender is MAIL_USER; with neither, Brevo and Resend
refuse to send. With no provider at all, development logs the set-password and
reset links instead (UPG-39).

Backup (UPG-224): BREVO_BACKUP_API_KEY, a second Brevo account, sends what the
main provider can't: once the main account reaches EMAIL_DAILY_LIMIT, or when
it refuses an email. It has its own EMAIL_BACKUP_DAILY_LIMIT (default 270) and
sends from MAIL_FROM_BACKUP, else MAIL_FROM (verified in that account too).

A paid plan (UPG-255): EMAIL_MONTHLY_LIMIT caps the main account's month. With
BREVO_API_KEY main and MAIL_USER + MAIL_PASS set, Gmail SMTP sends what Brevo
can't (its limit reached, or the email refused), before the backup Brevo
account; it counts against EMAIL_SMTP_DAILY_LIMIT.
"""

from __future__ import annotations
import os
import logging
import base64

import services_email_trouble as trouble
from services_payment_state import rupees
from services_registration_state import day_text

logger = logging.getLogger(__name__)

# Last outbound send error — populated by _send_via_* on failure, read by /diag/email
LAST_EMAIL_ERROR = ""


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def _configured_base_url() -> str:
    """BASE_URL: the site's public address. Production refuses to start
    without an https one (config.validate_production_config)."""
    url = ''
    try:
        from flask import current_app
        url = current_app.config.get('BASE_URL') or ''
    except RuntimeError:  # outside an app context
        pass
    url = url or os.environ.get('BASE_URL') or 'http://127.0.0.1:5000'
    return url.strip().rstrip('/')


def _base_url() -> str:
    """The address every link that leaves the app uses: emails, WhatsApp
    messages, QR codes, referrals (BLK-16).

    The address the current request came in on when that address is trusted
    (this machine, the local network or an ngrok tunnel in development, the
    BASE_URL host, or TRUSTED_HOSTS), so links open where the portal is being
    used (UPG-91); otherwise BASE_URL. A forged Host header is never trusted,
    so a reset email can't be made to link to someone else's site."""
    base = _configured_base_url()
    from utils_links import request_origin
    return (request_origin(base) or base).rstrip('/')


# The logo travels inside each email (UPG-91): no outside address it depends on
LOGO_CID = 'cid:snpsu-logo'
LOGO_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'img', 'email-logo.png')


def _public_logo_url() -> str:
    """For providers that take the email as HTML only (Brevo, Resend)."""
    return (os.environ.get('COLLEGE_LOGO_URL', '').strip()
            or f"{_configured_base_url()}/static/img/email-logo.png")


def _from_address() -> str:
    """MAIL_FROM, else the MAIL_USER login; '' when neither is set. There's no
    built-in sender account (UPG-41)."""
    mail_from = os.environ.get('MAIL_FROM', '').strip()
    if mail_from:
        return mail_from
    mail_user = os.environ.get('MAIL_USER', '').strip()
    return f"SapthaEvent <{mail_user}>" if mail_user else ''


NO_SENDER_ERROR = "MAIL_FROM isn't set: set it to a sender address verified with the mail provider."


def mail_provider() -> str:
    """The provider _send will use: 'brevo', 'resend', 'smtp', or '' for none."""
    if os.environ.get('BREVO_API_KEY'):
        return 'brevo'
    if os.environ.get('RESEND_API_KEY'):
        return 'resend'
    if os.environ.get('MAIL_USER') and os.environ.get('MAIL_PASS'):
        return 'smtp'
    return ''


def _is_production() -> bool:
    try:
        from flask import current_app
        if current_app.config.get('FLASK_ENV') == 'production':
            return True
    except RuntimeError:  # outside an app context
        pass
    return os.environ.get('FLASK_ENV') == 'production'


def _log_link_without_mail(kind: str, to_email: str, url: str) -> None:
    """No mail provider configured: in development, write the link to the log
    so the flow can be followed locally (UPG-39). Never in production, where
    the link is a credential: there, report the missing provider instead."""
    if mail_provider():
        return
    if _is_production():
        logger.error("No mail provider is configured: the %s email to %s can't be sent", kind, to_email)
        return
    logger.warning("DEVELOPMENT ONLY, no mail provider: %s link for %s: %s", kind, to_email, url)


def _update_delivery_status(to_email: str, status: str, reg_id: str | None = None):
    try:
        from models import db
        if db is None:
            return
        if reg_id:
            db.collection('registrations').document(reg_id).update({
                'delivery_status': status
            })
            logger.info("Updated registration %s status to %s", reg_id, status)
        else:
            from google.cloud.firestore_v1.base_query import FieldFilter
            regs = list(db.collection('registrations')
                          .where(filter=FieldFilter('lead_email', '==', to_email))
                          .stream())
            if regs:
                regs.sort(key=lambda x: x.to_dict().get('registered_at', ''), reverse=True)
                regs[0].reference.update({
                    'delivery_status': status
                })
                logger.info("Updated latest registration for %s status to %s", to_email, status)
    except Exception as exc:
        logger.warning("Failed to update email delivery status: %s", exc)


def _e(value) -> str:
    """Escape a value put into an email's HTML (UPG-50): names, titles,
    venues and messages are text, never markup."""
    import html as _html
    return _html.escape(str(value if value is not None else ''))


def _powered_line() -> str:
    """The "Powered by SapthaEvent" line, unless the Super Admin switched it off (UPG-146)."""
    try:
        from services_reach import powered_by
        if not powered_by():
            return ''
    except Exception:
        pass
    return '<p style="margin:0 0 8px;color:#94a3b8;font-size:11px;">Powered by SapthaEvent</p>'


def _html_wrapper(content: str, title: str = 'SapthaEvent') -> str:
    # COLLEGE_LOGO_URL if set; otherwise the logo attached to the email itself
    logo_url = os.environ.get('COLLEGE_LOGO_URL', '').strip() or LOGO_CID
    base = _base_url().rstrip('/')
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title} | SapthaEvent</title>
</head>
<body style="margin:0;padding:0;background-color:#eef0f5;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">

  <!-- Outer wrapper -->
  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#eef0f5;padding:40px 12px;">
    <tr>
      <td align="center">
        <!-- Email card -->
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:580px;background:#ffffff;border-radius:18px;overflow:hidden;box-shadow:0 8px 40px rgba(12,18,43,0.13);border:1px solid #dde3ef;">

          <!-- ══ HEADER — matches home-page nav exactly (navy + gold) ══ -->
          <tr>
            <td style="background-color:#1a2557;padding:0;">
              <!-- Gold accent bar on top -->
              <table width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td style="height:4px;background:linear-gradient(90deg,#c9a020,#e8c84a,#c9a020);font-size:0;line-height:0;">&nbsp;</td>
                </tr>
                <tr>
                  <td style="padding:28px 32px 24px;text-align:center;">
                    <!-- University logo — crisp white text on navy background, matches home page -->
                    <img src="{logo_url}"
                         alt="Sapthagiri NPS University"
                         width="230" height="56"
                         style="display:block;margin:0 auto 14px;height:56px;width:230px;max-width:230px;border:none;outline:none;text-decoration:none;background:transparent;">
                    <!-- Gold divider line -->
                    <div style="width:60px;height:2px;background:linear-gradient(90deg,transparent,#c9a020,transparent);margin:0 auto 12px;"></div>
                    <!-- SapthaEvent badge -->
                    <p style="margin:0 0 4px;color:#c9a020;font-size:10px;font-weight:800;letter-spacing:2px;text-transform:uppercase;">
                      SapthaEvent Portal
                    </p>
                    <h1 style="margin:0;color:#ffffff;font-size:20px;font-weight:700;letter-spacing:-0.3px;line-height:1.3;">
                      {title}
                    </h1>
                  </td>
                </tr>
                <!-- Gold accent bar at bottom (like nav border-bottom) -->
                <tr>
                  <td style="height:3px;background:linear-gradient(90deg,#c9a020,#e8c84a,#c9a020);font-size:0;line-height:0;">&nbsp;</td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- ══ BODY CONTENT ══ -->
          <tr>
            <td style="padding:36px 36px 28px;color:#334155;font-size:15px;line-height:1.7;">
              {content}
            </td>
          </tr>

          <!-- ══ FOOTER ══ -->
          <tr>
            <td style="background:linear-gradient(180deg,#f5f7fc 0%,#eef0f5 100%);border-top:2px solid #e2e8f0;padding:24px 32px;">
              <table width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td style="text-align:center;">
                    <!-- Logo on navy pill so white logo text is perfectly visible -->
                    <table cellpadding="0" cellspacing="0" border="0" style="margin:0 auto 14px;">
                      <tr>
                        <td style="background-color:#1a2557;border-bottom:2.5px solid #c9a020;border-radius:10px;padding:10px 24px;box-shadow:0 3px 12px rgba(26,37,87,0.15);">
                          <img src="{logo_url}"
                               alt="Sapthagiri NPS University"
                               width="131" height="32"
                               style="display:block;height:32px;width:131px;max-width:200px;border:none;outline:none;background:transparent;">
                        </td>
                      </tr>
                    </table>
                    <p style="margin:0 0 4px;color:#64748b;font-size:12px;font-weight:700;letter-spacing:0.3px;">
                      SapthaEvent &nbsp;&bull;&nbsp; Sapthagiri NPS University
                    </p>
                    <p style="margin:0 0 12px;color:#94a3b8;font-size:11px;">
                      Autonomous event management platform
                    </p>{_powered_line()}
                    <p style="margin:0;font-size:11px;color:#b0bec5;">
                      &copy; 2026 Sapthagiri NPS University. All rights reserved.<br>
                      <a href="{base}" style="color:#c9a020;text-decoration:none;font-weight:600;">Visit Portal</a>
                      &nbsp;&bull;&nbsp;
                      <a href="{base}/login" style="color:#c9a020;text-decoration:none;font-weight:600;">Login</a>
                    </p>
                  </td>
                </tr>
              </table>
            </td>
          </tr>


        </table>
        <!-- End of card -->

        <!-- Anti-spam friendly note below card -->
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:580px;margin-top:16px;">
          <tr>
            <td style="text-align:center;color:#9baab8;font-size:11px;padding:0 12px;">
              You received this email because of your association with SapthaEvent portal.<br>
              Please do not reply directly to this automated email.
            </td>
          </tr>
        </table>

      </td>
    </tr>
  </table>

</body>
</html>"""




# ─────────────────────────────────────────────────────────────
# PROVIDER 1 — RESEND (used on Railway free plan)
# ─────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────
# PROVIDER 0 — BREVO (recommended for Railway — pure HTTP, no SMTP)
# Free: 300 emails/day, sends to anyone, no domain verification needed.
# ─────────────────────────────────────────────────────────────

def _send_via_brevo(to_email, subject: str, html: str,
                    attachments: list | None = None) -> bool:
    return _brevo(to_email, subject, html, attachments, os.environ.get('BREVO_API_KEY', ''),
                  _from_address(), 'Brevo')


def _send_via_brevo_backup(to_email, subject: str, html: str,
                           attachments: list | None = None) -> bool:
    """The backup Brevo account (UPG-224): its own key, and MAIL_FROM_BACKUP
    when its verified sender differs from MAIL_FROM."""
    return _brevo(to_email, subject, html, attachments, os.environ.get('BREVO_BACKUP_API_KEY', '').strip(),
                  os.environ.get('MAIL_FROM_BACKUP', '').strip() or _from_address(), 'Brevo backup')


def _brevo(to_email, subject: str, html: str, attachments, api_key: str, from_raw: str, name: str) -> bool:
    global LAST_EMAIL_ERROR
    try:
        import urllib.request
        import json as _json

        if not from_raw:
            LAST_EMAIL_ERROR = f"{name}: {NO_SENDER_ERROR}"
            logger.error(LAST_EMAIL_ERROR)
            return False

        # Parse "Name <email>" or plain email
        if '<' in from_raw and '>' in from_raw:
            from_name  = from_raw[:from_raw.index('<')].strip().strip('"')
            from_email = from_raw[from_raw.index('<')+1:from_raw.index('>')].strip()
        else:
            from_name  = 'SapthaEvent'
            from_email = from_raw.strip()

        to_list = [to_email] if isinstance(to_email, str) else to_email

        payload = {
            'sender':      {'name': from_name, 'email': from_email},
            'to':          [{'email': e} for e in to_list],
            'subject':     subject,
            'htmlContent': html.replace(LOGO_CID, _public_logo_url()),
        }

        if attachments:
            payload['attachment'] = []
            for att in attachments:
                data = att.get('content') or att.get('data', b'')
                if isinstance(data, (bytes, bytearray)):
                    data = base64.b64encode(data).decode()
                payload['attachment'].append({
                    'name':    att.get('filename') or att.get('name', 'attachment'),
                    'content': data,
                })

        body = _json.dumps(payload).encode('utf-8')
        req  = urllib.request.Request(
            'https://api.brevo.com/v3/smtp/email',
            data=body,
            headers={
                'accept':       'application/json',
                'api-key':      api_key,
                'content-type': 'application/json',
            },
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=15) as resp:  # nosec B310
            status = resp.status
            if status not in (200, 201):
                raise RuntimeError(f"{name} HTTP {status}")

        logger.info("%s → %s | %s", name, to_list, subject)
        return True

    except Exception as exc:
        LAST_EMAIL_ERROR = f"{name}: {exc}"
        if getattr(exc, 'code', None) in (401, 403):       # the key itself, whoever the email is for (UPG-794)
            trouble.refused(trouble.BACKUP if name == 'Brevo backup' else trouble.BREVO)
        logger.error("%s failed → %s | %s", name, to_email, exc)
        return False


def _send_via_resend(to_email, subject: str, html: str,
                     attachments: list | None = None) -> bool:
    global LAST_EMAIL_ERROR
    try:
        if not _from_address():
            LAST_EMAIL_ERROR = f"Resend: {NO_SENDER_ERROR}"
            logger.error(LAST_EMAIL_ERROR)
            return False
        import resend
        resend.api_key = os.environ.get('RESEND_API_KEY', '')
        to_list = [to_email] if isinstance(to_email, str) else to_email
        params  = {
            'from':    _from_address(),
            'to':      to_list,
            'subject': subject,
            'html':    html.replace(LOGO_CID, _public_logo_url()),
        }
        if attachments:
            params['attachments'] = attachments
        resend.Emails.send(params)
        logger.info("Resend → %s | %s", to_list, subject)
        return True
    except Exception as exc:
        LAST_EMAIL_ERROR = f"Resend: {exc}"
        if type(exc).__name__ in ('MissingApiKeyError', 'InvalidApiKeyError'):   # (UPG-794)
            trouble.refused(trouble.RESEND)
        logger.error("Resend failed → %s | %s", to_email, exc)
        return False


# ─────────────────────────────────────────────────────────────
# PROVIDER 2 — GMAIL SMTP (used on Railway paid plan)
# ─────────────────────────────────────────────────────────────

def _smtp_login(server, user: str, password: str) -> None:
    """Log in with AUTH PLAIN only. smtplib otherwise retries a refused login
    with AUTH LOGIN, which Gmail answers by closing the connection, and the
    real reason ("Username and Password not accepted") is lost (UPG-91)."""
    server.ehlo()
    if 'PLAIN' in (server.esmtp_features.get('auth') or '').upper().split():
        server.esmtp_features['auth'] = 'PLAIN'
    server.login(user, password)


def _send_via_gmail(to_email, subject: str, html: str,
                    attachments: list | None = None) -> bool:
    global LAST_EMAIL_ERROR
    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.text      import MIMEText
    from email.mime.base      import MIMEBase
    from email.header         import Header
    from email                import encoders

    mail_user = os.environ.get('MAIL_USER', '').strip()
    # Gmail App Passwords are displayed as "xxxx xxxx xxxx xxxx" but the actual
    # credential used in SMTP is the 16 chars without spaces.
    mail_pass = os.environ.get('MAIL_PASS', '').strip().replace(' ', '')

    if not mail_user or not mail_pass:
        LAST_EMAIL_ERROR = ("Gmail: MAIL_USER or MAIL_PASS not set. "
                            "Add them in Railway Variables and redeploy.")
        logger.error(LAST_EMAIL_ERROR)
        return False

    try:
        to_list = [to_email] if isinstance(to_email, str) else to_email

        msg            = MIMEMultipart('mixed')
        msg['From']    = _from_address()
        msg['To']      = ', '.join(to_list)
        msg['Subject'] = Header(subject, 'utf-8').encode()

        # The HTML and the logo it shows travel together (multipart/related, UPG-91)
        related = MIMEMultipart('related')
        alt = MIMEMultipart('alternative')
        alt.attach(MIMEText(html, 'html', 'utf-8'))
        related.attach(alt)
        if LOGO_CID in html and os.path.exists(LOGO_FILE):
            from email.mime.image import MIMEImage
            with open(LOGO_FILE, 'rb') as fh:
                logo = MIMEImage(fh.read(), 'png')
            logo.add_header('Content-ID', '<snpsu-logo>')
            logo.add_header('Content-Disposition', 'inline', filename='snpsu-logo.png')
            related.attach(logo)
        msg.attach(related)

        if attachments:
            for att in attachments:
                part = MIMEBase('application', 'octet-stream')
                # Support both base64 string and raw bytes
                data = att.get('content') or att.get('data', b'')
                if isinstance(data, str):
                    data = base64.b64decode(data)
                part.set_payload(data)
                encoders.encode_base64(part)
                fname = att.get('filename') or att.get('name', 'attachment')
                part.add_header('Content-Disposition',
                                f'attachment; filename="{fname}"')
                msg.attach(part)

        smtp_host = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.environ.get('MAIL_PORT', 465))
        timeout   = int(os.environ.get('MAIL_TIMEOUT', 10))

        # Port 465 → SSL directly (works on Railway Hobby).
        # Port 587 → STARTTLS (blocked by some cloud providers).
        if smtp_port == 465:
            import ssl as _ssl
            ctx = _ssl.create_default_context()
            with smtplib.SMTP_SSL(smtp_host, smtp_port,
                                  context=ctx, timeout=timeout) as server:
                _smtp_login(server, mail_user, mail_pass)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=timeout) as server:
                server.ehlo()
                server.starttls()
                _smtp_login(server, mail_user, mail_pass)
                server.send_message(msg)

        logger.info("Gmail SMTP → %s | %s", to_list, subject)
        return True

    except smtplib.SMTPAuthenticationError as exc:
        LAST_EMAIL_ERROR = (f"Gmail refused the login ({exc.smtp_code}): MAIL_USER must be the exact "
                            "Gmail address the App Password was made for, and MAIL_PASS that "
                            "16-letter App Password (myaccount.google.com/apppasswords).")
        if exc.smtp_code >= 500:      # 4xx is "try again later", not a wrong password (UPG-794)
            trouble.refused(trouble.GMAIL)
        logger.error(LAST_EMAIL_ERROR)
        return False
    except Exception as exc:
        LAST_EMAIL_ERROR = f"Gmail SMTP: {exc}"
        logger.error("Gmail SMTP failed → %s | %s", to_email, exc)
        return False


# ─────────────────────────────────────────────────────────────
# CORE SEND — auto-detects provider
# ─────────────────────────────────────────────────────────────

def _send(to_email, subject: str, html: str,
          attachments: list | None = None, reg_id: str | None = None) -> bool:
    """
    Priority order (first key found wins):
      1. BREVO_API_KEY  → Brevo HTTP API  (Railway-safe, free 300/day, anyone)
      2. RESEND_API_KEY → Resend HTTP API (free but verified emails only)
      3. neither        → Gmail SMTP      (blocked on Railway)
    """
    from services_institution import is_practice
    if is_practice():      # the same screens, and nobody gets anything (UPG-771)
        logger.info("Practice copy: an email was not sent")
        return True

    # The daily limit (UPG-152): every recipient counts; at the limit nothing is
    # sent through that account. A backup Brevo account (UPG-224) takes over
    # when the main one is at its limit or refuses the email.
    import services_email_quota as quota
    count = 1 if isinstance(to_email, str) else len(to_email or [])
    counted = bool(mail_provider())

    trouble.start()
    ok = False
    if not counted or quota.reserve(count):
        if os.environ.get('BREVO_API_KEY'):
            ok = _send_via_brevo(to_email, subject, html, attachments)
        elif os.environ.get('RESEND_API_KEY'):
            ok = _send_via_resend(to_email, subject, html, attachments)
        else:
            ok = _send_via_gmail(to_email, subject, html, attachments)
        if not ok and counted:
            quota.release(count)
    if not ok and quota.smtp_fallback_configured():
        ok = send_via_smtp_fallback(to_email, subject, html, attachments)
    if not ok and quota.backup_configured():
        ok = send_via_backup(to_email, subject, html, attachments)
    trouble.after(ok)       # when no service can send, the Super Admin is told (UPG-794)

    if ok:
        to_list = [to_email] if isinstance(to_email, str) else to_email
        for email in to_list:
            _update_delivery_status(email, 'Sent', reg_id)

    return ok


def send_via_smtp_fallback(to_email, subject: str, html: str, attachments: list | None = None) -> bool:
    """Brevo is main and couldn't send: Gmail SMTP, counted against its own daily limit (UPG-255)."""
    import services_email_quota as quota
    count = 1 if isinstance(to_email, str) else len(to_email or [])
    if not quota.smtp_fallback_configured() or not quota.reserve(count, quota.SMTP):
        return False
    ok = _send_via_gmail(to_email, subject, html, attachments)
    if not ok:
        quota.release(count, quota.SMTP)
    return ok


def send_via_backup(to_email, subject: str, html: str, attachments: list | None = None) -> bool:
    """Send through the backup Brevo account, counted against its own daily limit (UPG-224)."""
    import services_email_quota as quota
    count = 1 if isinstance(to_email, str) else len(to_email or [])
    if not quota.backup_configured() or not quota.reserve(count, quota.BACKUP):
        return False
    ok = _send_via_brevo_backup(to_email, subject, html, attachments)
    if not ok:
        quota.release(count, quota.BACKUP)
    return ok


# ─────────────────────────────────────────────────────────────
# PUBLIC EMAIL FUNCTIONS
# ─────────────────────────────────────────────────────────────

def _cancel_block(cancel_url: str) -> str:
    """'Not you?' with the link that cancels a registration someone made for
    this email without logging in (UPG-97)."""
    if not cancel_url:
        return ''
    return f"""
        <p style="color:#64748b;font-size:12px;margin-top:20px;border-top:1px solid #e2e8f0;padding-top:12px;">
          This registration was made without logging in. Not you, or you don't want it?
          <a href="{_e(cancel_url)}" style="color:#b91c1c;font-weight:700;">Cancel this registration</a>.
        </p>"""


def _instructions_block(instructions: dict | None) -> str:
    """A portal-mode hackathon's registration email (UPG-195): join the
    WhatsApp group, and check the portal, where every update appears."""
    if not instructions:
        return ''
    portal = instructions.get('portal_url') or ''
    group = instructions.get('group_link') or ''
    page = _e(instructions.get('page_name') or 'hackathon page')   # "team page" for other kinds (UPG-584)
    first = 'Problem statements, the' if instructions.get('problems', True) else 'The'
    wa = (f"""<li style="margin-bottom:8px;"><strong>Join the WhatsApp group:</strong>
              <a href="{_e(group)}" style="color:#15803d;font-weight:700;">{_e(group)}</a></li>""" if group else '')
    return f"""
        <div style="background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:16px;margin:16px 0;">
          <p style="color:#92400e;font-size:14px;margin:0 0 10px;font-weight:700;">📌 What to do next</p>
          <ol style="color:#475569;font-size:14px;margin:0;padding-left:18px;line-height:1.6;">
            {wa}
            <li style="margin-bottom:8px;"><strong>Check your {page} regularly:</strong>
              <a href="{_e(portal)}" style="color:#1a2557;font-weight:700;">{_e(portal)}</a><br>
              {first} submission form, deadlines, shortlists and all
              news appear there. <strong>We won't email them.</strong></li>
            <li>Log in as <strong>Student</strong> with this email. Only the team lead submits.</li>
          </ol>
          <p style="color:#64748b;font-size:12px;margin:10px 0 0;">The only other emails you'll get are a
             password reset if you ask for one, and the final result, to the team lead.</p>
        </div>"""


def _support_block(email: str) -> str:
    """Where to write with questions: the event's support email (UPG-242)."""
    if not email:
        return ''
    return (f"""<p style="color:#475569;font-size:13px;margin-top:16px;">Questions? Write to
          <a href="mailto:{_e(email)}" style="color:#1a2557;font-weight:700;">{_e(email)}</a></p>""")


def send_registration_confirmed_email(to_email: str, name: str, event_title: str,
                                       event_date: str = '', venue: str = '',
                                       is_new_user: bool = False,
                                       raw_password: str | None = None,
                                       added_by: str = '', team_name: str = '',
                                       cancel_url: str = '', instructions: dict | None = None,
                                       support_email: str = '', ticket: dict | None = None,
                                       last_day: str = '') -> bool:
    """
    Sent immediately at registration. Simple confirmation — no QR, no ticket ID.
    The actual entry ticket (with QR) is sent 1 day before the event.
    `ticket` is the event's services_registration_state.ticket_note (UPG-735) and
    `last_day` its later_last_day, for the calendar file (UPG-746).
    """
    from services_registration_state import ticket_note
    ticket = ticket or ticket_note({'date': event_date})
    credentials_block = ""
    if is_new_user and raw_password:
        base = _base_url()
        credentials_block = f"""
        <div style="background:#e8f0fe;border-radius:10px;padding:16px;margin:16px 0;">
          <p style="color:#1a2557;font-weight:700;margin:0 0 10px;font-size:14px;">
            🔑 Your Login Credentials</p>
          <table style="width:100%;font-size:14px;border-collapse:collapse;">
            <tr><td style="color:#64748b;padding:4px 0;width:30%;">Email</td>
                <td style="font-weight:700;color:#1a2557;">{_e(to_email)}</td></tr>
            <tr><td style="color:#64748b;padding:4px 0;">Password</td>
                <td style="font-family:monospace;font-weight:700;color:#c9a227;
                           letter-spacing:1px;">{_e(raw_password)}</td></tr>
            <tr><td style="color:#64748b;padding:4px 0;">Login</td>
                <td><a href="{_e(base)}/login" style="color:#1a2557;font-weight:700;">{_e(base)}/login</a></td></tr>
          </table>
          <p style="color:#ef4444;font-size:12px;margin:10px 0 0;font-weight:600;">
            ⚠️ Change your password after first login.</p>
        </div>"""
    details = ""
    if event_date:
        details += f"<tr><td style='color:#64748b;padding:4px 0;width:30%;'>Date</td><td style='font-weight:600;color:#1a2557;'>📅 {_e(ticket['days'] or day_text(event_date))}</td></tr>"
    if venue:
        details += f"<tr><td style='color:#64748b;padding:4px 0;'>Venue</td><td style='font-weight:600;color:#1a2557;'>📍 {_e(venue)}</td></tr>"
    when = f" ({_e(ticket['opens'])})" if ticket['opens'] else ''
    qr_line = {'open': f"""Your entry QR ticket is <strong>ready now</strong>:
          <a href="{_e(_base_url())}/participant/dashboard" style="color:#1a2557;font-weight:700;">open your dashboard</a>
          and show it at the entrance.""",
               'before': f"""Your entry QR ticket will be emailed to you <strong>1 day before the event</strong>{when}.
          Keep an eye on your inbox!"""}.get(ticket['key'], '')
    # A portal-only hackathon's next steps replace the ticket line (UPG-195)
    next_steps = _instructions_block(instructions) or f'<p style="color:#475569;font-size:13px;">{qr_line}</p>'
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <p style="color:#475569;">{
            f'<strong>{_e(added_by)}</strong> added you to team <strong>{_e(team_name)}</strong> for'
            if added_by else 'Your registration for'}
           <strong style="color:#1a2557;">{_e(event_title)}</strong> is confirmed!</p>
        <div style="background:#f0fdf4;border:1px solid #86efac;border-radius:10px;
                    padding:16px;margin:16px 0;">
          <p style="color:#166534;font-size:13px;margin:0 0 10px;font-weight:700;">
            ✅ Registration Confirmed</p>
          <table style="width:100%;font-size:14px;border-collapse:collapse;">
            {details}
          </table>
        </div>
        {credentials_block}
        {next_steps}
        {_support_block(support_email)}
        {_cancel_block(cancel_url)}
    """, f"Registration Confirmed — {_e(event_title)}")

    atts = []
    if event_date:
        try:
            ics_data = generate_ics_content(event_title, event_date, venue, last_day)
            ics_b64 = base64.b64encode(ics_data).decode()
            atts.append({
                'filename': 'invite.ics',
                'name':     'invite.ics',
                'content':  ics_b64,
                'data':     ics_data
            })
        except Exception as e:
            logger.warning("Failed to create ICS attachment for confirmation email: %s", e)

    return _send(to_email, f"Registration Confirmed — {event_title}", html, attachments=atts or None)


def _ticket_support(reg_id: str) -> str:
    try:
        from services_event_contact import for_registration
        return for_registration(reg_id)
    except Exception:
        return ''


def send_ticket_email(to_email: str, name: str, event_title: str,
                      reg_id: str, qr_bytes: bytes | None = None,
                      is_new_user: bool = False,
                      raw_password: str | None = None,
                      event_date: str = '', venue: str = '',
                      cancel_url: str = '', last_day: str = '') -> bool:
    """The ticket: after payment, at the desk, and the day before the event
    (with the QR, tasks/scheduled_tasks.send_24h_reminders). Date and venue
    come from the caller, else from the registration's event."""
    base = _base_url()
    credentials_block = ""
    if is_new_user and raw_password:
        credentials_block = f"""
        <div style="background:#e8f0fe;border-radius:10px;padding:16px;margin:16px 0;">
          <p style="color:#1a2557;font-weight:700;margin:0 0 10px;font-size:14px;">
            🔑 Your Login Credentials</p>
          <table style="width:100%;font-size:14px;border-collapse:collapse;">
            <tr><td style="color:#64748b;padding:4px 0;width:30%;">Email</td>
                <td style="font-weight:700;color:#1a2557;">{_e(to_email)}</td></tr>
            <tr><td style="color:#64748b;padding:4px 0;">Password</td>
                <td style="font-family:monospace;font-weight:700;color:#c9a227;
                           letter-spacing:1px;">{_e(raw_password)}</td></tr>
            <tr><td style="color:#64748b;padding:4px 0;">Login</td>
                <td><a href="{_e(base)}/login" style="color:#1a2557;font-weight:700;">
                  {_e(base)}/login</a></td></tr>
          </table>
          <p style="color:#ef4444;font-size:12px;margin:10px 0 0;font-weight:600;">
            ⚠️ Change your password after first login.</p>
        </div>"""
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <p style="color:#475569;">You are successfully registered for
           <strong style="color:#1a2557;">{_e(event_title)}</strong>.</p>
        <div style="background:#f0fdf4;border:1px solid #86efac;border-radius:10px;
                    padding:16px;text-align:center;margin:16px 0;">
          <p style="color:#166534;font-size:13px;margin:0 0 6px;font-weight:700;">
            Your Ticket ID</p>
          <p style="font-family:monospace;font-size:22px;color:#1a2557;
                    font-weight:700;margin:0;">{_e(reg_id)}</p>
        </div>
        {credentials_block}
        <p style="color:#475569;font-size:13px;">
          Show this Ticket ID at the venue for check-in.
          {'Your QR code is attached.' if qr_bytes else ''}
        </p>
        <p style="margin-top:20px;">
          <a href="{_e(base)}/participant/dashboard"
             style="background:#1a2557;color:#fff;padding:10px 24px;
                    border-radius:8px;text-decoration:none;font-weight:700;">
            View My Dashboard →
          </a>
        </p>
        {_support_block(_ticket_support(reg_id))}
        {_cancel_block(cancel_url)}
    """, f"Registration Confirmed — {_e(event_title)}")

    atts = []
    if qr_bytes:
        atts.append({
            'filename': 'QR_Ticket.png',
            'name':     'QR_Ticket.png',
            'content':  base64.b64encode(qr_bytes).decode(),
            'data':     qr_bytes,
        })

    # Date and venue for the calendar invite, from the event if not given
    try:
        from models import db
        if db is not None and not (event_date or venue):
            reg_doc = db.collection('registrations').document(reg_id).get()
            if reg_doc.exists:
                reg_dict = reg_doc.to_dict()
                event_id = reg_dict.get('event_id')
                if event_id:
                    event_doc = db.collection('events').document(event_id).get()
                    if event_doc.exists:
                        event_dict = event_doc.to_dict()
                        event_date = event_dict.get('date_display') or event_dict.get('date') or ''
                        venue = event_dict.get('venue') or ''
                        from services_registration_state import later_last_day
                        last_day = later_last_day(event_dict)
    except Exception as e:
        logger.warning("Failed to fetch event date/venue for ICS ticket email attachment: %s", e)

    if event_date:
        try:
            ics_data = generate_ics_content(event_title, event_date, venue, last_day)
            ics_b64 = base64.b64encode(ics_data).decode()
            atts.append({
                'filename': 'invite.ics',
                'name':     'invite.ics',
                'content':  ics_b64,
                'data':     ics_data
            })
        except Exception as e:
            logger.warning("Failed to create ICS attachment for ticket email: %s", e)

    return _send(to_email, f"✅ Registered — {event_title}", html, atts or None, reg_id=reg_id)


def send_credentials_email(to_email: str, name: str, role: str,
                           password: str, category: str = '') -> bool:
    base = _base_url()
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <p style="color:#475569;">You have been appointed as
           <strong style="color:#1a2557;">{_e(role)}</strong>
           {f'for <strong>{_e(category)}</strong> events' if category else ''}.</p>
        <div style="background:#e8f0fe;border-radius:10px;padding:20px;margin:16px 0;">
          <table style="width:100%;font-size:14px;border-collapse:collapse;">
            <tr>
              <td style="color:#64748b;padding:8px 0;width:30%;">Login URL</td>
              <td><a href="{_e(base)}/login" style="color:#1a2557;font-weight:700;">
                {_e(base)}/login</a></td>
            </tr>
            <tr>
              <td style="color:#64748b;padding:8px 0;">Email</td>
              <td style="font-weight:700;color:#1a2557;">{_e(to_email)}</td>
            </tr>
            <tr>
              <td style="color:#64748b;padding:8px 0;">Password</td>
              <td style="font-family:monospace;font-size:20px;font-weight:700;
                         color:#c9a227;letter-spacing:2px;">{_e(password)}</td>
            </tr>
          </table>
        </div>
        <p style="color:#ef4444;font-size:13px;font-weight:600;">
          ⚠️ Change your password after first login.
        </p>
    """, f"Your Login — {_e(role)}")
    return _send(to_email, f"🔐 Your SapthaEvent Login — {role}", html)


def _for_how_long(seconds: int) -> str:
    """'15 minutes', '48 hours': how long an emailed link works."""
    if seconds % 3600 == 0:
        hours = seconds // 3600
        return f"{hours} hour{'' if hours == 1 else 's'}"
    minutes = max(1, seconds // 60)
    return f"{minutes} minute{'' if minutes == 1 else 's'}"


def send_password_reset_email(to_email: str, name: str, reset_url: str) -> bool:
    from services_accounts import RESET_MAX_AGE
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name or 'User')}</strong>,</p>
        <p style="color:#475569;">We received a request to reset your
           SapthaEvent password. Click the button below to set a new one.
           This link works once and expires in <strong>{_for_how_long(RESET_MAX_AGE)}</strong>.</p>
        <p style="text-align:center;margin:24px 0;">
          <a href="{_e(reset_url)}"
             style="background:#1a2557;color:#fff;padding:12px 32px;
                    border-radius:8px;text-decoration:none;font-weight:700;
                    display:inline-block;">
            Reset My Password →
          </a>
        </p>
        <p style="color:#64748b;font-size:12px;">
          If the button doesn't work, copy this link into your browser:<br>
          <span style="word-break:break-all;color:#1a2557;">{_e(reset_url)}</span>
        </p>
        <p style="color:#ef4444;font-size:12px;margin-top:18px;">
          Didn't request this? You can safely ignore this email — your
          password will remain unchanged.
        </p>
    """, "Password Reset Request")
    _log_link_without_mail('password reset', to_email, reset_url)
    return _send(to_email, "🔐 Reset your SapthaEvent password", html)


def _registration_block(registration: dict) -> str:
    """The registration a new account's single email confirms (UPG-152)."""
    rows = ''
    for label, key in (('Event', 'event_title'), ('Date', 'event_date'), ('Venue', 'venue'),
                       ('Team', 'team_name'), ('Registration ID', 'reg_id')):
        said = registration.get(key)
        if said and key == 'event_date':         # every day of it (UPG-746)
            last = registration.get('last_day')
            said = day_text(said) + (f' to {day_text(last)}' if last else '')
        if said:
            rows += (f"<tr><td style='color:#64748b;padding:4px 0;width:35%;'>{label}</td>"
                     f"<td style='font-weight:600;color:#1a2557;'>{_e(said)}</td></tr>")
    heading = registration.get('heading') or 'Registration confirmed'
    return f"""
        <div style="background:#f0fdf4;border:1px solid #86efac;border-radius:10px;padding:16px;margin:16px 0;">
          <p style="color:#166534;font-size:13px;margin:0 0 10px;font-weight:700;">✅ {_e(heading)}</p>
          <table style="width:100%;font-size:14px;border-collapse:collapse;">{rows}</table>
        </div>"""


def send_set_password_email(to_email: str, name: str, set_password_url: str,
                            reason: str = '', registration: dict | None = None) -> bool:
    """New account (a registration, a walk-in, or staff someone appointed):
    one-time link to choose a password. No password is ever emailed (UPG-33).
    With `registration`, this is the only email a new registrant gets: it
    confirms the registration too (UPG-152)."""
    from services_accounts import SET_PASSWORD_MAX_AGE
    reason = reason or 'when you registered for an event'
    title = (registration or {}).get('event_title', '')
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name or 'User')}</strong>,</p>
        {_registration_block(registration) if registration else ''}
        {_instructions_block((registration or {}).get('instructions'))}
        {_support_block((registration or {}).get('support_email') or '')}
        <p style="color:#475569;">A SapthaEvent account was created for this
           email {_e(reason)}. Choose a password, then log in with this email
           and that password. This link works once and expires in
           <strong>{_for_how_long(SET_PASSWORD_MAX_AGE)}</strong>.</p>
        <p style="text-align:center;margin:24px 0;">
          <a href="{_e(set_password_url)}"
             style="background:#1a2557;color:#fff;padding:12px 32px;
                    border-radius:8px;text-decoration:none;font-weight:700;
                    display:inline-block;">
            Set My Password →
          </a>
        </p>
        <p style="color:#64748b;font-size:12px;">
          If the button doesn't work, copy this link into your browser:<br>
          <span style="word-break:break-all;color:#1a2557;">{_e(set_password_url)}</span>
        </p>
        <p style="color:#ef4444;font-size:12px;margin-top:18px;">
          Not expecting this? You can ignore this email; nobody can log in to
          the account without this link.
        </p>
    """, "Set Your Password")
    _log_link_without_mail('set-password', to_email, set_password_url)
    subject = "🔐 Set your SapthaEvent password"
    atts = None
    if registration:
        subject = f"Registration Confirmed — {title}" if title else subject
        if registration.get('event_date'):
            try:
                ics = generate_ics_content(title, registration['event_date'], registration.get('venue', ''),
                                           registration.get('last_day') or '')
                atts = [{'filename': 'invite.ics', 'name': 'invite.ics',
                         'content': base64.b64encode(ics).decode(), 'data': ics}]
            except Exception as exc:
                logger.warning("Failed to create the calendar invite for a registration email: %s", exc)
    return _send(to_email, subject, html, attachments=atts)


def send_member_confirm_email(to_email: str, name: str, lead: str, team: str, event_title: str,
                              url: str, needs_password: bool = True) -> bool:
    """A team member the lead listed: confirm the email and get a portal
    login, to see the team and their own certificate (UPG-207). One link,
    48 hours; a newer one replaces it."""
    from services_team_confirm import MAX_AGE
    action = ("Confirm and set your password" if needs_password else "Sign in to confirm")
    what = ("Confirm it's you by choosing a password; then log in with this email and that password."
            if needs_password else
            "You already have a SapthaEvent account: sign in from this link to confirm it's you.")
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name or 'Participant')}</strong>,</p>
        <p style="color:#475569;"><strong>{_e(lead)}</strong> added you to
           {f'team <strong>{_e(team)}</strong> for ' if team else ''}<strong style="color:#1a2557;">{_e(event_title)}</strong>.</p>
        <p style="color:#475569;">{_e(what)} You'll then see the team, and your own certificate
           once it's issued. This link expires in <strong>{_for_how_long(MAX_AGE)}</strong>.</p>
        <p style="text-align:center;margin:24px 0;">
          <a href="{_e(url)}"
             style="background:#1a2557;color:#fff;padding:12px 32px;border-radius:8px;
                    text-decoration:none;font-weight:700;display:inline-block;">{_e(action)} →</a>
        </p>
        <p style="color:#64748b;font-size:12px;">
          If the button doesn't work, copy this link into your browser:<br>
          <span style="word-break:break-all;color:#1a2557;">{_e(url)}</span>
        </p>
        <p style="color:#ef4444;font-size:12px;margin-top:18px;">
          Not you? Ignore this email and tell the team lead; nothing happens unless the link is used.
        </p>
    """, "Confirm your team place")
    _log_link_without_mail('team member confirmation', to_email, url)
    return _send(to_email, f"Confirm your place in {team or 'the team'} — {event_title}", html)


def send_add_members_window_email(to_email: str, name: str, team: str, event_title: str,
                                  closes: str, reg_id: str) -> bool:
    """The organiser opened the event, after registration closed, for teams
    to add members until `closes` (UPG-250). To the lead of a team with room."""
    url = f"{_base_url()}/teams/{reg_id}#add-member"
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name or 'Team lead')}</strong>,</p>
        <p style="color:#475569;">Registration for <strong style="color:#1a2557;">{_e(event_title)}</strong> has
           closed, but the organiser has opened it for team changes until
           <strong>{_e(closes)}</strong>. {f'Team <strong>{_e(team)}</strong> has' if team else 'Your team has'}
           room for more members.</p>
        <p style="color:#475569;">Add them from your team page, or share your invite code with them.
           After that time the team can't change.</p>
        <p style="text-align:center;margin:24px 0;">
          <a href="{_e(url)}"
             style="background:#1a2557;color:#fff;padding:12px 32px;border-radius:8px;
                    text-decoration:none;font-weight:700;display:inline-block;">Open my team page →</a>
        </p>
    """, "Add members to your team")
    return _send(to_email, f"Add members until {closes} — {event_title}", html)


def send_payment_receipt_email(to_email: str, name: str, event_title: str, amount,
                               reg_id: str, payment_id: str = '', paid_on: str = '') -> bool:
    """The receipt after a verified payment (UPG-30)."""
    import html as _html
    e = lambda v: _html.escape(str(v or ''))  # noqa: E731
    rows = [('Event', event_title), ('Amount paid', rupees(amount)), ('Registration', reg_id),
            ('Payment ID', payment_id), ('Paid on', paid_on or __import__('datetime').date.today().isoformat())]
    table = ''.join(
        f'<tr><td style="padding:6px 0;color:#64748b;">{e(label)}</td>'
        f'<td style="padding:6px 0;text-align:right;font-weight:700;color:#0f172a;">{e(value)}</td></tr>'
        for label, value in rows if value)
    body = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{e(name) or 'Participant'}</strong>,</p>
        <p style="color:#475569;">We received your payment. Keep this email as your receipt.</p>
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;">{table}</table>
        <p style="color:#64748b;font-size:12px;">Your ticket: {e(_base_url())}/ticket/{e(reg_id)}</p>
    """, "Payment Receipt")
    return _send(to_email, f"🧾 Payment receipt — {event_title}", body, reg_id=reg_id)


def send_refund_email(to_email: str, name: str, event_title: str, amount, reg_id: str,
                      refund_id: str = '') -> bool:
    """The event was cancelled and the payment refunded (UPG-51)."""
    import html as _html
    e = lambda v: _html.escape(str(v or ''))  # noqa: E731
    body = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{e(name) or 'Participant'}</strong>,</p>
        <p style="color:#475569;"><strong>{e(event_title)}</strong> was cancelled, so we have refunded
           your payment of <strong>{e(rupees(amount))}</strong> (registration {e(reg_id)}).</p>
        <p style="color:#475569;">Razorpay refund reference: <strong>{e(refund_id) or '—'}</strong>.
           Refunds usually reach your account in 5–7 working days.</p>
    """, "Refund")
    return _send(to_email, f"Refund — {event_title} was cancelled", body, reg_id=reg_id)


def send_appointment_email(to_email: str, name: str, role: str,
                           event_title: str, student: bool = False) -> bool:
    base = _base_url()
    # A student keeps their account and tickets (UPG-630)
    how = ('<p style="color:#475569;">Sign in with your student account, as you do now. '
           "Your tickets stay where they are, and the menu has this event's pages.</p>" if student else '')
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <p style="color:#475569;">You have been appointed as
           <strong style="color:#1a2557;">{_e(role)}</strong>
           for <strong>{_e(event_title)}</strong>.</p>
        {how}
        <p style="margin-top:20px;">
          <a href="{_e(base)}/login"
             style="background:#c9a227;color:#fff;padding:10px 24px;
                    border-radius:8px;text-decoration:none;font-weight:700;">
            Login to Dashboard →
          </a>
        </p>
    """, f"Appointment — {_e(event_title)}")
    return _send(to_email, f"📋 Appointed as {role} — {event_title}", html)


def send_result_email(to_email: str, name: str, event_title: str,
                      rank: int, score: 'float | str | None') -> bool:   # "8.5 (…)" with a penalty (UPG-712)
    rank_labels = {1: '🥇 1st Place', 2: '🥈 2nd Place', 3: '🥉 3rd Place'}
    rank_text   = rank_labels.get(rank, f'Rank {rank}')
    # A tournament's result is a place, without a score (UPG-342)
    score_line = ('' if score is None else '<p style="color:#1a2557;font-weight:700;font-size:16px;margin:0;">'
                  f'Final Score: {_e(score)}</p>')
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <div style="background:#f0fdf4;border:1px solid #86efac;border-radius:10px;
                    padding:24px;text-align:center;margin:16px 0;">
          <p style="font-size:32px;margin:0 0 6px;">{rank_text}</p>
          {score_line}
        </div>
        <p style="color:#475569;">Congratulations in
           <strong>{_e(event_title)}</strong>!
           Your certificate is in a separate email.</p>
    """, f"🏆 Results — {_e(event_title)}")
    return _send(to_email, f"🏆 Results — {event_title}", html)


def _team_label(name):
    from services_registration_state import team_label   # "Team Phoenix", never "Team Team Phoenix" (UPG-377)
    return team_label(name)


def send_hackathon_result_email(to_email: str, name: str, event_title: str, team_name: str,
                                result: str, rank=None, score=None, portal_url: str = '',
                                page_name: str = 'hackathon page') -> bool:
    """The one result email a hackathon team's lead gets (UPG-194): the
    team's outcome and a link to the hackathon page, where the winners and
    certificates are."""
    rank_line = f"Rank {_e(rank)}" + (f" · score {_e(score)}" if score is not None else '') if rank else ''
    link = (f'<p style="text-align:center;margin:20px 0;"><a href="{_e(portal_url)}" '
            'style="background:#1a2557;color:#fff;padding:12px 22px;border-radius:8px;'
            'text-decoration:none;font-weight:700;">Open the ' + _e(page_name) + '</a></p>') if portal_url else ''
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <p style="color:#475569;">The results of <strong>{_e(event_title)}</strong> are out.</p>
        <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;
                    padding:20px;text-align:center;margin:16px 0;">
          <p style="color:#64748b;margin:0 0 4px;">{_e(_team_label(team_name) or name)}</p>
          <p style="font-size:24px;font-weight:800;color:#1a2557;margin:0;">{_e(result)}</p>
          {f'<p style="color:#475569;margin:6px 0 0;">{rank_line}</p>' if rank_line else ''}
        </div>
        <p style="color:#475569;">The winners, your team's certificates and the rest of the
           results are on the {_e(page_name)}. Please share this with your team.</p>
        {link}
    """, f"Results — {_e(event_title)}")
    return _send(to_email, f"Results — {event_title}", html)


def send_email_notification(to_email: str, subject: str, message: str,
                            event_name: str = 'SapthaEvent') -> bool:
    """A plain notice (event changed or cancelled, services_automation's email
    channel). The message is text: it's escaped, never read as HTML."""
    import html as _html
    body = _html_wrapper(f"""
        <div style="color:#475569;font-size:14px;line-height:1.8;white-space:pre-line;">{_html.escape(message)}</div>
    """, _html.escape(subject or event_name))
    return _send(to_email, subject, body)


def send_broadcast_email(to_list: list, subject: str,
                         message: str, event_title: str = '') -> bool:
    html = _html_wrapper(f"""
        <div style="color:#475569;font-size:14px;line-height:1.8;white-space:pre-line;">
          {_e(message)}
        </div>
    """, subject)
    success = True
    for email in to_list:
        if email:
            if not _send(email, subject, html):
                success = False
    return success


def _send_cert_email(to_email: str, student_name: str,
                     event_title: str, cert_type: str,
                     rank: int, score: float,
                     pdf_bytes: bytes, reg_id: str | None = None,
                     certificate_id: str | None = None) -> bool:
    rank_labels = {1: '🥇 1st Place Winner', 2: '🥈 2nd Place Winner', 3: '🥉 3rd Place Winner'}
    if cert_type == 'winner':
        subject  = f"🏆 Your Achievement Certificate — {event_title}"
        cert_label = rank_labels.get(rank, f"Rank {rank} Winner")
        cert_color = "#d97706"  # gold/amber
    else:
        subject  = f"🎓 Your Participation Certificate — {event_title}"
        cert_label = "Participation"
        cert_color = "#1d4ed8"  # blue

    base = _base_url().rstrip('/')
    title_html, name_html = _e(event_title), _e(student_name)        # shown as text (UPG-133)
    # The certificate's own ID when it has one (UPG-06), else the registration's
    verify_id = certificate_id or reg_id
    verify_url = f"{base}/verify/{verify_id}" if verify_id else "#"

    verified_block = ""
    if reg_id:
        verified_block = f"""
        <!-- Verified Achievement Details -->
        <div style="background-color: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 12px; overflow: hidden; margin: 24px 0;">
          <div style="background-color: #1a2557; padding: 10px 16px; color: #ffffff; font-size: 11px; font-weight: 800; letter-spacing: 1px; text-transform: uppercase;">
            Verified Achievement Details
          </div>
          <div style="padding: 16px; font-size: 13px;">
            <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse: collapse;">
              <tr>
                <td style="padding: 6px 0; color: #64748b; text-transform: uppercase; font-weight: 700; font-size: 12px;">Certificate Type</td>
                <td style="padding: 6px 0; color: {cert_color}; font-weight: 700; text-align: right;">{cert_label}</td>
              </tr>
              <tr>
                <td style="padding: 6px 0; color: #64748b; text-transform: uppercase; font-weight: 700; font-size: 12px;">Certificate ID</td>
                <td style="padding: 6px 0; font-family: monospace; color: #0f172a; font-weight: 700; text-align: right;">{_e(reg_id)}</td>
              </tr>
            </table>
          </div>
        </div>
        """

    button_block = f"""
    <div style="text-align: center; margin: 30px 0;">
      <a href="{_e(verify_url)}" style="background-color: #1d4ed8; color: #ffffff; padding: 14px 32px; border-radius: 8px; text-decoration: none; font-weight: 700; display: inline-block; box-shadow: 0 4px 12px rgba(29, 78, 216, 0.25);">
        Claim Your Certificate
      </a>
    </div>
    """

    secure_note = ""
    if reg_id:
        secure_note = f"""
        <div style="background-color: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px; padding: 16px; margin: 24px 0; font-size: 13px; color: #166534;">
          <span style="background-color: #166534; color: #ffffff; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 800; text-transform: uppercase; margin-right: 8px; vertical-align: middle;">Secure</span>
          <strong>Verify Your Certificate:</strong> This credential is cryptographically signed and can be verified via the link below:<br>
          <a href="{_e(verify_url)}" style="color: #15803d; word-break: break-all; font-weight: 600; text-decoration: underline; display: block; margin-top: 8px;">{_e(verify_url)}</a>
        </div>
        """

    content = f"""
    <h3 style="color:#0f172a; font-size:20px; font-weight:700; margin-top:0; margin-bottom:16px;">Your Certificate Is Ready 🚀</h3>
    <p style="margin-bottom: 20px;">
      Thank you for participating in <strong>{title_html}</strong>. Your creativity, speed, and technical skills made the event truly unforgettable.
    </p>

    <p style="font-size:18px; color:#1d4ed8; font-weight:700; margin: 24px 0;">
      Congratulations, {name_html}!
    </p>

    <p>
      We're excited to officially award you a certificate for your participation in <strong>{title_html}</strong>. Your contribution and enthusiasm helped make this event an incredible experience.
    </p>

    {verified_block}
    {button_block}
    {secure_note}

    <p style="margin-top: 30px; border-top: 1px solid #e2e8f0; padding-top: 20px; color:#64748b;">
      &mdash; <strong>Team SapthaEvent</strong><br>
      <span style="font-size: 12px;">Sapthagiri NPS University</span>
    </p>
    """

    html = _html_wrapper(content, f"Certificate Ready — {title_html}")

    safe  = event_title.replace(' ', '_')[:35]
    label = 'Achievement' if cert_type == 'winner' else 'Participation'
    b64   = base64.b64encode(pdf_bytes).decode()
    fname = f"Certificate_{label}_{safe}.pdf"

    atts = [{'filename': fname, 'name': fname, 'content': b64, 'data': pdf_bytes}]
    return _send(to_email, subject, html, atts, reg_id=reg_id)



def send_room_assignment_email(to_email: str, name: str, event_title: str,
                               room_name: str, event_date: str = '',
                               event_time: str = '', venue: str = '') -> bool:
    details = ''
    if event_date:
        details += (f"<tr><td style='color:#64748b;padding:6px 0;width:30%;'>Date</td>"
                    f"<td style='font-weight:600;color:#1a2557;'>📅 {_e(day_text(event_date))}</td></tr>")
    if event_time:
        details += (f"<tr><td style='color:#64748b;padding:6px 0;'>Time</td>"
                    f"<td style='font-weight:600;color:#1a2557;'>🕐 {_e(event_time)}</td></tr>")
    if venue:
        details += (f"<tr><td style='color:#64748b;padding:6px 0;'>Venue</td>"
                    f"<td style='font-weight:600;color:#1a2557;'>📍 {_e(venue)}</td></tr>")
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <p style="color:#475569;">Your room assignment for
           <strong style="color:#1a2557;">{_e(event_title)}</strong> is confirmed.</p>
        <div style="background:#f0fdf4;border:2px solid #86efac;border-radius:12px;
                    padding:24px;text-align:center;margin:16px 0;">
          <p style="color:#64748b;font-size:12px;margin:0 0 8px;font-weight:700;
                    text-transform:uppercase;letter-spacing:.5px;">Your Assigned Room</p>
          <p style="font-family:monospace;font-size:34px;font-weight:800;
                    color:#15803d;margin:0;">{_e(room_name)}</p>
        </div>
        <div style="background:#f8fafc;border-radius:10px;padding:16px;margin:16px 0;">
          <table style="width:100%;font-size:14px;border-collapse:collapse;">{details}</table>
        </div>
        <p style="color:#475569;font-size:13px;">
          Please report directly to your assigned room on the event day.
          Carry your QR ticket for check-in at the room entrance.
        </p>
    """, f"Room Assignment — {_e(event_title)}")
    return _send(to_email, f"🏛️ Your Room: {room_name} — {event_title}", html)


def send_advancement_email(to_email: str, name: str, event_title: str,
                           next_round: int, room_name: str = '',
                           event_time: str = '') -> bool:
    room_block = ''
    if room_name:
        room_block = f"""
        <div style="background:#eff6ff;border:1px solid #93c5fd;border-radius:10px;
                    padding:16px;margin:12px 0;text-align:center;">
          <p style="color:#1d4ed8;font-size:11px;margin:0 0 6px;font-weight:700;
                    text-transform:uppercase;letter-spacing:.5px;">Round {_e(next_round)} Room</p>
          <p style="font-family:monospace;font-size:26px;font-weight:800;
                    color:#1a2557;margin:0;">{_e(room_name)}</p>
        </div>"""
    time_note = (f"<p style='color:#475569;font-size:13px;'>Report time: "
                 f"<strong>{_e(event_time)}</strong></p>") if event_time else ''
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <div style="background:#f0fdf4;border:2px solid #86efac;border-radius:12px;
                    padding:20px;text-align:center;margin:16px 0;">
          <p style="font-size:30px;margin:0 0 8px;">🎉</p>
          <p style="color:#15803d;font-weight:800;font-size:18px;margin:0 0 6px;">Congratulations!</p>
          <p style="color:#475569;margin:0;">You have advanced to
             <strong>Round {_e(next_round)}</strong> of
             <strong style="color:#1a2557;">{_e(event_title)}</strong>!</p>
        </div>
        {room_block}
        {time_note}
        <p style="color:#475569;font-size:13px;">Keep up the great work — best of luck in the next round!</p>
    """, f"Round {_e(next_round)} Advancement — {_e(event_title)}")
    return _send(to_email, f"🎉 You advanced to Round {next_round}! — {event_title}", html)


def send_round_not_qualified_email(to_email: str, name: str, event_title: str,
                                   round_num: int, absent: bool = False) -> bool:
    """A team that doesn't go on after a round (UPG-149)."""
    reason = ("Your team wasn't marked present in this round, so it can't go on."
              if absent else "Your team's score in this round didn't reach the qualifying mark.")
    html = _html_wrapper(f"""
        <p style="color:#475569;">Dear <strong>{_e(name)}</strong>,</p>
        <p style="color:#475569;">Thank you for taking part in
           <strong style="color:#1a2557;">{_e(event_title)}</strong>.
           Round {_e(round_num)} is over, and your team hasn't qualified for the next round.</p>
        <p style="color:#475569;font-size:13px;">{_e(reason)}</p>
        <p style="color:#475569;font-size:13px;">Your participation still counts: it stays on your
           dashboard, and certificates follow the event's rules.</p>
    """, f"Round {_e(round_num)} result — {_e(event_title)}")
    return _send(to_email, f"Round {round_num} result — {event_title}", html)


def generate_ics_content(event_title: str, date_val: str, venue: str = '', last_day: str = '') -> bytes:
    """
    Generate an RFC 5545 compliant .ics calendar invite as bytes.
    Accepts ISO dates '2026-06-15' or display dates like 'June 15, 2026 — 9:00 AM'.
    `last_day` ('2026-06-17') is the last day of an event longer than a day (UPG-746).
    """
    import re
    import datetime

    # Parse date and time
    time_str = "09:00 AM"
    date_str = date_val.strip()

    if "—" in date_val:
        parts = date_val.split("—")
        date_str = parts[0].strip()
        time_str = parts[1].strip()

    # Check if ISO format YYYY-MM-DD
    iso_match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", date_str)
    if iso_match:
        year, month, day = map(int, iso_match.groups())
    else:
        # Try to parse monthly displays, e.g. "June 15, 2026"
        try:
            parsed_date = datetime.datetime.strptime(date_str, "%B %d, %Y")
            year, month, day = parsed_date.year, parsed_date.month, parsed_date.day
        except Exception:
            try:
                parsed_date = datetime.datetime.strptime(date_str, "%b %d, %Y")
                year, month, day = parsed_date.year, parsed_date.month, parsed_date.day
            except Exception:
                # Fallback to today
                today = datetime.date.today()
                year, month, day = today.year, today.month, today.day

    # Parse time
    hour = 9
    minute = 0
    time_match = re.search(r"(\d+):(\d+)\s*(AM|PM)", time_str, re.IGNORECASE)
    if time_match:
        h, m, ampm = time_match.groups()
        hour = int(h)
        minute = int(m)
        if ampm.upper() == "PM" and hour < 12:
            hour += 12
        elif ampm.upper() == "AM" and hour == 12:
            hour = 0

    # Format DTSTART (YYYYMMDDTHHMMSS)
    dtstart = f"{year:04d}{month:02d}{day:02d}T{hour:02d}{minute:02d}00"

    # DTEND is default 3 hours later, capped at 23:59:00
    end_hour = min(23, hour + 3)
    dtend = f"{year:04d}{month:02d}{day:02d}T{end_hour:02d}{minute:02d}00"
    later = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(last_day or ''))
    if later and ''.join(later.groups()) > dtstart[:8]:
        dtend = ''.join(later.groups()) + dtend[8:]

    # Generate unique UID
    import uuid
    uid = f"{uuid.uuid4()}@saptha-event-portal"
    dtstamp = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")

    def clean(text):
        if not text:
            return ""
        return text.replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")

    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SapthaEvent//Event Portal//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"SUMMARY:{clean(event_title)}",
        f"UID:{uid}",
        "SEQUENCE:0",
        "STATUS:CONFIRMED",
        f"DTSTART:{dtstart}",
        f"DTEND:{dtend}",
        f"DTSTAMP:{dtstamp}",
        f"LOCATION:{clean(venue)}",
        f"DESCRIPTION:Calendar invite for {clean(event_title)}.",
        "END:VEVENT",
        "END:VCALENDAR"
    ]
    return "\r\n".join(ics_lines).encode("utf-8")


def send_certificate_issued_email(to_email: str, name: str, event_title: str, type_title: str, number: str,
                                  download_url: str, verify_url: str, link_days: int) -> bool:
    """A certificate is ready (UPG-125): a signed download link that expires,
    and the public verification page. Every value is escaped (UPG-133)."""
    content = f"""
    <h3 style="color:#0f172a; font-size:20px; font-weight:700; margin-top:0;">Your certificate is ready</h3>
    <p>Dear {_e(name)},</p>
    <p>Your <strong>{_e(type_title)}</strong> for <strong>{_e(event_title)}</strong> has been issued.</p>
    <div style="text-align:center; margin:28px 0;">
      <a href="{_e(download_url)}" style="background-color:#1d4ed8; color:#ffffff; padding:14px 32px; border-radius:8px;
         text-decoration:none; font-weight:700; display:inline-block;">Download your certificate (PDF)</a>
    </div>
    <p style="font-size:13px; color:#475569;">This download link works for {int(link_days)} days. After that, sign in
      and open <strong>My certificates</strong> to download it again.</p>
    <p style="font-size:13px; color:#475569;">Certificate number <strong style="font-family:monospace;">{_e(number)}</strong>.
      Anyone can check it at <a href="{_e(verify_url)}">{_e(verify_url)}</a>.</p>
    <p style="margin-top:30px; border-top:1px solid #e2e8f0; padding-top:20px; color:#64748b;">&mdash; Team SapthaEvent</p>
    """
    return _send(to_email, f"Your certificate: {event_title}", _html_wrapper(content, f"Certificate: {_e(event_title)}"))


def send_certificate_reminder_email(to_email: str, name: str, event_title: str, certificates: list, mine_url: str,
                                    link_days: int, last: bool) -> bool:
    """To somebody who hasn't opened their certificates yet (UPG-822): one email for all
    of an event, each certificate a dict with `title`, `number` and `url`."""
    one = len(certificates) == 1
    buttons = ''.join(f"""
      <p style="text-align:center; margin:18px 0;"><a href="{_e(c['url'])}" style="background-color:#1d4ed8; color:#ffffff;
         padding:14px 32px; border-radius:8px; text-decoration:none; font-weight:700; display:inline-block;">Download your
         {_e(c['title'][:1].lower() + c['title'][1:])} (PDF)</a><br>
         <span style="font-size:13px; color:#475569;">Number <span style="font-family:monospace;">{_e(c['number'])}</span></span></p>"""
                      for c in certificates)
    content = f"""
    <h3 style="color:#0f172a; font-size:20px; font-weight:700; margin-top:0;">Your {'certificate is' if one else 'certificates are'} waiting for you</h3>
    <p>Dear {_e(name)},</p>
    <p>You haven't opened your {'certificate' if one else f'{len(certificates)} certificates'} for
      <strong>{_e(event_title)}</strong> yet. Here {'it is' if one else 'they are'} again:</p>
    {buttons}
    <p style="font-size:13px; color:#475569;">{'This link works' if one else 'These links work'} for {int(link_days)} days. After that, sign in and
      open <a href="{_e(mine_url)}">My certificates</a>.</p>
    <p style="font-size:13px; color:#475569;">{'This is the last reminder.' if last else
                                               'Once you have opened it, you get no more reminders.' if one else
                                               'Once you have opened them, you get no more reminders.'}</p>
    <p style="margin-top:30px; border-top:1px solid #e2e8f0; padding-top:20px; color:#64748b;">&mdash; Team SapthaEvent</p>
    """
    return _send(to_email, f"Reminder: your certificate{'' if one else 's'} for {event_title}",
                 _html_wrapper(content, f"Certificate: {_e(event_title)}"))
