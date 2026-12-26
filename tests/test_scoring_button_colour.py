"""
tests/test_scoring_button_colour.py — UPG-796. On a phone the scoring button
tapped last lost its colour until another place was tapped, so it looked
switched off: the pointer stays on it, and Bootstrap's look for a button
pointed at or pressed was stronger. With Bootstrap's own file, at a phone's
width, every scoring button keeps its colour and its white text, and a bonus
button its border.
"""
from urllib.parse import urlparse

from tests.headless import ORIGIN, _serve_static, cdn_stand_ins, chromium
from tests.test_kabaddi_premier_league import league  # noqa: F401
from tests.test_lineups_and_players import _match, _started
from tests.test_live_match import _kabaddi_knockout, _tap
from tests.test_sports_tournament import cup  # noqa: F401
from tests.test_tap_targets import PHONE

LOOK = """b => {
  const parts = c => (c.match(/[\\d.]+/g) || []).map(Number), s = getComputedStyle(b);
  const light = ([r, g, b]) => { const f = [r, g, b].map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
                                 return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const hue = ([r, g, b]) => { const hi = Math.max(r, g, b), d = hi - Math.min(r, g, b);
                               return !d ? -1 : (hi === r ? ((g - b) / d + 6) % 6 : hi === g ? (b - r) / d + 2 : (r - g) / d + 4) * 60; };
  const back = parts(s.backgroundColor), text = parts(s.color), [dark, bright] = [light(back), light(text)].sort((x, y) => x - y);
  return {back: s.backgroundColor, border: s.borderTopColor, solid: back.length === 3 || back[3] === 1, text: s.color, hue: hue(back),
          contrast: (bright + .05) / (dark + .05), faded: Number(s.opacity)};
}"""


def _started_page(d, event_id, m):
    path = f"/tournament/{event_id}/match/{m['id']}/score"
    assert d['coord'].get(path).status_code == 200                     # opens the match
    assert _tap(d['coord'], event_id, m['id'], op='phase', action='start')[0] == 200
    return d['coord'].get(path).get_data(as_text=True)


def _looks(html, which='.live-btn'):
    """{kind of point: [(what the button says, at rest, pointed at, pressed, afterwards)]}"""
    stand_ins = cdn_stand_ins()
    path = '/tournament/x/match/y/score'
    p, browser = chromium()
    try:
        page = browser.new_context(viewport=PHONE).new_page()

        def handle(route):
            url = route.request.url
            if urlparse(url).path == path:
                return route.fulfill(status=200, body=html, headers={'Content-Type': 'text/html; charset=utf-8'})
            if url in stand_ins:
                body, ctype = stand_ins[url]
                return route.fulfill(status=200, body=body, content_type=ctype,
                                     headers={'Access-Control-Allow-Origin': '*'})
            return _serve_static(route)
        page.route('**/*', handle)
        page.goto(ORIGIN + path, wait_until='load')
        page.add_style_tag(content='* { transition: none !important; }')
        assert page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--bs-blue')"), \
            "Bootstrap's file isn't there, so nothing is tested"
        # The tap itself is tested elsewhere: here only what it looks like
        page.evaluate("() => document.addEventListener('click', e => { e.stopImmediatePropagation(); e.preventDefault(); }, true)")
        found = {}
        for button in page.query_selector_all(which):
            if not button.is_visible() or not button.is_enabled():
                continue
            kind = next((c for c in button.get_attribute('class').split() if c.startswith('live-btn--')), '--bonus')
            button.scroll_into_view_if_needed()
            page.mouse.move(1, 1)
            page.evaluate("() => document.activeElement && document.activeElement.blur()")
            rest = button.evaluate(LOOK)
            button.hover()
            pointed = button.evaluate(LOOK)
            page.mouse.down()
            pressed = button.evaluate(LOOK)
            page.mouse.up()
            found.setdefault(kind.split('--')[1], []).append(
                (button.inner_text(), rest, pointed, pressed, button.evaluate(LOOK)))
        return found
    finally:
        browser.close()
        p.stop()


def _check(found):
    for kind, buttons in found.items():
        for text, rest, *touched in buttons:
            for when, look in zip(('at rest', 'pointed at', 'pressed', 'afterwards'), [rest] + touched):
                where = (kind, text, when, look)
                assert look['solid'] and look['faded'] == 1, where
                assert look['text'] == 'rgb(255, 255, 255)' and look['contrast'] >= 4.5, where
                assert abs(look['hue'] - rest['hue']) < 12, where                   # still blue, green or orange
            assert touched[1]['back'] != rest['back'], (kind, text, 'nothing shows that it is pressed')


def test_the_kabaddi_buttons_keep_their_colour_while_pressed_and_after(cup):  # noqa: F811
    event_id, _ids, m = _kabaddi_knockout(cup)
    found = _looks(_started_page(cup, event_id, m))
    assert set(found) == {'raid', 'tackle', 'extra'} and sum(map(len, found.values())) == 28
    _check(found)


def test_the_raid_by_raid_buttons_do_too(league):  # noqa: F811
    d, event_id, ids = league
    m = _match(d, event_id, ids)
    _started(d, event_id, m)
    found = _looks(d['coord'].get(f"/tournament/{event_id}/match/{m['id']}/score").get_data(as_text=True))
    assert set(found) == {'raid', 'tackle', 'extra'}
    _check(found)


def test_a_plain_score_button_does_too(cup):  # noqa: F811
    """The scorer of a sport without rules of its own (a tournament made before UPG-567)."""
    event_id, _ids = cup['event'](['Panthers', 'Wolves'])
    ref = cup['db'].collection('events').document(event_id)
    ref.update({'details': {'sport': 'Football'}})
    assert cup['owner'].post(f'/tournament/{event_id}/generate', data={'format': 'knockout'}).status_code == 302
    t = ref.get().to_dict()['tournament']
    t.pop('rules', None)
    ref.update({'tournament': t})
    found = _looks(_started_page(cup, event_id, t['matches'][0]))
    assert set(found) == {'score'} and len(found['score']) == 6
    _check(found)


def test_a_bonus_button_switched_off_again_keeps_its_border_and_words(league):  # noqa: F811
    d, event_id, ids = league
    m = _match(d, event_id, ids)
    _started(d, event_id, m)
    found = _looks(d['coord'].get(f"/tournament/{event_id}/match/{m['id']}/score").get_data(as_text=True), '.pkl-bonus-btn')
    assert len(found['bonus']) >= 2
    for text, rest, *touched in found['bonus']:
        for look in touched:
            assert look['border'] == rest['border'] != 'rgba(0, 0, 0, 0)', (text, look)
            assert look['text'] == rest['text'] and look['solid'] and look['contrast'] >= 4.5, (text, look)
