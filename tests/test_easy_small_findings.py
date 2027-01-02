"""What UPG-852's walk found and left, mended one by one (UPG-860 to UPG-866).
The demo volunteer's shift (UPG-860) is in tests/test_demo.py, beside the demo."""
import re

import pytest

from tests.test_easy_round_two import _html, _part, browser, screen, site  # noqa: F401  (fixtures)
from tests.test_integration_flow import _login, _unique, _user


@pytest.fixture
def made(site):  # noqa: F811
    """`made(collection, **data)`: a document, taken away afterwards."""
    done = []

    def add(collection, **data):
        ref = site.db.collection(collection).document(_unique('made'))
        ref.set(data)
        done.append(ref)
        return ref.id
    yield add
    for ref in done:
        ref.delete()


# ── UPG-861: one count ───────────────────────────────────────────────────────

def test_the_profile_and_the_activity_page_count_the_same_events(site, made):  # noqa: F811
    me, client = site.student()
    for n, (lead, status, attendance) in enumerate((
            (me, 'Confirmed', 'Present'), (me, 'Confirmed', 'Pending'), (me, 'Cancelled', 'Pending'),
            ('lead@test.edu', 'Confirmed', 'Present'), ('lead@test.edu', 'Refunded', 'Pending'))):
        made('registrations', event_id=site.event(team=True), event_title='Counted', lead_email=lead, lead_name='Lead',
             status=status, attendance=attendance, team_name=f'Team number {n}',
             members=[{'name': 'Asha Rao', 'email': me, 'role': 'Member'}])
    profile = _html(client, '/profile/')
    said = [int(n) for n in re.findall(r'stat-pill-n">\s*(\d+)', profile)][:2]
    page = _html(client, '/participant/ledger')
    attended, registered = re.search(r'Events Attended</div>.*?(\d+) / (\d+)', page, re.S).groups()
    assert said == [3, 2] == [int(registered), int(attended)]
    assert all(f'Team number {n}' in profile for n in range(5))      # the list has the teams they joined too
    assert page.count('>Cancelled<') == 2


# ── UPG-863: whom the door has in front of it ────────────────────────────────

@pytest.fixture
def door(site, made):  # noqa: F811
    from routes_ticket import _ist_today
    event = site.event(date=_ist_today())
    site.db.collection('events').document(event).update({'end_date': '2031-01-01'})
    site.today = _ist_today()

    def came(name, usn='', email='', **more):
        email = email or f"{_unique('door')}@test.edu"
        return made('registrations', **dict({
            'event_id': event, 'event_title': 'Door', 'lead_name': name, 'lead_email': email, 'phone': '9876501234',
            'status': 'Confirmed', 'payment_status': 'Free', 'attendance': 'Pending',
            'members': [{'name': name, 'email': email, 'role': 'Lead', 'usn': usn, 'phone': '9876501234'}]}, **more))
    return event, came


def test_two_people_with_one_name_are_told_apart_at_the_door(site, door, screen):  # noqa: F811
    event, came = door
    civil = f"{_unique('civil')}@test.edu"
    _user(site.db, civil, 'Student', name='Kiran Rao')
    site.db.collection('users').document(civil).update({'department': 'Civil Engineering', 'usn': ''})
    came('Kiran Rao', '1sn22cs007')
    came('Kiran Rao', email=civil)
    came('Kiran Rao', '1SN22CS009', attendance='Present', attendance_days=[site.today])
    came('Kiran Rao', '1SN22CS010', attendance='Present', attendance_days=['2026-01-01'])      # came on the first day
    answer = site.client.post('/checkin/kiosk/search', json={'event_id': event, 'query': 'kiran'})
    found = answer.get_json()['results']
    assert {r['told_apart']: r['in_today'] for r in found} == {
        '1SN22CS007': False, 'Civil Engineering': False, '1SN22CS009': True, '1SN22CS010': False}
    sent = answer.get_data(as_text=True)
    assert '@' not in sent and '9876501234' not in sent         # the door needs neither

    helper = f"{_unique('helper')}@test.edu"
    _user(site.db, helper, 'EventCoordinator')
    site.db.collection('events').document(event).update({'staff': [{'name': 'Helper', 'email': helper, 'role': 'EventCoordinator'}]})
    page = screen(helper, 'EventCoordinator')
    page.goto(f'{page.home}/coordinator/scan/{event}')
    page.locator('[data-by-name] summary').click()
    page.fill('#name_q', 'kiran')
    page.get_by_role('button', name='Find', exact=True).click()
    page.locator('#name-results .found').nth(3).wait_for()
    rows = {re.search(r'1SN\w+|Civil \w+', r.inner_text()).group(0): r for r in page.locator('#name-results .found').all()}
    assert rows['1SN22CS009'].locator('button').count() == 0 and 'Checked in' in rows['1SN22CS009'].inner_text()
    for who in ('1SN22CS007', 'Civil Engineering', '1SN22CS010'):
        assert rows[who].get_by_role('button', name='Check in').count() == 1, who

    page.goto(f'{page.home}/checkin/kiosk?event_id={event}')     # the kiosk asks the same question
    page.evaluate('found => renderSearchResults(found)', found)
    items = {re.search(r'1SN\w+|Civil \w+', r.text_content()).group(0): r for r in page.locator('.result-item').all()}
    assert {who: r.locator('button').count() for who, r in items.items()} == {
        '1SN22CS007': 1, 'Civil Engineering': 1, '1SN22CS009': 0, '1SN22CS010': 1}


# ── UPG-862: no email service, no promise of an email ────────────────────────

MAIL = ('BREVO_API_KEY', 'RESEND_API_KEY', 'MAIL_USER', 'MAIL_PASS', 'MAIL_SERVER', 'BREVO_BACKUP_API_KEY', 'PRACTICE_COPY')


@pytest.fixture
def post(site, monkeypatch):  # noqa: F811
    """`post(on)`: this portal has an email service, or none at all."""
    def set_(on):
        for name in MAIL:
            monkeypatch.delenv(name, raising=False)
        if on:
            monkeypatch.setenv('MAIL_USER', 'portal@example.com')
            monkeypatch.setenv('MAIL_PASS', _unique('made-up'))
    return set_


def _said(client):
    with client.session_transaction() as sess:
        return sess.pop('_flashes', [])


def test_forgot_password_says_when_no_email_can_go_out_alike_for_every_address(site, post, monkeypatch):  # noqa: F811
    import services_institution
    from routes_auth import RESET_REQUESTED_MESSAGE
    student, _ = site.student()
    fresh = f"{_unique('fresh')}@test.edu"           # made by a registration, its one reset used: told something else before
    _user(site.db, fresh, 'Student')
    from services_accounts import REGISTERED_AT
    site.db.collection('users').document(fresh).update({REGISTERED_AT: '2026-01-01T00:00:00+00:00'})
    boss = f"{_unique('boss')}@test.edu"
    _user(site.db, boss, 'SuperAdmin')
    profile = services_institution.profile
    monkeypatch.setattr(services_institution, 'profile', lambda db: dict(profile(db), support_email='help@test.edu'))

    def asked(email):
        client = site.app.test_client()
        client.post('/forgot_password', data={'email': email}, environ_base={'REMOTE_ADDR': f'198.18.7.{len(seen) + 1}'})
        return _said(client)
    seen = []
    post(False)
    for email in (student, fresh, boss, f"{_unique('nobody')}@test.edu"):
        seen.append(asked(email))
    assert seen[0] == seen[1] == seen[2] == seen[3] and len(seen[0]) == 1
    assert "can't be sent right now" in seen[0][0][1] and 'help@test.edu' in seen[0][0][1]
    post(True)
    assert asked(student) == [('info', RESET_REQUESTED_MESSAGE)]


def test_no_page_promises_an_email_that_cannot_go_out(site, post):  # noqa: F811
    import datetime
    event = site.event(date=(datetime.date.today() + datetime.timedelta(days=30)).isoformat())
    email, client = site.student()
    client.post(f'/forms/submit/{event}', data={'privacy_consent': 'yes', 'full_name': 'Asha Rao', 'email': email,
                                                'phone': '9876501234', 'usn': '1sn22cs555'})
    reg = next(r.id for r in site.db.collection('registrations').where('event_id', '==', event).stream())
    site.db.collection('events').document(event).update({'limits': {'max_participants': 1, 'team_min': 1, 'team_max': 1}})
    for on in (False, True):
        post(on)
        assert ('emailed to you' in _html(client, f'/ticket/{reg}')) is on
        assert ('and by email' in _html(client, '/help')) is on
        late, other = site.student()
        other.post(f'/forms/submit/{event}', data={'privacy_consent': 'yes', 'full_name': 'Late Comer', 'email': late,
                                                   'phone': '9876501235', 'usn': '1sn22cs556'})
        told = ' '.join(m for _, m in _said(other))
        assert 'joined the waitlist' in told and ("We'll email you" in told) is on, told


# ── UPG-864: the countdown goes by India's clock ─────────────────────────────

def test_the_countdown_is_the_same_wherever_the_visitor_is(site, browser, screen):  # noqa: F811
    import datetime
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    at = datetime.datetime.now(ist) + datetime.timedelta(days=3, hours=2, minutes=30)
    event = site.event(date=at.date().isoformat(), time=at.strftime('%H:%M'))
    home = screen().home
    for zone in ('Asia/Kolkata', 'America/New_York', 'Pacific/Auckland'):
        context = browser.new_context(timezone_id=zone)
        try:
            page = context.new_page()
            page.goto(f'{home}/event/{event}')
            left = int(page.inner_text('#cd-d')) * 24 + int(page.inner_text('#cd-h'))
            assert left == 74, (zone, left)
        finally:
            context.close()
