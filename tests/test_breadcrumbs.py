"""
tests/test_breadcrumbs.py — UPG-530: a path at the top of every page.

Pages on the app layout that don't set their own breadcrumbs get one from the
URL, the role's menu and the event the URL names, e.g.
Home / Events / Volleyball League / Registrations. The role's home has none.
"""
import re

import services_breadcrumbs as bc
from tests import test_spoc_waitlist as _wl

host = _wl.host

SECTIONS = [
    {'title': 'Organise', 'items': [
        {'href': '/spoc/dashboard', 'label': 'Dashboard'},
        {'href': '/spoc/create_event', 'label': 'Create event'},
    ]},
    {'title': 'Discover', 'items': [{'href': '/events', 'label': 'Events'}]},
]


def _crumbs(html):
    m = re.search(r'<ol class="crumbs"[^>]*data-auto-crumbs>(.*?)</ol>', html, re.S)
    return [re.sub(r'<[^>]+>', '', li).strip() for li in re.findall(r'<li>(.*?)</li>', m.group(1), re.S)] if m else None


def test_trail_names_the_event_and_the_page():
    event = {'id': '8e1bb1b1-e89f-40ee-b4e9-667dcca62a8e', 'title': 'Volleyball League'}
    path = f"/coordinator/registrations/{event['id']}"
    assert bc.event_id_in(path) == event['id']
    t = bc.trail(SECTIONS, path, 'Registrations — Volleyball League', event)
    assert t == [('Home', '/spoc/dashboard'), ('Events', '/events'),
                 ('Volleyball League', f"/event/{event['id']}"), ('Registrations', None)]


def test_trail_uses_the_menu_item_without_an_event_and_none_on_home():
    assert bc.trail(SECTIONS, '/spoc/dashboard', 'Dashboard') == []
    t = bc.trail(SECTIONS, '/spoc/create_event/step2', 'Pick a type | SapthaEvent', None, '/spoc/create_event')
    assert t == [('Home', '/spoc/dashboard'), ('Create event', '/spoc/create_event'), ('Pick a type', None)]
    # No repeated name: the menu item and the page called the same
    t = bc.trail(SECTIONS, '/spoc/create_event/x', 'Create event', None, '/spoc/create_event')
    assert [label for label, _ in t] == ['Home', 'Create event']


def test_registrations_page_shows_the_full_path(host):
    h = host
    event_id = h['event'](title='Volleyball League')
    html = h['owner'].get(f'/coordinator/registrations/{event_id}').get_data(as_text=True)
    assert _crumbs(html) == ['Home', 'Events', 'Volleyball League', 'Registrations']
    assert f'<a href="/event/{event_id}">Volleyball League</a>' in html
    assert '<span aria-current="page">Registrations</span>' in html
    # The dashboard (the SPOC's home) has no trail
    assert _crumbs(h['owner'].get('/spoc/dashboard').get_data(as_text=True)) is None
