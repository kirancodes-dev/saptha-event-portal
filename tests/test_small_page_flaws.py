"""
tests/test_small_page_flaws.py — UPG-643: small flaws seen when every page was
opened by hand. (The tour's Back button is tested in test_spoc_tour_browser.py.)
"""
import re

import services_registration_state as rs
import utils_email
from tests import headless
from tests.test_integration_flow import _login, _unique, _user


def test_the_print_button_is_clear_of_the_signatures(real_app):
    app, _ = real_app
    with app.test_request_context('/'):
        from flask import render_template
        page_html = render_template('participant/certificate.html', student_name='Asha Student',
                                    event={'title': 'Tech Talk', 'date': '2026-12-01'})
    play, browser = headless.chromium()
    try:
        for width, height in ((1280, 720), (1000, 760), (390, 800)):
            page = browser.new_page(viewport={'width': width, 'height': height})
            page.set_content(page_html)
            page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
            button = page.locator('.print-btn').bounding_box()
            paper = page.locator('.cert-container').bounding_box()
            assert button['y'] >= paper['y'] + paper['height'] - 1, (width, button, paper)
            page.close()
    finally:
        browser.close()
        play.stop()


def test_an_empty_coordinator_list_says_so_once(real_app):
    app, db = real_app
    email = f"{_unique('emptycoord')}@test.edu"
    _user(db, email, 'EventCoordinator')
    try:
        page = _login(app, email, 'EventCoordinator').get('/coordinator/dashboard').get_data(as_text=True)
        assert "You aren't on the staff of any event" in page.replace('&#39;', "'") and 'Nothing to show' not in page
    finally:
        db.collection('users').document(email).delete()


def test_someone_who_came_alone_is_not_called_a_team(monkeypatch):
    assert rs.team_label('Individual') == '' and rs.team_label('Individuals United') == 'Team Individuals United'
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html: sent.append(html) or True)
    assert utils_email.send_hackathon_result_email('a@example.edu', 'Asha', 'Quiz', 'Individual', 'Winner', 1, None, '')
    assert '>Asha</p>' in sent[0] and 'Team Individual' not in sent[0]
    for path in ('templates/participant/dashboard.html', 'templates/participant/_waitlist.html'):
        with open(path, encoding='utf-8') as fh:
            assert re.search(r'{% if \w+\.team_name \| team %}', fh.read()), path
