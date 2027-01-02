import india_clock  # noqa: F401  first: the server's clock is India's (UPG-657)
import os
import re
import json
import uuid
import datetime
import logging
try:
    import firebase_admin
    from firebase_admin import credentials, firestore
except ImportError:
    firebase_admin = None
    credentials = None
    firestore = None
from flask import Flask, abort, make_response, render_template, session, redirect, request, jsonify, Response, g, flash, send_from_directory
try:
    from flask_mail import Mail
except ImportError:
    class Mail:
        def __init__(self, app=None): pass
        def send(self, msg): pass

try:
    from flask_wtf.csrf import CSRFProtect, CSRFError
except ImportError:
    class CSRFProtect:
        def __init__(self, app=None): pass
        def exempt(self, view): return view
    class CSRFError(Exception): pass

try:
    from flask_session import Session
except ImportError:
    class Session:
        def __init__(self, app=None): pass

try:
    from flask_talisman import Talisman
except ImportError:
    class Talisman:
        def __init__(self, app=None, **kwargs): pass

try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    class FieldFilter:
        def __init__(self, field=None, op=None, val=None):
            self.field = field
            self.op = op
            self.val = val

from werkzeug.middleware.proxy_fix import ProxyFix
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    def load_dotenv(*args, **kwargs): pass

from config import Config, check_production_settings
from utils import ROLE_REDIRECTS, log_action  # single source of truth
from log_redact import redact  # link tokens out of the logs (UPG-152)

# =========================================================
# WERKZEUG SCRYPT FIX — macOS Python 3.9 uses LibreSSL which
# lacks scrypt support. Patch generate_password_hash to
# default to pbkdf2:sha256 for ALL callers across the app,
# and check_password_hash to handle scrypt safely.
# =========================================================
import werkzeug.security as _wsec

if not getattr(_wsec, '_is_patched', False):
    _original_generate_password_hash = _wsec.generate_password_hash
    _original_check_password_hash = _wsec.check_password_hash

    def _safe_generate_password_hash(password, method='pbkdf2:sha256', salt_length=16):
        return _original_generate_password_hash(password, method=method, salt_length=salt_length)

    def _safe_check_password_hash(pwhash, password):
        try:
            return _original_check_password_hash(pwhash, password)
        except AttributeError as e:
            if 'scrypt' in str(e):
                import logging
                logging.getLogger(__name__).warning("scrypt is missing in hashlib; check_password_hash returned False.")
                return False
            raise

    _wsec.generate_password_hash = _safe_generate_password_hash
    _wsec.check_password_hash = _safe_check_password_hash
    setattr(_wsec, '_is_patched', True)


# =========================================================
# LOGGING — one JSON object per line in production (Cloud Run), UPG-20
# =========================================================
from utils_logging import configure_logging  # noqa: E402

configure_logging()
logger = logging.getLogger(__name__)

# =========================================================
# SENTRY — on when SENTRY_DSN is set; initialized before app
# creation so errors during boot are captured too. Never sends
# personal data (send_default_pii=False). UPG-20.
# =========================================================
def init_sentry(env=None):
    env = os.environ if env is None else env
    dsn = (env.get('SENTRY_DSN') or '').strip()
    if not dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration
        sentry_sdk.init(
            dsn=dsn,
            integrations=[FlaskIntegration()],
            environment=env.get('FLASK_ENV', 'development'),
            release=env.get('K_REVISION') or None,   # the Cloud Run revision
            traces_sample_rate=float(env.get('SENTRY_TRACES_SAMPLE_RATE', '0.1')),
            send_default_pii=False,
        )
        logger.info("Sentry: initialized")
        return True
    except Exception as exc:
        logger.warning("Sentry: failed to initialize: %s", exc)
        return False


init_sentry()

# =========================================================
# APP FACTORY
# =========================================================
app = Flask(__name__)
app.config.from_object(Config)
check_production_settings()   # production: one error naming every missing or weak setting (UPG-20)

# One proxy hop (Cloud Run's front end): trust its client IP (login throttle)
# and scheme (so Talisman's force_https doesn't loop). Never X-Forwarded-Host
# or -Prefix: clients can forge them, and links must come from BASE_URL
# anyway (BLK-16). If another proxy is put in front, raise x_for to match.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

# =========================================================
# EXTENSIONS
# =========================================================
mail = Mail(app)

# ── How much one request may send (UPG-851) ───────────────
# Without a limit, a few huge requests fill the server's memory or disk. A page
# that takes less says so itself. Set before the CSRF check, which reads the form.
MB = 1024 * 1024
MOST_TEXT = 8 * MB          # JSON and plain forms; the largest is a list of 2,000 certificates, 6 MB
MOST_FILES_GUEST = 12 * MB  # a team's logo, a certificate to check
MOST_FILES = 100 * MB       # a hackathon submission, a gallery; Cloudflare passes no more either


@app.before_request
def limit_what_is_sent():
    files = (request.mimetype or '') == 'multipart/form-data'
    request.max_content_length = (MOST_FILES if session.get('user_id') else MOST_FILES_GUEST) if files else MOST_TEXT


# ── CSRF ─────────────────────────────────────────────────
csrf = CSRFProtect(app)

@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    logger.warning("CSRF validation failed: %s path=%s ip=%s",
                   e.description, redact(request.path), request.remote_addr)
    if request.accept_mimetypes.best == 'application/json' or request.is_json:
        return jsonify({'error': 'csrf_validation_failed', 'detail': e.description}), 400
    from flask import flash
    flash('Your session expired. Please try again.', 'warning')
    referrer = request.referrer or request.url
    return redirect(referrer), 302

def _safe_csrf_token():
    try:
        from flask_wtf.csrf import generate_csrf
        return generate_csrf()
    except Exception:
        return "dummy-csrf-token"

def _csrf_meta_token():
    """Token for a layout's <meta name="csrf-token"> (read by fetch() helpers).

    Minting a token stores it in the session, so for anonymous visitors this
    returns one only if their session already has one: a plain page view then
    creates no server-side session (BLK-08). Forms keep using csrf_token().
    """
    if session.get('user_id') or 'csrf_token' in session:
        return _safe_csrf_token()
    return ''


app.jinja_env.globals.update(csrf_token=_safe_csrf_token, csrf_meta_token=_csrf_meta_token)
from services_website import direct_address  # noqa: E402
app.jinja_env.globals.update(direct_address=direct_address)   # UPG-795
from services_participants import allowed_types as _allowed_participant_types, LABELS as _participant_labels  # noqa: E402
import services_registration_state as registration_state  # noqa: E402  (UPG-266)
app.jinja_env.globals.update(allowed_types=_allowed_participant_types, participant_labels=_participant_labels)  # UPG-12


def _eligibility(event):
    """Who may register for an event, for any page (UPG-270)."""
    import services_reach
    if not isinstance(event, dict):
        event = event.to_dict() if hasattr(event, 'to_dict') else {}
    return services_reach.eligibility(event or {}, db)


app.jinja_env.globals.update(eligibility=_eligibility)

# What a kind of event is called, and a custom event's own stages (UPG-584)
import services_event_visibility as visibility  # noqa: E402  (UPG-276)
from services_event_visibility import public_facts  # noqa: E402  (BLK-20)
from services_event_types import own_name as _own_name, shown_kind as _shown_kind  # noqa: E402
from services_event_stages import stages as _event_stages  # noqa: E402
from services_hackathon import page_name as _team_page_name  # noqa: E402
app.jinja_env.globals.update(own_kind_name=_own_name, shown_kind=_shown_kind, stages_of=_event_stages,
                             team_page_name=_team_page_name)

# ── Server-side sessions (BLK-08): Redis when configured, else the database ──
if app.config.get('SESSION_TYPE') == 'redis':
    try:
        import redis as _redis
        redis_url = os.environ.get('REDIS_URL') or app.config.get('RATELIMIT_STORAGE_URL')
        if redis_url and redis_url.startswith('redis'):
            app.config['SESSION_REDIS'] = _redis.from_url(redis_url)
            logger.info("Session: using Redis backend")
        else:
            logger.warning("SESSION_TYPE=redis but no REDIS_URL — using the database")
            app.config['SESSION_TYPE'] = 'sqlalchemy'
    except Exception as exc:
        logger.warning("Redis session init failed (%s) — using the database", exc)
        app.config['SESSION_TYPE'] = 'sqlalchemy'
if app.config.get('SESSION_TYPE') == 'sqlalchemy':
    from session_store import SQLSessionInterface  # noqa: E402
    app.session_interface = SQLSessionInterface()
else:
    Session(app)

# ── Security headers via Talisman ────────────────────────
_csp = {
    'default-src': ["'self'"],
    'img-src':     ["'self'", 'data:', 'https:'],
    # Fonts, Bootstrap, the icons and every library are the portal's own files (UPG-24, UPG-826, UPG-835)
    'style-src':   ["'self'", "'unsafe-inline'"],
    'font-src':    ["'self'", 'data:'],
    # No 'unsafe-inline': page scripts live in static/js, and the few inline
    # scripts that carry template values have a per-request nonce (UPG-25)
    'script-src':  ["'self'", 'https://www.gstatic.com', 'https://checkout.razorpay.com'],
    'connect-src': ["'self'", 'https://api.razorpay.com',
                    'https://lumberjack.razorpay.com'],
    # Razorpay checkout renders its payment form in an iframe
    'frame-src':   ["'self'", 'https://api.razorpay.com', 'https://checkout.razorpay.com'],
    'frame-ancestors': ["'self'"],
}
import services_website  # noqa: E402  (UPG-795: the portal behind the public website)
if services_website.direct_address():
    _csp['connect-src'].append(services_website.direct_address())
_is_production = os.environ.get('FLASK_ENV') == 'production'
Talisman(
    app,
    force_https=app.config.get('FORCE_HTTPS', False),
    # Always in production: TLS ends at Cloud Run's front end, and ProxyFix
    # above trusts its X-Forwarded-Proto, so requests are seen as https (UPG-20).
    strict_transport_security=app.config.get('FORCE_HTTPS', False) or _is_production,
    strict_transport_security_include_subdomains=False,
    strict_transport_security_max_age=31536000,
    content_security_policy=_csp,
    content_security_policy_nonce_in=['script-src'],
    session_cookie_secure=app.config.get('SESSION_COOKIE_SECURE', False),
    referrer_policy='strict-origin-when-cross-origin',
    frame_options='SAMEORIGIN',
    x_content_type_options=True,
    # Scanners use the camera, judges' dictation the microphone; nothing else.
    # Structured-header syntax: camera=(self), geolocation=() — not Feature-Policy's 'self'
    permissions_policy={'camera': '(self)', 'microphone': '(self)', 'geolocation': '()', 'payment': '(self)'},
)

# ── Rate limiter ─────────────────────────────────────────
from extensions import limiter  # noqa: E402 — after app creation
limiter.init_app(app)           # reads RATELIMIT_STORAGE_URL from app.config

# =========================================================
# FIREBASE — only in the legacy DATABASE_TYPE=firestore mode.
# The default database is PostgreSQL/SQLite via db_adapter.
# =========================================================
def is_valid_firebase_creds(cred_str):
    """Check if Firebase creds string has required fields (not placeholder)"""
    try:
        cred_dict = json.loads(cred_str) if isinstance(cred_str, str) else cred_str
        required_fields = {'type', 'project_id', 'private_key', 'client_email', 'token_uri'}
        return required_fields.issubset(cred_dict.keys()) and '...' not in str(cred_dict)
    except:
        return False

_USE_FIRESTORE = os.environ.get('DATABASE_TYPE', 'postgres').lower() not in ('postgres', 'postgresql', 'supabase')

if _USE_FIRESTORE and firebase_admin and not getattr(firebase_admin, '_apps', None):
    firebase_creds_json = os.environ.get('FIREBASE_CREDENTIALS')
    firebase_initialized = False

    if firebase_creds_json and is_valid_firebase_creds(firebase_creds_json) and credentials:
        try:
            cred_dict = json.loads(firebase_creds_json)
            if isinstance(cred_dict, str):
                cred_dict = json.loads(cred_dict)
            cred = credentials.Certificate(cred_dict)
            firebase_admin.initialize_app(cred)
            logger.info("Firebase: Initialized with FIREBASE_CREDENTIALS env var")
            firebase_initialized = True
        except Exception as exc:
            logger.error("FIREBASE_CREDENTIALS parse error: %s", exc)

    if not firebase_initialized and credentials:
        key_path = 'serviceAccountKey.json'
        if os.path.exists(key_path):
            try:
                cred = credentials.Certificate(key_path)
                firebase_admin.initialize_app(cred)
                logger.info("Firebase: Initialized with local serviceAccountKey.json")
                firebase_initialized = True
            except Exception as exc:
                logger.error("Firebase: Failed to initialize with %s: %s", key_path, exc)

    if not firebase_initialized and firebase_admin:
        try:
            firebase_admin.initialize_app()
            logger.info("Firebase: Initialized with Application Default Credentials")
            firebase_initialized = True
        except Exception as exc:
            logger.info("Firebase: Skipped (using PostgreSQL/Supabase database engine)")

# Initialize database client (reusing resolution logic in models)
from models import db, DATABASE_TYPE
# The registration state of an event, for any template (UPG-266)
app.jinja_env.globals.update(reg_state_of=lambda ev: registration_state.of(db, ev))
# Dates and organisers' statuses in plain words (UPG-294)
app.jinja_env.filters['day'] = registration_state.day_text
app.jinja_env.filters['event_when'] = registration_state.event_when  # UPG-648
app.jinja_env.filters['rupees'] = __import__('services_payment_state').rupees  # UPG-647
app.jinja_env.filters['prize'] = registration_state.prize_text   # UPG-367
app.jinja_env.filters['team'] = registration_state.team_label   # UPG-377
app.jinja_env.filters['own_team'] = registration_state.own_team   # UPG-303
app.jinja_env.filters['entrant'] = registration_state.entrant     # UPG-662
app.jinja_env.filters['entry_word'] = registration_state.entry_word   # UPG-666
import services_sessions as _sessions                           # noqa: E402
app.jinja_env.globals.update(schedule_of=_sessions.dated)      # UPG-285
app.jinja_env.filters['by_day'] = _sessions.by_day
import services_payment_state as _payment_state                 # noqa: E402
app.jinja_env.filters['payment'] = _payment_state.label       # UPG-642
app.jinja_env.tests['paid'] = _payment_state.is_paid
import services_activity as _activity   # noqa: E402
app.jinja_env.filters['action_words'] = _activity.action_text   # UPG-297 (a)
app.jinja_env.filters['ist'] = _activity.when_text
from services_criteria import names_text as _criteria_names  # noqa: E402  (UPG-311)
app.jinja_env.filters['criteria_names'] = _criteria_names
from services_event_types import prize_places as _prize_places  # noqa: E402  (UPG-682)
app.jinja_env.filters['prize_places'] = _prize_places


def _organiser_status(event):
    data = event if isinstance(event, dict) else (event.to_dict() if hasattr(event, 'to_dict') else {})
    return registration_state.organiser_status(data or {}, registration_state.of(db, event))


app.jinja_env.globals.update(organiser_status=_organiser_status)
app.jinja_env.globals.update(event_live=__import__('services_workflow').is_live,            # UPG-626
                             finish_move=__import__('services_workflow').finish_move,
                             points_due=__import__('services_workflow').points_due,
                             no_places=__import__('services_leaderboard').NO_PLACES,           # UPG-742
                             live_statuses=__import__('services_workflow').LIVE_STATUSES)
app.jinja_env.globals.update(tool_off=__import__('services_event_tools').unticked,          # UPG-583
                             has_prizes=__import__('services_event_tools').has_prizes,
                             public_pages=__import__('services_event_tools').public_pages,
                             stage_of=__import__('services_cultural').stage_of)          # UPG-692
def _checkin_staff_key():
    """A key for the signed-in account that says nothing about it: the offline
    check-in queue on a shared phone belongs to the account that scanned (UPG-269)."""
    import hashlib
    import hmac
    from flask import session as _session
    user = str(_session.get('user_id') or '')
    if not user:
        return ''
    return hmac.new(str(app.secret_key).encode(), f'checkin-staff:{user}'.encode(), hashlib.sha256).hexdigest()[:20]


app.jinja_env.globals.update(checkin_staff_key=_checkin_staff_key)
# The institution this deployment serves: saved details over the built-in defaults (UPG-268)
app.jinja_env.globals.update(institution=lambda: __import__('services_institution').profile(db))
app.jinja_env.globals.update(email_on=lambda: not __import__('services_email_trouble').none_set_up())  # UPG-862
app.jinja_env.globals.update(portal_environment=lambda: __import__('services_institution').environment(app.config))  # UPG-275
if db is not None:
    logger.info("Database: Connected successfully using models.db (Type: %s)", DATABASE_TYPE)
else:
    logger.error("Database: Failed to connect database client from models")

# =========================================================
# BLUEPRINTS
# =========================================================
from routes_auth        import auth_bp        # noqa: E402
from routes_ai_matching import ai_bp           # noqa: E402
from routes_admin       import admin_bp        # noqa: E402
from routes_coordinator import coord_bp        # noqa: E402
from routes_participant import participant_bp   # noqa: E402
from routes_payment     import payment_bp      # noqa: E402
from routes_judge       import judge_bp        # noqa: E402
from routes_profile     import profile_bp      # noqa: E402
from routes_feedback    import feedback_bp     # noqa: E402
from chatbot_routes     import chatbot_bp      # noqa: E402
from routes_ticket      import ticket_bp       # noqa: E402
from routes_forms       import forms_bp        # noqa: E402
from routes_portfolio   import portfolio_bp    # noqa: E402
from routes_sponsors    import sponsors_bp     # noqa: E402
from routes_teams          import teams_bp           # noqa: E402
from routes_placement      import placement_bp       # noqa: E402  (UPG-57)
from routes_certificates   import certificates_bp    # noqa: E402  (UPG-123)
from routes_certificate_studio import certificate_studio_bp  # noqa: E402  (UPG-801)
from routes_certificate_issue import certificate_issue_bp  # noqa: E402  (UPG-805)
from routes_certificate_badge import certificate_badge_bp  # noqa: E402  (UPG-823)
from routes_upi            import upi_bp             # noqa: E402  (UPG-533)
from routes_verification   import verify_limit       # noqa: E402  (UPG-126)
from routes_naac           import naac_bp            # noqa: E402  (UPG-144)
from routes_impact         import impact_bp          # noqa: E402  (UPG-145)
from routes_reach          import reach_bp           # noqa: E402  (UPG-146)
from routes_whatsapp       import whatsapp_bp, webhook as whatsapp_webhook  # noqa: E402  (UPG-147)
from routes_sports         import sports_bp          # noqa: E402  (UPG-13)
from routes_cultural       import cultural_bp        # noqa: E402  (UPG-598)
from routes_sports_live    import sports_live_bp     # noqa: E402  (UPG-613, UPG-614)
from routes_sport_events   import sport_events_bp    # noqa: E402  (UPG-615, UPG-616)
from routes_push           import push_bp           # noqa: E402
from routes_checkin        import checkin_bp        # noqa: E402
from routes_spoc           import spoc_bp           # noqa: E402
from routes_live           import live_bp           # noqa: E402
from routes_interact       import interact_bp       # noqa: E402  (polls and Q&A, UPG-160)
from routes_verification   import verification_bp   # noqa: E402
from routes_matchmaker     import matchmaker_bp     # noqa: E402
from routes_dynamic_pricing import dynamic_pricing_bp # noqa: E402
from routes_referrals       import referrals_bp       # noqa: E402
from routes_cron            import cron_bp            # noqa: E402

app.register_blueprint(auth_bp)
app.register_blueprint(ai_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(coord_bp)
app.register_blueprint(participant_bp)
app.register_blueprint(payment_bp)
app.register_blueprint(judge_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(feedback_bp)
app.register_blueprint(chatbot_bp)
app.register_blueprint(ticket_bp)
app.register_blueprint(forms_bp)
app.register_blueprint(portfolio_bp)
app.register_blueprint(sponsors_bp)
app.register_blueprint(teams_bp)
app.register_blueprint(placement_bp)
app.register_blueprint(certificates_bp)
app.register_blueprint(certificate_studio_bp)
app.register_blueprint(certificate_issue_bp)
app.register_blueprint(certificate_badge_bp)
app.register_blueprint(upi_bp)
app.register_blueprint(naac_bp)
app.register_blueprint(impact_bp)
app.register_blueprint(reach_bp)
app.register_blueprint(whatsapp_bp)
from services_reach import powered_by as _powered_by, share_meta as _share_meta  # noqa: E402  (UPG-146)
app.jinja_env.globals.update(powered_by=_powered_by, share_meta=_share_meta)
app.jinja_env.globals.update(app_version=__import__('services_releases').version)  # UPG-373
app.jinja_env.globals.update(table_key=__import__('services_sports').table_key)  # UPG-425
app.register_blueprint(sports_bp)
app.register_blueprint(cultural_bp)
app.register_blueprint(sports_live_bp)
app.register_blueprint(sport_events_bp)
from routes_players import players_bp  # noqa: E402  (UPG-424)
app.register_blueprint(players_bp)
app.register_blueprint(push_bp)
app.register_blueprint(checkin_bp)
app.register_blueprint(spoc_bp)
app.register_blueprint(live_bp)
app.register_blueprint(interact_bp)
app.register_blueprint(verification_bp)
app.register_blueprint(matchmaker_bp)
app.register_blueprint(dynamic_pricing_bp)
app.register_blueprint(referrals_bp)
app.register_blueprint(cron_bp)

# ── Phase 1–4 Industrial Upgrade blueprints ──────────────
from routes_api_v1          import api_v1_bp          # noqa: E402
from routes_notifications_v2 import notif_v2_bp       # noqa: E402
from routes_waitlist        import waitlist_bp         # noqa: E402
from routes_coupons         import coupons_bp          # noqa: E402
from auth_oauth             import oauth_bp            # noqa: E402
from auth_2fa               import twofa_bp            # noqa: E402
from routes_compliance      import compliance_bp       # noqa: E402

# ── Phase 5 Global Marketing blueprints ──────────────────
from routes_marketing       import marketing_bp        # noqa: E402
from routes_i18n            import i18n_bp             # noqa: E402
from i18n                   import init_i18n           # noqa: E402
from routes_developer       import developer_bp        # noqa: E402
from routes_analytics       import analytics_bp        # noqa: E402
from routes_ai_features     import ai_features_bp      # noqa: E402
from routes_onboarding      import onboarding_bp       # noqa: E402
from routes_gamification    import gamification_bp     # noqa: E402
from routes_exams           import exams_bp            # noqa: E402
from routes_hackathon       import hackathon_bp        # noqa: E402
from routes_tech            import tech_bp             # noqa: E402  (UPG-611)
from routes_categories      import categories_bp       # noqa: E402  (UPG-606)
from routes_tech_test       import tech_test_bp        # noqa: E402  (UPG-607)
from routes_tech_challenges import tech_challenges_bp  # noqa: E402  (UPG-608)
from routes_tech_stage      import tech_stage_bp       # noqa: E402  (UPG-609)
from routes_results         import results_bp          # noqa: E402  (UPG-501)
from routes_approvals       import approvals_bp        # noqa: E402  (UPG-503)
from routes_event_templates import event_templates_bp  # noqa: E402  (UPG-586)
from routes_budget          import budget_bp           # noqa: E402  (UPG-504)
from routes_od              import od_bp               # noqa: E402  (UPG-506)
from routes_room_calendar   import room_calendar_bp    # noqa: E402  (UPG-507)
from routes_volunteer      import volunteer_bp        # noqa: E402  (UPG-167)
from routes_gallery        import gallery_bp          # noqa: E402  (UPG-170)
from routes_clubs          import clubs_bp            # noqa: E402  (UPG-182)
from routes_stay           import stay_bp             # noqa: E402  (UPG-181)
from routes_transcript     import transcript_bp       # noqa: E402  (UPG-179)
from routes_site_feedback   import site_feedback_bp   # noqa: E402  (UPG-304)

app.register_blueprint(api_v1_bp)
app.register_blueprint(notif_v2_bp)
app.register_blueprint(waitlist_bp)
app.register_blueprint(coupons_bp)
app.register_blueprint(oauth_bp)
app.register_blueprint(twofa_bp)
app.register_blueprint(compliance_bp)

app.register_blueprint(marketing_bp)
app.register_blueprint(i18n_bp)
app.register_blueprint(developer_bp)
app.register_blueprint(analytics_bp)
app.register_blueprint(ai_features_bp)
app.register_blueprint(onboarding_bp)
app.register_blueprint(gamification_bp)
app.register_blueprint(exams_bp)
app.register_blueprint(hackathon_bp)
app.register_blueprint(tech_bp)
app.register_blueprint(categories_bp)
app.register_blueprint(tech_test_bp)
app.register_blueprint(tech_challenges_bp)
app.register_blueprint(tech_stage_bp)
app.register_blueprint(results_bp)
app.register_blueprint(approvals_bp)
app.register_blueprint(event_templates_bp)
app.register_blueprint(budget_bp)
app.register_blueprint(od_bp)
app.register_blueprint(room_calendar_bp)
app.register_blueprint(volunteer_bp)
app.register_blueprint(gallery_bp)
app.register_blueprint(clubs_bp)
app.register_blueprint(stay_bp)
app.register_blueprint(transcript_bp)
app.register_blueprint(site_feedback_bp)

# Initialise internationalization helpers on app
init_i18n(app)

# ── Tenant resolution middleware ─────────────────────────
from middleware_tenant import init_tenant_middleware  # noqa: E402
init_tenant_middleware(app, db)

# ── Security hardening middleware ────────────────────────
from security_middleware import init_security_middleware  # noqa: E402
init_security_middleware(app)

# CSRF exemption for stateless REST API endpoints authenticating via JWT Bearer tokens
# (RFC 6750) and public token exchange endpoints.
# Session cookie-authenticated blueprints (ai_bp, chatbot_bp, forms_bp, notif_v2_bp,
# waitlist_bp, coupons_bp, compliance_bp, checkin_bp, blast_preview) are strictly CSRF-protected.
for _bearer_bp in (api_v1_bp,):
    try:
        csrf.exempt(_bearer_bp)
    except Exception as exc:
        logger.warning("CSRF exempt failed for %s: %s", _bearer_bp.name, exc)

# Razorpay calls its webhook server to server; its signature authenticates it (UPG-30)
from routes_payment import price_preview, razorpay_webhook  # noqa: E402
csrf.exempt(price_preview)
csrf.exempt(razorpay_webhook)
# The scheduler calls the cron endpoint with a shared secret, not a session (UPG-07)
csrf.exempt(cron_bp)
# The WhatsApp provider calls its webhook with its own signature, not a session (UPG-147)
csrf.exempt(whatsapp_webhook)


# The three-bar side menu, one per role (UPG-501, templates/includes/side_menu.html)
import services_menu as _services_menu  # noqa: E402
def _side_menu(role, signed_in, path=None):
    from i18n import get_locale
    try:
        locale = get_locale()
    except Exception:
        locale = 'en'
    staff_roles = []
    if signed_in:   # what they help with at events (UPG-630, UPG-632)
        import services_staff
        from flask import session
        staff_roles = services_staff.of_session(session)
    sections = _services_menu.menu_for(role, signed_in, staff_roles)
    if signed_in and role in _services_menu.SPOC_ROLES:   # jump to an event from any page (UPG-560)
        try:
            from flask import session
            sections = _services_menu.with_events(sections, session.get('spoc_menu_events'))
        except Exception:
            pass
    return _services_menu.localised(sections, locale)


app.jinja_env.globals['side_menu'] = _side_menu
app.jinja_env.globals['side_menu_current'] = _services_menu.current_href


def _page_help(role, path, key=None):
    """ "How this page works" for organiser pages (UPG-561)."""
    try:
        import services_page_help
        import services_staff
        from flask import session
        found = services_page_help.help_for(path, role, key)
        if not found and 'EventCoordinator' in services_staff.of_session(session):   # they coordinate an event (UPG-630)
            found = services_page_help.help_for(path, 'EventCoordinator', key)
        return found
    except Exception:
        return None


app.jinja_env.globals['page_help'] = _page_help


def _nice_date(value):
    """UPG-565: "2026-12-28" reads "Mon, 28 Dec 2026". Anything that isn't a date comes back as given."""
    import datetime as _dt
    text = str(value or '').strip()
    try:
        day = _dt.date.fromisoformat(text[:10])
    except ValueError:
        return text or 'Date not set'
    return day.strftime('%a, ') + str(day.day) + day.strftime(' %b %Y')


app.jinja_env.filters['nice_date'] = _nice_date


# A path at the top of every page that doesn't set its own (UPG-530)
def _breadcrumbs_for(title=''):
    import services_breadcrumbs
    from flask import request, session
    path = request.path
    sections = _side_menu(session.get('role', ''), session.get('user_id'), path)
    event = None
    event_id = services_breadcrumbs.event_id_in(path)
    if event_id:
        try:
            from models import db as _db
            doc = _db.collection('events').document(event_id).get()
            if doc.exists:
                event = dict(doc.to_dict() or {}, id=doc.id)
        except Exception:
            event = None
    return services_breadcrumbs.trail(sections, path, title, event,
                                      _services_menu.current_href(sections, path))


app.jinja_env.globals['breadcrumbs_for'] = _breadcrumbs_for


@app.context_processor
def inject_auth_features():
    google_configured = bool(
        app.config.get('OAUTH_GOOGLE_CLIENT_ID')
        or app.config.get('GOOGLE_CLIENT_ID')
    )
    twofa_available = bool(app.config.get('TWO_FA_AVAILABLE', True))
    try:
        import pyotp
        import qrcode
        if pyotp is None or qrcode is None:
            twofa_available = False
    except Exception:
        twofa_available = False

    return {
        'google_oauth_configured': google_configured,
        'twofa_available': twofa_available,
        # Help and privacy requests (D-4, UPG-42); unset, pages show no address
        'support_email': __import__('services_institution').profile(db)['support_email'],
        # Browser push opt-in, only once VAPID keys are set (UPG-157)
        'push_enabled': (push_on := __import__('services_push').configured()),
        'push_public_key': __import__('services_push').public_key() if push_on else '',
    }



# =========================================================
# ROLE → DASHBOARD MAP  (defined in utils.py — imported above)
# =========================================================

# =========================================================
# NOISE SUPPRESSORS
# =========================================================
@app.route('/apple-touch-icon.png')
@app.route('/apple-touch-icon-precomposed.png')
def apple_touch_icon():
    """iPhone, iPad and Mac Safari ask for this at the site root when a page
    names no icon, e.g. a shared link saved to the home screen (UPG-536)."""
    return send_from_directory(app.static_folder, 'apple-touch-icon.png', mimetype='image/png',
                               max_age=86400)


@app.route('/favicon.ico')
def favicon():
    try:
        from flask import send_from_directory
        return send_from_directory(
            os.path.join(app.root_path, 'static'),
            'favicon.ico', mimetype='image/vnd.microsoft.icon')
    except Exception:
        return Response(status=204)

@app.route('/cdn-cgi/<path:subpath>')
def cdn_cgi_suppress(subpath):
    return Response(status=204)

# =========================================================
# PWA: service worker served from root scope + offline page
# =========================================================
@app.route('/sw.js')
def service_worker():
    import services_build   # each deploy's worker keeps its own copy of the files (UPG-631)
    with open(os.path.join(app.root_path, 'static', 'sw.js'), encoding='utf-8') as f:
        resp = Response(services_build.worker(f.read()), mimetype='application/javascript')
    # Service worker needs to be controlled at the root — never cache it long.
    resp.headers['Service-Worker-Allowed'] = '/'
    resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return resp

@app.route('/server/saptha_app/static/<path:filename>')
@app.route('/static/<path:filename>')
def serve_custom_static(filename):
    from flask import send_from_directory
    return send_from_directory(os.path.join(app.root_path, 'static'), filename)

@app.route('/manifest.webmanifest')
def pwa_manifest():
    from flask import send_from_directory
    return send_from_directory(
        os.path.join(app.root_path, 'static'),
        'manifest.webmanifest', mimetype='application/manifest+json')

@app.route('/offline')
def offline_page():
    return render_template('offline.html')

@app.route('/.well-known/<path:subpath>')
def well_known_suppress(subpath):
    return Response(status=204)


# =========================================================
# LEGAL PAGES — Privacy Policy & Terms of Service
# Required under Indian DPDP Act 2023 and IT Act 2008
# =========================================================
@app.route('/privacy')
def privacy_policy():
    from services_privacy import PRIVACY_NOTICE_VERSION
    return render_template('public/privacy.html', privacy_notice_version=PRIVACY_NOTICE_VERSION)

@app.route('/terms')
def terms_of_service():
    return render_template('public/terms.html')

# =========================================================
# HEALTH CHECK — For load balancers & monitoring
# =========================================================
def _database_ok():
    """One real round trip to the database: SELECT 1 on the SQL layer, or one
    document read in Firestore mode. Never raises."""
    try:
        from db_adapter import SQLFirestoreAdapter
        if isinstance(db, SQLFirestoreAdapter):
            from sqlalchemy import text
            from db_pg import get_engine
            with get_engine().connect() as conn:
                conn.execute(text('SELECT 1')).scalar()
        else:
            next(iter(db.collection('users').limit(1).stream()), None)
        return True
    except Exception:
        logger.exception("Health check: the database is unreachable")
        return False


@app.route('/health', methods=['GET'])
@limiter.exempt
def health_check():
    """Liveness and database check for Cloud Run and load balancers: 200 or
    503, never error details (they're in the log). UPG-20."""
    ok = _database_ok()
    return jsonify({
        'status': 'healthy' if ok else 'unhealthy',
        'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'version': os.environ.get('K_REVISION') or __import__('services_releases').version(),   # UPG-793
    }), 200 if ok else 503


@app.route('/health/ready', methods=['GET'])
@limiter.exempt
def ready_check():
    """Readiness: the database answers. No error details."""
    ok = _database_ok()
    return jsonify({'ready': ok}), 200 if ok else 503

# =========================================================
# HOME
# =========================================================
@app.route('/')
def home():
    if 'user_id' in session:
        role = session.get('role', '')
        dest = ROLE_REDIRECTS.get(role, '/')
        if dest != '/':
            return redirect(dest)

    # Query & filter parameters
    q = (request.args.get('q') or request.args.get('search') or '').strip().lower()
    filter_dept = (request.args.get('dept') or request.args.get('department') or '').strip().lower()
    filter_type = (request.args.get('type') or request.args.get('event_type') or request.args.get('category') or '').strip().lower()
    filter_mode = (request.args.get('mode') or request.args.get('event_mode') or '').strip().lower()
    filter_fee = (request.args.get('fee') or request.args.get('pricing') or request.args.get('pricing_type') or '').strip().lower()

    # Visibility scoping
    viewer_email = (session.get('user_id') or '').strip().lower()
    viewer_role = session.get('role') or ''
    is_admin = viewer_role in ('SuperAdmin', 'Super Admin', 'UniversityAdmin')
    viewer_dept = session.get('user', {}).get('department')
    if not viewer_dept and viewer_email and db:
        try:
            udoc = db.collection('users').document(viewer_email).get()
            if udoc.exists:
                viewer_dept = udoc.to_dict().get('department')
        except Exception:
            pass

    current_date = datetime.datetime.now().strftime("%Y-%m-%d")
    events = []
    calendar_events = []
    ticker_events = []
    registered_event_ids = []
    registered_events_map = {}

    cat_icon_map = {
        'Technical':  'fa-laptop-code',
        'Cultural':   'fa-music',
        'Sports':     'fa-running',
        'Management': 'fa-briefcase',
        'Workshop':   'fa-tools',
        'General':    'fa-calendar-alt',
    }

    color_map = {
        'Technical':  '#f37021',
        'Cultural':   '#7c3aed',
        'Sports':     '#10b981',
        'Management': '#0891b2',
    }

    try:
        if db is not None:
            if session.get('user_id') and session.get('role') == 'Student':
                try:
                    regs = db.collection('registrations').where('lead_email', '==', session['user_id']).stream()
                    for r in regs:
                        rd = r.to_dict()
                        if (rd.get('status') or '').strip().lower() != 'cancelled' and rd.get('event_id'):
                            eid = str(rd['event_id'])
                            registered_event_ids.append(eid)
                            registered_events_map[eid] = r.id
                except Exception as e:
                    app.logger.error("Error fetching student registrations: %s", e)

            event_list = db.collection('events').stream()
            for e in event_list:
                d = e.to_dict() if hasattr(e, 'to_dict') else e
                if not isinstance(d, dict): continue
                d['id'] = getattr(e, 'id', None) or d.get('id') or 'event-demo'
                # Published, not private, department-only for that department (UPG-73)
                from services_event_types import is_listed
                if not is_listed(d, viewer_dept=(viewer_dept or '') if viewer_email else '', is_admin=is_admin):
                    continue
                ev_dept = str(d.get('department') or d.get('org_unit_id') or '').strip().lower()

                # Search query
                if q:
                    searchable = f"{d.get('title','')} {d.get('description','')} {d.get('venue','')} {d.get('category','')} {d.get('rules','')}".lower()
                    if q not in searchable:
                        continue

                # Department filter
                if filter_dept and filter_dept != 'all':
                    if filter_dept not in (ev_dept, str(d.get('org_unit_id') or '').lower(), str(d.get('department') or '').lower()):
                        continue

                # Event type filter
                if filter_type and filter_type != 'all':
                    from services_event_types import matches_kind
                    if not matches_kind(d, filter_type):   # UPG-654
                        continue

                # Mode filter
                if filter_mode and filter_mode != 'all':
                    ev_mode_val = str(d.get('mode') or d.get('event_mode') or ('online' if 'online' in str(d.get('venue') or '').lower() else 'offline')).lower()
                    if filter_mode != ev_mode_val:
                        continue

                # Fee filter
                if filter_fee and filter_fee != 'all':
                    fee_val = float(d.get('fee') or (d.get('fees') or {}).get('regular', 0) or 0)
                    is_free = (fee_val == 0.0) or (d.get('pricing_type') == 'free')
                    if filter_fee == 'free' and not is_free:
                        continue
                    if filter_fee == 'paid' and is_free:
                        continue

                d.setdefault('description', 'An exciting event at Sapthagiri NPS University.')
                d.setdefault('registration_count', 0)
                d.setdefault('entry_fee', 0)
                d.setdefault('category', 'General')
                # One registration state for the card, the popup and the form (UPG-266)
                d['reg_state'] = registration_state.for_event(db, d['id'], d)
                d['is_closed'] = not d['reg_state']['registerable']
                events.append(d)

            # What a visitor can register for comes first; what is over, last (UPG-294)
            events.sort(key=lambda x: registration_state.listing_key(x['reg_state'], x.get('date')))
    except Exception as exc:
        app.logger.error("Home page event loading error: %s", exc)

    if request.args.get('format') == 'json' or request.headers.get('Accept') == 'application/json':
        return jsonify({
            'total_events': len(events),
            'events': [public_facts(ev) for ev in events],
            'count': len(events),
        })

    for d in events:
        cat = d.get('category', 'General')
        calendar_events.append({
            'title': d.get('title', 'Event'),
            'start': d.get('date', ''),
            'url': f"/forms/register/{d['id']}",
            'color': color_map.get(cat, '#0d2d62'),
        })

    for d in events[:10]:
        raw_date = d.get('date', '')
        try:
            fmt_date = datetime.datetime.strptime(raw_date, '%Y-%m-%d').strftime('%b %d')
        except Exception:
            fmt_date = raw_date
        reg_count = d.get('registration_count', 0)
        cat = d.get('category', 'General')
        ticker_events.append({
            'title': d.get('title', 'Event'),
            'date': fmt_date,
            'icon': cat_icon_map.get(cat, 'fa-calendar-alt'),
            'category': cat,
            'reg_count': reg_count,
            'event_id': d.get('id', ''),
        })

    # The hero's "Coming up" list and the counts beside it, from the events
    # above; the university's own facts come from university_info (UPG-86)
    from university_info import UNIVERSITY, SOURCE_URL
    # "Coming up": upcoming events that take registrations or will (UPG-266)
    upcoming = [d for d in events if d['reg_state']['key'] in ('open', 'waitlist', 'not_open', 'programme')]
    open_events = [d for d in upcoming if d['reg_state']['registerable']]
    month = current_date[:7]
    # Live scoring to watch, at the top of the page (UPG-457)
    try:
        import services_live_match
        watch_live = services_live_match.watchable(db, events) if db is not None else []
    except Exception as exc:
        app.logger.warning("Watch live list failed: %s", exc)
        watch_live = []
    _ctx = {
        'watch_live': watch_live,
        'university': UNIVERSITY,
        'university_source': SOURCE_URL,
        'coming_up': (open_events or upcoming)[:3],
        'open_count': len(open_events),
        'this_month_count': sum(1 for d in events if str(d.get('date') or '')[:7] == month),
        'events': events,
        'current_date': current_date,
        'today_date': current_date,
        'calendar_events': json.dumps(calendar_events),
        'ticker_events': ticker_events,
        'no_firebase': db is None,
        'registered_event_ids': registered_event_ids,
        'registered_events_map': registered_events_map,
        'search_query': q,
    }
    return render_template('index.html', **_ctx)


@app.route('/dashboard')
def dashboard_redirect():
    """Send the user to the dashboard for their role (used by shared layouts)."""
    if 'user_id' not in session:
        return redirect('/login')
    return redirect(ROLE_REDIRECTS.get(session.get('role', ''), '/'))


# =========================================================
# UNIVERSAL EVENT DISCOVERY & CATALOG
# =========================================================
def _viewer_is_admin():
    return session.get('role') in ('SuperAdmin', 'Super Admin', 'Admin', 'UniversityAdmin')


def _viewer_department():
    """The signed-in user's department, for department-only events (UPG-73)."""
    if not session.get('user_id') or db is None:
        return ''
    try:
        doc = db.collection('users').document(session['user_id']).get()
        return ((doc.to_dict() or {}).get('department') or '') if doc.exists else ''
    except Exception:
        return ''


@app.route('/events')
def events_catalog():
    """Universal Event Discovery Catalog with multi-facet filtering."""
    query_search = request.args.get('q', '').strip()
    selected_category = request.args.get('category', '').strip()
    selected_type = request.args.get('type', '').strip()
    selected_mode = request.args.get('mode', '').strip()

    from services_event_types import kinds_in_use, matches_kind
    events, listed = [], []
    categories = set()   # what the listed events have, so no choice comes up empty (UPG-654)

    try:
        if db is not None:
            stream = db.collection('events').stream()
            viewer_dept, is_admin = _viewer_department(), _viewer_is_admin()   # once, not for each event (UPG-825)
            for doc in stream:
                ev = doc.to_dict()
                ev['id'] = doc.id
                # Only published, publicly visible events (drafts and private ones never; UPG-73)
                from services_event_types import is_listed
                if not is_listed(ev, viewer_dept=viewer_dept, is_admin=is_admin):
                    continue
                cat = ev.get('category')
                if cat:
                    categories.add(cat)
                listed.append(ev)

                # Apply filters
                if query_search:
                    match_text = f"{ev.get('title', '')} {ev.get('name', '')} {ev.get('description', '')} {ev.get('venue', '')}".lower()
                    if query_search.lower() not in match_text:
                        continue
                if selected_category and ev.get('category', '').lower() != selected_category.lower():
                    continue
                if not matches_kind(ev, selected_type):
                    continue
                if selected_mode and ev.get('event_mode', ev.get('mode', 'offline')).lower() != selected_mode.lower():
                    continue

                events.append(ev)
            # The same order as the home page: what can be registered for first (UPG-294)
            events.sort(key=lambda ev: registration_state.listing_key(
                registration_state.for_event(db, ev['id'], ev), ev.get('date')))
    except Exception as exc:
        logger.error("Error loading events catalog: %s", exc)

    if request.headers.get('Accept') == 'application/json' or request.args.get('format') == 'json':
        return jsonify({'events': [public_facts(ev) for ev in events], 'count': len(events)})

    return render_template(
        'events/catalog.html',
        events=events,
        categories=sorted(categories | ({selected_category} if selected_category else set())),
        kinds=kinds_in_use(listed),
        query_search=query_search,
        selected_category=selected_category,
        selected_type=selected_type,
        selected_mode=selected_mode,
        current_page='events'
    )


# =========================================================
# EVENT ICALENDAR (.ICS) EXPORT
# =========================================================
@app.route('/events/<slug>/calendar.ics')
def event_ics_download(slug):
    """Download RFC 5545 standard iCalendar file for the event."""
    from flask import Response
    from services_venue import generate_event_ics
    from services_event import EventService
    ev = None
    try:
        ev = EventService.get_event_by_slug(db, slug)
    except Exception:
        pass
    if not ev and db is not None:
        try:
            doc = db.collection('events').document(slug).get()
            if doc.exists:
                ev = doc.to_dict()
                ev['id'] = doc.id
        except Exception:
            pass

    if not ev or visibility.file_hidden_from(db, ev, session):   # UPG-276
        return Response("Event not found", status=404)

    ics_content = generate_event_ics(ev)
    return Response(
        ics_content,
        mimetype="text/calendar",
        headers={"Content-Disposition": f"attachment; filename={slug}.ics"}
    )


# =========================================================
# UNIVERSAL EVENT DETAILS (BY SLUG OR ID)
# =========================================================
@app.route('/events/<slug>')
def event_details_by_slug(slug):
    try:
        from services_event import EventService
        ev = EventService.get_event_by_slug(db, slug)
        if ev:
            return event_details(ev['id'])
    except Exception as exc:
        logger.warning("Error looking up event by slug %s: %s", slug, exc)
    return event_details(slug)


# =========================================================
# EVENT DETAILS
# =========================================================
@app.route('/event/<event_id>')
def event_details(event_id):
    try:
        doc = db.collection('events').document(event_id).get()
        if not doc.exists:
            return render_template('404.html'), 404

        event       = doc.to_dict() or {}
        event['id'] = event_id
        status = (event.get('status') or '').lower()
        if status in ('draft', 'pending_approval'):
            from services_permission import can
            if not can(session, 'edit_event', event, db=db):
                return render_template('404.html'), 404
        import services_clubs   # a club's members-only event is for its members (UPG-182)
        if not services_clubs.may_join_event(db, event, session):
            return render_template('404.html'), 404
        import services_share   # the share link the visitor came from (UPG-162)
        services_share.capture(session, event_id, event, request.args)
        event.setdefault('title',              'Event')
        event.setdefault('description',        '')
        event.setdefault('overview',           '')
        event.setdefault('rules',              '')
        prizes_val = event.get('prizes')
        if not isinstance(prizes_val, dict):
            event['prizes'] = {'1st': '—', '2nd': '—', '3rd': '—', **_prize_places(prizes_val)}
        event.setdefault('date',               'TBD')
        event.setdefault('deadline',           '')
        if not event.get('venue'):
            event['venue'] = venue_label(event)   # its room, "Online" or "Venue to be announced" (UPG-65, UPG-111)
        event.setdefault('category',           'General')
        event.setdefault('entry_fee',          0)
        event.setdefault('is_team_event',      False)
        event.setdefault('registration_count', 0)
        event.setdefault('judging_criteria',   [])
        event.setdefault('media_urls',         [])
        event.setdefault('banner_url',         '')
        event.setdefault('status',             'active')
        org_val = event.get('organizer')
        if not isinstance(org_val, dict):
            org_str = org_val if isinstance(org_val, str) else event.get('created_by', 'SNPSU')
            event['organizer'] = {
                'name': org_str,
                'email': event.get('created_by') if (event.get('created_by') and '@' in str(event.get('created_by'))) else '',
                'phone': '',
                'group_link': ''
            }

        if 'fees' not in event or not isinstance(event['fees'], dict):
            event['fees'] = {'regular': event.get('entry_fee', 0)}

        event.setdefault('staff',              [])
        event.setdefault('fee',                event.get('entry_fee', 0))
        event.setdefault('price',              event.get('entry_fee', 0))
        event.setdefault('organiser',          event['organizer'])

        if 'limits' not in event or not isinstance(event['limits'], dict):
            event['limits'] = {
                'max_participants': 0,   # no limit set: no seat count shown, not an invented 200 (UPG-65)
                'team_min': event.get('min_team_size', 1),
                'team_max': event.get('max_team_size', 1)
            }
        else:
            event['limits'].setdefault('max_participants', 0)
            event['limits'].setdefault('team_min', event.get('min_team_size', 1))
            event['limits'].setdefault('team_max', event.get('max_team_size', 1))

        reg_count = event.get('registration_count', 0)
        limits    = event['limits']
        max_p     = limits.get('max_participants', 0)

        is_registered = False
        prefill = None
        if session.get('user_id'):
            q = (db.collection('registrations')
                   .where(filter=FieldFilter('event_id',   '==', event_id))
                   .where(filter=FieldFilter('lead_email', '==', session['user_id']))
                   .limit(1).stream())
            is_registered = any(q)

            if session.get('role') == 'Student':
                u_doc = db.collection('users').document(session['user_id']).get()
                if u_doc.exists:
                    u = u_doc.to_dict()
                    prefill = {
                        'name':  u.get('name', ''),
                        'email': session['user_id'],
                        'usn':   u.get('usn', ''),
                        'phone': u.get('phone', ''),
                    }

        # Tournament data if present (UPG-13)
        t = event.get('tournament') or {}
        t_names, t_table, t_champ, t_groups, t_podium = {}, [], None, [], {}
        t_pools, t_logos = [], {}
        if t:
            try:
                import services_sports
                t_names = services_sports.names(t)
                t_table = services_sports.standings(t) if t.get('format') == 'league' else []
                t_champ = services_sports.champion(t)
                t_groups = services_sports.group_tables(t) if t.get('format') == 'groups' else []  # UPG-591
                t_podium = services_sports.podium(t)
                t_pools = services_sports.pool_tables(t)          # UPG-381
                t_logos = services_sports.logos(t)                # UPG-386
            except Exception:
                pass

        # Kind of event, its fest, and a fest's programme (UPG-73, UPG-74)
        from services_event_types import get_type, in_programme, id_variants
        spec = get_type(event.get('event_type'))
        parent_fest, fest_events = None, []
        if event.get('parent_event_id'):
            p_doc = db.collection('events').document(event['parent_event_id']).get()
            if p_doc.exists:
                parent_fest = dict(p_doc.to_dict() or {}, id=p_doc.id)
        if event.get('is_fest'):
            fest_events = sorted(
                [dict(d.to_dict() or {}, id=d.id) for d in
                 db.collection('events').where('parent_event_id', 'in', id_variants(doc.id) + id_variants(event_id)).stream()],
                key=lambda e: (str(e.get('date') or ''), str(e.get('time') or '')))
            from services_results import _visible as results_shown
            viewer = {'viewer_dept': _viewer_department(), 'is_admin': _viewer_is_admin()}   # as the results page asks
            fest_events = [dict(e, results_shown=results_shown(e, **viewer)) for e in fest_events if in_programme(e)]

        # Seats taken: counted from the registrations, not the cached counter (UPG-81, UPG-92)
        reg_count = sum(1 for r in db.collection('registrations').where('event_id', '==', event_id).stream()
                        if str((r.to_dict() or {}).get('status') or '').lower() not in ('cancelled', 'refunded'))
        from utils_email import _base_url
        share_url = f"{_base_url()}/event/{event_id}"
        try:
            days_until = (datetime.date.fromisoformat(str(event.get('date'))[:10]) - datetime.date.today()).days
        except ValueError:
            days_until = None
        reg_state = registration_state.for_event(db, event_id, event)   # UPG-266
        from services_venue import get_google_calendar_url   # the event's own time (UPG-660)
        page_args = dict(share_url=share_url, days_until=days_until, closed=not reg_state['registerable'],
                         reg_state=reg_state, google_calendar_url=get_google_calendar_url(event),
                         calendar_file=not visibility.file_hidden_from(db, event, session))

        # The home page's event popup shows the same content (UPG-92)
        if request.args.get('fragment') == '1':
            return render_template('public/event_fragment.html', event=event, spec=spec,
                                   parent_fest=parent_fest, fest_events=fest_events,
                                   is_registered=is_registered, reg_count=reg_count, fragment=True,
                                   t=t, names=t_names, table=t_table, champion=t_champ,
                                   group_tables=t_groups, podium=t_podium,
                                   pool_tables=t_pools, logos=t_logos, **page_args)

        return render_template('public/event_details.html',
                               fragment=False, **page_args,
                               started_words=registration_state.started_words(event),   # UPG-713
                               event=event,
                               spec=spec, parent_fest=parent_fest, fest_events=fest_events,
                               is_registered=is_registered,
                               reg_count=reg_count,
                               max_p=max_p,
                               prefill=prefill,
                               t=t,
                               names=t_names,
                               table=t_table,
                               champion=t_champ,
                               group_tables=t_groups,
                               podium=t_podium,
                               pool_tables=t_pools, logos=t_logos)
    except Exception as exc:
        app.logger.error("Event details error: %s", exc)
        return render_template('500.html'), 500


@app.route('/sports/fixtures/<event_id>')
def sports_fixtures_alias(event_id):
    """Public fixtures alias route (UPG-13)."""
    return redirect(f'/tournament/fixtures/{event_id}')


# =========================================================
# REGISTRATION CONFIRMED PAGE
# =========================================================
@app.route('/registration/confirmed')
def registration_confirmed():
    data = session.pop('reg_confirmed', None)
    if not data:
        return redirect('/participant/dashboard')
    data.pop('raw_password', None)  # never shown (BLK-02)
    data['user_email'] = data.get('user_email') or session.get('user_id', '')
    return render_template('participant/registration_confirmed.html', **data)


def _events_of(db_client, email):
    """The events a student is in, as the one who registered or as a team member (UPG-656)."""
    from routes_participant import member_registrations
    own = [r.to_dict() or {} for r in db_client.collection('registrations').where('lead_email', '==', email).stream()]
    return list(dict.fromkeys(str(r['event_id']) for r in own + [data for _, data in member_registrations(email)]
                              if r.get('event_id') and str(r.get('status') or '').strip().lower() != 'cancelled'))


def _filter_calendar_events(events_stream, args, session_dict, db_client, listed=None):
    """
    Applies filters and visibility rules to events for the university calendar and public discovery.
    Respects visibility: department-only events are hidden from other departments.
    """
    from services_venue import get_google_calendar_url

    viewer_email = (session_dict.get('user_id') or '').strip().lower()
    viewer_role = session_dict.get('role') or ''
    is_admin = viewer_role in ('SuperAdmin', 'Super Admin', 'UniversityAdmin')

    viewer_dept = session_dict.get('user', {}).get('department')
    if not viewer_dept and viewer_email and db_client:
        try:
            udoc = db_client.collection('users').document(viewer_email).get()
            if udoc.exists:
                viewer_dept = udoc.to_dict().get('department')
        except Exception:
            pass

    filter_dept = (args.get('dept') or args.get('department') or '').strip().lower()
    filter_type = (args.get('event_type') or args.get('type') or args.get('category') or '').strip().lower()
    filter_mode = (args.get('mode') or args.get('event_mode') or '').strip().lower()
    filter_fee = (args.get('fee') or args.get('pricing') or args.get('pricing_type') or '').strip().lower()
    my_events_only = str(args.get('my_events', '')).lower() in ('1', 'true', 'yes')

    user_registered_event_ids = set()
    if my_events_only and viewer_email and db_client:
        user_registered_event_ids = set(_events_of(db_client, viewer_email))

    filtered_events = []
    for doc in events_stream:
        ev = doc.to_dict() if hasattr(doc, 'to_dict') else doc
        ev_id = doc.id if hasattr(doc, 'id') else ev.get('id')
        ev['id'] = ev_id

        # Published, not private, department-only for that department (UPG-73)
        from services_event_types import is_listed
        if not is_listed(ev, viewer_dept=(viewer_dept or '') if viewer_email else '', is_admin=is_admin):
            continue
        if listed is not None:
            listed.append(ev)
        ev_dept = str(ev.get('department') or ev.get('org_unit_id') or '').strip().lower()

        # "My events" filter
        if my_events_only and str(ev_id) not in user_registered_event_ids:
            continue

        # Department / Club filter
        if filter_dept and filter_dept != 'all':
            unit_ids = {ev_dept, str(ev.get('org_unit_id') or '').lower(), str(ev.get('department') or '').lower()}
            if filter_dept not in unit_ids:
                continue

        # Event type filter
        if filter_type and filter_type != 'all':
            from services_event_types import matches_kind
            if not matches_kind(ev, filter_type):   # UPG-654
                continue

        # Online / Offline mode filter
        if filter_mode and filter_mode != 'all':
            ev_mode_val = str(ev.get('mode') or ev.get('event_mode') or ('online' if 'online' in str(ev.get('venue') or '').lower() else 'offline')).lower()
            if filter_mode != ev_mode_val:
                continue

        # Free / Paid filter
        if filter_fee and filter_fee != 'all':
            fee_val = float(ev.get('fee') or (ev.get('fees') or {}).get('regular', 0) or 0)
            is_free = (fee_val == 0.0) or (ev.get('pricing_type') == 'free')
            if filter_fee == 'free' and not is_free:
                continue
            if filter_fee == 'paid' and is_free:
                continue

        if (ev.get('room_id') or ev.get('roomId')) and not ev.get('room_name') and db_client:
            try:
                r_id = ev.get('room_id') or ev.get('roomId')
                rdoc = db_client.collection('rooms').document(str(r_id)).get()
                if rdoc.exists:
                    ev['room_name'] = rdoc.to_dict().get('name')
            except Exception:
                pass

        ev['google_calendar_url'] = get_google_calendar_url(ev)
        ev['ics_url'] = f"/events/{ev.get('slug') or ev_id}/calendar.ics"
        filtered_events.append(ev)

    return filtered_events


# =========================================================
# CALENDAR JSON FEED
# =========================================================
@app.route('/api/calendar')
def get_calendar_json():
    try:
        color_map = {'Technical':'#f37021','Cultural':'#7c3aed',
                     'Sports':'#10b981','Management':'#0891b2'}
        all_docs = list(db.collection('events').stream())
        filtered_events = _filter_calendar_events(all_docs, request.args, session, db)

        out = []
        for ev in filtered_events:
            cat = ev.get('category', 'General')
            start_val = ev.get('start_datetime') or ev.get('date', '')
            end_val = ev.get('end_datetime')
            out.append({
                'id': ev.get('id'),
                'title': ev.get('title', 'Event'),
                'start': start_val,
                'end': end_val,
                'url': f"/forms/register/{ev.get('id')}",
                'color': color_map.get(cat, '#1a2557'),
                'category': cat,
                'venue': venue_label(ev),
                'google_calendar_url': ev.get('google_calendar_url'),
                'ics_url': ev.get('ics_url'),
                'event_mode': ev.get('event_mode', 'offline'),
                'pricing_type': ev.get('pricing_type', 'free'),
            })
        return jsonify(out)
    except Exception as exc:
        app.logger.error("API Calendar error: %s", exc)
        return jsonify([])


# =========================================================
# PUBLIC & UNIVERSITY EVENTS CALENDAR
# =========================================================
@app.route('/calendar')
def events_calendar():
    from utils_email import _base_url
    public_feed = f'{_base_url()}/calendar/public.ics'      # UPG-292
    color_map = {'Technical':'#f37021','Cultural':'#7c3aed',
                 'Sports':'#10b981','Management':'#0891b2'}
    try:
        all_docs = list(db.collection('events').stream())
        listed = []   # every event the viewer may see, so the Type list has their kinds (UPG-654)
        filtered_events = _filter_calendar_events(all_docs, request.args, session, db, listed)
        from services_event_types import kinds_in_use
        org_units = [u.to_dict() for u in db.collection('org_units').stream()] if db else []

        cal_events = []
        for d in filtered_events:
            cat = d.get('category', 'General')
            start_val = d.get('start_datetime') or d.get('date', '')
            cal_events.append({
                'id':       d.get('id'),
                'title':    d.get('title', 'Event'),
                'start':    start_val,
                'end':      d.get('end_datetime'),
                'url':      f"/forms/register/{d.get('id')}",
                'color':    color_map.get(cat, '#1a2557'),
                'category': cat,
                'venue':    venue_label(d),
                'google_calendar_url': d.get('google_calendar_url'),
                'ics_url': d.get('ics_url'),
            })

        return render_template(
            'public/calendar.html',
            events=filtered_events,
            calendar_events=cal_events,
            org_units=org_units,
            kinds=kinds_in_use(listed),
            filters=request.args,
            public_feed=public_feed,
        )
    except Exception as exc:
        app.logger.error("Calendar page error: %s", exc)
        return render_template('public/calendar.html', events=[], calendar_events=[], org_units=[], filters={}, public_feed=public_feed)


# =========================================================
# PERSONAL CALENDAR FEED (.ICS)
# =========================================================
def calendar_feed_url():
    """Subscribe URL for the logged-in user's feed (signed token; BLK-04)."""
    email = (session.get('user_id') or '').lower()
    if not email:
        return '/calendar/feed.ics'
    from services_accounts import make_calendar_feed_token
    try:
        udoc = db.collection('users').document(email).get()
        version = (udoc.to_dict() or {}).get('calendar_feed_version', 0) if udoc.exists else 0
    except Exception:
        version = 0
    return f"/calendar/feed.ics?token={make_calendar_feed_token(email, version)}"


app.jinja_env.globals.update(calendar_feed_url=calendar_feed_url)
from utils import venue_label  # noqa: E402
app.jinja_env.globals.update(venue_label=venue_label)  # never an invented place (UPG-111)
from utils_links import page_back, role_home  # noqa: E402
app.jinja_env.globals.update(page_back=page_back, role_home=role_home)  # Back on every page (UPG-103)
app.jinja_env.globals.update(team_limits=lambda ev: __import__('routes_forms').team_limits(ev))   # UPG-829


@app.route('/calendar/feed/rotate', methods=['POST'])
def rotate_calendar_feed():
    """Invalidate every earlier subscribe link for this user."""
    email = (session.get('user_id') or '').lower()
    if not email:
        return redirect('/login')
    udoc = db.collection('users').document(email).get()
    version = int((udoc.to_dict() or {}).get('calendar_feed_version', 0) or 0) if udoc.exists else 0
    db.collection('users').document(email).update({'calendar_feed_version': version + 1})
    flash("Your calendar link was reset. Re-subscribe with the new link.", "info")
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url) else '/participant/my_events')


@app.route('/calendar/public.ics')
def public_calendar_feed():
    """Every public event, for a phone's calendar or a notice board to subscribe to: what a
    visitor sees in the catalogue, whoever asks (UPG-292)."""
    from flask import Response
    from services_event_types import is_listed
    from services_venue import generate_calendar_feed_ics
    from utils_email import _base_url
    events = []
    for doc in db.collection('events').stream():
        ev = dict(doc.to_dict() or {}, id=doc.id)
        if is_listed(ev, viewer_clubs=()) and ev.get('date'):
            events.append(ev)
    events.sort(key=lambda ev: (str(ev['date']), str(ev.get('time') or ''), ev['id']))
    feed = generate_calendar_feed_ics(events, calendar_name="Campus events", link_to=lambda ev: f"{_base_url()}/event/{ev['id']}")
    return Response(feed, mimetype="text/calendar", headers={
        "Content-Disposition": "inline; filename=campus-events.ics", "Cache-Control": "private, max-age=900"})


@app.route('/calendar/feed.ics')
def personal_calendar_feed():
    """Download RFC 5545 standard personal iCalendar feed for user's registered events.

    Only the logged-in user's own events, or the user named by a signed feed
    token (for calendar apps). ``?user=`` is ignored (BLK-04).
    """
    from flask import Response
    from services_venue import generate_calendar_feed_ics

    user_email = session.get('user_id')
    if not user_email and request.args.get('token'):
        from services_accounts import load_calendar_feed_token
        user_email = load_calendar_feed_token(request.args['token'], db)
    if not user_email:
        empty_ics = (
            "BEGIN:VCALENDAR\r\n"
            "VERSION:2.0\r\n"
            "PRODID:-//SapthaEvent//Personal Feed//EN\r\n"
            "X-WR-CALNAME:SapthaEvent Personal Feed\r\n"
            "END:VCALENDAR\r\n"
        )
        return Response(empty_ics, mimetype="text/calendar", headers={"Content-Disposition": "inline; filename=events_feed.ics"})

    clean_email = user_email.strip().lower()
    events_list = []
    for ev_id in _events_of(db, clean_email):
        ev_doc = db.collection('events').document(ev_id).get()
        if ev_doc.exists:
            ev_data = ev_doc.to_dict()
            ev_data['id'] = ev_doc.id
            events_list.append(ev_data)

    feed_ics = generate_calendar_feed_ics(events_list, calendar_name=f"{clean_email} Events")
    return Response(
        feed_ics,
        mimetype="text/calendar",
        headers={"Content-Disposition": f"inline; filename=personal_feed_{clean_email.split('@')[0]}.ics"}
    )


# =========================================================
# CERTIFICATE VERIFICATION
# =========================================================
@app.route('/verify', methods=['GET', 'POST'])
@limiter.shared_limit(verify_limit, scope='certificate-verify', methods=['POST'])
def verify_lookup():
    """Public lookup form: paste a certificate number and go to its page (UPG-126)."""
    if request.method == 'POST':
        from urllib.parse import quote
        import services_certificates
        cert_id = (request.form.get('cert_id') or '').strip()
        if cert_id:
            if services_certificates.looks_like_number(cert_id):
                cert_id = cert_id.upper()
            return redirect(f"/verify/{quote(cert_id, safe='-_.')}")
    return render_template('public/verify_lookup.html')


# Verify route moved to routes_verification.py blueprint.


# =========================================================
# REQUEST LOGGING MIDDLEWARE
# =========================================================
@app.url_value_preprocessor
def event_id_as_stored(_endpoint, values):
    """An event's id typed without its dashes is the same event: every page
    looks it up as it is stored (UPG-458)."""
    typed = (values or {}).get('event_id')
    if isinstance(typed, str) and re.fullmatch(r'[0-9a-fA-F]{32}', typed):
        values['event_id'] = str(uuid.UUID(typed))


@app.before_request
def end_sessions_of_deactivated_accounts():
    """Every request re-checks the signed-in account: a Super Admin's
    deactivation ends sessions that are already open, not just the next login
    (UPG-76). One user lookup per request; static files and health checks skip it."""
    email = session.get('user_id')
    if not email or request.path.startswith('/static/') or request.path in ('/health', '/health/ready', '/favicon.ico'):
        return None
    try:
        doc = db.collection('users').document(str(email).lower()).get()
        user = (doc.to_dict() or {}) if doc.exists else {}
    except Exception:
        logger.exception("Account check failed for %s", email)
        return None   # a database hiccup shouldn't sign everyone out
    # QA Q-14 (UPG-509): a deleted account, or one whose role was changed,
    # also loses its open session, not only a deactivated one.
    from routes_auth import _login_role
    from services_accounts import password_mark
    import auth_jwt
    # A deleted account leaves a record (auth_jwt.revoke_subject); sessions
    # made in tests without an account document stay as they were.
    if not doc.exists and auth_jwt.subject_revoked(email):
        reason, code, message = ("SESSION_ENDED_DELETED", 'account_deleted',
                                 'This account no longer exists. Contact the portal administrator.')
    elif isinstance(user, dict) and user.get('is_active') is False:
        reason, code, message = ("SESSION_ENDED_DEACTIVATED", 'account_deactivated',
                                 'This account has been deactivated. Contact the portal administrator.')
    elif (isinstance(user, dict) and isinstance(getattr(user.get('role'), 'value', user.get('role')), str)
          and _login_role(user.get('role')) and _login_role(session.get('role')) != _login_role(user.get('role'))):
        reason, code, message = ("SESSION_ENDED_ROLE_CHANGED", 'role_changed',
                                 'Your role on this account was changed. Please log in again.')
    elif password_mark(user) and session.setdefault('pw_mark', password_mark(user)) != password_mark(user):
        # Whoever else was signed in is out once the password changes (UPG-851)
        reason, code, message = ("SESSION_ENDED_PASSWORD_CHANGED", 'password_changed',
                                 'The password of this account was changed. Please log in again.')
    else:
        if isinstance(user, dict) and user:   # their roles on events' staff (UPG-630, UPG-632)
            import services_staff
            services_staff.remember(session, user, db)
        return None
    session.clear()
    log_action(db, reason, f"Open session of {email} ended ({code})")
    if request.path.startswith('/api/') or request.accept_mimetypes.best == 'application/json':
        return jsonify({'error': code}), 401
    flash(message, 'danger')
    return redirect('/login')


@app.before_request
def wait_for_email_check():
    """A self sign-up that hasn't opened its emailed link yet sees only the
    public pages, its own profile and the email check (UPG-522, QA Q-47):
    nothing tied to the address, such as certificates, until it's proved."""
    email = session.get('user_id')
    if not email:
        return None
    import services_email_check
    if services_email_check.is_open(request.path, request.method):
        return None
    try:
        doc = db.collection('users').document(str(email).lower()).get()
        user = (doc.to_dict() or {}) if doc.exists else {}
    except Exception:
        return None
    if not services_email_check.pending(user):
        return None
    if request.path.startswith('/api/') or request.accept_mimetypes.best == 'application/json':
        return jsonify({'error': 'email_check_pending',
                        'message': 'Confirm your email with the link we sent first.'}), 403
    if request.method in ('GET', 'HEAD'):
        # Shown in place of the page (the dashboard after signing up included)
        return render_template('auth/check_email.html', email=email, not_sent=services_email_check.not_sent(user))
    flash("Confirm your email with the link we sent you first; then try again.", 'warning')
    return redirect('/verify_email')


@app.before_request
def site_feedback_gate():
    """While a website feedback round is on (UPG-304), a participant who must
    answer it is sent to its form from every page until they submit; their
    ticket, signing out and the privacy and help pages stay open. Staff are
    never asked. A failure to check never blocks anyone."""
    email = session.get('user_id')
    if not email or session.get('force_reset') or request.method == 'OPTIONS':
        return None
    import services_site_feedback as site_feedback
    if session.get('role') not in site_feedback.PARTICIPANT_ROLES or site_feedback.gate_open(request.path):
        return None
    try:
        due = site_feedback.must_answer(db, str(email), session.get('role', ''), session)
    except Exception:
        logger.exception("Website feedback check failed")
        return None
    if not due:
        return None
    if request.path.startswith('/api/') or request.accept_mimetypes.best == 'application/json' \
            or request.method != 'GET':
        return jsonify({'error': 'feedback_required', 'url': '/website-feedback'}), 403
    from urllib.parse import quote
    full = request.full_path.rstrip('?') if request.query_string else request.path
    return redirect('/website-feedback?next=' + quote(full, safe='/'))


@app.before_request
def hide_unpublished_events():
    """An unpublished event's pages are "not found" to anyone but its staff
    (UPG-638)."""
    if request.endpoint in visibility.PAGES and visibility.hidden_from(db, request.view_args['event_id'], session):
        abort(404)


@app.before_request
def log_request():
    """Log all incoming requests"""
    g.start_time = datetime.datetime.now()
    if request.path not in ['/health', '/health/ready', '/favicon.ico']:
        logger.info(f"→ {request.method} {redact(request.path)} from {request.remote_addr}")   # no link tokens (UPG-152)

@app.after_request
def log_response(response):
    """Log response details"""
    if hasattr(g, 'start_time'):
        duration = (datetime.datetime.now() - g.start_time).total_seconds()
        if request.path not in ['/health', '/health/ready', '/favicon.ico']:
            logger.info(f"← {response.status_code} {request.method} {redact(request.path)} ({duration:.3f}s)")
    return response
@app.after_request
def apply_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options']        = 'SAMEORIGIN'
    response.headers['Referrer-Policy']        = 'strict-origin-when-cross-origin'
    # UPG-535: no other window keeps a handle on ours (popups such as a
    # payment window still work); no Flash/PDF cross-domain policy files
    response.headers.setdefault('Cross-Origin-Opener-Policy', 'same-origin-allow-popups')
    response.headers['X-Permitted-Cross-Domain-Policies'] = 'none'
    # Browsers only ever reach production over HTTPS, so they refuse plain
    # HTTP for a year even on a first click from an http:// link
    if os.environ.get('FLASK_ENV') == 'production':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    # Don't cache HTML pages — allow static assets to cache normally
    if 'text/html' in response.content_type:
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma']        = 'no-cache'
        response.headers['Expires']       = '0'
        import services_build   # tells the service worker which files belong to this page (UPG-631)
        response.headers[services_build.HEADER] = services_build.stamp()
    return services_website.finish(response, request)


# =========================================================
# ERROR HANDLERS
# =========================================================
@app.errorhandler(404)
def not_found(e):
    logger.warning(f"404 Not Found: {redact(request.path)}")
    return render_template('404.html'), 404

# What a refused request says (UPG-653). A 403 says nothing about the page's
# own content, so it gives away no event's name.
REFUSED = {
    400: ('That didn\'t work', 'Something in the request was missing or out of date. Go back, reload the page and try again.'),
    403: ('You can\'t open this page', 'Your account doesn\'t have access to it. If you help run this event, ask its SPOC to add you to it.'),
    405: ('That address opens from a button', 'Go back to the page you came from and use its button.'),
    410: ('This link has ended', 'It worked once, or its time is over. Ask for a new one.'),
    413: ('That file is too big', 'Choose a smaller file and try again.'),
}


def refused(e):
    heading, text = REFUSED[e.code]
    logger.warning(f"{e.code} on {redact(request.path)}")
    if request.path.startswith('/api/') or request.is_json or request.accept_mimetypes.best == 'application/json':
        return jsonify({'status': 'error', 'error': e.name.lower().replace(' ', '_'), 'message': f'{heading}. {text}'}), e.code
    page = make_response(render_template('refused.html', code=e.code, heading=heading, text=text), e.code)
    if e.code == 405 and getattr(e, 'valid_methods', None):
        page.headers['Allow'] = ', '.join(sorted(e.valid_methods))
    return page


for _code in REFUSED:
    app.register_error_handler(_code, refused)


@app.errorhandler(429)
def rate_limited(e):
    logger.warning(f"429 Rate Limit: {request.remote_addr} on {redact(request.path)}")
    return render_template('429.html'), 429

import services_export as _services_export


@app.errorhandler(_services_export.ColumnList)
def download_columns(e):
    """A download's column list, for the "choose columns" box (UPG-325)."""
    return jsonify({'columns': e.columns, 'required': e.required})

@app.errorhandler(500)
def server_error(e):
    logger.error(f"500 Server Error: {e}", exc_info=True)
    return render_template('500.html'), 500


# =========================================================
# GOOGLE SEARCH CONSOLE — site ownership file (UPG-107)
# =========================================================
@app.route('/google8e55d49885709546.html')
def google_site_verification():
    """Google Search Console's ownership check, served at the site root (UPG-107)."""
    return send_from_directory(app.static_folder, 'google8e55d49885709546.html', mimetype='text/html')


# =========================================================
# ROBOTS.TXT  — keep private pages out of Google's index
# =========================================================
@app.route('/robots.txt')
def robots_txt():
    content = (
        "User-agent: *\n"
        "Disallow: /admin/\n"
        "Disallow: /spoc/\n"
        "Disallow: /coordinator/\n"
        "Disallow: /judge/\n"
        "Disallow: /participant/\n"
        "Disallow: /ai/\n"
        "Disallow: /payment/\n"
        "Disallow: /forms/builder/\n"
        "Disallow: /forms/responses/\n"
        "Allow: /\n"
        "Allow: /calendar\n"
        "Allow: /event/\n"
        "Allow: /verify/\n"
        f"Sitemap: {app.config.get('BASE_URL', '')}/sitemap.xml\n"
    )
    return Response(content, mimetype='text/plain')


# =========================================================
# SITEMAP.XML  — help Google index public pages
# =========================================================
@app.route('/sitemap.xml')
def sitemap_xml():
    base = app.config.get('BASE_URL', 'https://saptha-event-portal.xyz')
    urls = [base + '/', base + '/calendar', base + '/login', base + '/register']
    try:
        from services_event_types import LISTED_STATUSES, is_listed
        for doc in db.collection('events').where(
            filter=FieldFilter('status', 'in', list(LISTED_STATUSES))
        ).stream():
            if is_listed(doc.to_dict() or {}, viewer_clubs=()):   # what anyone may see (UPG-626)
                urls.append(f"{base}/event/{doc.id}")
    except Exception:
        pass
    items = ''.join(f'<url><loc>{u}</loc></url>' for u in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>'
    return Response(xml, mimetype='application/xml')


# =========================================================
# PAYMENT FAILED PAGE  — dedicated failure UX
# =========================================================
@app.route('/payment/failed')
def payment_failed():
    reason = request.args.get('reason', 'Payment could not be completed.')
    return render_template('payment/failed.html', reason=reason)


# =========================================================
# CELERY — bind Flask app context to the Celery instance
# Scheduling and async work run in celery-worker / celery-beat
# containers, NOT in the web fleet. The web fleet is stateless.
# =========================================================
try:
    from celery_app import init_celery  # noqa: E402
    init_celery(app)
except Exception as exc:
    logger.warning("Celery init skipped (local dev): %s", exc)


# =========================================================
# ENTRY POINT  (local dev only)
# =========================================================
if __name__ == '__main__':
    debug_mode = app.config.get('FLASK_ENV', 'development') != 'production'
    app.run(debug=debug_mode, host='0.0.0.0', port=int(os.environ.get('PORT', 5001)), use_reloader=False)  # nosec B104
