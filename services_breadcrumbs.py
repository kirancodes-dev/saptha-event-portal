"""
services_breadcrumbs.py — a path at the top of every page (UPG-530).

base_classic.html shows `trail()` above the page title unless the page fills
its own `breadcrumbs` block. The trail is built from what the page already
knows:

    Home  /  Events  /  Volleyball League  /  Registrations
    ^ the role's home (first menu item)
             ^ the menu's events page, when the URL names an event
                        ^ that event, linked to its page
                                             ^ this page, not a link

Without an event in the URL the middle crumb is the menu item the page sits
under (Admin / Users / Edit user). The role's home page itself has no trail.
"""
import re

UUID = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')
SEPARATORS = (' — ', ' – ', ' | ', ' - ', ': ')
SITE_SUFFIXES = ('SapthaEvent', 'Saptha Event', 'SNPSU')


def event_id_in(path):
    """The first path segment that looks like an event id, else None."""
    for seg in (path or '').strip('/').split('/'):
        if UUID.match(seg):
            return seg
    return None


def _clean_title(title, event_title=''):
    """The page's own name from its <title>: no site name, no event name."""
    title = re.sub(r'\s+', ' ', (title or '')).strip()
    parts = [title]
    for sep in SEPARATORS:
        parts = [p for part in parts for p in part.split(sep)]
    parts = [p.strip() for p in parts if p.strip()]
    keep = [p for p in parts if p not in SITE_SUFFIXES and p != (event_title or '').strip()]
    return keep[0] if keep else (parts[0] if parts else '')


def _events_href(sections):
    for section in sections:
        for item in section['items']:
            if item['href'] in ('/events', '/spoc/dashboard', '/coordinator/dashboard', '/admin/events',
                                '/participant/my_events', '/my-events'):
                if 'event' in item['label'].lower() or item['href'].endswith('events'):
                    return item['href'], item['label']
    return '/events', 'Events'


def trail(sections, path, title='', event=None, current=''):
    """[(label, href or None)], or [] when the page needs none."""
    if not sections or not sections[0]['items']:
        return []
    home = sections[0]['items'][0]['href']
    if path in (home, '/', ''):
        return []
    crumbs = [('Home', home)]
    event_title = (event or {}).get('title') or ''
    if event and event.get('id'):
        href, label = _events_href(sections)
        if href != home:
            crumbs.append((label, href))
        event_href = f"/event/{event['id']}"
        if path.rstrip('/') != event_href:
            crumbs.append((event_title or 'Event', event_href))
    elif current and current not in (home, path):
        for section in sections:
            for item in section['items']:
                if item['href'] == current:
                    crumbs.append((item['label'], current))
    here = _clean_title(title, event_title) or event_title
    if not here:
        for section in sections:
            for item in section['items']:
                if item['href'] == path:
                    here = item['label']
    if here:
        crumbs.append((here, None))
    # Two crumbs with the same name in a row read as a stutter: keep the later one
    out = []
    for label, href in crumbs:
        if out and out[-1][0].lower() == label.lower():
            out[-1] = (label, href if href is None else out[-1][1])
            continue
        out.append((label, href))
    return out if len(out) > 1 else []
