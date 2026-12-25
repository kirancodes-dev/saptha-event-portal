"""
tests/test_certificate_more_templates.py — UPG-819: templates in the styles people look for (waves with a gold
edge, medals on ribbons, cut corners, old diplomas, posters, screens, notes by hand, the state's and the country's
days), and "More like this" in the gallery, in headless Chromium against the real portal. What every template must
keep to (its words, its place for the code, how it prints) is in tests/test_certificate_studio_library.py.
"""
import json
from pathlib import Path

import pytest

from certstudio import checks, document
from certstudio.templates import bharat, gilded, handwritten, poster, screens, vintage, waves
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_layers import Editor

SETS = {'waves': waves, 'gilded': gilded, 'vintage': vintage, 'poster': poster, 'screens': screens,
        'handwritten': handwritten, 'bharat': bharat}
INDEX = {t['id']: t for t in json.loads(Path('static/certstudio/templates/index.json').read_text())['templates']}
SHOWN = "Array.from(document.querySelectorAll('.cs-gallery__list .cs-card'), el => el.dataset.template)"


# ── Criterion 1: complete, with the longest name, on both pages ─────────────

@pytest.mark.parametrize('name', SETS)
def test_a_set_is_whole_with_the_longest_name_and_has_its_place_for_the_code(name):
    made = SETS[name].TEMPLATES
    assert {t['page'] if 'page' in t else INDEX[t['id']]['page'] for t in made} == {'landscape', 'portrait'}
    for t in made:
        doc = document.clean(t['doc'])
        for people in (1, 2, 3):
            signers = checks.DEFAULT_PEOPLE[:1] * people
            assert checks.problems(doc, people=signers, longest=checks.LONG_NAME) == [], (t['id'], people)
        [code] = [i for i in doc['items'] if i['t'] == 'qr']
        [signs] = [i for i in doc['items'] if i['t'] == 'signs']
        assert code['w'] >= checks.QR_LEAST and code['pad'] >= checks.QR_QUIET, t['id']
        beside = code['x'] + code['w'] + 6 <= signs['x'] or signs['x'] + signs['w'] + 6 <= code['x']
        assert beside or code['y'] + code['h'] + 6 <= signs['y'], t['id']


# ── Criterion 2: more like this ─────────────────────────────────────────────

FIND = '#cs-panel-templates [data-key="template-search"]'


def _like(e, id):
    cell = e.tab.locator(f'.cs-cell:has([data-template="{id}"])').first
    cell.scroll_into_view_if_needed()
    cell.hover()
    e.tab.locator(f'[data-like="{id}"]').first.click()


def _all_shown(e):
    """Every template of a list, which grows as one gets to its end."""
    while e.tab.locator('.cs-gallery__next').count():
        before = len(e.js(SHOWN))
        e.js("document.querySelector('.cs-gallery__next')?.scrollIntoView()")
        e.until(f"document.querySelectorAll('.cs-gallery__list .cs-card').length > {before} || !document.querySelector('.cs-gallery__next')")
    return e.js(SHOWN)


def test_more_like_this_shows_the_same_style_and_leads_back(site):  # noqa: F811
    with Editor(site) as e:
        e.open('templates')
        for id, word in (('golden-tide', 'wave'), ('arcade-hall', 'pixel'), ('rajyotsava-waves', 'kannada')):
            e.tab.fill(FIND, INDEX[id]['n'])
            before, told = e.js(SHOWN), e.tab.locator('.cs-gallery__count').inner_text()
            assert before[0] == id                                                              # its own name finds it first
            _like(e, id)
            assert e.tab.locator('.cs-gallery__alike .cs-gallery__title').inner_text() == f'More like “{INDEX[id]["n"]}”'
            shown = e.js(SHOWN)
            assert shown[0] == id and len(shown) == 24 and len(set(shown)) == 24
            near = [i for i in shown[1:7] if word in INDEX[i]['k'].split() or word + 's' in INDEX[i]['k'].split()]
            everyone = [t for t in INDEX.values() if word in t['k'].split() or word + 's' in t['k'].split()]
            assert len(near) >= min(3, len(everyone) - 1), (id, shown[:7])
            assert 'cs-gallery__back' in e.js('document.activeElement.className')                # the keyboard goes along
            e.tab.keyboard.press('Enter')
            assert e.js(SHOWN) == before and e.tab.locator('.cs-gallery__count').inner_text() == told
            assert e.tab.input_value(FIND) == INDEX[id]['n']
            assert e.js('document.activeElement.dataset.like') == id                             # back where it was
        # A chosen one goes on the page as from the whole list
        e.tab.fill(FIND, 'golden tide')
        _like(e, 'golden-tide')
        other = e.js(SHOWN)[1]
        e.tab.click(f'[data-template="{other}"]')
        e.until(f'CertStudio.state.doc.about === "{other}"')
        # A search is for all of them again
        e.tab.fill(FIND, 'pixel')
        assert not e.tab.locator('.cs-gallery__alike').count()
        found = _all_shown(e)
        said = {t['id'] for t in INDEX.values()
                if any(w.startswith('pixel') for w in f"{t['n']} {t['k']} {t['shelf']} {t['topic']} {t['style']}".lower().split())}
        assert set(found) == said and len(found) == len(said) >= 4
        assert {t['id'] for t in INDEX.values() if 'pixel' in t['k'].split()} <= said
        # Without a search, every one of them can be reached from the first page
        e.tab.fill(FIND, '')
        assert e.tab.locator('.cs-gallery__count').inner_text() == f'{len(INDEX):,} templates'
        reached = []
        for shelf in dict.fromkeys(t['shelf'] for t in INDEX.values()):
            e.tab.locator(f'.cs-all[data-shelf="{shelf}"]').click()
            reached += _all_shown(e)
            e.js("document.querySelector('.cs-gallery__back').click()")
        assert len(reached) == len(INDEX) and set(reached) == set(INDEX)
        assert e.errors == []


def test_more_like_this_can_be_reached_on_a_phone(site):  # noqa: F811
    with Editor(site, phone=True) as e:
        e.open('templates')
        button = e.tab.locator('.cs-like').first
        button.scroll_into_view_if_needed()
        box = button.bounding_box()
        assert e.js("getComputedStyle(document.querySelector('.cs-like')).opacity") == '1'
        assert box['width'] >= 30 and box['height'] >= 30 and 'More like this' in button.get_attribute('aria-label')
        button.click()
        assert e.tab.locator('.cs-gallery__alike').count() == 1
        assert e.js('document.documentElement.scrollWidth <= innerWidth') and e.errors == []
