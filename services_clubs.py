"""services_clubs.py — clubs: members, office-bearers and club pages (UPG-182).

A club is an org unit of type "club" (routes_admin.py). On top of it:

* join requests (`club_join_requests`) become memberships (`club_members`)
  only when the club's coordinator approves;
* office-bearers per academic year (`club_office_bearers`);
* members-only events: an event of the club with visibility "Members", which
  `services_event_types.is_listed` hides from non-members and the
  registration form refuses (`may_join_event`);
* a yearly activity report: the club's events, registrations and attendance.

The club's coordinator is an admin, the club SPOC (an account whose
org_unit_id is the club) or anyone given a role on the club in role
assignments.
"""
import datetime
import uuid

UNITS = 'org_units'
REQUESTS = 'club_join_requests'
MEMBERS = 'club_members'
BEARERS = 'club_office_bearers'

MEMBERS_ONLY = ('members', 'members_only', 'club_members')
ADMIN_ROLES = ('SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin')
LEAD_ROLES = ('ClubSPOC', 'SPOC', 'UnitAdmin', 'EventOrganizer', 'EventCoordinator', 'Coordinator')
CANCELLED = ('cancelled', 'canceled', 'withdrawn', 'rejected', 'refunded')


class ClubError(ValueError):
    pass


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _email(value):
    return str(value or '').strip().lower()


def _member_id(club_id, email):
    return f"{club_id}__{_email(email)}"


def is_members_only(event: dict) -> bool:
    return str((event or {}).get('visibility') or '').strip().lower() in MEMBERS_ONLY


# ── Clubs ───────────────────────────────────────────────────────────────────

def get_club(db, club_id):
    if not club_id:
        return None
    doc = db.collection(UNITS).document(str(club_id)).get()
    if not doc.exists:
        return None
    unit = dict(doc.to_dict() or {}, id=doc.id)
    return unit if str(unit.get('type') or '').lower() == 'club' else None


def all_clubs(db):
    out = []
    for d in db.collection(UNITS).stream():
        unit = dict(d.to_dict() or {}, id=d.id)
        if str(unit.get('type') or '').lower() == 'club' and unit.get('is_active', True) is not False:
            out.append(unit)
    return sorted(out, key=lambda u: str(u.get('name') or '').lower())


def is_lead(db, club_id, user) -> bool:
    """Whether `user` (a session or user dict) runs the club."""
    user = user or {}
    role = str(user.get('role') or '')
    if role in ADMIN_ROLES:
        return True
    email = _email(user.get('user_id') or user.get('email'))
    if not email:
        return False
    if role in LEAD_ROLES and str(user.get('org_unit_id') or '') == str(club_id):
        return True
    try:
        doc = db.collection('users').document(email).get()
        account = (doc.to_dict() or {}) if doc.exists else {}
    except Exception:
        account = {}
    if str(account.get('role') or '') in LEAD_ROLES and str(account.get('org_unit_id') or '') == str(club_id):
        return True
    for d in db.collection('role_assignments').where('user_id', '==', email).stream():
        ra = d.to_dict() or {}
        if (str(ra.get('scope_type') or '').lower() == 'unit' and str(ra.get('scope_id') or '') == str(club_id)
                and ra.get('role') in LEAD_ROLES + ADMIN_ROLES):
            return True
    return False


# ── Membership ──────────────────────────────────────────────────────────────

def is_member(db, club_id, email) -> bool:
    if not club_id or not email:
        return False
    doc = db.collection(MEMBERS).document(_member_id(club_id, email)).get()
    return bool(doc.exists and (doc.to_dict() or {}).get('active', True) is not False)


def clubs_of(db, email):
    """The ids of the clubs `email` is a member of."""
    email = _email(email)
    if not email:
        return set()
    return {str((d.to_dict() or {}).get('club_id')) for d in db.collection(MEMBERS).where('email', '==', email).stream()
            if (d.to_dict() or {}).get('active', True) is not False}


def members(db, club_id):
    rows = [dict(d.to_dict() or {}, id=d.id) for d in db.collection(MEMBERS).where('club_id', '==', str(club_id)).stream()]
    return sorted([r for r in rows if r.get('active', True) is not False], key=lambda r: str(r.get('name') or r.get('email')))


def request_join(db, club_id, email, name='', note=''):
    email = _email(email)
    if not get_club(db, club_id):
        raise ClubError('That club does not exist.')
    if is_member(db, club_id, email):
        raise ClubError('You are already a member of this club.')
    for d in db.collection(REQUESTS).where('club_id', '==', str(club_id)).stream():
        r = d.to_dict() or {}
        if r.get('email') == email and r.get('status') == 'pending':
            raise ClubError('Your request is already with the club coordinator.')
    rid = uuid.uuid4().hex
    db.collection(REQUESTS).document(rid).set({
        'id': rid, 'club_id': str(club_id), 'email': email, 'name': str(name or '')[:120],
        'note': str(note or '')[:300], 'status': 'pending', 'created_at': _now(),
    })
    return rid


def pending_requests(db, club_id):
    rows = [dict(d.to_dict() or {}, id=d.id) for d in db.collection(REQUESTS).where('club_id', '==', str(club_id)).stream()]
    return sorted([r for r in rows if r.get('status') == 'pending'], key=lambda r: str(r.get('created_at')))


def my_request(db, club_id, email):
    email = _email(email)
    for d in db.collection(REQUESTS).where('club_id', '==', str(club_id)).stream():
        r = d.to_dict() or {}
        if r.get('email') == email and r.get('status') == 'pending':
            return r
    return None


def decide(db, club_id, request_id, approve, by=''):
    """The club coordinator approves or declines a join request."""
    doc = db.collection(REQUESTS).document(str(request_id)).get()
    req = (doc.to_dict() or {}) if doc.exists else {}
    if not req or req.get('club_id') != str(club_id):
        raise ClubError('That request is not for this club.')
    if req.get('status') != 'pending':
        raise ClubError('That request was already decided.')
    status = 'approved' if approve else 'declined'
    db.collection(REQUESTS).document(str(request_id)).update({'status': status, 'decided_by': by, 'decided_at': _now()})
    if approve:
        db.collection(MEMBERS).document(_member_id(club_id, req['email'])).set({
            'club_id': str(club_id), 'email': req['email'], 'name': req.get('name', ''),
            'active': True, 'joined_at': _now(), 'approved_by': by,
        })
    return status


def remove_member(db, club_id, email):
    db.collection(MEMBERS).document(_member_id(club_id, email)).delete()


# ── Office-bearers ──────────────────────────────────────────────────────────

def academic_year(day=None):
    import services_naac
    return services_naac.academic_year(day or datetime.date.today())


def set_bearer(db, club_id, email, title, year=None):
    email, title = _email(email), str(title or '').strip()[:60]
    if not email or not title:
        raise ClubError('Give the member and the post.')
    if not is_member(db, club_id, email):
        raise ClubError('Office-bearers must be members of the club.')
    year = year or academic_year()
    bid = f"{club_id}__{year}__{email}"
    db.collection(BEARERS).document(bid).set({'club_id': str(club_id), 'email': email, 'title': title, 'year': year})
    return bid


def bearers(db, club_id, year=None):
    year = year or academic_year()
    rows = [d.to_dict() or {} for d in db.collection(BEARERS).where('club_id', '==', str(club_id)).stream()]
    return [r for r in rows if r.get('year') == year]


# ── Events ──────────────────────────────────────────────────────────────────

def events_of(db, club_id):
    rows = [dict(d.to_dict() or {}, id=d.id)
            for d in db.collection('events').where('org_unit_id', '==', str(club_id)).stream()]
    return sorted(rows, key=lambda e: str(e.get('date') or ''))


def may_join_event(db, event, user) -> bool:
    """A members-only event takes only the club's members, its coordinator and admins."""
    if not is_members_only(event):
        return True
    user = user or {}
    club_id = str(event.get('org_unit_id') or '')
    email = user.get('user_id') or user.get('email')
    return is_member(db, club_id, email) or is_lead(db, club_id, user)


def viewer_clubs():
    """The clubs of whoever is signed in, for listings (cached per request)."""
    try:
        from flask import g, has_request_context, session
        if not has_request_context():
            return set()
        if not hasattr(g, '_viewer_clubs'):
            from models import db
            email = session.get('user_id')
            clubs = set(clubs_of(db, email)) if email else set()
            if email and session.get('org_unit_id') and session.get('role') in LEAD_ROLES:
                clubs.add(str(session.get('org_unit_id')))
            g._viewer_clubs = clubs
        return g._viewer_clubs
    except Exception:
        return set()


# ── Report ──────────────────────────────────────────────────────────────────

def report(db, club_id, year=None):
    """The club's events in an academic year, with registrations and attendance."""
    import services_naac
    year = year or academic_year()
    first, last = services_naac.year_range(year)
    rows, regs_total, present_total = [], 0, 0
    for ev in events_of(db, club_id):
        try:
            day = datetime.date.fromisoformat(str(ev.get('date'))[:10])
        except ValueError:
            continue
        if not (first <= day <= last) or str(ev.get('status') or '').lower() in ('draft', 'rejected', 'cancelled'):
            continue
        regs = present = 0
        for d in db.collection('registrations').where('event_id', '==', ev['id']).stream():
            r = d.to_dict() or {}
            if str(r.get('status') or '').lower() in CANCELLED:
                continue
            regs += 1
            if (r.get('attendance') == 'Present' or str(r.get('status') or '').lower() in ('checked_in', 'attended')
                    or r.get('checked_in') is True):
                present += 1
        rows.append({'id': ev['id'], 'title': ev.get('title', ''), 'date': str(ev.get('date'))[:10],
                     'registrations': regs, 'attended': present})
        regs_total += regs
        present_total += present
    return {'club_id': str(club_id), 'year': year, 'events': rows, 'event_count': len(rows),
            'registrations': regs_total, 'attended': present_total,
            'members': len(members(db, club_id))}
