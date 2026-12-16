"""
tests/test_languages.py — UPG-173: Kannada and Hindi interface.

1. Choosing Kannada shows the registration form's labels in Kannada and keeps
   the choice across pages.
2. Every string key in `en` exists in `kn` and `hi` for the student journey templates.
3. (headless, 375px) The Kannada registration form has no sideways scroll.
"""
import datetime
import os
import re

import pytest

import i18n
from tests.test_integration_flow import _create_event, _login, _unique, _user

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = datetime.date.today().isoformat()


@pytest.fixture
def open_event(real_app):
    flask_app, db = real_app
    spoc_email = f"{_unique('lspoc')}@test.edu"
    _user(db, spoc_email, 'ClubSPOC')
    spoc = _login(flask_app, spoc_email, 'ClubSPOC')
    event_id = _create_event(spoc, db, _unique('Bhasha Habba'), TODAY, fee=0, team=True)
    db.collection('events').document(event_id).update({'status': 'registration_open'})
    return flask_app, db, event_id


def test_choosing_kannada_translates_the_registration_form_and_is_kept(open_event):
    flask_app, db, event_id = open_event
    visitor = flask_app.test_client()
    english = visitor.get(f'/forms/register/{event_id}').get_data(as_text=True)
    assert 'Participant details' in english and 'ಪೂರ್ಣ ಹೆಸರು' not in english
    assert 'href="/lang/kn?next=' in english                       # the switch is on the page
    # pick Kannada from the form: back on the same form, now in Kannada
    resp = visitor.get(f'/lang/kn?next=/forms/register/{event_id}')
    assert resp.status_code == 302 and resp.headers['Location'].endswith(f'/forms/register/{event_id}')
    kannada = visitor.get(f'/forms/register/{event_id}').get_data(as_text=True)
    for key in ('reg_participant_details', 'field_full_name', 'field_email', 'field_phone', 'field_team_name',
                'reg_team', 'reg_declaration', 'reg_submit_free'):
        assert i18n.TRANSLATIONS['kn'][key] in kannada, key
    assert 'Participant details' not in kannada
    # the event's own content stays as the organiser wrote it
    assert 'Bhasha Habba' in kannada
    # kept across pages: the event page and a later visit to the form
    assert i18n.TRANSLATIONS['kn']['register_btn'] in visitor.get(f'/event/{event_id}').get_data(as_text=True)
    assert i18n.TRANSLATIONS['kn']['field_full_name'] in visitor.get(f'/forms/register/{event_id}').get_data(as_text=True)
    # and kept by the cookie in a new session (a browser that comes back)
    cookie = resp.headers.get('Set-Cookie', '')
    assert 'locale=kn' in cookie and 'HttpOnly' in cookie
    fresh = flask_app.test_client()
    fresh.set_cookie('locale', 'kn')
    assert i18n.TRANSLATIONS['kn']['reg_participant_details'] in fresh.get(f'/forms/register/{event_id}').get_data(as_text=True)
    # Hindi too, and back to English
    visitor.get('/lang/hi?next=/')
    assert i18n.TRANSLATIONS['hi']['reg_participant_details'] in visitor.get(f'/forms/register/{event_id}').get_data(as_text=True)
    visitor.get('/lang/en?next=/')
    assert 'Participant details' in visitor.get(f'/forms/register/{event_id}').get_data(as_text=True)
    # the switch never sends anyone off the site, and an unknown language changes nothing
    assert visitor.get('/lang/kn?next=https://evil.example/').headers['Location'].endswith('/')
    assert visitor.get('/lang/kn?next=//evil.example/').headers['Location'] in ('/', 'http://localhost/')
    visitor.get('/lang/xx?next=/')
    assert i18n.TRANSLATIONS['kn']['field_full_name'] in visitor.get(f'/forms/register/{event_id}').get_data(as_text=True)


def test_an_organisers_own_label_is_not_replaced():
    assert i18n.field_label({'id': 'full_name', 'label': 'Full Name'}, 'kn') == i18n.TRANSLATIONS['kn']['field_full_name']
    assert i18n.field_label({'id': 'full_name', 'label': 'Name on the certificate'}, 'kn') == 'Name on the certificate'
    assert i18n.field_label({'id': 'q7', 'label': 'Favourite raga'}, 'hi') == 'Favourite raga'


def test_every_student_journey_key_exists_in_every_language():
    used = set()
    for name in i18n.STUDENT_JOURNEY_TEMPLATES:
        with open(os.path.join(ROOT, 'templates', name), encoding='utf-8') as fh:
            used |= set(re.findall(r"_t\('([a-z0-9_]+)'\)", fh.read()))
    used |= set(i18n.CORE_FIELD_KEYS.values())
    assert len(used) > 30
    for lang in ('en', 'kn', 'hi'):
        missing = sorted(k for k in used if k not in i18n.TRANSLATIONS[lang])
        assert not missing, f'{lang} lacks {missing}'
    # and nothing left untranslated: a Kannada or Hindi string isn't the English one
    for lang in ('kn', 'hi'):
        same = sorted(k for k in used if i18n.TRANSLATIONS[lang][k] == i18n.TRANSLATIONS['en'][k])
        assert not same, f'{lang} still English for {same}'
    assert set(i18n.SUPPORTED_LOCALES) >= {'en', 'kn', 'hi'}


def test_the_kannada_registration_form_has_no_sideways_scroll_at_375px(open_event):
    from tests.headless import chromium, live_server
    from tests.test_phone_journey import PHONE, _routes
    flask_app, db, event_id = open_event
    p, browser = chromium()
    try:
        with live_server(flask_app) as server:
            ctx = browser.new_context(viewport=PHONE)
            _routes(ctx, server.url)
            page = ctx.new_page()
            page.goto(f'{server.url}/lang/kn?next=/forms/register/{event_id}')
            assert i18n.TRANSLATIONS['kn']['reg_participant_details'] in page.content()
            wide = page.evaluate('() => document.documentElement.scrollWidth')
            assert wide <= PHONE['width'], f'page is {wide}px wide at {PHONE["width"]}px'
            page.goto(f'{server.url}/event/{event_id}')
            assert page.evaluate('() => document.documentElement.scrollWidth') <= PHONE['width']
    finally:
        browser.close()
        p.stop()
