"""
tests/test_dictated_marks.py — UPG-694: "Dictate Score" never filled in a mark.
The page sends each criterion with its own maximum, and the server read them as
plain names out of 100. Marks are read for each criterion, within its maximum,
with a Gemini key and without one, and the sliders move to them.
"""
import datetime
import json

import pytest

from tests import headless
from tests.test_integration_flow import _create_event, _login, _unique, _user

CRITERIA = [{'name': 'Innovation', 'description': 'New ideas', 'max_score': 10},
            {'name': 'Demo', 'description': 'It works', 'max_score': 20}]
# What the page needs from the outside: Bootstrap's window, and a voice
STAND_INS = """
window.bootstrap = {Modal: class {
  constructor(el) { this.el = el; }
  show() { this.el.classList.add('show'); this.el.style.display = 'block'; }
  hide() { this.el.classList.remove('show'); this.el.style.display = 'none'; }
  static getInstance() { return null; }
}};
window.SpeechRecognition = window.webkitSpeechRecognition = function () {
  this.start = () => { this.onstart(); setTimeout(() => { this.onresult({results: [[{transcript: window.SAID}]]}); this.onend(); }, 20); };
  this.stop = () => {};
};"""


@pytest.fixture
def marking(real_app):
    """An event with two teams for one judge, criteria of 10 and 20 marks."""
    app, db = real_app
    spoc, judge = f"{_unique('dictspoc')}@test.edu", f"{_unique('dictjudge')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    _user(db, judge, 'Judge')
    event_id = _create_event(_login(app, spoc, 'ClubSPOC'), db, _unique('Dictated'), datetime.date.today().isoformat(), team=False)
    db.collection('events').document(event_id).update({
        'status': 'in_progress', 'judging_criteria': CRITERIA, 'open_hall_mode': True,
        'staff': [{'name': 'Judy', 'email': judge, 'role': 'Judge'}]})
    regs = []
    for name in ('Team Asha', 'Team Bina'):
        regs.append(_unique('REG'))
        db.collection('registrations').document(regs[-1]).set({
            'event_id': event_id, 'lead_email': f"{_unique('dict')}@test.edu", 'lead_name': 'Lead', 'team_name': name,
            'status': 'Confirmed', 'attendance': 'Present', 'payment_status': 'Free'})
    yield {'app': app, 'db': db, 'event': event_id, 'regs': regs, 'judge': judge, 'client': _login(app, judge, 'Judge'),
           'spoc': spoc, 'owner': _login(app, spoc, 'ClubSPOC'),
           'reg': lambda i: db.collection('registrations').document(regs[i]).get().to_dict()}
    for reg in regs:
        db.collection('registrations').document(reg).delete()
    db.collection('events').document(event_id).delete()
    for email in (spoc, judge):
        db.collection('users').document(email).delete()


@pytest.fixture
def marking_page(marking):
    """The judge's page in a phone's browser, signed in."""
    play, browser = headless.chromium()
    try:
        with headless.live_server(marking['app']) as server:
            context = browser.new_context(viewport={'width': 360, 'height': 640})
            cookie = marking['client'].get_cookie('session')
            context.add_cookies([{'name': 'session', 'value': cookie.value, 'url': server.url}])
            context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(server.url) else route.abort())
            page = context.new_page()
            page.add_init_script(STAND_INS)
            page.goto(f"{server.url}/judge/event/{marking['event']}", wait_until='load')
            yield page
    finally:
        browser.close()
        play.stop()


def _heard(marking, said, criteria=CRITERIA):
    resp = marking['client'].post('/judge/speech-to-score', json={'transcript': said, 'criteria': criteria})
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()['result']


# ── Criterion 1: both marks, never over a criterion's maximum, key or no key ──

@pytest.mark.parametrize('said', [
    'give Innovation 8 Demo 17 remarks good work',
    'innovation score 8 out of 10, demo score 17 out of 20. Comments: good work',
    '8 for innovation and 17 for the demo, remarks good work',
    '8 points for innovation 17 marks for demo remarks is good work',
    'Innovation eight, demo is 17, remarks good work',
])
def test_a_spoken_sentence_fills_in_both_marks_without_a_key(marking, monkeypatch, said):
    monkeypatch.setitem(marking['app'].config, 'GEMINI_API_KEY', '')
    result = _heard(marking, said)
    assert result['scores'] == {'Innovation': 8, 'Demo': 17} and result['remarks'].lower() == 'good work'


def test_a_mark_over_the_maximum_is_left_out_and_said(marking, monkeypatch):
    monkeypatch.setitem(marking['app'].config, 'GEMINI_API_KEY', '')
    result = _heard(marking, 'innovation 85 demo 20')
    assert result['scores'] == {'Demo': 20}
    assert 'Innovation is out of 10' in result['message'] and '85' in result['message']


def test_a_criterion_without_a_mark_does_not_take_the_next_ones(marking, monkeypatch):
    monkeypatch.setitem(marking['app'].config, 'GEMINI_API_KEY', '')
    result = _heard(marking, 'the innovation was good, demo 17')
    assert result['scores'] == {'Demo': 17} and 'Innovation' in result['message']
    assert _heard(marking, 'innovation is one of the best, 12 for demo')['scores'] == {'Demo': 12}
    assert _heard(marking, 'innovation 8.5 for demo 17')['scores'] == {'Innovation': 8.5, 'Demo': 17}
    nothing = _heard(marking, 'a very good team')
    assert nothing['scores'] == {} and 'No marks' in nothing['message'] and nothing['remarks'] == 'a very good team'


def test_with_a_key_each_criterion_has_its_own_maximum(marking, monkeypatch):
    import services_gemini
    asked, answers = [], []

    class Reply:
        def __init__(self, text):
            self.text = text
    monkeypatch.setitem(marking['app'].config, 'GEMINI_API_KEY', 'gm-test')
    monkeypatch.setattr(services_gemini, 'ask', lambda client, prompt, **k: asked.append(prompt) or Reply(answers.pop(0)))
    answers.append(json.dumps({'scores': {'innovation': 8, 'Demo': '17'}, 'remarks': 'good work'}))
    assert _heard(marking, 'eight and seventeen')['scores'] == {'Innovation': 8, 'Demo': 17}
    assert 'out of 100' not in asked[0] and 'Innovation (out of 10)' in asked[0] and 'Demo (out of 20)' in asked[0]
    answers.append(json.dumps({'scores': {'Innovation': 80, 'Demo': None, 'Other': 5}, 'remarks': None}))
    over = _heard(marking, 'eighty')
    assert over['scores'] == {} and 'Innovation is out of 10' in over['message'] and over['remarks'] == ''
    answers.append('sorry, I could not')       # an answer that isn't marks: the simple reading
    assert _heard(marking, 'innovation 8 demo 17')['scores'] == {'Innovation': 8, 'Demo': 17}


# ── Criterion 2: in the browser, the sliders move ────────────────────────────

def test_the_sliders_move_to_the_dictated_marks(marking, marking_page):
    page = marking_page
    page.locator('.btn-score-sm').first.click()
    hint = page.locator('#scoreModalBody').inner_text()
    assert '85' not in hint and '90' not in hint and 'Innovation 8, Demo 16' in hint      # within each maximum
    page.evaluate("window.SAID = 'innovation 7 demo 18 remarks good work'")
    page.locator('#micBtn').click()
    page.locator('#dictationStatus', has_text='Check the marks, then save.').wait_for(timeout=5000)
    sliders = page.eval_on_selector_all('.criteria-slider', 'all => all.map(s => [s.dataset.target, s.value])')
    assert sliders == [['score-Innovation', '7'], ['score-Demo', '18']]
    assert page.input_value('#score-Innovation') == '7' and page.input_value('#remarksField') == 'good work'
    assert page.locator('#totalDisplay').inner_text() == '25 / 30'
