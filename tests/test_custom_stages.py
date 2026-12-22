"""
tests/test_custom_stages.py — UPG-584: a custom event the SPOC names and shapes.

The SPOC types what they call the event ("Treasure hunt") and lists its stages
with a date each. The name and the stages show on the event page, the
student's pages and the console, the stage the event is at is marked from the
dates, and an event with no tools ticked still runs from registration to
certificate.
"""
import datetime
import json
import re

import pytest

import services_certificates as certs
import services_event_stages as event_stages
import services_hackathon as hk
import services_signatories
import utils_email
from services_event_types import TYPES, form_values, parse_form, shown_kind, type_label
from tests.test_certificate_types import _signature
from tests.test_event_tools import _dashboard, portal  # noqa: F401  (fixture)
from tests.test_every_event_type_journey import _filled
from tests.test_integration_flow import _login, _unique, _user

KIND = 'Treasure hunt'


def _day(n):
    return (event_stages._now().date() + datetime.timedelta(days=n)).isoformat()


def _stages(*rows):
    return json.dumps([{'name': n, 'date': _day(d), 'time': t} for n, d, t in rows])


PLAN = [('Clues released', -3, ''), ('City round', -1, '00:00'), ('Final dig', 6, '16:00')]


def _shown(page):
    """[(name, state)] of the event's own stages on a page, in order."""
    return [(re.search(r'ev-stage__name">([^<]+)<', li).group(1), state) for state, li in
            re.findall(r'<li class="[^"]*" data-event-stage="(\w+)"(.*?)</li>', page, re.S)]


@pytest.fixture
def hunt(portal):  # noqa: F811
    p = portal

    def make(tools=(), name=KIND, plan=PLAN, **extra):
        return p['event']('custom', None, tools_set='1', tools=list(tools), kind_name=name,
                          stages_json=_stages(*plan), **extra)
    return dict(p, make=make)


# ── Criterion 1: the SPOC's own name for the kind ───────────────────────────

def test_the_spocs_name_for_the_kind_shows_everywhere(hunt):
    p = hunt
    event_id = p['make'](['problems', 'submissions'])
    student = p['student'](event_id)
    anyone = p['app'].test_client()
    pages = {
        'event page': anyone.get(f'/event/{event_id}'), 'event popup': anyone.get(f'/event/{event_id}?fragment=1'),
        'dashboard': student.get('/participant/dashboard'), 'team page': student.get(f'/hackathon/{event_id}'),
        'review': p['client'].get(f'/spoc/event/{event_id}/review')}
    for where, resp in pages.items():
        assert resp.status_code == 200, where
    pages = {where: resp.get_data(as_text=True) for where, resp in pages.items()}
    pages['console'] = p['console'](event_id)
    for where, page in pages.items():
        assert KIND in page, where
        assert 'Custom event' not in page, where
        assert not re.search(r'hackathon page|>Hackathon<', page, re.I), where
    assert f'— {KIND} |' in pages['team page']


def test_the_name_shows_in_the_public_lists(hunt):
    import routes_categories
    import services_tech
    p = hunt
    event_id = p['make'](category='Technical')
    assert next(e for e in services_tech.listing(p['db']) if e['id'] == event_id)['kind'] == KIND
    culture = p['make'](category='Cultural')
    listed = next(e for e in routes_categories.listing('Cultural') if e['id'] == culture)
    assert listed['kind'] == KIND


def test_a_custom_event_with_no_name_is_never_called_custom_or_hackathon(hunt):
    p = hunt
    event_id = p['make'](['problems', 'submissions'], name='')
    page = p['app'].test_client().get(f'/event/{event_id}').get_data(as_text=True)
    assert 'data-event-kind' not in page and 'Custom event' not in page
    team = p['student'](event_id).get(f'/hackathon/{event_id}').get_data(as_text=True)
    assert '— Team page |' in team


def test_other_kinds_keep_their_own_name(hunt):
    ev = {'event_type': 'hackathon', 'kind_name': KIND, 'plan': [{'name': 'A', 'date': _day(1)}]}
    assert type_label(ev) == shown_kind(ev) == TYPES['hackathon']['name']
    assert event_stages.stages(ev) == []
    data, _errors, _w = parse_form(hunt['form']('workshop', None, kind_name=KIND, stages_json=_stages(*PLAN)))
    assert 'kind_name' not in data and 'plan' not in data


def test_messages_say_team_page_unless_the_event_is_a_hackathon(hunt, monkeypatch):
    p = hunt
    event_id = p['make'](['problems', 'submissions'])
    ev = p['ev'](event_id)
    assert hk.page_name(ev) == 'team page' and hk.page_name({'event_type': 'hackathon'}) == 'hackathon page'
    p['db'].collection('events').document(event_id).update({'participant_emails': 'portal'})
    note = utils_email._instructions_block(hk.registration_instructions(p['ev'](event_id), event_id))
    assert 'Check your team page regularly' in note and 'hackathon page' not in note
    manage = p['client'].get(f'/spoc/hackathon/{event_id}').get_data(as_text=True)
    assert 'team page' in manage and 'hackathon page' not in manage
    mails = []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html, *a, **k: mails.append(html) or True)
    utils_email.send_hackathon_result_email('a@b.edu', 'Asha', 'Hunt', 'Alpha', 'Winner', 1, None, '/x',
                                            page_name=hk.page_name(ev))
    assert 'Open the team page' in mails[0] and 'hackathon' not in mails[0].lower()


# ── Criterion 2: the stages, in order, the current one marked ───────────────

def test_the_stages_show_in_order_with_the_current_one_marked(hunt):
    p = hunt
    event_id = p['make'](['submissions'])
    expected = [('Clues released', 'done'), ('City round', 'current'), ('Final dig', 'upcoming')]
    student = p['student'](event_id)
    pages = {
        'event page': p['app'].test_client().get(f'/event/{event_id}').get_data(as_text=True),
        'team page': student.get(f'/hackathon/{event_id}').get_data(as_text=True),
        'review': p['client'].get(f'/spoc/event/{event_id}/review').get_data(as_text=True),
        'console': p['console'](event_id)}
    for where, page in pages.items():
        assert _shown(page) == expected, where
        own = page[page.index('data-event-stages'):]
        assert own[:own.index('</ol>')].count('aria-current="step"') == 1, where
    line = re.search(r'data-event-stage-line>.*?class="ev-line__text">(.*?)</span>', _dashboard(student), re.S).group(1)
    line = ' '.join(re.sub(r'<[^>]+>', '', line).split())
    assert line.startswith('Now: City round · Next: Final dig,') and line.endswith('16:00')


def test_the_stages_can_be_renamed_reordered_and_removed(hunt):
    p = hunt
    event_id = p['make']()
    url = f'/spoc/event/{event_id}/setup'
    saved = json.loads(form_values(p['ev'](event_id))['stages_json'])
    ids = {s['name']: s['id'] for s in saved}
    page = p['client'].get(url).get_data(as_text=True)
    assert 'name="stages_json"' in page and 'Clues released' in page and f'value="{KIND}"' in page
    clues, city, final = saved
    changed = [dict(final, date=_day(-2)), dict(city, name='Campus round')]   # Final dig first, one gone, one renamed
    keep = {k: v for k, v in form_values(p['ev'](event_id)).items() if isinstance(v, str)}
    resp = p['client'].post(url, data=dict(p['form']('custom', None), title=keep['title'], tools_set='1',
                                           kind_name='Campus hunt', stages_json=json.dumps(changed)))
    assert resp.status_code == 302, resp.get_data(as_text=True)[:300]
    ev = p['ev'](event_id)
    assert [(s['name'], s['id']) for s in ev['plan']] == [('Final dig', ids['Final dig']),
                                                         ('Campus round', ids['City round'])]
    page = p['app'].test_client().get(f'/event/{event_id}').get_data(as_text=True)
    assert _shown(page) == [('Final dig', 'done'), ('Campus round', 'current')] and 'Campus hunt' in page
    assert 'Clues released' not in page
    p['client'].post(url, data=dict(p['form']('custom', None), title=keep['title'], tools_set='1',
                                    kind_name='', stages_json='[]'))
    page = p['app'].test_client().get(f'/event/{event_id}').get_data(as_text=True)
    assert 'data-event-stages' not in page and 'data-event-kind' not in page


@pytest.mark.parametrize('rows, said', [
    ([{'name': '', 'date': _day(1)}], 'Give every stage a name.'),
    ([{'name': 'Final'}], 'Choose a date for the stage "Final".'),
    ([{'name': 'Final', 'date': _day(4)}, {'name': 'Start', 'date': _day(1)}], 'dated before "Final"'),
    ([{'name': 'Final', 'date': _day(4), 'time': '25:00'}], 'should look like 14:30'),
    ([{'name': f'S{i}', 'date': _day(1)} for i in range(16)], 'at most 15 stages'),
    ({'not': 'a list'}, "couldn't be read"),
])
def test_a_wrong_stage_is_named_and_what_was_typed_stays(hunt, rows, said):
    resp = hunt['client'].post('/spoc/create_event', data=hunt['form']('custom', None, kind_name=KIND,
                                                                       stages_json=json.dumps(rows)))
    page = resp.get_data(as_text=True).replace('&#34;', '"').replace('&#39;', "'")
    assert resp.status_code == 400 and said in page
    assert f'value="{KIND}"' in page and json.dumps(rows) in page


@pytest.mark.parametrize('status, states', [
    ('registration_open', ['done', 'current', 'upcoming']), ('completed', ['done'] * 3),
    ('certified', ['done'] * 3), ('cancelled', ['done', 'done', 'upcoming'])])
def test_a_finished_or_cancelled_event_has_no_current_stage(status, states):
    ev = {'event_type': 'custom', 'status': status, 'plan': json.loads(_stages(*PLAN))}
    assert [s['state'] for s in event_stages.stages(ev)] == states


def test_a_stage_begins_at_its_time_in_india():
    ev = {'event_type': 'custom', 'plan': [{'name': 'A', 'date': '2027-01-10', 'time': ''},
                                           {'name': 'B', 'date': '2027-01-10', 'time': '16:00'}]}

    def names(utc):
        now, then = event_stages.current(ev, datetime.datetime.fromisoformat(utc))
        return (now or {}).get('name'), (then or {}).get('name')
    assert names('2027-01-09T18:29:00+00:00') == (None, 'A')
    assert names('2027-01-09T18:31:00+00:00') == ('A', 'B')
    assert names('2027-01-10T10:29:00+00:00') == ('A', 'B')
    assert names('2027-01-10T10:30:00+00:00') == ('B', None)


def test_the_team_page_reloads_itself_when_a_stage_begins():
    ev = {'event_type': 'custom', 'id': 'e', 'plan': [{'name': 'A', 'date': '2027-01-10'}]}
    before, after = (datetime.datetime.fromisoformat(f'2027-01-{d}T12:00:00+00:00') for d in ('09', '11'))
    assert hk.page_version(ev, {}, None, before) != hk.page_version(ev, {}, None, after)


def test_the_spoc_builds_the_stages_in_a_browser_on_a_phone(hunt):
    """In Chromium at 390px: the name and stages are asked only for a custom
    event; rows are added, moved and removed; a gap is named; the event saves."""
    from tests import headless
    p = hunt
    cookie = p['client'].get_cookie('session')
    p_wright, browser = headless.chromium()
    try:
        with headless.live_server(p['app']) as server:
            context = browser.new_context(viewport={'width': 390, 'height': 844})
            context.add_cookies([{'name': 'session', 'value': cookie.value, 'url': server.url}])
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            event_id = p['make'](plan=[('One', 1, ''), ('Two', 2, '')])
            page.goto(f'{server.url}/spoc/event/{event_id}/setup#step-3', wait_until='load')
            assert page.locator('#stages').is_visible() and page.locator('[data-stage-row]').count() == 2
            page.click('#stage-add')
            row = page.locator('[data-stage-row="3"]')
            row.locator('input[type=text], input:not([type])').first.fill('Three')
            next_step = page.locator('#wz-next:visible, [data-next]:visible').first
            next_step.click()
            assert page.locator('#stages').is_visible()      # no date yet: the step doesn't pass
            row.locator('input[type=date]').fill(_day(3))
            page.click('[aria-label="Move stage 3 up"]')
            next_step.click()
            assert page.locator('#stages').is_visible()      # Two is now dated before Three
            page.click('[aria-label="Move stage 2 down"]')
            page.click('[aria-label="Remove stage 1"]')
            assert page.evaluate('() => document.documentElement.scrollWidth') <= 390
            kept = json.loads(page.input_value('#stages-json'))
            assert [s['name'] for s in kept] == ['Two', 'Three']
            page.goto(f'{server.url}/spoc/create_event', wait_until='load')
            page.evaluate("() => document.querySelector('input[name=event_type][value=custom]').click()")
            assert page.locator('#f-kind-name').is_visible()
            page.evaluate("() => document.querySelector('input[name=event_type][value=workshop]').click()")
            assert not page.locator('#f-kind-name').is_visible()
            assert not errors, errors
    finally:
        browser.close()
        p_wright.stop()


# ── Criterion 3: nothing ticked, from registration to certificate ───────────

def test_with_no_tools_ticked_people_register_check_in_and_get_certificates(hunt, tmp_path, monkeypatch):
    monkeypatch.setenv('PRIVATE_STORAGE_DIR', str(tmp_path / 'private'))
    monkeypatch.setenv('TASK_INLINE_TIMEOUT', '600')      # the "background" run finishes inside the request
    p = hunt
    event_id = p['make'](plan=[('Doors open', 0, '')])
    assert p['ev'](event_id)['tools'] == []
    email = f"{_unique('hunter')}@test.edu"
    _user(p['db'], email, 'Student', name='Asha Rao')
    student = _login(p['app'], email, 'Student')
    form = student.get(f'/forms/register/{event_id}')
    assert form.status_code == 200
    student.post(f'/forms/submit/{event_id}', data=_filled(form.get_data(as_text=True), email))
    reg = next(p['db'].collection('registrations').where('event_id', '==', event_id).stream())
    assert reg.to_dict()['lead_email'] == email

    today = _day(0)   # the gate opens on the event's day
    p['db'].collection('events').document(event_id).update({'date': today, 'end_date': today})
    assert p['client'].post(f'/spoc/api/checkin/{event_id}/{reg.id}', json={'round': 1}).status_code == 200
    ref = p['db'].collection('registrations').document(reg.id)
    assert ref.get().to_dict()['attendance'] == 'Present'

    p['db'].collection('events').document(event_id).update({'status': 'completed'})
    services_signatories.add(p['db'], event_id, name='Dr. A. Kumar', title='Principal', image=_signature(), actor='spoc')
    p['client'].post(f'/certificates/events/{event_id}/issue', data={'which': 'participation'})
    assert [c['name'] for c in certs.for_event(event_id)] == ['Asha Rao']
    assert p['ev'](event_id)['title'] in student.get('/certificates/mine').get_data(as_text=True)
