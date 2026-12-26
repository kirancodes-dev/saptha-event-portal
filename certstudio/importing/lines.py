"""
certstudio/importing/lines.py — written lines, found by where their letters stand,
as text items that can be retyped.

A PDF and an SVG say where each piece of text stands, not what belongs together.
Lines of one style under each other become one text, with its alignment.
"""
import math
import re
from dataclasses import dataclass, field, replace
from typing import List, Optional, Tuple

from .. import fonts
from ..document import MAX_TEXT, MERGE

LEAD = 1.15
STRAY = re.compile(r'\{\{(?!(?:%s)\}\})' % '|'.join(MERGE))   # two brackets that don't stand for one of our details


@dataclass(frozen=True)
class Look:
    font: str                          # as the file names it
    fill: Optional[str]
    size: float
    heavy: bool = False
    italic: bool = False
    o: float = 1.0
    line: Optional[Tuple[str, float, bool]] = None        # (colour, width, only the line)
    under: bool = False


@dataclass
class Line:
    """One line on the page: `u` runs along the text, `v` down from line to line."""
    order: float
    turn: float
    v: float                           # the baseline
    left: float
    right: float
    look: Look
    pieces: List[Tuple[str, bool]] = field(default_factory=list)      # (text, heavier than the rest)
    al: str = ''                       # when the file says it
    track: float = 0.0                 # extra room between letters, in parts of the size
    tight: bool = True                 # `left` and `right` are the letters' own

    @property
    def text(self) -> str:
        return ''.join(t for t, _heavy in self.pieces)


def spot(turn: float, u: float, v: float) -> Tuple[float, float]:
    cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return u * cos - v * sin, u * sin + v * cos


def frame(turn: float, x: float, y: float) -> Tuple[float, float]:
    """(u, v) of a point for text turned this far."""
    cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return x * cos + y * sin, y * cos - x * sin


def of_letters(letters: List[dict]) -> List[Line]:
    """Letters {'c', 'x', 'y', 'to', 'size', 'turn', 'look', 'n'} in reading order, as lines."""
    out: List[Line] = []
    now: Optional[Line] = None
    end, gaps, waiting = 0.0, [], False

    def close():
        nonlocal now
        if now is not None:
            if now.text.strip():
                middle = sorted(gaps)[len(gaps) // 2] if len(gaps) > 2 else 0.0
                now.track = middle if abs(middle) > 0.012 else 0.0
                while now.pieces and not now.pieces[-1][0].strip():
                    now.pieces.pop()
                out.append(now)
            now = None

    for letter in letters:
        blank = letter['c'].isspace() or letter['c'] == '\u00a0'
        if blank:
            waiting = True
            continue
        look, turn = letter['look'], round(letter['turn'], 1)
        u, v = frame(turn, letter['x'], letter['y'])
        size = look.size
        gap = (u - end) / size
        same = now is not None and now.turn == turn and abs(now.v - v) < 0.12 * size and -0.6 < gap < 1.8 \
            and replace(now.look, heavy=False) == replace(look, heavy=False)
        if not same:
            close()
            now = Line(letter['n'], turn, v, u, u, look)
            gaps, waiting = [], False
        else:
            if not waiting and gap < 0.6:
                gaps.append(gap)
            typical = sorted(gaps)[len(gaps) // 2] if gaps else 0.0
            if waiting or gap > max(0.22, typical + 0.2):
                now.pieces.append((' ', now.pieces[-1][1]))
        heavy = look.heavy and not now.look.heavy
        if now.look.heavy and not look.heavy:                # it began bold: the rest is the usual one
            now.pieces = [(t, True) for t, _h in now.pieces]
            now.look, heavy = look, False
        if now.pieces and now.pieces[-1][1] == heavy:
            now.pieces[-1] = (now.pieces[-1][0] + letter['c'], heavy)
        else:
            now.pieces.append((letter['c'], heavy))
        end = u + letter['to']
        now.right = max(now.right, end)
        waiting = False
    close()
    return out


def width(text: str, face: 'fonts.Font', bold: bool, spacing: float = 0.0) -> float:
    """How wide our font writes it, at size 1."""
    from ..layout import runs
    total = 0.0
    for kind, run in runs(text, face):
        used = face if kind == 'f' else fonts.fallback(kind)
        total += fonts.shaped(run, used.name(bold), kind in 'kd')[1]
    return total + spacing * max(0, len(text) - 1)


def _alike(a: Look, b: Look) -> bool:
    return abs(a.size - b.size) < 0.03 * a.size and replace(a, size=1.0) == replace(b, size=1.0)


def _edges(a: Line, b: Line) -> set:
    near = 0.14 * a.look.size
    out = set()
    if abs(a.left - b.left) < near:
        out.add('l')
    if abs((a.left + a.right) - (b.left + b.right)) < 2.4 * near:
        out.add('c')
    if abs(a.right - b.right) < near:
        out.add('r')
    if a.al or b.al:
        return out & {a.al} if a.al == b.al else set()
    return out


def paragraphs(taken, lines: List[Line]) -> List[Tuple[float, dict]]:
    """[(its place from back to front, text item), …]"""
    groups: List[Tuple[List[Line], set, float]] = []
    for line in lines:
        if groups:
            rows, edges, step = groups[-1]
            last, down = rows[-1], line.v - rows[-1].v
            both = edges & _edges(last, line)
            if line.turn == last.turn and _alike(last.look, line.look) and both and len(rows) < 40 \
                    and 0.8 * line.look.size < down < 2.1 * line.look.size and (not step or abs(down - step) < 0.08 * step) \
                    and sum(len(r.text) for r in rows) + len(line.text) < MAX_TEXT - 200:
                groups[-1] = (rows + [line], both, step or down)
                continue
        groups.append(([line], {'l', 'c', 'r'}, 0.0))
    centres = [(r[0].turn, (r[0].left + r[0].right) / 2, r[0].left) for r, _e, _s in groups]
    return [(rows[0].order, _item(taken, rows, _side(taken, rows, edges, n, centres), step)) for n, (rows, edges, step) in enumerate(groups)]


def _side(taken, rows, edges, n, centres) -> str:
    """Left, middle or right, from how the lines stand to each other, to the page and to their neighbours."""
    first = rows[0]
    if first.al:
        return first.al
    middle = min(r.left for r in rows), max(r.right for r in rows)
    middle = (middle[0] + middle[1]) / 2
    page = frame(first.turn, taken.width / 2, taken.height / 2)[0]
    if 'c' in edges and abs(middle - page) < 0.012 * taken.width:
        return 'c'
    if len(rows) > 1:
        return 'l' if 'l' in edges else 'c' if 'c' in edges else 'r'
    for m, (turn, centre, left) in enumerate(centres):
        if m != n and turn == first.turn and abs(centre - middle) < 1.6 and abs(left - first.left) > 3:
            return 'c'
    if first.right > taken.width * 0.88 and first.left > taken.width * 0.6 and first.turn == 0:
        return 'r'
    return 'l'


def _marked(pieces: List[Tuple[str, bool]]) -> str:
    out = ''
    for text, heavy in pieces:
        text = STRAY.sub('{ {', text.replace('**', '* *'))
        inner = text.strip()
        if heavy and inner:
            at = text.index(inner)
            out += f'{text[:at]}**{inner}**{text[at + len(inner):]}'
        else:
            out += text
    return out


def _item(taken, rows: List[Line], side: str, step: float) -> dict:
    look = rows[0].look
    key, bold, same = taken.font(look.font, look.heavy)
    face = fonts.font(key) if key in fonts.NAMES else fonts.font('noto')
    size, track = look.size, rows[0].track
    left, right = min(r.left for r in rows), max(r.right for r in rows)
    natural = max((width(r.text, face, bold, track) for r in rows), default=0) or 0.01
    if not same and rows[0].tight and right > left:          # another font: a little smaller or larger, to keep its width
        size *= min(1.12, max(0.8, (right - left) / (natural * size)))
    ours = natural * size
    lead = min(4.0, max(0.6, step / size)) if step else LEAD
    room = max(right - left, ours) + 0.6 * size
    if side == 'c':
        middle = (left + right) / 2
        left, right = middle - room / 2, middle + room / 2
    elif side == 'r':
        left = right - room
    else:
        right = left + room
    top = rows[0].v - size * lead / 2 - (face.ascent - face.descent) / 2 * size
    high = max(size * lead * len(rows), size)
    cx, cy = spot(rows[0].turn, (left + right) / 2, top + high / 2)
    text = ''
    for n, row in enumerate(rows):
        if n:
            words = row.text.split(' ')[0]
            wrapped = rows[n - 1].right - rows[n - 1].left + width(' ' + words, face, bold) * size > (right - left) - 0.5 * size
            text += ' ' if wrapped and len(rows) > 1 and not rows[n - 1].text.endswith(('.', ':')) else '\n'
        text += _marked(row.pieces)
    item = {'t': 'text', 'text': text, 'x': cx - (right - left) / 2, 'y': cy - high / 2, 'w': right - left, 'h': high, 'size': size,
            'font': key, 'fill': look.fill or '#000000', 'al': side, 'va': 't', 'lh': lead}
    if len(rows) == 1:
        item['one'] = 1
    for name, on in (('b', bold), ('i', look.italic), ('u', look.under)):
        if on:
            item[name] = 1
    if track:
        item['ls'] = track * 1000
    if abs(rows[0].turn) > 0.05:
        item['r'] = rows[0].turn
    if look.o < 0.995:
        item['o'] = look.o
    if look.line:
        item['outline'] = {'c': look.line[0], 'w': look.line[1], **({'hollow': 1} if look.line[2] else {})}
    return item
