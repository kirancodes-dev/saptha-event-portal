"""
certstudio/templates/_page.py — what the ready templates are put together with (UPG-802).

A template is a function that fills a Page and returns it; `ready(page, …)`
gives it its name. Every length is in points from the top left. What every
certificate needs (the sentence, the code to check it, the signatures) stands
here once.
"""
import math
import re

from reportlab.pdfbase import pdfmetrics

from .. import checks, document, fonts, library

WHAT = '{{phrase}} **{{event}}**[, organised by the {{department}}][, held on {{date}}].'
LINES = '{{phrase}} **{{event}}**\n[organised by the {{department}}]\n[held on {{date}}]'      # for the middle axis
CERTIFY = 'has been awarded this certificate '
SCAN = 'Scan to verify\n{{number}}'
LOGO = 4.089                                    # the logo's width / height
CREST = 0.747

# How wide the longest name is, for each point of its size (checks.LONG_NAME), and its capitals. The first fonts
# keep these numbers, so that their templates stay as they are; the later ones are measured (_wide)
_WIDE = {'noto': 32.2, 'poppins': 34.4, 'montserrat': 33.5, 'playfair': 29.7, 'cinzel': 35, 'tinos': 28.1,
         'greatvibes': 19.7, 'dancing': 24, 'condensed': 25.3, 'jetbrains': 33.6, 'homemade': 35}
_WIDE_UPPER = {'noto': 36.5, 'poppins': 37.3, 'montserrat': 39.6, 'playfair': 36, 'cinzel': 38.6, 'tinos': 37.7,
               'condensed': 30.8, 'jetbrains': 33.6}
_SHRINKS = 0.57                                 # a long name may become this small (checks.SHRUNK is 0.55)
_HALF = 0.54                                    # the longer of its two lines, as a part of the whole name
_NAME_LINE = 1.15
CODE = 66                                       # the QR code's side: 23 mm
CODE_COLUMN = 90                                # … and the place kept for it, as wide as the number under it


def _wide(key, upper):
    known = (_WIDE_UPPER if upper else _WIDE).get(key)
    if known:
        return known
    face, name = fonts.font(key), checks.LONG_NAME.upper() if upper else checks.LONG_NAME
    return max(pdfmetrics.stringWidth(name, face.name(bold), 1) for bold in (False, True))


def metal(colour='@2', dark='#8a6417', light='#f8e9b4', a=20):
    """A shining metal made of a theme colour and two fixed tones."""
    return {'g': 'linear', 'a': a, 's': [[0, dark], [0.3, colour], [0.5, light], [0.7, colour], [1, dark]]}


def fade(one, two, a=90):
    return {'g': 'linear', 'a': a, 's': [[0, one], [1, two]]}


def _tones(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


class Page:
    """A page that items are put on, the last on top."""

    def __init__(self, page, colours, fonts, bg='@5'):
        self.w, self.h = document.PAGES[page]
        self.cx, self.cy = self.w / 2, self.h / 2
        self.fonts = dict(zip(('head', 'body', 'script'), fonts))
        self.doc = {'v': document.VERSION, 'page': page, 'bg': bg,
                    'theme': {'c': colours.split(), 'f': self.fonts}, 'items': []}

    def add(self, kind, nm, x, y, w, h, **settings):
        key = re.sub(r'[^a-z0-9]+', '-', nm.lower()).strip('-')[:30]
        used, first, n = {i['id'] for i in self.doc['items']}, key, 2
        while key in used:
            key, n = f'{first}-{n}', n + 1
        self.doc['items'].append(dict({'id': key, 't': kind, 'nm': nm, 'x': round(x, 2), 'y': round(y, 2),
                                       'w': round(w, 2), 'h': round(h, 2)},
                                      **{k: v for k, v in settings.items() if v is not None}))

    # ── Words ──
    def text(self, nm, words, x, y, w, h, size, font='@body', fill='@3', al='c', **more):
        self.add('text', nm, x, y, w, h, text=words, size=size, font=font, fill=fill, al=al, **more)

    def caps(self, nm, words, x, y, w, h, size, font='@body', fill='@3', al='c', ls=120, **more):
        """Capitals, a little apart."""
        self.text(nm, words, x, y, w, h, size, font, fill, al, case='upper', ls=ls, **more)

    def name(self, x, y, w, h, size, font='@script', fill='@1', al='c', **more):
        """The person's name: as large as asked, or as the longest name allows here, on one line or two."""
        face = self.fonts.get(font[1:], font)
        long = _wide(face, more.get('case') == 'upper')
        room = w / long / (1 + 2 * abs(more.get('ls', 0)) / 1000)
        most = max(room, min(room / _HALF, h / (1 + _NAME_LINE)))
        self.text('Name', '{{name}}', x, y, w, h, min(size, round(most / _SHRINKS, 1)), font, fill, al, one=1,
                  lh=_NAME_LINE, **more)

    # ── Drawing ──
    def art(self, key, x, y, w, c=(), nm=None, h=None, **more):
        piece = library.piece(key)
        tall = h or w * piece['vb'][1] / piece['vb'][0]
        self.add('art', nm or piece['n'], x, y, w, tall, art=key, c=list(c), **more)

    def pattern(self, key, x, y, w, h, size, c=(), **more):
        self.add('pattern', library.piece(key)['n'], x, y, w, h, art=key, size=size, c=list(c), **more)

    def strip(self, key, x, y, w, h, c=(), **more):
        """One row of a border drawing, h high."""
        box = library.piece(key)['vb']
        self.pattern(key, x, y, w, h, math.ceil(h * box[0] / box[1] * 100) / 100, c, **more)

    def shape(self, nm, shape, x, y, w, h, fill=None, **more):
        self.add('shape', nm, x, y, w, h, shape=shape, fill=fill, **more)

    def rect(self, nm, x, y, w, h, fill=None, **more):
        self.shape(nm, 'rect', x, y, w, h, fill, **more)

    def path(self, nm, d, fill=None, **more):
        """A drawing of the template's own, in page points."""
        self.add('path', nm, 0, 0, self.w, self.h, d=d, vb=[self.w, self.h], fill=fill, **more)

    def rule(self, x, y, w, c='@2', sw=1, nm='Line', **more):
        self.add('line', nm, x, y - 2, w, 4, stroke=c, sw=sw, **more)

    def post(self, x, y, h, c='@2', sw=1, nm='Upright line', **more):
        self.add('line', nm, x - h / 2, y + h / 2 - 2, h, 4, stroke=c, sw=sw, r=90, **more)

    def frame(self, *lines, x=0, motif=None, nm='Border', **more):
        """Border lines around the page: each (inset, width, colour, corner kind, corner size)."""
        made = [dict(zip(('in', 'sw', 'c', 'k', 'r'), line)) for line in lines]
        self.add('frame', nm, x, x, self.w - 2 * x, self.h - 2 * x, lines=made, motif=motif, **more)

    def logo(self, x, y, w, src='logo', al='l'):
        """The logo; x is its left edge, its middle or its right edge."""
        left = {'l': x, 'c': x - w / 2, 'r': x - w}[al]
        self.add('image', 'Logo', left, y, w, w / (CREST if src == 'crest' else LOGO), src=src)

    # ── The signature row ──
    def code(self, x, y, size=CODE, beside='', fg='@1', bg='@5', c='@4', rad=0, words=SCAN, small=7.2,
             font='@body'):
        """The QR code with its white margin, and under it (or beside it: 'l', 'r') how to use it.
        On pages in the letters of old books the number needs a plain `font`."""
        if fg == '@1' and checks.contrast(_tones(self.doc['theme']['c'][0]), (255, 255, 255)) < 7:
            fg = '@3'                               # phones read dark on light
        self.add('qr', 'QR code', x, y, size, size, fg=fg, bg=bg, pad=4, style='square', rad=rad)
        if beside:
            left = x + size + 7 if beside == 'r' else x - 7 - 100
            self.text('Certificate number', words, left, y + size / 2 - 13, 100, 26, small, font, c,
                      al='l' if beside == 'r' else 'r', lh=1.45)
        else:
            self.text('Certificate number', words, x + size / 2 - 52, y + size + 2, 104, 20, small, font, c, lh=1.3)

    def signs(self, x, y, w, h=88, al='c', c='@3', c2='@4', line='@4', size=10.5, size2=8, gap=18, **more):
        self.add('signs', 'Signatures', x, y, w, h, n=0, al=al, c=c, c2=c2, line=line, size=size, size2=size2,
                 gap=gap, **more)

    def foot(self, x, y, w, side='l', gap=20, al=None, code=None, **signs):
        """The signature row, 88 high: the code in its own column on one side, the signatures in the rest."""
        left = x if side == 'l' else x + w - CODE_COLUMN
        self.code(left + (CODE_COLUMN - CODE) / 2, y, **(code or {}))
        self.signs(x + CODE_COLUMN + gap if side == 'l' else x, y, w - CODE_COLUMN - gap,
                   al=al or ('r' if side == 'l' else 'l'), **signs)

    def plate_foot(self, x, y, w, side='l', paper='#fbf8f0', ink='#1f2430', soft='#5b6070', band=False, rad=6,
                   edge=None, **more):
        """The signature row of a dark page. Signatures are dark ink, so it stands on light paper of its own:
        a plate, or (band) the whole foot of the page."""
        if band:
            self.rect('Signature paper', 0, y - 16, self.w, self.h - y + 16, paper)
            if edge:
                self.rect('Edge of the paper', 0, y - 19, self.w, 3, edge)
        else:
            self.rect('Signature paper', x - 12, y - 12, w + 24, 112, paper, rad=rad, stroke=edge,
                      sw=1.2 if edge else None)
        self.foot(x, y, w, side, code={'fg': ink, 'bg': paper, 'c': soft}, c=ink, c2=soft, line=soft,
                  **more)

    def stars(self, fill, room, count=60, seed=7):
        """Small stars all over the page, but none in the rooms (x, y, w, h) kept for words."""
        d, n = [], seed
        while len(d) < count:
            n = (n * 48271) % 2147483647
            x, y, r = n % 997 / 997 * self.w, n // 997 % 991 / 991 * self.h, 1 + n // 7919 % 5
            if any(a - 8 < x < a + w + 8 and b - 8 < y < b + h + 8 for a, b, w, h in room):
                continue
            k = r * 0.16
            d.append(f'M{x:.1f} {y - r:.1f}L{x + k:.1f} {y - k:.1f}L{x + r:.1f} {y:.1f}L{x + k:.1f} {y + k:.1f}'
                     f'L{x:.1f} {y + r:.1f}L{x - k:.1f} {y + k:.1f}L{x - r:.1f} {y:.1f}L{x - k:.1f} {y - k:.1f}Z')
        self.path('Stars', ''.join(d), fill)

    def confetti(self, fills, room, count=60, seed=11):
        """Bits of coloured paper, one drawing for each colour, but none in the rooms kept for words."""
        cuts, n, done = [[] for _ in fills], seed, 0
        while done < count:
            n = (n * 48271) % 2147483647
            x, y, turn = n % 997 / 997 * self.w, n // 997 % 991 / 991 * self.h, n // 7919 % 180
            if any(a - 10 < x < a + w + 10 and b - 10 < y < b + h + 10 for a, b, w, h in room):
                continue
            c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            points = (f'{x + u * c - v * s:.1f} {y + u * s + v * c:.1f}'
                      for u, v in ((-6, -2.5), (6, -2.5), (6, 2.5), (-6, 2.5)))
            cuts[done % len(fills)].append('M' + 'L'.join(points) + 'Z')
            done += 1
        for n, (fill, d) in enumerate(zip(fills, cuts)):
            self.path(f'Confetti {n + 1}', ''.join(d), fill)


def ready(page, key, n, cat, words, kinds=''):
    """The template of a filled page: its id, name, category, search words and the kinds it suits (none: all).
    Its picture in the gallery reads like a certificate of the first of these kinds."""
    made = {'id': key, 'n': n, 'cat': cat, 'k': words, 'for': kinds.split(), 'doc': page.doc}
    return dict(made, show=SHOWN[made['for'][0]]) if made['for'] else made


# What a certificate of a kind says (services_certificates.TYPES)
SHOWN = {kind: {'title': title, 'phrase': phrase, 'position': place} for kind, title, phrase, place in (
    ('participation', 'Certificate of Participation', 'for participating in', ''),
    ('completion', 'Certificate of Completion', 'for successfully completing', ''),
    ('extension', 'Certificate of Service', 'for extension activity in', ''),
    ('winner', 'Certificate of Merit', 'for securing the first place in', '1st place'),
    ('runner_up', 'Certificate of Merit', 'for securing the second place in', '2nd place'),
    ('position', 'Certificate of Merit', 'for securing a place in', '3rd place'),
    ('merit', 'Certificate of Merit', 'for meritorious performance in', ''),
    ('special_mention', 'Special Mention', 'for an outstanding contribution to', ''),
    ('volunteer', 'Certificate of Appreciation', 'for volunteering at', ''),
    ('coordinator', 'Certificate of Appreciation', 'for coordinating', ''),
    ('organiser', 'Certificate of Appreciation', 'for organising', ''),
    ('judge', 'Certificate of Appreciation', 'for serving as a judge at', ''),
    ('speaker', 'Certificate of Appreciation', 'for serving as a resource person at', ''))}
WINNERS = 'winner runner_up position merit special_mention'
PLACES = 'winner runner_up position'
THANKS = 'volunteer coordinator organiser judge speaker'
