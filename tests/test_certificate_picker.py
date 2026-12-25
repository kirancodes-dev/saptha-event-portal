"""
tests/test_certificate_picker.py — UPG-824, criterion 6: choosing among more than a thousand templates, in headless
Chromium against the real portal. What suits the event comes first, then a shelf for each kind of event; a few dozen
cards are drawn at a time; a search, filters, favourites and the browser's own Back button; with the keyboard and on a phone.
"""
import json
import re
from pathlib import Path

import pytest

from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_layers import Editor

MADE = json.loads(Path('static/certstudio/templates/index.json').read_text())
INDEX, SHELVES = {t['id']: t for t in MADE['templates']}, [one['n'] for one in MADE['shelves']]
PANEL = '#cs-panel-templates '
FIND = '[data-key="template-search"]'
CARDS = "Array.from(document.querySelectorAll('.cs-gallery__list .cs-card'), el => el.dataset.template)"
ROW = "Array.from(document.querySelectorAll('[data-for-event] .cs-card'), el => el.dataset.template)"
TITLES = '.cs-gallery__shelf .cs-gallery__title'


@pytest.fixture
def chess(site):  # noqa: F811
    return dict(site, event=lambda **more: site['event'](**{'title': 'Checkmate 2026', 'event_type': 'sports_tournament', 'category': 'Sports',
                                                            'details': {'sport': 'Chess'}, **more}))


def _count(e):
    return int(re.match(r'[\d,]+', e.tab.locator('.cs-gallery__count').inner_text())[0].replace(',', ''))


def _said(key):
    t = INDEX[key]
    return re.split(r'[^a-z0-9]+', f"{t['n']} {t['k']} {t['shelf']} {t['topic']} {t['style']}".lower())


def test_what_suits_the_event_comes_first_and_only_a_few_cards_are_drawn(chess):
    with Editor(chess) as e:
        e.open('templates')
        assert e.tab.locator(TITLES).all_inner_texts() == ['For this event', *SHELVES]
        e.until(f'{ROW}.length')
        first = e.js(ROW)
        assert len(first) == 12 and all('chess' in _said(key) for key in first[:3])
        assert _count(e) == len(INDEX) and 12 <= len(e.js(CARDS)) <= 60
        # A shelf: its topics to choose from, 24 at a time
        e.tab.click(PANEL + '.cs-all[data-shelf="Sports"]')
        sports = [t for t in INDEX.values() if t['shelf'] == 'Sports']
        assert _count(e) == len(sports) and len(e.js(CARDS)) == 24
        chips = e.tab.locator('.cs-gallery__at .cs-chips button')
        assert chips.first.inner_text() == f'All {len(sports)}'
        topic = MADE['shelves'][SHELVES.index('Sports')]['topics'][1]
        of_it = {t['id'] for t in sports if t['topic'] == topic}
        chips.nth(2).click()
        assert _count(e) == len(of_it) and set(e.js(CARDS)) <= of_it
        assert e.js("document.activeElement.dataset.chip || ''") in (topic, '')
        e.tab.click('.cs-gallery__back')
        assert e.tab.locator(TITLES).count() == len(SHELVES) + 1
        assert e.js('document.activeElement.dataset.shelf') == 'Sports'
        assert e.errors == []


def test_the_search_finds_by_every_word_and_says_when_it_can_not(chess):
    with Editor(chess) as e:
        e.open('templates')
        e.tab.fill(PANEL + FIND, 'blood donation')
        found = e.js(CARDS)
        assert _count(e) >= 3 and all({'blood', 'donation'} <= set(_said(key)) for key in found)
        assert 'blood' in INDEX[found[0]]['n'].lower()
        e.tab.fill(PANEL + FIND, 'chess zebra')
        assert e.tab.locator('.cs-gallery__near').inner_text() == 'Nothing has all of these words. These come closest:'
        assert all('chess' in _said(key) for key in e.js(CARDS)[:3])
        e.tab.fill(PANEL + FIND, 'zzqq')
        assert e.js(CARDS) == [] and 'No template fits all of that.' in e.tab.locator(PANEL + '.cs-none').inner_text()
        e.tab.locator(PANEL + '.cs-none button').click()
        assert _count(e) == len(INDEX) and e.tab.input_value(PANEL + FIND) == ''
        assert e.errors == []


def test_the_filters_work_together_and_are_cleared_at_once(chess):
    with Editor(chess) as e:
        e.open('templates')
        opener = e.tab.locator(PANEL + '[data-key="template-filters"]')
        if opener.get_attribute('aria-expanded') == 'false':
            opener.click()
        e.tab.click(PANEL + '.cs-gallery__more [data-chip="Night"]')
        night = [t for t in INDEX.values() if t['style'] == 'Night']
        assert _count(e) == len(night)
        e.tab.click(PANEL + '[data-key="template-page-Portrait"]')
        assert _count(e) == sum(t['page'] == 'portrait' for t in night) > 0
        e.tab.click(PANEL + '.cs-gallery__more [data-chip="won"]')
        won = {'winner', 'runner_up', 'position', 'merit', 'special_mention'}
        assert _count(e) == sum(t['page'] == 'portrait' and (not t['for'] or t['for'][0] in won) for t in night)
        assert opener.get_attribute('aria-label') == 'Filters, 3 in use'
        e.tab.click(PANEL + '[data-key="template-clear"]')
        assert _count(e) == len(INDEX) and opener.get_attribute('aria-label') == 'Filters'
        blue = e.tab.locator(PANEL + '[data-hue="blue"]')
        blue.click()
        assert 0 < _count(e) < len(INDEX) and blue.get_attribute('aria-pressed') == 'true'
        assert e.errors == []


def test_favourites_and_those_used_lately_have_rows_of_their_own(chess):
    with Editor(chess) as e:
        e.open('templates')
        e.tab.fill(PANEL + FIND, 'chess')
        liked, used = e.js(CARDS)[:2]
        e.tab.locator(f'.cs-cell:has([data-template="{liked}"])').hover()
        e.tab.click(f'[data-love="{liked}"]')
        assert e.tab.locator(f'[data-love="{liked}"]').get_attribute('aria-pressed') == 'true'
        e.tab.click(f'[data-template="{used}"]')
        e.until(f'CertStudio.state.doc.about === "{used}"')
        e.tab.fill(PANEL + FIND, '')
        assert e.tab.locator(TITLES).all_inner_texts()[:3] == ['For this event', 'Your favourites', 'Used lately']
        for name, key in (('Your favourites', liked), ('Used lately', used)):
            row = e.tab.locator('.cs-gallery__shelf', has=e.tab.locator('.cs-gallery__title', has_text=name))
            row.scroll_into_view_if_needed()
            row.locator(f'[data-template="{key}"]').wait_for()
            assert row.locator('.cs-card').count() == 1
        assert e.errors == []


def test_with_the_keyboard_alone(chess):
    with Editor(chess) as e:
        e.open('templates')
        e.until(f'{ROW}.length')
        e.tab.locator('[data-for-event] .cs-card').first.focus()
        at = 'document.activeElement.dataset.template'
        first = e.js(ROW)
        e.tab.keyboard.press('ArrowRight')
        assert e.js(at) == first[1]
        e.tab.keyboard.press('ArrowLeft')
        assert e.js(at) == first[0]
        # The buttons on the card in use come next; then the row is over, not eleven more cards
        e.tab.keyboard.press('Tab')
        assert e.js('document.activeElement.dataset.like') == first[0]
        e.tab.keyboard.press('Tab')
        assert e.js('document.activeElement.dataset.love') == first[0]
        e.tab.keyboard.press('Tab')
        assert e.js("!document.activeElement.closest('[data-for-event] .cs-strip')")
        e.tab.locator('[data-for-event] .cs-card').first.focus()
        e.tab.keyboard.press('ArrowDown')
        assert e.js(at) and e.js(at) not in first[:1]
        e.tab.locator(f'[data-template="{first[0]}"]').first.focus()
        e.tab.keyboard.press('Enter')
        e.until(f'CertStudio.state.doc.about === "{first[0]}"')
        assert e.errors == []


def test_on_the_page_with_the_designs_the_browsers_back_leads_back(chess):
    with Editor(chess) as e:
        base, event_id = re.match(r'(.*)/certificates/events/([^/]+)/', e.tab.url).groups()
        e.tab.goto(f'{base}/certificates/studio?event={event_id}')
        e.tab.wait_for_selector('.cs-gallery__shelf')
        e.tab.locator('.cs-all[data-shelf="Festivals"]').click()
        assert _count(e) == sum(t['shelf'] == 'Festivals' for t in INDEX.values())
        e.tab.locator('.cs-cards .cs-like').first.evaluate('b => b.click()')
        assert e.tab.locator('.cs-gallery__alike').count() == 1
        e.tab.go_back()
        e.until("!document.querySelector('.cs-gallery__alike') && document.querySelector('.cs-gallery__at')")
        e.tab.go_back()
        e.until("document.querySelectorAll('.cs-gallery__shelf').length > 9")
        assert e.js('document.activeElement.dataset.shelf') == 'Festivals'
        assert e.errors == []


def test_on_a_phone_nothing_is_wider_than_the_page(chess):
    with Editor(chess, phone=True) as e:
        e.open('templates')
        fits = 'document.documentElement.scrollWidth <= innerWidth'
        assert e.js(fits) and e.tab.locator(TITLES).count() == len(SHELVES) + 1
        # A row is swept sideways within itself
        assert e.js("(() => { const s = document.querySelector('[data-for-event] .cs-strip'); return s.scrollWidth > s.clientWidth && s.clientWidth <= innerWidth; })()")
        for button in ('.cs-all[data-shelf="Culture"]', '[data-key="template-filters"]'):
            box = e.tab.locator(PANEL + button).bounding_box()
            assert box['height'] >= 30 and box['width'] >= 44, button
        e.tab.locator(PANEL + '.cs-all[data-shelf="Culture"]').tap()
        assert e.js(fits) and _count(e) == sum(t['shelf'] == 'Culture' for t in INDEX.values())
        e.tab.locator('.cs-cards .cs-card').first.tap()
        e.until("CertStudio.state.doc.about !== 'event-robot-design'")
        assert e.errors == []
