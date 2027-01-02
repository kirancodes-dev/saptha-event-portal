"""
routes_portfolio.py — Public student portfolio at /u/<usn>

Shows a shareable profile of a student's events, certificates, and achievements.
Public read-only; no auth required. Only publishes confirmed + attended events.
"""
from flask import Blueprint, abort, render_template
try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None

import services_event_visibility
import services_registration_state as registration_state
import services_workflow
from models import db
from services_event_types import is_listed
from utils import venue_label  # never an invented place (UPG-111)

portfolio_bp = Blueprint('portfolio', __name__)


def _ff(f, op, v):
    return FieldFilter(f, op, v)


def _find_user_by_usn(usn: str):
    """users collection is keyed by email; search by usn field."""
    usn_norm = (usn or '').strip().upper()
    if not usn_norm or db is None:
        return None
    docs = (db.collection('users')
              .where(filter=_ff('usn', '==', usn_norm))
              .stream())
    for d in docs:
        data = d.to_dict() or {}
        if data.get('email_check_pending'):   # a sign-up that hasn't proved its email holds no USN (UPG-871)
            continue
        data['_id'] = d.id  # email is doc id
        return data
    return None


@portfolio_bp.route('/u/<usn>')
def public_portfolio(usn):
    user = _find_user_by_usn(usn)
    if not user:
        abort(404)

    email = user.get('_id') or user.get('email')

    # Pull all registrations by this student
    regs = []
    for r in (db.collection('registrations')
                .where(filter=_ff('lead_email', '==', email))
                .stream()):
        d = r.to_dict() or {}
        d['id'] = r.id

        # Enrich with event info
        evt_doc = db.collection('events').document(d.get('event_id', '')).get()
        evt = evt_doc.to_dict() if evt_doc.exists else {}
        d['event_title']  = evt.get('title', d.get('event_title', 'Event'))
        d['event_date']   = evt.get('date', '')
        d['event_cat']    = evt.get('category', 'General')
        d['event_venue']  = venue_label(evt)   # UPG-111
        d['event_status'] = evt.get('status', 'active')
        d['event_end']    = str(evt.get('end_date') or evt.get('date') or '')[:10]
        # Anyone can open this page: no event that isn't in the public lists, no
        # cancelled sign-up, and no place or score before the results (UPG-851)
        if (not is_listed(dict(evt, status='active'), viewer_clubs=()) or services_event_visibility.is_hidden(evt)
                or str(d.get('status') or '').lower() in ('cancelled', 'refunded')):
            continue
        if not evt.get('results_published'):
            d['final_rank'] = d['final_score'] = None
        regs.append(d)

    # Sort: most recent first by event_date
    regs.sort(key=lambda x: x.get('event_date', ''), reverse=True)

    today = registration_state.today().isoformat()
    # Buckets
    attended   = [r for r in regs if r.get('attendance') == 'Present']
    winners    = [r for r in regs if r.get('final_rank') in (1, 2, 3, '1', '2', '3')]
    upcoming   = [r for r in regs
                  if services_workflow.is_live({'status': r.get('event_status')})
                  and str(r.get('event_end') or '9999') >= today
                  and r.get('status') == 'Confirmed']
    total      = len(regs)

    # Count certificates (attended + event completed)
    cert_count = sum(
        1 for r in regs
        if r.get('attendance') == 'Present' and r.get('event_status') == 'completed'
    )

    # Category tally for skill graph
    cat_counts = {}
    for r in attended:
        c = r.get('event_cat', 'General')
        cat_counts[c] = cat_counts.get(c, 0) + 1

    initials = (user.get('name', '?')[:1] or '?').upper()

    return render_template(
        'portfolio/public_profile.html',
        student      = user,
        initials     = initials,
        total        = total,
        attended     = attended,
        winners      = winners,
        upcoming     = upcoming,
        cert_count   = cert_count,
        cat_counts   = cat_counts,
        all_regs     = regs,
        public_layout= True,
    )
