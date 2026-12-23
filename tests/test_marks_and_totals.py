"""
tests/test_marks_and_totals.py — UPG-712: the marking page and the boards say
how a total was made. The marking box says Total and the count follows the save;
half marks are kept and anything finer is refused in words; a time penalty is
named beside the total it was taken off; a tie has the same place on the round
panel and the results. A mark already saved stays as it was.
"""
import re

import pytest
from google.cloud import firestore

from tests.test_dictated_marks import marking, marking_page  # noqa: F401


def _text(resp):
    """A page as it is read: no scripts, styles or tags."""
    page = re.sub(r'<(script|style)\b.*?</\1>', ' ', resp.get_data(as_text=True), flags=re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', page))


def _marks(*totals, **entry):
    """What two judges saved for one team: whole marks out of 100."""
    return {f'judge{i}@test.edu': {'details': {'Innovation': 8, 'Demo': total - 8}, 'total': total / 2, 'raw_total': total,
                                   'remarks': '', 'judge_name': f'Judge {i}', **entry} for i, total in enumerate(totals)}


@pytest.fixture
def scored(marking):  # noqa: F811
    """Team Asha: 80 and 90, less 10 points for time. Team Bina: 70 and 80."""
    regs = marking['db'].collection('registrations')
    regs.document(marking['regs'][0]).update({'scores': _marks(80, 90), 'penalty': 10.0})
    regs.document(marking['regs'][1]).update({'scores': _marks(70, 80)})
    return marking


# ── The marking box and the count ────────────────────────────────────────────

def test_the_box_says_total_and_the_count_changes_on_saving(marking_page, marking):  # noqa: F811
    page = marking_page
    count, box, first = page.locator('#scoredCount'), page.locator('#scoreModalBody'), page.locator('.team-card', has_text='Team Asha')
    assert count.inner_text() == '0 / 2 scored'
    first.locator('button').click()
    assert 'Total' in box.inner_text() and 'Average' not in box.inner_text()
    assert page.locator('#totalDisplay').inner_text() == '0 / 30'
    page.get_by_label('Innovation').fill('8.5')
    page.get_by_label('Demo').fill('17')
    assert page.locator('#totalDisplay').inner_text() == '25.5 / 30'
    page.locator('#submitScoreBtn').click()
    first.locator('.score-badge', has_text='25.5').wait_for(timeout=5000)
    assert count.inner_text() == '1 / 2 scored'
    assert marking['reg'](0)['scores'][marking['judge']]['details'] == {'Innovation': 8.5, 'Demo': 17}
    first.locator('button', has_text='Edit').click()        # reopened: the marks just saved
    assert [page.get_by_label(name).input_value() for name in ('Innovation', 'Demo')] == ['8.5', '17']
    assert page.locator('#totalDisplay').inner_text() == '25.5 / 30'


# ── No mark is changed in silence ────────────────────────────────────────────

def _send(d, how, marks):
    """The mark sent by the marking page, as JSON or by a plain form: (status, what it said)."""
    if how == 'page':
        resp = d['client'].post(f"/judge/score_inline/{d['regs'][0]}", json={'scores': marks})
    elif how == 'json':
        resp = d['client'].post(f"/judge/submit_score/{d['regs'][0]}", json={'scores': marks})
    else:
        resp = d['client'].post(f"/judge/submit_score/{d['regs'][0]}", data=marks, headers={'Accept': 'application/json'})
    return resp.status_code, resp.get_json()['message']


@pytest.mark.parametrize('how', ['page', 'json', 'form'])
def test_a_half_mark_is_kept_and_anything_else_is_refused_in_words(marking, how):  # noqa: F811
    d = marking
    assert _send(d, how, {'Innovation': '8.5', 'Demo': '17'}) == (200, 'Score saved: 25.5 / 30')
    saved = d['reg'](0)['scores'][d['judge']]
    assert saved['details'] == {'Innovation': 8.5, 'Demo': 17} and saved['raw_total'] == 25.5
    for value, why in (('8.55', 'Innovation takes one decimal at most, like 8.5.'), ('eight', 'Innovation needs a number, like 8 or 8.5.'),
                       ('nan', 'Innovation needs a number, like 8 or 8.5.'), ('10.5', 'Score for Innovation must be between 0 and 10')):
        assert _send(d, how, {'Innovation': value, 'Demo': '17'}) == (400, why)
        assert d['reg'](0)['scores'][d['judge']] == saved, 'a refused mark leaves the saved one'
    assert _send(d, how, {'Innovation': '8', 'Demo': ''}) == (200, 'Score saved: 8 / 30')      # an empty box is 0, as before


def test_marks_saved_before_stay_as_they_are(scored):
    """Looking at every page and board writes nothing."""
    d, before = scored, [scored['reg'](i) for i in (0, 1)]
    for client, path in ((d['client'], 'judge/event'), (d['client'], 'judge/leaderboard'), (d['owner'], 'spoc/round_panel'),
                         (d['owner'], 'spoc/results'), (d['owner'], 'spoc/ai_report'), (d['owner'], 'live/data')):
        assert client.get(f"/{path}/{d['event']}").status_code == 200, path
    assert [d['reg'](i) for i in (0, 1)] == before


# ── The penalty beside the total ─────────────────────────────────────────────

PENALTY = '10 points off for time'


def test_a_time_penalty_is_named_beside_the_total(scored):
    d = scored
    for path in ('spoc/round_panel', 'spoc/results', 'spoc/ai_report', 'participant/leaderboard'):
        page = _text(d['owner'].get(f"/{path}/{d['event']}", headers={'Accept': 'text/html'}))
        assert re.search(rf'\b75(\.0)? {PENALTY}', page), path
        assert page.count('off for time') == page.count(PENALTY) <= 2, f'{path}: only the team that lost points'
    rows = d['client'].get(f"/judge/leaderboard/{d['event']}").get_json()['data']
    assert [(r['score_text'], r['penalty_text']) for r in rows] == [('75', PENALTY), ('75', '')]
    board = d['owner'].get(f"/live/data/{d['event']}").get_json()['board']
    assert [(r['score_text'], r['penalty_text']) for r in board] == [('75', PENALTY), ('75', '')]
    d['db'].collection('events').document(d['event']).update({'leaderboard_public': True, 'status': 'active'})
    public = d['app'].test_client().get(f"/live/data/{d['event']}").get_json()['board']
    assert [r['penalty_text'] for r in public] == [PENALTY, '']


def test_the_judges_board_and_the_big_screen_show_the_penalty(scored, marking_page):  # noqa: F811
    page = marking_page
    for path, rows in (('judge/event', '.leaderboard-row'), ('live', '.podium-card')):
        page.goto(f"{page.url.split('/judge/')[0]}/{path}/{scored['event']}", wait_until='load')
        page.locator(rows).nth(1).wait_for(timeout=8000)
        first, second = (page.locator(rows).nth(i).inner_text() for i in (0, 1))
        assert '75' in first and PENALTY in first and 'off for time' not in second, path


def test_the_winners_email_names_the_penalty(scored, monkeypatch):
    import routes_coordinator
    d, sent = scored, []
    monkeypatch.setattr(routes_coordinator, 'send_result_email', lambda to, name, title, rank, score: sent.append(score))
    d['owner'].post(f"/coordinator/publish_results/{d['event']}")
    assert sent == [f'75 ({PENALTY})', '75']


def test_an_earlier_round_names_the_penalty_too(scored):
    d = scored
    d['db'].collection('events').document(d['event']).update({'total_rounds': 2})
    d['db'].collection('registrations').document(d['regs'][1]).update({'scores': _marks(60, 62)})
    d['owner'].post(f"/spoc/advance_round/{d['event']}", data={'mode': 'top_n', 'top_n': '1', 'round': '1'})
    earlier = _text(d['owner'].get(f"/spoc/round_panel/{d['event']}")).split('Earlier rounds')[1]
    assert re.search(rf'Team Asha 75(\.0)? {PENALTY} Went through', earlier) and earlier.count(PENALTY) == 1


# ── One place for a tie ──────────────────────────────────────────────────────

def test_a_tie_has_one_place_on_the_round_panel_and_the_results(scored):
    d = scored
    third = d['regs'][0] + '-3'
    ref = d['db'].collection('registrations').document(third)
    try:
        ref.set({**d['reg'](1), 'lead_email': 'third@test.edu', 'team_name': 'Team Chand', 'scores': _marks(40)})
        places = {}
        for path in ('spoc/round_panel', 'spoc/results'):
            table = d['owner'].get(f"/{path}/{d['event']}").get_data(as_text=True).split('<tbody>')[1].split('</tbody>')[0]
            text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', table))
            places[path] = re.findall(r'(=?\d+) (Team \w+)', text)
        assert places['spoc/round_panel'] == places['spoc/results'] == [('=1', 'Team Asha'), ('=1', 'Team Bina'), ('3', 'Team Chand')]
        ref.update({'scores': firestore.DELETE_FIELD})   # nobody marked it: no place
        assert ('3', 'Team Chand') not in re.findall(r'(=?\d+) (Team \w+)', _text(d['owner'].get(f"/spoc/round_panel/{d['event']}")))
    finally:
        ref.delete()
