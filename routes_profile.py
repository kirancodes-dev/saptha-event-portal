# =========================================================
# routes_profile.py
# =========================================================
from flask import Blueprint, flash, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from models import db
from services_accounts import usn_of, usn_taken, usn_taken_message
from utils import login_required, log_action, validate_password_strength

profile_bp = Blueprint('profile', __name__, url_prefix='/profile')


@profile_bp.route('/')
@login_required
def view_profile():
    user_doc = db.collection('users').document(session['user_id']).get()
    user     = user_doc.to_dict() or {}
    my_teams = []
    stats    = {'total': 0, 'attended': 0, 'top_rank': None}   # places only, never a score (UPG-336, UPG-736)

    if session.get('role') == 'Student':
        import services_batch
        import services_ledger
        ranks = []
        mine = {r.id: r.to_dict() or {} for r in
                db.collection('registrations').where('lead_email', '==', session['user_id']).stream()}
        # and the teams they joined, which the activity points page counted and this page didn't (UPG-861)
        mine = {**dict(services_batch.member_registrations(db, session['user_id'])), **mine}
        events = services_batch.documents(db, 'events', [d.get('event_id') for d in mine.values()])
        n = services_ledger.counts(mine.values())
        stats.update(total=n['registered'], attended=n['attended'])
        for reg_id, d in sorted(mine.items(), key=lambda r: str(r[1].get('registered_at') or ''), reverse=True):
            evt = events.get(str(d.get('event_id') or '')) or {}
            published = bool(evt.get('results_published'))
            d = dict(d, id=reg_id, event_title=evt.get('title') or d.get('event_title', ''))
            my_teams.append(d)
            if str(d.get('status') or '').strip().lower() in ('cancelled', 'refunded'):
                continue   # shown in the list, not counted as an event taken part in (QA Q-44)
            if d.get('final_rank') and published:   # no rank before the results are out (UPG-851)
                ranks.append(d['final_rank'])

        if ranks:
            stats['top_rank'] = min(ranks)

    # A pending account deletion, shown with a cancel button (UPG-22)
    deletion_due = ''
    try:
        for req in (db.collection('deletion_requests').where('email', '==', session['user_id'])
                      .where('status', '==', 'pending').limit(1).stream()):
            deletion_due = str((req.to_dict() or {}).get('scheduled_deletion_at', ''))[:10]
    except Exception:
        pass

    return render_template('profile/dashboard.html', user=user, teams=my_teams, stats=stats,
                           deletion_due=deletion_due,
                           avatar=avatar_value(user), avatar_presets=AVATAR_PRESETS)


@profile_bp.route('/update', methods=['POST'])
@login_required
def update_profile():
    try:
        name  = request.form.get('name', '').strip()
        phone = request.form.get('phone', '').strip()
        usn   = usn_of(request.form.get('usn'))

        # A name is required and a phone must be a phone number (QA Q-34, UPG-513)
        from utils_validation import validate_phone
        if not name:
            flash("Your name can't be empty.", "warning")
            return redirect('/profile/')
        if phone and not validate_phone(phone):
            flash("Enter a 10-digit mobile number, or leave the phone empty.", "warning")
            return redirect('/profile/')

        update_data = {'name': name, 'phone': phone}
        mine = db.collection('users').document(session['user_id']).get().to_dict() or {}
        if usn != usn_of(mine.get('usn')) and usn_taken(db, usn, session['user_id']):   # UPG-871
            flash("Nothing was saved. " + usn_taken_message(db), "warning")
            return redirect('/profile/')
        if usn:
            update_data['usn'] = usn

        db.collection('users').document(session['user_id']).update(update_data)
        session['name'] = name
        log_action(db, "PROFILE_UPDATED", f"{session['user_id']} updated profile")
        flash("✅ Profile updated!", "success")
    except Exception as exc:
        flash(f"Error: {exc}", "danger")

    return redirect('/profile/')


@profile_bp.route('/security', methods=['POST'])
@login_required
def change_password():
    current_pw = request.form.get('current_password', '')
    new_pw     = request.form.get('new_password', '')
    confirm_pw = request.form.get('confirm_password', '')

    import services_login_throttle as throttle   # a borrowed open session can't guess it (UPG-851)
    wait = throttle.retry_after(throttle.LOGIN, request.remote_addr, session['user_id'])
    if wait:
        flash(throttle.message(wait), "danger")
        return redirect('/profile/')
    user_doc = db.collection('users').document(session['user_id']).get()
    user     = user_doc.to_dict() or {}

    if not check_password_hash(user.get('password') or user.get('password_hash') or '', current_pw):
        throttle.record_failure(throttle.LOGIN, request.remote_addr, session['user_id'])
        flash("❌ Current password is incorrect.", "danger")
        return redirect('/profile/')

    if new_pw != confirm_pw:
        flash("❌ New passwords do not match.", "danger")
        return redirect('/profile/')

    ok, problem = validate_password_strength(new_pw)   # the rule every other page has (UPG-851)
    if not ok:
        flash(f"❌ {problem}", "danger")
        return redirect('/profile/')

    db.collection('users').document(session['user_id']).update({
        'password': generate_password_hash(new_pw)
    })
    session.pop('pw_mark', None)   # this browser stays signed in; the others don't (UPG-851)
    log_action(db, "PASSWORD_CHANGED", f"{session['user_id']} changed password")
    flash("🔒 Password changed successfully!", "success")
    return redirect('/profile/')


# ── Profile photo (UPG-71) ────────────────────────────────────────────────────
# A user's photo is `users.avatar`: '' (initials), 'preset:<key>' (one of the
# brand avatars under static/img/avatars/) or the URL of an uploaded photo. A
# Google/Microsoft sign-in's `avatar_url` is used when nothing was chosen.
AVATAR_PRESETS = ('campus', 'cap', 'book', 'code', 'trophy', 'music', 'sport', 'star')
AVATAR_MAX_BYTES = 2 * 1024 * 1024
AVATAR_SIZE = 512


def avatar_value(user: dict) -> str:
    """The avatar to show for a user record: a preset key, a URL, or ''."""
    chosen = (user or {}).get('avatar') or ''
    if chosen.startswith('preset:') and chosen[7:] in AVATAR_PRESETS:
        return chosen
    if chosen.startswith(('https://', 'http://', '/static/uploads/')):
        return chosen
    oauth = (user or {}).get('avatar_url') or ''
    return oauth if oauth.startswith('https://') else ''


def _square_webp(data: bytes) -> bytes:
    """Validate an uploaded image and return it as a square WebP without metadata."""
    import io
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        # Only these are tried: no upload picks a decoder we never use (UPG-851)
        with Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP')) as probe:
            fmt = probe.format
            probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("That file isn't an image we can read. Use a JPG, PNG or WebP photo.")
    if fmt not in ('JPEG', 'PNG', 'WEBP'):
        raise ValueError("Use a JPG, PNG or WebP photo.")
    with Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP')) as img:
        if img.width > 6000 or img.height > 6000:
            raise ValueError("That photo is too large (at most 6000 pixels on a side).")
        img = ImageOps.exif_transpose(img).convert('RGB')
        img = ImageOps.fit(img, (AVATAR_SIZE, AVATAR_SIZE), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, 'WEBP', quality=85)   # re-encoding drops EXIF (location, camera)
        return out.getvalue()


@profile_bp.route('/avatar', methods=['POST'])
@login_required
def update_avatar():
    import hashlib
    import secrets
    from utils_storage import upload_file

    email = session['user_id']
    action = request.form.get('action', '')
    try:
        if action == 'remove':
            value = ''
        elif action == 'preset':
            key = request.form.get('preset', '')
            if key not in AVATAR_PRESETS:
                flash("Choose one of the avatars shown.", "danger")
                return redirect('/profile/#photo')
            value = f'preset:{key}'
        elif action == 'upload':
            upload = request.files.get('photo')
            if not upload or not upload.filename:
                flash("Choose a photo to upload.", "danger")
                return redirect('/profile/#photo')
            data = upload.read(AVATAR_MAX_BYTES + 1)
            if len(data) > AVATAR_MAX_BYTES:
                flash("That photo is larger than 2 MB.", "danger")
                return redirect('/profile/#photo')
            webp = _square_webp(data)
            owner = hashlib.sha256(email.lower().encode()).hexdigest()[:16]
            url = upload_file(webp, f'avatars/{owner}-{secrets.token_hex(4)}.webp', 'image/webp')
            if not url:
                flash("The photo couldn't be saved. Please try again.", "danger")
                return redirect('/profile/#photo')
            # Local development returns an absolute URL on BASE_URL; keep the path only
            value = url[url.index('/static/uploads/'):] if '/static/uploads/' in url else url
        else:
            flash("Nothing to change.", "warning")
            return redirect('/profile/#photo')

        db.collection('users').document(email).update({'avatar': value})
        session['avatar'] = avatar_value({'avatar': value} if value else
                                         (db.collection('users').document(email).get().to_dict() or {}))
        log_action(db, "PROFILE_PHOTO_UPDATED", f"{email} set profile photo ({action})")
        flash("Profile photo updated." if action != 'remove' else "Profile photo removed.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    except Exception:
        flash("The photo couldn't be saved. Please try again.", "danger")
    return redirect('/profile/#photo')


@profile_bp.app_context_processor
def inject_current_avatar():
    """`current_avatar` for the app bar: read once per session, then cached in it."""
    if not session.get('user_id'):
        return {'current_avatar': ''}
    if 'avatar' not in session:
        try:
            user = db.collection('users').document(session['user_id']).get().to_dict() or {}
            session['avatar'] = avatar_value(user)
        except Exception:
            return {'current_avatar': ''}
    return {'current_avatar': session.get('avatar') or ''}
