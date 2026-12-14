"""
tests/test_tech_test.py — UPG-290: the online test with auto-marking.

Bulk paste, marking (negative marks, floor at 0), publishing rules, who may
take the test (lead or member, one attempt per team), the window and each
attempt's deadline, autosave, auto-submit when time is up, answers kept out of
the page before submission, ranking, scores into the event's results, the
shortlist, the CSV and HTML escaping.
"""
import csv
import datetime
import io

import pytest

import services_tech
import services_tech_test as stt
from tests.test_integration_flow import _create_event, _login, _unique, _user

UTC = datetime.timezone.utc
T0 = datetime.datetime(2030, 3, 1, 10, 0, tzinfo=UTC)

GOOD_BULK = """What is the capital of France?
A) London
*B) Paris
C) Rome
Points: 2
Explanation: Paris, since the 10th century.

2. Which is a prime?
*A) 7
B) 8

Which planet is red?
A) Venus
B) Mars
"""


# ── Pure functions ──────────────────────────────────────────────────────────

def test_parse_bulk_takes_good_blocks_and_explains_skipped_ones():
    text = GOOD_BULK + """
Two answers?
*A) yes
*B) no

Only one option
*A) lonely

Bad points
*A) x
B) y
Points: lots

Stray line
*A) x
B) y
this is not an option
"""
    found, skipped = stt.parse_bulk(text)
    assert [q['text'] for q in found] == ['What is the capital of France?', 'Which is a prime?']
    assert found[0]['options'] == ['London', 'Paris', 'Rome'] and found[0]['answer'] == 1
    assert found[0]['points'] == 2 and found[0]['explanation'].startswith('Paris')
    assert found[1]['answer'] == 0 and found[1]['points'] == 1
    reasons = {s['first_line']: s['reason'] for s in skipped}
    assert [s['block'] for s in skipped] == [3, 4, 5, 6, 7]
    assert 'marked correct' in reasons['Which planet is red?']
    assert 'More than one' in reasons['Two answers?']
    assert 'at least 2' in reasons['Only one option']
    assert 'Points' in reasons['Bad points']
    assert "isn't an option" in reasons['Stray line']


def _event_with(questions, **settings):
    return {'tech': {'test': {'settings': dict(stt.DEFAULT_SETTINGS, **settings), 'questions': questions}}}


def test_marking_adds_points_subtracts_negative_marks_and_never_goes_below_zero():
    qs = [{'id': 'a', 'text': 'A', 'options': ['x', 'y'], 'answer': 0, 'points': 2},
          {'id': 'b', 'text': 'B', 'options': ['x', 'y'], 'answer': 1, 'points': 1},
          {'id': 'c', 'text': 'C', 'options': ['x', 'y', 'z'], 'answer': 2, 'points': 1}]
    event = _event_with(qs, negative_marks=0.5)
    m = stt.mark(event, {'a': 0, 'b': 0})            # right (+2), wrong (-0.5), blank
    assert m == {'score': 1.5, 'correct': 1, 'wrong': 1, 'unanswered': 1, 'max_score': 4.0}
    m = stt.mark(event, {'a': 1, 'b': 0, 'c': 0})    # three wrong: -1.5 → 0
    assert m['score'] == 0 and m['wrong'] == 3
    assert stt.mark(_event_with(qs), {'a': 1, 'b': 1, 'c': 2})['score'] == 2   # no negative marking


# ── Through the routes ──────────────────────────────────────────────────────

@pytest.fixture
def tt(real_app, monkeypatch):
    flask_app, db = real_app
    clock = {'t': T0}
    monkeypatch.setattr(services_tech, 'now', lambda: clock['t'])
    spoc, stranger = f"{_unique('ttspoc')}@test.edu", f"{_unique('ttstr')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    _user(db, stranger, 'Student')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    eid = _create_event(owner, db, _unique('Quiz'), '2030-03-05', team=True)
    db.collection('events').document(eid).update({'event_type': 'quiz'})
    teams = []
    for name in ('Alpha', 'Beta', 'Gamma'):
        lead, member = f"{_unique('lead')}@test.edu", f"{_unique('mem')}@test.edu"
        _user(db, lead, 'Student')
        _user(db, member, 'Student')
        rid = _unique('REG')
        db.collection('registrations').document(rid).set({
            'event_id': eid, 'lead_email': lead, 'lead_name': f'{name} lead', 'team_name': name,
            'members': [{'name': f'{name} member', 'email': member}], 'status': 'confirmed'})
        rid, _reg = services_tech.registration_for(db, eid, lead)      # the id as the adapter keeps it
        teams.append({'rid': rid, 'lead': lead, 'member': member, 'name': name})
    return {'app': flask_app, 'db': db, 'clock': clock, 'owner': owner, 'eid': eid, 'teams': teams,
            'stranger': _login(flask_app, stranger, 'Student')}


def _ev(d):
    doc = d['db'].collection('events').document(d['eid']).get()
    return dict(doc.to_dict() or {}, id=d['eid'])


def _client(d, i, who='lead'):
    return _login(d['app'], d['teams'][i][who], 'Student')


def _ready(d, *, published=True, duration=30, negative=0, show=True, shuffle=False,
           opens=T0 - datetime.timedelta(minutes=5), closes=T0 + datetime.timedelta(hours=2)):
    """Three questions (answers B, A, C), a window around T0, published."""
    ev = _ev(d)
    qs, _ = stt.parse_bulk("Capital of France?\nA) London\n*B) Paris\nC) Rome\nExplanation: Seine city\n\n"
                           "Prime?\n*A) 7\nB) 8\n\nRed planet?\nA) Venus\nB) Earth\n*C) Mars")
    stt.add_questions(d['db'], d['eid'], ev, qs)
    s = dict(stt.settings(ev), duration_minutes=duration, negative_marks=negative, show_score_after=show,
             shuffle=shuffle, opens_at=services_tech.iso(opens), closes_at=services_tech.iso(closes),
             published=published)
    stt._save(d['db'], d['eid'], ev, settings_value=s)
    return {q['text']: q['id'] for q in stt.questions(_ev(d))}


def _attempt(d, i):
    return stt.get_attempt(d['db'], d['eid'], d['teams'][i]['rid'])


def test_settings_form_stores_the_window_in_utc_from_the_event_time_zone(tt):
    d = tt
    resp = d['owner'].post(f"/tech/{d['eid']}/test/settings", data={
        'title': 'Prelims', 'duration_minutes': '45', 'opens_at': '2030-03-01T16:00',
        'closes_at': '2030-03-01T18:00', 'negative_marks': '0.25', 'shuffle': '1'})
    assert resp.status_code == 302
    s = stt.settings(_ev(d))
    assert s['opens_at'] == '2030-03-01T10:30:00+00:00' and s['closes_at'] == '2030-03-01T12:30:00+00:00'
    assert s['duration_minutes'] == 45 and s['negative_marks'] == 0.25 and s['shuffle'] and not s['show_score_after']
    d['owner'].post(f"/tech/{d['eid']}/test/settings", data={'duration_minutes': '301'})
    assert stt.settings(_ev(d))['duration_minutes'] == 45          # refused, nothing changed
    page = d['owner'].get(f"/tech/{d['eid']}/test/manage").get_data(as_text=True)
    assert 'value="2030-03-01T16:00"' in page and 'Prelims' in page


def test_publish_is_refused_without_questions_or_without_a_valid_window(tt):
    d = tt
    d['owner'].post(f"/tech/{d['eid']}/test/settings", data={
        'duration_minutes': '30', 'opens_at': '2030-03-01T15:00', 'closes_at': '2030-03-01T18:00'})
    d['owner'].post(f"/tech/{d['eid']}/test/publish", data={'action': 'publish'})
    assert not stt.settings(_ev(d))['published']                    # no questions
    d['owner'].post(f"/tech/{d['eid']}/test/bulk", data={'text': GOOD_BULK})
    d['owner'].post(f"/tech/{d['eid']}/test/settings", data={'duration_minutes': '30'})   # window cleared
    d['owner'].post(f"/tech/{d['eid']}/test/publish", data={'action': 'publish'})
    assert not stt.settings(_ev(d))['published']                    # no window
    d['owner'].post(f"/tech/{d['eid']}/test/settings", data={
        'duration_minutes': '30', 'opens_at': '2030-03-01T15:00', 'closes_at': '2030-03-01T18:00'})
    d['owner'].post(f"/tech/{d['eid']}/test/publish", data={'action': 'publish'})
    assert stt.settings(_ev(d))['published']
    d['owner'].post(f"/tech/{d['eid']}/test/publish", data={'action': 'unpublish'})
    assert not stt.settings(_ev(d))['published']


def test_bulk_route_adds_good_blocks_and_reports_the_skipped_ones(tt):
    d = tt
    resp = d['owner'].post(f"/tech/{d['eid']}/test/bulk", data={'text': GOOD_BULK}, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert len(stt.questions(_ev(d))) == 2
    assert '2 questions added' in html and 'Block 3' in html and 'No option is marked correct' in html


def test_staff_can_add_edit_move_and_delete_a_question(tt):
    d = tt
    base = f"/tech/{d['eid']}/test/questions"
    d['owner'].post(base, data={'text': 'First?', 'option_0': 'a', 'option_1': 'b', 'answer': 'B', 'points': '3'})
    d['owner'].post(base, data={'text': 'Second?', 'option_0': 'a', 'option_1': '', 'option_2': 'c',
                                'answer': 'C'})
    d['owner'].post(base, data={'text': 'Bad?', 'option_0': 'a', 'answer': 'A'})          # one option: refused
    qs = stt.questions(_ev(d))
    assert [(q['text'], q['options'], q['answer'], q['points']) for q in qs] == [
        ('First?', ['a', 'b'], 1, 3), ('Second?', ['a', 'c'], 1, 1)]
    d['owner'].post(f"{base}/{qs[1]['id']}/move", data={'direction': 'up'})
    assert [q['text'] for q in stt.questions(_ev(d))] == ['Second?', 'First?']
    d['owner'].post(f"{base}/{qs[0]['id']}", data={'text': 'First, edited?', 'option_0': 'x', 'option_1': 'y',
                                                    'option_2': 'z', 'answer': 'A', 'explanation': 'why'})
    edited = stt.find_question(_ev(d), qs[0]['id'])
    assert edited['text'] == 'First, edited?' and edited['options'] == ['x', 'y', 'z'] and edited['answer'] == 0
    d['owner'].post(f"{base}/{qs[1]['id']}/delete")
    assert [q['text'] for q in stt.questions(_ev(d))] == ['First, edited?']


def test_staff_routes_are_forbidden_to_a_student(tt):
    d = tt
    _ready(d)
    student = _client(d, 0)
    eid = d['eid']
    assert student.get(f"/tech/{eid}/test/manage").status_code == 403
    assert student.get(f"/tech/{eid}/test/results.csv").status_code == 403
    for path in ('settings', 'questions', 'bulk', 'publish', 'scores', 'shortlist'):
        assert student.post(f"/tech/{eid}/test/{path}", data={'text': GOOD_BULK}).status_code == 403
    assert len(stt.questions(_ev(d))) == 3


def test_a_student_without_a_registration_cannot_take_the_test(tt):
    d = tt
    _ready(d)
    page = d['stranger'].get(f"/tech/{d['eid']}/test")
    assert page.status_code == 302 and '/tech/' not in page.headers['Location']
    assert d['stranger'].post(f"/tech/{d['eid']}/test/start").status_code == 403
    assert d['stranger'].post(f"/tech/{d['eid']}/test/save", json={'qid': 'x', 'choice': 0}).status_code == 403
    assert d['stranger'].post(f"/tech/{d['eid']}/test/submit").status_code == 403
    assert not list(d['db'].collection('tech_attempts').where('event_id', '==', d['eid']).stream())


def test_start_is_refused_before_the_window_and_when_unpublished(tt):
    d = tt
    _ready(d, opens=T0 + datetime.timedelta(hours=1), closes=T0 + datetime.timedelta(hours=3))
    lead = _client(d, 0)
    intro = lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    assert 'The test opens' in intro and 'Start the test' not in intro
    lead.post(f"/tech/{d['eid']}/test/start")
    assert _attempt(d, 0) is None
    d['clock']['t'] = T0 + datetime.timedelta(hours=1, minutes=1)
    stt.set_published(d['db'], d['eid'], _ev(d), False)
    lead.post(f"/tech/{d['eid']}/test/start")
    assert _attempt(d, 0) is None
    stt.set_published(d['db'], d['eid'], _ev(d), True)
    assert 'Start the test' in lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    lead.post(f"/tech/{d['eid']}/test/start")
    assert _attempt(d, 0) is not None


def test_a_team_member_continues_the_attempt_the_lead_started(tt):
    d = tt
    ids = _ready(d, duration=20)
    lead, member = _client(d, 0), _client(d, 0, 'member')
    lead.post(f"/tech/{d['eid']}/test/start")
    first = _attempt(d, 0)
    assert first['started_by'] == d['teams'][0]['lead']
    assert first['deadline'] == services_tech.iso(T0 + datetime.timedelta(minutes=20))
    lead.post(f"/tech/{d['eid']}/test/save", json={'qid': ids['Prime?'], 'choice': 0})
    d['clock']['t'] = T0 + datetime.timedelta(minutes=5)
    member.post(f"/tech/{d['eid']}/test/start")                      # continues, doesn't restart
    again = _attempt(d, 0)
    assert again['started_at'] == first['started_at'] and again['answers'] == {ids['Prime?']: 0}
    page = member.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    assert 'id="ttForm"' in page and f'value="0" data-qid="{ids["Prime?"]}" checked' in page
    member.post(f"/tech/{d['eid']}/test/submit", data={f"q_{ids['Capital of France?']}": '1'})
    done = _attempt(d, 0)
    assert done['submitted_at'] and done['score'] == 2 and done['correct'] == 2 and done['unanswered'] == 1
    assert "Your team's score" in lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)   # the lead sees it


def test_the_page_never_carries_the_answers_before_submission(tt):
    d = tt
    ids = _ready(d)
    lead = _client(d, 0)
    lead.post(f"/tech/{d['eid']}/test/start")
    html = lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    assert 'Capital of France?' in html and 'Paris' in html
    assert 'Seine city' not in html                                   # the explanation
    assert 'correct answer' not in html and 'tt-right' not in html and 'data-answer' not in html
    assert ' checked' not in html                                     # nothing pre-chosen
    lead.post(f"/tech/{d['eid']}/test/submit", data={f"q_{ids['Capital of France?']}": '0'})
    after = lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    assert 'Seine city' in after and 'correct answer' in after        # show_score_after: the review


def test_without_show_score_after_the_result_has_only_the_score(tt):
    d = tt
    ids = _ready(d, show=False)
    lead = _client(d, 0)
    lead.post(f"/tech/{d['eid']}/test/start")
    lead.post(f"/tech/{d['eid']}/test/submit", data={f"q_{ids['Prime?']}": '0'})
    html = lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    assert '1 correct' in html and 'Seine city' not in html and 'correct answer' not in html


def test_saving_after_the_deadline_or_after_submitting_is_refused(tt):
    d = tt
    ids = _ready(d, duration=10)
    lead = _client(d, 0)
    lead.post(f"/tech/{d['eid']}/test/start")
    ok = lead.post(f"/tech/{d['eid']}/test/save", data={'qid': ids['Prime?'], 'choice': '0'})
    assert ok.status_code == 200 and ok.get_json()['ok']
    bad = lead.post(f"/tech/{d['eid']}/test/save", json={'qid': ids['Prime?'], 'choice': 7})
    assert bad.status_code == 409
    d['clock']['t'] = T0 + datetime.timedelta(minutes=10, seconds=1)
    late = lead.post(f"/tech/{d['eid']}/test/save", json={'qid': ids['Red planet?'], 'choice': 2})
    assert late.status_code == 409 and 'Time is up' in late.get_json()['message']
    # A submit past the grace period keeps what was saved and ignores what it carries
    d['clock']['t'] = T0 + datetime.timedelta(minutes=11)
    lead.post(f"/tech/{d['eid']}/test/submit", data={f"q_{ids['Red planet?']}": '2'})
    a = _attempt(d, 0)
    assert a['answers'] == {ids['Prime?']: 0} and a['score'] == 1
    assert a['submitted_at'] == services_tech.iso(T0 + datetime.timedelta(minutes=10))
    assert lead.post(f"/tech/{d['eid']}/test/save", json={'qid': ids['Prime?'], 'choice': 1}).status_code == 409


def test_a_submit_within_the_grace_period_counts_its_answers(tt):
    d = tt
    ids = _ready(d, duration=10)
    lead = _client(d, 1)
    lead.post(f"/tech/{d['eid']}/test/start")
    d['clock']['t'] = T0 + datetime.timedelta(minutes=10, seconds=20)
    lead.post(f"/tech/{d['eid']}/test/submit", data={f"q_{ids['Red planet?']}": '2', 'auto': '1'})
    a = _attempt(d, 1)
    assert a['score'] == 1 and a['auto_submitted']


def test_opening_the_page_after_the_deadline_submits_the_attempt(tt):
    d = tt
    ids = _ready(d, duration=15, closes=T0 + datetime.timedelta(minutes=10))
    lead = _client(d, 0)
    lead.post(f"/tech/{d['eid']}/test/start")
    assert _attempt(d, 0)['deadline'] == services_tech.iso(T0 + datetime.timedelta(minutes=10))   # window first
    lead.post(f"/tech/{d['eid']}/test/save", json={'qid': ids['Capital of France?'], 'choice': 1})
    d['clock']['t'] = T0 + datetime.timedelta(minutes=12)
    html = lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    a = _attempt(d, 0)
    assert a['submitted_at'] and a['auto_submitted'] and a['score'] == 1
    assert 'when time ran out' in html


def test_shuffle_gives_each_attempt_every_question_once(tt):
    d = tt
    ids = _ready(d, shuffle=True)
    for i in range(3):
        _client(d, i).post(f"/tech/{d['eid']}/test/start")
        assert sorted(_attempt(d, i)['order']) == sorted(ids.values())


def _finished(d, i, score, submitted):
    d['db'].collection('tech_attempts').document(stt.attempt_id(d['eid'], d['teams'][i]['rid'])).set({
        'event_id': d['eid'], 'reg_id': d['teams'][i]['rid'], 'started_by': d['teams'][i]['lead'],
        'started_at': services_tech.iso(T0), 'deadline': services_tech.iso(T0 + datetime.timedelta(minutes=30)),
        'order': [], 'answers': {}, 'submitted_at': services_tech.iso(submitted), 'auto_submitted': False,
        'score': score, 'correct': int(score), 'wrong': 0, 'unanswered': 0, 'max_score': 4})


def test_ranking_orders_by_score_then_earlier_submission_and_shares_exact_ties(tt):
    d = tt
    _ready(d)
    _finished(d, 0, 2, T0 + datetime.timedelta(minutes=9))
    _finished(d, 1, 2, T0 + datetime.timedelta(minutes=4))
    _finished(d, 2, 3, T0 + datetime.timedelta(minutes=20))
    rows = stt.ranking(d['db'], d['eid'], _ev(d))
    assert [(r['team'], r['rank']) for r in rows] == [('Gamma', 1), ('Beta', 2), ('Alpha', 3)]
    assert rows[0]['lead_email'] == d['teams'][2]['lead']
    _finished(d, 0, 2, T0 + datetime.timedelta(minutes=4))           # same score, same time: shared place
    rows = stt.ranking(d['db'], d['eid'], _ev(d))
    assert [r['rank'] for r in rows] == [1, 2, 2]


def test_using_the_marks_as_scores_feeds_the_leaderboard(tt):
    import services_leaderboard
    d = tt
    _ready(d)
    _finished(d, 0, 1, T0 + datetime.timedelta(minutes=9))
    _finished(d, 1, 3, T0 + datetime.timedelta(minutes=4))
    d['owner'].post(f"/tech/{d['eid']}/test/scores")
    reg = d['db'].collection('registrations').document(d['teams'][1]['rid']).get().to_dict()
    assert reg['scores']['tech-online-test']['total'] == 3
    assert 'tech-online-test' not in (d['db'].collection('registrations').document(d['teams'][2]['rid'])
                                      .get().to_dict().get('scores') or {})
    board = services_leaderboard.for_event(d['db'], d['eid'])
    assert [(r['team'], r['rank']) for r in board] == [('Beta', 1), ('Alpha', 2)]


def test_sending_the_top_n_through_advances_them_and_eliminates_the_rest(tt):
    d = tt
    _ready(d)
    _finished(d, 0, 1, T0 + datetime.timedelta(minutes=9))
    _finished(d, 1, 3, T0 + datetime.timedelta(minutes=4))
    d['owner'].post(f"/tech/{d['eid']}/test/shortlist", data={'top_n': '1'})
    regs = {t['name']: d['db'].collection('registrations').document(t['rid']).get().to_dict() for t in d['teams']}
    assert not regs['Beta'].get('is_eliminated') and int(regs['Beta'].get('current_round') or 1) == 2
    assert regs['Alpha'].get('is_eliminated') and regs['Gamma'].get('is_eliminated')
    assert int(_ev(d).get('active_round') or 1) == 2


def test_results_csv_lists_every_attempt(tt):
    d = tt
    _ready(d)
    _finished(d, 0, 1, T0 + datetime.timedelta(minutes=9))
    _finished(d, 1, 3, T0 + datetime.timedelta(minutes=4))
    _client(d, 2).post(f"/tech/{d['eid']}/test/start")               # still taking it
    resp = d['owner'].get(f"/tech/{d['eid']}/test/results.csv")
    assert resp.status_code == 200 and resp.mimetype == 'text/csv'
    rows = list(csv.reader(io.StringIO(resp.get_data(as_text=True))))
    assert rows[0] == ['Rank', 'Team', 'Lead email', 'Score', 'Correct', 'Wrong', 'Unanswered', 'Started',
                       'Submitted']
    assert rows[1][:4] == ['1', 'Beta', d['teams'][1]['lead'], '3']
    assert rows[2][:2] == ['2', 'Alpha'] and rows[3][1] == 'Gamma' and rows[3][3] == 'not submitted'
    assert d['owner'].get(f"/tech/{d['eid']}/test/manage").status_code == 200


def test_a_question_with_markup_is_escaped_everywhere(tt):
    d = tt
    _ready(d)
    d['owner'].post(f"/tech/{d['eid']}/test/questions", data={
        'text': '<script>alert(1)</script> which?', 'option_0': '<b>bold</b>', 'option_1': 'plain',
        'answer': 'A', 'explanation': '<img src=x onerror=alert(2)>'})
    manage = d['owner'].get(f"/tech/{d['eid']}/test/manage").get_data(as_text=True)
    assert '<script>alert(1)</script>' not in manage and '&lt;script&gt;alert(1)&lt;/script&gt;' in manage
    assert '<img src=x' not in manage and '<b>bold</b>' not in manage
    lead = _client(d, 0)
    lead.post(f"/tech/{d['eid']}/test/start")
    take = lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    assert '<script>alert(1)</script>' not in take and '&lt;script&gt;alert(1)&lt;/script&gt;' in take
    lead.post(f"/tech/{d['eid']}/test/submit")
    result = lead.get(f"/tech/{d['eid']}/test").get_data(as_text=True)
    assert '<img src=x' not in result and '&lt;img src=x' in result
