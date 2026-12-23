"""
tests/test_faculty_programme_form.py — UPG-711: the form of a new faculty
development programme asks for the department instead of a USN, a laptop and a
GitHub page. Designation and institution are asked by the registration page
itself, for faculty and external people (UPG-12). A programme made before keeps
the form it has.
"""
import re

from services_event_types import TYPES, apply_preset, suggested_questions
from tests.headless import chromium, live_server
from tests.test_event_creation import _create, _event_id, _form, spoc  # noqa: F401
from tests.test_integration_flow import _login, _unique, _user

GONE = ('usn', 'laptop', 'github', 'roll number')


def _named(form_html):
    """The names of the boxes on a registration page, and all its labels in one line."""
    names = set(re.findall(r'<(?:input|select|textarea)[^>]*\bname="([^"]+)"', form_html))
    labels = ' | '.join(re.sub(r'<[^>]+>', '', m) for m in re.findall(r'<label.*?</label>', form_html, re.S)).lower()
    return names, labels


def _registration_page(s, event_id):
    s['db'].collection('events').document(event_id).update({'status': 'registration_open'})
    lecturer = f"{_unique('lecturer')}@test.edu"
    _user(s['db'], lecturer, 'Student', name='Dr Asha Rao')
    resp = _login(s['app'], lecturer, 'Student').get(f'/forms/register/{event_id}')
    assert resp.status_code == 200, resp.headers.get('Location')
    return resp.get_data(as_text=True)


def test_a_new_faculty_programme_asks_for_the_department_and_none_of_the_three(spoc):  # noqa: F811
    event_id = _event_id(_create(spoc['client'], _form('fdp', _unique('FDP on teaching'))))
    names, labels = _named(_registration_page(spoc, event_id))
    assert {'designation', 'institution'} <= names and 'department' in labels
    assert [word for word in GONE if word in labels] == []
    asked = [f['id'] for f in apply_preset({}, TYPES['fdp'])]
    assert asked[:3] == ['full_name', 'email', 'phone'] and asked.count('department') == 1
    assert not {'designation', 'institution'} & set(asked), 'the page asks these itself; not twice'
    offered = ' '.join(q['label'] for q in suggested_questions(TYPES['fdp'])).lower()
    assert 'department' in offered and [word for word in GONE if word in offered] == []


def test_a_programme_made_before_and_a_workshop_keep_their_form(spoc):  # noqa: F811
    old = _event_id(_create(spoc['client'], _form('fdp', _unique('FDP from before'))))
    questions = apply_preset({}, TYPES['workshop'])
    spoc['db'].collection('event_forms').document(old).update({'fields': questions})
    spoc['db'].collection('events').document(old).update({'form_chosen': False})      # as they were saved then
    for event_id in (old, _event_id(_create(spoc['client'], _form('workshop', _unique('Workshop'))))):
        _, labels = _named(_registration_page(spoc, event_id))
        assert [word for word in GONE if word not in labels] == []


def test_the_wizards_list_of_questions_follows_the_kind(spoc):  # noqa: F811
    play, browser = chromium()
    try:
        with live_server(spoc['app']) as server:
            context = browser.new_context(viewport={'width': 360, 'height': 640})
            cookie = spoc['client'].get_cookie('session')
            context.add_cookies([{'name': 'session', 'value': cookie.value, 'url': server.url}])
            page = context.new_page()

            def rows():
                return page.locator('#field-rows [data-question]').evaluate_all('all => all.map(r => r.dataset.question)')

            def choose(kind):
                page.locator(f'input[name="event_type"][value="{kind}"]').evaluate('box => box.click()')

            page.goto(f'{server.url}/spoc/create_event?type=fdp')
            page.locator('#field-rows [data-question]').first.wait_for(state='attached')
            assert rows() == ['phone', 'department']
            chips = page.locator('[data-suggest]').evaluate_all('all => all.map(b => b.dataset.suggest)')
            assert not {'laptop_os', 'github_or_portfolio'} & set(chips)
            choose('workshop')
            assert rows() == ['phone', 'usn']
            choose('fdp')
            assert rows() == ['phone', 'department']
            # a list the SPOC has changed is theirs: another kind leaves it alone
            page.locator('[data-question="phone"] [aria-label="Remove question"]').evaluate('b => b.click()')
            choose('workshop')
            assert rows() == ['department']
    finally:
        browser.close()
        play.stop()
