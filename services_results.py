"""services_results.py — the public results page (UPG-501, closes QA Q-23).

Students had no page with the winners: the phone bar's Results tab went to a
demo-only page (404) and a finished event showed a countdown. `results_list`
gives every event whose results are published and that the viewer may see,
newest first, with its top three; `event_results` gives one event's ranking.
"""
from services_entry import inactive
from services_event_types import is_listed

SHOWN_AFTER = ('completed', 'closed', 'ended', 'archived')
TOP = 3


def _visible(ev, viewer_dept='', is_admin=False):
    if not ev.get('results_published'):
        return False
    status = str(ev.get('status') or '').strip().lower()
    probe = dict(ev, status='published') if status in SHOWN_AFTER else ev
    return is_listed(probe, viewer_dept=viewer_dept, is_admin=is_admin)


def _name(reg):
    team = (reg.get('team_name') or '').strip()
    lead = (reg.get('lead_name') or '').strip()
    return team or lead or 'Participant'


def ranking(db, event_id, limit=None):
    """[{rank, name, lead, score}] for an event's ranked, active entries."""
    rows = []
    for d in db.collection('registrations').where('event_id', '==', str(event_id)).stream():
        r = d.to_dict() or {}
        if inactive(r):
            continue
        try:
            rank = int(r.get('final_rank') or 0)
        except (TypeError, ValueError):
            rank = 0
        if rank <= 0:
            continue
        rows.append({'rank': rank, 'name': _name(r),
                     'lead': (r.get('lead_name') or '') if r.get('team_name') else '',
                     'score': r.get('final_score')})
    rows.sort(key=lambda x: (x['rank'], x['name'].lower()))
    return rows[:limit] if limit else rows


def results_list(db, viewer_dept='', is_admin=False, query=''):
    out = []
    q = (query or '').strip().lower()
    for doc in db.collection('events').stream():
        ev = dict(doc.to_dict() or {}, id=doc.id)
        if not _visible(ev, viewer_dept, is_admin):
            continue
        if q and q not in f"{ev.get('title', '')} {ev.get('category', '')}".lower():
            continue
        out.append({'id': ev['id'], 'title': ev.get('title') or ev.get('name') or 'Event',
                    'date': str(ev.get('end_date') or ev.get('date') or ''),
                    'category': ev.get('category') or '', 'top': ranking(db, ev['id'], TOP)})
    out.sort(key=lambda e: e['date'], reverse=True)
    return out


def event_results(db, event_id, viewer_dept='', is_admin=False):
    """(event, ranking) or (None, []) when it has no results the viewer may see."""
    doc = db.collection('events').document(str(event_id)).get()
    if not doc.exists:
        return None, []
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if not _visible(ev, viewer_dept, is_admin):
        return None, []
    return ev, ranking(db, ev['id'])
