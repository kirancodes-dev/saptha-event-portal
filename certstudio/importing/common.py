"""
certstudio/importing/common.py — what the readers of foreign designs share: the
page they fill, matrices, colours, and drawing what can't be taken apart.
"""
import hashlib
import io
import math
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops

from .. import document
from ..document import MAX_DOC_PATHS, MAX_ITEMS, MAX_PATH, PAGES, DesignError
from ..svgpath import number, segments

Matrix = Tuple[float, float, float, float, float, float]      # x' = a·x + c·y + e, y' = b·x + d·y + f
SAME: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
MOST_PICTURES = 80
MOST_PIXELS = 50_000_000
DRAWN_AT = 3.0                                               # pixels a point: 216 to the inch
FINE = 1000                                                  # the longer side of a path's own measure
ENOUGH_ITEMS, ENOUGH_PATHS = MAX_ITEMS - 40, int(MAX_DOC_PATHS * 0.9)


class Unreadable(DesignError):
    """The file can't be taken; the text says why and what to do."""


# ── Matrices ────────────────────────────────────────────────────────────────

def times(outer: Matrix, inner: Matrix) -> Matrix:
    """First `inner`, then `outer`."""
    a, b, c, d, e, f = outer
    p, q, r, s, t, u = inner
    return (a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f)


def at(m: Matrix, x: float, y: float) -> Tuple[float, float]:
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def moved(x: float, y: float) -> Matrix:
    return (1.0, 0.0, 0.0, 1.0, x, y)


def turned(degrees: float, x: float = 0.0, y: float = 0.0) -> Matrix:
    cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return times(moved(x, y), times((cos, sin, -sin, cos, 0.0, 0.0), moved(-x, -y)))


def growth(m: Matrix) -> float:
    """How much larger a line gets."""
    return math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))


def through(m: Matrix, outline: Sequence) -> list:
    """An outline [(command, numbers), …] through a matrix."""
    out = []
    for command, v in outline:
        points: List[float] = []
        for i in range(0, len(v), 2):
            points.extend(at(m, v[i], v[i + 1]))
        out.append((command, tuple(points)))
    return out


def extent(outline: Sequence) -> Optional[Tuple[float, float, float, float]]:
    """(left, top, right, bottom) round all the points (handles too, so never too small)."""
    xs = [n for _c, v in outline for n in v[0::2]]
    ys = [n for _c, v in outline for n in v[1::2]]
    if not xs or not all(math.isfinite(n) for n in xs + ys):
        return None
    return min(xs), min(ys), max(xs), max(ys)


def upright(m: Matrix) -> bool:
    """Does the matrix keep an upright box upright?"""
    big = max(abs(n) for n in m[:4]) or 1
    return (abs(m[1]) < 1e-4 * big and abs(m[2]) < 1e-4 * big) or (abs(m[0]) < 1e-4 * big and abs(m[3]) < 1e-4 * big)


def placed(m: Matrix, w: float, h: float, x: float = 0.0, y: float = 0.0) -> Optional[dict]:
    """A box (x, y, w, h) through a matrix as an item's x, y, w, h, r and fy; None when the box gets slanted."""
    wide, high = math.hypot(m[0], m[1]), math.hypot(m[2], m[3])
    if wide * w <= 0 or high * h <= 0 or abs(m[0] * m[2] + m[1] * m[3]) > 0.01 * wide * high:
        return None
    cx, cy = at(m, x + w / 2, y + h / 2)
    out = {'x': cx - wide * w / 2, 'y': cy - high * h / 2, 'w': wide * w, 'h': high * h}
    turn = math.degrees(math.atan2(m[1], m[0]))
    if m[0] * m[3] - m[1] * m[2] < 0:
        if abs(abs(turn) - 180) < 1e-6:                      # mirrored left to right, not turned and mirrored
            turn, out['fx'] = 0.0, 1
        else:
            out['fy'] = 1
    if abs(turn) > 0.02:
        out['r'] = turn
    return out


# ── Colours ─────────────────────────────────────────────────────────────────

def hexed(red: float, green: float, blue: float) -> str:
    """'#rrggbb' of three numbers from 0 to 255."""
    return '#' + ''.join(f'{int(min(255, max(0, round(c)))):02x}' for c in (red, green, blue))


def rgb(colour: str) -> Tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def mixed(one: str, two: str, part: float) -> str:
    return hexed(*(a + (b - a) * part for a, b in zip(rgb(one), rgb(two))))


def met(paint):
    """A gradient whose fading ends (`v`: how solid each stop is, as a grey) are mixed with white instead."""
    if not isinstance(paint, dict) or 'v' not in paint:
        return paint
    return {'g': paint['g'], 'a': paint['a'], 's': [[w, mixed('#ffffff', c, rgb(v)[0] / 255)] for (w, c), (_w, v) in zip(paint['s'], paint['v'])]}


# ── The page being filled ───────────────────────────────────────────────────

class Taken:
    """What was taken out of a file. `base` puts the file's own measure on our
    A4 page, as large as it goes and in the middle; readers start from it."""

    def __init__(self, width: float, height: float, own_fonts: Optional[Dict[str, str]] = None):
        if not (width > 0 and height > 0 and math.isfinite(width) and math.isfinite(height)) or max(width, height) / min(width, height) > 60:
            raise Unreadable("The page in this file has no size that can be used.")
        self.page = 'landscape' if width >= height else 'portrait'
        self.width, self.height = PAGES[self.page]
        self.scale = min(self.width / width, self.height / height)
        self.base: Matrix = (self.scale, 0.0, 0.0, self.scale, (self.width - width * self.scale) / 2,
                             (self.height - height * self.scale) / 2)
        self.fits = abs(self.width * height - self.height * width) < 0.03 * self.width * height
        self.room = (self.base[4], self.base[5], width * self.scale, height * self.scale)
        self.bg = '#ffffff'
        self.items: List[dict] = []
        self.pictures: Dict[str, bytes] = {}
        self.notes: List[str] = []
        self.swapped: Dict[str, str] = {}                    # a font the file asks for → the one used
        self.own_fonts = own_fonts or {}
        self.number, self.pages = 1, 1
        self.letters = True                                  # may words have come as drawings, letter by letter?
        self.faded = 0
        self._marks: Dict[str, str] = {}

    def note(self, text: str):
        if text not in self.notes:
            self.notes.append(text)

    def font(self, family: str, bold: bool = False) -> Tuple[str, bool, bool]:
        """(our font, bold, the same one?) for a font of the file."""
        from .faces import find
        key, heavy, same, label = find(family, self.own_fonts)
        if not same and family:
            self.swapped.setdefault(label, key)
        return key, bold or heavy, same

    # ── Pictures ────────────────────────────────────────────────────────────

    def picture(self, data: bytes) -> str:
        """The name of a picture; the same picture twice is kept once."""
        mark = hashlib.sha256(data).hexdigest()
        if mark not in self._marks:
            if len(self.pictures) >= MOST_PICTURES:
                raise Unreadable(f"This design has more than {MOST_PICTURES} pictures. Bring it as a PNG or JPG picture.")
            self._marks[mark] = f'asset:{mark[:32]}'
            self.pictures[mark[:32]] = data
        return self._marks[mark]

    def image(self, image: Image.Image, **place) -> dict:
        """An item for a drawn picture."""
        clear = image.mode == 'RGBA' and image.getchannel('A').getextrema()[0] < 255
        out = io.BytesIO()
        if clear:
            image.save(out, 'PNG')
        else:
            image.convert('RGB').save(out, 'JPEG', quality=92)
        return dict({'t': 'image', 'src': self.picture(out.getvalue()), 'ar': round(image.width / image.height, 5)}, **place)

    # ── Drawings ────────────────────────────────────────────────────────────

    def drawn(self, outline: Sequence, fill, stroke=None, sw: float = 0.0, *, evenodd: bool = False, dash: str = 'solid',
              cap: str = 'b', **more) -> Optional[dict]:
        """The item for an outline that is already on our page."""
        box = extent(outline)
        if box is None or not (fill or (stroke and sw > 0)):
            return None
        if isinstance(fill, dict) and fill.get('v'):
            return self._fading(outline, fill, stroke, sw, evenodd=evenodd, dash=dash, cap=cap, **more)
        x, y, w, h = box[0], box[1], box[2] - box[0], box[3] - box[1]
        steps = [(c, v) for c, v in outline if c != 'Z']
        if not fill and len(steps) == 2 and steps[1][0] == 'L':
            (x0, y0), (x1, y1) = steps[0][1], steps[1][1]
            long = math.hypot(x1 - x0, y1 - y0)
            if long < 0.5:
                return None
            high = max(sw, 4.0)
            item = {'t': 'line', 'x': (x0 + x1 - long) / 2, 'y': (y0 + y1 - high) / 2, 'w': long, 'h': high,
                    'r': math.degrees(math.atan2(y1 - y0, x1 - x0)), 'stroke': stroke, 'sw': sw, 'cap': cap, 'a': 'none', 'b': 'none'}
        elif is_box(outline, box):
            item = {'t': 'shape', 'shape': 'rect', 'x': x, 'y': y, 'w': w, 'h': h, 'fill': fill, 'stroke': stroke, 'sw': sw}
        else:
            w, h = max(w, 1.0), max(h, 1.0)
            k = FINE / max(w, h)
            d = ' '.join(c + ''.join(' ' + number((n - (y if i % 2 else x)) * k, 1) for i, n in enumerate(v)) for c, v in outline)
            item = {'t': 'path', 'x': x, 'y': y, 'w': w, 'h': h, 'd': d, 'vb': [w * k, h * k], 'fill': fill, 'stroke': stroke, 'sw': sw}
            if evenodd:
                item['e'] = 1
        if dash != 'solid':
            item['dash'] = dash
        item.update({k: v for k, v in more.items() if v not in (None, '')})
        return item

    def _fading(self, outline, fill, stroke, sw, **more) -> Optional[dict]:
        """A colour that ends in nothing: our gradients can't, so it is drawn once. When there are too many, they meet white."""
        self.faded += 1
        box = extent(outline)
        if self.faded > 40 or box[2] - box[0] < 6 or box[3] - box[1] < 6:
            return self.drawn(outline, met(fill), stroke, sw, **more)
        place = {k: v for k, v in more.items() if k in ('evenodd', 'dash', 'cap')}
        whole = self.drawn(outline, {k: v for k, v in fill.items() if k != 'v'}, stroke, sw, **place)
        light = self.drawn(outline, {'g': fill['g'], 'a': fill['a'], 's': fill['v']}, '#ffffff' if stroke else None, sw, **place)
        made = self.bake([whole], (), [light])
        if made:
            made.update({k: v for k, v in more.items() if k in ('o', 'nm') and v not in (None, '')})
        return made

    def add(self, *items):
        self.items.extend(i for i in items if i)
        if len(self.items) > 6000:
            raise Unreadable("This drawing has more parts than can be opened. Bring it as a PNG or JPG picture.")

    # ── What can't be said in our format is drawn once ──────────────────────

    def bake(self, items: List[dict], clips: Sequence = (), mask: Sequence = (), name: str = '', soft: bool = True) -> Optional[dict]:
        """These items as one picture: inside every outline of `clips` ([(outline, even-odd), …]),
        and as strong as `mask` (items) is light."""
        boxes = [around(i) for i in items]
        if not boxes:
            return None
        box = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
        for outline, _evenodd in clips:
            edge = extent(outline)
            if edge is None:
                return None
            box = [max(box[0], edge[0]), max(box[1], edge[1]), min(box[2], edge[2]), min(box[3], edge[3])]
        box = [max(box[0], 0), max(box[1], 0), min(box[2], self.width), min(box[3], self.height)]
        if box[2] - box[0] < 0.4 or box[3] - box[1] < 0.4:
            return None
        image = self.sheet(items, box)
        alpha = image.getchannel('A')
        for outline, evenodd in clips:
            cut = self.drawn(outline, '#000000', evenodd=evenodd)
            if cut:
                alpha = ImageChops.multiply(alpha, self.sheet([cut], box).getchannel('A'))
        if mask:
            over = self.sheet(list(mask), box)
            light = over.convert('L') if soft else over.getchannel('A')
            alpha = ImageChops.multiply(alpha, ImageChops.multiply(light, over.getchannel('A')) if soft else light)
        image.putalpha(alpha)
        if not alpha.getbbox():
            return None
        return self.image(image, x=box[0], y=box[1], w=box[2] - box[0], h=box[3] - box[1], **({'nm': name} if name else {}))

    def sheet(self, items: List[dict], box=None, scale: float = DRAWN_AT) -> Image.Image:
        """The items alone, with nothing behind them; `box` is the part of the page that is wanted."""
        from services_pdf_read import open_pdf, picture
        from ..pdf import render
        made = render(dict(checked({'page': self.page, 'items': items}), bg=None), {}, pictures=self.pictures)
        with open_pdf(made) as doc:
            image = picture(doc[0], scale, clear=True)
        if box is None:
            return image
        k = scale
        return image.crop((int(box[0] * k), int(box[1] * k), max(int(box[0] * k) + 1, math.ceil(box[2] * k)),
                           max(int(box[1] * k) + 1, math.ceil(box[3] * k))))

    # ── The end ─────────────────────────────────────────────────────────────

    def design(self, font_ok=None) -> dict:
        """The design, with only what a design may hold."""
        if not self.fits:
            self._other_shape()
        self._to_the_edges()
        if self.letters:
            self.items = together(self.items)
        self._lighter()
        raw = {'page': self.page, 'bg': self.bg, 'items': [dict(i, id=f'in{n + 1}') for n, i in enumerate(self.items)]}
        if not raw['items'] and self.bg == '#ffffff':
            raise Unreadable("Nothing was found on this page. Choose another page, or bring it as a PNG or JPG picture.")
        return document.clean(raw, font_ok)

    def _other_shape(self):
        from .spread import MOST, spread
        x, y, w, h = self.room
        if max(self.width / w, self.height / h) > MOST:
            self.note("This page has another shape than A4, so there is some room left beside it. Certificates are printed on A4.")
            return
        spread(self.items, self.room, self.width, self.height)
        self.room, self.fits = (0.0, 0.0, self.width, self.height), True
        self.note("This page has another shape than A4. It was spread over the whole A4 page; words and pictures keep their form.")

    def _to_the_edges(self):
        """A sheet of colour, or a picture, over the whole page becomes the page's own."""
        x, y, w, h = self.room
        for n, item in enumerate(self.items[:6]):
            whole = not item.get('r') and item['x'] <= x + 2 and item['y'] <= y + 2 and item['x'] + item['w'] >= x + w - 2 \
                and item['y'] + item['h'] >= y + h - 2
            if not whole:
                break
            if item['t'] == 'shape' and item['shape'] == 'rect' and not item.get('sw') and item.get('fill') and item.get('o', 1) == 1:
                self.bg = item['fill']
                self.items[n] = {}
                continue
            if item['t'] == 'image' and not item.get('mask'):
                item.setdefault('nm', 'Background')
                item['lock'] = 1
                if not self.fits:
                    self._cover(item)
        self.items = [i for i in self.items if i]

    def _cover(self, item: dict):
        """A picture over the file's whole page goes over all of ours, with as little cut off as can be."""
        crop = item.get('crop') or [0.0, 0.0, 1.0, 1.0]
        shape, page = item['w'] / item['h'], self.width / self.height
        wide, high = min(1.0, page / shape), min(1.0, shape / page)
        item['crop'] = [crop[0] + crop[2] * (1 - wide) / 2, crop[1] + crop[3] * (1 - high) / 2, crop[2] * wide, crop[3] * high]
        item.update(x=0, y=0, w=self.width, h=self.height)

    def _lighter(self):
        """Within what a design may hold: the largest drawings become pictures, one run after the other."""
        for n, item in enumerate(self.items):
            if len(item.get('d') or '') > MAX_PATH - 200:
                self.items[n] = self.bake([item], name='Drawing') or {}
        self.items = [i for i in self.items if i]
        while True:
            paths = sum(len(i.get('d') or '') for i in self.items)
            if len(self.items) <= ENOUGH_ITEMS and paths <= ENOUGH_PATHS:
                return
            runs, start = [], 0
            for n in range(len(self.items) + 1):
                if n == len(self.items) or self.items[n]['t'] in ('text', 'image'):
                    if n - start > 1 or (n - start == 1 and self.items[start].get('d')):
                        run = self.items[start:n]
                        runs.append((sum(len(i.get('d') or '') for i in run) / ENOUGH_PATHS + len(run) / ENOUGH_ITEMS, start, n))
                    start = n + 1
            if not runs:
                raise Unreadable("This drawing has more parts than can be opened. Bring it as a PNG or JPG picture.")
            _cost, start, stop = max(runs)
            made = self.bake(self.items[start:stop], name='Drawing')
            self.items[start:stop] = [made] if made else []
            self.note("A very detailed drawing came in as one picture.")


def is_box(outline: Sequence, box) -> bool:
    """Is the outline an upright box?"""
    points = [v for c, v in outline if c != 'Z']
    if any(c == 'C' for c, _v in outline) or [c for c, _v in outline if c == 'M'] != ['M'] or not 4 <= len(points) <= 5:
        return False
    if len(points) == 5 and max(abs(points[0][i] - points[4][i]) for i in (0, 1)) > 0.01:
        return False
    if len(points) == 4 and outline[-1][0] != 'Z':
        return False
    near = [(abs(x - box[0]) < 0.01, abs(x - box[2]) < 0.01, abs(y - box[1]) < 0.01, abs(y - box[3]) < 0.01) for x, y in points[:4]]
    if box[2] - box[0] < 0.02 or box[3] - box[1] < 0.02:
        return False
    corners = {(left, top) for left, right, top, bottom in near if (left or right) and (top or bottom)}
    return len(corners) == 4


def together(items: List[dict]) -> List[dict]:
    """Small drawings of one colour beside each other (the letters of a word that is a drawing) are one."""
    out: List[dict] = []
    for item in items:
        last = out[-1] if out else None
        if not last or not _twins(last, item) or last['d'] == item['d'] or len(last['d']) + len(item['d']) > MAX_PATH * 0.7:
            out.append(item)                                 # the same drawing again is a row of stars, not a word
            continue
        x, y = min(last['x'], item['x']), min(last['y'], item['y'])
        r, b = max(last['x'] + last['w'], item['x'] + item['w']), max(last['y'] + last['h'], item['y'] + item['h'])
        k = FINE / max(r - x, b - y)
        d = []
        for one in (last, item):
            sx, sy = one['w'] / one['vb'][0], one['h'] / one['vb'][1]
            for c, v in segments(one['d']):
                d.append(c + ''.join(' ' + number((n * (sy if i % 2 else sx) + (one['y'] - y if i % 2 else one['x'] - x)) * k, 1)
                                     for i, n in enumerate(v)))
        whole = dict(last, x=x, y=y, w=r - x, h=b - y, vb=[(r - x) * k, (b - y) * k], d=' '.join(d))
        if last.get('g') != item.get('g'):
            whole.pop('g', None)
        out[-1] = whole
    return out


def _twins(a: dict, b: dict) -> bool:
    if a['t'] != 'path' or b['t'] != 'path' or not isinstance(a['fill'], str) or a['fill'] != b['fill'] or a['h'] > 90 or b['h'] > 90 \
            or any(a.get(k) != b.get(k) for k in ('o', 'e')) or any(i.get(k) for i in (a, b) for k in ('sw', 'r', 'fx', 'fy')):
        return False
    near = 0.7 * max(a['h'], b['h'])
    across, down = max(a['x'], b['x']) - min(a['x'] + a['w'], b['x'] + b['w']), max(a['y'], b['y']) - min(a['y'] + a['h'], b['y'] + b['h'])
    return max(across, down) >= 0 and across < near and down < near * 0.4


def around(item: dict) -> Tuple[float, float, float, float]:
    """The room an item takes on the page, its line too."""
    x, y, w, h, more = item['x'], item['y'], item['w'], item['h'], (item.get('sw') or 0) / 2 + 0.5
    if item.get('r'):
        cx, cy, t = x + w / 2, y + h / 2, math.radians(item['r'])
        wide = abs(w * math.cos(t)) + abs(h * math.sin(t))
        high = abs(w * math.sin(t)) + abs(h * math.cos(t))
        x, y, w, h = cx - wide / 2, cy - high / 2, wide, high
    return x - more, y - more, x + w + more, y + h + more


def checked(raw: dict) -> dict:
    """document.clean without its limits on how long drawings may be: only for what is drawn here and now."""
    plain, long = [], {}
    for n, item in enumerate(raw['items']):
        if item.get('d'):
            long[n], item = item['d'], dict(item, d='M 0 0 Z')
        plain.append(dict(item, id=f'n{n}'))
    out: List[dict] = []
    for start in range(0, len(plain), MAX_ITEMS):
        out.extend(document.clean(dict(raw, items=plain[start:start + MAX_ITEMS]))['items'])
    for item in out:
        n = int(item['id'][1:])
        if n in long:
            item['d'] = long[n]
    return dict(document.clean(dict(raw, items=[])), items=out)


def opened(data: bytes) -> Image.Image:
    """A picture from inside a file, or Unreadable."""
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in ('PNG', 'JPEG', 'WEBP', 'GIF', 'BMP', 'TIFF') or image.width * image.height > MOST_PIXELS:
            raise Unreadable("A picture in this file can't be read.")
        image.load()
    except Unreadable:
        raise
    except Exception:                                        # a broken picture fails in many ways
        raise Unreadable("A picture in this file can't be read.")
    if image.mode == 'P' and 'transparency' in image.info or image.mode in ('LA', 'PA'):
        return image.convert('RGBA')
    return image


def usable(data: bytes) -> bytes:
    """The picture as PNG or JPEG, turned upright."""
    from PIL import ImageOps
    image = opened(data)
    if image.format in ('PNG', 'JPEG') and not image.getexif().get(274):
        return data
    image = ImageOps.exif_transpose(image)
    out = io.BytesIO()
    if image.mode == 'RGBA':
        image.save(out, 'PNG')
    else:
        image.convert('RGB').save(out, 'JPEG', quality=92)
    return out.getvalue()
