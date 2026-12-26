"""
certstudio/templates/event_set.py — a hundred certificates, each for one event: its own picture and colours (UPG-802).

Eighteen arrangements of the page, each in a cultural, a technical and a sports
dress. Every arrangement keeps a place for the QR code where nothing else may
come: beside the signatures, or on a light plate in the coloured panel.
"""
import math
import re

from .. import checks, library
from ._page import PLACES, Page, ready

CULTURE, TECH, SPORT = 'Culture', 'Tech', 'Sports'
MOTIF = ['@1', '@2', '@5', '@6']                # the colours of a picture: main, accent, paper, second accent
ON_DARK = ['@5', '@2', '@1', '@6']
FOOT = 452                                      # where the signature row begins; it is 88 high

GIVEN = {'took part': 'This certificate is presented to', 'won': 'This certificate is proudly presented to',
         'excelled': 'This certificate is awarded to'}
FOR = {'took part': 'participation completion extension volunteer coordinator organiser judge speaker',
       'won': PLACES + ' merit', 'excelled': 'merit special_mention position'}
DRESS = {
    CULTURE: {'fonts': [('tinos', 'tinos', 'greatvibes'), ('playfair', 'tinos', 'playfair')], 'mark': 'star8',
              'ornament': ['event-mandala-12', 'event-mandala-14', 'event-mandala-16'], 'bracket': 'event-bracket-festive',
              'title': {'case': 'upper', 'ls': 40}, 'rest': {'case': 'upper', 'ls': 190, 'b': 1}, 'size': 1, 'body': 1.12, 'gap': 130},
    TECH: {'fonts': [('montserrat', 'poppins', 'montserrat'), ('poppins', 'poppins', 'poppins')], 'mark': 'hexagon',
           'ornament': ['event-circuit'], 'bracket': 'event-bracket-circuit', 'title': {'b': 1, 'ls': -15},
           'rest': {'b': 1, 'ls': 10}, 'size': 0.95, 'body': 0.96, 'gap': 92},
    SPORT: {'fonts': [('condensed', 'montserrat', 'condensed'), ('montserrat', 'montserrat', 'playfair')], 'mark': 'diamond',
            'ornament': ['event-swoosh'], 'bracket': 'event-bracket-sport', 'title': {'case': 'upper', 'b': 1, 'i': 1},
            'rest': {'case': 'upper', 'b': 1, 'i': 1, 'ls': 90}, 'size': 1.02, 'body': 0.95, 'gap': 122},
}
ORIGIN = {'event-circuit': (2, 14), 'event-circuit-corner': (1, 9), 'event-circuit-small': (1, 8), 'event-swoosh': (42, 112),
          'event-stripes': (60, 0), 'event-laurel': (180, 155)}      # where a drawing's own 0,0 is in it


class Sheet(Page):
    """A page in one of the three dresses."""

    def __init__(self, dress, colours, motif, given, n):
        main, accent, paper, second = colours.split()
        soft = {CULTURE: '#6a5c56', TECH: '#55606f', SPORT: '#5a6170'}[dress]
        self.look = DRESS[dress]
        super().__init__('landscape', f'{main} {accent} {main} {soft} {paper} {second}',
                         self.look['fonts'][n % len(self.look['fonts'])])
        self.dress, self.motif, self.given, self.n = dress, motif, given, n
        self.dark = False

    def at_night(self):
        """A dark page: light words, and the accent made lighter until it can be read there."""
        self.doc['bg'], self.dark = '@1', True
        c = self.doc['theme']['c']
        main, accent, paper = (tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for v in (c[0], c[1], c[4]))
        while checks.contrast(accent, main) < 5:
            accent = tuple(round(a + (b - a) * 0.08) for a, b in zip(accent, paper))
        c[1] = '#%02x%02x%02x' % accent

    # ── Drawing ──
    def put(self, key, x, y, scale, turn=0, c=None, nm=None, **more):
        """A drawing with its own starting point at x, y."""
        wide, high = library.piece(key)['vb']
        ox, oy = ORIGIN.get(key, (0, 0))
        dx, dy, a = (wide / 2 - ox) * scale, (high / 2 - oy) * scale, math.radians(turn)
        cx, cy = x + dx * math.cos(a) - dy * math.sin(a), y + dx * math.sin(a) + dy * math.cos(a)
        self.art(key, cx - wide * scale / 2, cy - high * scale / 2, wide * scale, c or MOTIF, nm, h=high * scale,
                 r=turn % 360 or None, **more)

    def picture(self, x, y, size, c=None, nm='Event picture', **more):
        """The event's picture with its middle at x, y."""
        wide = size * library.piece(self.motif)['vb'][0] / 400
        self.art(self.motif, x - wide / 2, y - wide / 2, wide, c or MOTIF, nm, **more)

    def medallion(self, x, y, r):
        """The picture in a circle of paper with two lines round it."""
        self.shape('Circle', 'ellipse', x - r, y - r, 2 * r, 2 * r, '@5', stroke='@2', sw=1.7)
        self.shape('Circle line', 'ellipse', x - r + 5, y - r + 5, 2 * r - 10, 2 * r - 10, stroke='@2', sw=0.6)
        self.picture(x, y, 1.56 * r)

    def rings(self, x, y, *radii, o=0.42):
        for r in radii:
            self.shape('Ring', 'ellipse', x - r, y - r, 2 * r, 2 * r, stroke='@2', sw=0.85, o=o)

    def ornament(self, x, y, size, turn=0, o=0.8):
        """The dress's ornament: a mandala with its middle at x, y, or lines that start there."""
        key = self.look['ornament'][self.n % len(self.look['ornament'])]
        if self.dress == CULTURE:
            self.art(key, x - size / 2, y - size / 2, size, ON_DARK if self.dark else MOTIF, 'Ornament', o=o)
        else:
            self.put(key, x, y, size * 0.00173, turn, ON_DARK if self.dark else MOTIF, 'Ornament', o=o)

    def sides(self, y, size, o=0.76):
        """Half an ornament at the left and at the right edge."""
        if self.dress == SPORT:
            for x in (size * 0.13, self.w - size * 0.36):
                self.put('event-stripes', x, y - size * 0.1, size * 0.0021, 0, ON_DARK if self.dark else MOTIF, 'Stripes', o=o)
        elif self.dress == TECH:
            self.ornament(0, y + size * 0.3, size, -90, o)
            self.ornament(self.w, y - size * 0.3, size, 90, o)
        else:
            self.ornament(0, y, size, o=o)
            self.ornament(self.w, y, size, o=o)

    def brackets(self, inset, where='abcd'):
        """A corner piece in the corners named: a top left, b top right, c bottom right, d bottom left."""
        far, low, c = self.w - inset, self.h - inset, ON_DARK if self.dark else MOTIF
        for corner, (x, y, turn) in zip('abcd', ((inset, inset, 0), (far, inset, 90), (far, low, 180), (inset, low, 270))):
            if corner in where:
                self.put(self.look['bracket'], x, y, 0.5, turn, c, 'Corner')

    def mark(self, x, y, size=8):
        self.shape('Mark', self.look['mark'], x - size / 2, y - size / 2, size, size, '@2')

    # ── Words ──
    def words(self, x, w, top=44, bottom=436, al='c', title=60, name=56, logo=182):
        """Everything that is read, from the logo to the date, spread evenly from top to bottom."""
        ink, soft = ('@5', '@5') if self.dark else ('@1', '@4')
        size, body, sport = title * self.look['size'], self.look['body'], self.dress == SPORT
        strong = self.dress != CULTURE or self.n % 2 == 1
        name = name * {'greatvibes': 1.08, 'condensed': 0.92}.get(self.fonts['script'], 0.82)
        heights = [logo / 4.089 if logo else 0, size * 1.12, 23, 18, 62, 10, 19, 33, 38]
        gaps = [1.1 if logo else 0, 0.1, 0.9, 0.25, 0.3, 0.75, 0.15, 0.3]
        one = (bottom - top - sum(heights)) / sum(gaps)
        at, y = [], top
        for h, gap in zip(heights, gaps + [0]):
            at.append(y)
            y += h + gap * one
        left = {'l': x, 'c': x + w / 2}[al]
        if logo:
            self.logo(left, at[0], logo, 'logo-light' if self.dark else 'logo', al)
        self.text('Title', '{{title_first}}', x, at[1], w, heights[1], round(size, 1), '@head', ink, al, one=1,
                  **dict(self.look['title'], **({'b': 1} if strong else {})))
        self.text('Title, second line', '[{{title_rest}}]', x, at[2], w, 23, round(17.5 * self.look['size'], 1), '@head', '@2', al,
                  one=1, **self.look['rest'])
        self.text('Given to', self.given, x, at[3], w, 18, round(13 * body, 1), fill=soft, al=al,
                  i=1 if self.dress == CULTURE else None)
        self.name(x, at[4], w, 62, name, '@script', ink, al, b=1 if strong else None,
                  i=1 if sport or self.fonts['script'] == 'playfair' else None)
        middle = at[5] + 5
        if al == 'c':
            for side in (-1, 1):
                self.rule(left + side * 105 - 87, middle, 174, sw=1.1)
                self.rule(left + side * (self.look['gap'] + 22) - 22, at[2] + 11.5, 44, sw=1.1)
            self.mark(left, middle)
        else:
            self.rule(x, middle, w * 0.82, sw=1.4)
            self.rule(x, middle, 62, sw=4, nm='Thick line')
        self.text('For', '{{phrase}}', x, at[6], w, 19, round(14 * body, 1), fill=ink, al=al)
        self.text('Event', '{{event}}', x, at[7], w, 33, round(26 * (1 if self.dress == CULTURE else 0.92), 1),
                  '@head' if self.dress != CULTURE else 'playfair', '@2' if self.dress == TECH and not self.dark else ink, al,
                  one=1, b=1, i=1 if self.dress != TECH else None)
        self.text('Details', '[organised by the {{department}}]\n[held on **{{date}}**]', x, at[8], w, 38, round(12.5 * body, 1),
                  fill=soft, al=al, lh=1.35)

    # ── The place of the QR code ──
    def plate(self, x, y=440, w=104):
        """The code on a light plate of its own, with its middle at x."""
        self.rect('QR plate', x - w / 2, y, w, 106, '@5', stroke='@2', sw=1, rad=7)
        self.code(x - 34, y + 7, 68, fg='@1', c='@4', small=6.9)

    def signed(self, x, w, y=FOOT, al='c'):
        """The signatures; a single one stands under the words (al 'l') or in the middle."""
        self.signs(x, y, w, c='@1', line='@1', size=12, size2=9, gap=16, al=al)

    def row(self, x, w, y=FOOT, al='c'):
        """The signatures, and the code in its own column at their right."""
        self.foot(x, y, w, 'r', gap=16, al=al, c='@1', line='@1', size=12, size2=9)

    def sealed_row(self, x, w, seal, y=FOOT):
        """The picture as a seal at the left, the signatures in the middle, the code at the right."""
        seal(x + 42, y + 43)
        self.signed(x + 100, w - 206, y)
        self.code(x + w - 78, y, 66)

    def light_foot(self, x, w, seal=None):
        """On a dark page signatures and the code stand on a strip of paper."""
        self.rect('Light strip', x, 440, w, 108, '@5', stroke='@2', sw=1.2, rad=8)
        if seal:
            self.sealed_row(x + 16, w - 32, seal, 449)
        else:
            self.row(x + 18, w - 30, 449)


# ── The eighteen arrangements ───────────────────────────────────────────────

def illustrated(p):
    """A large picture beside the words."""
    if p.dress == CULTURE:
        p.ornament(82, 270, 422, o=0.2)
        p.ornament(p.w, 0, 200)
        p.ornament(20, 578, 130)
        p.frame((12, 2.3, '@2'), (19, 0.8, '@2'))
        p.picture(140, 300, 268)
        p.words(272, 500)
        p.row(276, 506)
        return
    if p.dress == TECH:
        p.pattern('pattern-grid', 540, 60, 302, 400, 24, ['@1', '@1'], o=0.1)
        p.put('event-circuit', p.w, 30, 0.7, 90, nm='Circuit', o=0.7)
    else:
        for n, c in enumerate(('@1', '@2', '@6')):
            y = n * 13
            p.path('Track line', f'M470 {418 + y}C560 {400 + y} 650 {356 + y} 842 {338 + y}V{344 + y}C650 {364 + y} 560 {408 + y} '
                                 f'470 {422 + y}Z', c)
        p.pattern('pattern-dots', 640, 24, 180, 170, 18, ['@2', '@2'], o=0.35)
    p.rect('Edge', p.w - 9, 0, 9, p.h, '@2')
    p.rect('Edge line', p.w - 14, 0, 2.5, p.h, '@1')
    p.picture(674, 250, 292)
    p.words(48, 470, al='l')
    p.row(48, 748, al='l')


def horizon(p):
    """A curved panel at the right with the picture on it."""
    p.path('Panel', 'M568 0H842V595H684Q448 300 568 0Z', '@1')
    p.path('Curve', 'M554 0Q432 300 669 595', None, stroke='@2', sw=4.5)
    p.rings(738, 236, 182, 194, 206)
    p.medallion(684, 236, 132)
    p.rect('Tab', 0, 0, 25, 135, '@2')
    p.words(48, 424, al='l')
    p.signed(48, 466, al='l')
    p.plate(764)


def diptych(p):
    """A card of paper on a dark sheet, with a dark strip at its right."""
    p.rect('Sheet', 16, 16, 810, 563, '@1', rad=7)
    p.ornament(717 if p.dress != SPORT else 622, 8, 214)
    p.rect('Card', 27, 27, 582, 541, '@5', rad=5)
    p.rect('Card line', 34, 34, 568, 527, stroke='@2', sw=1.1, rad=4)
    p.post(717, 90, 340, '@6', 1.1)
    p.medallion(717, 250, 92)
    p.words(76, 484, top=50)
    p.signed(66, 504)
    p.plate(717)


def crown(p, dark=False):
    """The picture as a crest at the top."""
    if dark:
        p.at_night()
    p.ornament(0, 0, 309)
    if not dark:
        p.ornament(p.w, p.h, 200 if p.dress != SPORT else 120, 180)
    p.frame((17, 1.1, '@2'), (24, 0.6, '@2'))
    for x in (200, 478):
        p.rule(x, 69, 164, sw=1.1)
    p.medallion(p.cx, 69, 36)
    p.words(130, 582, top=114, bottom=430, logo=138, title=46, name=52)
    if dark:
        p.light_foot(100, 642)
    else:
        p.foot(74, FOOT, 640, 'l', gap=16, al='c', c='@1', line='@1', size=12, size2=9)


def medallion(p):
    """A heavy border, an ornament at each side, the picture as a seal."""
    p.sides(270, 270)
    p.frame((12, 3.4, '@1'), (21, 1.1, '@2'))
    p.brackets(28)
    p.words(148, 546)
    p.sealed_row(112, 618, _wreath(p))


def _wreath(p, r=30):
    def seal(x, y):
        p.put('event-laurel', x, y + 2, 0.262, nm='Laurel', c=['@1', '@2', '@5', '@6'])
        p.medallion(x, y, r)
    return seal


def offset(p):
    """A slanted panel at the left."""
    p.path('Panel', 'M0 0H298L244 595H0Z', '@1')
    p.path('Slant', 'M268 0H310L256 595H214Z', '@2')
    p.path('Slant line', 'M316 0H319L265 595H262Z', '@6')
    p.ornament(13, -5, 250)
    p.medallion(128, 246, 106)
    p.rect('Bar', 747, 22, 55, 7, '@2')
    p.rect('Short bar', 774, 35, 28, 4, '@6')
    p.words(338, 456, al='l')
    p.signed(338, 462, al='l')
    p.plate(112)


def banner(p):
    """A dark band across the top with the picture and the logo."""
    p.rect('Band', 0, 0, p.w, 111, '@1')
    p.ornament(p.w, 0, 232 if p.dress != SPORT else 150, 90)
    p.rect('Band line', 0, 111, p.w, 5, '@2')
    p.ornament(0, p.h, 170, -90)
    p.medallion(100, 56, 48)
    p.logo(p.cx, 33, 190, 'logo-light', 'c')
    p.words(131, 580, top=146, bottom=436, logo=0)
    p.row(128, 612)


def orbit(p, dark=False):
    """Rings and the picture, very faint, behind the words."""
    if dark:
        p.at_night()
    p.rings(p.cx, 289, 150, 180, 210, 240, 270, o=0.16)
    p.picture(p.cx, 270, 330, ON_DARK if dark else None, 'Faint picture', o=0.07)
    p.frame((16, 1.7, '@2'), (23, 0.6, '@2'))
    p.brackets(30, 'ab' if dark else 'abcd')
    p.words(141, 560, top=48, bottom=426 if dark else 436)
    if dark:
        p.light_foot(100, 642, _wreath(p, 29))
    else:
        p.sealed_row(112, 618, _wreath(p))


def vault(p):
    """A tall arch at the right."""
    p.path('Arch', 'M557 0H811V440A127 127 0 0 1 684 567A127 127 0 0 1 557 440Z', '@1', stroke='@2', sw=1.7)
    p.path('Arch line', 'M565 0V440A119 119 0 0 0 684 559A119 119 0 0 0 803 440V0', None, stroke='@2', sw=1.1)
    for x, c in ((664, '@2'), (684, '@5'), (704, '@2')):
        p.shape('Diamond', 'diamond', x - 5, 50, 10, 10, c)
    p.rings(684, 206, 113, o=0.85)
    p.medallion(684, 206, 102)
    p.words(48, 462, al='l')
    p.signed(48, 478, al='l')
    p.plate(684, 416)


def cornerstone(p):
    """The picture in the top right corner, ornaments in two others."""
    p.frame((16, 1.1, '@2'), (20.5, 0.6, '@2'))
    p.ornament(0, 0, 237)
    p.ornament(0, p.h, 196, -90)
    p.brackets(26, 'b')
    p.picture(706, 122, 116)
    p.words(144, 508)
    p.row(128, 652)


def cameo(p):
    """A narrow band at the left with the picture over its edge."""
    p.rect('Band', 0, 0, 118, p.h, '@1')
    if p.dress == SPORT:
        p.ornament(0, 0, 160)
        p.ornament(118, p.h, 160, 180)
    else:
        p.ornament(60, 0, 240)
        p.ornament(60, p.h, 240, 180)
    p.rect('Edge', 0, 0, 14, p.h, '@2')
    p.rect('Band line', 121, 0, 4.5, p.h, '@2')
    for y in (30, 565):
        p.rule(160, y, 640, sw=1.1)
    p.medallion(108, 291, 82)
    p.words(222, 550, top=48)
    p.row(196, 610)


def parade(p):
    """Bars at both edges, the picture over wide rings."""
    p.rect('Bar', 0, 0, 15, p.h, '@1')
    p.rect('Bar line', 17, 0, 4.5, p.h, '@2')
    p.rings(712, 226, 148, 160, 172, 184)
    p.rect('Strip', 803, 0, 39, p.h, '@1')
    p.rect('Strip line', 795, 0, 4, p.h, '@2')
    p.rect('Thin strip line', 790, 0, 3, p.h, '@6')
    p.medallion(660, 226, 122)
    p.words(52, 470, al='l')
    p.row(52, 720, al='l')


def column(p):
    """A wide panel at the left."""
    p.rect('Panel', 0, 0, 229, p.h, '@1')
    p.rect('Panel line', 10, 11, 209, 573, stroke='@2', sw=1.1)
    p.ornament(114 if p.dress != SPORT else 44, 0, 214, o=1)
    p.rect('Edge', 240, 0, 3, p.h, '@2')
    p.rings(114.5, 246, 101, o=0.85)
    p.medallion(114.5, 246, 90)
    p.brackets(26, 'bc')
    p.words(292, 474)
    p.signed(286, 486)
    p.plate(114.5)


def midnight(p):
    """A dark page; the signatures and the code on a strip of paper."""
    p.at_night()
    p.sides(262, 290)
    p.frame((14, 2.3, '@2'), (21, 0.6, '@2'))
    p.brackets(34, 'ab')
    p.words(150, 542, bottom=426, top=48)
    p.light_foot(92, 658, lambda x, y: p.medallion(x, y, 37))


def etching(p):
    """Two thin borders with an ornament in every corner."""
    low = 180 if p.dress != SPORT else 110
    for x, y, size, turn in ((0, 0, 265, 0), (p.w, 0, 265, 90), (p.w, p.h, low, 180), (0, p.h, low, 270)):
        p.ornament(x, y, size, turn, 0.76)
    p.frame((12, 1.1, '@1'), (30, 1.1, '@2'))
    p.words(141, 560)
    p.rule(236, 99, 160, sw=0.6)
    p.rule(446, 99, 160, sw=0.6)
    p.mark(p.cx, 99, 9)
    p.sealed_row(118, 606, lambda x, y: p.picture(x, y, 76))


def tribune(p):
    """A pennant with the picture and three stars."""
    p.rect('Ground', 0, 566, p.w, 29, '@1')
    p.rect('Ground line', 0, 560, p.w, 6, '@2')
    p.path('Pennant', 'M605 0H811V360L708 428L605 360Z', '@1')
    p.path('Pennant line', 'M616 0V354L708 415L800 354V0', None, stroke='@2', sw=2.3)
    for x, h in ((676, 50), (708, 68), (740, 50)):
        p.post(x, 0, h, sw=3.4, nm='Cord')
    p.medallion(708, 186, 87)
    for x, y, size in ((676, 322, 15), (708, 322, 24), (740, 322, 15)):
        p.shape('Star', 'star5', x - size / 2, y - size / 2, size, size, '@2')
    p.words(57, 500, al='l')
    p.row(57, 741, 454, al='l')


def festival(p):
    """A large ornament in every corner, the picture very faint in the middle."""
    corner = {TECH: 'event-circuit-corner', SPORT: 'event-stripes'}.get(p.dress)
    p.picture(p.cx, 262, 400, nm='Faint picture', o=0.06)
    p.frame((22, 1.1, '@2'), (27, 0.6, '@2'))
    for x, y, size, turn in ((0, 0, 300, 0), (p.w, 0, 300, 90), (p.w, p.h, 180, 180), (0, p.h, 180, 270)):
        if corner:
            p.put(corner, x, y, size / (430 if p.dress == TECH else 380), turn, nm='Ornament')
        else:
            p.ornament(x, y, size, turn, 1)
    p.words(151, 540, top=52)
    p.sealed_row(118, 606, lambda x, y: p.medallion(x, y, 37))


def gallery(p):
    """A framed panel at the right, the picture over its edge."""
    p.rect('Panel', 663, 0, 179, p.h, '@1')
    p.rect('Edge', 648, 0, 5, p.h, '@2')
    p.rect('Panel line', 675, 12, 155, 571, stroke='@2', sw=1.1)
    p.ornament(754, 0, 290, o=1)
    p.medallion(730, 246, 92)
    p.brackets(19, 'ad')
    p.words(74, 520)
    p.signed(86, 520)
    p.plate(752)


# ── The hundred ─────────────────────────────────────────────────────────────

CRIMSON, TEAL, PLUM = '#781731 #c08a37 #fff9eb #b8383f', '#134c45 #c69542 #fffaef #147565', '#502353 #b87c42 #fff6f0 #974a7c'
RUST, INDIGO, WINE = '#872d25 #cf8b32 #fff9e9 #e76f45', '#152d57 #b98937 #fffbf0 #138382', '#512037 #b77635 #fff5eb #af456a'
DUSK, LAGOON, MOSS = '#2e294b #d38a54 #fffbf3 #805489', '#133f52 #b0752f #fff9ec #c54834', '#1c3e3d #b06b36 #fdf8ec #4e8670'
BRICK, HARBOUR, MULBERRY = '#701d11 #c28e29 #fff8e3 #e4511f', '#143247 #ca852f #f9f6ee #05877d', '#482442 #b27d36 #fffaf3 #973152'
COBALT, PINE, VIOLET = '#071d50 #155bf0 #f8fcff #35c3ec', '#102f33 #09836b #f6fcfa #3bd6ae', '#211750 #7642da #fcf9ff #b58df4'
OCEAN, STEEL, MAGENTA = '#102142 #0b7598 #f0fcfd #00b6cc', '#14294b #2064ad #f4fbff #54d6bd', '#2c194f #9c3974 #fff8fc #f7866a'
IRIS, REEF, INK = '#1d2844 #404ddc #fafbff #7bb3fd', '#103841 #007c8b #f6fffd #46c0a2', '#131742 #5246c9 #f8f9ff #25bfad'
AMBER, GLACIER, SKY = '#162441 #d6531d #fffbf4 #ffb932', '#173452 #18778a #f3fbfe #4fd4df', '#192b44 #006eb5 #f5fcff #4ab6fb'
FLAME, HONEY, GRASS = '#0b1c37 #e34b12 #ffffff #ff8935', '#122942 #ba7b17 #fffbf3 #ffc05b', '#083c3a #028365 #fbfff4 #aad639'
SCARLET, ROYAL, SUNSET = '#162747 #cd3042 #fffbfa #ff7c60', '#192052 #364ac8 #f8faff #58c1ec', '#231b35 #e0571a #fffaf4 #fdae38'
BRONZE, ROSE, MINT = '#162739 #9b762b #fffbf1 #ccaa63', '#481736 #bb2547 #fff9f6 #f38260', '#172e45 #047881 #f7fffd #1bceaf'
AZURE, TORCH, GRAPE = '#062953 #0076b3 #f4fcff #34cbe2', '#0a2647 #c83717 #fffaee #fcc13b', '#311450 #7937c4 #fcfaff #f06476'

TOOK, WON, EXCELLED = 'took part', 'won', 'excelled'
# arrangement: (dress, event, how the person did, picture, colours)
EVENTS = {
    illustrated: [
        (CULTURE, 'Classical Dance', TOOK, 'dancer', CRIMSON), (CULTURE, 'Fashion Showcase', EXCELLED, 'peacock', TEAL),
        (TECH, 'Hackathon', TOOK, 'chip', COBALT), (TECH, 'Robot Design', EXCELLED, 'robot', PINE),
        (SPORT, '100 m Sprint', TOOK, 'runner', FLAME), (SPORT, 'Mixed Doubles', EXCELLED, 'shuttlecock', HONEY)],
    horizon: [
        (CULTURE, 'Instrumental Music', TOOK, 'veena', TEAL), (CULTURE, 'Mehndi Art', EXCELLED, 'lotus', PLUM),
        (TECH, 'Competitive Programming', TOOK, 'code', PINE), (TECH, 'Internet of Things', EXCELLED, 'network', VIOLET),
        (SPORT, 'Kabaddi', TOOK, 'trophy', HONEY), (SPORT, 'T20 Cricket', EXCELLED, 'cricket', GRASS)],
    diptych: [
        (CULTURE, 'Percussion', TOOK, 'tabla', PLUM), (CULTURE, 'Campus Documentary', EXCELLED, 'camera', RUST),
        (TECH, 'Physics Symposium', TOOK, 'atom', VIOLET), (TECH, 'Product Design', EXCELLED, 'cubes', OCEAN),
        (SPORT, 'Football', TOOK, 'football', GRASS), (SPORT, 'Blitz Chess', EXCELLED, 'chess', SCARLET)],
    crown: [
        (CULTURE, 'Folk Arts', TOOK, 'peacock', INDIGO), (CULTURE, 'Festival of Lights', WON, 'lamp', TEAL),
        (TECH, 'Robotics Challenge', TOOK, 'robot', STEEL), (TECH, 'Automation Challenge', WON, 'gear', PINE),
        (SPORT, 'Badminton Singles', TOOK, 'shuttlecock', ROYAL), (SPORT, 'Backstroke', WON, 'swimmer', HONEY)],
    medallion: [
        (CULTURE, 'Floral Design', TOOK, 'lotus', RUST), (CULTURE, 'Open Mic', WON, 'microphone', PLUM),
        (TECH, 'Machine Learning', TOOK, 'network', OCEAN), (TECH, 'Materials Science', WON, 'flask', VIOLET),
        (SPORT, 'Cricket', TOOK, 'cricket', SCARLET), (SPORT, 'Throwball', WON, 'volleyball', GRASS)],
    offset: [
        (CULTURE, 'Stage Play', TOOK, 'masks', WINE), (CULTURE, 'Mandala Art', WON, 'mandala-16', INDIGO),
        (TECH, 'Aerospace Design', TOOK, 'rocket', MAGENTA), (TECH, 'Data Visualisation', WON, 'chart', STEEL),
        (SPORT, 'Basketball', TOOK, 'basketball', SUNSET), (SPORT, 'High Jump', WON, 'medal', ROYAL)],
    banner: [
        (CULTURE, 'Photography', TOOK, 'camera', DUSK), (CULTURE, 'Live Sketching', EXCELLED, 'palette', WINE),
        (TECH, '3D Modelling', TOOK, 'cubes', IRIS), (TECH, 'Green Technology', EXCELLED, 'globe', MAGENTA),
        (SPORT, 'Chess', TOOK, 'chess', BRONZE), (SPORT, 'Target Shooting', EXCELLED, 'target', SUNSET)],
    orbit: [
        (CULTURE, 'Painting', TOOK, 'palette', LAGOON), (CULTURE, 'Folk Dance', EXCELLED, 'dancer', MOSS),
        (TECH, 'Cloud Computing', TOOK, 'globe', REEF), (TECH, 'Microelectronics', EXCELLED, 'chip', INK),
        (SPORT, 'Archery', TOOK, 'target', ROSE), (SPORT, 'Cross Country', EXCELLED, 'runner', MINT)],
    vault: [
        (CULTURE, 'Heritage Showcase', TOOK, 'lamp', BRICK), (CULTURE, 'Fusion Ensemble', EXCELLED, 'veena', HARBOUR),
        (TECH, 'Mechanical Design', TOOK, 'gear', AMBER), (TECH, 'Code Debugging', EXCELLED, 'code', SKY),
        (SPORT, 'Freestyle Swimming', TOOK, 'swimmer', AZURE), (SPORT, 'Tug of War', EXCELLED, 'trophy', TORCH)],
    cornerstone: [
        (CULTURE, 'Solo Singing', TOOK, 'microphone', MULBERRY), (CULTURE, 'Battle of the Bands', EXCELLED, 'tabla', CRIMSON),
        (TECH, 'Science Exhibition', TOOK, 'flask', GLACIER), (TECH, 'Science Quiz', EXCELLED, 'atom', COBALT),
        (SPORT, 'Volleyball', TOOK, 'volleyball', GRAPE), (SPORT, 'Penalty Shootout', EXCELLED, 'football', FLAME)],
    cameo: [
        (CULTURE, 'Rangoli', TOOK, 'mandala-16', MOSS), (CULTURE, 'Poster Design', WON, 'palette', CRIMSON),
        (TECH, 'Data Analytics', TOOK, 'chart', INK), (TECH, 'Digital Innovation', WON, 'globe', COBALT),
        (SPORT, 'Long Jump', TOOK, 'medal', MINT), (SPORT, 'Darts', WON, 'target', FLAME)],
    parade: [
        (CULTURE, 'Creative Writing', TOOK, 'book', HARBOUR), (CULTURE, 'Collage Art', WON, 'lotus', MULBERRY),
        (TECH, 'Computer Networks', WON, 'network', GLACIER), (SPORT, 'Box Cricket', WON, 'cricket', GRAPE)],
    column: [
        (CULTURE, 'Group Dance', WON, 'dancer', WINE), (CULTURE, 'Storytelling', EXCELLED, 'lamp', DUSK),
        (TECH, 'Embedded Systems', WON, 'chip', MAGENTA), (TECH, 'Engineering Expo', EXCELLED, 'gear', IRIS),
        (SPORT, 'Relay Race', WON, 'runner', SUNSET), (SPORT, 'Medley Relay', EXCELLED, 'swimmer', BRONZE)],
    midnight: [
        (CULTURE, 'Classical Music', WON, 'veena', DUSK), (CULTURE, 'Mime', EXCELLED, 'masks', INDIGO),
        (TECH, 'Web Development', WON, 'code', IRIS), (TECH, 'Space Technology', EXCELLED, 'rocket', STEEL),
        (SPORT, 'Kho Kho', WON, 'trophy', BRONZE), (SPORT, 'Free Throw Challenge', EXCELLED, 'basketball', ROYAL)],
    etching: [
        (CULTURE, 'Rhythm Ensemble', WON, 'tabla', LAGOON), (CULTURE, 'Folk Painting', EXCELLED, 'mandala-16', BRICK),
        (TECH, 'Research Showcase', WON, 'atom', REEF), (TECH, 'Business Intelligence', EXCELLED, 'chart', AMBER),
        (SPORT, 'Futsal', WON, 'football', ROSE), (SPORT, 'Shot Put', EXCELLED, 'medal', AZURE)],
    tribune: [
        (CULTURE, 'Traditional Attire', WON, 'peacock', BRICK), (CULTURE, 'Poetry Recital', EXCELLED, 'microphone', LAGOON),
        (TECH, 'Autonomous Rover', WON, 'robot', AMBER), (TECH, 'Chemistry Quiz', EXCELLED, 'flask', REEF),
        (SPORT, 'Badminton Doubles', WON, 'shuttlecock', AZURE), (SPORT, 'Beach Volleyball', EXCELLED, 'volleyball', ROSE)],
    festival: [
        (CULTURE, 'Street Theatre', WON, 'masks', MOSS), (TECH, 'Startup Pitch', WON, 'rocket', INK),
        (SPORT, '3×3 Basketball', WON, 'basketball', MINT)],
    gallery: [
        (CULTURE, 'Short Film', WON, 'camera', HARBOUR), (TECH, 'CAD Design', WON, 'cubes', SKY),
        (SPORT, 'Rapid Chess', WON, 'chess', TORCH)],
}
# what a design's picture in the gallery says, beside its own event
SHOWN = {TOOK: {'phrase': 'for participating in'},
         WON: {'title': 'Certificate of Merit', 'phrase': 'for securing the first place in'},
         EXCELLED: {'title': 'Certificate of Merit', 'phrase': 'for meritorious performance in'}}
HOST = {CULTURE: 'Cultural Committee', TECH: 'Department of Computer Science', SPORT: 'Department of Physical Education'}
DARK = {'Festival of Lights', 'Automation Challenge', 'Backstroke', 'Folk Dance', 'Microelectronics', 'Cross Country'}
WORDS = {CULTURE: 'cultural fest art', TECH: 'technical technology fest', SPORT: 'sports tournament game'}


def _made():
    seen = {}
    for arrange, rows in EVENTS.items():
        for dress, event, how, motif, colours in rows:
            n = seen[arrange, dress] = seen.get((arrange, dress), -1) + 1
            page = Sheet(dress, colours, f'event-{motif}', GIVEN[how], n)
            arrange(page, **({'dark': True} if event in DARK else {}))
            key = 'event-' + re.sub(r'[^a-z0-9]+', '-', event.lower().replace('×', 'x')).strip('-')
            about = library.piece(page.motif)
            yield dict(ready(page, key, event, dress, f"{event.lower()} {about['k']} {WORDS[dress]}", FOR[how]),
                       show=dict(SHOWN[how], event=event, department=HOST[dress]))


TEMPLATES = list(_made())
