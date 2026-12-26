"""
certstudio/importing/pptx.py — one slide of a PowerPoint file as a design.

Canva, PowerPoint, Google Slides and Keynote all write this format, and it keeps
words as words, so it brings over the most. A slide takes its background, colours,
fonts and places from its layout, its master and the theme; all four are read.
Only the file itself is opened: links to other files are left alone.
"""
import io
import math
import posixpath
import re
import zipfile
from typing import Dict, List, Optional, Tuple

from .. import fonts
from ..document import MAX_TEXT
from . import lines
from .common import SAME, Matrix, Taken, Unreadable, at, extent, growth, hexed, is_box, met, mixed, moved, placed, rgb, through, times, turned, usable
from .faces import HEAVY, plain
from .presets import Pen, outlines

A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
MC = '{http://schemas.openxmlformats.org/markup-compatibility/2006}'
SVG = '{http://schemas.microsoft.com/office/drawing/2016/SVG/main}svgBlip'
STRICT = (('http://purl.oclc.org/ooxml/drawingml/main', A[1:-1]), ('http://purl.oclc.org/ooxml/presentationml/main', P[1:-1]),
          ('http://purl.oclc.org/ooxml/officeDocument/relationships', R[1:-1]))
POINT = 12700
MOST_FILES, MOST_BYTES, MOST_XML = 4000, 300_000_000, 30_000_000
ENDS = {'triangle': 'arrow', 'stealth': 'arrow', 'arrow': 'arrow', 'oval': 'dot', 'diamond': 'diamond'}
TITLES = {'ctrTitle': 'title', 'title': 'title', 'subTitle': 'body', 'body': 'body', 'obj': 'body', None: 'body'}
PRESET_COLOURS = {'black': '000000', 'white': 'ffffff', 'red': 'ff0000', 'green': '008000', 'blue': '0000ff', 'yellow': 'ffff00',
                  'gray': '808080', 'grey': '808080', 'ltGray': 'd3d3d3', 'dkGray': 'a9a9a9', 'gold': 'ffd700', 'orange': 'ffa500', 'navy': '000080'}


def pages_of(data: bytes) -> int:
    return len(_Package(data).slides())


def read(data: bytes, number: int = 1, own_fonts=None) -> Taken:
    package = _Package(data)
    slides = package.slides()
    if not slides:
        raise Unreadable("This presentation has no slide in it.")
    if not 1 <= number <= len(slides):
        raise Unreadable(f"This presentation has {len(slides)} slide{'s' if len(slides) != 1 else ''}.")
    size = package.main.find(f'{P}sldSz')
    wide, high = (_whole(size.get('cx'), 12192000), _whole(size.get('cy'), 6858000)) if size is not None else (12192000, 6858000)
    taken = Taken(wide / POINT, high / POINT, own_fonts)
    taken.number, taken.pages, taken.letters = number, len(slides), False
    _Slide(taken, package, slides[number - 1], wide / POINT, high / POINT).all()
    return taken


def _whole(value, default: int = 0) -> int:
    try:
        return max(-10 ** 10, min(10 ** 10, int(float(value))))
    except (TypeError, ValueError, OverflowError):
        return default


class _Package:
    """The files inside the file, with limits on how many and how large."""

    def __init__(self, data: bytes):
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
            rows = self.zip.infolist()
        except (zipfile.BadZipFile, ValueError, OSError):
            raise Unreadable("This presentation can't be read. Save it again as .pptx.")
        if len(rows) > MOST_FILES or sum(r.file_size for r in rows) > MOST_BYTES:
            raise Unreadable("This presentation is too large to be opened. Save the certificate's slide on its own.")
        self.names = {r.filename.lower(): r for r in rows}
        self._trees: Dict[str, object] = {}
        found = [target for kind, target in self.links('').values() if kind.endswith('/officeDocument')]
        self.where = found[0] if found else 'ppt/presentation.xml'
        self.main = self.tree(self.where)
        if self.main is None or self.main.tag != f'{P}presentation':
            raise Unreadable("This isn't a presentation.")

    def bytes(self, name: str, most: int = 60_000_000) -> Optional[bytes]:
        row = self.names.get(name.lower())
        if row is None or row.file_size > most:
            return None
        try:
            with self.zip.open(row) as f:
                data = f.read(most + 1)
        except (zipfile.BadZipFile, RuntimeError, OSError, EOFError, NotImplementedError, ValueError):
            raise Unreadable("This presentation is locked or broken. Save it again without a password.")
        except Exception as error:                           # zlib.error and others of a broken file
            raise Unreadable("This presentation is broken. Save it again as .pptx.") from error
        return data if len(data) <= most else None

    def tree(self, name: str):
        if name not in self._trees:
            from lxml import etree
            data = self.bytes(name, MOST_XML)
            tree = None
            if data is not None:
                if b'<!DOCTYPE' in data[:2000] or b'<!ENTITY' in data[:5000]:
                    raise Unreadable("This presentation holds something it shouldn't. Save it again as .pptx.")
                for strict, usual in STRICT:
                    data = data.replace(strict.encode(), usual.encode())
                try:
                    tree = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False,
                                                                 remove_comments=True, remove_pis=True))
                except (etree.XMLSyntaxError, ValueError):
                    raise Unreadable("This presentation is broken. Save it again as .pptx.")
            self._trees[name] = tree
        return self._trees[name]

    def links(self, name: str) -> Dict[str, Tuple[str, str]]:
        """{id: (kind, file inside the package)} of one part."""
        folder, leaf = posixpath.split(name)
        tree = self.tree(posixpath.join(folder, '_rels', leaf + '.rels'))
        out = {}
        for row in tree if tree is not None else ():
            if isinstance(row.tag, str) and row.get('TargetMode') != 'External' and row.get('Id'):
                goal = row.get('Target') or ''
                out[row.get('Id')] = (row.get('Type') or '', posixpath.normpath(goal.lstrip('/') if goal.startswith('/') else posixpath.join(folder, goal)))
        return out

    def slides(self) -> List[str]:
        links, listed = self.links(self.where), self.main.find(f'{P}sldIdLst')
        out = [links[i.get(f'{R}id')][1] for i in (listed if listed is not None else ()) if i.get(f'{R}id') in links]
        return [name for name in out if name.lower() in self.names]


class _Sheet:
    """One part (slide, layout, master) with what it points to."""

    def __init__(self, package: _Package, name: str):
        self.package, self.name = package, name
        self.tree, self.links = package.tree(name), package.links(name)

    def next(self, kind: str) -> Optional[str]:
        return next((goal for what, goal in self.links.values() if what.endswith('/' + kind)), None)

    def holders(self) -> list:
        """The shapes that stand for a kind of content: [(type, number, shape)]"""
        out = []
        for shape in self.tree.iter(f'{P}sp', f'{P}pic') if self.tree is not None else ():
            ph = shape.find(f'*/{P}nvPr/{P}ph')
            if ph is not None:
                out.append((ph.get('type'), ph.get('idx') or '0', shape))
        return out


class _Slide:
    def __init__(self, taken: Taken, package: _Package, name: str, wide: float, high: float):
        self.taken, self.package, self.wide, self.high = taken, package, wide, high
        self.slide = _Sheet(package, name)
        if self.slide.tree is None:
            raise Unreadable("This slide can't be read.")
        layout = self.slide.next('slideLayout')
        self.layout = _Sheet(package, layout) if layout else None
        master = self.layout.next('slideMaster') if self.layout else None
        self.master = _Sheet(package, master) if master else None
        sheets = [self.slide, self.layout, self.master]
        self.sheets = [s for s in sheets if s is not None and s.tree is not None]
        theme = self.master.next('theme') if self.master else None
        self.theme = package.tree(theme) if theme else None
        self.theme_sheet = _Sheet(package, theme) if theme and self.theme is not None else None
        self.palette = self._palette()
        self.faces = {}
        for key in ('major', 'minor'):
            face = self.theme.find(f'.//{A}{key}Font/{A}latin') if self.theme is not None else None
            self.faces[key] = face.get('typeface') or '' if face is not None else ''
        self.left_out, self.count, self.more = set(), 0, {}          # more: what a look also has that `Look` doesn't

    # ── From back to front ──────────────────────────────────────────────────

    def all(self):
        self._background()
        slide, layout, master = self.slide, self.layout, self.master
        shown = slide.tree.get('showMasterSp', '1') not in ('0', 'false')
        if shown and layout is not None and layout.tree is not None:
            if master is not None and master.tree is not None and layout.tree.get('showMasterSp', '1') not in ('0', 'false'):
                self._tree(master, True)
            self._tree(layout, True)
        self._tree(slide, False)
        if self.left_out:
            self.taken.note(f"Not taken over from this file: {', '.join(sorted(self.left_out))}.")

    def _tree(self, sheet: _Sheet, behind: bool):
        tree = sheet.tree.find(f'{P}cSld/{P}spTree')
        if tree is not None:
            self._children(tree, sheet, self.taken.base, behind, None, None)

    def _children(self, tree, sheet, m: Matrix, behind: bool, group_fill, group):
        for node in tree:
            if not isinstance(node.tag, str):
                continue
            self.count += 1
            if self.count > 20_000:
                raise Unreadable("This slide has more parts than can be opened. Bring it as a PDF or a picture.")
            before = len(self.taken.items)
            if node.tag == f'{MC}AlternateContent':
                other = node.find(f'{MC}Fallback')
                other = other if other is not None and len(other) else node.find(f'{MC}Choice')
                if other is not None:
                    self._children(other, sheet, m, behind, group_fill, group)
                continue
            hidden = node.find(f'*/{P}cNvPr')
            if hidden is not None and hidden.get('hidden') in ('1', 'true'):
                continue
            if behind and node.find(f'*/{P}nvPr/{P}ph') is not None:
                continue                                     # only says where a slide's words go
            kind = node.tag[len(P):] if node.tag.startswith(P) else ''
            if kind == 'grpSp':
                inside = self._group(node, m)
                if inside:
                    fill = node.find(f'{P}grpSpPr')
                    self._children(node, sheet, inside, behind, fill if fill is not None else group_fill, group or f'g{self.count}')
                    if group is None:
                        self._together(before, f'g{self.count}')
            elif kind == 'sp':
                self._shape(node, sheet, m, group_fill)
            elif kind == 'cxnSp':
                self._shape(node, sheet, m, group_fill)
            elif kind == 'pic':
                self._picture(node, sheet, m)
            elif kind == 'graphicFrame':
                self.left_out.add('tables and charts' if node.find(f'.//{A}tbl') is not None or 'chart' in str(
                    getattr(node.find(f'.//{A}graphicData'), 'attrib', {})) else 'a SmartArt drawing or an object of another program')

    def _together(self, before: int, name: str):
        made = self.taken.items[before:]
        if 1 < len(made) <= 60:
            for item in made:
                item.setdefault('g', name)

    # ── Places ──────────────────────────────────────────────────────────────

    @staticmethod
    def _frame(xfrm) -> Optional[Tuple[float, float, float, float, Matrix]]:
        """(x, y, w, h, the turn and mirroring round its middle)"""
        off, ext = (xfrm.find(f'{A}off'), xfrm.find(f'{A}ext')) if xfrm is not None else (None, None)
        if off is None or ext is None:
            return None
        x, y, w, h = (_whole(v) / POINT for v in (off.get('x'), off.get('y'), ext.get('cx'), ext.get('cy')))
        m = SAME
        if xfrm.get('flipH') in ('1', 'true'):
            m = times((-1, 0, 0, 1, 2 * x + w, 0), m)
        if xfrm.get('flipV') in ('1', 'true'):
            m = times((1, 0, 0, -1, 0, 2 * y + h), m)
        turn = _whole(xfrm.get('rot')) / 60000
        return x, y, w, h, times(turned(turn, x + w / 2, y + h / 2), m) if turn else m

    def _group(self, node, m: Matrix) -> Optional[Matrix]:
        xfrm = node.find(f'{P}grpSpPr/{A}xfrm')
        frame = self._frame(xfrm)
        if frame is None:
            return m
        x, y, w, h, turn = frame
        off, ext = xfrm.find(f'{A}chOff'), xfrm.find(f'{A}chExt')
        if off is None or ext is None:
            return times(m, turn)
        cx, cy, cw, ch = (_whole(v) / POINT for v in (off.get('x'), off.get('y'), ext.get('cx'), ext.get('cy')))
        sx, sy = w / cw if cw else 1.0, h / ch if ch else 1.0
        if not sx or not sy:
            return None
        return times(times(m, turn), times((sx, 0, 0, sy, x, y), moved(-cx, -cy)))

    def _like(self, node, sheet: _Sheet) -> list:
        """The shape itself, then those it takes after in the layout and the master."""
        ph = node.find(f'*/{P}nvPr/{P}ph')
        out = [node]
        if ph is None or sheet is not self.slide:
            return out
        kind, number = ph.get('type'), ph.get('idx') or '0'
        if self.layout is not None:
            rows = self.layout.holders()
            found = next((s for t, n, s in rows if n == number and (ph.get('idx') or t == kind)), None)
            if found is None:
                found = next((s for t, _n, s in rows if TITLES.get(t, t) == TITLES.get(kind, kind)), None)
            if found is not None:
                out.append(found)
                kind = found.find(f'*/{P}nvPr/{P}ph').get('type') or kind
        if self.master is not None:
            found = next((s for t, _n, s in self.master.holders() if TITLES.get(t, t) == TITLES.get(kind, kind)), None)
            if found is not None:
                out.append(found)
        return out

    # ── Colours ─────────────────────────────────────────────────────────────

    def _palette(self) -> Dict[str, str]:
        out = {'dk1': '#000000', 'lt1': '#ffffff', 'dk2': '#1f2937', 'lt2': '#eeeeee'}
        scheme = self.theme.find(f'.//{A}clrScheme') if self.theme is not None else None
        for row in scheme if scheme is not None else ():
            if isinstance(row.tag, str) and len(row):
                out[row.tag[len(A):]] = self._colour(row, {})[0] or '#000000'
        named = {'bg1': 'lt1', 'tx1': 'dk1', 'bg2': 'lt2', 'tx2': 'dk2'}
        for sheet in (self.master, self.layout, self.slide):
            if sheet is None or sheet.tree is None:
                continue
            for told in (sheet.tree.find(f'{P}clrMap'), sheet.tree.find(f'{P}clrMapOvr/{A}overrideClrMapping')):
                if told is not None:
                    named.update({k: v for k, v in told.attrib.items()})
        out.update({k: out.get(v, '#000000') for k, v in named.items()})
        return out

    def _colour(self, holder, palette=None, own: Optional[str] = None) -> Tuple[Optional[str], float]:
        """('#rrggbb', how solid) of the colour inside an element."""
        node = next((n for n in holder if isinstance(n.tag, str) and n.tag.endswith('Clr')), None) if holder is not None else None
        if node is None:
            return None, 1.0
        kind, value, palette = node.tag[len(A):], node.get('val') or '', self.palette if palette is None else palette
        if kind == 'srgbClr':
            tone = '#' + value.lower() if re.fullmatch(r'[0-9a-fA-F]{6}', value) else '#000000'
        elif kind == 'sysClr':
            last = node.get('lastClr') or ''
            tone = '#' + last.lower() if re.fullmatch(r'[0-9a-fA-F]{6}', last) else '#ffffff' if value == 'window' else '#000000'
        elif kind == 'schemeClr':
            tone = own if value == 'phClr' and own else palette.get(value, '#000000')
        elif kind == 'prstClr':
            tone = '#' + PRESET_COLOURS.get(value, '000000')
        elif kind == 'scrgbClr':
            tone = hexed(*(255 * _light(_part(node.get(c), 0)) for c in 'rgb'))
        elif kind == 'hslClr':
            import colorsys
            tone = hexed(*(255 * c for c in colorsys.hls_to_rgb(_whole(node.get('hue')) / 21600000 % 1, _part(node.get('lum'), 0), _part(node.get('sat'), 0))))
        else:
            tone = '#000000'
        solid = 1.0
        for change in node:
            if isinstance(change.tag, str):
                name, part = change.tag[len(A):], _part(change.get('val'), 1)
                if name == 'alpha':
                    solid = part
                else:
                    tone = _changed(tone, name, part)
        return tone, min(1.0, max(0.0, solid))

    def _paint(self, holder, m: Matrix, sheet, group_fill=None, own=None):
        """(paint | None | ('picture', element), how solid) for a fill in `holder`; False when it holds none."""
        for node in holder if holder is not None else ():
            kind = node.tag[len(A):] if isinstance(node.tag, str) and node.tag.startswith(A) else ''
            if kind == 'noFill':
                return None, 1.0
            if kind == 'solidFill':
                return self._colour(node, own=own)
            if kind == 'gradFill':
                return self._gradient(node, m, own)
            if kind == 'blipFill':
                return ('picture', node), 1.0
            if kind == 'pattFill':
                one, two = self._colour(node.find(f'{A}fgClr'), own=own)[0], self._colour(node.find(f'{A}bgClr'), own=own)[0]
                return mixed(two or '#ffffff', one or '#000000', 0.3), 1.0
            if kind == 'grpFill':
                found = self._paint(group_fill, m, sheet) if group_fill is not None else False
                return found or (None, 1.0)
        return False

    def _gradient(self, node, m: Matrix, own):
        stops = []
        for stop in node.findall(f'{A}gsLst/{A}gs'):
            tone, solid = self._colour(stop, own=own)
            if tone:
                stops.append((min(1.0, max(0.0, _part(stop.get('pos'), 0))), tone, solid))
        if not stops:
            return None, 1.0
        stops.sort(key=lambda s: s[0])
        whole = max(s for _w, _c, s in stops)
        if whole <= 0:
            return None, 1.0
        if len(stops) == 1:
            return stops[0][1], whole
        if len(stops) > 8:
            stops = [stops[round(n * (len(stops) - 1) / 7)] for n in range(8)]
        made = {'s': [[w, c] for w, c, _s in stops]}
        if min(s for _w, _c, s in stops) < 0.98 * whole:
            made['v'] = [[w, hexed(*[255 * s / whole] * 3)] for w, _c, s in stops]
        if node.find(f'{A}path') is not None:
            return dict(made, g='radial', a=0), whole
        lin = node.find(f'{A}lin')
        angle = math.radians(_whole(lin.get('ang')) / 60000 if lin is not None else 0)
        x, y = m[0] * math.cos(angle) + m[2] * math.sin(angle), m[1] * math.cos(angle) + m[3] * math.sin(angle)
        return dict(made, g='linear', a=round(math.degrees(math.atan2(y, x)) % 360, 2)), whole

    def _styled(self, style, ref: str, listed: str):
        """(element of the theme, its colour) that a shape's style asks for."""
        row = style.find(f'{A}{ref}') if style is not None else None
        number = _whole(row.get('idx')) if row is not None else 0
        if not number or self.theme is None:
            return None, None
        if number > 1000:
            number, listed = number - 1000, 'bgFillStyleLst'
        rows = self.theme.find(f'.//{A}fmtScheme/{A}{listed}')
        rows = [r for r in rows if isinstance(r.tag, str)] if rows is not None else []
        return rows[min(number, len(rows)) - 1] if rows else None, self._colour(row)[0]

    # ── Background ──────────────────────────────────────────────────────────

    def _background(self):
        for sheet in self.sheets:
            node = sheet.tree.find(f'{P}cSld/{P}bg')
            if node is None:
                continue
            told, ref, own = node.find(f'{P}bgPr'), node.find(f'{P}bgRef'), None
            if told is None and ref is not None:
                own, number = self._colour(ref)[0], _whole(ref.get('idx'))
                rows = self.theme.find(f'.//{A}fmtScheme/{A}{"bgFillStyleLst" if number > 1000 else "fillStyleLst"}') if self.theme is not None else None
                rows = [r for r in rows if isinstance(r.tag, str)] if rows is not None else []
                if rows and number % 1000:
                    told, sheet = [rows[min(number % 1000, len(rows)) - 1]], self.theme_sheet
            found = self._paint(told, self.taken.base, sheet, own=own)
            if not found or found[0] is None:
                self.taken.bg = own or self.taken.bg
                return
            paint, solid = found
            if isinstance(paint, tuple):
                self._put_picture(paint[1], sheet, self.taken.base, self.wide, self.high, [], solid)
            else:
                self.taken.bg = met(paint)
            return

    # ── Shapes ──────────────────────────────────────────────────────────────

    def _outlines(self, props, w: float, h: float):
        """[(outline, filled, lined, shade)] of a shape in its own box."""
        for node in props:
            shape = node.find(f'{A}custGeom')
            if shape is not None:
                return _drawn(shape, w, h)
            shape = node.find(f'{A}prstGeom')
            if shape is not None:
                told = {g.get('name'): _whole((g.get('fmla') or '').replace('val', '').strip()) for g in shape.findall(f'{A}avLst/{A}gd') if g.get('name')}
                found = outlines(shape.get('prst') or 'rect', w, h, told)
                if found is None:
                    self.left_out.add('a special shape (a plain box is in its place)')
                    found = outlines('rect', w, h, {})
                return found
        return outlines('rect', w, h, {})

    def _line(self, props, style, own_m):
        """(colour, width, dash, cap, start, end, how solid) of a shape's line."""
        nodes = [n for n in (p.find(f'{A}ln') for p in props) if n is not None]
        from_theme, tone = self._styled(style, 'lnRef', 'lnStyleLst')
        if from_theme is not None:
            nodes.append(from_theme)
        paint = next((found for found in (self._paint(n, own_m, None, own=tone) for n in nodes) if found), None)
        if not paint or paint[0] is None or isinstance(paint[0], tuple):
            return None
        colour, solid = paint
        if isinstance(colour, dict):
            colour = colour['s'][len(colour['s']) // 2][1]
        width = next((_whole(n.get('w')) for n in nodes if n.get('w')), 9525) / POINT
        dash = next((d.get('val') for d in (n.find(f'{A}prstDash') for n in nodes) if d is not None), 'solid')
        cap = {'rnd': 'r', 'sq': 's'}.get(next((n.get('cap') for n in nodes if n.get('cap')), ''), 'b')
        ends = [next((ENDS.get(e.get('type'), 'none') for e in (n.find(f'{A}{end}') for n in nodes) if e is not None), 'none') for end in ('headEnd', 'tailEnd')]
        if dash == 'solid' and (own := next((d for d in (n.find(f'{A}custDash/{A}ds') for n in nodes) if d is not None), None)) is not None:
            dash = 'dot' if _part(own.get('d'), 1) <= 1.2 else 'dash'
        kind = 'solid' if dash == 'solid' else 'dot' if dash in ('dot', 'sysDot') else 'dash'
        return colour, max(0.1, width * growth(self.taken.base)), kind, cap, ends[0], ends[1], solid

    def _shape(self, node, sheet, m: Matrix, group_fill):
        like = self._like(node, sheet)
        props = [p for p in (n.find(f'{P}spPr') for n in like) if p is not None]
        frame = next((f for f in (self._frame(p.find(f'{A}xfrm')) for p in props) if f), None)
        if frame is None:
            return
        x, y, w, h, turn = frame
        body = node.find(f'{P}txBody')
        worded = body is not None and any((t.text or '').strip() for t in body.iter(f'{A}t'))
        place = node.find(f'*/{P}nvPr/{P}ph')
        if place is not None and (not worded or place.get('type') in ('sldNum', 'dt')):
            return                                           # an empty place ("Click to add title"), a slide's number or today's date
        here = times(times(m, turn), moved(x, y))
        style = node.find(f'{P}style')
        line = self._line(props, style, here)
        fill = next((found for found in (self._paint(p, here, sheet, group_fill) for p in props) if found), None)
        if fill is None and node.tag != f'{P}cxnSp':
            theme_fill, tone = self._styled(style, 'fillRef', 'fillStyleLst')
            if theme_fill is not None:
                fill = self._paint([theme_fill], here, sheet, own=tone) or None
        paint, solid = fill or (None, 1.0)
        if any(p.find(f'{A}effectLst/{A}outerShdw') is not None or p.find(f'{A}effectLst/{A}glow') is not None for p in props[:1]) and paint:
            self.left_out.add('shadows and glows')
        if (paint or line) and (w > 0 or h > 0):
            self._parts(node, sheet, here, w, h, self._outlines(props, w, h), paint, solid, line)
        if worded and w >= 0 and h >= 0:
            self._words(node, sheet, like, body, here, w, h, self._room(props, w, h))

    def _parts(self, node, sheet, here, w, h, parts, paint, solid, line):
        named = node.find(f'*/{P}cNvPr')
        name = (named.get('name') or '')[:40] if named is not None and not re.match(r'(Freeform|Shape|Rectangle|Oval|AutoShape|Google Shape)', named.get('name') or '') else ''
        if isinstance(paint, tuple):
            cuts = [through(here, outline) for outline, filled, _l, _s in parts if filled]
            self._put_picture(paint[1], sheet, here, w, h, cuts, solid, name, line)
            paint = None
            if line and len(cuts) == 1 and self._lined:
                return
        for outline, filled, lined, shade in parts:
            tone = paint if filled else None
            if tone and shade:
                tone = _shaded(tone, shade)
            edge = line if lined else None
            spots = through(here, outline)
            runs = [(tone, edge, solid)] if not (tone and edge and abs(solid - edge[6]) > 0.01) else [(tone, None, solid), (None, edge, edge[6])]
            for colour, stroke, o in runs:
                o = o if colour else stroke[6] if stroke else 1
                if o < 0.004:
                    continue
                item = self.taken.drawn(spots, colour, stroke[0] if stroke else None, stroke[1] if stroke else 0, dash=stroke[2] if stroke else 'solid',
                                        cap=stroke[3] if stroke else 'b', nm=name, o=round(o, 3) if o < 0.995 else None)
                if item and item['t'] == 'line' and stroke:
                    item.update(a=stroke[4], b=stroke[5])
                self.taken.add(item)

    # ── Pictures ────────────────────────────────────────────────────────────

    def _picture(self, node, sheet, m: Matrix):
        like = self._like(node, sheet)
        props = [p for p in (n.find(f'{P}spPr') for n in like) if p is not None]
        frame = next((f for f in (self._frame(p.find(f'{A}xfrm')) for p in props) if f), None)
        fill = node.find(f'{P}blipFill')
        if frame is None or fill is None or frame[2] <= 0 or frame[3] <= 0:
            return
        x, y, w, h, turn = frame
        here = times(times(m, turn), moved(x, y))
        parts = self._outlines(props, w, h)
        name = node.find(f'*/{P}cNvPr')
        name = (name.get('name') or '')[:40] if name is not None and not re.match(r'(Picture|Image|Google Shape)', name.get('name') or '') else ''
        line = self._line(props, node.find(f'{P}style'), here)
        cuts = [through(here, outline) for outline, filled, _l, _s in parts if filled]
        behind = next((found for found in (self._paint(p, here, sheet) for p in props) if found), None)
        if behind and behind[0] and not isinstance(behind[0], tuple):
            self.taken.add(*[self.taken.drawn(c, behind[0], o=behind[1] if behind[1] < 0.995 else None) for c in cuts])
        self._put_picture(fill, sheet, here, w, h, cuts, 1.0, name, line)
        if line and not self._lined:
            self._parts(node, sheet, here, w, h, parts, None, 1.0, line)

    def _put_picture(self, fill, sheet, here: Matrix, w, h, cuts: list, solid: float, name: str = '', line=None):
        """A picture in the box 0…w × 0…h, cut out along `cuts` when they aren't just the box."""
        self._lined = False
        blip = fill.find(f'{A}blip')
        if blip is None or sheet is None:
            return
        _kind, goal = sheet.links.get(blip.get(f'{R}embed') or '', ('', ''))
        data = self.package.bytes(goal) if goal else None
        drawing = next((sheet.links.get(n.get(f'{R}embed') or '', ('', ''))[1] for n in blip.iter(SVG)), '')
        if data is None and not drawing:
            self.left_out.add('pictures that are linked, not inside the file')
            return
        faded = blip.find(f'{A}alphaModFix')
        solid *= _part(faded.get('amt'), 1) if faded is not None else 1
        left, top, right, bottom = _sides(fill.find(f'{A}srcRect'))
        fl, ft, fr, fb = _sides(fill.find(f'{A}stretch/{A}fillRect'))
        if left + right >= 0.995 or top + bottom >= 0.995 or fl + fr >= 0.995 or ft + fb >= 0.995:
            return
        # The whole picture's own box, then the part of it that shows
        dw, dh = w * (1 - fl - fr), h * (1 - ft - fb)
        pw, ph = dw / (1 - left - right), dh / (1 - top - bottom)
        px, py = fl * w - left * pw, ft * h - top * ph
        x0, y0, x1, y1 = max(0.0, px, fl * w), max(0.0, py, ft * h), min(w, px + pw, fl * w + dw), min(h, py + ph, ft * h + dh)
        if x1 - x0 < 0.2 or y1 - y0 < 0.2:
            return
        from PIL import Image
        try:
            data = usable(data) if data is not None else None
        except Unreadable:
            data = None
        ratio = 1.0
        if data is not None:
            with Image.open(io.BytesIO(data)) as image:
                size = image.size
            ratio = size[0] / size[1]
        if drawing and self._vector(self.package.bytes(drawing), here, (px, py, pw, ph), (x0, y0, x1, y1), cuts, solid, name,
                                    data, size[0] / (pw * growth(here)) * 72 if data is not None else 0):
            return
        if data is None:
            self.left_out.add('a drawing in an old Windows format (EMF or WMF)')
            return
        spot = placed(here, x1 - x0, y1 - y0, x0, y0)
        if spot is None:
            return
        item = dict({'t': 'image', 'src': self.taken.picture(data), 'ar': round(ratio, 5)}, **spot)
        crop = [(x0 - px) / pw, (y0 - py) / ph, (x1 - x0) / pw, (y1 - y0) / ph]
        if crop[0] > 0.0005 or crop[1] > 0.0005 or crop[2] < 0.999 or crop[3] < 0.999:
            item['crop'] = [round(c, 5) for c in crop]
        if solid < 0.995:
            item['o'] = round(max(0.0, solid), 3)
        if name:
            item['nm'] = name
        self._cut(item, here, w, h, cuts, line)

    def _cut(self, item, here, w, h, cuts, line):
        whole = through(here, [('M', (0, 0)), ('L', (w, 0)), ('L', (w, h)), ('L', (0, h)), ('Z', ())])
        plain = not cuts or (len(cuts) == 1 and _same(cuts[0], whole))
        if not plain and len(cuts) == 1 and not item.get('crop'):
            for mask, more, outline in (('ellipse', {}, outlines('ellipse', w, h, {})[0][0]),):
                if _same(cuts[0], through(here, outline)):
                    item.update(mask=mask, **more)
                    plain = True
            if not plain and (size := _rounded(cuts[0], whole)):
                item['rad'], plain = size, True
        if plain:
            if line and line[2] == 'solid':
                item.update(stroke=line[0], sw=line[1])
                self._lined = True
            self.taken.add(item)
            return
        edge = extent([step for cut in cuts for step in cut])
        if len(cuts) == 1 and is_box(cuts[0], edge) and not item.get('r') and edge[0] <= item['x'] + 0.5 and edge[1] <= item['y'] + 0.5 \
                and edge[2] >= item['x'] + item['w'] - 0.5 and edge[3] >= item['y'] + item['h'] - 0.5:
            self.taken.add(item)
            return
        self.taken.add(self.taken.bake([item], [([step for cut in cuts for step in cut], True)], name=item.get('nm', '')))

    def _vector(self, data, here, box, part, cuts, solid, name, picture, sharp: float) -> bool:
        """A drawing that is inside as SVG: its parts when they are few, else one sharp picture."""
        from . import svg
        if not data or cuts and not (len(cuts) == 1 and is_box(cuts[0], extent(cuts[0]))) or solid < 0.995:
            return False
        px, py, pw, ph = box
        try:
            root = svg.tree(data)
            view = svg.numbers(root.get('viewBox')) or [0, 0, svg.length(root.get('width')), svg.length(root.get('height'))]
            if len(view) != 4 or view[2] <= 0 or view[3] <= 0:
                return False
            reader = svg._Reader(self.taken, root)
            m = times(here, times((pw / view[2], 0, 0, ph / view[3], px, py), moved(-view[0], -view[1])))
            items = reader.aside(lambda: reader.children(root, svg.Place(m, dict(svg.START, **reader.kept(root)))))
        except Unreadable:
            return False
        if not items or reader.left_out or any(i['t'] == 'text' for i in items):
            return False
        cropped = part[0] - px > 0.01 * pw or part[1] - py > 0.01 * ph or part[2] - part[0] < 0.99 * pw or part[3] - part[1] < 0.99 * ph
        if len(items) > 40 or cropped or sum(len(i.get('d') or '') for i in items) > 24_000:
            if picture is not None and sharp > 200:
                return False
            edge = through(here, [('M', (part[0], part[1])), ('L', (part[2], part[1])), ('L', (part[2], part[3])), ('L', (part[0], part[3])), ('Z', ())])
            items = [i for i in [self.taken.bake(items, [(edge, False)], name=name)] if i]
        elif len(items) > 1:
            for item in items:
                item['g'] = f'v{self.count}'
        self.taken.add(*items)
        return bool(items)

    # ── Words ───────────────────────────────────────────────────────────────

    def _room(self, props, w, h) -> Tuple[float, float, float, float]:
        """Where words go inside a shape: (from the left, the top, the right, the bottom)."""
        for node in props:
            shape = node.find(f'{A}prstGeom')
            if shape is not None:
                kind = shape.get('prst')
                if kind in ('ellipse', 'flowChartConnector', 'donut'):
                    return (w * 0.1464, h * 0.1464) * 2
                if kind == 'roundRect':
                    told = next((_whole((g.get('fmla') or '').replace('val', '')) for g in shape.iter(f'{A}gd')), 16667)
                    s = min(w, h) * min(50000, max(0, told)) / 100000 * 0.29289
                    return s, s, s, s
                if kind in ('ribbon2', 'ribbon'):
                    return w * 0.25, 0, w * 0.25, h * 0.1667
                return 0, 0, 0, 0
        return 0, 0, 0, 0

    def _levels(self, like, kind, level: int) -> list:
        """Every place that says how a paragraph of this level looks, the nearest first."""
        tag = f'{A}lvl{level + 1}pPr'
        out = [n.find(f'{P}txBody/{A}lstStyle/{tag}') for n in like]
        styles = self.master.tree.find(f'{P}txStyles') if self.master is not None and self.master.tree is not None else None
        if styles is not None:
            what = {'title': 'titleStyle', 'body': 'bodyStyle'}.get(TITLES.get(kind[0], 'other') if kind else 'other', 'otherStyle')
            out.append(styles.find(f'{P}{what}/{tag}'))
        out.append(self.package.main.find(f'{P}defaultTextStyle/{tag}'))
        return [n for n in out if n is not None]

    def _words(self, node, sheet, like, body, here: Matrix, w, h, room):
        ph = node.find(f'*/{P}nvPr/{P}ph')
        kind = (ph.get('type'),) if ph is not None else None
        told = [n for n in (x.find(f'{P}txBody/{A}bodyPr') for x in like) if n is not None]

        def said(key, default=None):
            return next((n.get(key) for n in told if n.get(key) is not None), default)
        sides = [_whole(said(key), default) / POINT for key, default in (('lIns', 91440), ('tIns', 45720), ('rIns', 91440), ('bIns', 45720))]
        k = growth(here)
        fitted = next((f for f in (n.find(f'{A}normAutofit') for n in told[:1]) if f is not None), None)
        shrink = _part(fitted.get('fontScale'), 1) if fitted is not None else 1.0
        closer = _part(fitted.get('lnSpcReduction'), 0) if fitted is not None else 0.0
        style = node.find(f'{P}style/{A}fontRef')
        tone = self._colour(style)[0] if style is not None else None
        blocks: List[dict] = []
        count = {}
        for para in body.findall(f'{A}p'):
            for block in self._paragraph(para, like, kind, shrink, closer, tone, k, count, here):
                last = blocks[-1] if blocks else None
                if last and last['same'] == block['same'] and not block['gap'] and not last['after'] and len(last['text']) + len(block['text']) < MAX_TEXT - 100:
                    last['text'] += '\n' + block['text']
                    last['after'] = block['after']
                else:
                    blocks.append(block)
        while blocks and not blocks[-1]['text'].strip():
            blocks.pop()
        if not blocks:
            return
        x, y = room[0] + sides[0], room[1] + sides[1]
        wide, high = w - x - room[2] - sides[2], h - y - room[3] - sides[3]
        way = said('vert', 'horz')
        m = times(here, moved(x, y))
        if way in ('vert', 'eaVert', 'wordArtVert'):
            m, wide, high = times(m, (0, 1, -1, 0, wide, 0)), high, wide
        elif way == 'vert270':
            m, wide, high = times(m, (0, -1, 1, 0, 0, high)), high, wide
        turn = _whole(said('rot')) / 60000
        if turn:
            m = times(m, turned(turn, wide / 2, high / 2))
        if m[0] * m[3] - m[1] * m[2] < 0:                    # words are never mirrored
            m = times(m, (-1, 0, 0, 1, wide, 0))
        if said('anchorCtr') in ('1', 'true') and len(blocks) == 1 and blocks[0]['al'] == 'l' and '\n' not in blocks[0]['text']:
            blocks[0]['al'] = 'c'
        wide, high = max(wide, 1.0) * k, max(high, 0.5) * k
        middle = at(m, wide / k / 2, high / k / 2)
        turn = math.degrees(math.atan2(m[1], m[0]))
        self._stack(blocks, wide, high, middle, turn, {'ctr': 'm', 'b': 'b'}.get(said('anchor', 't'), 't'), said('wrap', 'square') == 'none',
                    any(n.find(f'{A}spAutoFit') is not None for n in told[:1]) or len(blocks) == 1, self._bend(told))

    @staticmethod
    def _bend(told) -> float:
        warp = next((n.find(f'{A}prstTxWarp') for n in told if n.find(f'{A}prstTxWarp') is not None), None)
        return {'textArchUp': 50, 'textArchDown': -50, 'textCurveUp': 20, 'textCurveDown': -20}.get(warp.get('prst') if warp is not None else '', 0)

    def _paragraph(self, para, like, kind, shrink, closer, tone, k, count, here) -> List[dict]:
        """A paragraph as blocks of one look each: more than one when its lines differ."""
        own = para.find(f'{A}pPr')
        level = min(8, max(0, _whole(own.get('lvl')))) if own is not None else 0
        ways = ([own] if own is not None else []) + self._levels(like, kind, level)

        def said(key, default=None):
            return next((n.get(key) for n in ways if n.get(key) is not None), default)

        def gap(name, default=None):
            node = next((n.find(f'{A}{name}') for n in ways if n.find(f'{A}{name}') is not None), None)
            if node is None or not len(node):
                return default
            value = _whole(node[0].get('val'))
            return ('part', value / 100000) if node[0].tag.endswith('spcPct') else ('points', value / 100)
        rows: List[list] = [[]]
        looks = [n.find(f'{A}defRPr') for n in ways]
        looks = [n for n in looks if n is not None]
        for run in para:
            if not isinstance(run.tag, str):
                continue
            name = run.tag.split('}')[-1]
            props = run.find(f'{A}rPr')
            chain = ([props] if props is not None else []) + looks
            if name == 'br':
                rows.append([])
            elif name in ('r', 'fld'):
                words = ''.join(t.text or '' for t in run.findall(f'{A}t')).replace('\x0b', '\n').replace('\t', '    ')
                look = self._look(chain, tone, shrink * k, here)
                for n, piece in enumerate(words.split('\n')):
                    if n:
                        rows.append([])
                    if piece:
                        rows[-1].append((piece, look))
        end = para.find(f'{A}endParaRPr')
        empty = self._look(([end] if end is not None else []) + looks, tone, shrink * k, here)
        spacing = gap('lnSpc', ('part', 1.0))
        if any(rows):
            mark = self._bullet(ways, level, count)
            if mark and rows[0]:
                rows[0].insert(0, (mark, rows[0][0][1]))
        else:
            count.pop(level, None)
        side = {'ctr': 'c', 'r': 'r'}.get(said('algn', 'l'), 'l')
        inwards = max(0, _whole(said('marL')) + min(0, _whole(said('indent')))) / POINT * k if side == 'l' and any(rows) else 0.0
        out: List[dict] = []
        for row in rows:
            size = {}
            for words, look in row:
                size[look] = size.get(look, 0) + len(words.strip())
            look = max(size, key=size.get) if size else empty
            others = {(a.fill, round(a.size, 1), a.font) for a in size if size[a]}
            if len(others) > 1:
                self.taken.note("Where one line mixes colours, sizes or fonts, it now has one; bold words stay bold.")
            heavy = [w for w, a in row if a.heavy]
            plain = bool(heavy) and any(not a.heavy and w.strip() for w, a in row)
            base = lines.Look(look.font, look.fill, look.size, look.heavy and not plain, look.italic, look.o, look.line, look.under)
            text = lines._marked([(w, plain and a.heavy) for w, a in row])
            key, bold, same = self.taken.font(base.font, base.heavy) if row else ('noto', False, True)
            face = fonts.font(key) if key in fonts.NAMES else fonts.font('noto')
            natural = max(1.0, face.ascent + abs(face.descent))
            lead = (spacing[1] - closer) * natural if spacing[0] == 'part' else spacing[1] * k / base.size
            lead = min(4.0, max(0.6, lead))
            tag = (base if row else None, side, round(lead, 3), inwards)
            block = {'same': tag, 'text': text, 'look': base, 'key': key, 'bold': bold, 'fits': same, 'lead': lead, 'al': side, 'gap': 0.0, 'after': 0.0,
                     'in': inwards, **self.more.get(look, {})}
            if out and (out[-1]['same'] == tag or not row):
                out[-1]['text'] += '\n' + text
            else:
                out.append(block)

        def points(told, size):
            return 0.0 if not told else told[1] * size * 1.2 if told[0] == 'part' else told[1] * k
        out[0]['gap'] = points(gap('spcBef'), out[0]['look'].size)
        out[-1]['after'] = points(gap('spcAft'), out[-1]['look'].size)
        return out

    def _look(self, chain, tone, k, here) -> 'lines.Look':
        def said(key, default=None):
            return next((n.get(key) for n in chain if n.get(key) is not None), default)

        def of(name):
            return next((n.find(f'{A}{name}') for n in chain if n.find(f'{A}{name}') is not None), None)
        size = min(400.0, max(3.0, _whole(said('sz'), 1800) / 100 * k))
        face = of('latin')
        family = (face.get('typeface') or '') if face is not None else ''
        if family.startswith('+') or not family:
            family = self.faces['major' if family.startswith('+mj') else 'minor']
        found = next((f for f in (self._paint(n, here, None) for n in chain) if f), None)
        paint, solid = found if found else (tone or self.palette.get('tx1', '#000000'), 1.0)
        shaded = met(paint) if isinstance(paint, dict) else None
        if isinstance(paint, dict):
            paint = paint['s'][len(paint['s']) // 2][1]
        elif isinstance(paint, tuple):
            paint = tone or self.palette.get('tx1', '#000000')
        line = None
        edge = of('ln')
        if edge is not None and (drawn := self._paint(edge, here, None)) and isinstance(drawn[0], str):
            line = (drawn[0], round(max(0.2, _whole(edge.get('w'), 9525) / POINT * k), 2), paint is None)
        look = lines.Look(plain(family), paint or (line[0] if line else '#000000'), round(size, 2), said('b') in ('1', 'true') or bool(HEAVY.search(family)),
                          said('i') in ('1', 'true'), round(solid, 3), line, said('u', 'none') != 'none')
        self.more[look] = {'track': round(_whole(said('spc')) / 100 * k / size, 4), 'upper': said('cap') == 'all', 'paint': shaded}
        return look

    @staticmethod
    def _bullet(ways, level, count) -> str:
        for node in ways:
            if node.find(f'{A}buNone') is not None:
                count.pop(level, None)
                return ''
            mark = node.find(f'{A}buChar')
            if mark is not None:
                char = (mark.get('char') or '•')[:1]
                return ('•' if not char.isprintable() or ord(char) >= 0xE000 or char in '§Øü' else char) + ' '
            if (auto := node.find(f'{A}buAutoNum')) is not None:
                count[level] = count.get(level, _whole(auto.get('startAt'), 1) - 1) + 1
                return f'{count[level]}. '
        return ''

    def _stack(self, blocks, wide, high, middle, turn, anchor, loose, tight, bend):
        """The blocks under each other in a box of wide × high round `middle`."""
        whole = wide
        for block in blocks:
            wide = max(whole * 0.3, whole - block['in'])
            look, face = block['look'], fonts.font(block['key']) if block['key'] in fonts.NAMES else fonts.font('noto')
            size, track = look.size, block['track']
            words = block['text'].upper() if block['upper'] else block['text']
            longest = max((lines.width(row.replace('**', ''), face, block['bold'], track) for row in words.split('\n')), default=0)
            if loose:
                block['rows'] = words.count('\n') + 1
                block['wide'] = max(wide, longest * size + 0.5 * size)
            else:
                rows = _rows(words, face, block['bold'], track, wide / size)
                if tight and len(blocks) == 1:               # the box shows how many lines there were
                    there = max(words.count('\n') + 1, round(high / (block['lead'] * size)))
                    least = size * (0.9 if block['fits'] else 0.8)
                    while rows > there and size > least:
                        size *= 0.98
                        rows = _rows(words, face, block['bold'], track, wide / size)
                block['rows'], block['wide'] = rows, max(wide, longest * size + 0.3 * size) if rows == words.count('\n') + 1 else wide
            block['size'], block['high'] = size, rows_high(block['rows'], block['lead'], size)
        total = sum(b['high'] for b in blocks) + sum(b['gap'] for b in blocks[1:]) + sum(b['after'] for b in blocks[:-1])
        down = {'t': 0.0, 'm': (high - total) / 2, 'b': high - total}[anchor]
        for n, block in enumerate(blocks):
            down += block['gap'] if n else 0
            if block['text'].strip():
                alone = len(blocks) == 1 and total <= high
                top, tall = (0.0, high) if alone else (down, block['high'])
                extra = block['wide'] - whole
                left = {'l': min(block['in'], 0.7 * whole), 'c': -extra / 2, 'r': -extra}[block['al']]
                dx, dy = left + block['wide'] / 2 - whole / 2, top + tall / 2 - high / 2
                t = math.radians(turn)
                cx, cy = middle[0] + dx * math.cos(t) - dy * math.sin(t), middle[1] + dx * math.sin(t) + dy * math.cos(t)
                self.taken.add(self._text(block, cx, cy, block['wide'], tall, turn, anchor if alone else 't', bend))
            down += block['high'] + block['after']

    @staticmethod
    def _text(block, cx, cy, wide, tall, turn, anchor, bend) -> dict:
        look = block['look']
        item = {'t': 'text', 'text': block['text'], 'x': cx - wide / 2, 'y': cy - tall / 2, 'w': wide, 'h': tall, 'size': block['size'], 'font': block['key'],
                'fill': block['paint'] or look.fill, 'al': block['al'], 'va': anchor, 'lh': block['lead']}
        for name, on in (('b', block['bold']), ('i', look.italic), ('u', look.under), ('one', block['rows'] == 1), ('curve', bend)):
            if on:
                item[name] = bend if name == 'curve' else 1
        if block['upper']:
            item['case'] = 'upper'
        if block['track']:
            item['ls'] = round(block['track'] * 1000, 1)
        if abs(turn) > 0.02:
            item['r'] = turn
        if look.o < 0.995:
            item['o'] = look.o
        if look.line:
            item['outline'] = {'c': look.line[0], 'w': look.line[1], **({'hollow': 1} if look.line[2] else {})}
        return item


# ── Small things ────────────────────────────────────────────────────────────

def rows_high(rows: int, lead: float, size: float) -> float:
    return rows * lead * size + 0.6


def _rows(text: str, face, bold: bool, track: float, room: float) -> int:
    """How many lines these words take in `room` (in letter sizes)."""
    count, space = 0, lines.width(' ', face, bold, track)
    for row in text.replace('**', '').split('\n'):
        count, filled = count + 1, 0.0
        for word in row.split(' '):
            long = lines.width(word, face, bold, track)
            if filled and filled + space + long > room + 0.01:
                count, filled = count + 1, long
            else:
                filled += long + (space if filled else 0)
    return count


def _part(value, default: float) -> float:
    """A share: 50000 or '50%' → 0.5."""
    if value is None:
        return default
    text = str(value).strip()
    try:
        n = float(text[:-1]) / 100 if text.endswith('%') else float(text) / 100000
    except ValueError:
        return default
    return n if math.isfinite(n) else default


def _sides(node) -> Tuple[float, float, float, float]:
    return tuple(max(-50.0, min(1.0, _part(node.get(k), 0))) for k in 'ltrb') if node is not None else (0.0, 0.0, 0.0, 0.0)


def _light(n: float) -> float:
    """Linear light → as a screen shows it."""
    n = min(1.0, max(0.0, n))
    return 12.92 * n if n <= 0.0031308 else 1.055 * n ** (1 / 2.4) - 0.055


def _linear(n: float) -> float:
    return n / 12.92 if n <= 0.04045 else ((n + 0.055) / 1.055) ** 2.4


def _changed(tone: str, name: str, part: float) -> str:
    import colorsys
    r, g, b = (c / 255 for c in rgb(tone))
    if name in ('tint', 'shade'):
        light = [_linear(c) for c in (r, g, b)]
        return hexed(*(255 * _light(c * part + (1 - part if name == 'tint' else 0)) for c in light))
    if name == 'inv':
        return hexed(255 * (1 - r), 255 * (1 - g), 255 * (1 - b))
    if name == 'gray':
        return hexed(*[255 * (0.299 * r + 0.587 * g + 0.114 * b)] * 3)
    h, light, s = colorsys.rgb_to_hls(r, g, b)
    if name[:3] in ('lum', 'sat', 'hue') and name[3:] in ('', 'Mod', 'Off'):
        now = {'lum': light, 'sat': s, 'hue': h}[name[:3]]
        if name[:3] == 'hue' and name[3:] != 'Mod':
            part = part * 100000 / 21600000
        now = part if name[3:] == '' else now * part if name[3:] == 'Mod' else now + part
        light, s, h = (now if name[:3] == 'lum' else light, now if name[:3] == 'sat' else s, now % 1 if name[:3] == 'hue' else h)
        return hexed(*(255 * c for c in colorsys.hls_to_rgb(h, min(1, max(0, light)), min(1, max(0, s)))))
    return tone


def _shaded(paint, by: float):
    """Darker (below 0) or lighter: a side of a cube, the fold of a ribbon."""
    if isinstance(paint, dict):
        return dict(paint, s=[[w, _shaded(c, by)] for w, c in paint['s']])
    return mixed(paint, '#000000' if by < 0 else '#ffffff', abs(by))


def _same(one: list, two: list) -> bool:
    """Do two outlines enclose the same room (whatever corner they begin at)?"""
    from PIL import Image, ImageChops, ImageDraw
    a, b = extent(one), extent(two)
    if a is None or b is None or any(abs(p - q) > 0.6 for p, q in zip(a, b)):
        return False
    wide, high = max(0.1, a[2] - a[0]), max(0.1, a[3] - a[1])
    made = []
    for outline in (one, two):
        image = Image.new('1', (130, 130))
        points, was = [], (0.0, 0.0)
        for c, v in outline:
            if c == 'M' and points:
                return False
            if c == 'C':
                points.extend((was[0] * (1 - t) ** 3 + 3 * v[0] * t * (1 - t) ** 2 + 3 * v[2] * t * t * (1 - t) + v[4] * t ** 3,
                               was[1] * (1 - t) ** 3 + 3 * v[1] * t * (1 - t) ** 2 + 3 * v[3] * t * t * (1 - t) + v[5] * t ** 3) for t in (n / 16 for n in range(1, 17)))
            elif v:
                points.append((v[0], v[1]))
            was = v[-2:] or was
        if len(points) < 3:
            return False
        ImageDraw.Draw(image).polygon([((x - a[0]) / wide * 127 + 1, (y - a[1]) / high * 127 + 1) for x, y in points], fill=1)
        made.append(image)
    return sum(ImageChops.logical_xor(*made).convert('L').histogram()[1:]) < 130 * 130 * 0.006


def _rounded(cut: list, whole: list) -> float:
    """The corner's size when an outline is the box with round corners, else 0."""
    from ..layout import box_path
    a, b = extent(cut), extent(whole)
    if a is None or b is None or any(abs(p - q) > 0.6 for p, q in zip(a, b)):
        return 0.0
    corners = [v[:2] for c, v in whole if v]
    wide, high = math.dist(corners[0], corners[1]), math.dist(corners[1], corners[2])
    if abs(wide - (a[2] - a[0])) > 0.6:                      # it is turned
        return 0.0
    straight = [v for c, v in cut if c in 'ML' and v]
    near = min((min(abs(x - a[0]), abs(x - a[2])) for x, y in straight
                if min(abs(y - a[1]), abs(y - a[3])) < 0.3 and min(abs(x - a[0]), abs(x - a[2])) > 0.3), default=0.0)
    if near <= 0 or near > min(wide, high) / 2 + 0.5:
        return 0.0
    return round(near, 2) if _same(cut, box_path(a[0], a[1], wide, high, 'round', min(near, min(wide, high) / 2))) else 0.0


def _drawn(shape, w: float, h: float) -> list:
    """The outlines of a shape drawn by hand (`custGeom`), its formulas worked out."""
    short, long = min(w, h) * POINT, max(w, h) * POINT
    W, H = w * POINT, h * POINT
    known = {'w': W, 'h': H, 'l': 0.0, 't': 0.0, 'r': W, 'b': H, 'hc': W / 2, 'vc': H / 2, 'ss': short, 'ls': long, 'cd2': 10800000.0, 'cd4': 5400000.0,
             'cd8': 2700000.0, '3cd4': 16200000.0, '3cd8': 8100000.0, '5cd8': 13500000.0, '7cd8': 18900000.0}
    for n in (2, 3, 4, 5, 6, 8, 10, 12, 16, 32):
        known.update({f'wd{n}': W / n, f'hd{n}': H / n, f'ssd{n}': short / n})

    def value(word) -> float:
        if word in known:
            return known[word]
        try:
            n = float(word)
        except (TypeError, ValueError):
            return 0.0
        return n if math.isfinite(n) else 0.0

    def turn(a):
        return math.radians(a / 60000)
    rules = {
        'val': lambda x, *_: x, '*/': lambda x, y, z, *_: x * y / z if z else 0.0, '+-': lambda x, y, z, *_: x + y - z,
        '+/': lambda x, y, z, *_: (x + y) / z if z else 0.0, '?:': lambda x, y, z, *_: y if x > 0 else z, 'abs': lambda x, *_: abs(x),
        'min': lambda x, y, *_: min(x, y), 'max': lambda x, y, *_: max(x, y), 'pin': lambda x, y, z, *_: x if y < x else z if y > z else y,
        'sqrt': lambda x, *_: math.sqrt(max(0.0, x)), 'mod': lambda x, y, z, *_: math.sqrt(x * x + y * y + z * z),
        'sin': lambda x, y, *_: x * math.sin(turn(y)), 'cos': lambda x, y, *_: x * math.cos(turn(y)), 'tan': lambda x, y, *_: x * math.tan(turn(y)),
        'at2': lambda x, y, *_: math.degrees(math.atan2(y, x)) * 60000, 'cat2': lambda x, y, z, *_: x * math.cos(math.atan2(z, y)),
        'sat2': lambda x, y, z, *_: x * math.sin(math.atan2(z, y))}
    for part in ('avLst', 'gdLst'):
        for guide in shape.findall(f'{A}{part}/{A}gd')[:2000]:
            words = (guide.get('fmla') or '').split()
            if words and words[0] in rules and guide.get('name'):
                try:
                    known[guide.get('name')] = rules[words[0]](*([value(word) for word in words[1:4]] + [0.0, 0.0, 0.0])[:3])
                except (OverflowError, ValueError):
                    known[guide.get('name')] = 0.0
    out = []
    for path in shape.findall(f'{A}pathLst/{A}path'):
        pw, ph = value(path.get('w') or '0'), value(path.get('h') or '0')
        sx, sy = (w / pw if pw else 1 / POINT), (h / ph if ph else 1 / POINT)
        pen = Pen()
        for step in path:
            if not isinstance(step.tag, str):
                continue
            kind = step.tag[len(A):]
            v = [value(p.get(k)) * s for p in step.findall(f'{A}pt') for k, s in (('x', sx), ('y', sy))]
            if kind == 'moveTo' and len(v) >= 2:
                pen.go(v[0], v[1])
            elif not pen.out:
                continue
            elif kind == 'lnTo' and len(v) >= 2:
                pen.to((v[0], v[1]))
            elif kind == 'cubicBezTo' and len(v) >= 6:
                pen.curve(*v[:6])
            elif kind == 'quadBezTo' and len(v) >= 4:
                pen.quad(*v[:4])
            elif kind == 'arcTo':
                pen.arc(value(step.get('wR')) * sx, value(step.get('hR')) * sy, value(step.get('stAng')) / 60000, value(step.get('swAng')) / 60000)
            elif kind == 'close':
                pen.end()
        if pen.out:
            shade = {'darken': -0.4, 'darkenLess': -0.2, 'lighten': 0.4, 'lightenLess': 0.2}.get(path.get('fill') or '', 0.0)
            out.append((pen.out, path.get('fill') != 'none', path.get('stroke') not in ('0', 'false'), shade))
    return out or outlines('rect', w, h, {})
