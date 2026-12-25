"""
tests/test_certificate_template_shelves.py — UPG-824: where the templates stand (certstudio/shelves.py) and that every
event of the portal finds templates of its own; the event pictures, and that they are only fetched when they are needed.
How the picker shows them: tests/test_certificate_picker.py.
"""
import collections
import json
import os
import re
import time
from pathlib import Path

import pytest

import services_event_types as types
from certstudio import library, shelves
from tests.headless import chromium
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_layers import Editor

HERE = Path('static/certstudio')
MADE = json.loads((HERE / 'templates/index.json').read_text())
INDEX = {t['id']: t for t in MADE['templates']}


# ── Criterion 5: shelf, topic, style ────────────────────────────────────────

def test_every_template_has_a_shelf_a_topic_and_a_style():
    assert [one['n'] for one in MADE['shelves']] == shelves.ORDER and MADE['styles'] == shelves.STYLES
    topics = collections.Counter((t['shelf'], t['topic']) for t in INDEX.values())
    assert set(topics) == {(one['n'], topic) for one in MADE['shelves'] for topic in one['topics']}
    assert min(topics.values()) >= 4, topics.most_common()[-3:]
    looks = collections.Counter(t['style'] for t in INDEX.values())
    assert set(looks) == set(shelves.STYLES) and min(looks.values()) >= 40, looks
    for one in MADE['shelves']:
        assert one['about'] and re.fullmatch(r'fa-[a-z-]+', one['icon']) and 3 <= len(one['topics']) <= 10, one['n']
    assert sum(t['shelf'] == 'Professional' for t in INDEX.values()) >= 50


# ── Criterion 2: every event finds its own ──────────────────────────────────

RANK = "([index, events]) => events.map(event => CertStudio.forEvent(index, event, 'all', 12).map(t => t.id))"


def _choices():
    """[(type, field, choice)]: everything an organiser can choose that tells what the event is."""
    from routes_certificate_studio import _SAYS
    return [(key, field['name'], choice) for key, spec in types.TYPES.items() for field in spec['details'] or []
            for choice in field['options'] or [] if field['name'] in _SAYS and choice != 'Other']


@pytest.fixture(scope='module')
def ranked():
    """{(type, field, choice): the first dozen templates that the picker shows for such an event}."""
    from app import app
    from routes_certificate_studio import _about
    asked = [(key, '', '') for key in types.TYPES] + _choices()
    with app.app_context():
        events = [_about({'id': 'x', 'title': 'Spandana 2026', 'event_type': key, 'category': types.TYPES[key]['category'],
                          'details': {field: choice} if field else {}}) for key, field, choice in asked]
    p, browser = chromium()
    try:
        page = browser.new_page()
        page.add_script_tag(content='window.CertStudio = {};' + Path('static/js/certstudio/studio.gallery.js').read_text())
        found = page.evaluate(RANK, [list(INDEX.values()), events])
    finally:
        browser.close()
        p.stop()
    return dict(zip(asked, found))


def test_every_type_of_event_has_its_words_and_topics_and_finds_a_dozen(ranked):
    assert set(shelves.EVENTS) == set(types.TYPES)
    there = {f"{t['shelf']}: {t['topic']}" for t in INDEX.values()}
    for key, one in shelves.EVENTS.items():
        assert one['topics'] and set(one['topics']) <= there, key
        found = ranked[key, '', '']
        assert len(found) == 12, key
        of_its_topics = [i for i in found if f"{INDEX[i]['shelf']}: {INDEX[i]['topic']}" in one['topics']]
        assert len(of_its_topics) >= 6, (key, found)
        said = set(one['words'].split())
        assert key == 'custom' or said & set(f"{INDEX[found[0]]['n']} {INDEX[found[0]]['k']}".lower().split()), (key, found[0])
        # At least four of the first six say it; three where only three templates have that name (seminar, webinar)
        named = [i for i in INDEX if said & set(re.split(r'[^a-z0-9]+', INDEX[i]['n'].lower()))]
        fits = [i for i in found[:6] if said & set(f"{INDEX[i]['n']} {INDEX[i]['k']}".lower().split())]
        assert key == 'custom' or len(fits) >= min(4, len(named) or 4) >= 3, (key, found, len(named))


ALSO = {'Kho-Kho': 'kho', 'Table tennis': 'table', 'Ball badminton': 'ball', 'Beach volleyball': 'beach', 'Tug of war': 'tug',
        'Drama / theatre': 'drama', 'Fashion show': 'fashion', 'Art & painting': 'painting', 'Comedy / stand-up': 'comedy',
        'Battle of bands': 'bands', 'Mime / mad ads': 'mime mad', 'Rangoli / mehendi': 'rangoli', 'Marathon / run': 'marathon',
        'CAD / 3D': 'cad', 'UI/UX': 'ui', 'Group discussion': 'discussion', 'Case study': 'case', 'Business plan': 'plan',
        'Robo race': 'race', 'Robo war': 'war', 'Line follower': 'follower', 'Robo soccer': 'soccer', 'Maze solver': 'maze', 'Drone race': 'drone',
        'Treasure hunt': 'treasure', 'Minute to win it': 'minute', 'Gaming zone': 'gaming', 'Blood donation': 'blood',
        'Tree plantation': 'tree', 'Sports meet': 'sports', 'Multi-category': 'fest'}


@pytest.mark.parametrize('type_, field, choice', _choices())
def test_every_sport_art_form_and_cause_finds_templates_of_its_own_first(ranked, type_, field, choice):
    own = set(ALSO.get(choice, choice.lower()).split())
    first = ranked[type_, field, choice][:3]
    said = [re.split(r'[^a-z0-9]+', f"{INDEX[i]['n']} {INDEX[i]['k']}".lower()) for i in first]
    assert len(first) == 3 and sum(bool(own & set(one)) for one in said) >= 2, (choice, first)


# ── The pictures ────────────────────────────────────────────────────────────

def test_the_event_pictures_are_many_small_and_whole():
    there = library.pictures()
    assert len(there) >= 330
    names = collections.Counter(p['n'].lower() for p in there.values())
    assert [n for n, times in names.items() if times > 1] == []
    assert not set(there) & (set(library.art()) | set(library.shapes()))
    for key in there:
        one = library.event_picture(key)
        assert one['p'] and len(json.dumps(one)) < 25_000 and re.fullmatch(r'[a-z0-9-]+', key), key
        assert os.path.getsize(HERE / 'pictures' / f'{key}.json') < 25_000, key


# ── Criterion 7: fetched when needed ────────────────────────────────────────

def test_what_the_editor_starts_with_has_no_event_picture_in_it():
    listed = json.loads((HERE / 'pictures.json').read_text())['art']
    assert {one['id'] for one in listed} == set(library.pictures()) and not any('p' in one for one in listed)
    at_start = {one['id'] for f in (HERE / 'art').glob('*.json') for one in json.loads(f.read_text())['art']}
    assert at_start and not at_start & set(library.pictures())
    first = [HERE / 'shapes.json', HERE / 'pictures.json', *(HERE / 'art').glob('*.json')]
    assert sum(f.stat().st_size for f in first) < 1_150_000
    # What a template draws is there, in the start files or in a file of its own
    for key in INDEX:
        doc = json.loads((HERE / 'templates' / f'{key}.json').read_text())['doc']
        used = set(library.used(doc)[1])
        assert used & set(library.pictures()) or not key.startswith('event-') or used <= at_start, key
        assert all((HERE / 'pictures' / f'{name}.json').exists() for name in used - at_start), key


def test_the_editor_fetches_a_picture_only_when_it_is_drawn(site):  # noqa: F811
    with Editor(site) as e:
        asked = []
        e.tab.on('request', lambda r: '/certstudio/pictures/' in r.url and asked.append(r.url.split('/')[-1].split('.')[0]))
        started = e.js("performance.getEntriesByType('resource').map(r => r.name).filter(n => n.includes('/certstudio/pictures/')).map(n => n.split('/').pop().split('.')[0])")
        mine = e.js("CertStudio.state.doc.items.filter(i => i.t === 'art').map(i => i.art)")
        seen = e.js("Array.from(document.querySelectorAll('[data-element^=\"art:event-\"]')).filter(x => x.offsetParent).map(x => x.dataset.element.slice(4))")
        assert set(started) <= set(mine) | set(seen) and len(seen) <= 4          # those of the open design, and the few that suit the event
        e.open('templates')
        time.sleep(0.6)
        assert asked == []                                                       # the cards show small ready pictures
        e.tab.fill('#cs-panel-templates [data-key="template-search"]', 'arm wrestling')
        e.tab.locator('.cs-cards .cs-card').first.click()
        e.until("CertStudio.state.doc.about.includes('arm-wrestling')")
        drawn = set(e.js("CertStudio.state.doc.items.filter(i => i.t === 'art').map(i => i.art)")) & set(library.pictures())
        end = time.time() + 5
        while not drawn <= set(asked) and time.time() < end:
            e.tab.wait_for_timeout(50)
        assert drawn and set(asked) == drawn and len(asked) == len(drawn)        # each one once
        assert e.errors == []
