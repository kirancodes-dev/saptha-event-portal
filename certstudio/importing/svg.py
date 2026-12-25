"""
certstudio/importing/svg.py — an SVG (Canva, Illustrator, Inkscape, Figma) as a design.

Shapes, paths, gradients, words and pictures become items of their own, with every
transform worked in. A part cut by an outline, a soft mask or a pattern is drawn
once and kept as a picture. Styles may stand on the element, in `style` or in a
simple <style> sheet. Nothing outside the file is fetched, and no script runs.
"""
import base64
import binascii
import io
import math
import re
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote_to_bytes

from ..svgpath import PathError, segments
from .common import SAME, Matrix, Taken, Unreadable, at, extent, growth, hexed, mixed, moved, placed, through, times, turned, usable
from .faces import HEAVY, plain

MOST_NODES = 60_000
XLINK = '{http://www.w3.org/1999/xlink}href'
NUMBER = r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?'
UNITS = {'': 1, 'px': 1, 'pt': 4 / 3, 'pc': 16, 'mm': 96 / 25.4, 'cm': 96 / 2.54, 'in': 96, 'q': 96 / 101.6}
NAMED = {'black': '#000000', 'white': '#ffffff', 'red': '#ff0000', 'green': '#008000', 'blue': '#0000ff', 'yellow': '#ffff00',
         'gold': '#ffd700', 'goldenrod': '#daa520', 'darkgoldenrod': '#b8860b', 'orange': '#ffa500', 'navy': '#000080', 'gray': '#808080',
         'grey': '#808080', 'silver': '#c0c0c0', 'maroon': '#800000', 'purple': '#800080', 'teal': '#008080', 'lime': '#00ff00',
         'aqua': '#00ffff', 'cyan': '#00ffff', 'magenta': '#ff00ff', 'fuchsia': '#ff00ff', 'olive': '#808000', 'brown': '#a52a2a',
         'pink': '#ffc0cb', 'beige': '#f5f5dc', 'ivory': '#fffff0', 'crimson': '#dc143c', 'darkblue': '#00008b', 'darkgreen': '#006400',
         'darkred': '#8b0000', 'lightgray': '#d3d3d3', 'lightgrey': '#d3d3d3', 'darkgray': '#a9a9a9', 'darkgrey': '#a9a9a9',
         'whitesmoke': '#f5f5f5', 'midnightblue': '#191970', 'royalblue': '#4169e1', 'steelblue': '#4682b4', 'tomato': '#ff6347',
         'coral': '#ff7f50', 'salmon': '#fa8072', 'khaki': '#f0e68c', 'tan': '#d2b48c', 'chocolate': '#d2691e', 'indigo': '#4b0082',
         'violet': '#ee82ee', 'turquoise': '#40e0d0', 'skyblue': '#87ceeb', 'lavender': '#e6e6fa', 'linen': '#faf0e6', 'dimgray': '#696969'}
KEPT = ('fill', 'stroke', 'stroke-width', 'stroke-dasharray', 'stroke-linecap', 'fill-opacity', 'stroke-opacity', 'fill-rule', 'clip-rule',
        'font-family', 'font-size', 'font-weight', 'font-style', 'text-anchor', 'letter-spacing', 'color', 'visibility', 'text-decoration')
KEPT_FOR = re.compile(r'(qr|signature|logo)s?[-_ ]?place$', re.I)
LEAST_CODE = 62.0                                    # points, with its margin: what phones read from paper
LOGO = 4.089                                         # the logo's width / height
START = {'fill': '#000000', 'stroke': 'none', 'stroke-width': '1', 'font-size': '16', 'color': '#000000'}


@dataclass(frozen=True)
class Place:
    """Where a piece of the tree is drawn, and in what style."""
    m: Matrix
    style: dict
    o: float = 1.0
    clips: tuple = ()                                # ((outline on our page, even-odd), …)
    deep: int = 0
    seen: tuple = field(default=())


def read(data: bytes, number: int = 1, own_fonts=None, sticker: bool = False) -> Taken:
    root = tree(data)
    box = numbers(root.get('viewBox') or root.get('viewbox') or '')
    wide, high = length(root.get('width'), box[2] if len(box) == 4 else 0), length(root.get('height'), box[3] if len(box) == 4 else 0)
    if len(box) != 4 or box[2] <= 0 or box[3] <= 0:
        box = [0.0, 0.0, wide or 300.0, high or 150.0]
    taken = Taken(box[2], box[3], own_fonts)
    reader = _Reader(taken, root)
    reader.children(root, Place(times(taken.base, moved(-box[0], -box[1])), dict(START, **reader.kept(root))))
    if reader.left_out:
        taken.note(f"Not taken over from this file: {', '.join(sorted(reader.left_out))}.")
    return taken


def tree(data: bytes):
    """The parsed file; nothing outside it is read and no entity is opened."""
    from lxml import etree
    if data[:2] == b'\x1f\x8b':                                # .svgz
        import zlib
        try:
            data = zlib.decompressobj(31).decompress(data, 40_000_000)
        except zlib.error:
            raise Unreadable("This SVG can't be read. Save it again from the program it was made in.")
    if re.search(rb'<!ENTITY[^>]+(?:SYSTEM|PUBLIC)', data[:200_000]):
        raise Unreadable("This SVG asks for other files. Save it again with everything inside it.")
    parser = etree.XMLParser(resolve_entities='internal', no_network=True, load_dtd=False, huge_tree=False, remove_comments=True,
                             remove_pis=True, recover=False)
    try:
        root = etree.fromstring(data, parser)
    except (etree.XMLSyntaxError, ValueError):
        raise Unreadable("This SVG can't be read. Save it again from the program it was made in.")
    if name(root) != 'svg':
        raise Unreadable("This isn't an SVG picture.")
    if sum(1 for _ in root.iter()) > MOST_NODES:
        raise Unreadable("This drawing has more parts than can be opened. Bring it as a PNG or JPG picture.")
    return root


def name(node) -> str:
    return node.tag.rsplit('}', 1)[-1] if isinstance(node.tag, str) else ''


def numbers(text) -> List[float]:
    return [n for n in (float(v) for v in re.findall(NUMBER, text or '')) if math.isfinite(n)]


def length(value, whole: float = 0.0, size: float = 16.0) -> float:
    """A length in the drawing's own measure; a percentage is a part of `whole`."""
    found = re.match(rf'\s*({NUMBER})\s*([a-z%]*)', str(value or ''), re.I)
    if not found:
        return 0.0
    n, unit = float(found.group(1)), found.group(2).lower()
    if unit == '%':
        return n * whole / 100
    return n * (size if unit in ('em', 'rem') else size / 2 if unit in ('ex', 'ch') else UNITS.get(unit, 1))


def share(value, default: float = 1.0) -> float:
    found = re.match(rf'\s*({NUMBER})\s*(%?)', str(value if value is not None else ''))
    return min(1.0, max(0.0, float(found.group(1)) / (100 if found.group(2) else 1))) if found else default


def matrix(text: str) -> Matrix:
    m = SAME
    for kind, inside in re.findall(r'(\w+)\s*\(([^)]*)\)', text or ''):
        v, kind = numbers(inside), kind.lower()
        if kind == 'matrix' and len(v) == 6:
            step = tuple(v)
        elif kind == 'translate' and v:
            step = moved(v[0], v[1] if len(v) > 1 else 0.0)
        elif kind == 'scale' and v:
            step = (v[0], 0.0, 0.0, v[1] if len(v) > 1 else v[0], 0.0, 0.0)
        elif kind == 'rotate' and v:
            step = turned(v[0], *(v[1:3] if len(v) > 2 else (0.0, 0.0)))
        elif kind == 'skewx' and v:
            step = (1.0, 0.0, math.tan(math.radians(v[0])), 1.0, 0.0, 0.0)
        elif kind == 'skewy' and v:
            step = (1.0, math.tan(math.radians(v[0])), 0.0, 1.0, 0.0, 0.0)
        else:
            continue
        m = times(m, step)
    return m


def colour(value: str, current: str = '#000000') -> Tuple[Optional[str], float]:
    """('#rrggbb' or None, how solid)."""
    value = (value or '').strip().lower()
    if value in ('', 'none', 'transparent'):
        return None, 1.0
    if value == 'currentcolor':
        return colour(current) if current != 'currentcolor' else ('#000000', 1.0)
    if found := re.fullmatch(r'#([0-9a-f]{3,8})', value):
        digits = found.group(1)
        if len(digits) in (3, 4):
            digits = ''.join(c * 2 for c in digits)
        return ('#' + digits[:6], int(digits[6:8], 16) / 255 if len(digits) == 8 else 1.0) if len(digits) in (6, 8) else ('#000000', 1.0)
    if found := re.fullmatch(r'rgba?\((.*)\)', value):
        parts = re.findall(rf'({NUMBER})(%?)', found.group(1))
        if len(parts) >= 3:
            rgb = [float(n) * (2.55 if p else 1) for n, p in parts[:3]]
            return hexed(*rgb), share(''.join(parts[3])) if len(parts) > 3 else 1.0
    if found := re.fullmatch(r'hsla?\((.*)\)', value):
        import colorsys
        v = numbers(found.group(1))
        if len(v) >= 3:
            return hexed(*(c * 255 for c in colorsys.hls_to_rgb(v[0] / 360 % 1, min(1, v[2] / 100), min(1, v[1] / 100)))), v[3] if len(v) > 3 else 1.0
    return NAMED.get(value, '#000000'), 1.0


class _Reader:
    def __init__(self, taken: Taken, root):
        self.taken, self.root = taken, root
        self.ids: Dict[str, object] = {}
        for node in root.iter():
            if isinstance(node.tag, str) and node.get('id'):
                self.ids.setdefault(node.get('id'), node)
        self.rules = self._sheet()
        self.left_out = set()
        self.count = 0

    # ── Styles ──────────────────────────────────────────────────────────────

    def _sheet(self) -> List[tuple]:
        """[(kind, what, declarations)] of the simple rules: .class, #id and element."""
        out = []
        for node in self.root.iter():
            if isinstance(node.tag, str) and name(node) == 'style':
                text = re.sub(r'/\*.*?\*/', '', ''.join(node.itertext()), flags=re.S)[:400_000]
                for who, what in re.findall(r'([^{}@]+)\{([^{}]*)\}', text):
                    for one in who.split(','):
                        found = re.fullmatch(r'\s*(?:[\w-]+)?([.#])([\w-]+)\s*|\s*([\w-]+)\s*', one)
                        if found:
                            out.append((found.group(1) or '', found.group(2) or found.group(3), self._said(what)))
        return out

    @staticmethod
    def _said(text: str) -> dict:
        return {k.strip().lower(): re.sub(r'\s*!important\s*$', '', v.strip())
                for k, _c, v in (part.partition(':') for part in (text or '').split(';')) if v.strip()}

    def styled(self, node) -> dict:
        """All that is said of this element itself."""
        out = {k: v for k, v in node.attrib.items() if isinstance(k, str) and '}' not in k}
        mine = (node.get('class') or '').split()
        for order in ('', '.', '#'):
            for kind, what, said in self.rules:
                if kind == order and (what == name(node) if not kind else what in mine if kind == '.' else what == node.get('id')):
                    out.update(said)
        out.update(self._said(node.get('style')))
        return out

    def kept(self, node) -> dict:
        """What its children take over."""
        return {k: v for k, v in self.styled(node).items() if k in KEPT and v != 'inherit'}

    def target(self, value: str):
        found = re.match(r'\s*url\(\s*[\'"]?#([^\'")]+)', value or '') or re.fullmatch(r'\s*#(.+?)\s*', value or '')
        return self.ids.get(found.group(1)) if found else None

    @staticmethod
    def link(node) -> str:
        return node.get('href') or node.get(XLINK) or ''

    # ── The tree ────────────────────────────────────────────────────────────

    def children(self, node, place: Place):
        for child in node:
            if isinstance(child.tag, str):
                self.draw(child, place)

    def draw(self, node, place: Place):
        kind = name(node)
        self.count += 1
        if self.count > MOST_NODES or place.deep > 60:
            raise Unreadable("This drawing has more parts than can be opened. Bring it as a PNG or JPG picture.")
        if kind in ('defs', 'symbol', 'clipPath', 'mask', 'linearGradient', 'radialGradient', 'pattern', 'marker', 'filter', 'style', 'title',
                    'desc', 'metadata', 'script', 'namedview', 'foreignObject', 'animate', 'animateTransform', 'set'):
            if kind == 'foreignObject':
                self.left_out.add('words set as a web page')
            return
        said = self.styled(node)
        if said.get('display', '').strip() == 'none':
            return
        style = dict(place.style, **{k: v for k, v in said.items() if k in KEPT and v != 'inherit'})
        if style.get('visibility') in ('hidden', 'collapse') and kind != 'g':
            return
        m = times(place.m, matrix(said.get('transform', '')))
        here = replace(place, m=m, style=style, o=place.o * share(said.get('opacity')), deep=place.deep + 1)
        clip = self.target(said.get('clip-path', '')) if said.get('clip-path', 'none') != 'none' else None
        if clip is not None and name(clip) == 'clipPath':
            outline = self.outline_of(clip, m, node)
            here = replace(here, clips=here.clips + ((outline, self._rule(clip)),))
        mask = self.target(said.get('mask', '')) if said.get('mask', 'none') != 'none' else None
        if mask is not None and name(mask) == 'mask':
            return self.masked(node, mask, here)
        before = len(self.taken.items)
        if kind in ('g', 'a', 'switch'):
            self.children(node, here)
        elif kind == 'rect' and (kept := KEPT_FOR.match(node.get('id') or self._named(node))):
            self._kept_for(kept[1].lower(), node, here)
        elif kind == 'svg':
            x, y = length(node.get('x')), length(node.get('y'))
            self.children(node, replace(here, m=times(here.m, self._fitted(node, x, y, length(node.get('width')), length(node.get('height'))))))
        elif kind == 'use':
            self._use(node, here)
        elif kind == 'image':
            self._image(node, here)
        elif kind == 'text':
            self._text(node, here)
        else:
            outline = self._outline(node, kind, m)
            if outline:
                self._drawn(node, outline, here)
        if kind != 'g' or node.get('id') is None:
            return
        made = self.taken.items[before:]                     # a named group stays together
        if 1 < len(made) <= 60 and place.deep >= 1 and not any(i.get('g') for i in made):
            for item in made:
                item['g'] = f'g{self.count}'

    def _use(self, node, place: Place):
        goal = self.target(self.link(node))
        if goal is None or goal in place.seen or len(place.seen) > 12:
            return
        m = times(place.m, moved(length(node.get('x')), length(node.get('y'))))
        here = replace(place, m=m, seen=place.seen + (goal,))
        if name(goal) == 'symbol':
            m = times(m, self._fitted(goal, 0, 0, length(node.get('width')), length(node.get('height'))))
            self.children(goal, replace(here, m=m, style=dict(place.style, **self.kept(goal))))
        else:
            self.draw(goal, here)

    @staticmethod
    def _fitted(node, x, y, w, h) -> Matrix:
        """What a nested drawing's own measure becomes in its place."""
        box = numbers(node.get('viewBox'))
        if len(box) != 4 or box[2] <= 0 or box[3] <= 0:
            return moved(x, y)
        w, h = w or box[2], h or box[3]
        sx, sy = w / box[2], h / box[3]
        if 'none' not in (node.get('preserveAspectRatio') or ''):
            sx = sy = min(sx, sy)
            x, y = x + (w - box[2] * sx) / 2, y + (h - box[3] * sy) / 2
        return times((sx, 0.0, 0.0, sy, x, y), moved(-box[0], -box[1]))

    # ── Shapes ──────────────────────────────────────────────────────────────

    def _outline(self, node, kind: str, m: Matrix) -> Optional[list]:
        from ..layout import box_path, oval
        said = self.styled(node)

        def n(key):
            return length(said.get(key))
        if kind == 'path':
            try:
                out = list(segments(said.get('d') or ''))
            except PathError:
                return None
        elif kind == 'rect':
            w, h = n('width'), n('height')
            if w <= 0 or h <= 0:
                return None
            rx, ry = n('rx') or n('ry'), n('ry') or n('rx')
            rx, ry = min(rx, w / 2), min(ry, h / 2)
            if rx > 0 and ry > 0:                            # round corners in a box where they are circles
                k = ry / rx
                out = [(c, tuple(v_ * (k if i % 2 else 1) for i, v_ in enumerate(v))) for c, v in box_path(0, 0, w, h / k, 'round', rx)]
                out = through(moved(n('x'), n('y')), out)
            else:
                out = box_path(n('x'), n('y'), w, h)
        elif kind in ('circle', 'ellipse'):
            rx, ry = (n('r'), n('r')) if kind == 'circle' else (n('rx') or n('ry'), n('ry') or n('rx'))
            if rx <= 0 or ry <= 0:
                return None
            out = oval(n('cx') - rx, n('cy') - ry, 2 * rx, 2 * ry)
        elif kind == 'line':
            out = [('M', (n('x1'), n('y1'))), ('L', (n('x2'), n('y2')))]
        elif kind in ('polyline', 'polygon'):
            v = numbers(said.get('points'))
            spots = list(zip(v[0::2], v[1::2]))
            if len(spots) < 2:
                return None
            out = [('M' if i == 0 else 'L', p) for i, p in enumerate(spots)] + ([('Z', ())] if kind == 'polygon' else [])
        else:
            if kind:
                self.left_out.add(f'“{kind[:20]}”')
            return None
        return through(m, out)

    def outline_of(self, clip, m: Matrix, node) -> list:
        """All shapes of a clipPath as one outline on our page."""
        out: list = []
        if clip.get('clipPathUnits') == 'objectBoundingBox':
            box = self._box(node)
            if box:
                m = times(m, (box[2] - box[0], 0.0, 0.0, box[3] - box[1], box[0], box[1]))
        m = times(m, matrix(self.styled(clip).get('transform', '')))
        for child in clip:
            if not isinstance(child.tag, str):
                continue
            goal, inner = child, times(m, matrix(self.styled(child).get('transform', '')))
            if name(child) == 'use':
                goal = self.target(self.link(child))
                if goal is None:
                    continue
                inner = times(times(inner, moved(length(child.get('x')), length(child.get('y')))), matrix(self.styled(goal).get('transform', '')))
            if name(goal) in ('path', 'rect', 'circle', 'ellipse', 'polygon', 'polyline'):
                out.extend(self._outline(goal, name(goal), inner) or [])
        return out

    def _rule(self, clip) -> bool:
        return any('evenodd' in (self.styled(c).get('clip-rule') or '') for c in clip if isinstance(c.tag, str)) \
            or 'evenodd' in (self.styled(clip).get('clip-rule') or '')

    def _box(self, node) -> Optional[tuple]:
        """The room of an element in its own measure."""
        kind = name(node)
        if kind == 'image':
            x, y = length(node.get('x')), length(node.get('y'))
            return x, y, x + length(node.get('width')), y + length(node.get('height'))
        outline = self._outline(node, kind, SAME) if kind in ('path', 'rect', 'circle', 'ellipse', 'polygon', 'polyline', 'line') else None
        if outline:
            return _tight(outline)
        boxes = [b for b in (self._box(c) for c in node if isinstance(c.tag, str)) if b] if kind in ('g', 'a') else []
        return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)) if boxes else None

    def _drawn(self, node, outline: list, place: Place):
        style, taken = place.style, self.taken
        box = extent(outline)
        if box is None or box[2] < 0 or box[3] < 0 or box[0] > taken.width or box[1] > taken.height:
            return
        fill, fill_o = self.paint(style.get('fill'), style, node, place, outline)
        stroke, line_o = self.paint(style.get('stroke'), style, node, place, outline)
        fill_o, line_o = fill_o * share(style.get('fill-opacity')), line_o * share(style.get('stroke-opacity'))
        sw = length(style.get('stroke-width'), 0) * growth(place.m)
        if isinstance(stroke, dict):
            stroke = stroke['s'][len(stroke['s']) // 2][1]
        if name(node) == 'line' or (fill and fill_o < 0.004):
            fill = None
        if line_o < 0.004 or sw <= 0:
            stroke = None
        dashes = numbers(style.get('stroke-dasharray'))
        dash = 'solid' if not dashes or not any(dashes) else 'dot' if dashes[0] <= 1.5 * max(0.1, length(style.get('stroke-width'))) else 'dash'
        cap = {'round': 'r', 'square': 's'}.get(style.get('stroke-linecap', ''), 'b')
        evenodd = style.get('fill-rule') == 'evenodd'
        if fill == 'pattern':
            goal = self.target(style.get('fill'))
            self._patterned(goal, outline, evenodd, place)
            fill = None
        parts = [(fill, stroke, fill_o)]
        if fill and stroke and abs(fill_o - line_o) > 0.01:
            parts = [(fill, None, fill_o), (None, stroke, line_o)]
        items = [taken.drawn(outline, f, s, sw if s else 0, evenodd=evenodd, dash=dash, cap=cap, nm=self._named(node),
                             o=round(o * place.o, 3) if o * place.o < 0.995 else None)
                 for f, s, o in ((f, s, o if f else line_o) for f, s, o in parts)]
        self.put([i for i in items if i], place)

    @staticmethod
    def _named(node) -> str:
        label = node.get('{http://www.inkscape.org/namespaces/inkscape}label') or ''
        return label[:40]

    def put(self, items: List[dict], place: Place):
        """Add them, cut by the outlines they stand in."""
        if not items or not place.clips:
            return self.taken.add(*items)
        from .common import around, is_box
        for item in items:
            box, cutting = around(dict(item, sw=0)), []
            for outline, evenodd in place.clips:
                edge = extent(outline)
                if edge is None:
                    return
                if not (is_box(outline, edge) and edge[0] <= box[0] + 1 and edge[1] <= box[1] + 1 and edge[2] >= box[2] - 1 and edge[3] >= box[3] - 1):
                    cutting.append((outline, evenodd))
            if not cutting:
                self.taken.add(item)
            elif not self._cropped(item, cutting):
                made = self.taken.bake([item], cutting, name=item.get('nm', ''))
                self.taken.add(made)

    def _cropped(self, item: dict, cutting) -> bool:
        """A picture cut by one upright box, or by one outline, keeps all of itself and shows a part."""
        from .common import is_box
        if item['t'] != 'image' or item.get('r') or len(cutting) != 1 or item.get('fx') or item.get('fy'):
            return False
        outline = cutting[0][0]
        edge = extent(outline)
        if not is_box(outline, edge):
            return False
        x, y, r, b = max(edge[0], item['x']), max(edge[1], item['y']), min(edge[2], item['x'] + item['w']), min(edge[3], item['y'] + item['h'])
        if r - x < 1 or b - y < 1:
            return True
        crop = item.get('crop') or [0, 0, 1, 1]
        w, h = item['w'], item['h']
        item['crop'] = [crop[0] + crop[2] * (x - item['x']) / w, crop[1] + crop[3] * (y - item['y']) / h, crop[2] * (r - x) / w, crop[3] * (b - y) / h]
        item.update(x=x, y=y, w=r - x, h=b - y)
        self.taken.add(item)
        return True

    def aside(self, work) -> List[dict]:
        """What `work` would add, not added."""
        kept, self.taken.items = self.taken.items, []
        try:
            work()
            return self.taken.items
        finally:
            self.taken.items = kept

    def masked(self, node, mask, place: Place):
        bare = replace(place, clips=())
        inside = replace(bare, style=dict(START), o=1.0, seen=place.seen + (mask,))
        if mask in place.seen:
            return
        if mask.get('maskContentUnits') == 'objectBoundingBox' and (box := self._box(node)):
            inside = replace(inside, m=times(inside.m, (box[2] - box[0], 0.0, 0.0, box[3] - box[1], box[0], box[1])))
        light = self.aside(lambda: self.children(mask, inside))
        items = self.aside(lambda: self._without(node, bare))
        soft = 'alpha' not in (self.styled(mask).get('mask-type') or '')
        if items:
            self.taken.add(self.taken.bake(items, place.clips, light, self._named(node), soft) if light else None)

    def _without(self, node, place: Place):
        """The element without its mask (its transform is already in the place)."""
        import copy
        twin = copy.copy(node)
        for key in ('mask', 'clip-path', 'transform', 'opacity'):
            twin.attrib.pop(key, None)
        said = {k: v for k, v in self._said(node.get('style')).items() if k not in ('mask', 'clip-path', 'transform', 'opacity')}
        twin.set('style', ';'.join(f'{k}:{v}' for k, v in said.items()))
        twin.attrib.pop('class', None)
        self.draw(twin, place)

    def _patterned(self, goal, outline, evenodd, place: Place):
        """A shape filled with a picture (as Canva and Figma write photos) or a repeated drawing."""
        if goal in place.seen:
            return
        box = extent(outline)
        source = goal
        while len(source) == 0 and (up := self.target(self.link(source))) is not None and up is not source:
            source = up
        w, h = length(goal.get('width'), 1), length(goal.get('height'), 1)
        own = goal.get('patternUnits') != 'userSpaceOnUse'
        inverse_box = self._own_box(outline, place.m)
        if inverse_box is None or w <= 0 or h <= 0:
            return
        bx, by, bw, bh = inverse_box
        x, y = length(goal.get('x'), 1), length(goal.get('y'), 1)
        if own:
            x, y, w, h = bx + x * bw, by + y * bh, w * bw, h * bh
        m = times(place.m, matrix(goal.get('patternTransform', '')))
        view = numbers(source.get('viewBox') or goal.get('viewBox'))
        items: List[dict] = []
        across, down = max(1, math.ceil((bx + bw - x) / w - 1e-6)), max(1, math.ceil((by + bh - y) / h - 1e-6))
        first_x, first_y = math.floor((bx - x) / w + 1e-6), math.floor((by - y) / h + 1e-6)
        if (across - first_x) * (down - first_y) > 900:
            self.left_out.add('a fine pattern')
            return
        for i in range(first_x, across):
            for j in range(first_y, down):
                step = times(m, moved(x + i * w, y + j * h))
                if len(view) == 4 and view[2] > 0 and view[3] > 0:
                    step = times(step, times((w / view[2], 0, 0, h / view[3], 0, 0), moved(-view[0], -view[1])))
                elif source.get('patternContentUnits') == 'objectBoundingBox':
                    step = times(step, (bw, 0, 0, bh, 0, 0))
                here = Place(step, dict(START, **self.kept(source)), 1.0, (), place.deep + 1, place.seen + (goal,))
                items.extend(self.aside(lambda here=here: self.children(source, here)))
                if len(items) > 4000:
                    self.left_out.add('a fine pattern')
                    return
        if len(items) == 1 and items[0]['t'] == 'image' and not items[0].get('r'):
            self.put(items, replace(place, clips=place.clips + ((outline, evenodd),)))
            return
        made = self.taken.bake(items, place.clips + ((outline, evenodd),)) if items and box else None
        if made and place.o < 0.995:
            made['o'] = place.o
        self.taken.add(made)

    @staticmethod
    def _own_box(outline, m: Matrix) -> Optional[tuple]:
        """(x, y, w, h) of an outline in the measure before `m`."""
        back = _back(m)
        box = _tight(through(back, outline)) if back else None
        return (box[0], box[1], box[2] - box[0], box[3] - box[1]) if box and box[2] > box[0] and box[3] > box[1] else None

    # ── Paint ───────────────────────────────────────────────────────────────

    def paint(self, value, style, node, place: Place, outline):
        """(colour, gradient, 'pattern' or None, how solid)"""
        value = (value or 'none').strip()
        if not value.startswith('url'):
            return colour(value, style.get('color', '#000000'))
        goal = self.target(value)
        if goal is None:
            rest = value.partition(')')[2].strip()
            return colour(rest, style.get('color', '#000000')) if rest else (None, 1.0)
        if name(goal) == 'pattern':
            return 'pattern', 1.0
        return self._gradient(goal, place.m, outline)

    def _chain(self, goal) -> list:
        out = []
        while goal is not None and goal not in out and len(out) < 12:
            out.append(goal)
            goal = self.target(self.link(goal))
        return out

    def _gradient(self, goal, m: Matrix, outline):
        chain = self._chain(goal)

        def said(key, default=None):
            return next((g.get(key) for g in chain if g.get(key) is not None), default)
        stops, seen = [], []
        for holder in chain:
            for stop in holder:
                if name(stop) == 'stop':
                    style = self.styled(stop)
                    where = share(style.get('offset'), 0.0)
                    tone, clear = colour(style.get('stop-color', '#000000'), style.get('color', '#000000'))
                    stops.append([max(where, stops[-1][0] if stops else 0.0), tone or '#ffffff'])
                    seen.append(clear * share(style.get('stop-opacity')) if tone else 0.0)
            if stops:
                break
        if not stops:
            return None, 1.0
        solid = max(seen)
        if len(stops) == 1 or solid <= 0:
            return stops[-1][1], solid
        fades = [[w, hexed(*[255 * s / solid] * 3)] for (w, _c), s in zip(stops, seen)] if min(seen) < 0.98 * solid else None
        box = _tight(outline)
        if not box or box[2] - box[0] <= 0 or box[3] - box[1] <= 0:
            return stops[0][1], solid
        own = self._own_box(outline, m)
        if said('gradientUnits', 'objectBoundingBox') == 'objectBoundingBox':
            if own is None:
                return stops[0][1], solid
            m = times(m, (own[2], 0.0, 0.0, own[3], own[0], own[1]))
        m = times(m, matrix(said('gradientTransform', '')))
        x, y, w, h = box[0], box[1], box[2] - box[0], box[3] - box[1]

        def paint(kind, turn, begin, end):
            return dict({'g': kind, 'a': turn, 's': _along(stops, begin, end)}, **({'v': _along(fades, begin, end)} if fades else {}))
        if name(goal) == 'radialGradient':
            cx, cy = at(m, length(said('cx', '50%'), 1), length(said('cy', '50%'), 1))
            reach = length(said('r', '50%'), 1) * growth(m)
            return paint('radial', 0, 0.0, reach / (math.hypot(w, h) / 2)), solid
        (x1, y1), (x2, y2) = at(m, length(said('x1', '0%'), 1), length(said('y1', '0%'), 1)), at(m, length(said('x2', '100%'), 1), length(said('y2', '0%'), 1))
        long = math.hypot(x2 - x1, y2 - y1)
        if long < 1e-6:
            return stops[-1][1], solid
        # Ours runs along a line through the middle, just as far as the corners reach (layout.gradient_line)
        angle = math.atan2(y2 - y1, x2 - x1)
        cos, sin = math.cos(angle), math.sin(angle)
        half = (abs(w * cos) + abs(h * sin)) / 2
        begin = (x1 - x - w / 2) * cos + (y1 - y - h / 2) * sin
        turn = _angle(math.degrees(angle))
        return paint('linear', turn, (begin + half) / (2 * half), (begin + long + half) / (2 * half)), solid

    # ── Pictures ────────────────────────────────────────────────────────────

    def _image(self, node, place: Place):
        link = self.link(node)
        found = re.match(r'\s*data:([\w/+.-]*)((?:;[^;,]*)*),', link)
        if not found:
            self.left_out.add('pictures that are linked, not inside the file')
            return
        body = link[found.end():]
        try:
            data = base64.b64decode(re.sub(r'\s+', '', unquote_to_bytes(body).decode('ascii', 'ignore')), validate=False) \
                if 'base64' in found.group(2) else unquote_to_bytes(body)
        except (binascii.Error, ValueError):
            return
        x, y, w, h = (length(node.get(k)) for k in ('x', 'y', 'width', 'height'))
        if 'svg' in found.group(1):
            if len(place.seen) > 3 or not data:
                return
            inner = tree(data)
            box = numbers(inner.get('viewBox')) or [0, 0, length(inner.get('width')) or 100, length(inner.get('height')) or 100]
            inner.set('viewBox', ' '.join(map(str, box)))
            reader = _Reader(self.taken, inner)
            reader.children(inner, replace(place, m=times(place.m, self._fitted(inner, x, y, w or box[2], h or box[3])),
                                           style=dict(START, **reader.kept(inner)), seen=place.seen + (node,)))
            return
        try:
            data = usable(data)
        except Unreadable:
            self.left_out.add('a picture that is broken')
            return
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            pw, ph = image.size
        w, h = w or pw, h or ph
        crop = None
        fit = node.get('preserveAspectRatio') or 'xMidYMid meet'
        if 'none' not in fit and pw and ph:
            if 'slice' in fit:
                sx, sy = min(1.0, (w / h) / (pw / ph)), min(1.0, (pw / ph) / (w / h))
                crop = [(1 - sx) / 2, (1 - sy) / 2, sx, sy]
            else:
                k = min(w / pw, h / ph)
                x, y, w, h = x + (w - pw * k) / 2, y + (h - ph * k) / 2, pw * k, ph * k
        spot = placed(place.m, w, h, x, y)
        if spot is None:
            return
        item = dict({'t': 'image', 'src': self.taken.picture(data), 'ar': round(pw / ph, 5)}, **spot)
        if crop:
            item['crop'] = crop
        if place.o < 0.995:
            item['o'] = round(place.o, 3)
        self.put([item], place)

    # ── Words ───────────────────────────────────────────────────────────────

    def _kept_for(self, what: str, node, place: Place):
        """A box named "qr-place", "signatures-place" or "logo-place" becomes the checking code, the row of those
        who sign, or the university's logo. Its colour is the paper of the code; `data-ink` the colour of the names;
        `data-ground="dark"` asks for the logo with light letters."""
        edge = extent(self._outline(node, 'rect', place.m))
        if edge is None:
            return
        x, y, w, h = edge[0], edge[1], edge[2] - edge[0], edge[3] - edge[1]
        if what == 'qr':
            paper, _clear = colour(place.style.get('fill') or '') if not (place.style.get('fill') or '').startswith('url') else (None, 1)
            light = paper and sum(int(paper[n:n + 2], 16) * k for n, k in ((1, 0.299), (3, 0.587), (5, 0.114))) > 214
            side = max(min(w, h), LEAST_CODE)
            self.taken.add({'t': 'qr', 'nm': 'QR code', 'x': x + (w - side) / 2, 'y': y + (h - side) / 2, 'w': side, 'h': side,
                            'fg': '#000000', 'bg': paper if light else '#ffffff', 'pad': 4})
        elif what == 'logo':
            wide = min(w, h * LOGO)
            self.taken.add({'t': 'image', 'nm': 'Logo', 'src': 'logo-light' if node.get('data-ground') == 'dark' else 'logo',
                            'x': x + (w - wide) / 2, 'y': y + (h - wide / LOGO) / 2, 'w': wide, 'h': wide / LOGO})
        else:
            ink = colour(node.get('data-ink') or '#1f2430')[0] or '#1f2430'
            self.taken.add({'t': 'signs', 'nm': 'Signatures', 'x': x, 'y': y, 'w': w, 'h': h, 'n': 0, 'al': 'c', 'c': ink, 'c2': ink,
                            'line': ink, 'size': 10.5, 'size2': 8, 'gap': 18})

    @staticmethod
    def _roomy(item: dict, room: float) -> None:
        """`data-room`: how wide the words may become, from where they begin, or to both sides of their middle."""
        more = room - item['w']
        if more > 0 and not item.get('r'):
            item['x'] -= {'c': more / 2, 'r': more}.get(item['al'], 0)
            item['w'] = room

    def _text(self, node, place: Place):
        from . import lines
        rows: List[lines.Line] = []
        state = {'x': 0.0, 'y': 0.0, 'new': True}
        k, turn = growth(place.m), math.degrees(math.atan2(place.m[1], place.m[0]))
        if place.m[0] * place.m[3] - place.m[1] * place.m[2] <= 0:
            self.left_out.add('mirrored words')
            return
        from ..fonts import NAMES, font
        solid = True

        def say(text, style, o):
            nonlocal solid
            text = re.sub(r'\s+', ' ', text)
            if not text.strip() and (state['new'] or not text):
                return
            size = length(style.get('font-size'), 16, 16) * k
            if not 3 <= size <= 400:
                return
            family = (style.get('font-family') or '').split(',')[0].strip(' \'"')
            weight = (style.get('font-weight') or '').strip()
            heavy = weight in ('bold', 'bolder') or (weight.isdigit() and int(weight) >= 600) or bool(HEAVY.search(family))
            tone, clear = self.paint(style.get('fill'), style, node, place, [('M', (0, 0)), ('L', (100, 0)), ('L', (100, 40)), ('L', (0, 40)), ('Z', ())])
            if isinstance(tone, dict):
                tone = tone['s'][0][1]
            edge, _clear = colour(style.get('stroke', 'none')) if not (style.get('stroke') or '').startswith('url') else (None, 1)
            wide = length(style.get('stroke-width')) * k
            line = (edge, max(0.2, wide), not tone) if edge and wide > 0 else None
            if (not tone or tone == 'pattern') and not line:
                return
            clear *= share(style.get('fill-opacity')) * o
            look = lines.Look(plain(family), tone or edge, round(size, 2), heavy, (style.get('font-style') or '') in ('italic', 'oblique'),
                              round(clear, 3), line, 'underline' in (style.get('text-decoration') or ''))
            spacing = length(style.get('letter-spacing'), 0, size / k) * k / size
            u, v = lines.frame(turn, *at(place.m, state['x'], state['y']))
            key, bold, _same = self.taken.font(family, heavy)
            long = lines.width(text, font(key) if key in NAMES else font('noto'), bold, spacing) * size
            anchor = {'middle': 'c', 'end': 'r'}.get(style.get('text-anchor', ''), 'l')
            last = rows[-1] if rows else None
            if last and not state['new'] and replace(last.look, heavy=False) == replace(look, heavy=False):
                last.pieces.append((text, heavy and not last.look.heavy))
                last.right += long
                if anchor == 'c':
                    last.left, last.right = last.left - long / 2, last.right - long / 2
                elif anchor == 'r':
                    last.left, last.right = last.left - long, last.right - long
            else:
                left = u - (long / 2 if anchor == 'c' else long if anchor == 'r' else 0)
                rows.append(lines.Line(0, round(turn, 1), v, left, left + long, look, [(text.lstrip(), False)], '' if anchor == 'l' else anchor, spacing, False))
            state['new'] = False
            back = long / k
            state['x'] += back if anchor == 'l' else 0

        def walk(holder, style, o):
            v = {key: [length(n, 0, length(style.get('font-size'), 16, 16)) for n in re.split(r'[\s,]+', holder.get(key).strip())][:1]
                 for key in ('x', 'y', 'dx', 'dy') if (holder.get(key) or '').strip()}
            if 'x' in v or 'y' in v or v.get('dy', [0])[0]:
                state['new'] = True
            state['x'] = v['x'][0] if 'x' in v else state['x']
            state['y'] = v['y'][0] if 'y' in v else state['y']
            state['x'] += v.get('dx', [0])[0]
            state['y'] += v.get('dy', [0])[0]
            if holder.text:
                say(holder.text, style, o)
            for child in holder:
                if not isinstance(child.tag, str):
                    continue
                kind = name(child)
                said = self.styled(child)
                if kind in ('tspan', 'a', 'textPath') and said.get('display') != 'none':
                    if kind == 'textPath':
                        self.left_out.add('the bend of words on a curve')
                    walk(child, dict(style, **{k_: v_ for k_, v_ in said.items() if k_ in KEPT and v_ != 'inherit'}), o * share(said.get('opacity')))
                if child.tail:
                    say(child.tail, style, o)
        walk(node, place.style, place.o)
        for row in rows:
            while row.pieces and not row.pieces[-1][0].strip():
                row.pieces.pop()
            if row.pieces:
                row.pieces[-1] = (row.pieces[-1][0].rstrip(), row.pieces[-1][1])
        items = [i for _n, i in lines.paragraphs(self.taken, [r for r in rows if r.text.strip()])]
        if node.get('data-room'):
            for item in items:
                self._roomy(item, length(node.get('data-room')) * k)
        self.taken.add(*items)


def _tight(outline) -> Optional[tuple]:
    from ..svgpath import bounds
    if not outline:
        return None
    box = bounds(' '.join(c + ' ' + ' '.join(f'{n:.5f}' for n in v) for c, v in outline))
    return box if all(math.isfinite(n) for n in box) else None


def _back(m: Matrix) -> Optional[Matrix]:
    a, b, c, d, e, f = m
    whole = a * d - b * c
    if abs(whole) < 1e-12:
        return None
    return d / whole, -b / whole, -c / whole, a / whole, (c * f - d * e) / whole, (b * e - a * f) / whole


def _along(stops: list, begin: float, end: float) -> list:
    """Stops from 0 to 1 of the file's line, on ours, where that line runs from `begin` to `end`."""
    spots = [(begin + w * (end - begin), c) for w, c in stops]

    def tone(where):
        if where <= spots[0][0]:
            return spots[0][1]
        for (a, one), (b, two) in zip(spots, spots[1:]):
            if where <= b:
                return mixed(one, two, (where - a) / (b - a)) if b > a else two
        return spots[-1][1]
    out = [[0.0, tone(0.0)]] + [[round(w, 4), c] for w, c in spots if 0.001 < w < 0.999] + [[1.0, tone(1.0)]]
    return out[:7] + out[-1:] if len(out) > 8 else out


def _angle(degrees: float) -> float:
    return round(degrees % 360, 2)

