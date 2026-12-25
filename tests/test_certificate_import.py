"""
tests/test_certificate_import.py — UPG-815: a design made somewhere else becomes
one that can be changed. PowerPoint, PDF and SVG files keep their words, shapes
and pictures in their places; harmful, broken and foreign files are answered in
plain words; every design gets its checking code; a design kept as a file comes
back the same. The window is tested in tests/test_certificate_import_window.py.
"""
import io
import json
import zipfile

import pytest
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from reportlab.pdfgen import canvas

import services_certificate_assets as assets
import services_certificate_import as importing
import services_certificate_studio as studio
from certstudio import checks, document
from certstudio.importing import Unreadable, code, offers, pdf, pptx, svg
from certstudio.pdf import render
from services_pdf_read import open_pdf, picture
from tests import made_pptx as made
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)

IMPORT = '/certificates/studio/import'
VALUES = {'name': 'Ananya Rao', 'event': 'Robot Design Challenge'}


def png(size=(120, 80), colour=(200, 30, 40), mark=None):
    image = Image.new('RGB', size, colour)
    if mark:
        ImageDraw.Draw(image).rectangle((0, 0, size[0] // 2 - 1, size[1]), fill=mark)
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


def drawn(doc, pictures=None, scale=2.0, values=None):
    with open_pdf(render(doc, values or {}, pictures=pictures or {})) as pages:
        return picture(pages[0], scale).convert('RGB')


def near(a, b, by=1.5):
    return all(abs(x - y) <= by for x, y in zip(a, b))


def box(item):
    return item['x'], item['y'], item['w'], item['h']


def words(doc, start):
    return next(i for i in doc['items'] if i['t'] == 'text' and i['text'].replace('**', '').startswith(start))


def like(a, b, scale=2.0):
    """How far the most different small part of two pictures is apart (0 to 255)."""
    b = b.resize(a.size)
    apart = ImageChops.difference(*(i.filter(ImageFilter.BoxBlur(2)) for i in (a, b))).convert('L')
    return apart.resize((a.width // 12, a.height // 12), Image.BOX).getextrema()[1]


# ── Criterion 1: PowerPoint ─────────────────────────────────────────────────

def test_a_slide_keeps_its_words_shapes_and_pictures_in_their_places():
    slide = (made.shape('rect', 40, 30, 200, 60, 'B8860B') + made.shape('ellipse', 600, 100, 90, 90, '7A1F2B', line='000000')
             + made.shape('rect', 200, 250, 440, 50, '', text=made.words('Certificate of Merit', 32, '1F2A44', 'Montserrat', 'ctr', True))
             + made.picture('rId9', 60, 400, 120, 80))
    taken = pptx.read(made.deck(slide, media={'a.png': png()}, links=[('rId9', 'image', '../media/a.png')]))
    doc = taken.design()
    assert doc['page'] == 'landscape' and taken.pages == 1
    shown = drawn(doc, taken.pictures)
    for at, colour in (((60, 60), (184, 134, 11)), ((645, 145), (122, 31, 43)), ((120, 440), (200, 30, 40)), ((400, 520), (255, 255, 255))):
        assert near(shown.getpixel((at[0] * 2, at[1] * 2)), colour, 6), at
    title = words(doc, 'Certificate of Merit')
    assert near((title['size'], title['x'] + title['w'] / 2), (32, 420), 1.5) and title['al'] == 'c' and title['fill'] == '#1f2a44'
    assert title['font'].startswith('montserrat')
    image = next(i for i in doc['items'] if i['t'] == 'image')
    assert near(box(image), (60, 400, 120, 80))


def test_groups_the_layout_and_the_theme_count_too():
    # A group drawn at half its size, a coloured band on the layout, a background and a title that only the master describes
    inside = made.shape('rect', 0, 0, 100, 100, '2E7D5B') + made.shape('rect', 100, 100, 100, 100, '3B5BA5')
    theme_fill = '<a:solidFill><a:schemeClr val="accent2"/></a:solidFill>'
    slide = (made.group(inside, 300, 200, 100, 100, inner=(0, 0, 200, 200)) + made.placed('<p:ph type="title"/>', made.words('Hall of Fame', 30, '')
             .replace('<a:noFill/>', '')))
    layout = made.shape('rect', 0, 560, 842, 35, theme_fill) + made.shape('rect', 121, 60, 600, 60, '', ph='<p:ph type="title"/>', text=made.words('Click', 40))
    ground = '<p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg2"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
    taken = pptx.read(made.deck(slide, layout=layout, background=ground))
    doc = taken.design()
    shown = drawn(doc, taken.pictures)
    for at, colour in (((325, 225), (46, 125, 91)), ((375, 275), (59, 91, 165)), ((375, 225), (244, 239, 228)), ((420, 577), (122, 31, 43)),
                       ((20, 20), (244, 239, 228))):
        assert near(shown.getpixel((at[0] * 2, at[1] * 2)), colour, 6), at
    title = words(doc, 'Hall of Fame')                       # colour, font and place come from the master and the layout
    assert title['fill'] == '#1f2a44' and title['font'].startswith('playfair') and near((title['x'] + title['w'] / 2,), (421,), 2) and 55 <= title['y'] <= 125
    assert not any('Click' in i.get('text', '') for i in doc['items'])


def test_turned_flipped_and_cropped_parts_look_as_they_did():
    two = png((100, 100), (0, 0, 200), mark=(220, 0, 0))     # red on the left, blue on the right
    slide = (made.shape('rtTriangle', 100, 100, 100, 100, '1B365D') + made.shape('rtTriangle', 300, 100, 100, 100, '1B365D', flip='H')
             + made.shape('rect', 500, 140, 100, 20, '1B365D', turn=90) + made.picture('rId9', 100, 300, 100, 100, crop='l="50000"')
             + made.picture('rId9', 300, 300, 100, 100, flip='H'))
    taken = pptx.read(made.deck(slide, media={'a.png': two}, links=[('rId9', 'image', '../media/a.png')]))
    shown = drawn(taken.design(), taken.pictures)
    navy, white, red, blue = (27, 54, 93), (255, 255, 255), (220, 0, 0), (0, 0, 200)
    for at, colour in (((115, 185), navy), ((185, 115), white), ((385, 185), navy), ((315, 115), white), ((550, 105), navy), ((510, 150), white),
                       ((120, 350), blue), ((320, 350), blue), ((380, 350), red)):
        assert near(shown.getpixel((at[0] * 2, at[1] * 2)), colour, 14), at


def test_another_slide_can_be_chosen():
    deck = made.deck(*(made.shape('rect', 100, 100, 400, 60, '', text=made.words(f'Slide number {n}', 24)) for n in (1, 2, 3)))
    assert words(pptx.read(deck, 3).design(), 'Slide number 3') and pptx.read(deck, 2).pages == 3


# ── Criterion 2: PDF ────────────────────────────────────────────────────────

@pytest.mark.parametrize('name', ['event-robot-design', 'gold-filigree', 'temple-border'])
def test_a_pdf_can_be_changed_and_looks_as_it_did(name):
    raw = json.load(open(f'static/certstudio/templates/{name}.json'))
    doc = document.clean(raw.get('doc', raw))
    printed = render(doc, dict(document.samples(), **VALUES))
    taken = pdf.read(printed)
    new = taken.design()
    line = words(new, 'Ananya Rao')
    without = dict(new, items=[i for i in new['items'] if i['t'] != 'text'])
    bare = dict(doc, items=[i for i in doc['items'] if i['t'] != 'text'])
    # The words left out of both: what lies behind them is whole, not white boxes
    assert like(drawn(bare, values=document.samples()), drawn(without, taken.pictures)) < 90
    changed = dict(new, items=[dict(i, text='Ravi Kumar') if i['id'] == line['id'] else i for i in new['items']])
    with open_pdf(render(changed, {}, pictures=taken.pictures)) as pages:
        text = pages[0].get_textpage().get_text_range()
    assert 'Ravi Kumar' in text and 'Ananya' not in text


# ── Criterion 3: SVG ────────────────────────────────────────────────────────

def test_an_svg_keeps_shapes_gradients_words_pictures_and_clipping():
    import base64
    data = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 842 595" width="842" height="595">
      <defs><linearGradient id="g"><stop offset="0" stop-color="#ff0000"/><stop offset="1" stop-color="#0000ff"/></linearGradient>
      <clipPath id="c"><rect x="600" y="100" width="50" height="100"/></clipPath></defs>
      <style>.band {{ fill: #2e7d5b }}</style>
      <rect class="band" x="0" y="0" width="842" height="40"/><rect x="100" y="100" width="300" height="60" fill="url(#g)"/>
      <g transform="translate(100 200) scale(2)"><circle cx="30" cy="30" r="20" fill="#b8860b"/></g>
      <rect x="600" y="100" width="100" height="100" fill="#7a1f2b" clip-path="url(#c)"/>
      <image x="500" y="300" width="120" height="80" xlink:href="data:image/png;base64,{base64.b64encode(png()).decode()}"/>
      <text x="421" y="480" font-family="Montserrat" font-size="28" text-anchor="middle" fill="#1f2a44">Certificate of Merit</text></svg>'''.encode()
    taken = svg.read(data)
    doc = taken.design()
    shown = drawn(doc, taken.pictures)
    for at, colour in (((400, 20), (46, 125, 91)), ((160, 260), (184, 134, 11)), ((625, 150), (122, 31, 43)), ((675, 150), (255, 255, 255)),
                       ((560, 340), (200, 30, 40)), ((160, 215), (255, 255, 255))):
        assert near(shown.getpixel((at[0] * 2, at[1] * 2)), colour, 8), at
    left, right = shown.getpixel((220, 260)), shown.getpixel((780, 260))
    assert left[0] > 200 > 60 > left[2] and right[2] > 200 > 60 > right[0]
    title = words(doc, 'Certificate of Merit')
    assert near((title['size'], title['x'] + title['w'] / 2), (28, 421), 3) and title['fill'] == '#1f2a44'


# ── Criterion 4: what is refused ────────────────────────────────────────────

def _zip(**files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name.replace('__', '/').replace('_', '.'), data)
    return out.getvalue()


def _locked():
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.pdfgen.canvas import Canvas
    out = io.BytesIO()
    page = Canvas(out, encrypt=StandardEncryption('test-only', canPrint=0))
    page.drawString(100, 100, 'secret')
    page.save()
    return out.getvalue()


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 842 595">%s</svg>'
LAUGHS = (b'<!DOCTYPE svg [<!ENTITY a "' + b'ha' * 50 + b'">' + b''.join(b'<!ENTITY %c "%s">' % (98 + n, b'&%c;' % (97 + n) * 20) for n in range(8))
          + b']><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 842 595"><text>&i;</text></svg>')


@pytest.mark.parametrize('data, said', [
    (b'', 'Choose a file'), (b'just some words', "can't be opened here"), (b'%PDF-1.7\nnothing', "This PDF can't be read"), (_locked(), 'locked with a password'),
    (_zip(word__document_xml='<w/>'), 'Word file'), (_zip(xl__workbook_xml='<w/>'), 'Excel file'), (b'8BPS' + b'\0' * 40, 'Photoshop'),
    (b'\xd0\xcf\x11\xe0' + b'\0' * 600, 'old Office file'), (b'PK\x03\x04broken', 'broken'), (made.deck('')[:900], 'broken'),
    (_zip(ppt__presentation_xml='<broken'), ''), (LAUGHS, "can't be read"), (SVG % b'<rect', "can't be read"),
    (b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>' + SVG % b'<text>&x;</text>', 'asks for other files'),
    (b'{"format": "saptha-certificate-design", "version": 99}', 'newer version'), (b'{"format": "saptha-certificate-design"}', 'broken'),
], ids=range(16))
def test_what_cant_be_opened_is_said_in_plain_words(data, said):
    with pytest.raises(document.DesignError) as told:
        kind = importing.kind_of(data)
        importing._opened(data) if kind == 'own' else importing._read(data, 1, {})
    text = str(told.value)
    assert said in text and text.endswith('.') and not any(word in text for word in ('Error', 'Traceback', 'xml', 'None'))


def test_far_too_large_files_are_refused(monkeypatch):
    monkeypatch.setattr(importing, 'MAX_BYTES', 2000)
    with pytest.raises(Unreadable, match='25 MB or smaller'):
        importing._read(SVG % (b'<g/>' * 900), 1, {})
    # Small on the disk, enormous when it is unpacked
    monkeypatch.undo()
    monkeypatch.setattr(pptx, 'MOST_BYTES', 3_000_000)
    with pytest.raises(Unreadable, match='too large'):
        pptx.read(made.deck(made.shape(), extra={'ppt/media/big.png': b'\0' * 4_000_000}))
    monkeypatch.setattr(svg, 'MOST_NODES', 500)
    with pytest.raises(Unreadable, match='more parts'):
        svg.read(SVG % (b'<rect width="1" height="1"/>' * 600))


def test_nothing_outside_the_file_is_opened(monkeypatch, tmp_path):
    import socket
    import urllib.request
    secret = tmp_path / 'secret.png'
    secret.write_bytes(png((50, 50), (1, 200, 3)))
    asked = []
    monkeypatch.setattr(socket.socket, 'connect', lambda *a: asked.append(a))
    monkeypatch.setattr(urllib.request, 'urlopen', lambda *a, **k: asked.append(a))
    real = open
    monkeypatch.setattr('builtins.open', lambda name, *a, **k: (asked.append(name) if 'secret' in str(name) else None) or real(name, *a, **k))
    here = f'file://{secret}'.encode()
    drawing = SVG % (b'<image href="' + here + b'" width="90" height="90"/><image href="https://example.org/a.png" width="90" height="90"/>'
                     b'<use href="https://example.org/a.svg#x"/><script>alert(1)</script><rect x="9" y="9" width="50" height="50" onload="alert(1)"/>')
    taken = svg.read(drawing)
    assert not taken.pictures and 'alert' not in json.dumps(taken.design())
    deck = made.deck(made.shape() + made.picture('rId9', 10, 10, 50, 50) + made.picture('rId8', 90, 10, 50, 50),
                     links=[('rId9', 'image', here.decode()), ('rId8', 'image', '../../../../secret.png')])
    assert not pptx.read(deck).pictures
    assert not asked


# ── Criterion 5: the QR code, and the words that change ─────────────────────

def _checked(doc, pictures):
    return [p for p in checks.problems(doc, pictures=pictures) if 'QR' in json.dumps(p)]


@pytest.mark.parametrize('slide', [
    made.shape('rect', 0, 0, 842, 595, '14213D') + made.shape('rect', 200, 250, 440, 50, '', text=made.words('Your Name', 32, 'FFFFFF')),
    made.shape('rect', 620, 440, 222, 155, '7A1F2B') + made.shape('rect', 200, 250, 440, 50, '', text=made.words('[Name]', 32)),
    ''.join(made.shape('rect', x * 30, y * 30, 15, 15, '7A1F2B') for x in range(28) for y in range(20)),
], ids=['dark', 'corner', 'full'])
def test_every_design_has_a_code_that_phones_can_read(slide):
    found = importing._read(made.deck(slide), 1, {})[1]
    doc, happened = importing._with_code(found.design(), drawn(found.design(), found.pictures))
    assert happened in ('placed', 'crowded')
    spot = next(i for i in doc['items'] if i['t'] == 'qr')
    assert min(spot['w'], spot['h']) >= checks.QR_LEAST and '{{number}}' in json.dumps(doc) and not _checked(doc, found.pictures)
    shown = drawn(doc, found.pictures, 3, document.samples())
    around = shown.crop([int(v * 3) for v in (spot['x'] - 2, spot['y'] - 2, spot['x'] + spot['w'] + 2, spot['y'] + spot['h'] + 2)])
    assert around.convert('L').getextrema() == (0, 255) or around.convert('L').getextrema()[1] > 214


def test_a_pdf_with_two_places_to_sign():
    """The code stays clear of both lines, and a space of its own between two words isn't called a drawing."""
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=(842, 595))
    for n, word in enumerate(('Recipient', ' ', 'Name')):
        page.setFont('Times-Italic', 40)
        page.drawString(300 + n * 90 + (60 if n == 2 else 0), 350, word)
    for x, who in ((90, 'Coordinator'), (580, 'Principal')):
        page.rect(x, 95, 170, 0.75, stroke=0, fill=1)
        page.setFont('Helvetica', 11)
        page.drawCentredString(x + 85, 80, who)
    page.showPage()
    page.save()
    taken = pdf.read(out.getvalue())
    assert not any('drawings' in note for note in taken.notes)
    doc = document.clean(taken.design())
    with open_pdf(render(doc, {}, pictures=taken.pictures)) as pages:
        got = code.place(doc, picture(pages[0], 2.0))
    spot = next(i for i in got['items'] if i['t'] == 'qr')
    assert got['calm']
    for left, right in ((90, 260), (580, 750)):              # beside a line, or wholly above the room for a signature
        assert spot['x'] >= right + 12 or spot['x'] + spot['w'] <= left - 12 or spot['y'] + spot['h'] <= 500 - 40, spot


def test_a_corner_is_taken_on_rough_paper():
    import random
    rough = random.Random(4)
    page = Image.new('RGB', (842, 595), (226, 206, 168))
    page.putdata([tuple(c + rough.randint(-14, 14) for c in (226, 206, 168)) for _n in range(842 * 595)])
    page.paste((228, 208, 170), (300, 80, 460, 260))         # one smooth place, far from every corner
    spot = next(i for i in code.place({'page': 'landscape', 'items': []}, page)['items'] if i['t'] == 'qr')
    assert spot['x'] > 600 and spot['y'] > 400


def test_the_files_own_code_gives_its_place():
    import qrcode
    out = io.BytesIO()
    qrcode.make('https://example.org/my-club').save(out)
    slide = made.picture('rId9', 60, 440, 90, 90) + made.shape('rect', 200, 250, 440, 50, '', text=made.words('Your Name', 32))
    deck = made.deck(slide, media={'q.png': out.getvalue()}, links=[('rId9', 'image', '../media/q.png')])
    taken = pptx.read(deck)
    doc = taken.design()
    image = drawn(doc, taken.pictures)
    new, happened = importing._with_code(doc, image)
    spot = next(i for i in new['items'] if i['t'] == 'qr')
    assert happened == 'instead' and not any(i['t'] == 'image' for i in new['items'])
    assert near((spot['x'] + spot['w'] / 2, spot['y'] + spot['h'] / 2), (105, 485), 3)
    kept, happened = importing._with_code(doc, image, True)
    assert happened == 'placed' and {'image', 'qr'} <= {i['t'] for i in kept['items']}


def test_words_that_change_are_offered():
    def row(text, y, size=16):
        return made.shape('rect', 100, y, 640, 30, '', text=made.words(text, size))
    doc = pptx.read(made.deck(row('Certificate of Participation', 60, 34) + row('This is presented to', 130) + row('Olivia Wilson', 180, 40)
                              + row('for taking part in [Event Name]', 260) + row('held on ________', 300) + row('12 March 2026', 340) + row('Principal', 480))).design()
    told = {i['text']: (i['to'], i['sure']) for i in offers(doc)}
    assert told['Olivia Wilson'] == ('{{name}}', True) and told['for taking part in [Event Name]'] == ('for taking part in {{event}}', True)
    assert told['held on ________'] == ('held on {{date}}', True) and told['Certificate of Participation'] == ('{{title}}', False)
    assert told['Principal'] == ('', False) and told['This is presented to'] == ('', False)
    said = {i['text']: i['to'] for i in offers(pptx.read(made.deck(row('awarded to', 100) + row('Best Coder', 150) + row('Your Name', 200))).design())}
    assert said['Your Name'] == '{{name}}' and not said['Best Coder']


# ── The portal's answers, and criterion 7: a design as a file ───────────────

def _send(client, data, name='Our club.pptx', **fields):
    return client.post(IMPORT, data=dict(fields, file=(io.BytesIO(data), name)), content_type='multipart/form-data')


def _stored(db, kind):
    return sum(1 for a in db.collection(kind).stream())


def _deck():
    slide = (made.shape('rect', 0, 0, 842, 40, 'B8860B') + made.shape('rect', 200, 250, 440, 50, '', text=made.words('YOUR NAME', 32, font='Foreign Sans'))
             + made.picture('rId9', 60, 400, 120, 80))
    return made.deck(slide, media={'a.png': png()}, links=[('rId9', 'image', '../media/a.png')])


def test_a_file_is_looked_at_before_anything_is_kept(site):  # noqa: F811
    before = _stored(site['db'], 'certificate_assets')
    seen = _send(site['owner'], _deck(), step='look').get_json()
    assert _stored(site['db'], 'certificate_assets') == before
    assert seen['kind'] == 'pptx' and seen['name'] == 'Our club' and seen['picture'].startswith('data:image/webp;base64,')
    assert seen['fonts'][0]['asked'] == 'Foreign Sans' and 'put in an empty place' in seen['notes'][0]
    [row] = seen['words']
    assert row['to'] == '{{name}}' and row['sure']
    got = _send(site['owner'], _deck(), step='take', words=json.dumps({row['id']: 'yes'})).get_json()
    name = words(got['doc'], '{{name}}')
    assert name['case'] == 'upper' and name['one'] and any(i['t'] == 'qr' for i in got['doc']['items'])
    # The parts of a design don't fill the person's own pictures
    assert _stored(site['db'], 'certificate_assets') == before + 1
    assert not assets.pictures(site['db'], site['people']['owner'])
    left = _send(site['owner'], _deck(), step='take', words='{}').get_json()['doc']
    assert words(left, 'YOUR NAME')


def test_two_people_can_have_the_same_font_file(site):  # noqa: F811
    data = open('static/fonts/certificate/Cinzel-Regular.ttf', 'rb').read()
    for who in ('owner', 'other'):
        record = assets.add_font(site['db'], site['people'][who], data, 'Letters.ttf')
        assert [f['key'] for f in assets.fonts(site['db'], site['people'][who])] == [record['id']]


def test_only_organisers_open_files_and_bad_ones_are_answered(site):  # noqa: F811
    said = _send(site['owner'], _zip(word__document_xml='<w/>'), 'Certificate.docx', step='look')
    assert said.status_code == 400 and 'Word file' in said.get_json()['error']
    assert _send(site['app'].test_client(), _deck(), step='look').status_code in (302, 401, 403)


def test_a_picture_becomes_the_page_behind_new_words(site):  # noqa: F811
    got = _send(site['owner'], png((1684, 1190), (240, 230, 210)), 'design.png', step='take').get_json()['doc']
    image = next(i for i in got['items'] if i['t'] == 'image')
    assert near(box(image), (0, 0, 842, 595), 2) and image['lock'] and got['items'][0]['id'] == image['id']


def test_a_design_kept_as_a_file_comes_back_the_same(site):  # noqa: F811
    db, owner = site['db'], site['people']['owner']
    face = assets.add_font(db, owner, open('static/fonts/certificate/Cinzel-Regular.ttf', 'rb').read(), 'Letters.ttf')
    doc = _send(site['owner'], _deck(), step='take').get_json()['doc']
    doc['items'] = [dict(i, font=face['id']) if i['t'] == 'text' else i for i in doc['items']]
    doc = studio.cleaned(db, doc)
    kept = site['owner'].post('/certificates/studio/file', json={'name': 'Our own', 'doc': doc})
    assert kept.status_code == 200 and 'attachment' in kept.headers['Content-Disposition']
    plain = json.loads(kept.data)
    assert plain['format'] == 'saptha-certificate-design' and plain['version'] == 1 and len(plain['pictures']) == len(plain['fonts']) == 1
    # Another organiser, who has neither the picture nor the font
    seen = _send(site['other'], kept.data, 'x.json', step='look').get_json()
    back = _send(site['other'], kept.data, 'x.json', step='take').get_json()
    assert seen['kind'] == 'own' and back['name'] == 'Our own' and back['fonts'][0]['name'] == 'Cinzel'

    def look(d):
        ids = {i['src'][6:] for i in d['items'] if i['t'] == 'image'}
        return drawn(d, {k: assets.stored(assets.find(db, k)['key']) for k in ids}) if not assets.font_keys(d) else _with_own(db, d, ids)
    first, second = look(doc), look(back['doc'])
    assert ImageChops.difference(first, second).getbbox() is None
    strip = [{k: v for k, v in i.items() if k not in ('src', 'font')} for i in doc['items']]
    assert strip == [{k: v for k, v in i.items() if k not in ('src', 'font')} for i in back['doc']['items']]


def _with_own(db, doc, ids):
    pictures = {k: assets.stored(assets.find(db, k)['key']) for k in ids}
    return importing._drawn(doc, pictures, assets.fonts_of(db, assets.font_keys(doc))).convert('RGB')


# ── Templates made elsewhere with our prompt ────────────────────────────────

def test_the_example_in_the_prompt_for_other_agents_opens_as_a_whole_certificate():
    from certstudio.importing import svg
    from services_certificate_import import _changing
    with open('docs/certificate-template-prompt.txt', encoding='utf-8') as text:
        prompt = text.read()
    example = prompt[prompt.index('<svg xmlns'):prompt.index('</svg>') + 6]
    taken = svg.read(example.encode())
    doc = _changing(taken.design(), None)
    kinds = {i['t']: i for i in doc['items']}
    assert not taken.notes and not taken.swapped and not taken.pictures             # nothing left out, no font exchanged
    assert [round(kinds['qr'][k]) for k in 'xywh'] == [70, 440, 66, 66] and kinds['qr']['pad'] == 4
    assert [round(kinds['signs'][k]) for k in 'xywh'] == [180, 440, 592, 88] and kinds['signs']['c'] == '#0f2447'
    assert kinds['image']['src'] == 'logo' and kinds['image']['w'] / kinds['image']['h'] == pytest.approx(4.089, abs=0.01)
    words = {i['text']: i for i in doc['items'] if i['t'] == 'text'}
    assert '[organised by the {{department}}][ on {{date}}]' in words and words['{{name}}']['w'] == pytest.approx(620)
    assert set(document.fields_of(doc)) >= {'title_first', 'title_rest', 'name', 'phrase', 'event', 'department', 'date', 'number'}
    assert checks.problems(doc) == []


@pytest.mark.parametrize('more, src', [('', 'logo'), (' data-ground="dark"', 'logo-light')])
def test_places_marked_in_an_svg_are_kept(more, src):
    from certstudio.importing import svg
    doc = svg.read(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 421 297.5"><rect id="QR_place" x="10" y="200" width="20" height="20" fill="#222222"/>
        <rect id="logo-place" x="100" y="10" width="100" height="100" fill="none"{more}/><rect id="signature-place" x="60" y="200" width="200" height="44"/>
        <rect id="place" x="300" y="20" width="50" height="50" fill="#aa0000"/></svg>'''.encode()).design()
    kinds = {i['t']: i for i in doc['items']}
    assert kinds['qr']['w'] == kinds['qr']['h'] == 62 and kinds['qr']['bg'] == '#ffffff'      # never too small for a phone, never on dark
    assert kinds['image']['src'] == src and round(kinds['signs']['w']) == 400
    assert kinds['shape']['fill'] == '#aa0000' and len(doc['items']) == 4
