"""
tests/test_portal_layout.py — UPG-528: a cleaner, official home page and one
menu behind a three-dot button (owner, 2026-12-17: "a much cleaner home page";
"a left-side menu behind a three-dot button that opens only what's needed,
full screen").
"""
import os
import re

from tests.test_integration_flow import _login, _unique, _user

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(path):
    with open(os.path.join(ROOT, path), encoding='utf-8') as fh:
        return fh.read()


def test_the_home_page_is_short_and_opens_the_shared_menu(real_app):
    flask_app, db = real_app
    page = flask_app.test_client().get('/').get_data(as_text=True)
    bar = page[page.index('<header class="home-bar"'):page.index('</header>')]
    # One bar: the ⋮ menu, the logo and Login; the old link row is gone
    assert 'id="side-menu-toggle"' in bar and 'class="menu-dots"' in bar and 'href="/login"' in bar
    assert 'navbar-collapse' not in page and 'About SNPSU</a></li>' not in page
    # The menu itself is the one every other page uses, here for a visitor
    assert '<aside class="side-menu" id="side-menu"' in page and '/static/js/side-menu.js' in page
    # The heavy parts are gone: the moving photo strips and the second social block
    for gone in ('id="campus-gallery"', 'marquee-track', 'id="follow"', 'hero-trust-badges'):
        assert gone not in page, gone
    # The three steps stay, in one row
    join = page[page.index('id="join"'):]
    join = join[:join.index('</section>')]
    assert all(step in join for step in ('Find an event', 'Register online', 'Walk in with your QR'))
    # Hero, live strip, categories, events, the steps and the university: no more
    assert len(re.findall(r'<section class="(?!side-menu)', page)) <= 6


def test_signed_in_people_land_on_their_home_with_the_same_menu_button(real_app):
    flask_app, db = real_app
    spoc = f"{_unique('layoutspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(flask_app, spoc, 'ClubSPOC')
    assert client.get('/').headers['Location'].endswith('/spoc/dashboard')
    page = client.get('/spoc/dashboard').get_data(as_text=True)
    bar = page[page.index('<header class="app-bar'):page.index('</header>')]
    assert 'id="side-menu-toggle"' in bar and 'class="menu-dots"' in bar
    db.collection('users').document(spoc).delete()


def test_every_app_page_uses_the_three_dots_and_a_full_screen_menu_on_phones():
    assert 'class="menu-dots"' in _read('templates/includes/ui.html')
    assert 'menu-bars' not in _read('templates/includes/ui.html')
    css = _read('static/css/global.css')
    phone = css[css.index('.menu-dots {'):]
    assert re.search(r'@media \(max-width: 767\.98px\) \{\s*\.side-menu \{ width: 100vw', phone)
