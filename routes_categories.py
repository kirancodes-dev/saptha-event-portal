"""
routes_categories.py — the cultural and sports events pages (UPG-283), beside
the tech events page (/tech, UPG-294).

- /cultural: every listed cultural event, soonest first, with its running
  order once the stage has acts.
- /sports: every listed sports event, soonest first, with its fixtures,
  athletics results or chess standings once they exist.
No login.
"""
from typing import List

from flask import Blueprint, render_template, session

from models import db

categories_bp = Blueprint('categories', __name__)

PAGES = {
    'Cultural': dict(title='Cultural events', icon='fa-masks-theater',
                     sub='Dance, music, drama, art, photography, fashion, debate and more'),
    'Sports': dict(title='Sports events', icon='fa-trophy',
                   sub='Volleyball, cricket, football, badminton, athletics, chess, e-sports and more'),
}


def category_of(event: dict) -> str:
    """'Cultural', 'Sports', 'Technical' or 'Academic': the type's category, or a
    custom event's own."""
    from services_event_types import get_type
    spec = get_type(str((event or {}).get('event_type') or ''))
    if spec['key'] == 'custom' or not spec.get('category'):
        raw = str((event or {}).get('category') or '').strip().lower()
        return {'cultural': 'Cultural', 'sports': 'Sports', 'sport': 'Sports',
                'technical': 'Technical', 'tech': 'Technical'}.get(raw, raw.title())
    return spec['category']


def public_links(ev: dict) -> List[dict]:
    """The public pages this event has now: [{label, href, icon}]."""
    eid = str(ev.get('id') or '')
    links = []
    t = ev.get('tournament') if isinstance(ev.get('tournament'), dict) else {}
    if t.get('matches'):
        links.append({'label': 'Fixtures, scores and table', 'href': f'/tournament/fixtures/{eid}', 'icon': 'fa-trophy'})
    st = ev.get('stage') if isinstance(ev.get('stage'), dict) else {}
    if st.get('acts'):
        links.append({'label': 'Running order', 'href': f'/cultural/lineup/{eid}', 'icon': 'fa-list-ol'})
    ath = ev.get('athletics') if isinstance(ev.get('athletics'), dict) else {}
    if ath.get('disciplines'):
        links.append({'label': 'Heats and results', 'href': f'/athletics/results/{eid}', 'icon': 'fa-stopwatch'})
    ch = ev.get('chess') if isinstance(ev.get('chess'), dict) else {}
    if ch.get('players'):
        links.append({'label': 'Pairings and standings', 'href': f'/chess/standings/{eid}', 'icon': 'fa-chess'})
    return links


def listing(category: str, *, viewer_dept: str = '', is_admin: bool = False) -> List[dict]:
    """Listed events of the category, soonest first."""
    from services_event_types import get_type, is_listed
    out = []
    for doc in db.collection('events').stream():
        ev = dict(doc.to_dict() or {}, id=doc.id)
        if category_of(ev) != category or not is_listed(ev, viewer_dept=viewer_dept, is_admin=is_admin):
            continue
        spec = get_type(str(ev.get('event_type') or ''))
        kind = spec['name']
        detail = ev.get('sport') or ev.get('discipline') or ''
        out.append({'id': doc.id, 'title': ev.get('title') or 'Event', 'date': str(ev.get('date') or ''),
                    'venue': ev.get('venue') or '', 'kind': f'{kind} · {detail}' if detail else kind,
                    'icon': spec.get('icon') or PAGES[category]['icon'],
                    'fee': ev.get('entry_fee') or ev.get('fee') or 0, 'links': public_links(ev)})
    out.sort(key=lambda e: (e['date'] or '9999', e['title'].lower()))
    return out


def _page(category: str):
    role = str(session.get('role') or '')
    events = listing(category, viewer_dept=str(session.get('department') or ''),
                     is_admin=role in ('SuperAdmin', 'Admin'))
    return render_template('public/category_events.html', events=events, page=PAGES[category])


@categories_bp.route('/cultural')
def cultural():
    return _page('Cultural')


@categories_bp.route('/sports')
def sports():
    return _page('Sports')
