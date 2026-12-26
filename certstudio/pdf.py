"""
certstudio/pdf.py — a design as a PDF page (UPG-800).

Everything is vector: text stays text (it can be searched and copied), shapes,
borders, artwork and the QR code are outlines, and pictures keep their own
sharpness. Where things go is decided in layout.py; this file only draws, and
static/js/certstudio/draw.js draws the same in the browser.

The page is drawn from its top left corner with y going down, as in a browser;
text and pictures are turned the right way up where they are drawn.
"""
import hashlib
import io
import math
import zlib
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, Dict, List, Optional

from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfdoc
from reportlab.pdfgen import canvas as rl_canvas

from . import fonts, layout, library
from .document import LOGOS, resolve_colour, size
from .svgpath import segments

SLANT = math.tan(math.radians(12))
OPERATORS = {'M': 'm', 'L': 'l', 'C': 'c', 'Z': 'h'}
FAR = 4000                       # how far a group may draw around its item
LETTER = (612, 792)              # US Letter, for a proof
QUIET = 17                       # 6 mm: most home and office printers leave this edge blank


class _Form(pdfdoc.PDFFormXObject):
    """A form that also carries gradients, opacity and, for a see-through
    group, the mark that it is blended as one picture."""
    group = False
    ExtGState: Any = None
    patterns: Optional[dict] = None
    shading: Optional[dict] = None

    def format(self, document):
        resources = pdfdoc.PDFResourceDictionary()
        resources.basicFonts()
        resources.allProcs()
        if self.XObjects:
            resources.XObject = self.XObjects
        if self.ExtGState:
            resources.ExtGState = self.ExtGState
        if self.shading:
            resources.setShading(self.shading)
        if self.patterns:
            resources.Pattern = self.patterns
        self.Resources = resources
        stream = pdfdoc.PDFStream()
        stream.content = self.stream
        if self.compression:
            stream.filters = [pdfdoc.PDFZCompress]
        self.Contents = stream
        if self.group:
            stream.dictionary['Group'] = pdfdoc.PDFDictionary(
                {'Type': pdfdoc.PDFName('Group'), 'S': pdfdoc.PDFName('Transparency')})
        for key, value in (('Type', pdfdoc.PDFName('XObject')), ('Subtype', pdfdoc.PDFName('Form')), ('FormType', 1),
                           ('BBox', pdfdoc.PDFArray(self.BBoxList())), ('Matrix', pdfdoc.PDFArray([1, 0, 0, 1, 0, 0])),
                           ('Resources', resources)):
            stream.dictionary[key] = value
        return stream.format(document)


class _Pattern(pdfdoc.PDFObject):
    """A gradient a line can be drawn with."""

    def __init__(self, shading: str):
        self.shading = shading

    def format(self, document):
        return pdfdoc.PDFDictionary({
            'Type': pdfdoc.PDFName('Pattern'), 'PatternType': 2,
            'Shading': pdfdoc.PDFObjectReference(self.shading)}).format(document)


def _squeezed(image: Image.Image) -> tuple:
    """(stream, filter, settings) of a picture's pixels, whichever way is smaller:
    as they are, or predicted from their neighbours as in a PNG file."""
    plain = zlib.compress(image.tobytes(), 9)
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    png, at, data = out.getvalue(), 8, []
    while at < len(png):
        size_, kind = int.from_bytes(png[at:at + 4], 'big'), png[at + 4:at + 8]
        if kind == b'IDAT':
            data.append(png[at + 8:at + 8 + size_])
        at += 12 + size_
    guessed = b''.join(data)
    if len(plain) <= len(guessed):
        return plain, 'FlateDecode', None
    return guessed, 'FlateDecode', {'Predictor': 15, 'Colors': len(image.getbands()), 'Columns': image.width}


@lru_cache(maxsize=32)
def _packed(source: bytes, matrix: tuple) -> dict:
    """A picture ready for the PDF, recoloured when a matrix is given. Kept, so
    that 1,200 certificates with one logo pack it once."""
    image: Any = Image.open(io.BytesIO(source))
    clear = image.mode in ('RGBA', 'LA', 'PA') or 'transparency' in image.info
    if image.format == 'JPEG' and image.mode in ('L', 'RGB') and not matrix:
        return {'size': image.size, 'pixels': (source, 'DCTDecode', None), 'space': image.mode, 'clear': None}
    alpha = image.convert('RGBA').getchannel('A') if clear else None
    if alpha is not None and alpha.getextrema()[0] == 255:
        alpha = None
    solid, photo = image.convert('RGB'), image.format in ('JPEG', 'WEBP')
    if matrix:
        solid = solid.convert('RGB', [v * 255 if i % 4 == 3 else v for i, v in enumerate(matrix)])
    if alpha is not None:                                # what nobody sees costs nothing
        solid.paste((0, 0, 0), mask=alpha.point(lambda a: 0 if a else 255))
    if photo and alpha is None:
        out = io.BytesIO()
        solid.save(out, 'JPEG', quality=93)
        pixels: tuple = (out.getvalue(), 'DCTDecode', None)
    else:
        pixels = _squeezed(solid)
    return {'size': image.size, 'pixels': pixels, 'space': 'RGB', 'clear': _squeezed(alpha) if alpha is not None else None}


class _Picture(pdfdoc.PDFObject):
    """A packed picture, or its transparency, as an object of the file."""

    def __init__(self, name: str, size_: tuple, pixels: tuple, space: str):
        self.name, (self.width, self.height), self.pixels, self.space = name, size_, pixels, space
        self.smask: Any = None

    def format(self, document):
        content, how, settings = self.pixels
        stream = pdfdoc.PDFStream(content=content)
        for key, value in (('Type', pdfdoc.PDFName('XObject')), ('Subtype', pdfdoc.PDFName('Image')),
                           ('Width', self.width), ('Height', self.height), ('BitsPerComponent', 8),
                           ('ColorSpace', pdfdoc.PDFName({'RGB': 'DeviceRGB', 'L': 'DeviceGray'}[self.space])),
                           ('Filter', pdfdoc.PDFName(how)), ('Length', len(content))):
            stream.dictionary[key] = value
        if settings:
            stream.dictionary['DecodeParms'] = pdfdoc.PDFDictionary(settings)
        if self.smask:
            stream.dictionary['SMask'] = self.smask
        return stream.format(document)


class Page:
    """Draws one design on a ReportLab canvas."""

    def __init__(self, c, doc: dict, *, own_fonts=None, pictures=None, logos=None):
        self.c, self.doc, self.theme = c, doc, doc['theme']
        self.own_fonts, self.pictures, self.logos = own_fonts or {}, pictures or {}, logos
        self.width, self.height = size(doc)
        self._placed: Dict[tuple, str] = {}
        self._works: Dict[tuple, str] = {}
        self._count = 0

    # ── Tools ───────────────────────────────────────────────────────────────

    @contextmanager
    def kept(self):
        self.c.saveState()
        try:
            yield
        finally:
            self.c.restoreState()

    @contextmanager
    def form(self, name: str, group: bool = False):
        """What is drawn inside becomes a form: `group` for a see-through one."""
        c = self.c
        c.beginForm(name, -FAR, -FAR, FAR, FAR)
        extra: Dict[str, Any] = {'patterns': {}}
        try:
            yield extra['patterns']
        finally:
            form = _Form(-FAR, -FAR, FAR, FAR)
            form.group, form.compression = group, c._pageCompression
            form.setStreamList([c._preamble] + c._code)
            form.patterns = extra['patterns'] or None
            form.shading = dict(c._shadingUsed) or None
            c._setExtGState(form)
            c._setXObjects(form)
            c._doc.addForm(name, form)
            c._restartAccumulators()
            c.pop_state_stack()

    def _name(self, kind: str) -> str:
        self._count += 1
        return f'{kind}{self._count}'

    @contextmanager
    def faded(self, alpha: float):
        """Drawn as one picture, then made see-through."""
        if alpha >= 1:
            yield
            return
        name = self._name('fade')
        with self.form(name, group=True):
            yield
        with self.kept():
            self.c.setFillAlpha(alpha)
            self.c.setStrokeAlpha(alpha)
            self.c.doForm(name)

    def colour(self, value):
        return HexColor(resolve_colour(value, self.theme))

    def trace(self, outline):
        p = self.c.beginPath()
        for command, v in outline:
            if command == 'M':
                p.moveTo(*v)
            elif command == 'L':
                p.lineTo(*v)
            elif command == 'C':
                p.curveTo(*v)
            else:
                p.close()
        return p

    def shade(self, paint: dict, box):
        """The gradient over everything inside the current clip."""
        x, y, w, h = box
        colours = [self.colour(s[1]) for s in paint['s']]
        at = [s[0] for s in paint['s']]
        if at[0] > 0:
            colours.insert(0, colours[0])
            at.insert(0, 0)
        if at[-1] < 1:
            colours.append(colours[-1])
            at.append(1)
        for i in range(1, len(at)):                # two stops at one place make a hard edge
            if at[i] <= at[i - 1]:
                at[i] = min(1, at[i - 1] + 0.0001)
        if at[-1] < 1 or at[-2] >= 1:
            at[-1], at[-2] = 1, min(at[-2], 0.9999)
        if paint['g'] == 'radial':
            self.c.radialGradient(x + w / 2, y + h / 2, math.hypot(w, h) / 2 or 1, colours, at)
        else:
            x0, y0, x1, y1 = layout.gradient_line(w, h, paint['a'])
            self.c.linearGradient(x + x0, y + y0, x + x1, y + y1, colours, at)

    def fill(self, outline, paint, box, evenodd: bool = False):
        if not paint:
            return
        c, mode = self.c, 0 if evenodd else 1
        if isinstance(paint, dict):
            with self.kept():
                c.clipPath(self.trace(outline), stroke=0, fill=0, fillMode=mode)
                self.shade(paint, box)
        else:
            c.setFillColor(self.colour(paint))
            c.drawPath(self.trace(outline), stroke=0, fill=1, fillMode=mode)

    def stroke(self, outline, paint, width: float, box, dash: str = 'solid', cap: str = 'b', join: str = 'm'):
        if not paint or width <= 0:
            return
        c = self.c

        def pen():
            c.setLineWidth(width)
            c.setLineCap({'b': 0, 'r': 1, 's': 2}['r' if dash == 'dot' else cap])
            c.setLineJoin({'m': 0, 'r': 1}[join])
            c.setMiterLimit(4)
            lengths = layout.dashes(dash, width)
            c.setDash(lengths or [], 0)
        if isinstance(paint, dict):
            name = self._name('line')
            with self.form(name) as patterns:
                # registered as a gradient, without painting it, then used as the line's colour
                drawn = len(c._code)
                self.shade(paint, box)
                del c._code[drawn:]
                patterns['Line'] = _Pattern(list(c._shadingUsed)[-1])
                pen()
                c._code.append('/Pattern CS /Line SCN')
                self._outline(outline)
                c._code.append('S')
            c.doForm(name)
            return
        with self.kept():
            pen()
            c.setStrokeColor(self.colour(paint))
            c.drawPath(self.trace(outline), stroke=1, fill=0)

    def _outline(self, outline):
        for command, v in outline:
            numbers = ' '.join(f'{n:.3f}' for n in v)
            self.c._code.append((numbers + ' ' + OPERATORS[command]).strip())

    # ── The page ────────────────────────────────────────────────────────────

    def draw(self, values: Dict[str, Any], people: List[dict], verify_url: str):
        c = self.c
        c.translate(0, self.height)
        c.scale(1, -1)
        whole = (0, 0, self.width, self.height)
        self.fill(layout.box_path(*whole), self.doc['bg'], whole)
        for item in self.doc['items']:
            if not item.get('hide'):
                with self.kept():
                    self.place(item)
                    with self.faded(item.get('o', 1)):
                        getattr(self, '_' + item['t'])(item, values, people, verify_url)

    def place(self, item):
        c, w, h = self.c, item['w'], item['h']
        c.translate(item['x'], item['y'])
        if item.get('r') or item.get('fx') or item.get('fy'):
            c.translate(w / 2, h / 2)
            if item.get('r'):
                c.rotate(item['r'])          # y goes down, so this turns clockwise
            c.scale(-1 if item.get('fx') else 1, -1 if item.get('fy') else 1)
            c.translate(-w / 2, -h / 2)

    # ── Kinds of item ───────────────────────────────────────────────────────

    def outline_of(self, key: str, w: float, h: float, rad: float = 0):
        """(outline, even-odd) of a named shape filling a box."""
        if key == 'ellipse':
            return layout.oval(0, 0, w, h), False
        named = None if key in ('rect', 'round') else library.shape(key, self.doc)
        if named:
            return layout.scaled(segments(named['d']), w / 100, h / 100), bool(named.get('e'))
        return layout.box_path(0, 0, w, h, 'round', rad), False

    def _shape(self, item, *_):
        w, h = item['w'], item['h']
        outline, evenodd = self.outline_of(item['shape'], w, h, item.get('rad', 0))
        self.fill(outline, item['fill'], (0, 0, w, h), evenodd)
        self.stroke(outline, item['stroke'], item['sw'], (0, 0, w, h), item.get('dash', 'solid'))

    def _path(self, item, *_):
        w, h = item['w'], item['h']
        outline = layout.scaled(segments(item['d']), w / item['vb'][0], h / item['vb'][1])
        self.fill(outline, item['fill'], (0, 0, w, h), bool(item.get('e')))
        self.stroke(outline, item['stroke'], item['sw'], (0, 0, w, h), item.get('dash', 'solid'), 'r', 'r')

    def _line(self, item, *_):
        w, h = item['w'], item['h']
        start, stop, ends = layout.line_ends(item)
        box = (0, 0, w, h)
        if stop > start:
            self.stroke([('M', (start, h / 2)), ('L', (stop, h / 2))], item['stroke'], item['sw'], box,
                        item.get('dash', 'solid'), item['cap'])
        for end in ends:
            self.fill(end, item['stroke'], box)

    def _frame(self, item, *_):
        w, h = item['w'], item['h']
        for line in item['lines']:
            off = line['in'] + line['sw'] / 2
            if w - 2 * off > 0 and h - 2 * off > 0:
                self.stroke(layout.box_path(off, off, w - 2 * off, h - 2 * off, line['k'], line['r']), line['c'],
                            line['sw'], (0, 0, w, h), line.get('dash', 'solid'))
        motif = item.get('motif')
        if motif:
            corner = library.piece(motif['corner'], self.doc) if motif.get('corner') else None
            edge = library.piece(motif['edge'], self.doc) if motif.get('edge') else None
            for spot in layout.motif_places(item, corner and corner['vb'], edge and edge['vb']):
                self.work(motif[spot['art']], motif['c'], spot['at'])

    def work(self, key: str, colours: list, matrix):
        """An artwork through a matrix from its own drawing to the item."""
        art = library.piece(key, self.doc)
        if not art:
            return
        slots = tuple(resolve_colour((colours[i] if i < len(colours) else None) or c, self.theme)
                      for i, c in enumerate(art['c']))
        name = self._works.get((key, slots))
        if not name:
            name = self._works[(key, slots)] = self._name('art')
            with self.form(name):
                for part in art['p']:
                    self._part(part, slots)
        with self.kept():
            self.c.transform(*matrix)
            self.c.doForm(name)

    def _part(self, part, slots):
        d, fill, stroke, width = part[:4]
        more = part[4] if len(part) > 4 else {}

        def ink(value):
            return slots[value] if isinstance(value, int) and value < len(slots) else (
                value if isinstance(value, str) else None)
        outline = segments(d)
        with self.kept(), self.faded(more.get('o', 1)):
            self.fill(outline, ink(fill), None, bool(more.get('e')))
            self.stroke(outline, ink(stroke), width or 0, None, 'solid', more.get('cap', 'b'), 'r')

    def _art(self, item, *_):
        art = library.piece(item['art'], self.doc)
        if art:
            self.work(item['art'], item['c'], (item['w'] / art['vb'][0], 0, 0, item['h'] / art['vb'][1], 0, 0))

    def _pattern(self, item, *_):
        art = library.piece(item['art'], self.doc)
        if not art:
            return
        w, h = item['w'], item['h']
        tw, th, cols, rows = layout.tiles(item, art['vb'])
        with self.kept():
            self.c.clipPath(self.trace(layout.box_path(0, 0, w, h, 'round', item.get('rad', 0))), stroke=0, fill=0)
            for row in range(rows):
                for col in range(cols):
                    self.work(item['art'], item['c'], (tw / art['vb'][0], 0, 0, th / art['vb'][1], col * tw, row * th))

    # ── Pictures ────────────────────────────────────────────────────────────

    def picture(self, source: bytes, matrix=None) -> str:
        """The name of this picture in the file; it is put there once."""
        key = (id(source), tuple(matrix or ()))
        if key not in self._placed:
            name = 'pic' + hashlib.sha256(source + repr(key[1]).encode()).hexdigest()[:20]
            doc, made = self.c._doc, _packed(bytes(source), key[1])
            if not doc.hasForm(name):
                picture = _Picture(name, made['size'], made['pixels'], made['space'])
                if made['clear']:
                    clear = _Picture(name + 'a', made['size'], made['clear'], 'L')
                    picture.smask = doc.Reference(clear, doc.getXObjectName(clear.name))
                doc.Reference(picture, doc.getXObjectName(name))
            self._placed[key] = name
        return self._placed[key]

    def put(self, name: str, x, y, w, h):
        with self.kept():
            self.c.transform(w, 0, 0, -h, x, y + h)
            self.c.doForm(name)

    def _image(self, item, *_):
        w, h, box = item['w'], item['h'], (0, 0, item['w'], item['h'])
        if item['src'] in LOGOS:
            found = (self.logos() if callable(self.logos) else self.logos or {}).get(item['src'])
            source, ratio = found if found else (None, 1)
        else:
            source, ratio = self.pictures.get(item['src'][6:]), None
        if not source:
            return
        flt = item.get('flt')
        name = self.picture(source, layout.filter_matrix(flt, lambda c: resolve_colour(c, self.theme)) if flt else None)
        outline, evenodd = self.outline_of(item.get('mask', 'rect'), w, h, item.get('rad', 0))
        with self.kept():
            if ratio:                                    # a logo keeps its proportions inside its box
                x, y, iw, ih = contained(w, h, ratio)
            else:
                cx, cy, cw, ch = item.get('crop', (0, 0, 1, 1))
                iw, ih = w / cw, h / ch
                x, y = -cx * iw, -cy * ih
                self.c.clipPath(self.trace(outline), stroke=0, fill=0, fillMode=0 if evenodd else 1)
            self.put(name, x, y, iw, ih)
        if item.get('sw'):
            self.stroke(outline, item['stroke'], item['sw'], box, item.get('dash', 'solid'))

    def _qr(self, item, _values, _people, verify_url):
        rows = layout.qr_rows(verify_url)
        side = min(item['w'], item['h'])
        left, top = (item['w'] - side) / 2, (item['h'] - side) / 2
        if item['bg']:
            self.fill(layout.box_path(left, top, side, side, 'round', item['rad']), item['bg'], None)
        unit = side / (len(rows) + 2 * item['pad'])
        plain: list = []
        for outline, evenodd in layout.qr_paths(rows, item['style']):
            moved = layout.scaled(outline, unit, unit, left + item['pad'] * unit, top + item['pad'] * unit)
            if evenodd:
                self.fill(moved, item['fg'], None, True)
            else:
                plain.extend(moved)
        self.fill(plain, item['fg'], None)

    def _signs(self, item, values, people, _url):
        for part in layout.signs(item, people):
            with self.kept():
                self.c.translate(part['x'], part['y'])
                if part['t'] == 'picture':
                    self.put(self.picture(part['image']), 0, 0, part['w'], part['h'])
                elif part['t'] == 'line':
                    self._line(part)
                else:
                    self._text(part, {})

    # ── Text ────────────────────────────────────────────────────────────────

    def _text(self, item, values, *_):
        block = layout.text(item, values, self.theme, self.own_fonts)
        if not block.lines and not block.glyphs:
            return
        box = (block.left, block.top, block.width, block.height)
        panel = item.get('box')
        if panel:
            x, y = block.left - panel['px'], block.top - panel['py']
            w, h = block.width + 2 * panel['px'], block.height + 2 * panel['py']
            self.fill(layout.box_path(x, y, w, h, 'round', panel['r']), panel['c'], (x, y, w, h))
        shadow, edge = item.get('shadow'), item.get('outline')
        if shadow:
            for n in range(shadow.get('n', 1), 0, -1):
                with self.kept():
                    self.c.translate(shadow['x'] * n, shadow['y'] * n)
                    with self.faded(shadow['o'] / n):
                        self._letters(item, block, shadow['c'], box, plain=True)
        if edge and not edge.get('hollow'):
            self._letters(item, block, edge['c'], box, line=edge['w'] * 2, plain=True)
        if edge and edge.get('hollow'):
            self._letters(item, block, edge['c'], box, line=edge['w'], plain=True)
        else:
            self._letters(item, block, item['fill'], box)

    def _letters(self, item, block, paint, box, line: float = 0, plain: bool = False):
        """The letters in one paint; `line` draws their outline instead; `plain`
        leaves out the details' own colour."""
        size_, spacing = block.size, item['ls'] / 1000 * block.size
        for row in block.lines:
            for part in row['parts']:
                own = None if plain else block.styles[part.level].colour
                self._piece(item, part, row['x'] + part.x * size_, row['y'], 0, size_, spacing, own or paint, box, line)
            if item.get('u') and not line:
                self.fill(layout.box_path(row['x'], row['y'] + 0.1 * size_, row['w'], 0.055 * size_), paint, box)
        for glyph in block.glyphs:
            own = None if plain else block.styles[glyph['part'].level].colour
            self._piece(item, glyph['part'], glyph['x'], glyph['y'], glyph['r'], size_, 0, own or paint, box, line,
                        back=glyph['w'] / 2)

    def _piece(self, item, part, x, y, turn, size_, spacing, paint, box, line, back=0.0):
        c = self.c
        gradient = isinstance(paint, dict)
        with self.kept():
            if not gradient:
                (c.setStrokeColor if line else c.setFillColor)(self.colour(paint))
            if line:
                c.setLineWidth(line)
                c.setLineJoin(1)
            c.saveState()
            c.translate(x, y)
            if turn:
                c.rotate(turn)
            c.scale(1, -1)
            if item.get('i'):
                c.transform(1, 0, SLANT, 1, 0, 0)
            text = c.beginText(-back, 0)
            text.setFont(part.name, size_)
            text.setCharSpace(spacing if part.spaced else 0)
            text.setTextRenderMode(7 if gradient else 1 if line else 0)
            text.textOut(part.drawn)
            c.drawText(text)
            if gradient:
                # back to the item's own directions, inside the letters
                if item.get('i'):
                    c.transform(1, 0, -SLANT, 1, 0, 0)
                c.scale(1, -1)
                if turn:
                    c.rotate(-turn)
                c.translate(-x, -y)
                self.shade(paint, box)
            c.restoreState()


def contained(w: float, h: float, ratio: float):
    """(x, y, width, height) of a picture of this ratio in the middle of a box."""
    iw, ih = (w, w / ratio) if w / h <= ratio else (h * ratio, h)
    return (w - iw) / 2, (h - ih) / 2, iw, ih


def render(doc: dict, values: Dict[str, Any], *, people: Optional[List[dict]] = None, verify_url: str = '',
           own_fonts: Optional[dict] = None, pictures: Optional[Dict[str, bytes]] = None, logos=None,
           title: str = '', author: str = '', subject: str = '', letter: bool = False, margin: bool = False) -> bytes:
    """The certificate's PDF. `doc` has been through document.clean; `people`
    are the signatories ({'name', 'title', 'image': PNG or None, 'ar'}),
    `pictures` the design's uploads by id, `logos` logos.pictures or its result.
    On A4 it fills the page, unless a printer's blank edge is asked for (`margin`);
    on US Letter, another shape, the whole page is made to fit in the middle."""
    fonts.font(fonts.DEFAULT)                 # registers the fonts
    out = io.BytesIO()
    w, h = size(doc)
    sheet = tuple(sorted(LETTER, reverse=w > h)) if letter else (w, h)
    c = rl_canvas.Canvas(out, pagesize=sheet, pageCompression=1)
    c.setTitle(title or 'Certificate')
    if author:
        c.setAuthor(author)
    if subject:
        c.setSubject(subject)
    if logos is None:
        from .logos import pictures as logos
    if letter or margin:
        edge = QUIET if margin else 0
        scale = min((sheet[0] - 2 * edge) / w, (sheet[1] - 2 * edge) / h)
        c.translate((sheet[0] - w * scale) / 2, (sheet[1] - h * scale) / 2)
        c.scale(scale, scale)
        whole = c.beginPath()
        whole.rect(0, 0, w, h)
        c.clipPath(whole, stroke=0, fill=0)
    Page(c, doc, own_fonts=own_fonts, pictures=pictures, logos=logos).draw(values, people or [], verify_url)
    c.showPage()
    c.save()
    return out.getvalue()
