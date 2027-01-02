"""
tests/test_signup_filled_in.py — UPG-777: a signed-in person doesn't type again
what the portal already knows. The sign-up form has their own name, email,
phone and USN; a visitor's form, and one for somebody else, start empty. On a
phone the first question is on the first screen.
"""
import datetime
import re

import pytest

from tests.headless import chromium, live_server
from tests.test_integration_flow import _login, _unique, _user
from tests.test_phone_journey import PHONE, _login_in_browser, _routes

FIELDS = [
    {'id': 'full_name', 'type': 'text', 'label': 'Full Name', 'required': True},
    {'id': 'email', 'type': 'email', 'label': 'Email Address', 'required': True},
    {'id': 'f_mob001', 'type': 'tel', 'label': 'Phone Number', 'required': True},       # added by hand
    {'id': 'f_usn001', 'type': 'text', 'label': 'USN'},
    {'id': 'f_par001', 'type': 'tel', 'label': "Parent's phone number"},                # somebody else's
    {'id': 'f_idea01', 'type': 'text', 'label': 'Project idea'},
]


@pytest.fixture
def signup(real_app):
    app, db = real_app
    student, spoc = f"{_unique('fill')}@test.edu", f"{_unique('fillspoc')}@test.edu"
    _user(db, student, 'Student', 'Meera Reddy')
    _user(db, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=9)).isoformat()

    def event(fields=FIELDS, **more):
        title = _unique('Fill')
        db.collection('events').document(title).set(dict({
            'title': title, 'category': 'Technical', 'status': 'registration_open', 'date': day, 'venue': 'Hall 2',
            'spoc_id': spoc, 'created_by': spoc, 'form_chosen': True, 'limits': {'max_participants': 50}}, **more))
        event_id = next(e.id for e in db.collection('events').where('title', '==', title).stream())
        db.collection('event_forms').document(event_id).set({'event_id': event_id, 'fields': fields})
        return event_id

    return {'app': app, 'db': db, 'student': student, 'spoc': spoc, 'event': event,
            'client': _login(app, student, 'Student'), 'account': db.collection('users').document(student)}


def _boxes(client, event_id, query=''):
    """{name: (what is filled in, whether it can't be changed)} for each box, and the page."""
    resp = client.get(f'/forms/register/{event_id}{query}')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    out = {}
    for tag in re.findall(r'<input[^>]*class="form-control"[^>]*>', html, re.S):
        value = re.search(r'\bvalue="([^"]*)"', tag)
        out[re.search(r'\bname="([^"]+)"', tag)[1]] = (value[1] if value else '', ' readonly' in tag)
    return out, html


def test_a_signed_in_students_own_details_are_filled_in(signup):
    signup['account'].update({'phone': '9876543210', 'usn': '1SN22CS001'})
    boxes, html = _boxes(signup['client'], signup['event']())
    assert boxes['full_name'] == ('Meera Reddy', False)
    assert boxes['email'] == (signup['student'], True)           # they always register as their own account
    assert boxes['f_mob001'] == ('9876543210', False) and boxes['f_usn001'] == ('1SN22CS001', False)
    assert boxes['f_par001'] == ('', False) and boxes['f_idea01'] == ('', False)   # not theirs, or not known
    assert 'Filled in from your account' in html and 'You are signed in with this email' in html


def test_what_the_account_lacks_comes_from_the_latest_registration(signup):
    regs = signup['db'].collection('registrations')
    for when, phone, usn in (('2026-10-01 10:00:00', '9000000001', '1SN22CS009'), ('2026-11-01 10:00:00', '9000000002', '')):
        regs.document(_unique('REG')).set({
            'event_id': signup['event'](), 'lead_email': signup['student'], 'lead_name': 'Meera Reddy',
            'lead_phone': phone, 'lead_usn': usn, 'status': 'confirmed', 'registered_at': when})
    boxes, _ = _boxes(signup['client'], signup['event']())
    assert boxes['f_mob001'][0] == '9000000002' and boxes['f_usn001'][0] == '1SN22CS009'


def test_a_number_the_form_would_refuse_is_not_filled_in(signup):
    signup['account'].update({'phone': '+91 80 2837 2800'})
    assert _boxes(signup['client'], signup['event']())[0]['f_mob001'][0] == ''


def test_a_visitors_form_and_one_for_somebody_else_start_empty(signup):
    event_id = signup['event']()
    boxes, html = _boxes(signup['app'].test_client(), event_id)
    assert set(boxes.values()) == {('', False)} and 'Filled in from your account' not in html
    boxes, html = _boxes(_login(signup['app'], signup['spoc'], 'ClubSPOC'), event_id, '?add=team')
    assert set(boxes.values()) == {('', False)} and 'Filled in from your account' not in html


def test_a_form_sent_back_keeps_what_was_typed_and_the_filled_in_one_registers(signup):
    signup['account'].update({'phone': '9876543210', 'usn': '1SN22CS001'})
    client, event_id = signup['client'], signup['event']()
    filled = {name: value for name, (value, _) in _boxes(client, event_id)[0].items()}
    client.post(f'/forms/submit/{event_id}', data=dict(filled, full_name='Meera R', f_mob001='', privacy_consent='yes'))
    boxes, _ = _boxes(client, event_id)
    assert boxes['full_name'][0] == 'Meera R' and boxes['f_mob001'][0] == ''

    resp = client.post(f'/forms/submit/{event_id}', data=dict(filled, privacy_consent='yes'))
    assert resp.status_code == 302 and '/forms/register/' not in resp.headers['Location']
    reg = next(iter(signup['db'].collection('registrations').where('event_id', '==', event_id).stream())).to_dict()
    assert (reg['lead_email'], reg['lead_name'], reg['lead_phone']) == (signup['student'], 'Meera Reddy', '9876543210')


def test_a_faculty_members_kind_and_affiliation_are_filled_in(signup):
    signup['account'].update({'participant_type': 'faculty', 'designation': 'Assistant Professor', 'institution': 'SNPSU'})
    boxes, html = _boxes(signup['client'], signup['event'](allowed_participants=['student', 'faculty']))
    assert boxes['designation'][0] == 'Assistant Professor' and boxes['institution'][0] == 'SNPSU'
    assert re.search(r'name="participant_type" value="faculty"[^>]*checked', html)


@pytest.mark.parametrize('lang, words', [('hi', 'आपके खाते से भरा गया है'), ('kn', 'ನಿಮ್ಮ ಖಾತೆಯಿಂದ ತುಂಬಲಾಗಿದೆ')])
def test_the_words_are_in_each_language(lang, words):
    from i18n import TRANSLATIONS
    assert words in TRANSLATIONS[lang]['reg_own_hint'] and TRANSLATIONS[lang]['reg_email_own'] != TRANSLATIONS['en']['reg_email_own']


def test_on_a_phone_the_first_question_is_on_the_first_screen_and_register_is_wide(signup):
    event_id = signup['event'](entry_fee=100, upi={'vpa': 'club@oksbi', 'payee': 'Club'}, reg_deadline=(datetime.date.today() + datetime.timedelta(days=8)).isoformat())
    p, browser = chromium()
    try:
        with live_server(signup['app']) as server:
            context = browser.new_context(viewport=PHONE)
            _routes(context, server.url)
            page = context.new_page()
            page.goto(f'{server.url}/event/{event_id}')
            button = page.locator('.reg-bar .btn:visible').bounding_box()
            assert button['width'] >= PHONE['width'] - 40 and button['height'] >= 44, button
            _login_in_browser(page, server.url, signup['student'], 'Student')
            page.goto(f'{server.url}/forms/register/{event_id}')
            name, nav = page.locator('#full_name').bounding_box(), page.locator('.mobile-nav-bar').bounding_box()
            assert name['y'] + name['height'] <= nav['y'], (name, nav)
            assert page.input_value('#full_name') == 'Meera Reddy'
            assert page.evaluate('document.documentElement.scrollWidth') <= PHONE['width']
    finally:
        browser.close()
        p.stop()
