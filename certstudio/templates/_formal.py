"""
certstudio/templates/_formal.py — the arrangements of the professional certificates (UPG-824).

Quiet, official pages: borders of fine lines, panels, seals and letterheads. A
Formal page is a Scene whose words are its own (“Certificate of Internship”,
“has successfully completed …”), with an emblem where an event has its picture.
`FORMAL` has every arrangement by its name.
"""
import math
import re

from .. import document
from ._scene import FOOT_TALL, SCRIPT, Scene, width
from ._page import metal

FORMAL = {}
GOLD = metal('@2', '#8a6417', '#f8e9b4')


def formal(draw):
    FORMAL[draw.__name__] = draw
    return draw


class Formal(Scene):
    """One professional certificate. `big` and `rest` are the two parts of its title."""

    def __init__(self, shape, colours, style, n, emblem, big, rest, sentence, event, given, turned=False):
        super().__init__(shape, colours, style, n, emblem, event, given, turned)
        self.big, self.rest, self.sentence = big, rest, sentence
        self.whole = f'{big} {rest}'.strip()

    def emblem(self, x, y, size, c=None, nm='Emblem', **more):
        """The small drawing that says what the certificate is for, with its middle at x, y."""
        self.art(self.key, x - size / 2, y - size / 2, size, c or ['@5' if self.dark else '@1', '@2'], nm, h=size, **more)

    def _sentence_height(self, w, size):
        """Room for the sentence with its usual details, and one line more for a long name."""
        told = dict(document.samples(), event=self.event)
        words = re.sub(r'\{\{(\w+)\}\}', lambda m: told.get(m[1], ''), re.sub(r'[\[\]]|\*\*', '', self.sentence))
        lines = sum(math.ceil(width(self.fonts['body'], part, True) * size * 1.04 / w) for part in words.split('\n'))
        return round((lines + (0.6 if lines < 3 else 0.2)) * size * 1.5)

    def _title_rows(self, x, w, al, size, how):
        look = dict(self.set[3])
        upper = look.get('case') == 'upper'
        if how == 'label':
            return [(24, 1.2, lambda y: self.text('Title', self.whole, x, y, w, 24, self.fitted(self.whole.upper(), w * 0.97, 15, '@body', True, 180),
                                                 '@body', self.lead, al, one=1, case='upper', b=1, ls=180))]
        words = self.whole if how == 'one' else self.big
        size = self.fitted(words.upper() if upper else words, w * 0.97, size, bold=look.get('b'), spread=look.get('ls', 0))
        rows = [(size * 1.22, 0.2 if how == 'two' and self.rest else 1,
                 lambda y: self.text('Title', words, x, y, w, size * 1.22, size, '@head', self.ink, al, one=1, **look))]
        if how == 'two' and self.rest:
            small = self.fitted(self.rest.upper(), w * 0.96, 16, '@body', True, 160)
            rows.append((22, 1.1, lambda y: self.text('Title, second line', self.rest, x, y, w, 22, small, '@body', self.lead, al, one=1,
                                                     case='upper', b=1, ls=160)))
        return rows

    def say(self, x, w, top, bottom, al='c', size=50, name=54, logo=176, how='two', line=None, only=None, dark=None, text=14.5):
        """Everything that is read, from the logo to the sentence. `only`: 'head' the logo and the title, 'body' the rest."""
        was, night, x, self.as_is = self.as_is, self.dark, self.at(x, w), True
        self.dark = night if dark is None else dark
        ink, soft = self.ink, self.soft
        if self.tall:                                  # an upright page has the height for larger words
            name, text, logo = name * 1.14, text + 1.5, logo and logo * 1.1
        high = round((66 if self.fonts['script'] in SCRIPT else 58) * (1.14 if self.tall else 1))
        room = self._sentence_height(w, text)
        head = self._title_rows(x, w, al, size, how)
        if logo:
            head.insert(0, self._logo_row(x, w, al, logo))
        body = [(19, 0.25, lambda y: self.text('Given to', self.given, x, y, w, 19, text - 1, fill=soft, al=al)),
                (high, 0.3, lambda y: self.person(x, y, w, high, name, al, ink)),
                self._line_row(x, w, al, line),
                (room, 0, lambda y: self.text('What for', self.sentence, x, y, w, room, text, fill=soft, al=al, lh=1.5, merge={'c': ink}))]
        self._spread(head if only == 'head' else body if only == 'body' else head + body, top, bottom, 30 if self.tall else 17)
        self.as_is, self.dark = was, night

    def seal(self, key, x, y, size, c=('@2', '@1'), nm='Seal'):
        self.art(key, x - size / 2, y - size / 2, size, list(c), nm)


# ── Wide pages ──────────────────────────────────────────────────────────────

@formal
def guilloche(p):
    """Fine lines round the page as on a bond, a rose of lines behind the words."""
    p.art(p.pick('guilloche-rose', 'guilloche-star'), 261, 118, 320, ['@6', '@6'], 'Fine lines', h=320, o=0.16)
    p.frame((12, 1.2, '@1'), (17, 14, '@1'), (37, 1, GOLD), motif={'edge': 'edge-guilloche', 'corner': None, 'size': 40, 'es': 14, 'in': 17,
                                                                   'c': ['@2', '@5']})
    p.say(131, 580, 58, 430)
    p.row(64, 714, 446)


@formal
def sidebar(p):
    """A dark panel with the logo, the emblem in rings, and what it is for; the words beside it."""
    p.rect('Panel', 0, 0, 232, 595, '@1')
    p.pattern(p.pick('pattern-diamonds', 'pattern-hexagons', 'pattern-weave'), 0, 0, 232, 595, 30, ['@5'], o=0.07)
    p.rect('Gold line', 232, 0, 5, 595, GOLD)
    p.rings(116, 292, 92, c='@2', sw=1, o=0.6)
    p.rings(116, 292, 84, c='@2', sw=2.4, o=1)
    p.emblem(116, 292, 88, ['@5', '@2'])
    p.as_is = True
    p.logo(p.at(116), 52, 178, 'logo-light', 'c')
    p.as_is = False
    p.art('divider-diamond', 46, 422, 140, ['@2', '@2'])
    p.say(276, 516, 52, 432, 'l', logo=0, line='short')
    p.row(276, 516, 450, 'l')


@formal
def bevel(p):
    """Slanted bands across two corners, as on a company's letter."""
    p.path('Upper band', 'M842 0V196L590 0Z', '@1')
    p.path('Upper band, light', 'M590 0L842 196V222L556 0Z', GOLD)
    p.path('Upper band, second', 'M556 0L842 222V240L532 0Z', '@6', o=0.45)
    p.path('Lower band', 'M0 595V440L200 595Z', '@1')
    p.path('Lower band, light', 'M200 595L0 440V418L228 595Z', GOLD)
    p.emblem(782, 52, 54, ['@5', '@2'])
    p.say(66, 560, 46, 424, 'l', line='short')
    p.row(236, 550, 452, 'l')


@formal
def halo(p):
    """A heavy double frame, the emblem on a seal that sits on its upper edge."""
    p.frame((26, 3, '@1'), (34, 1, GOLD), (39, 0.6, '@1'))
    for x, y in ((26, 26), (816, 26), (26, 569), (816, 569)):
        p.shape('Corner', p.pick('diamond', 'star8-square'), x - 12, y - 12, 24, 24, GOLD)
    p.disc(421, 52, 46, '@5', 'Paper behind the seal')
    p.stand(p.pick('seal28', 'seal-wave'), 421, 52, 82, '@1', 'Seal')
    p.rings(421, 52, 33, c='@2', sw=1.2, o=1)
    p.emblem(421, 52, 38, ['@5', '@2'])
    p.say(131, 580, 102, 432, logo=150, size=44, how='one')
    p.row(70, 702, 448)


@formal
def header(p):
    """A dark head with the title in light letters, and a seal that hangs over its edge."""
    p.rect('Head', 0, 0, 842, 178, '@1')
    p.pattern(p.pick('pattern-deco', 'pattern-circles', 'pattern-steps'), 0, 0, 842, 178, 38, ['@5'], o=0.07)
    p.rect('Gold line', 0, 178, 842, 5, GOLD)
    p.say(56, 560, 24, 164, 'l', only='head', dark=True, logo=170, size=46)
    p.disc(716, 180, 66, '@5', 'Paper behind the seal')
    p.stand('seal28', 716, 180, 118, '@2', 'Seal')
    p.disc(716, 180, 47, '@1', 'Middle of the seal')
    p.emblem(716, 180, 52, ['@5', '@2'])
    p.say(56, 570, 206, 432, 'l', only='body', line='thin')
    p.row(56, 730, 452, 'l')


@formal
def plain(p):
    """White paper, one strong line, large letters."""
    p.rect('Strong line', 48, 56, 6, 372, '@2')
    p.say(82, 560, 52, 430, 'l', size=56, line='thin')
    p.stand(p.pick('hexagon-soft', 'squircle', 'ellipse'), 734, 116, 108, '@2', 'Behind the emblem', o=0.13)
    p.emblem(734, 116, 60)
    p.rule(48, 446, 746, '@4', 0.6, o=0.5)
    p.row(48, 746, 460, 'l')


@formal
def ribboned(p):
    """A wide ribbon down the right side with a large medal on it."""
    p.rect('Ribbon', 650, 0, 118, 414, '@1')
    p.path('End of the ribbon', 'M650 414V452L709 420L768 452V414Z', '@1')
    p.rect('Ribbon, line', 660, 0, 3, 414, GOLD)
    p.rect('Ribbon, line', 755, 0, 3, 414, GOLD)
    p.frame((16, 1.1, '@2'))
    p.disc(709, 236, 84, '@5', 'Paper behind the medal')
    p.seal(p.pick('seal-laurel', 'seal-deco'), 709, 236, 156)
    p.emblem(709, 70, 56, ['@5', '@2'])
    p.say(56, 556, 46, 432, 'l', line='double')
    p.row(56, 730, 458, 'l')


@formal
def midnight(p):
    """A dark page in gold frames; the signatures stand on paper."""
    p.at_night()
    p.pattern(p.pick('pattern-deco', 'pattern-weave', 'pattern-cubes'), 0, 0, 842, 595, 46, ['@2'], o=0.07)
    p.frame((16, 2.2, GOLD), (24, 0.8, GOLD))
    p.art(p.pick('corner-deco-steps', 'corner-line-knot'), 30, 30, 84, ['@2', '@2'])
    p.art(p.pick('corner-deco-steps', 'corner-line-knot'), 728, 30, 84, ['@2', '@2'], fx=1)
    p.say(131, 580, 48, 424)
    p.light_row(62, 718, 450, 4)


@formal
def stream(p):
    """Long curves of colour down one side."""
    p.path('Curve, light', 'M842 0H604C700 120 726 330 646 595H842Z', '@6', o=0.3)
    p.path('Curve, gold', 'M842 0H646C732 130 748 330 678 595H842Z', GOLD)
    p.path('Curve', 'M842 0H660C746 130 762 330 692 595H842Z', '@1')
    p.disc(774, 150, 46, '@5', 'Behind the emblem')
    p.emblem(774, 150, 56)
    p.say(54, 570, 48, 430, 'l', line='mark')
    p.row(54, 610, 454, 'l')


@formal
def ledger(p):
    """Like a page of a register: the details in a row of boxes under the words."""
    p.rect('Top line', 0, 0, 842, 12, '@1')
    p.rect('Top line, gold', 0, 12, 842, 3, GOLD)
    p.say(56, 600, 42, 338, 'l', size=44, how='one', line='thin', text=14)
    p.stand(p.pick('octagon-soft', 'ellipse'), 734, 116, 104, '@1', 'Behind the emblem')
    p.emblem(734, 116, 58, ['@5', '@2'])
    p.as_is = True
    for n, (label, words) in enumerate((('Date', '{{date}}'), ('Department', '{{department}}'), ('Issued on', '{{issued_on}}'))):
        x = 56 + n * 246
        p.rect('Box', x, 356, 238, 58, '@2', o=0.12)
        p.rect('Box, line', x, 356, 3, 58, '@2')
        p.caps('Label', label, x + 14, 362, 214, 16, 8.5, '@body', p.lead, 'l', b=1)
        p.text('Detail', words, x + 14, 378, 214, 32, 12, fill='@1', al='l', b=1, lh=1.15)
    p.as_is = False
    p.row(56, 730, 446, 'l')


@formal
def cardinal(p):
    """A white sheet on a patterned ground, the emblem on a ribbon at its head."""
    p.rect('Ground', 0, 0, 842, 595, '@1')
    p.pattern(p.pick('pattern-hexagons', 'pattern-scales', 'pattern-diamonds'), 0, 0, 842, 595, 40, ['@2'], o=0.2)
    p.card(44, 38, 754, 519, 4)
    p.frame((52, 1, '@2'))
    p.shape('Tab', p.pick('gonfalon', 'bookmark'), 688, 38, 74, 112, '@1')
    p.emblem(725, 82, 42, ['@5', '@2'])
    p.say(156, 530, 66, 420, size=46)
    p.row(84, 674, 440)


@formal
def pillars(p):
    """Two columns of ornament at the sides."""
    for x in (0, 782):
        p.rect('Column', x, 0, 60, 595, '@1')
        p.upright(p.pick('edge-meander', 'edge-lace'), x + 12, 0, 36, 595, ['@2', '@2'])
    p.rect('Column line', 64, 0, 2, 595, GOLD)
    p.rect('Column line', 776, 0, 2, 595, GOLD)
    p.seal(p.pick('seal-star', 'seal-sunburst'), 700, 88, 92)
    p.say(141, 560, 40, 430, size=52)
    p.row(94, 654, 452)


@formal
def orbit(p):
    """Great circles from the left edge, the emblem in the middle one."""
    p.disc(20, 290, 246, '@2', 'Great circle', o=0.16)
    p.disc(20, 290, 212, '@1', 'Circle')
    p.rings(20, 290, 226, c='@2', sw=2.4, o=1)
    p.disc(118, 290, 70, '@5', 'Behind the emblem')
    p.emblem(118, 290, 84)
    p.say(310, 476, 48, 432, 'l', line='double')
    p.row(300, 490, 454, 'l')


@formal
def deco(p):
    """Art deco: steps in the corners, thin lines, all on the middle axis."""
    key = p.pick('corner-deco-steps', 'corner-deco-fan')
    for fx in (0, 1):
        for fy in (0, 1):
            p.art(key, 704 if fx else 18, 457 if fy else 18, 120, ['@1', '@2'], fx=fx or None, fy=fy or None)
    p.rule(150, 24, 542, GOLD, 2)
    p.rule(150, 30, 542, '@1', 0.7)
    p.rule(150, 571, 542, GOLD, 2)
    p.post(24, 150, 295, GOLD, 2)
    p.post(818, 150, 295, GOLD, 2)
    p.say(141, 560, 46, 420)
    p.art('divider-deco', 331, 424, 180, ['@2', '@1'])
    p.row(136, 570, 448)


@formal
def swiss(p):
    """Two columns and thin rules: what on the left, who and for what on the right."""
    p.rect('Square', 48, 48, 58, 58, '@1')
    p.emblem(77, 77, 38, ['@5', '@2'])
    p.as_is = True
    left, right = p.at(48, 220), p.at(300, 494)
    p.logo(right + 494, 58, 160, al='r')
    p.rule(48, 132, 746, '@1', 2)
    look = dict(p.set[3])
    longest = max(p.whole.split(), key=len)
    size = p.fitted(longest.upper() if look.get('case') == 'upper' else longest, 212, 34, bold=look.get('b'), spread=look.get('ls', 0))
    p.text('Title', p.whole, left, 150, 220, 160, size, '@head', '@1', 'l', va='t', lh=1.15, **look)
    p.as_is = False
    p.say(300, 494, 146, 418, 'l', logo=0, only='body', line='thin', name=58, text=15)
    p.as_is = True
    p.rule(48, 438, 746, '@4', 0.6)
    p.as_is = False
    p.row(48, 746, 456, 'l')


@formal
def shielded(p):
    """A large pale shield behind the words, a thin frame that opens for the emblem."""
    p.shape('Great shield', p.pick('shield', 'shield-round', 'shield-point'), 261, 84, 320, 370, '@2', o=0.09)
    p.path('Frame', 'M370 24H24V571H818V24H472', None, stroke=GOLD, sw=2)
    p.path('Inner frame', 'M364 31H31V564H811V31H478', None, stroke='@1', sw=0.7)
    p.emblem(421, 34, 52)
    p.say(131, 580, 72, 430)
    p.row(66, 710, 448)


@formal
def quarter(p):
    """Rounded blocks of colour in two corners."""
    p.path('Quarter', 'M0 0H214A214 214 0 0 1 0 214Z', '@1')
    p.path('Quarter, line', 'M226 0A226 226 0 0 1 0 226', None, stroke='@2', sw=4)
    p.path('Quarter below', 'M842 595H700A142 142 0 0 1 842 453Z', '@2')
    p.path('Quarter below, line', 'M688 595A154 154 0 0 1 842 441', None, stroke='@1', sw=3)
    p.emblem(82, 82, 92, ['@5', '@2'])
    p.say(196, 540, 44, 426)
    p.row(56, 620, 456, side='l')


# ── Upright pages ───────────────────────────────────────────────────────────

@formal
def letter(p):
    """A letter on the college's paper: the head, the words from the left, the signatures below."""
    p.as_is = True
    p.logo(52, 46, 196)
    p.text('Date of the letter', '{{issued_on}}', 343, 56, 200, 18, 11.5, fill='@4', al='r')
    p.rule(52, 112, 491, '@1', 1.6)
    p.rule(52, 116, 491, '@2', 0.8)
    p.as_is = False
    p.shape('Pale emblem', p.pick('shield', 'seal28'), 147, 296, 300, 330, '@2', o=0.06)
    p.say(52, 491, 142, 650, 'l', size=40, name=46, logo=0, how='one', line='thin', text=15.5)
    p.emblem(520, 660, 44)
    p.rect('Foot of the paper', 0, 824, 595, 18, '@1')
    p.rect('Foot of the paper, line', 0, 820, 595, 4, '@2')
    p.row(52, 491, 712, 'l')


@formal
def standing(p):
    """An upright diploma in a border of ornament, a seal at its head."""
    p.frame((14, 1.4, '@1'), (19, 16, '@1'), (41, 1, GOLD), motif={'edge': p.pick('edge-guilloche', 'edge-greek'), 'corner': None, 'size': 40, 'es': 16,
                                                                  'in': 19, 'c': ['@2', '@5']})
    p.stand('seal28', 297.5, 116, 96, GOLD, 'Seal')
    p.disc(297.5, 116, 38, '@1', 'Middle of the seal')
    p.emblem(297.5, 116, 44, ['@5', '@2'])
    p.say(72, 451, 178, 682, size=56)
    p.row(62, 471, 698)


@formal
def curtain(p):
    """A dark head that ends in a curve, the emblem on the curve."""
    p.path('Head, second', 'M0 0H595V232C430 300 165 300 0 232Z', '@2')
    p.path('Head', 'M0 0H595V218C430 286 165 286 0 218Z', '@1')
    p.disc(297.5, 268, 46, '@5', 'Paper behind the emblem')
    p.rings(297.5, 268, 41, c='@2', sw=2, o=1)
    p.emblem(297.5, 268, 46)
    p.say(52, 491, 42, 206, only='head', dark=True, size=50)
    p.say(62, 471, 332, 668, only='body', text=15.5)
    p.row(52, 491)


@formal
def spine(p):
    """A strip of pattern down one side, like the spine of a bound record."""
    p.rect('Spine', 0, 0, 76, 842, '@1')
    p.upright(p.pick('edge-guilloche', 'edge-diamonds'), 20, 0, 36, 842, ['@2', '@2'])
    p.rect('Spine line', 76, 0, 4, 842, GOLD)
    p.emblem(508, 78, 58)
    p.say(116, 432, 96, 670, 'l', size=62, line='short', text=15.5)
    p.row(112, 440)


@formal
def nightfall(p):
    """A dark upright page with a circle of thin lines behind the title."""
    p.at_night()
    p.rings(297.5, 232, 170, 178, 200, c='@2', sw=0.8, o=0.35)
    p.frame((18, 2, GOLD), (26, 0.7, GOLD))
    p.stand(p.pick('hexagon', 'octagon'), 297.5, 112, 86, '@2', 'Behind the emblem')
    p.emblem(297.5, 112, 50, ['@1', '@5'])
    p.say(72, 451, 172, 674, size=56, text=15.5)
    p.light_row(44, 507, 706, 4)


@formal
def record(p):
    """An upright record of training, with its details in a table."""
    p.rect('Head', 0, 0, 595, 14, '@1')
    p.rect('Head, line', 0, 14, 595, 3, '@2')
    p.say(56, 483, 44, 522, size=58, how='two', text=15)
    p.as_is = True
    for n, (label, words) in enumerate((('Programme', '{{event}}'), ('Date', '{{date}}'), ('Department', '{{department}}'))):
        y = 540 + n * 42
        p.rect('Row', 56, y, 483, 42, '@2' if n % 2 == 0 else '@5', o=0.12 if n % 2 == 0 else None)
        p.caps('Label', label, 72, y, 116, 42, 9, '@body', p.lead, 'l', b=1)
        p.text('Detail', words, 192, y + 3, 334, 36, 13, fill='@1', al='l', b=1, lh=1.15)
    p.as_is = False
    p.row(56, 483, 706)


@formal
def summit(p):
    """Wide slanted fields at the head and the foot."""
    p.path('Head, second', 'M0 0H595V120L0 214Z', '@2')
    p.path('Head', 'M0 0H595V102L0 196Z', '@1')
    p.path('Foot', 'M595 842H0V826L595 806Z', '@1')
    p.disc(500, 132, 50, '@5', 'Behind the emblem')
    p.rings(500, 132, 45, c='@2', sw=2, o=1)
    p.emblem(500, 132, 50)
    p.as_is = True
    p.logo(p.at(52, 190), 48, 190, 'logo-light')
    p.as_is = False
    p.say(52, 491, 214, 676, 'l', logo=0, size=66, line='short', text=15.5)
    p.row(52, 491, 696, 'l')


@formal
def framed(p):
    """A quiet upright page: corners of fine lines and a laurel round the emblem."""
    key = p.pick('corner-filigree', 'corner-scroll')
    for fx in (0, 1):
        for fy in (0, 1):
            p.art(key, 463 if fx else 22, 710 if fy else 22, 110, ['@1', '@2'], fx=fx or None, fy=fy or None)
    p.frame((14, 1.4, GOLD))
    p.art(p.pick('laurel-classic', 'laurel-slim'), 233.5, 52, 128, ['@2'])
    p.emblem(297.5, 106, 52)
    p.say(72, 451, 180, 668, size=56)
    p.row(80, 435, FOOT_TALL - 16)
