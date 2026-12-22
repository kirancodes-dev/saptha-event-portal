"""tests/test_marks_check.py — UPG-669: the page that compares the judges'
marks counts the real ones. It used to show four made-up student reviews when
there was no feedback, call every judge strict or lenient against fixed marks
out of 10, and have a button that said the scores were adjusted when nothing
had been."""
import datetime
import uuid

import pytest

import services_marks_check
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')


def _reg(reg_id, **marks):
    return {'id': reg_id, 'team_name': f'Team {reg_id}', 'status': 'confirmed',
            'scores': {f'{j}@test.edu': {'raw_total': m, 'judge_name': j.title()} for j, m in marks.items()}}


JUDGES = [{'email': 'asha@test.edu', 'name': 'Asha'}, {'email': 'ravi@test.edu', 'name': 'Ravi'}]


def test_judges_are_compared_only_on_entries_they_both_marked():
    # Ravi's average is far higher, but only because he alone marked the strong team c
    regs = [_reg('a', asha=50, ravi=52), _reg('b', asha=60, ravi=61), _reg('c', ravi=98)]
    got = services_marks_check.compare(regs, JUDGES, {'asha@test.edu': ['a', 'b', 'c'], 'ravi@test.edu': ['a', 'b', 'c']}, 100)
    asha, ravi = got['judges']
    assert (asha['scored'], asha['of'], asha['left']) == (2, 3, ['Team c'])
    assert (ravi['average'], ravi['low'], ravi['high']) == (70.33, 52, 98)
    assert asha['level'] == ravi['level'] == 'same' and ravi['shared'] == 2 and ravi['gap'] == 1.5
    assert got['apart'] == [] and got['unscored'] == []
    assert (got['scored'], got['entries'], got['marks'], got['out_of']) == (3, 3, 5, 100)


@pytest.mark.parametrize('out_of,factor', [(100, 1), (10, 0.1), (40, 0.4)])
def test_high_and_low_are_measured_on_the_events_own_scale(out_of, factor):
    regs = [_reg('a', asha=50 * factor, ravi=80 * factor), _reg('b', asha=55 * factor, ravi=60 * factor)]
    got = services_marks_check.compare(regs, JUDGES, {}, out_of)
    assert [j['level'] for j in got['judges']] == ['lower', 'higher']
    assert [(a['name'], a['spread']) for a in got['apart']] == [('Team a', 30 * factor)]
    assert [m['judge'] for m in got['apart'][0]['marks']] == ['Asha', 'Ravi']


def test_one_judge_or_no_marks_has_nothing_to_compare():
    got = services_marks_check.compare([_reg('a', asha=50), _reg('b')], JUDGES,
                                       {'asha@test.edu': ['a', 'b'], 'ravi@test.edu': ['a', 'b']}, 100)
    assert [j['level'] for j in got['judges']] == ['none', 'none']
    assert got['unscored'] == ['Team b'] and got['average'] == 50
    empty = services_marks_check.compare([], [], {}, 0)
    assert empty['average'] is None and empty['judges'] == [] and empty['marks'] == 0


def test_an_entry_that_left_the_event_doesnt_count():
    gone = [dict(_reg('a', asha=10, ravi=90), status='cancelled'), dict(_reg('b', asha=10, ravi=90), is_eliminated=True)]
    got = services_marks_check.compare(gone, JUDGES, {'asha@test.edu': ['a', 'b']}, 100)
    assert got['marks'] == 0 and got['apart'] == [] and got['judges'][0]['of'] == 0


def test_the_page_shows_the_real_marks_and_never_claims_to_change_them(real_app):
    app, db = real_app
    n = uuid.uuid4().hex[:6]
    spoc, one, two = f'mk-spoc-{n}@test.edu', f'mk-one-{n}@test.edu', f'mk-two-{n}@test.edu'
    _user(db, spoc, 'ClubSPOC')
    _user(db, one, 'Judge', name='Judge One')
    _user(db, two, 'Judge', name='Judge Two')
    client = _login(app, spoc, 'ClubSPOC')
    event_id = _create_event(client, db, _unique('Marks'), datetime.date.today().isoformat())
    db.collection('events').document(event_id).update({
        'status': 'in_progress', 'open_hall_mode': True, 'judges': [one, two],
        'judging_criteria': [{'name': 'Idea', 'max_score': 20}, {'name': 'Work', 'max_score': 20}],
        'staff': [{'email': one, 'name': 'Judge One', 'role': 'Judge'}, {'email': two, 'name': 'Judge Two', 'role': 'Judge'}]})

    def team(name, **scores):
        reg_id = str(uuid.uuid4())
        db.collection('registrations').document(reg_id).set({
            'event_id': event_id, 'team_name': name, 'lead_name': name, 'lead_email': f'{reg_id[:8]}@test.edu',
            'status': 'confirmed', 'attendance': 'Present', 'current_round': 1,
            'scores': {j: {'raw_total': m, 'total': m / 2, 'judge_name': w} for j, m, w in scores.get('given', [])}})
        return reg_id

    def page():
        resp = client.get(f'/spoc/judging/audit/{event_id}')
        assert resp.status_code == 200
        return resp.get_data(as_text=True)

    empty = page()                                                       # nobody has checked in yet
    assert 'data-nothing-to-mark' in empty and empty.count('Nothing to mark now') == 2 and 'No marks yet' not in empty
    ids = [team('Falcons', given=[(one, 12, 'Judge One'), (two, 34, 'Judge Two')]), team('Owls')]
    html = page()
    assert 'out of 40' in html and '1 of 2' in html                      # the event's own scale, and who is waiting
    assert '22 lower than the others' in html and '22 higher than the others' in html
    assert 'Falcons' in html.split('data-far-apart')[1] and 'Owls' in html.split('data-unscored')[1]
    assert f'/spoc/round_panel/{event_id}' in html and client.get(f'/spoc/round_panel/{event_id}').status_code == 200
    for made_up in ('flawless', 'wifi', 'Sentiment', 'Normali', 'Adjusted scores', 'x1.15'):
        assert made_up not in html, made_up
    assert 'Every judge has finished' not in html                        # Owls still have no mark
    stored = db.collection('registrations').document(ids[0]).get().to_dict()['scores']
    assert stored[one]['raw_total'] == 12 and stored[two]['raw_total'] == 34

    db.collection('events').document(event_id).update({'results_published': True})
    assert 'Change a mark' not in page().split('id="main-content"')[1].split('page-help')[0]      # too late to change one
