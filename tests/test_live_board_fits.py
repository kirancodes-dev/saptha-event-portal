"""
tests/test_live_board_fits.py — the live leaderboard's header and podium at
both sizes and its LIVE or Final badge (UPG-649), and the hackathon page's
email choice (UPG-650).
"""
import datetime

import pytest

from tests import headless
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user

OVERLAP = """() => {
  const seen = [...document.querySelectorAll('.page-back-float, .hdr-logo, .hdr-brand, .hdr-event, .round-pill, .live-badge, .fullscreen-btn')]
    .filter(e => e.getClientRects().length).map(e => [e.className, e.getBoundingClientRect()]);
  const hits = [];
  seen.forEach(([a, r], i) => seen.slice(i + 1).forEach(([b, q]) => {
    if (r.left < q.right - 1 && q.left < r.right - 1 && r.top < q.bottom - 1 && q.top < r.bottom - 1) hits.push(a + ' / ' + b);
  }));
  return hits;
}"""


@pytest.fixture
def scored(real_app):
    app, db = real_app
    email = f"{_unique('board')}@test.edu"
    _user(db, email, 'ClubSPOC', name='Board')
    day = datetime.date.today().isoformat()
    event_id = _create_event(_login(app, email, 'ClubSPOC'), db, 'Debate: Social Media and Democracy', day, team=False)
    ref = db.collection('events').document(event_id)
    ref.update({'status': 'registration_open', 'visibility': 'public', 'end_date': day, 'leaderboard_public': True})
    import services_leaderboard
    services_leaderboard.set_public(db, event_id, True, email)
    regs = []
    for n, name in enumerate(('Pooja Kulkarni', 'Pranav Patil', 'Rahul Naidu', 'Harsha Rao')):
        reg = db.collection('registrations').document()
        reg.set({'event_id': event_id, 'lead_name': name, 'lead_email': f'{_unique("p")}@test.edu', 'status': 'Confirmed',
                 'attendance': 'Present', 'scores': {'j1@test.edu': {'total': 90 - n, 'raw_total': 90 - n, 'judge_name': 'Judy'}}})
        regs.append(reg.id)
    yield {'app': app, 'db': db, 'id': event_id, 'ref': ref, 'email': email}
    for reg_id in regs:
        db.collection('registrations').document(reg_id).delete()
    ref.delete()
    db.collection('users').document(email).delete()


def test_the_badge_says_live_then_final(scored):
    client = scored['app'].test_client()
    page = client.get(f"/live/{scored['id']}").get_data(as_text=True)
    assert '>LIVE<' in page and '>Final<' not in page
    assert client.get(f"/live/data/{scored['id']}").get_json()['over'] is False
    past = (datetime.date.today() - datetime.timedelta(days=9)).isoformat()
    scored['ref'].update({'date': past, 'end_date': past, 'reg_deadline': past, 'status': 'completed'})
    page = client.get(f"/live/{scored['id']}").get_data(as_text=True)
    assert '>Final<' in page and '>LIVE<' not in page
    assert client.get(f"/live/data/{scored['id']}").get_json()['over'] is True


def test_nothing_overlaps_and_the_three_places_are_on_the_screen(scored):
    play, browser = headless.chromium()
    try:
        with headless.live_server(scored['app']) as server:
            for width, height in ((1440, 860), (390, 844)):
                page = browser.new_context(viewport={'width': width, 'height': height}).new_page()
                page.goto(f"{server.url}/live/{scored['id']}", wait_until='load')
                page.locator('.podium-card').nth(2).wait_for(timeout=8000)
                assert page.evaluate(OVERLAP) == [], width
                cards = page.evaluate("""() => [...document.querySelectorAll('.podium-card')].map(e => {
                    const r = e.getBoundingClientRect(); return [r.left >= 0, r.right <= innerWidth, r.width > 90]})""")
                assert cards == [[True, True, True]] * 3, width
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    finally:
        browser.close()
        play.stop()


def test_the_hackathons_email_choice_is_readable(scored):
    scored['ref'].update({'event_type': 'hackathon'})
    play, browser = headless.chromium()
    try:
        with headless.live_server(scored['app']) as server:
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.goto(f'{server.url}/login?role=ClubSPOC', wait_until='load')
            page.evaluate("""async ([email, password]) => {
                const form = new FormData(document.querySelector('form[action*="login"], form'));
                form.set('role', 'ClubSPOC'); form.set('email', email); form.set('password', password);
                await fetch('/login', {method: 'POST', body: form});
            }""", [scored['email'], PASSWORD])
            for width in (1440, 390):
                page.set_viewport_size({'width': width, 'height': 900})
                page.goto(f"{server.url}/spoc/hackathon/{scored['id']}", wait_until='load')
                box = page.evaluate("""() => { const s = document.getElementById('emailMode'), c = getComputedStyle(s), r = s.getBoundingClientRect();
                    const pen = document.createElement('canvas').getContext('2d'); pen.font = c.font;
                    const arrow = parseFloat(c.backgroundPositionX.match(/([\\d.]+)px/)[1]) + parseFloat(c.backgroundSize);
                    return {text: pen.measureText(s.selectedOptions[0].text).width,
                            room: r.width - parseFloat(c.paddingLeft) - Math.max(arrow, parseFloat(c.paddingRight)), arrow, right: r.right}}""")
                assert box['right'] <= width
                if width == 1440:                                   # and the submission form's field types (UPG-652)
                    assert page.evaluate("""() => { const pen = document.createElement('canvas').getContext('2d');
                        return [...document.querySelectorAll('[data-field-row] select')].flatMap(s => { const c = getComputedStyle(s); pen.font = c.font;
                            const room = s.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight);
                            return [...s.options].filter(o => pen.measureText(o.text).width > room).map(o => o.text) }) }""") == []
                    assert box['arrow'] >= 20 and box['text'] <= box['room'], box      # the arrow's own place
    finally:
        browser.close()
        play.stop()
