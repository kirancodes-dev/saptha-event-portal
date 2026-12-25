"""
tests/test_certificate_event_templates.py — UPG-824: the templates for single events (the tables of
certstudio/templates/event_….py) and the 50 professional ones. Every one of them has all that a certificate needs,
its code can be read from the printed page, and long names, long titles and one to three signatures fit.
How they print in both engines: tests/test_certificate_event_print.py and …_print_more.py. Where they stand
in the picker: tests/test_certificate_template_shelves.py.
"""
import collections
import io
import json

import pytest
from PIL import Image

import certificate_pdf
import services_certificates as certs
from certstudio import build, checks, document, layout, library, pdf
from certstudio.templates import event_professional
from tests.test_certificate_studio_library import EVENT_FAMILIES, EVERY, LINK, _apart, _doc, _told, _without_colours

LONG_EVENT = 'Inter-Collegiate National Level Technical and Cultural Festival 2026'
TABLES = {name: made for name, made in EVENT_FAMILIES.items() if name != 'event_set'}    # that one has a file of its own
NEW = sorted(t['id'] for made in TABLES.values() for t in made)


# ── Criterion 1 ─────────────────────────────────────────────────────────────

def test_there_are_more_than_a_thousand_and_50_of_them_are_professional():
    assert len(EVERY) >= 1000 and len(NEW) >= 800
    names = collections.Counter(' '.join(t['n'].lower().split()) for t in EVERY.values())
    assert [n for n, times in names.items() if times > 1] == []
    assert len(event_professional.TEMPLATES) == 50 and all(t['cat'] == 'Professional' for t in event_professional.TEMPLATES)


def test_no_two_of_all_templates_are_the_same_but_for_their_colours():
    alike = collections.defaultdict(list)
    for key in EVERY:
        doc = _doc(key)
        alike[json.dumps([doc['page'], _without_colours(doc['items'])], sort_keys=True)].append(key)
    assert [v for v in alike.values() if len(v) > 1] == []


def test_the_new_ones_are_for_all_kinds_of_people_on_both_pages():
    pages = collections.Counter(EVERY[key]['doc'].get('page', 'landscape') for key in NEW)
    assert min(pages['landscape'], pages['portrait']) >= 200, pages
    made_for = collections.Counter(EVERY[key]['for'][0] for key in NEW if EVERY[key]['for'])
    assert set(made_for) <= set(certs.TYPES)
    assert made_for['participation'] >= 200 and made_for['winner'] >= 150, made_for
    for kind in certs.TYPES:
        assert sum(kind in EVERY[key]['for'] for key in NEW) >= 20, kind


# ── Criterion 3 ─────────────────────────────────────────────────────────────

def read_code(paper, code, scale):
    """The code's squares as they are on the printed page, one look at the middle of each, and the lightest and the
    darkest of its empty edge."""
    rows, grey = layout.qr_rows(LINK), paper.convert('L')
    n = len(rows) + 2 * code['pad']
    square = code['w'] / n
    seen = [[grey.getpixel((round((code['x'] + (c + 0.5) * square) * scale), round((code['y'] + (r + 0.5) * square) * scale)))
             for c in range(n)] for r in range(n)]
    pad = code['pad']
    edge = [v for r, row in enumerate(seen) for c, v in enumerate(row) if not (pad <= r < n - pad and pad <= c < n - pad)]
    inside = [row[pad:n - pad] for row in seen[pad:n - pad]]
    return [''.join('1' if v < 128 else '0' for v in row) for row in inside], min(edge), [v for row in inside for v in row]


@pytest.mark.parametrize('key', NEW)
def test_an_event_template_has_everything_and_its_code_is_read_from_the_page(key):
    template, doc = EVERY[key], _doc(key)
    assert document.clean(json.loads(json.dumps(doc))) == doc
    assert template['n'].strip() and len(template['k'].split()) >= 4 and set(template['for']) <= set(certs.TYPES)
    assert {'name', 'number'} <= set(document.fields_of(doc)) and all(library.piece(name) for name in library.used(doc)[1])
    said = ' '.join(i['text'] for i in doc['items'] if i['t'] == 'text')
    assert '{{event}}' in said or template['cat'] == 'Professional'
    [signs] = [i for i in doc['items'] if i['t'] == 'signs']
    [code] = [i for i in doc['items'] if i['t'] == 'qr']
    [words] = [i for i in doc['items'] if i['t'] == 'text' and '{{number}}' in i['text']]
    assert 62 <= code['w'] == code['h'] <= 76 and code['pad'] >= checks.QR_QUIET and code['style'] == 'square' and code['bg']
    assert not code.get('r') and code.get('o', 1) == 1 and _apart(code, signs) and 'Scan to verify' in words['text']

    told = _told(key)
    for people in (1, 2, 3):
        for name, event in (('Anu', told['event']), (checks.LONG_NAME, LONG_EVENT)):
            assert checks.problems(doc, values=dict(told, event=event), longest=name, people=checks.DEFAULT_PEOPLE[:people],
                                   look=people == 3 and name != 'Anu') == [], (people, name)

    # The whole page as it is printed, with the longest words: the code is there, square by square, on empty paper
    made = pdf.render(doc, dict(told, name=checks.LONG_NAME, event=LONG_EVENT), people=checks.DEFAULT_PEOPLE, verify_url=LINK)
    squares, edge, _all = read_code(Image.open(io.BytesIO(certificate_pdf.to_png(made, 3))), code, 3)
    assert squares == layout.qr_rows(LINK) and edge > 215


def test_every_new_template_has_its_small_picture_and_says_what_certificates_say():
    for key in NEW:
        assert build._read(f'thumbs/{key}.webp')[8:12] == b'WEBP', key
        assert len(build._read(f'thumbs/{key}.webp')) < 60_000, key
    for t in event_professional.TEMPLATES:
        assert set(t['show']) <= set(document.MERGE), t['id']
