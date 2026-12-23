"""
tests/test_sheet_matches_judges_page.py — UPG-701: the printed score sheet and
the judge's page ask for the same criteria and the same total, whatever the
organiser typed. With no criteria set, the sheet had the discipline's own
(Choreography …, out of 40) and the page one "Overall Score" out of 100.
"""
import json
import re

import pytest

import services_cultural as sc
from services_event_types import CULTURAL_RUBRICS, TYPES
from tests.test_cultural_stage import show  # noqa: F401  (fixture)
from tests.test_event_creation import _create, _day, _event_id, _form, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _unique

DANCE = [(name, mx) for name, mx, _ in CULTURAL_RUBRICS['Dance']]
OVERALL = [('Overall Score', 100)]


@pytest.fixture
def contest(show):  # noqa: F811
    """A dance contest in progress, everyone checked in, any judge marks any act."""
    d = show
    event = d['db'].collection('events').document(d['event_id'])
    event.update({'status': 'in_progress', 'open_hall_mode': True, 'judging_criteria': []})
    for rid in d['regs']:
        d['db'].collection('registrations').document(rid).update({'attendance': 'Present'})
    return dict(d, event=event, reg=lambda i: d['db'].collection('registrations').document(d['regs'][i]))


def _page(d):
    html = d['judge'].get(f"/judge/event/{d['event_id']}").get_data(as_text=True)
    return [(c['name'], c['max_score']) for c in json.loads(re.search(r'const CRITERIA\s*=\s*(\[.*?\]);', html).group(1))]


def _sheet(d):
    html = d['owner'].get(f"/cultural/{d['event_id']}/score-sheet").get_data(as_text=True)
    columns = [(name, int(mx)) for name, mx in re.findall(r'<th scope="col">([^<]+)<br><small>/ (\d+)</small>', html)]
    assert columns.pop() == ('Total', sum(mx for _, mx in columns))
    assert f'Total out of {sum(mx for _, mx in columns)}.' in html
    return [(name.replace('&amp;', '&'), mx) for name, mx in columns]


def _mark(d, i, scores):
    return d['judge'].post(f"/judge/score_inline/{d['regs'][i]}", json={'scores': scores})


# ── Criterion 1: the same criteria and total on both ────────────────────────

def test_a_contest_with_no_criteria_is_marked_on_its_disciplines_set_on_both(contest):
    d = contest
    assert _page(d) == _sheet(d) == DANCE
    got = _mark(d, 0, {name: 8 for name, _ in DANCE})
    assert got.status_code == 200 and got.get_json()['message'] == 'Score saved: 32 / 40'
    [mark] = d['reg'](0).get().to_dict()['scores'].values()
    assert mark['details'] == {name: 8 for name, _ in DANCE} and mark['raw_total'] == 32
    assert _page(d) == _sheet(d) == DANCE                       # and stays so once marks are in
    assert 'out of 40' in d['owner'].get(f"/spoc/judging/audit/{d['event_id']}").get_data(as_text=True)


@pytest.mark.parametrize('fields, both', [
    ({'details': {'discipline': 'Other'}}, [(r[0], r[1]) for r in TYPES['cultural_competition']['rubric']]),
    ({'event_type': 'workshop', 'details': {}}, OVERALL),                                    # no set of its own
    ({'judging_criteria': [{'name': 'Voice', 'max_score': 20}, {'name': 'Rhythm'}]}, [('Voice', 20), ('Rhythm', 100)]),
    ({'judging_criteria': ['Voice', 'Rhythm']}, [('Voice', 100), ('Rhythm', 100)]),          # typed as plain names
])
def test_other_events_have_one_set_too(contest, fields, both):
    d = contest
    d['event'].update(fields)
    assert _page(d) == _sheet(d) == both


# ── … and an event that has marks keeps the criteria they were given on ─────

@pytest.mark.parametrize('entry', [
    {'details': {'Overall Score': 87}, 'total': 87, 'raw_total': 87, 'judge_name': 'Judy'},
    {'total': 87, 'judge_name': 'Judy'},
])
def test_an_event_that_has_marks_is_unchanged(contest, entry):
    d = contest
    d['reg'](1).update({'scores': {'judy@test.edu': entry}})
    assert _page(d) == _sheet(d) == OVERALL
    assert _mark(d, 0, {'Overall Score': 90}).get_json()['message'] == 'Score saved: 90 / 100'
    assert _page(d) == OVERALL


def test_a_later_round_keeps_the_first_rounds_criteria(contest):
    """A new round clears the marks and keeps them in the entry's history."""
    d = contest
    d['reg'](1).update({'round_history': [
        {'round': 1, 'score': 87, 'judges': 1, 'result': 'qualified',
         'scores': {'judy@test.edu': {'details': {'Overall Score': 87}, 'total': 87}}}]})
    assert _page(d) == _sheet(d) == OVERALL


def test_a_first_mark_given_as_one_overall_score_counts_and_decides(contest):
    """A judge whose page still asks for one overall score, before anybody has marked."""
    d = contest
    assert _mark(d, 0, {'Overall Score': 87}).get_json()['message'] == 'Score saved: 87 / 100'
    assert _page(d) == _sheet(d) == OVERALL


def test_marks_that_name_none_of_the_criteria_are_refused_not_saved_as_noughts(contest):
    d = contest
    path = f"/judge/submit_score/{d['regs'][0]}"
    assert _mark(d, 1, {name: 8 for name, _ in DANCE}).status_code == 200
    for refused in (_mark(d, 0, {'Overall Score': 87}), d['judge'].post(path, json={'scores': {'Overall Score': 87}})):
        assert refused.status_code == 409 and 'Reload' in refused.get_json()['message']
    page = d['judge'].post(path, data={'score_overall_score': '87'}, follow_redirects=True).get_data(as_text=True)
    assert 'The judging criteria have changed since you opened this page.' in page
    assert not d['reg'](0).get().to_dict().get('scores') and _page(d) == DANCE


def test_the_review_page_says_what_the_judges_will_mark_on(spoc):  # noqa: F811
    def review(kind, **extra):
        event_id = _event_id(_create(spoc['client'], _form(kind, _unique('Nritya'), date=_day(6), end_date=_day(6),
                                                          reg_deadline=_day(5), **extra)))
        return ' '.join(spoc['client'].get(f'/spoc/event/{event_id}/review').get_data(as_text=True).split())
    page = review('cultural_competition', detail_cultural_competition__discipline='Dance')
    assert ('No judging criteria typed, so judges mark on the usual set: Choreography, Synchronisation, Expression, '
            'Costume &amp; presentation.') in page
    assert 'without a rubric' not in page
    assert 'without a rubric' in review('debate')


def test_the_set_is_the_disciplines_or_nothing():
    assert [c['name'] for c in sc.standard_criteria({'details': {'discipline': 'Dance'}})] == [n for n, _ in DANCE]
    assert sc.standard_criteria({'event_type': 'debate'}) == sc.standard_criteria({}) == []
