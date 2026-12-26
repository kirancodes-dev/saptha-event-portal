"""
certstudio/fonts.py — the fonts of a design, and how wide text is (UPG-800).

The ready fonts are certificate_pdf.FACES; an organiser's own TrueType fonts
join them. `Font` answers what both engines need: which letters a font has,
its ascent and descent, and the width of a piece of text.

Text is shaped with HarfBuzz, as in a browser. Ligatures and alternates of
Latin fonts stay off in both engines ("fi" stays f and i), so the words in the
PDF can be searched and copied; kerning is on. Kannada and Devanagari are
shaped fully.

`listing()` is what the browser gets as static/certstudio/fonts.json (built by
certstudio/build.py): labels, files, metrics and the letters each font has.
"""
import copy
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from reportlab.lib.abag import ABag
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import ShapedStr, shapeFragWord

import certificate_fonts
import certificate_pdf as base

DEFAULT = 'noto'
LATIN = {'kern': True, 'liga': False, 'clig': False, 'dlig': False, 'hlig': False, 'calt': False}
FULL = {'kern': True, 'liga': True, 'dlig': False}
# What the font panel calls each kind, and words a search finds
CATEGORIES = {'noto': 'Simple', 'poppins': 'Simple', 'montserrat': 'Simple', 'condensed': 'Simple',
              'playfair': 'Elegant', 'cinzel': 'Elegant', 'tinos': 'Elegant',
              'greatvibes': 'Script', 'dancing': 'Script', 'homemade': 'Script', 'jetbrains': 'Technical'}
NAMES = {'noto': 'Noto Sans', 'poppins': 'Poppins', 'montserrat': 'Montserrat', 'condensed': 'Roboto Condensed',
         'playfair': 'Playfair Display', 'cinzel': 'Cinzel', 'tinos': 'Tinos', 'greatvibes': 'Great Vibes',
         'dancing': 'Dancing Script', 'homemade': 'Homemade Apple', 'jetbrains': 'JetBrains Mono'}
WORDS = {'noto': 'clean plain', 'poppins': 'modern geometric', 'montserrat': 'modern wide', 'condensed': 'narrow sports',
         'playfair': 'serif didot headline', 'cinzel': 'roman capitals', 'tinos': 'times new roman serif', 'greatvibes': 'name flowing wedding',
         'dancing': 'handwriting', 'homemade': 'signature handwriting', 'jetbrains': 'code mono typewriter'}
CATEGORIES.update((key, more[1]) for key, more in certificate_fonts.MORE.items())
NAMES.update((key, more[0]) for key, more in certificate_fonts.MORE.items())
WORDS.update((key, more[3]) for key, more in certificate_fonts.MORE.items())


class Font:
    """One font of a design: the names ReportLab knows it by, its metrics and its letters."""

    def __init__(self, key: str, regular: str, bold: Optional[str]):
        self.key, self.regular, self.bold = key, regular, bold or regular
        self.has_bold = bool(bold)
        face = pdfmetrics.getFont(regular).face
        self.ascent, self.descent = face.ascent / 1000, -face.descent / 1000
        self.chars = frozenset(c for c in face.charToGlyph if not 0xE000 <= c <= 0xF8FF)

    def has(self, ch: str) -> bool:
        return ord(ch) in self.chars

    def name(self, bold: bool) -> str:
        return self.bold if bold else self.regular


_fonts: Dict[str, Font] = {}


def _builtin(key: str) -> Font:
    if key not in _fonts:
        base._register_fonts()
        if key in ('noto', 'kannada', 'devanagari'):
            name = base._FONTS['latin' if key == 'noto' else key]
            _fonts[key] = Font(key, name, name + '-Bold')
        else:
            face = base.builtin_face(key)
            _fonts[key] = Font(key, face.regular, face.bold if face.bold != face.regular else None)
    return _fonts[key]


def font(key: str, own: Optional[dict] = None) -> Font:
    """The font of this key: a ready one, or one of `own` (key → its stored
    entry); the default when it isn't there or can't be read."""
    if key in base.FACES:
        return _builtin(key)
    entry = (own or {}).get(key)
    if entry:
        name = f"own-{entry.get('sha256')}"
        if name not in _fonts:
            face = base.uploaded_face(entry)
            if face is None:
                return _builtin(DEFAULT)
            _fonts[name] = Font(key, face.regular, None)
        found = _fonts[name]
        if found.key != key:                    # the same file, uploaded by two people
            found = copy.copy(found)
            found.key = key
        return found
    return _builtin(DEFAULT)


def fallback(kind: str) -> Font:
    """The font for a run of this kind: 'n' Noto Sans, 'k' Kannada, 'd' Devanagari."""
    return _builtin({'n': 'noto', 'k': 'kannada', 'd': 'devanagari'}[kind])


@lru_cache(maxsize=20000)
def shaped(text: str, name: str, indic: bool = False) -> Tuple[object, float]:
    """(what to draw, its width at size 1) for text in one registered font."""
    if not text:
        return text, 0.0
    word = [pdfmetrics.stringWidth(text, name, 1000), (ABag(fontName=name, fontSize=1000), text)]
    drawn = shapeFragWord(word, features=dict(FULL if indic else LATIN))[1][1]
    if isinstance(drawn, ShapedStr):
        return drawn, sum(d.x_advance for d in drawn.__shapeData__) / 1000
    return drawn, pdfmetrics.stringWidth(drawn, name, 1000) / 1000


def ranges(chars) -> List[List[int]]:
    """[[first, last], …] of a set of character codes."""
    out: List[List[int]] = []
    for code in sorted(chars):
        if out and code == out[-1][1] + 1:
            out[-1][1] = code
        else:
            out.append([code, code])
    return out


def entry(f: Font, *, name: str, category: str, url: str, bold_url: str = '', own: bool = False) -> dict:
    """What the browser needs to know of a font."""
    return {'key': f.key, 'name': name, 'cat': category, 'url': url, 'bold': bold_url, 'own': own,
            'asc': round(f.ascent, 4), 'desc': round(f.descent, 4), 'has': ranges(f.chars)}


def listing() -> dict:
    """fonts.json: the ready fonts, and the three every design falls back on."""
    url = '/static/fonts/certificate/'
    ready = []
    for row, (key, (_label, regular, bold)) in enumerate(base.FACES.items()):
        ready.append(dict(entry(_builtin(key), name=NAMES[key], category=CATEGORIES[key], url=url + regular,
                                bold_url=url + bold if bold else ''), k=WORDS[key], row=row))
    back = {}
    for kind, key in (('n', 'noto'), ('k', 'kannada'), ('d', 'devanagari')):
        file = base._FILES['latin' if key == 'noto' else key]
        back[kind] = entry(_builtin(key), name=file, category='', url=f'{url}{file}-Regular.ttf',
                           bold_url=f'{url}{file}-Bold.ttf')
    return {'default': DEFAULT, 'fonts': ready, 'fallback': back}
