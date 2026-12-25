"""
certstudio/layout.py — where everything of an item goes (UPG-800).

Plain geometry, without a PDF or a browser. static/js/certstudio/draw.js does
the same sums in the same order; tests/test_certificate_studio_engine.py compares the two, so a
change here is a change there. All lengths are points, from the item's top
left corner; angles are degrees, clockwise.
"""
import math
from typing import Any, Dict, List, Optional, Tuple

from . import fonts
from .document import merged, resolve_font

SHRINK = 0.97            # each step a text that doesn't fit gets smaller by
STEPS = 76               # down to a tenth
ONE_LINE = 0.6           # a one-line text shrinks this far before it takes two lines
KAPPA = 0.5522847498


# ── Runs: which font draws which letters ────────────────────────────────────

def _script(ch: str) -> str:
    code = ord(ch)
    if 0x0C80 <= code <= 0x0CFF:
        return 'k'
    if 0x0900 <= code <= 0x097F or 0xA8E0 <= code <= 0xA8FF:
        return 'd'
    return 'n'


def _sticky(ch: str) -> bool:
    """Spaces, digits and marks stay in the font of the letter before them."""
    code = ord(ch)
    return (not ch.isalpha() and code <= 0x08FF) or 0x2000 <= code <= 0x206F


def runs(text: str, face: 'fonts.Font') -> List[Tuple[str, str]]:
    """[(kind, piece), …]: 'f' the chosen font, 'k' Kannada, 'd' Devanagari,
    'n' Noto Sans. A letter no font has is left out. A run holds one script, as
    its letters are joined by the rules of one: "Rao ಕನ್ನಡ" is two runs, also in
    a font that has both."""
    out: List[list] = []
    written = ''                          # the script of the letters in the last run
    for ch in text:
        kind = out[-1][0] if out else ''
        if not (kind and _sticky(ch) and (face if kind == 'f' else fonts.fallback(kind)).has(ch)):
            if face.has(ch):
                kind = 'f'
            else:
                kind = _script(ch)
                if not fonts.fallback(kind).has(ch):
                    if not fonts.fallback('n').has(ch):
                        if ord(ch) in (0x200C, 0x200D) and out:
                            out[-1][1] += ch
                        continue
                    kind = 'n'
        script = '' if _sticky(ch) else _script(ch)
        if out and out[-1][0] == kind and not (script and written and script != written):
            out[-1][1] += ch
            written = written or script
        else:
            out.append([kind, ch])
            written = script
    return [(k, t) for k, t in out]


def unprintable(text: str, face: 'fonts.Font') -> str:
    """The letters no font has."""
    kept = ''.join(t for _k, t in runs(text, face))
    return ''.join(sorted({ch for ch in text if ch not in kept and not ch.isspace()
                           and ord(ch) not in (0x200C, 0x200D, 0xFE0F)}))


def indic(text: str) -> bool:
    return any(_script(ch) != 'n' for ch in text)


class Style:
    """How one level of a text (plain, detail, strong) is written."""

    def __init__(self, item: dict, level: int, theme: dict, own: Optional[dict]):
        merge = item.get('merge') or {}
        key = merge['font'] if level and merge.get('font') else item['font']
        self.font = fonts.font(resolve_font(key, theme), own)
        self.bold = bool(item.get('b')) or level == 2 or (level == 1 and bool(merge.get('b')))
        self.colour = merge.get('c') if level else None


class Part:
    """A piece of a line in one font: where it starts and how wide it is, at size 1."""
    __slots__ = ('level', 'kind', 'text', 'drawn', 'name', 'x', 'w', 'spaced')

    def __init__(self, level, kind, text, style, x, spacing):
        font = style.font if kind == 'f' else fonts.fallback(kind)
        self.level, self.kind, self.text, self.name = level, kind, text, font.name(style.bold)
        shape_fully = indic(text)
        self.drawn, self.w = fonts.shaped(text, self.name, shape_fully)
        self.spaced = not shape_fully
        self.x = x
        if self.spaced:
            self.w += spacing * len(text)


def parts_of(pieces, styles, spacing) -> Tuple[List[Part], float]:
    """The parts of a line and its width, both at size 1."""
    out: List[Part] = []
    x = 0.0
    for text, level in pieces:
        for kind, run in runs(text, styles[level].font):
            part = Part(level, kind, run, styles[level], x, spacing)
            out.append(part)
            x += part.w
    if out and out[-1].spaced:
        x -= spacing
    return out, max(0.0, x)


def _cased(pieces, case: str):
    if case == 'upper':
        return [(t.upper(), s) for t, s in pieces]
    if case == 'lower':
        return [(t.lower(), s) for t, s in pieces]
    if case == 'title':
        out, start = [], True
        for text, level in pieces:
            kept = ''
            for ch in text:
                kept += ch.upper() if start else ch
                start = ch in ' \n-('
            out.append((kept, level))
        return out
    return pieces


def _words(pieces) -> List[List[List[tuple]]]:
    """Paragraphs of words; a word is [(text, level), …] and may change style inside."""
    paragraphs: List[list] = [[]]
    word: List[tuple] = []

    def close():
        nonlocal word
        if word:
            paragraphs[-1].append(word)
            word = []
    for text, level in pieces:
        buffer = ''
        for ch in text:
            if ch in ' \n':
                if buffer:
                    word.append((buffer, level))
                    buffer = ''
                close()
                if ch == '\n':
                    paragraphs.append([])
            else:
                buffer += ch
        if buffer:
            word.append((buffer, level))
    close()
    return paragraphs


def _joined(words) -> List[tuple]:
    """The words of a line as pieces; a space belongs to the word before it."""
    out: List[tuple] = []
    for n, word in enumerate(words):
        for m, (text, level) in enumerate(word):
            if n and m == 0:
                out[-1] = (out[-1][0] + ' ', out[-1][1])
            if out and out[-1][1] == level:
                out[-1] = (out[-1][0] + text, level)
            else:
                out.append((text, level))
    return out


class Block:
    """A text, laid out: its size, how much it shrank, its lines or its letters on a curve."""

    def __init__(self):
        self.size = self.scale = 1.0
        self.over = False                 # doesn't fit even at its smallest
        self.lines: List[dict] = []       # {'x', 'y' (baseline), 'w', 'parts'}
        self.glyphs: List[dict] = []      # on a curve: {'x', 'y', 'r', 'w', 'part'}
        self.top = self.height = self.left = self.width = 0.0
        self.styles: List[Style] = []


def text(item: dict, values: Dict[str, Any], theme: dict, own: Optional[dict] = None) -> Block:
    """Where every letter of a text item goes. It is written at its size when it
    fits its box; else smaller, step by step, until it does."""
    block = Block()
    block.styles = [Style(item, level, theme, own) for level in (0, 1, 2)]
    pieces = _cased(merged(item['text'], values), item.get('case', 'none'))
    spacing = item['ls'] / 1000
    width, height, full, lead = item['w'], item['h'], item['size'], item['lh']
    if item.get('curve'):
        return _curved(item, block, pieces, spacing)
    paragraphs = _words(pieces)
    if not any(paragraphs):
        return block

    whole = [parts_of(_joined(p), block.styles, spacing) for p in paragraphs]

    def wrapped(size):
        lines = []
        for words, one in zip(paragraphs, whole):
            if not words or one[1] * size <= width + 0.01:
                lines.append(one)
                continue
            line: List[list] = []
            laid = None
            for word in words:
                trial = parts_of(_joined(line + [word]), block.styles, spacing)
                if line and trial[1] * size > width + 0.01:
                    lines.append(laid)
                    line = [word]
                    laid = parts_of(_joined(line), block.styles, spacing)
                else:
                    line.append(word)
                    laid = trial
            lines.append(laid)
        return lines

    def fits(lines, size):
        return ((len(lines) - 1) * lead + min(lead, 1.0)) * size <= height + 0.5 and all(
            w * size <= width + 0.01 for _p, w in lines)

    def largest(lay):
        for k in range(STEPS):
            size = full * SHRINK ** k
            lines = lay(size)
            if fits(lines, size):
                return size, lines, False
        return size, lines, True

    if item.get('one'):
        size, lines, over = largest(lambda _size: whole)
        if over or size < ONE_LINE * full:
            second = largest(wrapped)
            if (over and not second[2]) or (over == second[2] and second[0] > size):
                size, lines, over = second
    else:
        size, lines, over = largest(wrapped)
    block.size, block.scale, block.over = size, size / full, over
    face = block.styles[0].font
    step = size * lead
    total = len(lines) * step
    block.top = {'t': 0.0, 'm': (height - total) / 2, 'b': height - total}[item['va']]
    block.height = total
    for n, (parts, w) in enumerate(lines):
        w *= size
        x = {'l': 0.0, 'c': (width - w) / 2, 'r': width - w}[item['al']]
        y = block.top + n * step + step / 2 + (face.ascent - face.descent) / 2 * size
        block.lines.append({'x': x, 'y': y, 'w': w, 'parts': parts})
    block.left = min(line['x'] for line in block.lines)
    block.width = max(line['w'] for line in block.lines)
    return block


def _units(pieces, styles) -> List[Tuple[int, str]]:
    """What stands together on a curve: each letter, or a whole word of Kannada or Hindi."""
    out: List[Tuple[int, str]] = []
    for text_, level in pieces:
        word = ''
        for ch in text_.replace('\n', ' '):
            if indic(ch) or (word and ch != ' ' and _sticky(ch)):
                word += ch
                continue
            if word:
                out.append((level, word))
                word = ''
            out.append((level, ch))
        if word:
            out.append((level, word))
    return out


def _curved(item, block, pieces, spacing) -> Block:
    parts: List[Part] = []
    for level, unit in _units(pieces, block.styles):
        for kind, run in runs(unit, block.styles[level].font):
            parts.append(Part(level, kind, run, block.styles[level], 0.0, spacing))
    if not parts:
        return block
    long = sum(p.w for p in parts) - (spacing if parts[-1].spaced else 0.0)
    face, bend = block.styles[0].font, item['curve'] / 100
    half = math.pi * abs(bend)                     # half the angle the text covers
    radius = max(long, 0.001) / (2 * half)         # at size 1
    rise = radius * (1 - math.cos(half))
    outer = radius + (face.ascent if bend > 0 else face.descent)
    wide = 2 * outer * math.sin(min(half, math.pi / 2))
    tall = rise + face.ascent + face.descent
    width, height, full = item['w'], item['h'], item['size']
    for k in range(STEPS):
        size = full * SHRINK ** k
        if wide * size <= width + 0.5 and tall * size <= height + 0.5:
            block.over = False
            break
        block.over = True
    block.size, block.scale = size, size / full
    block.height, block.width = tall * size, min(wide, max(wide, long)) * size
    block.top = {'t': 0.0, 'm': (height - block.height) / 2, 'b': height - block.height}[item['va']]
    middle = {'l': wide * size / 2, 'c': width / 2, 'r': width - wide * size / 2}[item['al']]
    block.left = middle - block.width / 2
    base = block.top + (face.ascent * size if bend > 0 else block.height - face.descent * size)
    at = 0.0
    for part in parts:
        own_width = part.w - (spacing if part.spaced else 0.0)
        angle = (at + own_width / 2 - long / 2) / radius
        r = radius * size
        if bend > 0:
            x, y, turn = middle + r * math.sin(angle), base + r - r * math.cos(angle), angle
        else:
            x, y, turn = middle + r * math.sin(angle), base - r + r * math.cos(angle), -angle
        block.glyphs.append({'x': x, 'y': y, 'r': math.degrees(turn), 'w': own_width * size, 'part': part})
        at += part.w
    return block


# ── Outlines ────────────────────────────────────────────────────────────────

def box_path(x: float, y: float, w: float, h: float, corner: str = 'square', r: float = 0) -> list:
    """A rectangle's outline with this kind of corner, as path segments."""
    r = min(r, w / 2, h / 2)
    if corner == 'square' or r <= 0:
        return [('M', (x, y)), ('L', (x + w, y)), ('L', (x + w, y + h)), ('L', (x, y + h)), ('Z', ())]
    right, below = x + w, y + h
    if corner in ('round', 'scoop'):
        k = r * KAPPA
        if corner == 'round':
            return [('M', (x + r, y)), ('L', (right - r, y)),
                    ('C', (right - r + k, y, right, y + r - k, right, y + r)), ('L', (right, below - r)),
                    ('C', (right, below - r + k, right - r + k, below, right - r, below)), ('L', (x + r, below)),
                    ('C', (x + r - k, below, x, below - r + k, x, below - r)), ('L', (x, y + r)),
                    ('C', (x, y + r - k, x + r - k, y, x + r, y)), ('Z', ())]
        return [('M', (x + r, y)), ('L', (right - r, y)),
                ('C', (right - r, y + k, right - k, y + r, right, y + r)), ('L', (right, below - r)),
                ('C', (right - k, below - r, right - r, below - k, right - r, below)), ('L', (x + r, below)),
                ('C', (x + r, below - k, x + k, below - r, x, below - r)), ('L', (x, y + r)),
                ('C', (x + k, y + r, x + r, y + k, x + r, y)), ('Z', ())]
    if corner == 'cut':
        inner = [(r, 0)]
        tail = [(0, r)]
    elif corner == 'notch':
        inner, tail = [(r, 0)], [(r, r), (0, r)]
    else:                                            # step: two small stairs
        half = r / 2
        inner, tail = [(r, 0)], [(r, half), (half, half), (half, r), (0, r)]
    # the top left corner, from its top end to its left end; the others are its mirrors
    walk = inner + tail
    points = [(x + a, y + b) for a, b in walk]                                   # top → left
    points += [(x + a, below - b) for a, b in reversed(walk)]                    # left → bottom
    points += [(right - a, below - b) for a, b in walk]                          # bottom → right
    points += [(right - a, y + b) for a, b in reversed(walk)]                    # right → top
    return [('M', points[0])] + [('L', p) for p in points[1:]] + [('Z', ())]


def scaled(segments, sx: float, sy: float, dx: float = 0, dy: float = 0) -> list:
    return [(c, tuple(n * (sx if i % 2 == 0 else sy) + (dx if i % 2 == 0 else dy) for i, n in enumerate(v)))
            for c, v in segments]


def dashes(kind: str, sw: float) -> Optional[List[float]]:
    """The dash lengths for a line this thick."""
    return {'dash': [4 * sw, 3 * sw], 'long': [9 * sw, 4 * sw], 'dot': [0.01, 2.2 * sw]}.get(kind)


def gradient_line(w: float, h: float, angle: float) -> Tuple[float, float, float, float]:
    """The line a linear gradient runs along: 0° left to right, 90° top to bottom."""
    a = math.radians(angle)
    half = (abs(w * math.cos(a)) + abs(h * math.sin(a))) / 2
    return (w / 2 - math.cos(a) * half, h / 2 - math.sin(a) * half,
            w / 2 + math.cos(a) * half, h / 2 + math.sin(a) * half)


def line_ends(item: dict) -> Tuple[float, float, list]:
    """(where the line starts, where it stops, [outlines of its ends]) along
    the middle of the item's box."""
    sw, w, y = item['sw'], item['w'], item['h'] / 2
    size = max(3 * sw, 5)
    start, stop, shapes = 0.0, w, []
    for end, at, way in (('a', 0.0, 1), ('b', w, -1)):
        kind = item.get(end, 'none')
        if kind == 'arrow':
            shapes.append([('M', (at, y)), ('L', (at + way * size * 1.3, y - size * 0.6)),
                           ('L', (at + way * size * 1.3, y + size * 0.6)), ('Z', ())])
            inside = size * 1.1
        elif kind == 'diamond':
            half = size * 0.6
            shapes.append([('M', (at, y)), ('L', (at + way * half, y - half)), ('L', (at + way * 2 * half, y)),
                           ('L', (at + way * half, y + half)), ('Z', ())])
            inside = half
        elif kind == 'dot':
            half = size * 0.5
            shapes.append(oval(min(at, at + way * 2 * half), y - half, 2 * half, 2 * half))
            inside = half
        elif kind == 'bar':
            thick = max(sw, 0.8)
            shapes.append(box_path(min(at, at + way * thick), y - size * 0.6, thick, size * 1.2))
            inside = 0.0
        else:
            continue
        if end == 'a':
            start = inside
        else:
            stop = w - inside
    return start, max(start, stop), shapes


def oval(x: float, y: float, w: float, h: float) -> list:
    rx, ry = w / 2, h / 2
    cx, cy, kx, ky = x + rx, y + ry, rx * KAPPA, ry * KAPPA
    return [('M', (cx + rx, cy)), ('C', (cx + rx, cy + ky, cx + kx, cy + ry, cx, cy + ry)),
            ('C', (cx - kx, cy + ry, cx - rx, cy + ky, cx - rx, cy)),
            ('C', (cx - rx, cy - ky, cx - kx, cy - ry, cx, cy - ry)),
            ('C', (cx + kx, cy - ry, cx + rx, cy - ky, cx + rx, cy)), ('Z', ())]


def motif_places(item: dict, corner_vb, edge_vb) -> List[dict]:
    """Where the border's corner and edge pieces go: {'art': 'corner'|'edge',
    'at': (a, b, c, d, e, f)}, a matrix from the piece's own drawing to the item."""
    m, w, h = item['motif'], item['w'], item['h']
    inset, size = m['in'], m['size']
    out: List[dict] = []
    if edge_vb:
        ew, eh = edge_vb
        tall = m.get('es') or size
        kept = size if corner_vb else 0.0
        off = inset
        for side in ('top', 'bottom', 'left', 'right'):
            long = (w if side in ('top', 'bottom') else h) - 2 * inset - 2 * kept
            if long <= 1:
                continue
            count = min(400, max(1, int(math.floor(long / (tall * ew / eh) + 0.5))))
            step = long / count
            sx, sy = step / ew, tall / eh
            for n in range(count):
                along = inset + kept + n * step
                if side == 'top':
                    at = (sx, 0, 0, sy, along, off)
                elif side == 'bottom':
                    at = (sx, 0, 0, -sy, along, h - off)
                elif side == 'left':
                    at = (0, sx, sy, 0, off, along)
                else:
                    at = (0, sx, -sy, 0, w - off, along)
                out.append({'art': 'edge', 'at': at})
    if corner_vb:
        s = size / max(corner_vb)
        for fx, fy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            out.append({'art': 'corner', 'at': (s * fx, 0, 0, s * fy, inset if fx > 0 else w - inset,
                                                inset if fy > 0 else h - inset)})
    return out


def tiles(item: dict, vb) -> Tuple[float, float, int, int]:
    """(tile width, tile height, columns, rows) of a pattern; never more than 6000 tiles."""
    size = item['size']
    while True:
        tw, th = size, size * vb[1] / vb[0]
        cols, rows = math.ceil(item['w'] / tw - 1e-9), math.ceil(item['h'] / th - 1e-9)
        if cols * rows <= 6000:
            return tw, th, cols, rows
        size *= 1.2


# ── Signatures ──────────────────────────────────────────────────────────────

def signs(item: dict, people: List[dict]) -> List[dict]:
    """The parts of a signatures item: small items (picture, line, text) in its
    box. people: [{'name', 'title', 'image' (anything), 'ar': its width / height}]."""
    shown = people if not item['n'] else people[item['n'] - 1:item['n']]
    if not shown:
        return []
    w, h, count = item['w'], item['h'], len(shown)
    column = min((w - item['gap'] * (count - 1)) / count, max(150.0, h * 2.6))
    name_h, title_h = item['size'] * 1.3, item['size2'] * 1.2 * 2
    line_y = max(4.0, h - name_h - title_h - 3)
    out: List[dict] = []
    for i, person in enumerate(shown):
        middle = w * (2 * i + 1) / (2 * count)
        if count == 1 and item['al'] != 'c':
            middle = column / 2 if item['al'] == 'l' else w - column / 2
        left = middle - column / 2
        if person.get('image') is not None:
            ratio = person.get('ar') or 3.0
            tall = line_y - 1
            wide = min(column * 0.86, tall * ratio)
            tall = wide / ratio
            out.append({'t': 'picture', 'x': middle - wide / 2, 'y': line_y - 1 - tall, 'w': wide, 'h': tall,
                        'image': person['image']})
        if item['line']:
            out.append({'t': 'line', 'x': left, 'y': line_y - 1, 'w': column, 'h': 2, 'sw': item['lw'],
                        'stroke': item['line'], 'cap': 'b', 'a': 'none', 'b': 'none'})
        common = {'x': left, 'w': column, 'al': 'c', 'lh': 1.2, 'ls': 0}
        out.append(dict(common, t='text', y=line_y + 2, h=name_h, text=plain_text(person.get('name')),
                        font=item['font'], size=item['size'], fill=item['c'], va='m', one=1,
                        **({'b': 1} if item.get('b') else {})))
        out.append(dict(common, t='text', y=line_y + 2 + name_h, h=title_h, text=plain_text(person.get('title')),
                        font=item['font2'], size=item['size2'], fill=item['c2'], va='t'))
    return out


def plain_text(value) -> str:
    """Somebody's own words, which are never read as a detail, a bracket or strong text."""
    return (str(value or '').replace('{{', '{ {').replace('**', '* *').replace('[', '(').replace(']', ')'))


# ── Colours of a picture ────────────────────────────────────────────────────

def filter_matrix(flt: dict, theme_colour=lambda c: c) -> List[float]:
    """The 3 × 4 colour matrix (offsets 0…1) of a picture's settings."""
    m = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0]

    def then(n):
        nonlocal m
        out = []
        for row in range(3):
            for col in range(4):
                out.append(sum(n[row * 4 + k] * m[k * 4 + col] for k in range(3)) + (n[row * 4 + 3] if col == 3 else 0))
        m = out
    grey = (0.299, 0.587, 0.114)
    if flt.get('colour'):
        s = 1 + flt['colour'] / 100
        then([v for i in range(3) for v in [grey[j] * (1 - s) + (s if i == j else 0) for j in range(3)] + [0]])
    if flt.get('warmth'):
        k = flt['warmth'] / 100 * 0.18
        then([1 + k, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1 - k, 0])
    if flt.get('contrast'):
        k = 1 + flt['contrast'] / 100
        then([k, 0, 0, 0.5 - 0.5 * k, 0, k, 0, 0.5 - 0.5 * k, 0, 0, k, 0.5 - 0.5 * k])
    if flt.get('light'):
        k = flt['light'] / 100 * 0.6
        then([1, 0, 0, k, 0, 1, 0, k, 0, 0, 1, k])
    if flt.get('tint'):
        # dark parts take the tint, light parts turn white: a duotone
        by, tint = flt.get('by', 100) / 100, theme_colour(flt['tint'])
        rgb = [int(tint[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        rows = []
        for i in range(3):
            rows += [grey[j] * (1 - rgb[i]) * by + ((1 - by) if i == j else 0) for j in range(3)] + [rgb[i] * by]
        then(rows)
    return [round(v, 6) for v in m]


# ── The QR code ─────────────────────────────────────────────────────────────

def qr_rows(url: str) -> List[str]:
    """The code's squares as rows of 0 and 1."""
    import qrcode
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0, box_size=1)
    code.add_data(url)
    code.make(fit=True)
    return [''.join('1' if cell else '0' for cell in row) for row in code.get_matrix()]


def qr_paths(rows: List[str], style: str) -> List[Tuple[list, bool]]:
    """[(outline, even-odd), …] of the code, in units of one square."""
    n, out = len(rows), []

    def eye(r, c):
        return (r < 7 and (c < 7 or c >= n - 7)) or (r >= n - 7 and c < 7)
    for r, row in enumerate(rows):
        c = 0
        while c < n:
            if row[c] != '1' or (style != 'square' and eye(r, c)):
                c += 1
                continue
            start = c
            if style == 'square':
                while c < n and row[c] == '1':
                    c += 1
                # a hair taller than its row, so no light shows between two rows
                out.append((box_path(start, r, c - start, 1.02 if r < n - 1 else 1), False))
                continue
            out.append((oval(c + 0.05, r + 0.05, 0.9, 0.9) if style == 'dots'
                        else box_path(c, r, 1, 1, 'round', 0.35), False))
            c += 1
    if style != 'square':
        for r, c in ((0, 0), (0, n - 7), (n - 7, 0)):
            out.append((box_path(c, r, 7, 7, 'round', 2) + box_path(c + 1, r + 1, 5, 5, 'round', 1.2), True))
            out.append((box_path(c + 2, r + 2, 3, 3, 'round', 0.9), False))
    return out
