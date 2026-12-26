"""
tests/test_side_menu.py — UPG-501: the three-bar side menu holds each role's
pages, in sections, with a line on each; the app bar keeps only the tools;
every menu link opens for its role; the phone bar's Results tab opens the new
public results page (QA Q-23), which shows winners of finished events only.
"""
import re

import pytest

from services_menu import current_href, is_current, menu_for
from tests.test_integration_flow import _create_event, _login, _unique, _user

ROLES = ['Student', 'ClubSPOC', 'EventCoordinator', 'Judge', 'Volunteer', 'SuperAdmin']


# ── The menu itself ─────────────────────────────────────────────────────────

@pytest.mark.parametrize('role', ROLES + ['IQACCoordinator', 'Someone'])
def test_every_item_has_a_label_a_detail_and_a_site_path(role):
    sections = menu_for(role, True)
    assert sections and all(s['title'] and s['items'] for s in sections)
    for s in sections:
        for item in s['items']:
            assert item['href'].startswith('/') and not item['href'].startswith('//')
            assert item['label'] and item['detail'] and item['icon'].startswith('fa-')


def test_signed_out_menu_offers_the_public_pages_and_log_in():
    hrefs = [i['href'] for s in menu_for('', False) for i in s['items']]
    assert '/events' in hrefs and '/results' in hrefs and '/login' in hrefs
    assert not any(h.startswith(('/admin', '/spoc', '/participant')) for h in hrefs)


def test_roles_only_see_their_own_workspaces():
    student = [i['href'] for s in menu_for('Student', True) for i in s['items']]
    assert '/participant/my_events' in student
    assert not any(h.startswith(('/admin', '/spoc', '/coordinator', '/judge')) for h in student)
    spoc = [i['href'] for s in menu_for('ClubSPOC', True) for i in s['items']]
    assert '/spoc/create_event' in spoc and not any(h.startswith('/admin') for h in spoc)


def test_the_longest_matching_item_is_the_current_page():
    sections = menu_for('SuperAdmin', True)
    assert current_href(sections, '/admin/venues/calendar') == '/admin/venues/calendar'
    assert current_href(sections, '/admin/venues') == '/admin/venues'
    assert current_href(sections, '/admin/users/someone@x') == '/admin/users'
    assert is_current('/', '/') and not is_current('/', '/events')
    assert not is_current('/admin/user', '/admin/users')


# ── On the page ─────────────────────────────────────────────────────────────

@pytest.fixture
def people(real_app):
    flask_app, db = real_app
    emails = {r: f"{_unique(r.lower())}@test.edu" for r in ROLES}
    for role, email in emails.items():
        _user(db, email, role, name=f'{role} Person')
    yield flask_app, db, emails
    for email in emails.values():
        db.collection('users').document(email).delete()


HOMES = {'Student': '/participant/dashboard', 'ClubSPOC': '/spoc/dashboard', 'EventCoordinator': '/coordinator/dashboard',
         'Judge': '/judge/dashboard', 'Volunteer': '/coordinator/scanner', 'SuperAdmin': '/admin/dashboard'}


@pytest.mark.parametrize('role', ROLES)
def test_the_menu_button_and_the_role_menu_are_on_the_home_page(people, role):
    flask_app, db, emails = people
    client = _login(flask_app, emails[role], role)
    page = client.get(HOMES[role]).get_data(as_text=True)
    assert 'id="side-menu-toggle"' in page and 'aria-controls="side-menu"' in page
    assert '<aside class="side-menu" id="side-menu"' in page
    assert '/static/js/side-menu.js' in page
    menu = page[page.index('<aside class="side-menu"'):page.index('</aside>')]
    for section in menu_for(role, True):
        assert f'>{section["title"]}</h2>' in menu
        for item in section['items']:
            assert f'href="{item["href"]}"' in menu and item['detail'] in menu
    # The home page is marked as the current item
    assert re.search(r'href="%s" class="side-menu__item is-current" aria-current="page"' % re.escape(HOMES[role]), menu)
    # The app bar no longer carries the workspace links or the admin's "More" list
    bar = page[page.index('<header class="app-bar'):page.index('</header>')]
    assert 'app-bar__link--ws' not in bar and 'app-bar__more' not in bar


@pytest.mark.parametrize('role', ROLES)
def test_every_menu_link_opens_for_its_role(people, role):
    flask_app, db, emails = people
    client = _login(flask_app, emails[role], role)
    for section in menu_for(role, True):
        for item in section['items']:
            if item['href'] == '/logout':
                continue
            resp = client.get(item['href'])
            assert resp.status_code in (200, 302), f"{role}: {item['href']} → {resp.status_code}"
            if resp.status_code == 302:
                assert '/login' not in resp.headers['Location'], f"{role}: {item['href']} sent to log in"


def test_signed_in_phones_get_a_menu_button_and_a_working_results_tab(people):
    flask_app, db, emails = people
    client = _login(flask_app, emails['Student'], 'Student')
    page = client.get('/participant/dashboard').get_data(as_text=True)
    nav = page[page.index('<nav class="mobile-nav-bar"'):]
    nav = nav[:nav.index('</nav>')]
    assert 'id="mn-menu"' in nav and 'href="/results"' in nav and '/live/streams' not in nav
    assert client.get('/results').status_code == 200


def test_the_home_page_phone_bar_links_results_not_the_demo_page(real_app):
    flask_app, _ = real_app
    page = flask_app.test_client().get('/').get_data(as_text=True)
    assert 'href="/results"' in page and 'href="/live/streams"' not in page


# ── /results ────────────────────────────────────────────────────────────────

def test_results_show_winners_of_published_events_only(people):
    flask_app, db, emails = people
    spoc = _login(flask_app, emails['ClubSPOC'], 'ClubSPOC')
    done = _create_event(spoc, db, _unique('Finished Quiz'), '2026-01-10', team=False)
    pending = _create_event(spoc, db, _unique('Unpublished Quiz'), '2026-01-11', team=False)
    draft = _create_event(spoc, db, _unique('Draft Quiz'), '2026-01-12', team=False)
    db.collection('events').document(done).update({'status': 'completed', 'results_published': True})
    db.collection('events').document(pending).update({'status': 'completed', 'results_published': False})
    db.collection('events').document(draft).update({'status': 'draft', 'results_published': True})
    regs = []
    for i, (name, rank, status) in enumerate([('Asha Winner', 1, 'confirmed'), ('Bala Second', 2, 'confirmed'),
                                               ('Chitra Cancelled', 3, 'cancelled'), ('Dev Unranked', 0, 'confirmed')]):
        rid = _unique('reg')
        db.collection('registrations').document(rid).set({
            'event_id': done, 'lead_name': name, 'lead_email': f'p{i}-{rid}@test.edu', 'status': status,
            'final_rank': rank})
        regs.append(rid)
    try:
        anon = flask_app.test_client()
        page = anon.get('/results').get_data(as_text=True)
        assert 'Asha Winner' in page and 'Bala Second' in page
        assert 'Chitra Cancelled' not in page and 'Dev Unranked' not in page
        one = anon.get(f'/results/{done}').get_data(as_text=True)
        assert one.index('Asha Winner') < one.index('Bala Second')
        assert anon.get(f'/results/{pending}').status_code == 404
        assert anon.get(f'/results/{draft}').status_code == 404
        assert anon.get('/results/no-such-event').status_code == 404
    finally:
        for rid in regs:
            db.collection('registrations').document(rid).delete()
