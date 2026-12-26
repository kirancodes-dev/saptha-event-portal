"""UPG-800: a design is a drawing. The two engines draw the same, and a design from a browser is cleaned."""
import io
import os
import re

import pytest
from PIL import Image

import certificate_pdf
from certstudio import build, checks, document, fonts, layout, library, logos, pdf, svgpath
from tests.studio_browser import LINK, Studio, difference, printed

GOLD = {'g': 'linear', 'a': 20, 's': [[0, '#8a6a1a'], [0.4, '#f6e29a'], [1, '#7a5a10']]}
PEOPLE = [{'name': 'Dr. Asha Menon', 'title': 'Vice Chancellor'},
          {'name': 'Prof. Ravi Kumar', 'title': 'Dean, School of Engineering and Technology'}]


def _photo():
    image = Image.new('RGB', (300, 200))
    image.putdata([(x * 255 // 300, y * 255 // 200, 120) for y in range(200) for x in range(300)])
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


ART = {'id': 'test-leaf', 'vb': [40, 40], 'c': ['#0c1240', '#c9a020'],
       'p': [['M0 0L40 0C40 22 22 40 0 40Z', 0, None, 0], ['M5 5L30 5', None, 1, 3, {'cap': 'r', 'o': 0.7}],
             ['M4 12H20V26H4Z', '#ffffff', None, 0, {'o': 0.5}]]}
ITEMS = {
    'text': {'t': 'text', 'text': 'Awarded to **{{name}}** [of {{college}}] ಕನ್ನಡ हिन्दी', 'x': 80, 'y': 60, 'w': 500, 'h': 90,
             'size': 24, 'merge': {'c': '@2'}, 'u': 1, 'i': 1},
    'gradient text': {'t': 'text', 'text': 'CERTIFICATE', 'x': 80, 'y': 60, 'w': 600, 'h': 90, 'size': 60, 'fill': GOLD,
                      'font': 'cinzel', 'ls': 60, 'r': 8},
    'curved text': {'t': 'text', 'text': 'WORDS ON A CURVE', 'x': 80, 'y': 60, 'w': 400, 'h': 200, 'size': 30,
                    'curve': 45, 'fill': GOLD},
    'text effects': {'t': 'text', 'text': 'Champion', 'x': 80, 'y': 60, 'w': 500, 'h': 100, 'size': 64, 'font': '@script',
                     'shadow': {'x': 4, 'y': 4, 'c': '#cc3333', 'o': 0.4, 'n': 2}, 'outline': {'w': 1.5, 'c': '#ffffff'},
                     'box': {'c': '@1', 'px': 14, 'py': 6, 'r': 9}, 'fill': '@2'},
    'shape': {'t': 'shape', 'shape': 'ellipse', 'x': 90, 'y': 90, 'w': 260, 'h': 160, 'r': 30, 'o': 0.6,
              'fill': dict(GOLD, g='radial'), 'stroke': '@1', 'sw': 6, 'dash': 'dash'},
    'path': {'t': 'path', 'd': 'M0 50Q25 0 50 50T100 50V100H0Z', 'x': 90, 'y': 90, 'w': 300, 'h': 160, 'fill': '@2',
             'stroke': GOLD, 'sw': 5, 'fy': 1},
    'line': {'t': 'line', 'x': 90, 'y': 90, 'w': 400, 'h': 30, 'sw': 5, 'stroke': GOLD, 'a': 'arrow', 'b': 'diamond',
             'r': 12},
    'frame': {'t': 'frame', 'x': 20, 'y': 20, 'w': 802, 'h': 555, 'motif': {'corner': 'test-leaf', 'edge': 'test-leaf',
              'size': 60, 'es': 20, 'in': 30, 'c': ['@2']},
              'lines': [{'in': n * 12, 'sw': 2, 'c': GOLD if n % 2 else '@1', 'k': k, 'r': 30} for n, k in enumerate(
                  document.CORNERS)]},
    'art': {'t': 'art', 'art': 'test-leaf', 'x': 90, 'y': 90, 'w': 200, 'h': 120, 'c': ['#aa3355', None], 'fx': 1},
    'pattern': {'t': 'pattern', 'art': 'test-leaf', 'x': 90, 'y': 90, 'w': 400, 'h': 240, 'size': 50, 'rad': 30, 'o': 0.5},
    'image': {'t': 'image', 'src': 'asset:photo-0001', 'x': 90, 'y': 90, 'w': 300, 'h': 240, 'mask': 'ellipse',
              'crop': [0.1, 0.2, 0.6, 0.7], 'flt': {'light': 10, 'contrast': 20, 'colour': -40, 'warmth': 30},
              'stroke': '@2', 'sw': 4},
    'logo': {'t': 'image', 'src': 'logo', 'x': 90, 'y': 90, 'w': 300, 'h': 200},
    'qr': {'t': 'qr', 'x': 90, 'y': 90, 'w': 160, 'h': 160, 'style': 'round', 'fg': '@1', 'bg': '#ffeecc', 'rad': 8},
    'signs': {'t': 'signs', 'x': 90, 'y': 90, 'w': 560, 'h': 120, 'line': '@2'},
}


@pytest.fixture(autouse=True)
def leaf(monkeypatch):
    real = library.art()
    monkeypatch.setattr(library, 'art', lambda: dict(real, **{'test-leaf': ART}))


@pytest.fixture(scope='module')
def studio():
    real = library.art
    library.art = lambda: dict(real(), **{'test-leaf': ART})
    try:
        with Studio() as s:
            yield s
            assert s.errors == []
    finally:
        library.art = real


def _doc(*items, **more):
    return document.clean(dict({'items': list(items)}, **more))


def test_the_list_covers_every_kind_of_item():
    assert {i['t'] for i in ITEMS.values()} == set(document.KINDS)


# ── Criterion 1: one searchable vector page ─────────────────────────────────

def test_every_kind_of_item_makes_one_vector_page_with_searchable_words():
    import pypdfium2
    doc = _doc(*[i for k, i in ITEMS.items() if k not in ('image', 'logo')])
    made = pdf.render(doc, document.samples(), people=PEOPLE, verify_url=LINK)
    assert len(pypdfium2.PdfDocument(made)) == 1
    assert b'/Subtype /Image' not in made, 'nothing but pictures is a picture'
    words = ' '.join(certificate_pdf.text_of(made).split())
    for expected in ('CERTIFICATE', 'Ananya Rao', 'of Sapthagiri NPS University', 'Champion', 'Vice Chancellor'):
        assert expected in words, expected


def test_the_same_design_gives_portrait_pages_too():
    import pypdfium2
    page = pypdfium2.PdfDocument(pdf.render(_doc(ITEMS['text'], page='portrait'), document.samples()))[0]
    assert (round(page.get_width()), round(page.get_height())) == (595, 842)


# ── Criterion 2: both engines draw the same ─────────────────────────────────

@pytest.mark.parametrize('name', list(ITEMS))
def test_the_browser_draws_what_the_pdf_prints(studio, name):
    doc = _doc(ITEMS[name])
    pictures = {'photo-0001': _photo()} if name == 'image' else None
    shown = studio.picture(doc, people=PEOPLE, pictures=pictures)
    _made, page = printed(doc, people=PEOPLE, pictures=pictures)
    blank = Image.new('RGB', page.size, '#ffffff')
    assert difference(page, blank)[0] > 0.2, 'the item is on the page'
    average, clearly = difference(shown, page)
    assert average < 1.5 and clearly < 0.002, (name, average, clearly)


@pytest.mark.parametrize('values', [{}, {'name': checks.LONG_NAME}, {'name': 'ಅನನ್ಯ ರಾವ್', 'college': ''},
                                    {'name': 'अनन्या राव', 'event': 'Zoë’s “Näive” Café — ₹500 & more'}])
def test_lines_letters_and_shrinking_are_the_same_in_both(studio, values):
    values = dict(document.samples(), **values)
    tries = [
        {'text': '{{name}}', 'w': 300, 'h': 50, 'size': 44, 'one': 1, 'font': '@script'},
        {'text': 'This is to certify that {{name}} [of {{college}}] {{phrase}} **{{event}}**[, held at {{venue}}].',
         'w': 420, 'h': 80, 'size': 18, 'merge': {'b': 1}, 'al': 'l', 'va': 't'},
        {'text': '{{name}}\n{{event}}', 'w': 260, 'h': 40, 'size': 30, 'case': 'upper', 'ls': 120, 'al': 'r', 'va': 'b'},
        {'text': '{{event}} {{name}}', 'w': 300, 'h': 160, 'size': 30, 'curve': -60, 'font': 'cinzel'},
        {'text': '{{name}}', 'w': 20, 'h': 8, 'size': 90, 'font': 'jetbrains', 'case': 'title'}]
    for item in tries:
        doc = _doc(dict(item, t='text', x=0, y=0))
        item = doc['items'][0]
        there, here = studio.layout(doc, item, values), layout.text(item, values, doc['theme'])
        assert there['size'] == pytest.approx(here.size, abs=0.001) and there['over'] == here.over
        assert len(there['lines']) == len(here.lines) and len(there['glyphs']) == len(here.glyphs)
        for a, b in zip(there['lines'], here.lines):
            assert [p[:2] for p in a['parts']] == [[p.kind, p.text] for p in b['parts']]
            assert (a['x'], a['y'], a['w']) == pytest.approx((b['x'], b['y'], b['w']), abs=0.05)
        for a, b in zip(there['glyphs'], here.glyphs):
            assert a[:4] == pytest.approx([b['x'], b['y'], b['r'], b['w']], abs=0.05)


# ── Criterion 3: details, optional parts, shrinking ─────────────────────────

def _said(text, **values):
    return ''.join(t for t, _level in document.merged(text, dict(document.samples(), **values)))


def test_details_optional_parts_and_strong_words():
    assert _said('To {{name}} [of {{college}}], well done', college='') == 'To Ananya Rao, well done'
    assert _said('[Team {{team}}\n]{{event}} [sic]', team='') == 'Tech Fest 2026 [sic]'
    assert _said('{{name}}\n{{team}}\n{{event}}', team=None) == 'Ananya Rao\nTech Fest 2026'
    assert _said('{{nothing}} here') == '{{nothing}} here', 'an unknown detail stays as it was written'
    assert document.merged('a {{name}} **b**', {'name': 'N'}) == [('a ', 0), ('N', 1), (' ', 0), ('b', 2)]
    assert document.merged('{{phrase}}', {'phrase': 'took part in'}) == [('took part in', 0)]


@pytest.mark.parametrize('title, first, rest', [
    ('Certificate of Participation', 'Certificate', 'of Participation'), ('CERTIFICATE OF MERIT', 'CERTIFICATE', 'OF MERIT'),
    ('Certificate of Service of the Year', 'Certificate', 'of Service of the Year'), ('Special Mention', 'Certificate', 'of Special Mention'),
    ('Certificate', 'Certificate', ''), ('', '', '')])
def test_a_title_can_stand_on_two_lines_and_is_split_the_same_in_the_browser(studio, title, first, rest):
    text = '{{title_first}}[ / {{title_rest}}]'
    assert _said(text, title=title) == (f'{first} / {rest}' if rest else first)
    doc = _doc({'t': 'text', 'text': text, 'x': 0, 'y': 0, 'w': 600, 'h': 60, 'size': 20, 'one': 1})
    there = studio.layout(doc, doc['items'][0], dict(document.samples(), title=title))
    assert ''.join(p[1] for line in there['lines'] for p in line['parts']) == _said(text, title=title)


def test_text_is_made_smaller_until_it_fits_and_says_when_it_cannot():
    doc = _doc({'t': 'text', 'text': '{{name}}', 'w': 200, 'h': 40, 'size': 40, 'one': 1, 'x': 0, 'y': 0},
               {'t': 'text', 'text': '{{name}}', 'w': 5, 'h': 3, 'size': 40, 'x': 0, 'y': 0})
    short = layout.text(doc['items'][0], {'name': 'Jo'}, doc['theme'])
    long = layout.text(doc['items'][0], {'name': checks.LONG_NAME}, doc['theme'])
    assert short.scale == 1 and long.scale < 1 and not long.over
    assert all(line['w'] <= 200.1 for line in long.lines)
    assert layout.text(doc['items'][1], {'name': checks.LONG_NAME}, doc['theme']).over


# ── Criterion 4: nothing from a browser is trusted ──────────────────────────

def test_a_design_from_a_browser_is_cleaned():
    doc = document.clean({'page': 'poster', 'bg': 'url(http://x)', 'extra': 1, 'theme': {'c': ['red', '#ABCDEF'],
                          'f': {'head': '../../etc'}}, 'items': [
        {'t': 'text', 'id': '<b>', 'x': 'NaN', 'y': 1e99, 'w': -5, 'size': 9999, 'text': 'a\x00b', 'font': '/etc/passwd',
         'onclick': 'x()', 'fill': 'javascript:1', 'ls': float('inf'), 'curve': None, 'shadow': 'big'},
        {'t': 'script', 'src': 'x'}, 'nonsense', None,
        {'t': 'shape', 'shape': '../../x', 'fill': {'g': 'linear', 's': [[0, '#fff']]}},
        {'t': 'frame', 'lines': 'x', 'motif': 5}, {'t': 'qr', 'fg': 5, 'pad': 'x'}, {'t': 'signs', 'n': 9}]})
    assert set(doc) == {'v', 'page', 'bg', 'theme', 'items'} and doc['page'] == 'landscape' and doc['bg'] == '#ffffff'
    assert doc['theme']['c'][:2] == ['#0c1240', '#abcdef'] and doc['theme']['f']['head'] == 'playfair'
    text = doc['items'][0]
    assert text['id'] == 'i1' and text['text'] == 'ab' and text['size'] == 400 and text['font'] == '@body'
    assert text['x'] == 0 and text['w'] == 1 and text['fill'] == '@3' and 'onclick' not in text and 'shadow' not in text
    assert [i['t'] for i in doc['items']] == ['text', 'shape', 'frame', 'qr', 'signs']
    assert document.clean(doc) == doc, 'cleaning a clean design changes nothing'
    pdf.render(doc, document.samples(), people=PEOPLE, verify_url=LINK)


@pytest.mark.parametrize('bad, words', [
    (None, 'read'), ({'items': 'x'}, 'read'), ({'items': [{'t': 'text'}] * 401}, 'at most 400'),
    ({'items': [{'t': 'image', 'src': 'https://evil.example/x.png'}]}, 'uploads'),
    ({'items': [{'t': 'image', 'src': 'asset:../../etc/passwd'}]}, 'uploads'),
    ({'items': [{'t': 'path', 'd': 'M0 0L' + '1 1 ' * 9000}]}, 'too detailed'),
    ({'items': [{'t': 'path', 'd': 'M0 0 <script>'}]}, "can't be read"),
    ({'items': [{'t': 'art', 'art': '../x'}]}, 'no name')])
def test_what_cannot_be_put_right_is_refused_in_plain_words(bad, words):
    with pytest.raises(document.DesignError, match=words):
        document.clean(bad)


def test_every_item_survives_cleaning_and_two_items_never_share_an_id():
    doc = _doc(*[dict(i, id='same') for i in ITEMS.values()])
    assert len({i['id'] for i in doc['items']}) == len(ITEMS)
    assert document.clean(doc) == doc


# ── The parts ───────────────────────────────────────────────────────────────

def test_svg_paths_of_every_command_become_plain_ones():
    d = svgpath.plain('m10 10h20v10a5 5 0 0 1-5 5q-5 5-10 0t-5-5s-2-2-3-4c0 0-1-1-2-2z')
    assert set(re.findall('[A-Za-z]', d)) == {'M', 'L', 'C', 'Z'}
    assert svgpath.plain(d) == d
    assert svgpath.bounds('M0 0L10 0L10 5Z') == (0, 0, 10, 5)
    for bad in ('', 'hello', 'L10 10', 'M1'):
        with pytest.raises(svgpath.PathError):
            svgpath.plain(bad)


def test_the_logo_can_be_read_on_white_paper():
    made = logos.pictures()
    assert set(made) == set(document.LOGOS)

    def lettering(data):
        """How light the letters are: 0 black, 765 white."""
        image = Image.open(io.BytesIO(data)).convert('RGBA')
        image = image.crop((image.width // 4, 0, image.width, image.height)).resize((200, 60), Image.NEAREST)
        solid = sorted(sum(p[:3]) for p in image.get_flattened_data() if p[3] > 200)
        return solid[len(solid) // 2]
    assert lettering(made['logo'][0]) < 250 and lettering(made['logo-light'][0]) > 600
    assert made['crest'][1] < 1 < made['logo'][1]


def test_a_picture_is_packed_once_kept_true_and_small():
    """1,200 certificates with one logo: it is packed once, and one in the file however often it is drawn."""
    kept = logos.pictures()
    doc = document.clean(dict(document.blank(), items=[
        {'t': 'image', 'src': 'logo', 'x': x, 'y': 100, 'w': 200, 'h': 50} for x in (50, 300, 550)]))
    pdf._packed.cache_clear()
    files = [pdf.render(doc, dict(document.samples(), name=name), logos=kept) for name in ('One', 'Two', 'Three')]
    assert pdf._packed.cache_info().misses == 1
    assert all(f.count(b'/Subtype /Image') == 2 and len(f) < 200_000 for f in files)      # the logo and its transparency
    clear = Image.new('RGBA', (40, 20), (200, 30, 40, 255))
    clear.paste((10, 120, 60, 0), (20, 0, 40, 20))
    out = io.BytesIO()
    clear.save(out, 'PNG')
    doc = document.clean(dict(document.blank(), bg='#ffffff', items=[
        {'t': 'image', 'src': 'asset:picture-1', 'x': 100, 'y': 100, 'w': 400, 'h': 200}]))
    shown = Image.open(io.BytesIO(certificate_pdf.to_png(pdf.render(doc, document.samples(), pictures={'picture-1': out.getvalue()})))).convert('RGB')
    k = shown.width / 842
    assert shown.getpixel((round(200 * k), round(200 * k))) == (200, 30, 40)
    assert shown.getpixel((round(400 * k), round(200 * k))) == (255, 255, 255)


def test_a_frozen_design_keeps_its_artwork_when_the_library_changes(monkeypatch):
    doc = _doc(ITEMS['art'], ITEMS['frame'], ITEMS['pattern'])
    before = pdf.render(doc, {}, verify_url=LINK)
    frozen = library.freeze(doc)
    monkeypatch.setattr(library, 'art', dict)
    assert certificate_pdf.to_png(pdf.render(frozen, {}, verify_url=LINK), 1) == certificate_pdf.to_png(before, 1)


@pytest.mark.parametrize('style', document.QR_STYLES)
def test_every_square_of_the_code_is_where_a_phone_looks_for_it(style):
    item = dict(ITEMS['qr'], style=style, pad=2)
    _made, page = printed(_doc(item))
    grid = page.convert('L')
    rows, scale = layout.qr_rows(LINK), page.width / 842
    square = item['w'] / (len(rows) + 4)
    n = len(rows)
    tips = {(a + i, b + j) for a, b in ((0, 0), (0, n - 7), (n - 7, 0)) for i in (0, 6) for j in (0, 6)}
    for r, row in enumerate(rows):
        for c, dark in enumerate(row):
            if (r, c) in tips and style != 'square':
                continue                            # the rounded tip of one of the three big corners
            x, y = item['x'] + (c + 2.5) * square, item['y'] + (r + 2.5) * square
            seen = grid.getpixel((int(x * scale), int(y * scale))) < 128
            assert seen == (dark in (1, '1', True)), (style, r, c)


def test_checks_name_what_is_missing_or_cannot_be_read():
    empty = checks.problems(_doc())
    assert [p['level'] for p in empty][:2] == ['stop', 'stop'] and 'name' in empty[0]['text'] and 'QR' in empty[1]['text']
    good = _doc({'t': 'text', 'text': '{{name}}', 'x': 60, 'y': 200, 'w': 720, 'h': 60, 'size': 40, 'one': 1},
                {'t': 'text', 'text': '{{event}} · {{number}}', 'x': 60, 'y': 300, 'w': 720, 'h': 30, 'size': 14},
                {'t': 'signs', 'x': 60, 'y': 420, 'w': 560, 'h': 110}, {'t': 'qr', 'x': 700, 'y': 440, 'w': 80, 'h': 80})
    assert checks.problems(good) == []
    pale = document.clean(dict(good, items=[dict(good['items'][0], fill='#f4f4f4')] + good['items'][1:]))
    assert any('hardly be seen' in p['text'] for p in checks.problems(pale))
    for change, words in (({'w': 9, 'h': 4}, "doesn't fit"), ({'x': 500}, 'over the edge'), ({'y': 290}, 'on top of'),
                          ({'text': '{{name}} 漢'}, "can't be printed")):
        got = checks.problems(document.clean(dict(good, items=[dict(good['items'][0], **change)] + good['items'][1:])))
        assert any(words in p['text'] for p in got), (words, got)


GOOD = [{'t': 'text', 'text': '{{name}} {{event}} {{number}}', 'x': 60, 'y': 200, 'w': 560, 'h': 60, 'size': 24, 'one': 1},
        {'t': 'signs', 'x': 60, 'y': 420, 'w': 500, 'h': 110}]


@pytest.mark.parametrize('change, more, level, words', [
    ({}, None, None, None),
    ({'w': 57, 'h': 57}, None, None, None),
    ({'w': 56, 'h': 56}, None, 'warn', 'at least 20 mm'),
    ({'w': 39, 'h': 39}, None, 'stop', "phones can't read it"),
    ({'r': 20}, None, 'warn', 'Keep it straight'),
    ({'o': 0.5}, None, 'warn', 'Make it solid'),
    ({'pad': 0}, {'t': 'shape', 'x': 784, 'y': 400, 'w': 40, 'h': 160, 'fill': '#123456'}, 'warn', 'Leave an empty edge'),
    ({}, {'t': 'shape', 'x': 784, 'y': 400, 'w': 40, 'h': 160, 'fill': '#123456'}, None, None),
    ({}, {'t': 'shape', 'x': 776, 'y': 400, 'w': 40, 'h': 160, 'fill': '#123456'}, 'warn', 'Leave an empty edge'),
    ({}, {'t': 'line', 'x': 690, 'y': 444, 'w': 100, 'h': 2, 'c': '#123456', 'sw': 2}, 'warn', 'Leave an empty edge'),
    ({'pad': 0}, {'t': 'text', 'text': 'Scan to verify', 'x': 690, 'y': 520, 'w': 100, 'h': 12, 'size': 9}, 'warn', 'too close to the QR'),
    ({}, {'t': 'text', 'text': 'Scan to verify', 'x': 690, 'y': 522, 'w': 100, 'h': 12, 'size': 9}, None, None)])
def test_the_code_needs_a_place_of_its_own(change, more, level, words):
    """As on a real certificate: 20 mm, straight, solid, with an empty edge four squares wide (UPG-802)."""
    code = dict({'t': 'qr', 'x': 700, 'y': 440, 'w': 80, 'h': 80, 'pad': 4}, **change)
    got = checks.problems(_doc(*GOOD, code, *([more] if more else [])))
    assert [p['level'] for p in got] == ([level] if level else []), got
    assert not words or words in got[0]['text']


@pytest.mark.parametrize('above, hidden', [
    ({'t': 'shape', 'x': 60, 'y': 200, 'w': 300, 'h': 60, 'fill': '#ffffff'}, 'is partly covered'),     # white on white paper
    ({'t': 'shape', 'x': 60, 'y': 200, 'w': 300, 'h': 60, 'fill': '#123456', 'o': 0.2}, None),          # seen through
    ({'t': 'shape', 'x': 40, 'y': 190, 'w': 600, 'h': 90, 'stroke': '#123456', 'sw': 2}, None),         # only a line round it
    ({'t': 'shape', 'x': 730, 'y': 470, 'w': 20, 'h': 20, 'fill': '#ffffff'}, 'The QR code is partly covered'),
    ({'t': 'shape', 'x': 60, 'y': 420, 'w': 250, 'h': 110, 'fill': '#ffffff'}, 'The signatures are partly covered')])
def test_the_check_names_words_that_something_covers(above, hidden):
    items = [*GOOD, {'t': 'qr', 'x': 700, 'y': 440, 'w': 80, 'h': 80, 'pad': 4}]
    assert checks.problems(_doc(dict(above, id='x9'), *items)) == [] or not hidden                      # under them it is fine
    got = checks.problems(_doc(*items, above))
    assert [p['level'] for p in got] == (['warn'] if hidden else []), got
    assert not hidden or hidden in got[0]['text']


def test_the_check_says_when_only_a_long_name_runs_under_something():
    name = {'t': 'text', 'text': '{{name}}', 'x': 60, 'y': 200, 'w': 560, 'h': 60, 'size': 30, 'one': 1, 'al': 'l'}
    rest = [dict(GOOD[0], text='{{event}} {{number}}', y=300), GOOD[1], {'t': 'qr', 'x': 700, 'y': 440, 'w': 80, 'h': 80, 'pad': 4}]
    over = {'t': 'shape', 'x': 330, 'y': 190, 'w': 120, 'h': 80, 'fill': '#ffffff'}
    said = [p['text'] for p in checks.problems(_doc(*rest, name, over))]
    assert said == ['A long name is partly covered by something above it. Bring “Name” to the front.'], said
    said = [p['text'] for p in checks.problems(_doc(*rest, name, dict(over, x=60)))]
    assert said == ['“Name” is partly covered by something above. Bring it to the front.'], said


def test_the_check_speaks_of_details_by_their_names():
    items = [{'t': 'text', 'text': '**{{name}}**', 'x': 60, 'y': 200, 'w': 560, 'h': 60, 'size': 24, 'one': 1},
             {'t': 'text', 'text': '{{event}} {{number}}', 'x': 60, 'y': 210, 'w': 560, 'h': 60, 'size': 24, 'one': 1},
             {'t': 'signs', 'x': 60, 'y': 400, 'w': 500, 'h': 110}, {'t': 'qr', 'x': 480, 'y': 420, 'w': 80, 'h': 80, 'pad': 4}]
    said = [p['text'] for p in checks.problems(_doc(*items), look=False)]
    assert any('Event name Certificate number' in text for text in said), said
    assert 'The signatures and the QR code are on top of each other.' in said
    assert not any('{{' in text or ' and The ' in text for text in said), said


def test_the_library_files_match_their_sources():
    assert build.out_of_date() == [], 'run: python -m certstudio.build'


def test_every_ready_font_is_in_the_browsers_list():
    listing = fonts.listing()
    assert {f['key'] for f in listing['fonts']} == set(certificate_pdf.FACES)
    needed = [f for _label, regular, bold in certificate_pdf.FACES.values() for f in (regular, bold) if f]
    assert not [f for f in needed if not os.path.exists(os.path.join(certificate_pdf.FONT_DIR, f))]
    assert set(listing['fallback']) == {'n', 'k', 'd'}
