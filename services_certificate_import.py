"""
services_certificate_import.py — a design made somewhere else, opened in the studio (UPG-815).

    look(…)   what is in the file: a picture of the page, its words, notes; nothing is stored
    take(…)   the design itself, with the words the organiser chose and its pictures stored
    keep(…)   a design as a file of its own, which look and take read again

A PowerPoint (.pptx), PDF (also Illustrator's .ai) or SVG file keeps its words,
shapes and pictures as parts that can be changed; a JPG, PNG or WebP picture
becomes the page behind new words. certstudio/importing/ reads them. A file is
told by what is in it, never by its name, and what can't be opened is answered
with how to save it so that it can.
"""
import base64
import binascii
import datetime
import hashlib
import io
import json
import re
import zipfile
from typing import Any, Dict, List, Optional

import services_certificate_assets as assets
import services_certificate_studio as studio
from certstudio import document, fonts, library
from certstudio.document import MERGE
from certstudio.importing import Taken, Unreadable, code, offers

MAX_BYTES = 25 * 1024 * 1024
MAX_OWN = 30 * 1024 * 1024                      # a design file: its pictures and fonts take a third more as text
FORMAT, FORMAT_VERSION = 'saptha-certificate-design', 1
WAY = "Save it as a PowerPoint (.pptx), PDF or SVG file, and bring that."
ABOUT = ("A certificate design of SapthaEvent. Open it in the certificate studio with “Open your own design”. "
         "`doc` is the design: a page of 842 × 595 points (595 × 842 upright) and its items from back to front; "
         "`doc.lib` holds the drawings it uses, `pictures` and `fonts` the files, as base64.")
OTHER_ZIPS = (
    ('word/document.xml', "This is a Word file. In Word choose File › Save as › PDF, and bring the PDF."),
    ('xl/workbook.xml', "This is an Excel file. Choose File › Save as › PDF, and bring the PDF."),
    ('index/document.iwa', "This is a Keynote, Pages or Numbers file. Choose File › Export to › PowerPoint or PDF, and bring that."),
    ('index.zip', "This is a Keynote, Pages or Numbers file. Choose File › Export to › PowerPoint or PDF, and bring that."),
    ('content/riffdata.cdr', "This is a CorelDRAW file. Choose File › Export › SVG or PDF, and bring that."),
    ('content.xml', f"This is a LibreOffice file. {WAY}"),
    ('canvas.fig', "This is a Figma file. Select the page, choose Export › SVG or PDF, and bring that."),
    ('document.json', "This is a Sketch or Adobe XD file. Export the page as SVG or PDF, and bring that."),
)
OTHER_FILES = (
    (b'\xd0\xcf\x11\xe0', "This is an old Office file (.ppt or .doc), or one with a password. Open it, save it as PowerPoint (.pptx) or PDF "
                          "without a password, and bring that."),
    (b'8BPS', "This is a Photoshop file. Choose File › Save a copy › PDF, or PNG, and bring that."),
    (b'%!PS', "This is an EPS or old Illustrator file. Save it as PDF or SVG, and bring that."),
    (b'\xc5\xd0\xd3\xc6', "This is an EPS file. Save it as PDF or SVG, and bring that."),
    (b'\x06\x06\xed\xf5', "This is an InDesign file. Choose File › Export › PDF, and bring that."),
    (b'fig-kiwi', "This is a Figma file. Select the page, choose Export › SVG or PDF, and bring that."),
    (b'GIF8', "This is a GIF. Save the picture as PNG or JPG, and bring that."),
    (b'BM', "This is a BMP picture. Save it as PNG or JPG, and bring that."),
    (b'II*\x00', "This is a TIFF picture. Save it as PNG or JPG, and bring that."),
    (b'MM\x00*', "This is a TIFF picture. Save it as PNG or JPG, and bring that."),
    (b'Rar!', "This is a packed folder. Unpack it, and bring the design inside."),
    (b'7z\xbc\xaf', "This is a packed folder. Unpack it, and bring the design inside."),
)
UNKNOWN = ("This kind of file can't be opened here. Bring a PowerPoint (.pptx), PDF or SVG file, a JPG, PNG or WebP picture, "
           "or a design file saved here.")
PICTURE = ("This is a picture, so the words in it can't be changed. Put the name and the other details on top. "
           "For words you can change, bring the design as PowerPoint, PDF or SVG.")


# ── What kind of file it is ─────────────────────────────────────────────────

def kind_of(data: bytes) -> str:
    """'pptx', 'pdf', 'svg', 'picture' or 'own'; what it isn't is said in words."""
    head = data[:1024]
    if not data:
        raise Unreadable("Choose a file to open.")
    if head.startswith((b'\x89PNG\r\n', b'\xff\xd8\xff')) or (head[:4] == b'RIFF' and head[8:12] == b'WEBP'):
        return 'picture'
    if b'%PDF-' in head:
        return 'pdf'
    if head.startswith(b'PK\x03\x04') or head.startswith(b'PK\x05\x06'):
        return _zipped(data)
    if head[:2] == b'\x1f\x8b':
        return 'svg'
    if head[:4] == b'RIFF' and head[8:11] == b'CDR':
        raise Unreadable("This is a CorelDRAW file. Choose File › Export › SVG or PDF, and bring that.")
    if head[4:8] == b'ftyp':
        raise Unreadable("This is a phone's picture (HEIC) or a video. Save the picture as JPG or PNG, and bring that.")
    for start, answer in OTHER_FILES:
        if head.startswith(start):
            raise Unreadable(answer)
    text = head.lstrip(b'\xef\xbb\xbf \t\r\n')
    if text.startswith(b'{'):
        return 'own'
    if text.startswith(b'<') and re.search(rb'<(\w+:)?svg[\s>]', data[:200_000]):
        return 'svg'
    if re.match(rb'(?i)<!doctype html|<html', text):
        raise Unreadable("This is a web page, not a design. In Canva choose Share › Download, and pick PDF Print or PPTX.")
    raise Unreadable(UNKNOWN)


def _zipped(data: bytes) -> str:
    try:
        names = {n.lower() for n in zipfile.ZipFile(io.BytesIO(data)).namelist()}
    except (zipfile.BadZipFile, ValueError, OSError):
        raise Unreadable("This file is broken. Save it again, and bring the new one.")
    if any(n.startswith('ppt/') for n in names):
        return 'pptx'
    for name, answer in OTHER_ZIPS:
        if name in names:
            raise Unreadable(answer)
    raise Unreadable("This is a packed folder (.zip). Unpack it, and bring the design inside."
                     if any(n.endswith(('.pdf', '.pptx', '.svg', '.png', '.jpg')) for n in names) else UNKNOWN)


# ── Reading ─────────────────────────────────────────────────────────────────

def _read(data: bytes, page: int, own_fonts: Dict[str, str]) -> tuple:
    """(kind, what was taken)."""
    kind = kind_of(data)
    if len(data) > MAX_BYTES:
        raise Unreadable("The file must be 25 MB or smaller. Save the certificate's page on its own, or make its pictures smaller.")
    if kind == 'picture':
        return kind, _picture(data)
    from importlib import import_module
    reader = import_module(f'certstudio.importing.{kind}')
    try:
        return kind, reader.read(data, page, own_fonts)
    except (OverflowError, RecursionError, MemoryError):
        raise Unreadable("This page has more parts than can be opened. Bring it as a PNG or JPG picture.")


def _picture(data: bytes) -> Taken:
    """A picture as the page behind new words."""
    from PIL import Image
    made = assets.prepared(data)
    taken = Taken(made['w'], made['h'])
    taken.letters = False
    x, y, w, h = taken.room
    shape = (taken.width / taken.height) / (made['w'] / made['h'])
    if 1 / 1.12 <= shape <= 1.12:                            # a little pulled is not seen; cut off words are
        x, y, w, h = 0.0, 0.0, taken.width, taken.height
    else:
        with Image.open(io.BytesIO(made['data'])) as image:
            image = image.convert('RGBA')
            paper = Image.new('RGBA', image.size, '#ffffff')
            small = Image.alpha_composite(paper, image).convert('RGB').resize((48, 48), Image.BOX)
        edge = [small.getpixel((i, j)) for i in range(48) for j in range(48) if i in (0, 47) or j in (0, 47)]
        middle = [sorted(p[c] for p in edge)[len(edge) // 2] for c in range(3)]
        taken.bg = '#' + ''.join(f'{c:02x}' for c in middle)
        taken.note("The picture has another shape than an A4 page, so there is some room beside it.")
    taken.fits = True
    taken.add({'t': 'image', 'nm': 'Your picture', 'lock': 1, 'src': taken.picture(made['data']), 'ar': round(made['w'] / made['h'], 5),
               'x': x, 'y': y, 'w': w, 'h': h})
    taken.note(PICTURE)
    return taken


def _own_fonts(db, user) -> Dict[str, str]:
    return {f['key']: f['name'] for f in assets.fonts(db, studio.email_of(user))}


def _called(key: str, own_fonts: Dict[str, str]) -> str:
    return own_fonts.get(key) or fonts.NAMES.get(key) or 'Noto Sans'


def _font_ok(own_fonts):
    from certificate_pdf import FACES
    return lambda key: key in FACES or key in own_fonts


def _drawn(doc: dict, pictures: Dict[str, bytes], own=None, scale: float = 2.0, values: Optional[dict] = None):
    from certstudio.build import EXAMPLE_PEOPLE
    from certstudio.pdf import render
    from services_pdf_read import open_pdf, picture
    made = render(doc, values or document.samples(), pictures=pictures, own_fonts=own or {}, people=EXAMPLE_PEOPLE,
                  verify_url='https://saptha-events.pages.dev/verify')
    with open_pdf(made) as pages:
        return picture(pages[0], scale)


def _with_code(doc: dict, image, keep: bool = False) -> tuple:
    """(the design with a checking code, what happened): 'there', 'instead', 'placed' or 'crowded'."""
    if any(i['t'] == 'qr' and not i.get('hide') for i in doc['items']):
        return doc, 'there'
    codes = [] if keep else code.found(doc, image)
    numbered = 'number' in document.fields_of(doc)
    if codes:
        old = code.biggest(codes)
        items = [code.instead(old, doc) if i is old else i for i in doc['items']]
        return _whole(doc, items), 'instead'
    made = code.place(doc, image, not numbered)
    return _whole(doc, doc['items'] + made['items']), 'placed' if made['calm'] else 'crowded'


def _whole(doc: dict, items: List[dict]) -> dict:
    """New items get all that an item has; the design's own fonts were checked before."""
    return document.clean(dict(doc, items=items), lambda _key: True)


CODE_NOTES = {
    'instead': "The QR code in your design was replaced by the one that proves each certificate.",
    'placed': "A QR code that proves each certificate was put in an empty place. You can move it.",
    'crowded': "A QR code that proves each certificate was added on a white paper of its own, because the page has no empty place. Move it where it looks best.",
}


def look(db, user, data: bytes, filename: str = '', page: int = 1, keep_code: bool = False) -> dict:
    """What the window shows before anything is opened. Nothing is stored."""
    own_fonts = _own_fonts(db, user)
    kind = kind_of(data)
    if kind == 'own':
        opened = _opened(data)
        doc, pictures, own = opened['doc'], opened['pictures'], opened['fonts']
        about = {'page': 1, 'pages': 1, 'notes': [], 'fonts': [], 'name': opened['name']}
    else:
        kind, taken = _read(data, page, own_fonts)
        doc, pictures = taken.design(_font_ok(own_fonts)), taken.pictures
        own = assets.fonts_of(db, assets.font_keys(doc))
        about = {'page': taken.number, 'pages': taken.pages, 'notes': list(taken.notes), 'name': assets._name(filename),
                 'fonts': [{'asked': asked, 'used': _called(used, own_fonts)} for asked, used in sorted(taken.swapped.items())]}
    rows, image = [] if kind == 'own' else offers(doc), _drawn(doc, pictures, own)
    has_code = bool(code.found(doc, image)) if kind != 'own' else False
    doc, happened = _with_code(doc, image, keep_code)
    if happened in CODE_NOTES:
        about['notes'].insert(0, CODE_NOTES[happened])
    if happened != 'there':
        image = _drawn(doc, pictures, own)
    out = io.BytesIO()
    image.convert('RGB').resize((image.width * 3 // 4, image.height * 3 // 4)).save(out, 'WEBP', quality=82)
    counts = {'words': 0, 'pictures': 0, 'shapes': 0}
    for item in doc['items']:
        counts['words' if item['t'] == 'text' else 'pictures' if item['t'] == 'image' else 'shapes'] += 1
    return dict(about, kind=kind, shape=doc['page'], words=rows, code=has_code, counts=counts,
                picture='data:image/webp;base64,' + base64.b64encode(out.getvalue()).decode())


def take(db, user, data: bytes, filename: str = '', page: int = 1, words: Any = None, keep_code: bool = False) -> dict:
    """{'doc', 'name', 'fonts' (new ones for the browser)}: the design, ready for the editor."""
    kind, owner = kind_of(data), studio.email_of(user)
    if kind == 'own':
        opened = _opened(data)
        doc, pictures = opened['doc'], opened['pictures']
        kept = {key: assets.add_font(db, owner, font['data'], font['name']) for key, font in opened['fonts'].items()}
        doc = _with_fonts(doc, {key: record['id'] for key, record in kept.items()})
        name = opened['name']
    else:
        own_fonts = _own_fonts(db, user)
        kind, taken = _read(data, page, own_fonts)
        doc, pictures, name = _changing(taken.design(_font_ok(own_fonts)), words), taken.pictures, assets._name(filename)
    if not any(i['t'] == 'qr' and not i.get('hide') for i in doc['items']):
        doc, _how = _with_code(doc, _drawn(doc, pictures, assets.fonts_of(db, assets.font_keys(doc))), keep_code)
    marks = {}
    for mark in studio._pictures_in(doc):
        if mark in pictures:
            marks[mark] = assets.add_picture(db, owner, pictures[mark], name, part=kind != 'picture')['id']
    items = [dict(i, src=f"asset:{marks[i['src'][6:]]}") if i['t'] == 'image' and i['src'][6:] in marks else i for i in doc['items']]
    doc = studio.cleaned(db, dict(doc, items=items))
    return {'doc': doc, 'name': name, 'fonts': assets.fonts(db, owner, assets.font_keys(doc)) if assets.font_keys(doc) else []}


# ── The words that change for each person ───────────────────────────────────

def _changing(doc: dict, chosen: Any) -> dict:
    """The design with the organiser's choices: {item id: 'yes' (what was offered), a detail's key, or ''}.
    Without choices, what is sure is taken."""
    rows = {row['id']: row for row in offers(doc)}
    chosen = chosen if isinstance(chosen, dict) else {key: 'yes' for key, row in rows.items() if row['sure']}
    items = []
    for item in doc['items']:
        want, row = str(chosen.get(item['id']) or ''), rows.get(item['id'])
        text = row['to'] if row and want == 'yes' else '{{%s}}' % want if row and want in MERGE else ''
        items.append(_detail(item, text, doc) if text else item)
    return dict(doc, items=items)


def _detail(item: dict, text: str, doc: dict) -> dict:
    """A text that now changes: in capitals where it was, and with room for longer words."""
    was = re.sub(r'\*\*', '', item['text'])
    new = dict(item, text=text)
    if 'case' not in new and len(re.findall(r'[A-Za-z]', was)) > 2 and was == was.upper():
        new['case'] = 'upper'
    if re.fullmatch(r'{{\w+}}', text) and '\n' not in was.strip() and not item.get('curve') and not item.get('r'):
        new['one'] = 1
        _widened(new, doc)
    return new


def _widened(item: dict, doc: dict) -> None:
    """The box grows to both sides, or to the open side, up to the next text or picture beside it."""
    width, _height = document.size(doc)
    left, right = 0.08 * width, 0.92 * width
    top, bottom, middle = item['y'], item['y'] + item['h'], item['x'] + item['w'] / 2
    for other in doc['items']:
        if other['id'] == item['id'] or other.get('hide') or other['t'] not in ('text', 'image', 'art', 'qr', 'signs') \
                or other['w'] > 0.6 * width or min(bottom, other['y'] + other['h']) - max(top, other['y']) < 0.25 * min(item['h'], other['h']):
            continue
        if other['x'] >= middle:
            right = min(right, other['x'] - 10)
        elif other['x'] + other['w'] <= middle:
            left = max(left, other['x'] + other['w'] + 10)
    x0, x1 = item['x'], item['x'] + item['w']
    if item['al'] == 'c':
        half = min(middle - left, right - middle)
        x0, x1 = min(x0, middle - half), max(x1, middle + half)
    elif item['al'] == 'r':
        x0 = min(x0, left)
    else:
        x1 = max(x1, right)
    item['x'], item['w'] = x0, x1 - x0


# ── A design as a file of its own ───────────────────────────────────────────

def keep(db, name: str, doc: dict) -> bytes:
    """The design with all it is drawn with, as text any program can read, now and later."""
    pictures, faces = {}, {}
    for asset_id in studio._pictures_in(doc):
        record = assets.find(db, asset_id)
        if record:
            pictures[asset_id] = {'name': record.get('name') or '', 'mime': record.get('mime') or 'image/jpeg',
                                  'data': base64.b64encode(assets.stored(record['key'])).decode()}
    for key, entry in assets.fonts_of(db, assets.font_keys(doc)).items():
        faces[key] = {'name': entry['name'], 'data': base64.b64encode(assets.stored(entry['key'])).decode()}
    made = json.dumps({'format': FORMAT, 'version': FORMAT_VERSION, 'about': ABOUT, 'name': studio._title(name),
                       'saved': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), 'doc': library.freeze(doc),
                       'pictures': pictures, 'fonts': faces}, ensure_ascii=False, indent=1).encode()
    if len(made) > MAX_OWN:
        raise Unreadable("This design has too many large pictures for one file. Use smaller pictures.")
    return made


def _bytes(row: Any) -> bytes:
    try:
        return base64.b64decode(str((row or {}).get('data') or ''), validate=True)
    except (binascii.Error, ValueError, AttributeError):
        raise Unreadable("This design file is broken. Save the design as a file again.")


def _opened(data: bytes) -> dict:
    """A design file, read and checked like everything that comes from outside."""
    if len(data) > MAX_OWN:
        raise Unreadable("This design file is too large to be opened.")
    try:
        kept = json.loads(data.decode('utf-8-sig'))
    except (ValueError, RecursionError):
        raise Unreadable("This design file is broken. Save the design as a file again.")
    if not isinstance(kept, dict) or kept.get('format') != FORMAT:
        raise Unreadable(UNKNOWN)
    try:
        newer = int(kept.get('version') or 1) > FORMAT_VERSION
    except (TypeError, ValueError):
        newer = True
    if newer:
        raise Unreadable("This design file was saved by a newer version of the portal. Open it there.")
    pictures: Dict[str, bytes] = {}
    for mark, row in list((kept.get('pictures') if isinstance(kept.get('pictures'), dict) else {}).items())[:200]:
        pictures[str(mark)] = assets.prepared(_bytes(row), part=True)['data']
    faces: Dict[str, dict] = {}
    for key, row in list((kept.get('fonts') if isinstance(kept.get('fonts'), dict) else {}).items())[:30]:
        if assets.FONT_ID.match(str(key)):
            data_ = _bytes(row)
            _checked_font(data_)
            faces[key] = {'id': key, 'name': str(row.get('name') or 'Font')[:80], 'data': data_, 'sha256': hashlib.sha256(data_).hexdigest()}
    if not isinstance(kept.get('doc'), dict):
        raise Unreadable("This design file is broken. Save the design as a file again.")
    doc = document.clean(kept['doc'], _font_ok(faces))
    return {'doc': doc, 'name': studio._title(kept.get('name'), 'Design'), 'pictures': pictures, 'fonts': faces}


def _checked_font(data: bytes) -> None:
    import services_certificate_design as design
    try:
        design.check_font(data)
    except design.FontError as exc:
        raise Unreadable(str(exc))


def _with_fonts(doc: dict, ids: Dict[str, str]) -> dict:
    """The design with its fonts' new names."""
    def named(value):
        return ids.get(value, value) if isinstance(value, str) else value
    items: List[dict] = []
    for item in doc['items']:
        item = dict(item)
        for key in ('font', 'font2'):
            if key in item:
                item[key] = named(item[key])
        if isinstance(item.get('merge'), dict) and 'font' in item['merge']:
            item['merge'] = dict(item['merge'], font=named(item['merge']['font']))
        items.append(item)
    return dict(doc, items=items, theme=dict(doc['theme'], f={k: named(v) for k, v in doc['theme']['f'].items()}))
