"""UPG-841: what stopped a student on their first visit. Joining a team with a
code, finding one's own ticket again from the event page, a hackathon form that
lost what was typed, a ticket that says whose it is and how to use it, a fee
that says what it is for, and the way in for who has an account already."""
import datetime
import re
import types

import pytest

from tests import test_hackathon_portal as _hackathon
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

PHONE = {'width': 375, 'height': 812}
hack = _hackathon.hack   # a hackathon in its week, with its clock (UPG-190)


@pytest.fixture
def site(real_app):
    flask_app, db = real_app
    who = types.SimpleNamespace(app=flask_app, db=db, spoc=f"{_unique('spoc')}@test.edu")
    _user(db, who.spoc, 'ClubSPOC')
    organiser = _login(flask_app, who.spoc, 'ClubSPOC')
    who.event = lambda team=True, date='2031-06-01', fee=0: _create_event(
        organiser, db, _unique('Easy'), date, fee=fee, team=team)

    def student(name='Asha Rao'):
        email = f"{_unique('student')}@test.edu"
        _user(db, email, 'Student', name=name)
        return email, _login(flask_app, email, 'Student')
    who.student = student

    def team(event, name='Apex', **more):
        """A registered team: (its lead's address, their browser, the registration, its code)."""
        email, client = student('Lena Lead')
        rid, code = _unique('REG'), _unique('')[1:7].upper()
        db.collection('registrations').document(rid).set({
            'event_id': event, 'event_title': 'Easy', 'lead_email': email, 'lead_name': 'Lena Lead',
            'team_name': name, 'team_code': code, 'status': 'Confirmed', 'payment_status': 'Free',
            'attendance': 'Pending', 'members': [{'role': 'Lead', 'name': 'Lena Lead', 'email': email}], **more})
        rid = next(d.id for d in db.collection('registrations').where('team_code', '==', code).stream())   # as it is stored
        return email, client, rid, code
    who.team = team
    return who


@pytest.fixture(scope='module')
def browser():
    from tests.headless import chromium
    p, browser = chromium()
    yield browser
    browser.close()
    p.stop()


def _html(client, path):
    answer = client.get(path)
    assert answer.status_code == 200, (path, answer.status_code, answer.headers.get('Location'))
    return answer.get_data(as_text=True).replace('&#39;', "'")


def _part(html, mark):
    """The element carrying this data- mark, up to its closing tag."""
    found = re.search(rf'<(\w+)[^>]*\b{mark}\b.*?</\1>', html, re.S)
    return found.group(0) if found else ''


# ── Joining a team ───────────────────────────────────────────────────────────

def test_a_teammate_with_a_code_finds_where_to_use_it(site):
    event = site.event()
    _, student = site.student()
    for path in ('/participant/dashboard', f'/event/{event}', f'/forms/register/{event}'):
        assert 'href="/teams/join"' in _part(_html(student, path), 'data-join-a-team'), path
    alone = site.event(team=False)
    assert 'data-join-a-team' not in _html(student, f'/event/{alone}')         # nobody to join there
    assert 'data-join-a-team' not in _html(student, f'/forms/register/{alone}')


def test_the_lead_has_a_link_to_send_and_it_lets_a_teammate_in(site):
    event = site.event()
    _, lead, rid, code = site.team(event)
    assert f'href="/teams/{rid}#invite"' in _html(lead, '/participant/dashboard')
    page = _html(lead, f'/teams/{rid}')
    link = re.search(r'data-copy="([^"]+)"', _part(page, 'data-invite')).group(1)
    assert link.startswith('http') and link.endswith(f'/teams/join?code={code}')
    assert 'api.whatsapp.com/send' in _part(page, 'data-invite')

    mate, client = site.student('Ravi Mate')
    path = link[link.index('/teams/'):]
    assert f'value="{code}"' in _html(client, path)
    client.post('/teams/join', data={'join_code': code})
    reg = site.db.collection('registrations').document(rid).get().to_dict()
    assert mate in [m.get('email') for m in reg['members']]
    assert 'data-invite' not in _html(client, f'/teams/{rid}')                 # the lead's to send


def test_a_full_team_offers_no_link(site):
    event = site.event()
    members = [{'role': 'Member', 'name': f'M{n}', 'email': f"{_unique('m')}@test.edu"} for n in range(4)]
    _, lead, rid, _ = site.team(event, members=members)
    invite = _part(_html(lead, f'/teams/{rid}'), 'data-invite')
    assert 'Your team is full' in invite and 'data-copy' not in invite


def test_a_mistyped_code_stays_to_be_corrected(site):
    _, student = site.student()
    answer = student.post('/teams/join', data={'join_code': 'QZX9Q9'})
    assert answer.headers['Location'].endswith('/teams/join?code=QZX9Q9')
    page = _html(student, '/teams/join?code=QZX9Q9')
    assert 'value="QZX9Q9"' in page and 'No team has that code' in page


def test_the_page_after_registering_a_team_says_how_the_others_get_in(site):
    event = site.event()
    email, lead = site.student('Lena Lead')
    lead.post(f'/forms/submit/{event}', data={
        'privacy_consent': 'yes', 'full_name': 'Lena Lead', 'email': email, 'phone': '9000000001', 'usn': '1SN21CS001',
        'team_name': 'Apex', 'member_1_name': 'Hima', 'member_1_email': f"{_unique('hima')}@test.edu"})
    reg = next(site.db.collection('registrations').where('event_id', '==', event).stream())
    page = _html(lead, '/registration/confirmed')
    invite = page[page.index('data-invite'):].split('Copy the link')[0]
    assert 'Room for 2 more in Apex' in re.sub(r'\s+', ' ', invite)
    assert f'/teams/join?code={reg.to_dict()["team_code"]}' in invite
    assert 'data-invite' in _html(lead, re.search(r'href="(/teams/REG-[^"]+)">your team page', invite).group(1))


def test_a_teammate_signing_in_from_the_link_finds_student_chosen(site, browser):
    from tests.headless import live_server
    with live_server(site.app) as server:
        page = browser.new_context(viewport=PHONE).new_page()
        page.goto(f'{server.url}/teams/join?code=ABC234')
        assert '/login' in page.url
        assert page.locator('#roleSelect').input_value() == 'Student'


# ── One's own place in an event ──────────────────────────────────────────────

def test_the_event_page_opens_the_ticket_of_who_is_in(site):
    event = site.event()
    mate, client = site.student('Ravi Mate')
    _, lead, rid, _ = site.team(event)
    reg = site.db.collection('registrations').document(rid)
    reg.update({'members': [*reg.get().to_dict()['members'], {'role': 'Member', 'name': 'Ravi', 'email': mate}]})
    for person in (lead, client):                       # a member was told to register again
        for path in (f'/event/{event}', f'/event/{event}?fragment=1'):
            page = _html(person, path)
            assert 'data-my-entry="in"' in page and f'href="/ticket/{rid}"' in page, path
            assert 'Register Now' not in page and 'data-join-a-team' not in page
    _, other = site.student()
    assert 'data-my-entry' not in _html(other, f'/event/{event}')


def test_an_unpaid_place_leads_to_the_payment(site):
    event = site.event(fee=300)
    _, lead, rid, _ = site.team(event, status='pending_payment', payment_status='Pending')
    page = _html(lead, f'/event/{event}')
    assert 'data-my-entry="pay"' in page and f'href="/payment/pay/{rid}"' in page


def test_who_cancelled_can_register_again(site):
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    event = site.event(team=False, date=tomorrow)
    # The dashboard offers the first six: events other tests left for today or tomorrow step aside meanwhile
    others = [(d.reference, d.to_dict().get('date')) for d in site.db.collection('events').where('date', '<=', tomorrow).stream()
              if d.id != event and str(d.to_dict().get('date')) >= datetime.date.today().isoformat()]
    try:
        for ref, _ in others:
            ref.update({'date': '2000-01-01'})
        _offered_again(site, event)
    finally:
        for ref, date in others:
            ref.update({'date': date})


def _offered_again(site, event):
    _, lead, rid, _ = site.team(event)
    title = site.db.collection('events').document(event).get().to_dict()['title']
    assert f'/forms/register/{event}' not in _html(lead, '/participant/dashboard')
    site.db.collection('registrations').document(rid).update({'status': 'Cancelled'})
    page = _html(lead, f'/event/{event}')
    assert 'data-my-entry' not in page and f'/forms/register/{event}' in page
    assert title in _html(lead, '/participant/dashboard').split('Explore upcoming events')[-1]


def test_who_cancelled_can_join_a_teammates_team(site):
    event = site.event()
    email, client, own, _ = site.team(event, name='Left')
    _, _, rid, code = site.team(event)
    members = lambda: [m.get('email') for m in site.db.collection('registrations').document(rid).get().to_dict()['members']]  # noqa: E731
    client.post('/teams/join', data={'join_code': code})
    assert email not in members()                       # one place each, while the first one stands
    site.db.collection('registrations').document(own).update({'status': 'Cancelled'})
    client.post('/teams/join', data={'join_code': code})
    assert email in members()


def test_cancelling_says_what_is_lost(site):
    event = site.event()
    mate = {'role': 'Member', 'name': 'Ravi', 'email': f"{_unique('mate')}@test.edu"}
    _, lead, rid, _ = site.team(event)
    ask = lambda: re.search(r'data-confirm="(Cancel registration for[^"]+)"', _html(lead, '/participant/dashboard')).group(1)  # noqa: E731
    assert 'Press OK to give it up, or Cancel to keep it.' in ask() and 'whole team' not in ask()
    reg = site.db.collection('registrations').document(rid)
    reg.update({'members': [*reg.get().to_dict()['members'], mate]})
    assert 'Your whole team loses its place.' in ask()


# ── The fee, and who has an account ──────────────────────────────────────────

def test_a_team_fee_says_it_is_for_the_whole_team(site):
    team, alone = site.event(fee=300), site.event(team=False, fee=200)
    _, student = site.student()
    for path in (f'/event/{team}', f'/event/{team}?fragment=1', f'/forms/register/{team}'):
        assert re.search(r'₹\s?300(<[^>]+>)* per team', _html(student, path)), path
    for path in (f'/event/{alone}', f'/forms/register/{alone}'):
        assert 'per team' not in _html(student, path), path


def test_the_form_tells_a_visitor_with_an_account_to_sign_in_first(site):
    event = site.event(team=False)
    hint = _part(_html(site.app.test_client(), f'/forms/register/{event}'), 'data-sign-in-first')
    assert f'href="/login?next=/forms/register/{event}"' in hint
    assert 'data-sign-in-first' not in _html(site.student()[1], f'/forms/register/{event}')


# ── The ticket ───────────────────────────────────────────────────────────────

def test_a_members_ticket_says_it_is_theirs_and_when_to_come(site):
    event = site.event()
    mate, client = site.student('Ravi Mate')
    _, lead, rid, _ = site.team(event)
    reg = site.db.collection('registrations').document(rid)
    reg.update({'members': [*reg.get().to_dict()['members'], {'role': 'Member', 'name': 'Ravi', 'email': mate}]})
    mine, leads = _html(client, f'/ticket/{rid}'), _html(lead, f'/ticket/{rid}')
    assert 'This is your ticket too' in mine and 'data-member-ticket' not in leads
    assert re.search(r'data-start-time>10:00<', mine)
    assert mine.index('QR Code') < mine.index('members-title">Team members')


def test_a_friend_can_open_what_the_ticket_shares(site):
    event = site.event()
    _, lead, rid, _ = site.team(event)
    for path in (f'/ticket/{rid}', f'/participant/badge/{rid}'):
        page = _html(lead, path)
        shared = set(re.findall(r'class="shr-btn[^>]*data-url="([^"]+)"', page))
        assert len(shared) == 1 and shared.pop().endswith(f'/event/{event}'), path
    assert site.app.test_client().get(f'/event/{event}').status_code == 200


def test_the_back_of_the_ticket_is_a_named_button_and_comes_into_view(site, browser):
    from tests.headless import live_server, until
    event = site.event()
    email, _, rid, _ = site.team(event)
    with live_server(site.app) as server:
        context = browser.new_context(viewport=PHONE)
        _routes(context, server.url)
        page = context.new_page()
        _login_in_browser(page, server.url, email, 'Student')
        page.goto(f'{server.url}/ticket/{rid}')
        page.get_by_role('button', name='What to bring').click()
        until(page, "document.getElementById('ticket-card').classList.contains('flipped')"
                    " && document.getElementById('ticket-card').getBoundingClientRect().top >= -1")
        page.get_by_role('button', name='Back to my ticket').click()
        until(page, "!document.getElementById('ticket-card').classList.contains('flipped')")
        page.emulate_media(media='print')
        assert not page.locator('.flip-words').first.is_visible()
        context.close()


def test_the_official_certificate_is_the_big_button(real_app):
    app, _ = real_app
    from flask import render_template
    event = {'title': 'Tech Talk', 'date': '2026-12-01'}
    with app.test_request_context('/'):
        page = render_template('participant/certificate.html', student_name='Asha', event=event, certificate_number='SE-1')
        without = render_template('participant/certificate.html', student_name='Asha', event=event)
    assert re.search(r'<a class="print-btn" href="/certificates/c/SE-1/pdf"', page) and 'Print this page' in page
    assert re.search(r'data-url="[^"]+/verify/SE-1"', page)                    # a page anybody can open
    assert '<button class="print-btn"' in without and '/pdf"' not in without


# ── My events and the profile ────────────────────────────────────────────────

def test_the_calendar_buttons_have_words(site):
    event = site.event(team=False)
    _, lead, _, _ = site.team(event)
    page = _html(lead, '/participant/my_events')
    assert re.search(r'fa-google" aria-hidden="true"></i> Calendar\s*<', page)
    assert re.search(r'fa-calendar-plus" aria-hidden="true"></i> Other calendar\s*<', page)


def test_the_profile_says_the_password_rule_before_it_is_broken(site):
    page = _html(site.student()[1], '/profile/')
    assert 'At least 8 characters, with at least one number.' in page and 'minlength="8"' in page
    assert 'TOTP' not in page


def test_the_latest_past_event_comes_first(site):
    _, client = (person := site.student())
    for days in (40, 5, 20):
        day = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
        event = site.event(team=False)
        site.db.collection('events').document(event).update({'date': day, 'status': 'completed', 'title': f'Past {days}'})
        site.db.collection('registrations').document(_unique('REG')).set({
            'event_id': event, 'event_title': f'Past {days}', 'event_date': day, 'lead_email': person[0],
            'lead_name': 'Asha', 'team_name': 'Individual', 'status': 'Confirmed', 'payment_status': 'Free'})
    page = _html(client, '/participant/dashboard').split('Past events')[-1]
    assert page.index('Past 5<') < page.index('Past 20<') < page.index('Past 40<')


def test_a_past_event_leads_to_its_results(site):
    event = site.event(team=False)
    doc = site.db.collection('events').document(event)
    _, student = site.student()
    assert 'data-see-results' not in _html(student, f'/event/{event}')
    doc.update({'status': 'completed', 'results_published': True})
    page = _html(student, f'/event/{event}')
    assert re.search(rf'href="/results/{event}" data-see-results', page)
    assert student.get(f'/results/{event}').status_code == 200


# ── A hackathon ──────────────────────────────────────────────────────────────

FIELDS = [('Project title', 'text', True), ('Approach', 'textarea', True), ('Presentation', 'pdf', True)]


def test_a_submission_sent_back_keeps_what_was_typed(hack):
    event = hack['event']()
    hack['form'](event, fields=FIELDS)
    team = hack['team'](event)
    answer = hack['submit'](team, event, Project_title='AquaSense', Approach='Sensors & "alerts"', Presentation=b'not a pdf')
    page = _html(team['client'], answer.headers['Location'].split('#')[0])
    assert 'value="AquaSense"' in page and 'Sensors &amp; &#34;alerts&#34;' in page
    assert 'Everything you typed is still here' in page and hack['sub'](team) == {}

    # A good file beside a missing answer isn't kept, and the page says so
    answer = hack['submit'](team, event, Project_title='', Approach='Again', Presentation=_hackathon.PDF)
    page = _html(team['client'], answer.headers['Location'].split('#')[0])
    assert 'Choose your file again' in page and 'Again' in page
    assert 'Again' not in _html(team['client'], f'/hackathon/{event}')         # shown once, then the saved one

    hack['submit'](team, event, Project_title='AquaSense', Approach='Final', Presentation=_hackathon.PDF)
    assert hack['sub'](team)['project_title'] == 'AquaSense'


def test_the_form_is_one_tap_from_the_top_and_the_lead_is_listed_once(hack):
    event = hack['event']()
    team = hack['team'](event)
    reg = hack['db'].collection('registrations').document(team['reg_id'])
    reg.update({'members': [{'role': 'Lead', 'name': 'Alpha Lead', 'email': team['lead']},
                            {'role': 'Member', 'name': 'Second Person', 'email': 'second@test.edu'}]})
    page = _html(team['client'], f'/hackathon/{event}')
    assert 'Go to the submission form' not in page                             # there is none yet
    people = page[page.index('id="teamHead"'):].split('</section>')[0]
    assert people.count('Alpha Lead') == 1 and people.count('Second Person') == 1
    hack['form'](event, fields=FIELDS)
    page = _html(team['client'], f'/hackathon/{event}')
    assert re.search(r'href="#submission">Go to the submission form<', page) and 'id="submission"' in page


def test_a_finished_hackathon_promises_nothing_more(hack):
    event = hack['event']()
    team = hack['team'](event)
    assert 'Coming soon' in _html(team['client'], f'/hackathon/{event}')
    hack['db'].collection('events').document(event).update({'results_published': True, 'status': 'completed'})
    page = _html(team['client'], f'/hackathon/{event}')
    for promise in ('Coming soon', "haven't been released yet", 'The form will appear here', "form isn't open yet"):
        assert promise not in page, promise


def test_news_does_not_empty_a_half_written_submission(hack, browser):
    from tests.headless import live_server
    event = hack['event']()
    hack['form'](event, fields=FIELDS)
    team = hack['team'](event)
    with live_server(hack['app']) as server:
        context = browser.new_context(viewport=PHONE)
        _routes(context, server.url)
        page = context.new_page()
        page.clock.install()
        _login_in_browser(page, server.url, team['lead'], 'Student')
        page.goto(f'{server.url}/hackathon/{event}')
        title = page.locator('#submission input[type=text]').first
        title.fill('AquaSense')
        title.blur()                                    # reading the statement again, not typing
        hack['problem'](event, 'Something new')
        page.clock.fast_forward(61_000)
        page.locator('#hkNews').wait_for(state='visible')
        assert title.input_value() == 'AquaSense'
        page.locator('#hkReload').click()
        page.locator('text=Something new').first.wait_for()
        assert not page.locator('#hkNews').is_visible()

        hack['problem'](event, 'One more')              # nothing typed: it comes by itself, as before
        page.clock.fast_forward(61_000)
        page.locator('text=One more').first.wait_for()
        context.close()
