"""UPG-802, UPG-803: the ready templates and the artwork of the certificate studio.

The set for single events (modules named event_…) has its own limits and tests:
tests/test_certificate_studio_event_set.py. What must hold for every file and
for both engines is checked here for that set too. The general set in both
engines is in tests/test_certificate_studio_library_print.py, and most of the
event designs are in tests/test_certificate_event_print.py and …_print_more.py,
to run beside this. The event tables' own tests: tests/test_certificate_event_templates.py.
"""
import collections
import json
import re

import pytest
from PIL import ImageChops

import certificate_pdf
import services_certificates as certs
from certstudio import build, checks, document, pdf, svgpath
from certstudio.templates import _page
from tests.studio_browser import Studio, difference, printed


def _sets(package, name):
    """{module: its list} for the general set, and for the set for single events."""
    found = {m.__name__.rsplit('.', 1)[1]: getattr(m, name, []) for m in build._modules(package)}
    return [{k: v for k, v in found.items() if k.startswith('event_') == own} for own in (False, True)]


ART, EVENT_ART = ([a for v in part.values() for a in v] for part in _sets('artwork', 'ART'))
SHAPES = [s for part in _sets('artwork', 'SHAPES') for v in part.values() for s in v]
FAMILIES, EVENT_FAMILIES = _sets('templates', 'TEMPLATES')
TEMPLATES = {t['id']: t for v in FAMILIES.values() for t in v}
EVERY = dict(TEMPLATES, **{t['id']: t for v in EVENT_FAMILIES.values() for t in v})
CATEGORIES = {'Classic', 'Modern', 'Elegant', 'Bold', 'Tech', 'Sports', 'Culture', 'Science', 'Academic', 'Service',
              'Awards', 'Indian'}
JOINED = ('Patterns', 'Edges', 'Corners', 'Backgrounds', 'Security patterns')    # their lines run out over the box
LINK = 'https://portal.example/v/SE-2026-AB12-CD34-5'


def _shared_out(files):
    """The sets of event designs, dealt out to so many test files that take about as long."""
    out = [[] for _ in range(files)]
    for family in sorted(EVENT_FAMILIES, key=lambda f: (-len(EVENT_FAMILIES[f]), f)):
        min(out, key=lambda part: sum(len(EVENT_FAMILIES[f]) for f in part)).append(family)
    return out


PRINTED_HERE, PRINTED_NEXT, PRINTED_LAST = _shared_out(3)


def _doc(key):
    return document.clean(dict(EVERY[key]['doc'], about=key))


def _told(key, **more):
    return dict(document.samples(), **dict(EVERY[key].get('show', {}), **more))


def _kept(given, kept):
    """Does the cleaned value still say what was written? Paths and turns may be spelt another way."""
    for key, value in given.items():
        now = kept.get(key, 1 if key == 'o' else 0)
        if key == 'd':
            same = svgpath.plain(value) == now
        elif key == 'r':
            same = (value - now) % 360 == 0
        elif isinstance(value, dict):
            same = _kept(value, now)
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            same = len(value) == len(now) and all(map(_kept, value, now))
        else:
            same = value == now
        assert same, (key, value, now)
    return True


def _bytes(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode())


@pytest.fixture(scope='module')
def studio():
    with Studio() as s:
        yield s
        assert s.errors == []


# ── UPG-803, criterion 1: the elements ──────────────────────────────────────

def test_there_are_plenty_of_elements_each_with_a_name_a_category_and_search_words():
    assert len(ART) >= 200 and len(ART) + len(SHAPES) >= 350
    for group in (ART, SHAPES):
        assert len({e['n'] for e in group}) == len(group), 'two have the same name'
        for e in group:
            assert re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', e['id']) and e['n'].strip() and e['cat'], e['id']
            assert len(e['k'].split()) >= 2, e['id']
    everything = ART + EVENT_ART
    assert len({a['id'] for a in everything}) == len(everything)
    assert len({s['id'] for s in SHAPES}) == len(SHAPES)


def test_the_paths_are_valid_and_stay_in_their_box():
    for s in SHAPES:
        x0, y0, x1, y1 = svgpath.bounds(s['d'])
        assert min(x0, y0) >= -0.6 and max(x1, y1) <= 100.6 and svgpath.plain(s['d']), s['id']
        assert max(x1 - x0, y1 - y0) >= 80, f"{s['id']} is small in its box"
    for a in ART:
        w, h = a['vb']
        assert 1 <= len(a['c']) <= 6 and a['p'], a['id']
        used = set()
        for path, fill, stroke, width, *more in a['p']:
            x0, y0, x1, y1 = svgpath.bounds(path)
            half = 0 if stroke is None or a['cat'] in JOINED else (width or 0) / 2
            room = 1.2 if a['cat'] in JOINED else 0.6
            assert min(x0, y0) - half >= -room and x1 + half <= w + room and y1 + half <= h + room, a['id']
            used |= {c for c in (fill, stroke) if isinstance(c, int)}
            assert all(c is None or isinstance(c, int) or re.fullmatch('#[0-9a-f]{6}', c) for c in (fill, stroke))
        assert used == set(range(len(a['c']))), f"{a['id']} has a colour that nothing uses"


def test_the_library_is_small_enough_to_open_at_once():
    assert sum(map(_bytes, ART)) + sum(map(_bytes, SHAPES)) < 900_000
    for a in ART + EVENT_ART:
        assert _bytes(a) < 25_000, a['id']


# ── UPG-803, criterion 2: both engines draw them, in the design's colours ───

def _sheets(pieces, kind, columns=8, rows=5):
    """Pages with a table of elements on them: [(the piece, its item, its cell in a printed picture)]."""
    wide, high = 842 / columns, 595 / rows
    for n in range(0, len(pieces), columns * rows):
        page = []
        for i, piece in enumerate(pieces[n:n + columns * rows]):
            box, x, y = piece.get('vb', (100, 100)), i % columns * wide, i // columns * high
            k = min((wide - 12) / box[0], (high - 12) / box[1])
            item = {'t': kind, kind: piece['id'], 'w': box[0] * k, 'h': box[1] * k,
                    'x': x + (wide - box[0] * k) / 2, 'y': y + (high - box[1] * k) / 2}
            page.append((piece, item, tuple(int(2 * v) for v in (x, y, x + wide, y + high))))
        yield page


def _art_sheets(pieces):
    """Drawings made of hairlines are shown larger, as they are used: a PDF viewer draws
    no line thinner than one dot, and at the size of an icon that is much too dark."""
    fine = [a for a in pieces if a['cat'] in ('Backgrounds', 'Security patterns')]
    return [*_sheets([a for a in pieces if a not in fine], 'art'), *_sheets(fine, 'art', 2, 2)]


def test_every_element_is_drawn_the_same_by_both_engines(studio):
    for page in [*_art_sheets(ART + EVENT_ART), *_sheets(SHAPES, 'shape')]:
        doc = document.clean({'items': [dict(i, fill='#12284c') if i['t'] == 'shape' else i for _p, i, _c in page]})
        shown, made = studio.picture(doc), printed(doc)[1]
        for piece, _item, cell in page:
            one, two = shown.crop(cell), made.crop(cell)
            assert two.convert('L').getextrema()[0] < 235, f"nothing is drawn of {piece['id']}"
            average, clearly = difference(one, two)
            assert average < 2 and clearly < 0.005, (piece['id'], average, clearly)


def test_every_colour_of_an_artwork_can_be_changed():
    def picture(page, slot=None):
        items = [dict(i, c=['#d000d0' if n == slot else c for n, c in enumerate(a['c'])]) for a, i, _cell in page]
        return printed(document.clean({'items': items}))[1]
    for page in _art_sheets(ART):
        usual = picture(page)
        for slot in range(max(len(a['c']) for a, _i, _c in page)):
            other = picture(page, slot)
            for a, _item, cell in page:
                if slot < len(a['c']):
                    changed = ImageChops.difference(usual.crop(cell), other.crop(cell)).convert('L').getextrema()[1]
                    assert changed > 25, f"colour {slot + 1} of {a['id']} can't be seen"


# ── UPG-802, criterion 1: 100 templates that pass the studio's own checks ───

def test_there_are_more_than_100_templates_for_every_kind_and_taste():
    assert len(TEMPLATES) == sum(map(len, FAMILIES.values())) >= 120
    assert len({t['n'] for t in TEMPLATES.values()}) == len(TEMPLATES)
    assert sum(_doc(k)['page'] == 'portrait' for k in TEMPLATES) >= 30
    for key, t in TEMPLATES.items():
        assert t['n'].strip() and t['cat'] in CATEGORIES and len(t['k'].split()) >= 4, key
        assert set(t['for']) <= set(certs.TYPES), key
    count = collections.Counter(t['cat'] for t in TEMPLATES.values())
    assert set(count) == CATEGORIES and min(count.values()) >= 5, count
    for kind in certs.TYPES:
        assert sum(not t['for'] or kind in t['for'] for t in TEMPLATES.values()) >= 100, kind
    fonts = {f for t in TEMPLATES.values() for f in t['doc']['theme']['f'].values()}
    assert fonts == set(certificate_pdf.FACES), 'every ready font is used somewhere'


@pytest.mark.parametrize('script, letters', [('Kannada', '\u0c80-\u0cff'), ('Hindi', '\u0900-\u097f')])
def test_there_is_a_set_in_kannada_and_one_in_hindi(script, letters):
    pages = collections.Counter()
    for key in TEMPLATES:
        words = ' '.join(i['text'] for i in _doc(key)['items'] if i['t'] == 'text')
        if len(re.findall(f'[{letters}]', words)) > 20:
            pages[_doc(key)['page']] += 1
            assert script.lower() in TEMPLATES[key]['k'], key
    assert pages['landscape'] >= 3 and pages['portrait'] >= 2, (script, pages)


def _apart(code, item, room=6):
    """Is there `room` between the code and the box of an item?"""
    return (item['x'] >= code['x'] + code['w'] + room or item['x'] + item['w'] <= code['x'] - room
            or item['y'] >= code['y'] + code['h'] + room or item['y'] + item['h'] <= code['y'] - room)


@pytest.mark.parametrize('key', sorted(TEMPLATES))
def test_a_template_has_everything_and_passes_the_checks(key):
    doc = _doc(key)
    assert document.clean(json.loads(json.dumps(doc))) == doc
    assert _kept(TEMPLATES[key]['doc'], doc)
    assert {'name', 'event', 'number'} <= set(document.fields_of(doc))
    assert sum(i['t'] == 'signs' for i in doc['items']) == 1
    # the code has a place of its own in the signature row, as on a printed certificate
    code, = [i for i in doc['items'] if i['t'] == 'qr']
    signs, = [i for i in doc['items'] if i['t'] == 'signs']
    assert 62 <= code['w'] == code['h'] <= 76 and code['pad'] == 4 and code['style'] == 'square' and code['bg']
    assert not code.get('r') and code.get('o', 1) == 1 and _apart(code, signs)
    assert signs['y'] - 30 <= code['y'] and code['y'] + code['h'] <= signs['y'] + signs['h'] + 30
    words, = [i for i in doc['items'] if i['t'] == 'text' and '{{number}}' in i['text']]
    assert 'Scan to verify' in words['text'] and 7 <= words['size'] <= 8
    paper = checks._paper(doc, None, None, None)
    x, y, side = code['x'], code['y'], code['w']
    around = paper.crop((int(x - 6), int(y - 6), int(x + side + 6), int(y + side + 6)))
    assert max(high - low for low, high in around.getextrema()) <= 10, 'something is in the place of the code'
    for people in (1, 2, 3):
        for name in ('Anu', checks.LONG_NAME):
            assert checks.problems(doc, values=_told(key), longest=name, people=checks.DEFAULT_PEOPLE[:people],
                                   look=people == 3 and name != 'Anu') == []


# ── UPG-802, criterion 2: all different, each with a picture of its own ─────

def _without_colours(value):
    """A design's items without colours, names, fonts and words: what is left is how it is put together."""
    if isinstance(value, dict):
        return {k: _without_colours(v) for k, v in value.items() if k not in ('id', 'nm', 'font', 'size', 'text', 'ls')}
    if isinstance(value, list):
        return [_without_colours(v) for v in value]
    return '' if isinstance(value, str) and re.fullmatch('@[1-6]|#[0-9a-fA-F]{6}', value) else value


def test_no_two_templates_are_the_same_but_for_their_colours():
    alike, layouts = collections.defaultdict(list), collections.defaultdict(list)
    for key in TEMPLATES:
        doc = _doc(key)
        alike[json.dumps([doc['page'], _without_colours(doc['items'])], sort_keys=True)].append(key)
        places = [(i['t'], *(round(i[side] / 12) for side in 'xyw')) for i in doc['items']
                  if i['t'] in ('text', 'signs')]
        layouts[json.dumps([doc['page'], places])].append(key)
    assert [v for v in alike.values() if len(v) > 1] == []
    assert len(layouts) >= 30 and max(map(len, layouts.values())) <= 4, 'one arrangement is used too often'


def test_every_template_has_a_small_picture_of_how_it_is_now():
    assert build.out_of_date() == [], 'run: python -m certstudio.build'
    for kind, says in _page.SHOWN.items():
        assert {k: says[k] for k in ('title', 'phrase')} == certs.TYPES[kind], 'the pictures say what certificates say'
    for key, t in TEMPLATES.items():
        assert not t['for'] or t['show'] == _page.SHOWN[t['for'][0]], key
        assert build._read(f'thumbs/{key}.webp')[8:12] == b'WEBP', key


@pytest.mark.parametrize('family', sorted(FAMILIES))
def test_one_click_recolours_a_template(family):
    for t in FAMILIES[family]:
        doc = _doc(t['id'])
        other = dict(doc, theme=dict(doc['theme'], c=list(reversed(doc['theme']['c']))))
        one, two = (build.picture(d, side=160) for d in (doc, other))
        assert one != two, t['id']


# ── UPG-802, criterion 3: both engines print them the same ──────────────────

def prints_alike(studio, templates):
    """Every template in the browser and as a PDF, with one to three signatories and half of them with a long name."""
    for n, t in enumerate(templates):
        doc, told = _doc(t['id']), _told(t['id'], **({'name': checks.LONG_NAME} if n % 2 else {}))
        people = checks.DEFAULT_PEOPLE[:n % 3 + 1]
        average, clearly = difference(studio.picture(doc, told, people), printed(doc, told, people)[1])
        assert average < 2 and clearly < 0.005, (t['id'], average, clearly)


@pytest.mark.parametrize('family', PRINTED_HERE)
def test_every_design_for_one_event_looks_the_same_in_the_browser_and_in_the_pdf(studio, family):
    prints_alike(studio, EVENT_FAMILIES[family])


def test_a_printed_template_can_be_searched_and_says_who_and_what():
    for key in ('gold-filigree', 'kannada-upright', 'night-shift', 'workshop-record'):
        words = ' '.join(certificate_pdf.text_of(pdf.render(_doc(key), _told(key), people=checks.DEFAULT_PEOPLE,
                                                            verify_url=LINK)).split())
        for said in ('Ananya Rao', 'Tech Fest 2026', 'Scan to verify', 'SE-7KQ4-M2XD-9HTR-P', 'Dr. Asha Menon'):
            assert said in words, (key, said)
