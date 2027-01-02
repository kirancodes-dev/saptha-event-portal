"""
tests/test_pages_fit_and_have_headings.py — UPG-637, found by following every
link of every role: the AI results page opens for criteria saved with a
maximum mark, five pages stay as wide as the screen, and five pages have a
main heading.
"""
import re

import pytest

import services_certificates as certs
from tests.test_ai_summaries_criteria import scored_event  # noqa: F401
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user
from tests.test_phone_journey import _routes
from tests.test_tap_targets import PHONE

HEADING = re.compile(r'<h1\b|role="heading" aria-level="1"')
LONG = 'An Inter-Department Championship with a Long Name'


def test_the_ai_results_page_opens_and_draws_each_mark_out_of_its_maximum(scored_event):  # noqa: F811
    flask_app, db, spoc, event_id, regs = scored_event
    db.collection('registrations').document(regs[0]).update({'ai_summary': {'narrative': 'Good work', 'headline': 'Well done'}})
    page = spoc.get(f'/ai/results_page/{event_id}')
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert '>Innovation</div>' in html and 'max_score' not in html
    assert 'width:90.0%' in html and 'width:80.0%' in html   # 9 and 8 of 10


@pytest.fixture
def wide(real_app, monkeypatch):
    """An event with a long name, 3 entries and a form with 12 long questions."""
    flask_app, db = real_app
    spoc, student, admin = (f"{_unique(k)}@test.edu" for k in ('fitspoc', 'fitstudent', 'fitadmin'))
    _user(db, spoc, 'ClubSPOC', name='Fit Spoc')
    _user(db, student, 'Student', name='Venkatasubramanian Krishnamurthy')
    _user(db, admin, 'SuperAdmin', name='Fit Admin')
    event_id = _create_event(_login(flask_app, spoc, 'ClubSPOC'), db, _unique(LONG), '2030-06-01', team=False)
    fields = [{'id': f'q{n}', 'label': f'Question number {n} with some words', 'type': 'text'} for n in range(12)]
    db.collection('events').document(event_id).update({'status': 'completed', 'activity_points': 10})
    db.collection('event_forms').document(event_id).set({'event_id': event_id, 'fields': fields})
    regs = [_unique('REG') for _ in range(3)]
    for n, rid in enumerate(regs):
        db.collection('registrations').document(rid).set({
            'event_id': event_id, 'event_title': f'{LONG} {n}', 'reg_id': rid, 'lead_name': 'Venkatasubramanian Krishnamurthy',
            'lead_email': f'{n}.{student}' if n else student, 'status': 'confirmed', 'attendance': 'Present', 'payment_status': 'paid'})
        db.collection('form_submissions').document(rid).set({
            'event_id': event_id, 'reg_id': rid, 'name': f'Person {n}', 'email': f'{n}.{student}',
            'submitted_at': '2026-10-01 10:00:00', 'answers': {f['id']: 'An answer of a few words' for f in fields}})
    monkeypatch.setattr(certs, 'deliver', lambda cert: None)
    certs.issue_one(event_id, db.collection('events').document(event_id).get().to_dict(), {
        'name': 'Venkatasubramanian Krishnamurthy', 'email': student, 'person_key': student, 'cert_type': 'participation',
        'reg_id': regs[0], 'lead': False})
    yield {'app': flask_app, 'db': db, 'event': event_id, 'reg': regs[0], 'spoc': spoc, 'student': student, 'admin': admin}
    for rid in regs:
        db.collection('form_submissions').document(rid).delete()
        db.collection('registrations').document(rid).delete()
    db.collection('event_forms').document(event_id).delete()
    db.collection('events').document(event_id).delete()
    for email in (spoc, student, admin):
        db.collection('users').document(email).delete()


def test_five_pages_are_no_wider_than_the_screen(wide):
    from tests.headless import chromium, live_server
    event, app = wide['event'], wide['app']
    looks = {('Student', wide['student']): ['/participant/activity_points'],
             ('ClubSPOC', wide['spoc']): [f'/coordinator/registrations/{event}', f'/forms/responses/{event}'],
             ('SuperAdmin', wide['admin']): ['/admin/registrations', f"/admin/users/{wide['student']}"]}
    p, browser = chromium()
    try:
        with live_server(app) as server:
            for (role, email), paths in looks.items():
                ctx = browser.new_context(viewport=PHONE)
                _routes(ctx, server.url)
                page = ctx.new_page()
                page.goto(server.url + '/login')
                page.select_option('#roleSelect', role)
                page.fill('#emailInput', email)
                page.fill('#passwordInput', PASSWORD)
                if role == 'SuperAdmin':
                    page.fill('#secretKeyInput', app.config.get('MASTER_SECRET_KEY', ''))
                with page.expect_navigation():
                    page.click('button[type=submit]')
                assert '/login' not in page.url, page.url
                for path in paths:
                    for size in (PHONE, {'width': 1280, 'height': 800}):
                        page.set_viewport_size(size)
                        page.goto(server.url + path)
                        assert page.locator('table tbody tr').count(), path
                        assert page.evaluate('document.documentElement.scrollWidth') <= size['width'], (path, size)
                ctx.close()
    finally:
        browser.close()
        p.stop()


def test_five_pages_have_one_main_heading(wide):
    student = _login(wide['app'], wide['student'], 'Student')
    spoc = _login(wide['app'], wide['spoc'], 'ClubSPOC')
    for client, path in ((student, f"/ticket/{wide['reg']}"), (student, f"/participant/badge/{wide['reg']}"),
                         (student, f"/participant/certificate/{wide['reg']}"), (spoc, f"/live/{wide['event']}"),
                         (spoc, f"/interact/{wide['event']}/screen")):
        page = client.get(path)
        assert page.status_code == 200, path
        assert len(HEADING.findall(page.get_data(as_text=True))) == 1, path
