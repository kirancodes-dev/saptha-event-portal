"""
tasks/scheduled_tasks.py — Celery Beat scheduled jobs
======================================================
These tasks replace APScheduler running inside the web workers.
Self-hosted, they run in the celery-beat container (schedule in
celery_app.py). On a single web service (Cloud Run), an outside scheduler
calls them through POST /internal/cron/<job> (routes_cron.py, UPG-07).

Jobs:
  send_24h_reminders   — every hour: email + WhatsApp for tomorrow's events
  run_event_lifecycle  — every 6h: close registration, complete past events
  run_job              — clean-up, NAAC reminders, testimonials, hourly follow-ups
  log_backup_ping      — daily 01:30 IST: remind ops to verify GCS backup
"""

import logging
import datetime
from celery_app import celery
from models import db
# Statuses an event runs in (reminders, lifecycle) and takes registrations in;
# `active` is the old single "running" status (UPG-43).
from services_workflow import EVENT_DAY_STATUSES as RUNNING, REGISTRATION_OPEN_STATUSES as REGISTRATION_OPEN
from utils import venue_label  # never an invented place (UPG-111)
import services_entry
from services_registration_state import day_text

logger = logging.getLogger(__name__)


def _base_url() -> str:
    """Every link in a scheduled email starts with BASE_URL (BLK-16, UPG-46)."""
    from utils_email import _base_url as base
    return base()


def _e(value) -> str:
    """Escape a value put into an email's HTML (UPG-50)."""
    import html as _html
    return _html.escape(str(value if value is not None else ''))


@celery.task(
    bind=True,
    queue='default',
    max_retries=2,
    default_retry_delay=300,
    name='tasks.scheduled_tasks.send_24h_reminders',
    time_limit=3600,
)
def send_24h_reminders(self):
    """
    Scan Firestore for events starting tomorrow (IST).
    For each confirmed registrant who hasn't been reminded, queue
    individual email + WhatsApp reminder tasks.
    """
    try:

        from services_registration_state import later_last_day
        from tasks.email_tasks import send_ticket_email_task
        from tasks.notification_tasks import send_reminder_whatsapp_task

        ist_now      = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
        tomorrow_str = (ist_now + datetime.timedelta(days=1)).strftime('%Y-%m-%d')

        logger.info("send_24h_reminders: scanning for events on %s", tomorrow_str)

        events_ref = db.collection('events').where('status', 'in', list(RUNNING)).stream()
        events_tomorrow = [
            {**doc.to_dict(), 'id': doc.id}
            for doc in events_ref
            if str((doc.to_dict() or {}).get('date', ''))[:10] == tomorrow_str
        ]

        if not events_tomorrow:
            logger.info("send_24h_reminders: no events tomorrow")
            return {'queued_emails': 0, 'queued_wa': 0}

        queued_emails = queued_wa = skipped = 0

        for event in events_tomorrow:
            event_id    = event['id']
            event_title = event.get('title', 'Event')
            event_date  = event.get('date', tomorrow_str)
            venue       = venue_label(event)

            regs = db.collection('registrations').where('event_id', '==', event_id).stream()

            for reg_doc in regs:
                reg    = reg_doc.to_dict()
                reg_id = reg.get('reg_id') or reg_doc.id   # the ID on the ticket page

                if reg.get('ticket_sent'):
                    skipped += 1
                    continue
                if reg.get('status', '') not in ('Confirmed', 'Paid', 'Free', ''):
                    continue
                if reg.get('is_eliminated'):
                    continue
                if services_entry.left_out(event, reg):   # not on the SPOC's entry list (UPG-214)
                    continue

                # The entry ticket (with the QR) to the lead and every team
                # member, once each (UPG-48); ticket_sent_to remembers who has it
                from services_recipients import registration_people
                import services_hackathon
                # A portal-only event: the ticket is on the portal, no email (UPG-195)
                by_email = services_hackathon.email_allowed(event, 'ticket')
                if not by_email:
                    services_hackathon.notify(db, event, reg, f"Tomorrow: {event_title}",
                                              f"Your entry ticket with its QR is ready. {venue}".strip(),
                                              link=f"/ticket/{reg_id}", kind='event_reminder')
                already = set(reg.get('ticket_sent_to') or [])
                for email, name, phone in registration_people(reg):
                    if email in already:
                        continue
                    if by_email:
                        send_ticket_email_task.delay(
                            to_email=email,
                            name=name,
                            event_title=event_title,
                            reg_id=reg_id,
                            event_date=event_date,
                            last_day=later_last_day(event),
                            venue=venue,
                            with_qr=True,
                        )
                        queued_emails += 1
                    try:   # a copy on the person's browsers, once (UPG-157)
                        import services_push
                        services_push.send_once(db, email, f"reminder_{reg_id}", f"Tomorrow: {event_title}",
                                                f"Your entry ticket is ready. {venue}".strip(), f"/ticket/{reg_id}")
                    except Exception:
                        logger.warning("Reminder push failed for %s", email, exc_info=True)
                    if phone:   # the task sends the template once, opted-in only, under the cap (UPG-147)
                        send_reminder_whatsapp_task.delay(
                            phone=phone,
                            name=name,
                            event_title=event_title,
                            event_date=event_date,
                            venue=venue,
                            reg_id=reg_id,
                        )
                        queued_wa += 1
                    already.add(email)

                try:
                    db.collection('registrations').document(reg_id).update({
                        'ticket_sent':    True,
                        'ticket_sent_to': sorted(already),
                        'ticket_sent_at': datetime.datetime.utcnow().isoformat(),
                    })
                except Exception:
                    pass

        # ── Coordinator day-before briefing ──────────────────────
        briefings_sent = 0
        for event in events_tomorrow:
            event_id    = event['id']
            if event.get('coord_briefing_sent'):
                continue

            title    = event.get('title', 'Event')
            date_str = day_text(event.get('date', tomorrow_str))
            time_str = event.get('time', 'TBD')
            venue    = venue_label(event)
            reg_count = int(event.get('registration_count', 0) or 0)
            max_cap   = int((event.get('limits') or {}).get('max_participants', 0) or 0)
            cap_line  = f"{reg_count} / {max_cap}" if max_cap else str(reg_count)

            coord_emails = set()
            for s in event.get('staff', []):
                if s.get('role') in ('EventCoordinator', 'Coordinator') and s.get('email'):
                    coord_emails.add(s['email'])
            for e in event.get('coordinators', []):
                if isinstance(e, str):
                    coord_emails.add(e)

            for coord_email in coord_emails:
                coord_doc = db.collection('users').document(coord_email).get()
                coord_name = (coord_doc.to_dict() or {}).get('name', coord_email.split('@')[0].title()) if coord_doc.exists else coord_email.split('@')[0].title()

                subject = f"📋 Briefing: {title} — Tomorrow, {date_str}"
                body_html = f"""<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:#f4f7f6;font-family:Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 16px;">
<table width="560" cellpadding="0" cellspacing="0" style="background:#fff;border-radius:14px;border:1px solid #e2e8f0;max-width:560px;">
  <tr><td style="background:#1a2557;padding:28px 32px 22px;border-radius:14px 14px 0 0;">
    <div style="display:inline-block;background:#c9a45e;color:#fff;font-size:10px;font-weight:800;letter-spacing:1px;padding:3px 10px;border-radius:100px;margin-bottom:10px;">COORDINATOR BRIEFING</div>
    <h2 style="margin:0;font-size:20px;color:#fff;">{_e(title)}</h2>
    <p style="margin:6px 0 0;font-size:13px;color:rgba(255,255,255,.7);">Happening Tomorrow</p>
  </td></tr>
  <tr><td style="padding:28px 32px;">
    <p style="font-size:15px;color:#1e293b;">Hello <strong>{_e(coord_name)}</strong>,</p>
    <p style="font-size:14px;color:#475569;line-height:1.6;">You are assigned as Event Coordinator for <strong>{_e(title)}</strong> happening <strong>tomorrow</strong>. Here is your event briefing.</p>
    <table width="100%" style="background:#f8fafc;border-radius:10px;border:1px solid #e2e8f0;margin:20px 0;">
      <tr><td style="padding:12px 20px;border-bottom:1px solid #e2e8f0;">
        <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;font-weight:700;">Date &amp; Time</span><br>
        <strong style="color:#1a2557;">📅 {_e(date_str)} &nbsp;⏰ {_e(time_str)}</strong>
      </td></tr>
      <tr><td style="padding:12px 20px;border-bottom:1px solid #e2e8f0;">
        <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;font-weight:700;">Venue</span><br>
        <strong style="color:#1a2557;">📍 {_e(venue)}</strong>
      </td></tr>
      <tr><td style="padding:12px 20px;">
        <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;font-weight:700;">Registered Participants</span><br>
        <strong style="color:#1a2557;">👥 {_e(cap_line)}</strong>
      </td></tr>
    </table>
    <p style="font-size:13px;font-weight:700;color:#1a2557;margin-bottom:10px;">📋 Day-of Checklist</p>
    <table width="100%" style="background:#f0f9ff;border-radius:10px;border:1px solid #bae6fd;margin-bottom:20px;">
      <tr><td style="padding:14px 20px;">
        <p style="margin:0 0 8px;font-size:13px;color:#0c4a6e;">☐ &nbsp;Arrive 45 minutes before start time</p>
        <p style="margin:0 0 8px;font-size:13px;color:#0c4a6e;">☐ &nbsp;Set up QR scanner at entry gate</p>
        <p style="margin:0 0 8px;font-size:13px;color:#0c4a6e;">☐ &nbsp;Register walk-in students via Helpdesk POS</p>
        <p style="margin:0 0 8px;font-size:13px;color:#0c4a6e;">☐ &nbsp;Mark attendance for all participants</p>
        <p style="margin:0;font-size:13px;color:#0c4a6e;">☐ &nbsp;Report headcount to SPOC after event starts</p>
      </td></tr>
    </table>
    <table><tr><td>
      <a href="{_e(_base_url())}/coordinator/scanner"
         style="display:inline-block;padding:12px 28px;background:#1a2557;color:#fff;font-weight:700;font-size:14px;border-radius:10px;text-decoration:none;">
        Open Scanner Dashboard →
      </a>
    </td></tr></table>
  </td></tr>
  <tr><td style="background:#f8fafc;padding:16px 32px;border-top:1px solid #e2e8f0;text-align:center;border-radius:0 0 14px 14px;">
    <p style="margin:0;font-size:12px;color:#94a3b8;">SapthaEvent &middot; Sapthagiri NPS University, Bengaluru</p>
  </td></tr>
</table></td></tr></table>
</body></html>"""

                try:
                    from tasks.email_tasks import send_generic_email_task
                    send_generic_email_task.delay(
                        to_email=coord_email,
                        subject=subject,
                        body_text=f"Briefing: {title} tomorrow at {time_str}, {venue}. {cap_line} registered.",
                        body_html=body_html,
                    )
                    briefings_sent += 1
                except Exception:
                    pass

            try:
                db.collection('events').document(event_id).update({'coord_briefing_sent': True})
            except Exception:
                pass

        logger.info(
            "send_24h_reminders done — ticket_emails=%d wa=%d skipped=%d coord_briefings=%d",
            queued_emails, queued_wa, skipped, briefings_sent,
        )
        return {'queued_emails': queued_emails, 'queued_wa': queued_wa,
                'skipped': skipped, 'coord_briefings': briefings_sent}

    except Exception as exc:
        logger.exception("send_24h_reminders failed: %s", exc)
        raise self.retry(exc=exc)


@celery.task(
    bind=True,
    queue='default',
    max_retries=2,
    default_retry_delay=300,
    name='tasks.scheduled_tasks.send_3day_reminders',
    time_limit=3600,
)
def send_3day_reminders(self):
    """
    Scan for events 3 days away. Send a "your event is in 3 days, ticket coming soon" reminder.
    """
    try:

        from tasks.email_tasks import send_generic_email_task

        ist_now      = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
        target_str   = (ist_now + datetime.timedelta(days=3)).strftime('%Y-%m-%d')

        logger.info("send_3day_reminders: scanning for events on %s", target_str)

        events_ref   = db.collection('events').where('status', 'in', list(RUNNING)).stream()
        target_events = [
            {**doc.to_dict(), 'id': doc.id}
            for doc in events_ref
            if str((doc.to_dict() or {}).get('date', ''))[:10] == target_str
        ]

        if not target_events:
            logger.info("send_3day_reminders: no events in 3 days")
            return {'queued': 0}

        queued = skipped = 0

        for event in target_events:
            event_id    = event['id']
            event_title = event.get('title', 'Event')
            event_date  = event.get('date', target_str)
            venue       = venue_label(event)

            regs = db.collection('registrations').where('event_id', '==', event_id).stream()

            for reg_doc in regs:
                reg    = reg_doc.to_dict()
                reg_id = reg_doc.id

                if reg.get('early_reminder_sent'):
                    skipped += 1
                    continue
                if reg.get('status', '') not in ('Confirmed', 'Paid', 'Free', ''):
                    continue
                if reg.get('is_eliminated'):
                    continue
                if services_entry.left_out(event, reg):   # not on the SPOC's entry list (UPG-214)
                    continue

                # The lead and every team member, once each (UPG-48)
                from services_recipients import registration_people
                import services_hackathon
                if not services_hackathon.email_allowed(event, 'reminder'):
                    # A portal-only event: a portal notice, no email (UPG-195)
                    services_hackathon.notify(db, event, reg, f"In 3 days: {event_title}",
                                              f"{event_title} is on {day_text(event_date)} at {venue}.",
                                              link=f"/event/{event_id}", kind='event_reminder')
                    db.collection('registrations').document(reg_id).update({'early_reminder_sent': True})
                    continue
                already = set(reg.get('early_reminder_sent_to') or [])
                for email, name, _phone in registration_people(reg):
                    if email in already:
                        continue
                    subject = f"Reminder: {event_title} is in 3 Days!"
                    body_text = (
                        f"Hello {name},\n\n"
                        f"{event_title} is just 3 days away!\n\n"
                        f"Date: {day_text(event_date)}\nVenue: {venue}\n\n"
                        f"Your entry QR ticket will arrive in your inbox 1 day before the event.\n\n"
                        f"— SapthaEvent, Sapthagiri NPS University"
                    )
                    body_html = f"""<!DOCTYPE html>
    <html><body style="margin:0;padding:0;background:#f4f7f6;font-family:Arial,sans-serif;">
    <table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 16px;">
    <table width="540" cellpadding="0" cellspacing="0"
           style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;max-width:540px;">
      <tr><td align="center" style="background:#1a2557;padding:28px 32px 24px;">
        <h2 style="margin:0;font-size:18px;color:#fff;">📅 Your Event is in 3 Days!</h2>
      </td></tr>
      <tr><td style="padding:28px 32px;">
        <p style="font-size:15px;color:#1e293b;">Hello <strong>{_e(name)}</strong>,</p>
        <p style="font-size:14px;color:#475569;">
          <strong>{_e(event_title)}</strong> is happening in just 3 days.
        </p>
        <table width="100%" style="background:#f8fafc;border-radius:10px;border:1px solid #e2e8f0;margin-bottom:24px;">
          <tr><td style="padding:14px 20px;border-bottom:1px solid #e2e8f0;">
            <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;">Date</span><br>
            <strong style="color:#1a2557;">📅 {_e(day_text(event_date))}</strong>
          </td></tr>
          <tr><td style="padding:14px 20px;">
            <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;">Venue</span><br>
            <strong style="color:#1a2557;">📍 {_e(venue)}</strong>
          </td></tr>
        </table>
        <p style="font-size:13px;color:#64748b;">
          Your entry QR ticket will be emailed to you <strong>1 day before the event</strong>.
        </p>
      </td></tr>
      <tr><td style="background:#f8fafc;padding:16px 32px;border-top:1px solid #e2e8f0;text-align:center;">
        <p style="margin:0;font-size:12px;color:#94a3b8;">
          SapthaEvent &middot; Sapthagiri NPS University, Bengaluru
        </p>
      </td></tr>
    </table></td></tr></table>
    </body></html>"""

                    send_generic_email_task.delay(
                        to_email=email,
                        subject=subject,
                        body_text=body_text,
                        body_html=body_html,
                    )
                    queued += 1
                    already.add(email)

                try:
                    db.collection('registrations').document(reg_id).update({
                        'early_reminder_sent':    True,
                        'early_reminder_sent_to': sorted(already),
                        'early_reminder_sent_at': datetime.datetime.utcnow().isoformat(),
                    })
                except Exception:
                    pass

        logger.info("send_3day_reminders done — queued=%d skipped=%d", queued, skipped)
        return {'queued': queued, 'skipped': skipped}

    except Exception as exc:
        logger.exception("send_3day_reminders failed: %s", exc)
        raise self.retry(exc=exc)


@celery.task(
    bind=True,
    queue='default',
    max_retries=2,
    default_retry_delay=300,
    name='tasks.scheduled_tasks.check_registration_velocity',
    time_limit=3600,
)
def check_registration_velocity(self):
    """
    Velocity alert — 3 days before the registration deadline.

    For each active event whose reg_deadline is exactly 3 days from now:
      - If registration_count < 70% of max_participants (or < 10 if no cap set),
        email the SPOC with current fill-rate, a shareable registration link,
        and a prompt to broadcast to their network.
      - Marks event with `velocity_alert_sent=True` to avoid repeat sends.
    """
    try:

        from tasks.email_tasks import send_generic_email_task

        ist     = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        ist_now = datetime.datetime.now(ist)
        target  = (ist_now + datetime.timedelta(days=3)).strftime('%Y-%m-%d')

        logger.info("check_registration_velocity: scanning for deadlines on %s", target)

        events = db.collection('events').where('status', 'in', list(REGISTRATION_OPEN)).stream()
        alerted = skipped = 0

        for doc in events:
            e      = doc.to_dict() or {}
            e_id   = doc.id

            reg_deadline = str(e.get('reg_deadline', '') or '')[:10]
            if reg_deadline != target:
                continue

            if e.get('velocity_alert_sent'):
                skipped += 1
                continue

            spoc_email = e.get('spoc_id', '')
            if not spoc_email:
                continue

            title     = e.get('title', 'Event')
            event_date = e.get('date', '')
            venue     = venue_label(e)
            reg_count = int(e.get('registration_count', 0) or 0)
            max_cap   = int((e.get('limits') or {}).get('max_participants', 0) or 0)

            # Alert threshold: < 70% filled (if capped) or < 10 registrations (uncapped)
            if max_cap:
                fill_pct = reg_count / max_cap
                if fill_pct >= 0.70:
                    skipped += 1
                    continue
                fill_display = f"{reg_count} / {max_cap} ({int(fill_pct * 100)}% filled)"
            else:
                if reg_count >= 10:
                    skipped += 1
                    continue
                fill_display = f"{reg_count} registered (no capacity limit set)"

            reg_link = f"{_base_url()}/forms/register/{e_id}"   # BASE_URL, never a fixed domain (UPG-46)

            subject = f"⚡ Low registrations alert: {title} — deadline in 3 days"
            body_text = (
                f"Hello,\n\n"
                f"Your event '{title}' has its registration deadline in 3 days ({day_text(reg_deadline)}), "
                f"but registrations are lower than expected.\n\n"
                f"Current registrations: {fill_display}\n"
                f"Event date: {day_text(event_date)}  |  Venue: {venue}\n\n"
                f"Share this registration link with your network now:\n{reg_link}\n\n"
                f"— SapthaEvent, Sapthagiri NPS University"
            )
            body_html = f"""<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:#f4f7f6;font-family:Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 16px;">
<table width="560" cellpadding="0" cellspacing="0"
       style="background:#fff;border-radius:14px;border:1px solid #e2e8f0;max-width:560px;">
  <tr><td style="background:#1a2557;padding:28px 32px 22px;border-radius:14px 14px 0 0;">
    <h2 style="margin:0;font-size:18px;color:#fff;">⚡ Registration Velocity Alert</h2>
    <p style="margin:6px 0 0;font-size:13px;color:rgba(255,255,255,.7);">Deadline in 3 days</p>
  </td></tr>
  <tr><td style="padding:28px 32px;">
    <p style="font-size:15px;color:#1e293b;">Hello,</p>
    <p style="font-size:14px;color:#475569;line-height:1.6;">
      Your event <strong style="color:#1a2557;">{_e(title)}</strong> has its registration deadline
      on <strong>{_e(day_text(reg_deadline))}</strong>, but registrations are below the expected threshold.
    </p>
    <table width="100%" style="background:#fff8f0;border-radius:10px;border:1px solid #fde68a;
           margin:20px 0;border-left:4px solid #c9a45e;">
      <tr><td style="padding:16px 20px;">
        <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;font-weight:700;letter-spacing:.5px;">
          Current Fill Rate
        </span><br>
        <strong style="font-size:18px;color:#1a2557;">{_e(fill_display)}</strong>
      </td></tr>
    </table>
    <table width="100%" style="background:#f8fafc;border-radius:10px;border:1px solid #e2e8f0;margin-bottom:24px;">
      <tr><td style="padding:12px 20px;border-bottom:1px solid #e2e8f0;">
        <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;">Reg Deadline</span><br>
        <strong style="color:#1a2557;">📅 {_e(day_text(reg_deadline))}</strong>
      </td></tr>
      <tr><td style="padding:12px 20px;border-bottom:1px solid #e2e8f0;">
        <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;">Event Date</span><br>
        <strong style="color:#1a2557;">🗓 {_e(day_text(event_date))}</strong>
      </td></tr>
      <tr><td style="padding:12px 20px;">
        <span style="font-size:11px;text-transform:uppercase;color:#94a3b8;">Venue</span><br>
        <strong style="color:#1a2557;">📍 {_e(venue)}</strong>
      </td></tr>
    </table>
    <p style="font-size:14px;color:#1e293b;font-weight:600;margin-bottom:8px;">
      Share this registration link now:
    </p>
    <table width="100%" style="background:#f1f5f9;border-radius:10px;margin-bottom:20px;">
      <tr><td style="padding:14px 18px;font-family:monospace;font-size:13px;
              color:#1a2557;word-break:break-all;">
        {_e(reg_link)}
      </td></tr>
    </table>
    <table><tr><td>
      <a href="{_e(reg_link)}"
         style="display:inline-block;padding:12px 28px;background:#c9a45e;color:#fff;
                font-weight:700;font-size:14px;border-radius:10px;text-decoration:none;">
        View Event Page →
      </a>
    </td></tr></table>
    <p style="font-size:12px;color:#94a3b8;margin-top:20px;line-height:1.5;">
      Share on WhatsApp, post on your college notice board, or forward to your department
      to drive last-minute registrations before the deadline closes.
    </p>
  </td></tr>
  <tr><td style="background:#f8fafc;padding:16px 32px;border-top:1px solid #e2e8f0;
          text-align:center;border-radius:0 0 14px 14px;">
    <p style="margin:0;font-size:12px;color:#94a3b8;">
      SapthaEvent &middot; Sapthagiri NPS University, Bengaluru
    </p>
  </td></tr>
</table></td></tr></table>
</body></html>"""

            send_generic_email_task.delay(
                to_email=spoc_email,
                subject=subject,
                body_text=body_text,
                body_html=body_html,
            )
            alerted += 1

            try:
                db.collection('events').document(e_id).update({
                    'velocity_alert_sent':    True,
                    'velocity_alert_sent_at': ist_now.isoformat(),
                })
            except Exception:
                pass

        logger.info("check_registration_velocity done — alerted=%d skipped=%d", alerted, skipped)
        return {'alerted': alerted, 'skipped': skipped}

    except Exception as exc:
        logger.exception("check_registration_velocity failed: %s", exc)
        raise self.retry(exc=exc)



@celery.task(
    bind=True,
    queue='default',
    max_retries=2,
    default_retry_delay=600,
    name='tasks.scheduled_tasks.run_event_lifecycle',
    time_limit=3600,
)
def run_event_lifecycle(self):
    """
    Moves events forward; deletes nothing (how long data is kept is UPG-22).
    1. Registration closes once reg_deadline has passed (registration_open,
       or the old `active` → registration_closed).
    2. An event whose last day has passed and is still published, open,
       closed or in progress → completed. The last day is the later of
       `date` and `end_datetime`: the SQL layer stores the save time as
       end_datetime when an event has none (UPG-47), which must not end it.
    Each change goes through WorkflowEngine.transition_event, so it's in the
    audit trail. Running it again changes nothing.
    """
    try:
        from services_workflow import WorkflowEngine

        ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        today = datetime.datetime.now(ist).date()

        def _parse_date(s):
            s = str(s or '').strip()[:10]
            try:
                return datetime.datetime.strptime(s, '%Y-%m-%d').date()
            except ValueError:
                return None

        def _move(e_id, target, reason):
            WorkflowEngine.transition_event(db, event_id=e_id, target_state=target,
                                            actor_id='system:lifecycle', reason=reason, force=True)

        closed = completed = 0
        for doc in list(db.collection('events').stream()):
            e      = doc.to_dict() or {}
            e_id   = doc.id
            status = (e.get('status', '') or '').lower()
            reg_dl = _parse_date(e.get('reg_deadline'))
            days   = [d for d in (_parse_date(e.get('date')), _parse_date(e.get('end_datetime'))) if d]
            ends   = max(days) if days else None

            try:
                # (a stage of the event's own stays: the form follows the last day by itself)
                if status in ('registration_open', 'active') and reg_dl and today > reg_dl:
                    _move(e_id, 'registration_closed', 'Registration deadline passed')
                    status = 'registration_closed'
                    closed += 1
                if status in RUNNING and ends and today > ends:
                    _move(e_id, 'completed', 'Event date passed')
                    completed += 1
            except Exception as exc:
                logger.warning("Lifecycle: could not move %s: %s", e_id, exc)

        logger.info("run_event_lifecycle: closed=%d completed=%d", closed, completed)
        return {'closed': closed, 'completed': completed}

    except Exception as exc:
        logger.exception("run_event_lifecycle failed: %s", exc)
        raise self.retry(exc=exc)


@celery.task(
    queue='default',
    name='tasks.scheduled_tasks.run_job',
    time_limit=3600,
)
def run_job(job):
    """A job by its name (routes_cron.BEAT_JOBS), for Celery beat (UPG-766).
    Each can safely run again, so a failed one waits for its next time."""
    from routes_cron import BEAT_JOBS
    result = BEAT_JOBS[job]()
    logger.info("Scheduled job %s: %s", job, result)
    return result


@celery.task(
    queue='default',
    name='tasks.scheduled_tasks.log_backup_ping',
)
def log_backup_ping():
    """
    Daily reminder logged to stdout that operators should verify
    the automated Firestore GCS backup completed successfully.
    """
    import os
    bucket = os.environ.get('GCS_BUCKET_NAME', '<GCS_BUCKET_NAME not set>')
    logger.info(
        "BACKUP CHECK: verify today's Firestore export landed in gs://%s/backups/",
        bucket,
    )
