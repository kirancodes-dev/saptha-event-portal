import datetime
import hmac
import logging
from flask import Blueprint, render_template, request, redirect, session, flash, current_app
from werkzeug.security import check_password_hash, generate_password_hash
from models import db

from utils import log_action, ROLE_REDIRECTS, validate_password_strength
import services_login_throttle as throttle
import services_staff
from services_accounts import usn_given_up, usn_of, usn_taken, usn_taken_message
from services_roles import LOGIN_MENU_ROLES
import utils_email
from utils_email import send_password_reset_email

logger = logging.getLogger(__name__)
auth_bp = Blueprint('auth', __name__)

# One answer for every failed login, and one for every reset request, so
# neither tells whether an email has an account (UPG-35)
LOGIN_FAILED_MESSAGE = 'Email or password is incorrect.'
RESET_REQUESTED_MESSAGE = "If an account exists for this email, we've sent a reset link."

# Password-reset tokens: services_accounts.make_reset_token / load_reset_token
# (one hour, bound to the current password so each link works once, UPG-33).

# NOTE: ROLE_REDIRECTS is now defined in utils.py — single source of truth.


def _redirect_by_role(role: str):
    return redirect(ROLE_REDIRECTS.get(role, '/'))


# Stored role -> the role a user logs in as. Includes the scoped names the
# old "Migrate roles" button wrote (UniversityAdmin, UnitAdmin), so accounts
# it touched can log in again (BLK-07).
_LOGIN_ROLE = {
    'Super Admin': 'SuperAdmin', 'Admin': 'SuperAdmin', 'UniversityAdmin': 'SuperAdmin',
    'Coordinator': 'EventCoordinator',
    'SPOC': 'ClubSPOC', 'UnitAdmin': 'ClubSPOC',
    'Participant': 'Student',
}


def _other_role_message(db_role: str) -> str:
    """The password was right and the role was not: name the one to pick, in the words of the sign-in page (UPG-852)."""
    name = {'SuperAdmin': 'Admin', 'ClubSPOC': 'SPOC', 'EventCoordinator': 'Event coordinator', 'Judge': 'Judge',
            'Student': 'Student', 'Volunteer': 'Volunteer'}.get(db_role)
    return (f'This account signs in as "{name}". Choose {name} under Role and try again.' if name
            else 'Wrong role selected for this account. Choose your role and try again.')


def _login_role(stored_role) -> str:
    role = getattr(stored_role, 'value', stored_role)
    role = str(role or '').strip()
    return _LOGIN_ROLE.get(role, role)


def _safe_next():
    from services_accounts import is_safe_next
    target = (request.form.get('next') or request.args.get('next') or '').strip()
    return target if is_safe_next(target) else ''


def _to_login(email: str = ''):
    """The sign-in page, still holding the email they typed (never the
    password) and the page they were on their way to (UPG-827)."""
    from urllib.parse import quote
    if email:
        session['login_email'] = email[:254]
    target = _safe_next()
    return redirect('/login?next=' + quote(target, safe='/') if target else '/login')


def _throttled(template, wait):
    """429 with the page and a "try again in N seconds" message (BLK-13)."""
    flash(throttle.message(wait), 'danger')
    return render_template(template), 429, {'Retry-After': str(wait)}


# =========================================================
# 1. LOGIN
# =========================================================
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    # If already logged in, go home (or back to the page that sent them here)
    if 'user_id' in session:
        return redirect(_safe_next()) if _safe_next() else _redirect_by_role(session.get('role', ''))

    if request.method == 'POST':
        role        = request.form.get('role', '').strip()
        email       = request.form.get('email', '').lower().strip()
        password    = request.form.get('password', '')
        secret_key  = request.form.get('secret_key', '').strip()
        remember_me = request.form.get('remember_me') == 'on'  # checkbox

        # Normalise legacy DB value
        if role == 'Super Admin':
            role = 'SuperAdmin'

        # Too many recent failures from this IP or on this account (BLK-13).
        # Checked before anything about the account, so the answer doesn't
        # reveal whether it exists.
        wait = throttle.retry_after(throttle.LOGIN, request.remote_addr, email)
        if wait:
            log_action("LOGIN_THROTTLED", f"Login refused for {email} for {wait}s")
            return _throttled('login.html', wait)

        # Master key check for SuperAdmin
        MASTER_KEY = current_app.config.get('MASTER_SECRET_KEY', '')
        if role == 'SuperAdmin' and MASTER_KEY and not hmac.compare_digest(secret_key, MASTER_KEY):
            throttle.record_failure(throttle.LOGIN, request.remote_addr, email)
            flash('🔒 Invalid Master Security Key. Access denied.', 'danger')
            log_action("LOGIN_FAILED", f"Bad master key attempt for {email}")
            return _to_login(email)

        if not email or not password:
            flash('Please enter both email and password.', 'warning')
            return _to_login(email)

        try:
            user_doc = db.collection('users').document(email).get()
            user = None
            if user_doc.exists:
                user = user_doc.to_dict()

            if not user:
                # Auto-create SuperAdmin on very first boot
                SUPER_EMAIL = current_app.config.get('SUPER_ADMIN_EMAIL', '')
                SUPER_PASS  = current_app.config.get('SUPER_ADMIN_DEFAULT_PASS', '')
                if (role == 'SuperAdmin' and SUPER_EMAIL and SUPER_PASS
                        and email == SUPER_EMAIL
                        and hmac.compare_digest(password, SUPER_PASS)):
                    db.collection('users').document(email).set({
                        'name': 'System Super Admin',
                        'role': 'SuperAdmin',
                        'category': 'All',
                        'password': generate_password_hash(password, method='pbkdf2:sha256'),
                        'needs_password_reset': False
                    })
                    _set_session(email, 'System Super Admin', 'SuperAdmin', 'All', remember_me=remember_me)
                    throttle.clear_account(throttle.LOGIN, email)
                    flash("👑 Super Admin account initialised!", "success")
                    log_action("SUPER_ADMIN_INIT", f"First-boot SuperAdmin created: {email}")
                    return redirect('/admin/dashboard')

                throttle.record_failure(throttle.LOGIN, request.remote_addr, email)
                flash(LOGIN_FAILED_MESSAGE, 'danger')  # same as a wrong password (UPG-35)
                return _to_login(email)

            db_role = _login_role(user.get('role', 'Participant'))
            # An older role isn't on the menu (UPG-618): whichever role such an
            # account picks, it gets its own, and only with the right password
            if db_role and db_role not in LOGIN_MENU_ROLES:
                role = db_role
            # Password verification — hashed only.
            stored_pw = user.get('password') or user.get('password_hash') or ''
            if isinstance(stored_pw, (int, float)):
                stored_pw = str(int(stored_pw))

            if stored_pw.startswith(('scrypt:', 'pbkdf2:', 'argon2:')):
                valid = check_password_hash(stored_pw, password)
            else:
                valid = False
                logger.warning(
                    "Login blocked — legacy unhashed password on %s. "
                    "Admin must trigger password reset.", email)
                log_action("LOGIN_BLOCKED_LEGACY_HASH",
                           f"Unhashed password on account {email}")

            # Someone on an event's staff may pick that role too (UPG-630,
            # UPG-632): they sign in as who they are, and land on its page
            home = role
            if valid and role != db_role and role in services_staff.of_account(
                    services_staff.looked_up(db, email, user)):
                role = db_role

            if not valid or db_role != role:
                throttle.record_failure(throttle.LOGIN, request.remote_addr, email)
                # Unknown email, wrong password and an old unhashed password all
                # get the same answer (UPG-35). Only someone who already has the
                # right password learns that the role was wrong.
                flash(LOGIN_FAILED_MESSAGE if not valid else _other_role_message(db_role), 'danger')
                log_action("LOGIN_FAILED", f"Bad credentials for {email} (role={role})")
                return _to_login(email)

            # A Super Admin can deactivate an account (UPG-75)
            if user.get('is_active') is False:
                flash('This account has been deactivated. Contact the portal administrator.', 'danger')
                log_action("LOGIN_BLOCKED_INACTIVE", f"Deactivated account {email} tried to log in")
                return redirect('/login')

            # With two-factor on, the code from the app comes first (UPG-851)
            if needs_2fa(user):
                return ask_for_2fa(email, home, remember_me, _safe_next())
            return finish_login(email, user, role, home, remember_me, _safe_next())

        except Exception as exc:
            flash("Something went wrong on our side, so you're not signed in. Please try again.", "danger")
            current_app.logger.error("Login exception: %s", exc)
            return _to_login(email)

    return render_template('login.html', email=session.pop('login_email', ''))


# =========================================================
# 2. FORCE PASSWORD RESET (on first login)
# =========================================================
@auth_bp.route('/reset_password', methods=['GET', 'POST'])
def reset_password():
    if 'user_id' not in session or not session.get('force_reset'):
        return redirect('/login')

    if request.method == 'POST':
        new_pw      = request.form.get('new_password', '')
        confirm_pw  = request.form.get('confirm_password', '')

        ok, pw_err = validate_password_strength(new_pw)
        if new_pw != confirm_pw:
            flash("Passwords do not match.", "danger")
            return redirect('/reset_password')
        if not ok:
            flash(pw_err, "danger")
            return redirect('/reset_password')

        try:
            email = session['user_id']
            user_ref = db.collection('users').document(email)
            if user_ref.get().exists:
                user_ref.update({
                    'password': generate_password_hash(new_pw, method='pbkdf2:sha256'),
                    'needs_password_reset': False
                })
            session.pop('force_reset', None)
            session.pop('pw_mark', None)   # this browser stays signed in; the others don't (UPG-851)
            flash("✅ Password updated. Welcome to your dashboard!", "success")
            log_action("PASSWORD_RESET", f"{email} changed forced password")
            return _redirect_by_role(session.get('role', ''))

        except Exception as exc:
            flash(f"Error updating password: {exc}", "danger")

    return render_template('reset_password.html')


# =========================================================
# 2b. SET PASSWORD — one-time link for accounts created by a registration
# =========================================================
@auth_bp.route('/set_password/<token>', methods=['GET', 'POST'])
def set_password(token):
    from services_accounts import load_set_password_token

    email, user, error = load_set_password_token(token, db)
    if error:
        messages = {
            'expired': ("This password-setup link has expired: it works for 48 hours. Use \"Forgot password\" "
                        "to get a new one, or contact the hackathon organizer for assistance."),
            'used':    "This link has already been used. Log in with your email and password, or use \"Forgot password\".",
        }
        flash(messages.get(error, "Invalid link."), "danger")
        return redirect('/forgot_password' if error == 'expired' else '/login')

    if request.method == 'POST':
        new_pw     = request.form.get('new_password', '')
        confirm_pw = request.form.get('confirm_password', '')
        ok, pw_err = validate_password_strength(new_pw)
        if new_pw != confirm_pw:
            flash("Passwords do not match.", "danger")
            return redirect(request.path)
        if not ok:
            flash(pw_err, "danger")
            return redirect(request.path)

        db.collection('users').document(email).update({
            'password':             generate_password_hash(new_pw, method='pbkdf2:sha256'),
            'needs_password_reset': False,
            'email_verified':       True,
            'email_check_pending':  False,
            **usn_given_up(db, email),
        })
        role = _login_role(user.get('role', 'Student')) or 'Student'
        category = user.get('category', 'General')
        if hasattr(category, 'value'):
            category = category.value
        _set_session(email, user.get('name', 'User'), role, str(category), remember_me=False)
        log_action("PASSWORD_SET_LINK", f"{email} set a password via the registration link")
        flash(f"✅ Password set. Welcome to SapthaEvent! Next time, log in with {email} and your new password.",
              "success")
        return _redirect_by_role(role)

    return render_template('reset_password_token.html', email=email, name=user.get('name', 'User'))


# =========================================================
# 3. STUDENT SELF-REGISTRATION
# =========================================================
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return _redirect_by_role(session.get('role', ''))

    if request.method == 'POST':
        name     = request.form.get('name', '').strip()
        usn      = usn_of(request.form.get('usn'))
        email    = request.form.get('email', '').lower().strip()
        phone    = request.form.get('phone', '').strip()
        password = request.form.get('password', '')

        def again(message, field='', category='warning'):
            """The form again with everything but the password in it, and
            the message beside the field to correct (UPG-827)."""
            from urllib.parse import quote
            flash(message, category)
            session['signup_form'] = {
                'name': name[:150], 'usn': usn[:50], 'email': email[:254], 'phone': phone[:20],
                'privacy_consent': request.form.get('privacy_consent') == 'yes', 'wrong': field, 'message': message}
            target = _safe_next()
            return redirect('/register?next=' + quote(target, safe='/') if target else '/register')

        if not name or not email or not password:
            return again('Name, email, and password are required.',
                         'name' if not name else 'email' if not email else 'password')

        ok, pw_err = validate_password_strength(password)
        if not ok:
            return again(pw_err, 'password')

        try:
            existing_doc = db.collection('users').document(email).get()
            if existing_doc.exists:
                flash('An account with this email already exists. Please log in.', 'warning')
                return _to_login(email)
            if usn_taken(db, usn, email):   # says whom to ask, not whose it is (UPG-871)
                return again(usn_taken_message(db) + " You can sign up now: leave the USN empty and add it later "
                             "on your profile.", 'usn')

            from services_privacy import consent_given, consent_record, record_consent
            if not consent_given(request.form):
                return again("Please tick the box to agree to the privacy notice; we can't create your account "
                             "without it.", 'privacy_consent')

            db.collection('users').document(email).set({
                'name':                name,
                'usn':                 usn,
                'phone':               phone,
                'role':                'Student',
                'category':            'General',
                'password':            generate_password_hash(password, method='pbkdf2:sha256'),
                'created_at':          datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'needs_password_reset': False,
                'privacy_consent':     consent_record(),   # UPG-22
                # Until the emailed link is opened, nothing tied to this
                # address opens for the account (UPG-522, QA Q-47)
                'email_check_pending': True,
                'email_verified':      False,
            })
            record_consent(db, email)
            _set_session(email, name, 'Student', 'General')
            log_action("USER_REGISTERED", f"New student self-registered: {email}")
            import services_email_check
            # Confirming the email leads back to the page they signed up for (UPG-828)
            session['after_email_check'] = _safe_next()
            status = services_email_check.send(db, email, name, session['after_email_check'])
            log_action("EMAIL_CHECK_SENT" if status == 'sent' else "EMAIL_CHECK_NOT_SENT",
                       f"Email check for {email}: {status}")
            if status == 'sent':
                flash(f"🎉 Welcome, {name}! We've emailed a link to {email}: open it to confirm "
                      "your email, then you can register for events.", "success")
            else:   # never "we've emailed" when nothing went (UPG-828)
                flash(f"Welcome, {name}! Your account is ready, but the email with your link couldn't be sent.",
                      "warning")
            # Reloaded once the link is open, this page goes on to the page they signed up for
            return redirect('/verify_email' if session['after_email_check'] else '/participant/dashboard')

        except Exception as exc:
            current_app.logger.error("Registration exception: %s", exc)
            return again("Something went wrong on our side, so your account wasn't made. Please try again.",
                         category='danger')

    return render_template('register.html', typed=session.pop('signup_form', None) or {})


# =========================================================
# 3b. EMAIL CHECK for self sign-ups (UPG-522, QA Q-47)
# =========================================================
@auth_bp.route('/verify_email')
def verify_email_page():
    """Where a sign-up waits for its email check; the gate shows the same page."""
    import services_email_check
    email = session.get('user_id')
    if not email:
        return redirect('/login')
    doc = db.collection('users').document(email).get()
    user = (doc.to_dict() or {}) if doc.exists else {}
    if not services_email_check.pending(user):
        return redirect(session.pop('after_email_check', '') or ROLE_REDIRECTS.get(session.get('role', ''), '/'))
    return render_template('auth/check_email.html', email=email, not_sent=services_email_check.not_sent(user))


@auth_bp.route('/verify_email/resend', methods=['POST'])
def verify_email_resend():
    import services_email_check
    email = session.get('user_id')
    if not email:
        return redirect('/login')
    doc = db.collection('users').document(email).get()
    user = doc.to_dict() if doc.exists else {}
    if not services_email_check.pending(user):
        return _redirect_by_role(session.get('role', ''))
    status = services_email_check.send(db, email, user.get('name', ''), session.get('after_email_check', ''))
    log_action("EMAIL_CHECK_SENT" if status == 'sent' else "EMAIL_CHECK_NOT_SENT", f"Email check for {email}: {status}")
    if status == 'sent':
        flash(f"Sent a new link to {email}. Only the newest link works.", 'success')
    elif status == 'wait':
        flash("A link went out less than a minute ago. Check your inbox and spam folder, then try again.", 'info')
    elif status == 'limit':
        flash("We can't send more sign-up links today. Your account is safe: send yourself a new link tomorrow.", 'warning')
    else:
        flash("The email couldn't be sent just now. Please try again in a few minutes.", 'warning')
    return redirect('/verify_email')


@auth_bp.route('/verify_email/<token>')
def verify_email_link(token):
    import services_email_check
    email, problem = services_email_check.read_token(token, db)
    if not email:
        flash({'expired': "That link has expired. Sign in and send yourself a new one.",
               'replaced': "A newer link was sent after this one. Use the newest email."}.get(
                   problem, "That link isn't valid. Sign in and send yourself a new one."), 'warning')
        return redirect('/verify_email' if session.get('user_id') else '/login')
    kept = services_email_check.confirm(db, email)
    log_action("EMAIL_CHECKED", f"{email} confirmed their email")
    flash("✅ Email confirmed. You can register for events now.", 'success')
    if not kept:
        flash("Your USN was taken off your profile. " + usn_taken_message(db), 'warning')
    from services_accounts import is_safe_next
    onward = services_email_check.page_after(token)
    if session.get('user_id') == email:
        session.pop('after_email_check', None)
        return redirect(onward) if is_safe_next(onward) else _redirect_by_role(session.get('role', ''))
    # Opened on another device or in the mail app's own browser: sign in there, then onward
    from urllib.parse import quote
    session['login_email'] = email
    return redirect('/login?next=' + quote(onward, safe='/') if is_safe_next(onward) else '/login')


# =========================================================
# 4. FORGOT PASSWORD — request reset link via email
# =========================================================
@auth_bp.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if 'user_id' in session:
        return _redirect_by_role(session.get('role', ''))

    if request.method == 'POST':
        email = request.form.get('email', '').lower().strip()

        if not email:
            flash("Please enter your email address.", "warning")
            return redirect('/forgot_password')

        # Every request counts, for known and unknown emails alike (BLK-13)
        wait = throttle.retry_after(throttle.RESET, request.remote_addr, email)
        if wait:
            log_action("RESET_REQ_THROTTLED", f"Reset request refused for {email} for {wait}s")
            return _throttled('forgot_password.html', wait)
        throttle.record_failure(throttle.RESET, request.remote_addr, email)

        # Generic response in all cases — never reveal whether the email exists
        generic_msg, tone = RESET_REQUESTED_MESSAGE, "info"  # the same for every email (UPG-35)
        from services_accounts import ORGANIZER_MESSAGE, email_login_link, note_reset_request, reset_refusal

        import services_email_trouble as trouble
        # No email service at all: every answer below says so and whom to ask, in
        # the same words (UPG-862). In development the link is still in the log.
        nobody = trouble.none_set_up()
        if nobody:
            generic_msg, tone = trouble.message(db), "danger"

        try:
            # Today's email limit reached (UPG-152): checked before the account,
            # so every email gets the same answer
            import services_email_quota as quota
            if not quota.available():
                log_action("RESET_REQ_EMAIL_LIMIT", f"Reset request for {email} refused: today's email limit is reached")
                flash(ORGANIZER_MESSAGE, "danger")
                return redirect('/forgot_password')
            # Every email service refuses its password or key (UPG-794): checked
            # before the account too, and nobody is promised an email
            if trouble.stopped(db):
                log_action("RESET_REQ_NO_EMAIL", f"Reset request for {email} refused: emails are not going out")
                flash(trouble.message(db), "danger")
                return redirect('/forgot_password')

            user_doc = db.collection('users').document(email).get()
            if not user_doc.exists:
                flash(generic_msg, tone)
                log_action("RESET_REQ_NOACCT", f"Reset requested for unknown {email}")
                return redirect('/forgot_password')

            user = user_doc.to_dict()
            role = _login_role(user.get('role', 'Participant'))

            # SuperAdmin cannot reset via email — use master key recovery path
            if role == 'SuperAdmin':
                flash(generic_msg, tone)
                log_action("RESET_REQ_BLOCKED_SUPER",
                           f"SuperAdmin {email} attempted email-based reset")
                return redirect('/forgot_password')

            # An account made by a registration: one reset email in its first
            # 48 hours, then the organizer helps (UPG-152)
            refusal = reset_refusal(user)
            if refusal:
                note_reset_request(db, email, user, f'refused_{refusal}')
                log_action("RESET_REQ_REFUSED", f"Reset request for {email} refused: " + (
                    "the reset was already used" if refusal == 'used' else "more than 48 hours since registering"))
                flash(generic_msg if nobody else ORGANIZER_MESSAGE, "danger")
                return redirect('/forgot_password')

            # One-time and 15 minutes: bound to the current password (UPG-33),
            # on BASE_URL, never the request's host (BLK-16)
            status = email_login_link(db, email, user.get('name', 'User'), 'reset', send=send_password_reset_email)
            note_reset_request(db, email, user, status)
            if status == 'sent':
                log_action("RESET_LINK_SENT",
                           f"Reset link emailed to {email} (role={role})")
            else:
                log_action("RESET_LINK_FAIL",
                           f"Reset email to {email} not sent: {status}")
            if status == 'limit' and not nobody:
                flash(ORGANIZER_MESSAGE, "danger")
            else:
                flash(generic_msg, tone)
            return redirect('/forgot_password')

        except Exception as exc:
            current_app.logger.error("Forgot-password error: %s", exc)
            flash("Something went wrong. Please try again.", "danger")
            return redirect('/forgot_password')

    return render_template('forgot_password.html')


# =========================================================
# 5. RESET WITH TOKEN — link from email
# =========================================================
@auth_bp.route('/reset_token/<token>', methods=['GET', 'POST'])
def reset_token(token):
    from services_accounts import load_reset_token
    email, _, error = load_reset_token(token, db)
    if error:
        flash({'expired': "This reset link has expired: reset links work for 15 minutes. Please request a new one.",
               'used':    "This reset link has already been used. Request a new one if you need it.",
               }.get(error, "Invalid reset link."), "danger")
        return redirect('/forgot_password')

    try:
        user_doc = db.collection('users').document(email).get()
        if not user_doc.exists:
            flash("Account no longer exists.", "danger")
            return redirect('/login')
        user = user_doc.to_dict()

        role = _login_role(user.get('role', 'Participant'))
        if role == 'SuperAdmin':
            flash("SuperAdmin cannot be reset via email.", "danger")
            return redirect('/login')

        if request.method == 'POST':
            new_pw     = request.form.get('new_password', '')
            confirm_pw = request.form.get('confirm_password', '')

            ok, pw_err = validate_password_strength(new_pw)
            if new_pw != confirm_pw:
                flash("Passwords do not match.", "danger")
                return redirect(request.path)
            if not ok:
                flash(pw_err, "danger")
                return redirect(request.path)

            try:
                db.collection('users').document(email).update({
                    'password': generate_password_hash(new_pw, method='pbkdf2:sha256'),
                    'needs_password_reset': False,
                    'email_check_pending': False,   # the emailed link proves the address (UPG-522)
                    **usn_given_up(db, email),
                })
                log_action("PASSWORD_RESET_EMAIL",
                           f"{email} reset password via email token")
                flash("✅ Password updated. Log in with your email and your new password.", "success")
                return redirect('/login')
            except Exception as exc:
                current_app.logger.error("Reset-token update error: %s", exc)
                flash("Could not update password. Try again.", "danger")
                return redirect(request.path)

        user_name = user.get('name', 'User')
        return render_template('reset_password_token.html',
                               email=email, name=user_name)

    except Exception as exc:
        current_app.logger.error("Reset-token flow error: %s", exc)
        flash("Something went wrong. Please try again.", "danger")
        return redirect('/forgot_password')
# =========================================================
def _started_here() -> bool:
    """True when the request didn't come from another site (UPG-521, QA Q-40).

    Browsers send Sec-Fetch-Site; older ones and scripts send only a Referer,
    or nothing. A link or image on another site can't pass this check."""
    from urllib.parse import urlparse
    site = (request.headers.get('Sec-Fetch-Site') or '').lower()
    if site and site not in ('same-origin', 'none'):
        return False
    ref = request.headers.get('Referer')
    if ref:
        from utils_email import _configured_base_url
        from utils_links import is_trusted_host
        production = str(current_app.config.get('FLASK_ENV') or '').lower() == 'production'
        if not is_trusted_host(urlparse(ref).netloc, _configured_base_url(), production):
            return False
    return True


@auth_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    # A logout link on another site, or an <img src=/logout>, asks first (UPG-521).
    # POST is CSRF-checked, so the button on the confirm page always works.
    if request.method == 'GET' and session.get('user_id') and not _started_here():
        return render_template('auth/logout_confirm.html')
    user = session.get('user_id', 'unknown')
    log_action("LOGOUT", f"{user} logged out")
    session.clear()
    flash("You have been logged out.", "info")
    return redirect('/')


# =========================================================
# 7. EMAIL DIAGNOSTIC — SuperAdmin only
#    Usage: /diag/email?to=you@example.com
# =========================================================
@auth_bp.route('/diag/email', methods=['GET', 'POST'])
def diag_email():
    import os as _os

    if session.get('role') not in ('SuperAdmin', 'Super Admin'):
        return {"error": "forbidden"}, 403

    to = (request.args.get('to') or session.get('user_id') or '').strip()
    if not to:
        return {"error": "pass ?to=email@address"}, 400

    if _os.environ.get('BREVO_API_KEY'):
        provider = "Brevo"
    elif _os.environ.get('RESEND_API_KEY'):
        provider = "Resend"
    else:
        provider = "Gmail SMTP"

    from_addr = _os.environ.get(
        'MAIL_FROM',
        f"SapthaEvent <{_os.environ.get('MAIL_USER', '(unset)')}>"
    )

    import services_email_quota as _quota
    utils_email.LAST_EMAIL_ERROR = ""
    # ?via=backup tries the backup Brevo account alone (UPG-224)
    via_backup = request.args.get('via') == 'backup'
    if via_backup:
        provider = "Brevo backup"
        from_addr = _os.environ.get('MAIL_FROM_BACKUP', '').strip() or from_addr
    send = utils_email.send_via_backup if via_backup else utils_email._send
    # A link on another site can't make this send mail (UPG-521, QA Q-40):
    # it shows the settings and sends nothing.
    sends = request.method == 'POST' or _started_here()
    ok = send(
        to, "SapthaEvent — Email Diagnostic",
        "<p>If you can read this, email delivery is working. ✅</p>"
    ) if sends else False
    if ok and via_backup:       # one service that works is enough (UPG-794)
        import services_email_trouble
        services_email_trouble.after(True)
    if not sends:
        utils_email.LAST_EMAIL_ERROR = "Not sent: open this from SapthaEvent's own pages to send a test email."
    if via_backup and not ok and not utils_email.LAST_EMAIL_ERROR:
        utils_email.LAST_EMAIL_ERROR = ("BREVO_BACKUP_API_KEY isn't set" if not _quota.backup_configured()
                                        else "the backup account's daily limit is reached")

    hints = {
        "Brevo":     "Brevo: free 300/day, sends to anyone. If failing check BREVO_API_KEY and MAIL_FROM.",
        "Resend":    "Resend free plan only sends to the Resend account owner's email until domain is verified.",
        "Gmail SMTP":"Gmail SMTP is blocked by Railway's outbound SMTP firewall. Use Brevo instead.",
        "Brevo backup": "The second Brevo account: check BREVO_BACKUP_API_KEY, and that MAIL_FROM "
                        "(or MAIL_FROM_BACKUP) is a verified sender in that account.",
    }
    result = {
        "provider":        provider,
        "from":            from_addr,
        "to":              to,
        "sent":            ok,
        "error":           utils_email.LAST_EMAIL_ERROR or None,
        "brevo_key_set":   bool(_os.environ.get('BREVO_API_KEY')),
        "resend_key_set":  bool(_os.environ.get('RESEND_API_KEY')),
        "mail_user_set":   bool(_os.environ.get('MAIL_USER')),
        "mail_pass_set":   bool(_os.environ.get('MAIL_PASS')),
        "hint":            hints.get(provider, ""),
        "emails_sent_today": _quota.sent_today(),   # UPG-152
        "daily_email_limit": _quota.limit() or None,
        "backup_key_set":    _quota.backup_configured(),                 # UPG-224
        "backup_emails_sent_today": _quota.sent_today(_quota.BACKUP),
        "backup_daily_limit": _quota.limit(_quota.BACKUP) or None,
        "emails_sent_this_month": _quota.sent_this_month(),            # UPG-255
        "monthly_email_limit": _quota.monthly_limit() or None,
        "smtp_fallback_set": _quota.smtp_fallback_configured(),
        "smtp_emails_sent_today": _quota.sent_today(_quota.SMTP),
    }
    # The menu opens this in a browser, which showed the bare JSON (UPG-842); scripts still get JSON
    if request.accept_mimetypes.best_match(['application/json', 'text/html']) == 'text/html':
        return render_template('admin/email_test.html', r=result, tried=sends)
    return result


# =========================================================
# INTERNAL HELPER
# =========================================================
def _set_session(email: str, name: str, role: str, category: str,
                 remember_me: bool = True):
    """
    Stores user identity into the Flask session.

    remember_me=True  → persistent cookie (PERMANENT_SESSION_LIFETIME, 30 days)
    remember_me=False → browser-session cookie, cleared when the browser closes

    The lifetime is app-wide config, so it must not be changed per login.
    """
    session.permanent = bool(remember_me)

    for key in ('pw_mark', 'org_id', '2fa_verified') + PENDING_2FA:   # of whoever used this browser before
        session.pop(key, None)
    session['user_id']      = email
    session['name']         = name
    session['role']         = role
    session['category']     = category
    session['remember_me']  = remember_me
    new_session_id()


def new_session_id():
    """Called at every sign-in (UPG-851): on a shared computer, an id noted
    down before it must not open the account after it."""
    regenerate = getattr(current_app.session_interface, 'regenerate', None)
    if regenerate:
        regenerate(session._get_current_object())


# ── Two-factor: the password was right, the code is still to come (UPG-851) ──
PENDING_2FA = ('pending_2fa_email', 'pending_2fa_at', 'pending_2fa_home', 'pending_2fa_remember', 'pending_2fa_next')
PENDING_2FA_SECONDS = 600


def needs_2fa(user) -> bool:
    return bool(user.get('totp_enabled') and user.get('totp_secret'))


def ask_for_2fa(email, home='', remember_me=False, target=''):
    """Nobody is signed in yet: /auth/2fa/verify ends the sign-in."""
    import time
    session.clear()
    session.update(pending_2fa_email=email, pending_2fa_at=int(time.time()), pending_2fa_home=home,
                   pending_2fa_remember=bool(remember_me), pending_2fa_next=target)
    log_action("LOGIN_2FA_ASKED", f"{email} gave the right password; the two-factor code is asked for")
    return redirect('/auth/2fa/verify')


def finish_login(email, user, role, home, remember_me, target):
    """The session begins, once everything asked for was right."""
    name, category = user.get('name', 'User'), user.get('category', 'General')
    _set_session(email, name, role, str(getattr(category, 'value', category)), remember_me=remember_me)
    throttle.clear_account(throttle.LOGIN, email)

    # Force password reset for auto-generated accounts
    if user.get('needs_password_reset', False):
        session['force_reset'] = True
        flash("Welcome! You must set a new password before continuing.", "warning")
        return redirect('/reset_password')

    flash(f"Welcome back, {name}! 👋", "success")
    log_action("LOGIN_SUCCESS", f"{email} logged in as {role}")
    return redirect(target) if target else _redirect_by_role(home)
