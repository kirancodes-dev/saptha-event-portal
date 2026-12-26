"""
tests/test_short_phone_pages.py — the pages people open first, on a phone:
UPG-715 an event that is on now shows its state beside "Live now", not under it.
UPG-716 the events page: short cards, and every filter in a few rows.
UPG-717 the organiser's first tour: every step's button can be read, and nothing floats over it.
UPG-718 the calendar page says each event once on a phone, in plain words.
"""
import datetime
import re

import pytest

from tests import headless
from tests.test_consoles_open_well import many  # noqa: F401
from tests.test_integration_flow import _create_event, _login, _unique, _user

SIZES = [(360, 640), (390, 844)]
SHOWN = "s => [...document.querySelectorAll(s)].filter(e => e.offsetParent !== null).length"


@pytest.fixture
def site(real_app):
    """Three events coming up and one with an act on stage, with a visitor's browser."""
    app, db = real_app
    spoc = f"{_unique('short')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(app, spoc, 'ClubSPOC')
    today = datetime.date.today()
    ids = [_create_event(client, db, _unique('Short'), (today + datetime.timedelta(days=5 + n)).isoformat(), team=False)
           for n in range(4)]
    ref = db.collection('events').document
    ref(ids[0]).update({'date': today.isoformat(), 'start_time': '00:00', 'time': '00:00', 'end_date': today.isoformat(),
                        'end_time': '23:59', 'reg_deadline': today.isoformat(), 'category': 'Cultural',
                        'event_type': 'cultural_competition',
                        'stage': {'acts': [{'id': 'a1', 'title': 'Opening act', 'status': 'on_stage'}]}})
    play, browser = headless.chromium()
    try:
        with headless.live_server(app) as server:
            def page(width=360, height=640, scripts=True):
                p = browser.new_context(viewport={'width': width, 'height': height}, java_script_enabled=scripts).new_page()
                return p
            yield {'page': page, 'url': server.url, 'ids': ids, 'db': db, 'app': app, 'spoc': client}
    finally:
        browser.close()
        play.stop()
        for event_id in ids:
            ref(event_id).delete()
        db.collection('users').document(spoc).delete()


def _overlaps(page, card):
    """Whether any two of a card's marks are written on top of each other."""
    return page.evaluate("""s => { const c = document.querySelector(s);
        const r = [...c.querySelectorAll('.ev-cat, .ev-live-badge, .ev-reg-badge, .ev-deadline')].map(e => e.getBoundingClientRect());
        return r.some((a, i) => r.some((b, j) => j > i && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom))}""", card)


# ── UPG-715 ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('width,height', SIZES + [(1280, 800)])
def test_live_now_and_the_registration_state_are_both_readable(site, width, height):
    page = site['page'](width, height)
    page.goto(site['url'] + '/', wait_until='load')
    card = f'.ev-card:has(a[href*="{site["ids"][0]}"])'
    assert page.locator(f'{card} .ev-live-badge').count() == 1 and page.locator(f'{card} .ev-deadline').count() == 1
    assert not _overlaps(page, card)


# ── UPG-716 ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('width,height', SIZES)
def test_an_event_is_a_short_card_on_a_phone(site, width, height):
    page = site['page'](width, height)
    page.goto(site['url'] + '/events', wait_until='load')
    boxes = page.evaluate("[...document.querySelectorAll('.ev-card')].map(c => c.getBoundingClientRect().height)")
    assert len(boxes) >= 4 and max(boxes) <= 260, boxes
    # The first event is in reach of the first screen, with its category, state, date, place and button
    first = page.locator('.ev-card').first
    assert first.bounding_box()['y'] < height * 0.7
    assert all(first.locator(s).first.is_visible() for s in ('.ev-cat', '.ev-deadline', '.ev-meta', '.btn-reg'))
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    # The same card on a computer keeps its banner
    wide = site['page'](1280, 800)
    wide.goto(site['url'] + '/events', wait_until='load')
    assert wide.locator('.ev-banner').first.bounding_box()['height'] > 120


def test_a_card_with_a_picture_keeps_its_picture(site):
    site['db'].collection('events').document(site['ids'][1]).update({'banner_url': '/static/img/campus-800.webp'})
    page = site['page']()
    page.goto(site['url'] + '/', wait_until='load')
    heights = []
    for event_id in site['ids'][1:3]:      # each one searched for: a full portal doesn't show every event at once
        page.fill('#evSearch', site['db'].collection('events').document(event_id).get().to_dict()['title'])
        banner = page.locator(f'.ev-card:has(a[href*="{event_id}"]) .ev-banner')
        banner.wait_for(state='visible')
        heights.append(banner.evaluate('e => e.offsetHeight'))
    assert heights[0] > 120 and heights[1] <= 60, heights


@pytest.mark.parametrize('path,form', [('/events', '#events-filter-form'), ('/calendar', '#calFilterForm')])
def test_a_phone_has_every_filter_in_view_in_a_few_rows(site, path, form):
    page = site['page']()
    page.goto(site['url'] + path, wait_until='load')
    boxes = page.evaluate("""f => [...document.querySelectorAll(f + ' select, ' + f + ' input:not([type=checkbox])')].map(e => {
        const r = e.getBoundingClientRect(); return {name: e.name, w: r.width, h: r.height, says: e.tagName === 'SELECT' ? e.options[0].text : e.placeholder,
        label: (e.labels[0] || {}).innerText}; })""", form)
    assert len(boxes) == 4 and all(b['w'] > 120 and b['h'] >= 38 and b['label'] and len(b['says']) > 5 for b in boxes), boxes
    assert page.locator(form).bounding_box()['height'] <= 215
    # A computer keeps the words above each box
    wide = site['page'](1280, 800)
    wide.goto(site['url'] + path, wait_until='load')
    assert wide.locator(f'{form} label.form-label').first.bounding_box()['width'] > 20


# ── UPG-718 ──────────────────────────────────────────────────────────────────

def test_the_calendar_says_each_event_once_on_a_phone(site):
    page = site['page']()
    page.goto(site['url'] + '/calendar', wait_until='load')
    button = page.locator('#calCards .fold-btn')
    assert page.evaluate(SHOWN, '.ev-list-item') == 0 and button.get_attribute('aria-expanded') == 'false'
    button.click()
    assert page.evaluate(SHOWN, '.ev-list-item') >= 4 and button.get_attribute('aria-expanded') == 'true'
    plain = site['page'](360, 640, scripts=False)            # no scripts: no calendar either, so the list is open
    plain.goto(site['url'] + '/calendar', wait_until='load')
    assert plain.evaluate(SHOWN, '.ev-list-item') >= 4 and not plain.locator('#calCards .fold-btn').is_visible()
    wide = site['page'](1280, 800)
    wide.goto(site['url'] + '/calendar', wait_until='load')
    assert wide.evaluate(SHOWN, '.ev-list-item') >= 4 and not wide.locator('#calCards .fold-btn').is_visible()


def test_the_calendars_own_list_gets_no_second_filter_box(site):
    """The calendar draws its list as a table, which got a "Type to filter" box in the middle of it."""
    page = site['page']()
    page.goto(site['url'] + '/calendar', wait_until='load')
    made = page.evaluate("""() => { const rows = '<table><tbody>' + '<tr><td>An event</td></tr>'.repeat(9) + '</tbody></table>';
        document.body.insertAdjacentHTML('beforeend', '<div class="fc" id="own">' + rows + '</div><div id="other">' + rows + '</div>');
        window.SE_LiveFilter.setupTables(document);
        return ['own', 'other'].map(id => document.getElementById(id).querySelectorAll('.table-filter').length); }""")
    assert made == [0, 1]


def test_the_calendar_in_plain_words(site):
    visitor = site['app'].test_client().get('/calendar').get_data(as_text=True)
    mine = site['spoc'].get('/calendar').get_data(as_text=True)
    assert 'My events in my own calendar' in mine and re.search(r'href="/calendar/feed\.ics\?token=', mine)
    assert '/calendar/feed.ics' not in visitor                # an empty calendar
    for page in (visitor, mine):
        assert not re.search(r'>\s*(Personal )?\.ics', re.sub(r'<i [^>]*></i>', '', page)) and 'All events' in page
    chosen = site['app'].test_client().get('/calendar?fee=free').get_data(as_text=True)
    assert 'Events that match' in chosen and '>Clear</a>' in chosen and '>Clear</a>' not in visitor


# ── UPG-717 ──────────────────────────────────────────────────────────────────

LOOK = """() => {
    const el = document.querySelector('.tour-highlight'), rgb = c => (c.match(/[\\d.]+/g) || []).map(Number);
    const light = c => { const f = rgb(c).slice(0, 3).map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
                         return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
    let words = [...el.querySelectorAll('*'), el].filter(e => e.offsetParent && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()));
    if (!words.length) words = [...el.querySelectorAll('i, svg')].filter(e => e.offsetParent);
    // the colour behind the words, see-through layers mixed in
    const behind = e => { const over = []; let b = e, c;
        for (; b; b = b.parentElement) { c = rgb(getComputedStyle(b).backgroundColor); if (c.length === 3 || c[3] > 0) over.push(c); if (c.length === 3) break; }
        return 'rgb(' + over.reverse().reduce((under, c) => c.length === 3 ? c : under.map((v, i) => v + (c[i] - v) * c[3]), [255, 255, 255]).join(',') + ')'; };
    const contrast = e => { const [x, y] = [light(getComputedStyle(e).color), light(behind(e))].sort((p, q) => q - p);
        return (x + .05) / (y + .05); };
    // over the grey: every box that makes a layer of its own around the step is above it
    const grey = +getComputedStyle(document.getElementById('tour-overlay')).zIndex;
    let under = false;
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const c = getComputedStyle(p), layer = c.zIndex !== 'auto' || c.transform !== 'none' || c.opacity !== '1' || c.filter !== 'none'
            || c.animationName !== 'none' && c.animationFillMode !== 'none';
        if (layer && !(+c.zIndex > grey)) under = p.className || p.id;
    }
    const covered = [...document.querySelectorAll('#tour-tooltip button')].filter(b => b.offsetParent && getComputedStyle(b).visibility !== 'hidden')
        .filter(b => { const r = b.getBoundingClientRect(); return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) !== b; }).length;
    return {title: document.getElementById('tour-title').innerText, contrast: Math.min(...words.map(contrast)), under, covered,
            faint: words.filter(e => contrast(e) < 3).map(e => (e.innerText || e.className).trim().slice(0, 30) + ' ' + getComputedStyle(e).color),
            wide: el.scrollWidth - el.clientWidth};
}"""


@pytest.mark.parametrize('width,height,theme', [(360, 640, 'light'), (360, 640, 'dark'), (1440, 860, 'light')])
def test_every_step_of_the_tour_can_be_read_and_pressed(many, width, height, theme):  # noqa: F811
    page = many['page']('ClubSPOC', width, height)
    page.evaluate("t => localStorage.setItem('ds-theme', t)", theme)
    page.goto(many['url'] + '/spoc/dashboard', wait_until='load')
    page.locator('#tour-tooltip').wait_for(state='visible', timeout=6000)
    steps = []
    for _ in range(12):
        page.wait_for_timeout(350)
        steps.append(page.evaluate(LOOK))
        last = page.locator('#tour-btn-next').inner_text() == 'Finish'
        page.locator('#tour-btn-next').click()
        if last:
            break
    assert len(steps) >= 8, steps
    bad = [(s['title'], s['faint'], s['under'], s['covered']) for s in steps if s['contrast'] < 3 or s['under'] or s['covered']]
    assert not bad, bad
    assert [s['wide'] for s in steps if s['title'] == 'This event in numbers'] == [0], steps
    page.wait_for_timeout(400)
    assert page.evaluate("document.querySelectorAll('.tour-highlight').length") == 0
    assert not page.evaluate("document.body.classList.contains('tour-on')")
