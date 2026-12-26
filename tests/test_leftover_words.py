"""
tests/test_leftover_words.py — UPG-749: five places that said or did something
that wasn't so. The timetable check's heading, what the review page says about
the contact phone, the workshop form's question, a judge's changed remark, and
a fest that could "close registration".
"""
import re

import services_registration_state as rs
from services_workflow import WorkflowEngine
from tests.test_dictated_marks import marking, marking_page  # noqa: F401
from tests.test_event_creation import _create, _day, _event_id, _fest, _form, _get, spoc  # noqa: F401
from tests.test_integration_flow import _unique


def _words(resp):
    page = re.sub(r'<(script|style)\b.*?</\1>', ' ', resp.get_data(as_text=True), flags=re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', page))


def test_the_timetable_check_has_a_plain_heading(spoc):  # noqa: F811
    event_id = _event_id(_create(spoc['client'], _form('quiz', _unique('Clash'))))
    page = _words(spoc['client'].get(f'/spoc/schedule/optimize/{event_id}'))
    assert 'The schedule, in order of time' in page and 'Optimized' not in page


# ── The contact phone ────────────────────────────────────────────────────────

def test_an_emptied_phone_stays_empty_and_the_review_page_says_so(spoc):  # noqa: F811
    s = spoc
    # The box holds the number of the organiser's profile; saved as it is, people see it
    assert 'value="+91 90000 00001"' in s['client'].get('/spoc/create_event?type=quiz').get_data(as_text=True)
    kept = _event_id(_create(s['client'], _form('quiz', _unique('Phone'), contact_phone='+91 90000 00001')))
    assert _get(s['db'], kept)['organizer']['phone'] == '+91 90000 00001'
    assert 'No contact phone' not in _words(s['client'].get(f'/spoc/event/{kept}/review'))
    # Emptied, it isn't put back
    none = _event_id(_create(s['client'], _form('quiz', _unique('No phone'), contact_phone='')))
    assert _get(s['db'], none)['organizer']['phone'] == ''
    assert 'No contact phone: participants see your email, and no number to call.' in _words(s['client'].get(f'/spoc/event/{none}/review'))
    page = s['app'].test_client().get(f'/event/{none}').get_data(as_text=True)
    assert '90000 00001' not in page


def test_a_phone_can_be_taken_off_an_event_later(spoc):  # noqa: F811
    s = spoc
    form = _form('quiz', _unique('Later'), contact_phone='+91 90000 00001', group_link='https://chat.whatsapp.com/abc')
    event_id = _event_id(_create(s['client'], form))
    s['client'].post(f'/spoc/event/{event_id}/setup', data=dict(form, contact_phone=''))
    assert _get(s['db'], event_id)['organizer']['phone'] == ''
    assert 'participants see your email and the group link, and no number to call.' in _words(
        s['client'].get(f'/spoc/event/{event_id}/review'))
    # a form without the box leaves the number alone
    s['db'].collection('events').document(event_id).update({'organizer': dict(_get(s['db'], event_id)['organizer'], phone='+91 1')})
    form.pop('contact_phone')
    s['client'].post(f'/spoc/event/{event_id}/setup', data=form)
    assert _get(s['db'], event_id)['organizer']['phone'] == '+91 1'


# ── The workshop's question ──────────────────────────────────────────────────

def test_the_workshop_and_the_faculty_programme_ask_in_plain_words(spoc):  # noqa: F811
    for kind in ('workshop', 'fdp'):
        page = spoc['client'].get(f'/spoc/create_event?type={kind}').get_data(as_text=True)
        assert 'How well do you know the subject already?' in page and 'Prior Experience with Subject' not in page, kind


# ── The judge's remark ───────────────────────────────────────────────────────

def test_a_changed_remark_shows_at_once(marking_page):  # noqa: F811
    page = marking_page
    card = page.locator('.team-card', has_text='Team Asha')
    said = card.locator('[data-my-remark]')

    def save(button, words):
        card.locator('button', has_text=button).click()
        page.get_by_label('Innovation').fill('8')
        page.get_by_label('Demo').fill('17')
        page.fill('#remarksField', words)
        page.locator('#submitScoreBtn').click()
        page.locator('#scoreModalBody').wait_for(state='hidden')
    assert not said.is_visible()
    save('Score', 'Clear <b>demo</b>')
    assert said.inner_text() == '"Clear <b>demo</b>"'
    save('Edit', 'Clear demo, weak ending')
    assert said.inner_text() == '"Clear demo, weak ending"'
    page.reload(wait_until='load')
    assert said.inner_text() == '"Clear demo, weak ending"'
    save('Edit', ' ')
    assert not said.is_visible()


# ── A fest has no registration to close ──────────────────────────────────────

def test_a_fest_refuses_close_registration_and_can_still_run_and_finish(spoc):  # noqa: F811
    s = spoc
    fest = _fest(s)
    ref = s['db'].collection('events').document(fest)
    ref.update({'status': 'registration_open'})
    resp = s['client'].post(f'/spoc/event/{fest}/transition', data={'target_state': 'registration_closed'},
                            follow_redirects=True)
    assert _get(s['db'], fest)['status'] == 'registration_open'
    assert 'Nobody registers for a fest itself. Close registration on each of its events instead.' in _words(resp)
    event = _get(s['db'], fest)
    assert 'registration_closed' not in WorkflowEngine.get_allowed_transitions(event)
    seen, waiting = set(), ['registration_open']          # every stage it can still reach
    while waiting:
        for state in WorkflowEngine.get_allowed_transitions(event, waiting.pop()):
            if state not in seen | {'cancelled', 'archived'}:
                seen.add(state)
                waiting.append(state)
    assert {'in_progress', 'completed'} <= seen and 'registration_closed' not in seen
    # one closed before can go on; its events, and any other event, still close theirs
    assert 'in_progress' in WorkflowEngine.get_allowed_transitions(dict(event, status='registration_closed'))
    assert rs.state(dict(event, status='registration_closed'))['key'] == rs.PROGRAMME
    inside = _event_id(_create(s['client'], _form('quiz', _unique('Inside'), parent_event_id=fest,
                                                  date=_day(13), end_date=_day(13), reg_deadline=_day(11))))
    s['db'].collection('events').document(inside).update({'status': 'registration_open'})
    s['client'].post(f'/spoc/event/{inside}/transition', data={'target_state': 'registration_closed'})
    assert _get(s['db'], inside)['status'] == 'registration_closed'
