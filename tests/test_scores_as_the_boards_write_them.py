"""
tests/test_scores_as_the_boards_write_them.py — UPG-748: the projector board
wrote "/100" on every score and cut long names in two. UPG-756: the organiser's
result summaries and event report showed another score than the boards, each
judge's average per criterion "/100", and gave a tie two places.
"""
import re

import pytest

import services_leaderboard
from routes_ai_matching import _build_score_block, _build_summary_prompt
from tests import headless
from tests.test_athletics_chess import meet_event  # noqa: F401
from tests.test_dictated_marks import marking  # noqa: F401
from tests.test_sport_places import chess_event  # noqa: F401


def _mark(innovation, demo):
    total = innovation + demo
    return {'details': {'Innovation': innovation, 'Demo': demo}, 'total': round(total / 2, 1), 'raw_total': total,
            'remarks': '', 'judge_name': 'Judy'}


@pytest.fixture
def out_of_30(marking):  # noqa: F811
    """Criteria of 10 and 20 marks: Team Asha has 25.5, Team Bina 24."""
    regs = marking['db'].collection('registrations')
    regs.document(marking['regs'][0]).update({'scores': {'j@test.edu': _mark(8.5, 17)}})
    regs.document(marking['regs'][1]).update({'scores': {'j@test.edu': _mark(8.0, 16.0)}})
    services_leaderboard.set_public(marking['db'], marking['event'], True, marking['spoc'])
    return marking


@pytest.fixture
def board(real_app):
    """The big screen in a browser: board(event id, width, height) -> page."""
    play, browser = headless.chromium()
    try:
        with headless.live_server(real_app[0]) as server:
            def show(event_id, width=1440, height=860):
                page = browser.new_context(viewport={'width': width, 'height': height}).new_page()
                page.goto(f'{server.url}/live/{event_id}', wait_until='load')
                page.locator('.podium-card').first.wait_for(timeout=8000)
                return page
            yield show
    finally:
        browser.close()
        play.stop()


def _words(resp):
    page = re.sub(r'<(script|style)\b.*?</\1>', ' ', resp.get_data(as_text=True), flags=re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', page))


# ── UPG-748: the big screen ──────────────────────────────────────────────────

def test_whole_marks_have_no_point_zero():
    assert [services_leaderboard.score_text(s) for s in (83.0, 83, 24.5, 0.0, 66.67)] == ['83', '83', '24.5', '0', '66.67']


def test_an_event_marked_out_of_30_shows_its_own_marks(out_of_30, board):
    page = board(out_of_30['event'])
    assert page.locator('.podium-score').all_inner_texts() == ['25.5', '24']
    assert '100' not in page.locator('#podiumRow').inner_text()


def test_a_chess_event_shows_points(chess_event, board):  # noqa: F811
    d = chess_event
    d['db'].collection('events').document(d['event_id']).update({'status': 'in_progress', 'visibility': 'public'})
    services_leaderboard.set_public(d['db'], d['event_id'], True, 'spoc@test.edu')
    page = board(d['event_id'])
    scores = page.locator('.podium-score').all_inner_texts()
    assert len(scores) == 3 and all(re.fullmatch(r'[\d½.]+ points?', s) for s in scores), scores
    assert '/100' not in page.locator('body').inner_text()


# A word cut in two: its letters stand on more than one line (a line may end at a hyphen)
CUT = """() => [...document.querySelectorAll('.podium-team, .podium-lead')].flatMap(el => {
  const text = el.firstChild; if (!text) return [];
  return [...text.data.matchAll(/[^\\s-]+-?/g)].filter(w => {
    const r = document.createRange(); r.setStart(text, w.index); r.setEnd(text, w.index + w[0].length);
    return new Set([...r.getClientRects()].map(b => Math.round(b.top))).size > 1;
  }).map(w => w[0]); })"""
OUTSIDE = """() => [...document.querySelectorAll('.podium-card')].filter(c => {
  const box = c.getBoundingClientRect();
  return box.left < 0 || box.right > innerWidth + 1 || [...c.children].some(e => e.scrollWidth > e.clientWidth + 1); }).length"""


@pytest.mark.parametrize('width,height', ((360, 640), (390, 844), (1440, 860), (1920, 1080)))
def test_a_long_name_fits_its_place_and_no_word_is_cut(out_of_30, board, width, height):
    regs = out_of_30['db'].collection('registrations')
    regs.document(out_of_30['regs'][0]).update({'team_name': 'Dharmasthala Technopreneurs', 'lead_name': 'Venkatasubramanian Krishnamurthy'})
    regs.document(out_of_30['regs'][1]).update({'team_name': 'The Inter-Departmental Quantum Champions of Bengaluru'})
    page = board(out_of_30['event'], width, height)
    assert page.evaluate(CUT) == []
    assert page.evaluate(OUTSIDE) == 0
    assert page.evaluate("Math.min(...[...document.querySelectorAll('.podium-team')].map(e => parseFloat(getComputedStyle(e).fontSize)))") >= 9
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')


# ── UPG-756: the summaries and the report ────────────────────────────────────

def _summary(d):
    return _words(d['owner'].get(f"/ai/results_page/{d['event']}"))


def test_the_summaries_and_the_report_show_the_boards_score(out_of_30):
    d = out_of_30
    page = _summary(d)
    assert page.count('25.5') == 2 and re.search(r'Rank 1 Team Asha (Lead )?25\.5 ', page)     # its place, and its row
    assert '/100' not in page and '12.8' not in page and '24.0' not in page
    report = _words(d['owner'].get(f"/spoc/ai_report/{d['event']}"))
    assert '/100' not in report and '25.5' in report and '24.0' not in report
    assert 'an average score of 24.8 and a top score of 25.5 .' in report


def test_a_time_penalty_and_a_tie_are_as_on_the_boards(out_of_30):
    d = out_of_30
    d['db'].collection('registrations').document(d['regs'][0]).update({'penalty': 1.5})      # both now have 24
    d['app'].config['GEMINI_API_KEY'] = ''
    board = {r['id']: (r['rank'], r['score_text']) for r in services_leaderboard.for_event(d['db'], d['event'])}
    assert sorted(board.values()) == [(1, '24'), (1, '24')]
    assert '25.5' not in _summary(d)
    made = d['owner'].post(f"/ai/generate_summaries/{d['event']}").get_json()
    assert made['status'] == 'ok' and [t['rank'] for t in made['teams']] == [1, 1]
    assert [d['reg'](i)['ai_summary']['headline'] for i in (0, 1)] == ['Rank #1, average score 24'] * 2


def test_the_writer_is_told_what_the_marks_are_out_of(out_of_30):
    d = out_of_30
    event = d['db'].collection('events').document(d['event']).get().to_dict()
    block = _build_score_block(d['reg'](0), event['judging_criteria'])
    assert (block['avg_total'], block['crit_avgs']) == (25.5, {'Innovation': 8.5, 'Demo': 17.0})
    prompt = _build_summary_prompt('X', event['judging_criteria'], [
        {'reg_id': 'r', 'team_name': 'Asha', 'lead_name': 'A', 'rank': 1, 'score_block': block}], 'Technical')
    assert 'Average Score: 25.5 of 30' in prompt and 'Innovation: 8.5 of 10' in prompt and 'Demo: 17.0 of 20' in prompt
    assert '/100' not in prompt
