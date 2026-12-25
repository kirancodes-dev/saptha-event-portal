"""
certstudio/document.py — what a design is, and what may be in one (UPG-800).

A design comes from a browser, so nothing in it is trusted: `clean` rebuilds it
from the kinds of item and the settings listed here, puts every number inside
its limits, and drops the rest. The result is what is stored, drawn and
printed. The format is described in README.md.
"""
import re
import unicodedata
from typing import Any, Callable, Dict, List, Optional

VERSION = 2
PAGES = {'landscape': (842.0, 595.0), 'portrait': (595.0, 842.0)}      # A4 in points
MAX_ITEMS = 400
MAX_TEXT = 2000
MAX_PATH = 20000
MAX_DOC_PATHS = 200000

# Details of a certificate that a text can hold as {{key}}: label and an example
MERGE = {
    'name':        ('Name', 'Ananya Rao'),
    'title':       ('Certificate title', 'Certificate of Participation'),
    'title_first': ('Title, large part', 'Certificate'),
    'title_rest':  ('Title, second line', 'of Participation'),
    'phrase':      ('What for', 'for participating in'),
    'event':       ('Event name', 'Tech Fest 2026'),
    'date':        ('Event date', '20 December 2026'),
    'position':    ('Place', '1st place'),
    'team':        ('Team name', 'Team Nova'),
    'usn':         ('USN', '1SN22CS001'),
    'college':     ('College', 'Sapthagiri NPS University'),
    'designation': ('Designation', 'Assistant Professor'),
    'role':        ('Role', 'Registration desk'),
    'hours':       ('Hours', '12'),
    'points':      ('Activity points', '10'),
    'topic':       ('Topic, paper or project', 'Smart Irrigation with IoT'),
    'grade':       ('Grade or marks', 'A+'),
    'course':      ('Course and semester', 'B.Tech CSE, 5th semester'),
    'note':        ('A line of your own', 'With special thanks'),
    'department':  ('Department', 'Department of Computer Science'),
    'venue':       ('Venue', 'Main Auditorium'),
    'university':  ('University', 'Sapthagiri NPS University'),
    'issued_on':   ('Issue date', '24 December 2026'),
    'number':      ('Certificate number', 'SE-7KQ4-M2XD-9HTR-P'),
    'link':        ('Where to check it', 'saptha-events.pages.dev/verify'),
}
WORDING = ('title', 'title_first', 'title_rest', 'phrase')     # details that read as part of the sentence, not as somebody's details
THEME_COLOURS = ('#0c1240', '#c9a020', '#1a1a1a', '#5b6275', '#ffffff', '#f6f1e3')
THEME_FONTS = {'head': 'playfair', 'body': 'montserrat', 'script': 'greatvibes'}

ALIGNS = ('l', 'c', 'r')
VALIGNS = ('t', 'm', 'b')
DASHES = ('solid', 'dash', 'dot', 'long')
CAPS = ('b', 'r', 's')                       # butt, round, square
ENDS = ('none', 'arrow', 'dot', 'bar', 'diamond')
CORNERS = ('square', 'round', 'cut', 'scoop', 'notch', 'step')
QR_STYLES = ('square', 'round', 'dots')
CASES = ('none', 'upper', 'lower', 'title')
KINDS = ('text', 'shape', 'path', 'line', 'frame', 'art', 'pattern', 'image', 'qr', 'signs')
LOGOS = ('logo', 'logo-light', 'crest')       # on light paper, on dark paper, the shield alone
FILTERS = ('light', 'contrast', 'colour', 'warmth')          # each −100 … 100

_COLOUR = re.compile(r'^#[0-9a-fA-F]{6}$')
_SLOT = re.compile(r'^@[1-6]$')
_ID = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
_KEY = re.compile(r'^[a-z0-9][a-z0-9-]{0,60}$')
_ASSET = re.compile(r'^asset:[A-Za-z0-9-]{8,64}$')
_CONTROL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f\ufeff\ufffe\uffff]')


class DesignError(ValueError):
    pass


# ── Small checks ────────────────────────────────────────────────────────────

def _num(value, low: float, high: float, default: float, places: int = 3) -> float:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return default
    if n != n or n in (float('inf'), float('-inf')):
        return default
    n = round(min(high, max(low, n)), places)
    return int(n) if n == int(n) else n


def _pick(value, allowed, default):
    return value if isinstance(value, str) and value in allowed else default


def _words(value, most: int) -> str:
    return _CONTROL.sub('', str(value if value is not None else ''))[:most]


def colour(value, default: Optional[str] = None) -> Optional[str]:
    """'#rrggbb', a theme colour '@1'…'@6', or the default."""
    if isinstance(value, str):
        value = value.strip()
        if _COLOUR.match(value):
            return value.lower()
        if _SLOT.match(value):
            return value
    return default


def paint(value, default=None):
    """A colour, or a gradient {"g": "linear"|"radial", "a": degrees, "s": [[0…1, colour], …]}, or None."""
    if isinstance(value, dict):
        stops = []
        for stop in (value.get('s') or [])[:8] if isinstance(value.get('s'), list) else []:
            if isinstance(stop, (list, tuple)) and len(stop) == 2 and colour(stop[1]):
                stops.append([_num(stop[0], 0, 1, 0), colour(stop[1])])
        if len(stops) < 2:
            return stops[0][1] if stops else default
        stops.sort(key=lambda s: s[0])
        return {'g': _pick(value.get('g'), ('linear', 'radial'), 'linear'), 'a': _num(value.get('a'), -360, 360, 0),
                's': stops}
    if value in ('none', ''):
        return None
    return colour(value, default)


def _path(value) -> str:
    from .svgpath import PathError, plain
    text = str(value or '')
    if len(text) > MAX_PATH:
        raise DesignError("One of the drawn shapes is too detailed.")
    try:
        return plain(text)
    except PathError:
        raise DesignError("One of the drawn shapes can't be read.")


# ── Each kind of item ───────────────────────────────────────────────────────

def _stroke(raw: dict, out: dict, sw: float = 0):
    out['sw'] = _num(raw.get('sw'), 0, 200, sw)
    out['stroke'] = paint(raw.get('stroke'))
    dash = _pick(raw.get('dash'), DASHES, 'solid')
    if dash != 'solid':
        out['dash'] = dash


def _text(raw: dict, fonts: Callable[[str], bool]) -> dict:
    font = raw.get('font')
    out = {
        'text': _words(raw.get('text'), MAX_TEXT),
        'font': font if isinstance(font, str) and (font in ('@head', '@body', '@script') or fonts(font)) else '@body',
        'size': _num(raw.get('size'), 3, 400, 16),
        'fill': paint(raw.get('fill'), '@3') or '@3',
        'al': _pick(raw.get('al'), ALIGNS, 'c'),
        'va': _pick(raw.get('va'), VALIGNS, 'm'),
        'lh': _num(raw.get('lh'), 0.6, 4, 1.25),
        'ls': _num(raw.get('ls'), -200, 2000, 0),
    }
    for flag in ('b', 'i', 'u', 'one'):
        if raw.get(flag):
            out[flag] = 1
    if raw.get('case') in CASES and raw['case'] != 'none':
        out['case'] = raw['case']
    curve = _num(raw.get('curve'), -100, 100, 0)
    if curve:
        out['curve'] = curve
    merge = raw.get('merge')
    if isinstance(merge, dict):
        kept = {}
        if merge.get('b'):
            kept['b'] = 1
        if colour(merge.get('c')):
            kept['c'] = colour(merge['c'])
        if isinstance(merge.get('font'), str) and (merge['font'] in ('@head', '@body', '@script')
                                                   or fonts(merge['font'])):
            kept['font'] = merge['font']
        if kept:
            out['merge'] = kept
    shadow = raw.get('shadow')
    if isinstance(shadow, dict):
        out['shadow'] = {'x': _num(shadow.get('x'), -50, 50, 2), 'y': _num(shadow.get('y'), -50, 50, 2),
                         'c': colour(shadow.get('c'), '#000000'), 'o': _num(shadow.get('o'), 0.02, 1, 0.3)}
        if shadow.get('n') in (2, 3):
            out['shadow']['n'] = shadow['n']                  # echo: the shadow again, further out
    outline = raw.get('outline')
    if isinstance(outline, dict) and _num(outline.get('w'), 0, 30, 0):
        out['outline'] = {'w': _num(outline.get('w'), 0.1, 30, 1), 'c': colour(outline.get('c'), '#ffffff')}
        if outline.get('hollow'):
            out['outline']['hollow'] = 1
    box = raw.get('box')
    if isinstance(box, dict) and paint(box.get('c')):
        out['box'] = {'c': paint(box['c']), 'px': _num(box.get('px'), 0, 200, 8), 'py': _num(box.get('py'), 0, 200, 4),
                      'r': _num(box.get('r'), 0, 200, 4)}
    return out


def _shape(raw: dict, _fonts) -> dict:
    out = {'shape': _words(raw.get('shape'), 40) if _KEY.match(str(raw.get('shape') or '')) else 'rect',
           'fill': paint(raw.get('fill'))}
    _stroke(raw, out)
    if _num(raw.get('rad'), 0, 500, 0):
        out['rad'] = _num(raw.get('rad'), 0, 500, 0)
    return out


def _drawn(raw: dict, _fonts) -> dict:
    vb = raw.get('vb') if isinstance(raw.get('vb'), (list, tuple)) and len(raw['vb']) == 2 else (100, 100)
    out = {'d': _path(raw.get('d')), 'vb': [_num(v, 1, 5000, 100) for v in vb], 'fill': paint(raw.get('fill'))}
    if raw.get('e'):
        out['e'] = 1
    _stroke(raw, out)
    return out


def _line(raw: dict, _fonts) -> dict:
    out = {'cap': _pick(raw.get('cap'), CAPS, 'b'), 'a': _pick(raw.get('a'), ENDS, 'none'),
           'b': _pick(raw.get('b'), ENDS, 'none')}
    _stroke(raw, out, 1)
    out['stroke'] = out['stroke'] or '@3'
    out['sw'] = out['sw'] or 1
    return out


def _frame(raw: dict, _fonts) -> dict:
    lines = []
    for line in (raw.get('lines') or [])[:6] if isinstance(raw.get('lines'), list) else []:
        if isinstance(line, dict):
            lines.append({'in': _num(line.get('in'), 0, 300, 0), 'sw': _num(line.get('sw'), 0.1, 100, 1),
                          'c': paint(line.get('c'), '@1') or '@1', 'k': _pick(line.get('k'), CORNERS, 'square'),
                          'r': _num(line.get('r'), 0, 300, 0),
                          **({'dash': line['dash']} if line.get('dash') in DASHES[1:] else {})})
    out: Dict[str, Any] = {'lines': lines}
    motif = raw.get('motif')
    if isinstance(motif, dict):
        kept = {'size': _num(motif.get('size'), 4, 400, 40), 'in': _num(motif.get('in'), -100, 300, 0),
                'c': _slots(motif.get('c'))}
        for part in ('corner', 'edge'):
            if _KEY.match(str(motif.get(part) or '')):
                kept[part] = motif[part]
        if motif.get('edge') and _num(motif.get('es'), 0, 400, 0):
            kept['es'] = _num(motif.get('es'), 2, 400, 0)     # the edge's own height, when not the corner's
        if 'corner' in kept or 'edge' in kept:
            out['motif'] = kept
    return out


def _slots(value) -> list:
    return [colour(c) for c in value[:8]] if isinstance(value, list) else []


def _art(raw: dict, _fonts) -> dict:
    if not _KEY.match(str(raw.get('art') or '')):
        raise DesignError("An element of the design has no name.")
    return {'art': raw['art'], 'c': _slots(raw.get('c'))}


def _pattern(raw: dict, fonts) -> dict:
    out = dict(_art(raw, fonts), size=_num(raw.get('size'), 4, 800, 40))
    if _num(raw.get('rad'), 0, 500, 0):
        out['rad'] = _num(raw.get('rad'), 0, 500, 0)
    return out


def _image(raw: dict, _fonts) -> dict:
    src = str(raw.get('src') or '')
    if src not in LOGOS and not _ASSET.match(src):
        raise DesignError("A picture of the design isn't one of its uploads.")
    out: Dict[str, Any] = {'src': src}
    crop = raw.get('crop')
    if isinstance(crop, (list, tuple)) and len(crop) == 4:
        x, y = _num(crop[0], 0, 0.99, 0, 5), _num(crop[1], 0, 0.99, 0, 5)
        w, h = _num(crop[2], 0.01, 1 - x, 1 - x, 5), _num(crop[3], 0.01, 1 - y, 1 - y, 5)
        if (x, y, w, h) != (0, 0, 1, 1):
            out['crop'] = [x, y, w, h]
    if _KEY.match(str(raw.get('mask') or '')) and raw['mask'] != 'rect':
        out['mask'] = raw['mask']
    if _num(raw.get('rad'), 0, 500, 0):
        out['rad'] = _num(raw.get('rad'), 0, 500, 0)
    flt = raw.get('flt')
    if isinstance(flt, dict):
        kept = {k: _num(flt.get(k), -100, 100, 0) for k in FILTERS if _num(flt.get(k), -100, 100, 0)}
        if colour(flt.get('tint')):
            kept.update(tint=colour(flt['tint']), by=_num(flt.get('by'), 0, 100, 100))
        if kept:
            out['flt'] = kept
    if _num(raw.get('sw'), 0, 200, 0) and paint(raw.get('stroke')):
        _stroke(raw, out)
    ratio = _num(raw.get('ar'), 0.01, 100, 0, 5)
    if ratio:
        out['ar'] = ratio                                     # the whole picture's width / height
    return out


def _qr(raw: dict, _fonts) -> dict:
    return {'fg': colour(raw.get('fg'), '#000000'), 'bg': None if raw.get('bg') in (None, 'none', '')
            else colour(raw.get('bg'), '#ffffff'), 'pad': _num(raw.get('pad'), 0, 8, 2),
            'style': _pick(raw.get('style'), QR_STYLES, 'square'), 'rad': _num(raw.get('rad'), 0, 100, 0)}


def _signs(raw: dict, fonts) -> dict:
    def face(value, default):
        return value if isinstance(value, str) and (value in ('@head', '@body', '@script') or fonts(value)) else default
    return {'n': int(_num(raw.get('n'), 0, 3, 0, 0)), 'line': paint(raw.get('line')),
            'lw': _num(raw.get('lw'), 0.1, 10, 0.8), 'al': _pick(raw.get('al'), ALIGNS, 'c'),
            'gap': _num(raw.get('gap'), 0, 300, 28), 'font': face(raw.get('font'), '@body'),
            'size': _num(raw.get('size'), 4, 60, 11), 'c': colour(raw.get('c'), '@3'), 'b': 1 if raw.get('b', 1) else 0,
            'font2': face(raw.get('font2'), '@body'), 'size2': _num(raw.get('size2'), 4, 60, 8.5),
            'c2': colour(raw.get('c2'), '@4')}


_CLEAN = {'text': _text, 'shape': _shape, 'path': _drawn, 'line': _line, 'frame': _frame, 'art': _art,
          'pattern': _pattern, 'image': _image, 'qr': _qr, 'signs': _signs}


# ── The whole document ──────────────────────────────────────────────────────

def blank(shape: str = 'landscape') -> dict:
    return {'v': VERSION, 'page': shape, 'bg': '@5', 'theme': {'c': list(THEME_COLOURS), 'f': dict(THEME_FONTS)},
            'items': []}


def clean(raw: Any, font_ok: Optional[Callable[[str], bool]] = None) -> dict:
    """The design with only what a design may hold, or DesignError saying what's
    wrong. font_ok(key) says whether a font exists (the ready ones by default)."""
    from certificate_pdf import FACES
    fonts = font_ok or (lambda key: key in FACES)
    if not isinstance(raw, dict) or not isinstance(raw.get('items'), list):
        raise DesignError("The design couldn't be read. Open the page again and try once more.")
    if len(raw['items']) > MAX_ITEMS:
        raise DesignError(f"A design can hold at most {MAX_ITEMS} items. Remove some and save again.")
    shape = _pick(raw.get('page'), PAGES, 'landscape')
    theme = raw.get('theme') if isinstance(raw.get('theme'), dict) else {}
    colours = theme.get('c') if isinstance(theme.get('c'), list) else []
    faces = theme.get('f') if isinstance(theme.get('f'), dict) else {}
    out = {'v': VERSION, 'page': shape, 'bg': paint(raw.get('bg'), '#ffffff') or '#ffffff',
           'theme': {'c': [colour(colours[i] if i < len(colours) else None, d) if not str(
               colours[i] if i < len(colours) else '').startswith('@') else d for i, d in enumerate(THEME_COLOURS)],
               'f': {k: faces[k] if isinstance(faces.get(k), str) and fonts(faces[k]) else d
                     for k, d in THEME_FONTS.items()}},
           'items': []}
    seen, paths = set(), 0
    width, height = PAGES[shape]
    for n, item in enumerate(raw['items']):
        if not isinstance(item, dict) or item.get('t') not in KINDS:
            continue
        key = item.get('id') if isinstance(item.get('id'), str) and _ID.match(item['id']) else f'i{n + 1}'
        while key in seen:
            key = f'{key[:30]}-{n + 1}'
        seen.add(key)
        kept = {'id': key, 't': item['t'], 'x': _num(item.get('x'), -4 * width, 5 * width, 0, 2),
                'y': _num(item.get('y'), -4 * height, 5 * height, 0, 2), 'w': _num(item.get('w'), 1, 8 * width, 100, 2),
                'h': _num(item.get('h'), 1, 8 * height, 40, 2)}
        turn = _num(item.get('r'), -36000, 36000, 0, 2)
        if turn % 360:
            kept['r'] = round(turn % 360, 2)
        if _num(item.get('o'), 0, 1, 1) != 1:
            kept['o'] = _num(item.get('o'), 0, 1, 1)
        for flag in ('fx', 'fy', 'lock', 'hide'):
            if item.get(flag):
                kept[flag] = 1
        if isinstance(item.get('g'), str) and _ID.match(item['g']):
            kept['g'] = item['g']
        if item.get('nm'):
            kept['nm'] = _words(item['nm'], 60)
        kept.update(_CLEAN[item['t']](item, fonts))
        paths += len(kept.get('d') or '')
        out['items'].append(kept)
    if paths > MAX_DOC_PATHS:
        raise DesignError("The drawn shapes of this design are too detailed. Remove some and save again.")
    if raw.get('about'):
        out['about'] = _words(raw['about'], 60)               # the template it was started from
    return out


def size(doc: dict):
    return PAGES[doc['page']]


# ── Theme ───────────────────────────────────────────────────────────────────

def resolve_colour(value: Optional[str], theme: dict) -> Optional[str]:
    """'#rrggbb' of a colour or a theme colour."""
    if isinstance(value, str) and value.startswith('@'):
        try:
            return theme['c'][int(value[1:]) - 1]
        except (IndexError, ValueError):
            return '#000000'
    return value


def resolve_font(key: str, theme: dict) -> str:
    return theme['f'].get(key[1:], 'noto') if key.startswith('@') else key


# ── Details inside a text ───────────────────────────────────────────────────

_FIELD = re.compile(r'\{\{\s*([a-z_]+)\s*\}\}')
_BRACKET = re.compile(r'\[([^\[\]]*)\]')


def fields_in(text: str) -> List[str]:
    """The details a text asks for, in order."""
    return [k for k in _FIELD.findall(text or '') if k in MERGE]


def fields_of(doc: dict) -> List[str]:
    out: List[str] = []
    for item in doc['items']:
        if item['t'] == 'text' and not item.get('hide'):
            out.extend(k for k in fields_in(item['text']) if k not in out)
    return out


def title_parts(title) -> Dict[str, str]:
    """A title for two lines: "Certificate" and "of Participation"; "Special
    Mention" reads "Certificate" and "of Special Mention"."""
    words = ' '.join(str(title or '').split())
    parts = re.fullmatch(r'(.+?) (of .+)', words, re.I)
    whole = (words, '') if words.lower() in ('', 'certificate') else ('Certificate', f'of {words}')
    return dict(zip(('title_first', 'title_rest'), parts.groups() if parts else whole))


def merged(text: str, values: Dict[str, Any]) -> List[tuple]:
    """[(piece, level), …] of a text with its details filled in: level 0 is
    plain, 1 a detail's value (but the WORDING ones), 2 words between **. Words in [square brackets]
    are left out when a detail inside them is empty (brackets without a detail
    stay), and a line on which nothing is left goes away."""
    if 'title' in values:
        values = dict(values, **title_parts(values['title']))

    def empty(key):
        return not str(values.get(key) or '').strip()

    def bracket(m):
        keys = fields_in(m.group(1))
        if not keys:
            return m.group(0)
        return '\x00' if any(empty(k) for k in keys) else m.group(1)
    lines = []
    for line in _BRACKET.sub(bracket, (text or '').replace('\r', '').replace('\x00', '')).split('\n'):
        left = _FIELD.sub(lambda m: '\x00' if m.group(1) in MERGE and empty(m.group(1)) else 'x', line)
        if '\x00' in left and not left.replace('\x00', '').strip(' ,.;*'):
            continue
        lines.append(line.replace('\x00', ''))
    out: List[tuple] = []

    def add(piece, level):
        if piece:
            if out and out[-1][1] == level:
                out[-1] = (out[-1][0] + piece, level)
            else:
                out.append((piece, level))
    loud = False
    for part in re.split(r'(\*\*|\{\{\s*[a-z_]+\s*\}\})', '\n'.join(lines)):
        if part == '**':
            loud = not loud
            continue
        m = _FIELD.fullmatch(part)
        if m and m.group(1) in MERGE:
            add(unicodedata.normalize('NFC', ' '.join(str(values.get(m.group(1)) or '').split())),
                2 if loud else 0 if m.group(1) in WORDING else 1)
        else:
            add(unicodedata.normalize('NFC', part), 2 if loud else 0)
    return tidy(out)


def tidy(pieces: List[tuple]) -> List[tuple]:
    """Without the double spaces and the space before a comma or full stop that
    a left-out part leaves behind."""
    out: List[tuple] = []
    last = '\n'
    for piece, strong in pieces:
        kept = ''
        for ch in piece.replace('\r', ''):
            if ch == '\t':
                ch = ' '
            if ch == ' ' and last in ' \n':
                continue
            if ch in ',.;' and last == ' ' and (kept or out):
                if kept:
                    kept = kept[:-1]
                elif out[-1][0].endswith(' '):
                    out[-1] = (out[-1][0][:-1], out[-1][1])
            kept += ch
            last = ch
        if kept:
            out.append((kept, strong))
    return [p for p in out if p[0]]


def samples() -> Dict[str, str]:
    return {k: example for k, (_label, example) in MERGE.items()}
