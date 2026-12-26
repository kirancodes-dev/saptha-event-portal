"""
tests/test_stages_of_a_kind.py — BLK-21: some kinds have stages of their own
between registration and the finish ("Put the fixtures live", "Stage
performance"). Moving an event to one took it off the events page, out of the
scanner, the walk-in desk and the judges' list. Each now counts as the
standard state it stands for.
"""
import datetime
import re

import pytest

import services_event_tools as event_tools
import services_templates
import services_workflow as wf
from tests.test_athletics_chess import _ev, meet_event  # noqa: F401
from tests.test_integration_flow import _login, _unique, _user


def _stages(preset):
    return (services_templates.TemplateService.get_template(preset) or {})['workflow_config']['stages']


PRESETS = ('hackathon', 'workshop', 'seminar', 'conference', 'sports', 'cultural', 'webinar')
WALK = [(preset, stage) for preset in PRESETS for stage in _stages(preset)
        if stage not in ('draft', 'published', 'completed', 'certified')]


def _at(d, preset, stage, day=None):
    """The event of the fixture, of this kind, moved on by its organiser until `stage`."""
    db, eid = d['db'], d['event_id']
    ref = db.collection('events').document(eid)
    ref.update({'status': 'registration_open', 'event_type': '', 'deadline': '', 'reg_deadline': '',
                'date': (day or datetime.date.today()).isoformat(), 'end_date': '', 'end_datetime': None,
                'workflow_config': {'stages': _stages(preset)}})
    while _ev(d)['status'] != stage:
        event = dict(_ev(d), id=eid)
        step = wf.WorkflowEngine.get_allowed_transitions(event)[0]
        assert step not in ('cancelled', 'completed'), f'{stage} was passed over'
        wf.WorkflowEngine.transition_event(db, event_id=eid, target_state=step, actor_id=event['spoc_id'])
    return dict(_ev(d), id=eid)


@pytest.mark.parametrize('preset,stage', WALK)
def test_an_event_at_any_stage_is_still_an_event_under_way(meet_event, preset, stage):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    event = _at(d, preset, stage)
    assert wf.is_live(event) and wf.finish_move(event) == 'finish'       # it can be ended from its own last stage
    judging = wf.acts_as(stage) == 'evaluation'
    on_the_day = [x.id for x in d['db'].collection('events').where('status', 'in', list(wf.EVENT_DAY_STATUSES)).stream()]
    assert (eid in on_the_day) is not judging and wf.is_event_day_status(event) is not judging
    if judging:                                                           # the judges finish: over for visitors, as "Judging" is
        return
    assert eid in d['coord'].get('/coordinator/scanner').get_data(as_text=True)          # the entry scanner
    assert eid in d['coord'].get('/coordinator/on_spot').get_data(as_text=True)          # the walk-in desk
    public = d['app'].test_client().get('/events', query_string={'q': event['title']}).get_data(as_text=True)
    assert eid in public                                                  # and people still find it


def test_every_stage_of_every_kind_has_a_standard_state_and_plain_words():
    import services_spoc_panel as panel
    standard = set(wf.EVENT_STATE_TRANSITIONS)
    for preset, stage in WALK:
        assert wf.acts_as(stage) in standard, stage
        assert stage in panel.ACTION and stage in panel.MEANING and stage in panel.STATUS_WORDS, stage


@pytest.mark.parametrize('stage,opens', [('roster_verification', False), ('bracket_fixtures_live', False)])
def test_registration_closes_once_the_rosters_are_checked(meet_event, stage, opens):  # noqa: F811
    from services_registration_state import registerable
    later = datetime.date.today() + datetime.timedelta(days=5)
    assert registerable(_at(meet_event, 'sports', 'registration_open', later))
    assert registerable(_at(meet_event, 'sports', stage, later)) is opens


def test_the_console_names_the_stage_and_the_judge_still_has_the_event(meet_event):  # noqa: F811
    d, eid, db = meet_event, meet_event['event_id'], meet_event['db']
    judge = f"{_unique('stjudge')}@test.edu"
    _user(db, judge, 'Judge')
    _at(d, 'cultural', 'stage_performance')
    db.collection('events').document(eid).update({
        **event_tools.updates(['judging']), 'event_type': 'cultural_competition', 'category': 'Cultural',
        'staff': _ev(d)['staff'] + [{'name': 'J', 'email': judge, 'role': 'Judge'}]})
    page = d['owner'].get('/spoc/dashboard').get_data(as_text=True).replace('&#39;', "'")
    assert 'On stage now' in page and "It's the event day" in page
    assert re.search(r'spoc/dashboard:33" data-h-a10="' + eid, page)        # "End the event and send certificates…"
    title = _ev(d)['title']
    assert title in _login(d['app'], judge, 'Judge').get('/judge/dashboard').get_data(as_text=True)


def test_the_console_the_admins_list_and_the_review_page_use_the_same_words(meet_event):  # noqa: F811
    d, eid, db = meet_event, meet_event['event_id'], meet_event['db']
    admin = f"{_unique('stadmin')}@test.edu"
    _user(db, admin, 'SuperAdmin')
    _at(d, 'sports', 'bracket_fixtures_live')
    review = d['owner'].get(f'/spoc/event/{eid}/review').get_data(as_text=True)
    assert 'Fixtures live' in review and 'Bracket fixtures live' not in review
    page = _login(d['app'], admin, 'SuperAdmin').get('/admin/events', query_string={'status': 'bracket_fixtures_live'})
    html = page.get_data(as_text=True)
    assert _ev(d)['title'] in html and 'Fixtures live' in html and 'Bracket fixtures live' not in html
    assert '<option value="knockout_rounds">Knockout rounds<' in html                # where it can go next
    said = d['owner'].post(f'/spoc/transition_event/{eid}', data={'target_state': 'knockout_rounds'}, follow_redirects=True)
    assert 'The event now shows as: Knockout rounds.' in said.get_data(as_text=True)


def test_a_team_event_still_reminds_people_of_its_last_day_to_register():
    from services_reach import OPEN_STATUSES
    for stage in ('team_formation', 'submission_open'):
        assert stage in wf.REGISTRATION_OPEN_STATUSES and stage in OPEN_STATUSES
    assert 'finals' not in wf.REGISTRATION_OPEN_STATUSES
