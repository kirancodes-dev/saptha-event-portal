"""
celery_app.py — Celery factory for SapthaEvent
===============================================
Creates the Celery instance and binds it to the Flask app context so
every task can safely call db, mail, current_app, etc.

Usage
-----
  # In tasks/*.py:
  from celery_app import celery

  @celery.task(bind=True, max_retries=3)
  def my_task(self, ...):
      ...

  # Start worker:
  celery -A celery_app.celery worker --loglevel=info -Q default,email,certs

  # Start Beat scheduler (separate container):
  celery -A celery_app.celery beat --loglevel=info \
         --scheduler celery.beat.PersistentScheduler \
         --schedule /tmp/celerybeat-schedule
"""

import india_clock  # noqa: F401  first: the worker's clock is India's (UPG-657)
import os
from celery import Celery, Task
from celery.schedules import crontab
from celery.signals import worker_init

# ── Broker / backend ──────────────────────────────────────
BROKER_URL  = os.environ.get('CELERY_BROKER_URL',  'redis://localhost:6379/1')
RESULT_URL  = os.environ.get('CELERY_RESULT_BACKEND', BROKER_URL)

class PortalTask(Task):
    """Runs inside the portal's app context, so a task can use the settings, the
    templates and the database like a page does.

    With no broker, a queued task runs inline once under a timeout and,
    if it fails or times out, is kept in the outbox for the cron endpoint
    to retry (services_outbox, UPG-18). With a broker, nothing changes."""
    def __call__(self, *args, **kwargs):
        # The app is read when the task runs, not when its class was made: task
        # modules are imported once, so a later init_celery (a reloaded app in
        # the tests) must still reach them (UPG-110).
        if _flask_app is None:
            return self.run(*args, **kwargs)
        with _flask_app.app_context():
            return self.run(*args, **kwargs)

    def apply_async(self, args=None, kwargs=None, *a, **options):
        if self.app.conf.task_always_eager and not options.pop('_outbox_bypass', False):
            from services_outbox import run_inline
            return run_inline(self, args or (), kwargs or {})
        return super().apply_async(args, kwargs, *a, **options)


celery = Celery(
    'sapthaevent',
    task_cls=PortalTask,
    broker=BROKER_URL,
    backend=RESULT_URL,
    include=[
        'tasks.email_tasks',
        'tasks.notification_tasks',
        'tasks.cert_tasks',
        'tasks.analytics_tasks',
        'tasks.scheduled_tasks',
        'tasks.waitlist_tasks',
    ],
)

# Eager mode when CELERY_BROKER_URL is not explicitly set in the environment.
# This lets localhost run the full workflow (email, WhatsApp, etc.) without Redis.
_no_broker = not os.environ.get('CELERY_BROKER_URL', '').startswith('redis')

celery.conf.update(
    # ── Eager mode — runs tasks inline when no Redis broker is available.
    # Each task runs once under TASK_INLINE_TIMEOUT; failures and timeouts go
    # to the outbox, retried by POST /internal/cron/outbox (UPG-18).
    # Set CELERY_BROKER_URL=redis://... to queue tasks to a worker instead.
    task_always_eager        = _no_broker,
    task_eager_propagates    = False,  # email failures must NOT crash web requests

    # ── Serialisation ─────────────────────────────────────
    task_serializer          = 'json',
    result_serializer        = 'json',
    accept_content           = ['json'],
    result_expires           = 3600,          # results kept 1 h

    # ── Routing — explicit queues per workload ─────────────
    task_default_queue = 'default',       # unrouted tasks (e.g. waitlist)
    task_routes = {
        'tasks.email_tasks.*':        {'queue': 'email'},
        'tasks.notification_tasks.*': {'queue': 'email'},
        'tasks.cert_tasks.*':         {'queue': 'certs'},
        'tasks.analytics_tasks.*':    {'queue': 'default'},
        'tasks.scheduled_tasks.*':    {'queue': 'default'},
    },

    # ── Worker behaviour ──────────────────────────────────
    worker_prefetch_multiplier   = 1,     # fair dispatch for long tasks
    task_acks_late               = True,  # ack only after success
    task_reject_on_worker_lost   = True,  # re-queue if worker crashes

    # ── Retry defaults (tasks override per-task) ──────────
    task_default_retry_delay     = 60,    # 60 s between retries
    task_max_retries             = 3,

    # ── Timezone ──────────────────────────────────────────
    timezone                     = 'Asia/Kolkata',
    enable_utc                   = True,

    # ── Beat schedule (runs in the celery-beat container) ─
    beat_schedule = {
        # 24-hour ticket email (entry QR) — run every hour
        'event-24h-reminders': {
            'task':     'tasks.scheduled_tasks.send_24h_reminders',
            'schedule': crontab(minute=0),           # top of every hour
        },
        # 3-day early reminder — run every hour
        'event-3day-reminders': {
            'task':     'tasks.scheduled_tasks.send_3day_reminders',
            'schedule': crontab(minute=30),          # 30 min past every hour
        },
        # Event lifecycle (close registration, complete past events)
        'event-lifecycle': {
            'task':     'tasks.scheduled_tasks.run_event_lifecycle',
            'schedule': crontab(minute=0, hour='*/6'),  # every 6 hours
        },
        # Velocity alert — 3 days before registration deadline
        'registration-velocity-alert': {
            'task':     'tasks.scheduled_tasks.check_registration_velocity',
            'schedule': crontab(minute=45, hour=9),  # 09:45 IST daily
        },
        # Daily analytics rollup — midnight IST
        'daily-analytics': {
            'task':     'tasks.analytics_tasks.daily_rollup',
            'schedule': crontab(minute=0, hour=0),
        },
        # The rest of the jobs an outside scheduler would call (routes_cron.BEAT_JOBS, UPG-766)
        'follow-ups': {
            'task':     'tasks.scheduled_tasks.run_job',
            'args':     ('followups',),
            'schedule': crontab(minute=10),          # 10 min past every hour
        },
        'planned-certificates': {
            'task':     'tasks.scheduled_tasks.run_job',
            'args':     ('certificates',),
            'schedule': crontab(minute='*/15'),
        },
        'clean-up': {
            'task':     'tasks.scheduled_tasks.run_job',
            'args':     ('cleanup',),
            'schedule': crontab(minute=15, hour=3),
        },
        'naac-reminders': {
            'task':     'tasks.scheduled_tasks.run_job',
            'args':     ('naac',),
            'schedule': crontab(minute=0, hour=10),
        },
        'testimonials': {
            'task':     'tasks.scheduled_tasks.run_job',
            'args':     ('impact',),
            'schedule': crontab(minute=0, hour=11),
        },
        # Daily Firestore backup reminder log (actual backup via GCS)
        'daily-backup-ping': {
            'task':     'tasks.scheduled_tasks.log_backup_ping',
            'schedule': crontab(minute=30, hour=1),
        },
    },
)


_flask_app = None   # the app tasks run in; set by init_celery


def init_celery(app):
    """
    Bind a Flask app to the celery instance so tasks run inside the
    app context. Call once from the Flask app factory.

        from celery_app import celery, init_celery
        init_celery(app)
    """
    global _flask_app
    _flask_app = app
    celery.conf.update(
        broker=app.config.get('CELERY_BROKER_URL', BROKER_URL),
        backend=app.config.get('CELERY_RESULT_BACKEND', RESULT_URL),
    )
    return celery


@worker_init.connect
def _load_portal(**_):
    """A worker is a process of its own, so nothing has loaded the portal in it
    yet (UPG-766). It is loaded once, before the worker copies itself, and binds
    itself here (init_celery). A worker that can't load it stops and says why."""
    try:
        import app  # noqa: F401
    except Exception as exc:
        raise SystemExit(f'The background worker could not load the portal: {exc}') from exc
