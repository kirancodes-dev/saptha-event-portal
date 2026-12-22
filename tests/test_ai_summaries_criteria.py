"""
tests/test_ai_summaries_criteria.py — UPG-502: the AI result summaries work
for events whose judging criteria are {name, max_score} dicts (the wizard's
format: "unhashable type: 'dict'" before), and without Gemini (no key, an
error or unreadable JSON) every scored team still gets a summary from its
scores, so publishing results never ends in an error.
"""
import pytest

import routes_ai_matching
from routes_ai_matching import _build_score_block, _criterion_names, _score_summary
from tests.test_integration_flow import _create_event, _login, _unique, _user

CRITERIA = [{'name': 'Innovation', 'description': 'New idea', 'max_score': 10},
            {'name': 'Execution', 'description': 'Works', 'max_score': 10}]


def test_criterion_names_accept_dicts_strings_and_a_map():
    assert _criterion_names(CRITERIA) == ['Innovation', 'Execution']
    assert _criterion_names(['Design', 'Design', '']) == ['Design']
    assert _criterion_names({'Speed': 5, 'Accuracy': 5}) == ['Speed', 'Accuracy']
    assert _criterion_names(None) == ['Overall Score']


def test_score_block_averages_each_named_criterion():
    reg = {'scores': {
        'j1@x': {'total': 16, 'details': {'Innovation': 9, 'Execution': 7}, 'remarks': 'Bold idea'},
        'j2@x': {'total': '14', 'details': {'Innovation': '7', 'Execution': 7}},
        'bad': 'not a dict'}}
    sb = _build_score_block(reg, CRITERIA)
    assert sb['crit_avgs'] == {'Innovation': 8.0, 'Execution': 7.0}
    assert sb['avg_total'] == 15.0 and sb['judge_count'] == 2 and sb['remarks'] == ['Bold idea']


def test_a_score_summary_names_the_strongest_and_weakest_criteria():
    team = {'reg_id': 'R1', 'rank': 1, 'score_block': {'avg_total': 15, 'crit_avgs': {'Innovation': 8.0, 'Execution': 7.0},
                                                      'remarks': ['Bold idea'], 'judge_count': 2}}
    s = _score_summary(team)
    assert s['reg_id'] == 'R1' and s['source'] == 'scores'
    assert 'Innovation' in s['strengths'][0] and 'Execution' in s['improvements'][0]
    assert 'Bold idea' in s['narrative'] and 'Rank #1' in s['headline']


@pytest.fixture
def scored_event(real_app):
    flask_app, db = real_app
    email = f"{_unique('aispoc')}@test.edu"
    _user(db, email, 'ClubSPOC', name='AI Spoc')
    spoc = _login(flask_app, email, 'ClubSPOC')
    event_id = _create_event(spoc, db, _unique('Criteria Event'), '2030-06-01', team=False)
    db.collection('events').document(event_id).update({'judging_criteria': CRITERIA})
    regs = []
    for i, (inn, exe) in enumerate([(9, 8), (6, 7)]):
        rid = _unique('REG')
        db.collection('registrations').document(rid).set({
            'event_id': event_id, 'lead_name': f'Lead {i}', 'lead_email': f'{rid}@test.edu', 'status': 'confirmed',
            'scores': {'judge@test.edu': {'total': inn + exe, 'details': {'Innovation': inn, 'Execution': exe}}}})
        regs.append(rid)
    yield flask_app, db, spoc, event_id, regs
    for rid in regs:
        db.collection('registrations').document(rid).delete()


def test_summaries_without_a_gemini_key_come_from_the_scores(scored_event):
    flask_app, db, spoc, event_id, regs = scored_event
    flask_app.config['GEMINI_API_KEY'] = ''
    resp = spoc.post(f'/ai/generate_summaries/{event_id}')
    assert resp.status_code == 200, resp.get_json()
    body = resp.get_json()
    assert body['status'] == 'ok' and body['count'] == 2 and body['source'] == 'scores'
    first = db.collection('registrations').document(regs[0]).get().to_dict()
    assert first['final_rank'] == 1 and first['ai_summary']['source'] == 'scores'
    assert first['ai_summary']['crit_avgs'] == {'Innovation': 9.0, 'Execution': 8.0}
    assert db.collection('events').document(event_id).get().to_dict()['ai_summaries_generated'] is True


@pytest.mark.parametrize('reply', ['not json at all', '{"reg_id": "x"}'])
def test_unreadable_gemini_answers_fall_back_to_score_summaries(scored_event, monkeypatch, reply):
    flask_app, db, spoc, event_id, regs = scored_event

    class _Resp:
        text = reply

    class _Client:
        class models:
            @staticmethod
            def generate_content(model, contents, config=None):
                return _Resp()
    monkeypatch.setattr(routes_ai_matching, '_gemini_client', lambda: _Client())
    resp = spoc.post(f'/ai/generate_summaries/{event_id}')
    assert resp.status_code == 200 and resp.get_json()['source'] == 'scores'


def test_gemini_summaries_are_kept_when_gemini_answers(scored_event, monkeypatch):
    flask_app, db, spoc, event_id, regs = scored_event
    import json

    import re

    class _Resp:
        def __init__(self, ids):
            self.text = json.dumps([{'reg_id': rid, 'headline': 'Great work', 'strengths': ['a'], 'improvements': ['b'],
                                     'narrative': 'n', 'student_message': 'm'} for rid in ids])

    class _Client:
        class models:
            @staticmethod
            def generate_content(model, contents, config=None):
                assert 'Innovation' in contents and "{'name'" not in contents
                return _Resp(re.findall(r'^  \[([^\]]+)\]$', contents, re.M))
    monkeypatch.setattr(routes_ai_matching, '_gemini_client', lambda: _Client())
    resp = spoc.post(f'/ai/generate_summaries/{event_id}')
    assert resp.status_code == 200 and resp.get_json()['source'] == 'gemini'
    doc = db.collection('registrations').document(regs[0]).get().to_dict()
    assert doc['ai_summary']['headline'] == 'Great work' and doc['ai_summary']['source'] == 'gemini'


# UPG-508: another SPOC can't run or read the AI tools of an event that isn't theirs
def test_another_spoc_cannot_generate_or_read_ai_summaries(scored_event):
    flask_app, db, spoc, event_id, regs = scored_event
    other_email = f"{_unique('otherspoc')}@test.edu"
    _user(db, other_email, 'ClubSPOC', name='Other Spoc')
    other = _login(flask_app, other_email, 'ClubSPOC')
    assert other.post(f'/ai/generate_summaries/{event_id}').status_code == 403
    assert other.get(f'/ai/summaries/{event_id}').status_code == 403
    assert other.post(f'/ai/regenerate_summary/{regs[0]}').status_code == 403
    assert other.get(f'/ai/results_page/{event_id}').status_code == 403
    assert other.post(f'/ai/match_judges/{event_id}').status_code == 403
    assert not (db.collection('registrations').document(regs[0]).get().to_dict() or {}).get('ai_summary')
    # the event's own SPOC still can
    assert spoc.post(f'/ai/generate_summaries/{event_id}').status_code == 200
