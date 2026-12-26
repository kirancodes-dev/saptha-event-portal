"""
certstudio/templates/_scene.py — the page of a certificate made for one event (UPG-824).

A Scene is a Page with the event's own picture, a style (its fonts and how the
title is set) and four ways to set the words. The arrangements that use it are
in _landscapes.py and _portraits.py. `turned` gives an arrangement's mirror
image: what is drawn changes sides, what is read keeps its direction.

Every arrangement gives the QR code a place where nothing else may come: beside
the signatures, or on a light plate of its own.
"""
import math

from reportlab.pdfbase import pdfmetrics

import certificate_pdf

from .. import checks, fonts, library
from ._page import CODE_COLUMN, LOGO, Page, _tones, fade

PICTURE = ['@1', '@2', '@5', '@6']              # the colours of a picture: main, accent, paper, second accent
FOOT = 452                                      # where the signature row begins on a landscape page; it is 88 high
FOOT_TALL = 700                                 # … and on a portrait one
DETAILS = '[organised by the {{department}}]\n[held on **{{date}}**]'
SENTENCE = '{{phrase}} **{{event}}**[, organised by the {{department}}][, held on **{{date}}**].'

# A style: fonts for the title, the body and the name, and how the title is set
UPPER, WIDE, PLAIN, HEAVY = {'case': 'upper', 'ls': 40}, {'case': 'upper', 'ls': 160}, {}, {'case': 'upper', 'b': 1}
STYLES = {
    'Classic': [
        ('cinzel', 'garamond', 'greatvibes', UPPER), ('playfair', 'lora', 'pinyon', PLAIN), ('baskerville', 'baskerville', 'allura', UPPER),
        ('marcellus', 'lora', 'alexbrush', UPPER), ('cormorantsc', 'garamond', 'parisienne', PLAIN), ('bodoni', 'garamond', 'italianno', UPPER),
        ('oldstandard', 'oldstandard', 'monsieur', UPPER), ('imfell', 'imfell', 'greatvibes', PLAIN), ('merriweather', 'merriweather', 'pinyon', PLAIN)],
    'Elegant': [
        ('italiana', 'lato', 'allura', WIDE), ('tenor', 'raleway', 'sacramento', WIDE), ('cormorant', 'cormorant', 'pinyon', PLAIN),
        ('prata', 'lato', 'alexbrush', PLAIN), ('poiret', 'josefin', 'parisienne', WIDE), ('philosopher', 'opensans', 'tangerine', PLAIN),
        ('dmserif', 'dmsans', 'greatvibes', PLAIN), ('forum', 'lato', 'imperial', UPPER), ('cinzeldeco', 'lora', 'italianno', PLAIN)],
    'Modern': [
        ('montserrat', 'montserrat', 'montserrat', HEAVY), ('outfit', 'outfit', 'outfit', {'b': 1}), ('raleway', 'worksans', 'raleway', {'b': 1}),
        ('dmserif', 'dmsans', 'dmserif', PLAIN), ('josefin', 'nunito', 'josefin', HEAVY), ('spacegrotesk', 'dmsans', 'spacegrotesk', {'b': 1}),
        ('jost', 'jost', 'jost', {'case': 'upper', 'b': 1, 'ls': 60}), ('worksans', 'worksans', 'lora', {'b': 1}), ('poppins', 'poppins', 'poppins', {'b': 1})],
    'Minimal': [
        ('lato', 'lato', 'playfair', WIDE), ('raleway', 'raleway', 'cormorant', WIDE), ('dmsans', 'dmsans', 'dmsans', {'b': 1}),
        ('josefin', 'josefin', 'josefin', WIDE), ('worksans', 'worksans', 'worksans', {'b': 1}), ('tenor', 'opensans', 'tenor', UPPER)],
    'Bold': [
        ('anton', 'barlow', 'barlow', UPPER), ('bebas', 'montserrat', 'bebas', {'ls': 30}), ('oswald', 'opensans', 'oswald', HEAVY),
        ('teko', 'barlow', 'teko', HEAVY), ('archivoblack', 'roboto', 'archivoblack', PLAIN), ('russo', 'exo2', 'russo', {'case': 'upper'}),
        ('staatliches', 'barlow', 'barlow', {'ls': 30}), ('blackops', 'exo2', 'exo2', {'case': 'upper'}), ('condensed', 'montserrat', 'condensed', HEAVY)],
    'Playful': [
        ('righteous', 'quicksand', 'pacifico', PLAIN), ('comfortaa', 'nunito', 'satisfy', {'b': 1}), ('alfaslab', 'quicksand', 'kaushan', PLAIN),
        ('lobster', 'nunito', 'lobster', PLAIN), ('bungee', 'nunito', 'courgette', PLAIN), ('pacifico', 'quicksand', 'pacifico', PLAIN),
        ('courgette', 'nunito', 'caveat', PLAIN), ('limelight', 'josefin', 'lobster', PLAIN)],
    'Festive': [
        ('yeseva', 'philosopher', 'kaushan', PLAIN), ('rozha', 'lora', 'greatvibes', PLAIN), ('abril', 'poppins', 'dancing', PLAIN),
        ('philosopher', 'philosopher', 'courgette', {'b': 1}), ('almendra', 'philosopher', 'alexbrush', PLAIN), ('forum', 'opensans', 'parisienne', UPPER),
        ('cinzeldeco', 'philosopher', 'satisfy', PLAIN), ('yatra', 'mukta', 'yatra', PLAIN)],
    'Night': [
        ('cinzel', 'raleway', 'greatvibes', UPPER), ('montserrat', 'montserrat', 'montserrat', HEAVY), ('limelight', 'josefin', 'parisienne', PLAIN),
        ('oxanium', 'worksans', 'oxanium', HEAVY), ('playfair', 'lato', 'playfair', {'b': 1}), ('oswald', 'raleway', 'oswald', HEAVY),
        ('dmserif', 'dmsans', 'allura', PLAIN), ('exo2', 'exo2', 'exo2', HEAVY)],
    'Digital': [
        ('orbitron', 'exo2', 'exo2', HEAVY), ('chakra', 'chakra', 'chakra', HEAVY), ('oxanium', 'worksans', 'oxanium', HEAVY),
        ('spacegrotesk', 'spacegrotesk', 'spacegrotesk', {'b': 1}), ('rajdhani', 'exo2', 'rajdhani', HEAVY), ('audiowide', 'exo2', 'exo2', PLAIN),
        ('jetbrains', 'jetbrains', 'jetbrains', {'b': 1})],
}
SHELF_STYLE = {'Digital': 'Modern'}             # what the picker calls a style, when it isn't its own name
SCRIPT = {'greatvibes', 'pinyon', 'allura', 'alexbrush', 'parisienne', 'italianno', 'monsieur', 'sacramento', 'tangerine', 'imperial',
          'pacifico', 'satisfy', 'kaushan', 'lobster', 'courgette', 'caveat', 'dancing'}
THIN = {'italianno', 'tangerine', 'imperial', 'monsieur', 'allura', 'sacramento'}      # drawn larger, as their letters are small


def width(font, words, bold=False, spread=0):
    """How wide the words are at one point."""
    face = fonts.font(font)
    return pdfmetrics.stringWidth(words, face.name(bool(bold) and certificate_pdf.FACES[font][2] is not None), 1) + len(words) * spread / 1000


def mix(one, two, part):
    """A colour between two."""
    a, b = (tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for v in (one, two))
    return '#%02x%02x%02x' % tuple(round(x + (y - x) * part) for x, y in zip(a, b))


def light(colour):
    return checks._light(tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5)))


class Scene(Page):
    """One event's page."""

    def __init__(self, shape, colours, style, n, picture, event, given, turned=False):
        main, accent, paper, second = colours.split()
        self.set = STYLES[style][n % len(STYLES[style])]
        super().__init__(shape, f'{main} {accent} {main} {mix(main, "#8a8a8a", 0.42)} {paper} {second}', self.set[:3])
        self.style, self.n, self.key, self.event, self.given = style, n, picture, event, given
        self.turned, self.as_is, self.dark = turned, False, False
        self.tall = shape == 'portrait'

    # ── The mirror image ──
    def at(self, x, w=0):
        """Where something w wide at x is on this page or on its mirror image."""
        return self.w - x - w if self.turned else x

    def add(self, kind, nm, x, y, w, h, **settings):
        if self.turned and not self.as_is:
            x = self.w - x - w
            if settings.get('r'):
                settings['r'] = -settings['r'] % 360 or None
            if kind in ('shape', 'path', 'art') and nm != 'Event picture':
                settings['fx'] = None if settings.get('fx') else 1
        super().add(kind, nm, x, y, w, h, **settings)

    # ── The page's own colours ──
    def at_night(self, ground='@1'):
        """A dark page: light words, and the accent made lighter until it can be read there."""
        self.doc['bg'], self.dark = ground, True
        c = self.doc['theme']['c']
        while (light(c[1]) + 0.05) / (light(c[0]) + 0.05) < 5:
            c[1] = mix(c[1], '#ffffff', 0.08)

    @property
    def ink(self):
        return '@5' if self.dark else '@1'

    @property
    def soft(self):
        return '@5' if self.dark else '@4'

    @property
    def lead(self):
        """The accent for words: the first of the two that can be read easily here."""
        c = self.doc['theme']['c']
        ground = _tones(c[0] if self.dark else c[4])
        return next((f'@{slot}' for slot in (2, 6) if checks.contrast(_tones(c[slot - 1]), ground) >= 3.4), self.ink)

    # ── Drawing ──
    def disc(self, x, y, r, fill=None, nm='Circle', **more):
        self.shape(nm, 'ellipse', x - r, y - r, 2 * r, 2 * r, fill, **more)

    def rings(self, x, y, *radii, c='@2', sw=1, o=0.5):
        for r in radii:
            self.disc(x, y, r, None, 'Ring', stroke=c, sw=sw, o=o)

    def pick(self, *choices):
        """One of several, another for each design of this arrangement."""
        return choices[self.n % len(choices)]

    def picture(self, x, y, size, turn=None, **more):
        """The event's picture with its middle at x, y."""
        self.art(self.key, x - size / 2, y - size / 2, size, PICTURE, 'Event picture', h=size, r=turn, **more)

    def stand(self, shape, x, y, size, fill='@5', nm='Behind the picture', **more):
        """A shape of the library with its middle at x, y."""
        wide = size * (library.shape(shape) or {}).get('ar', 1) if shape not in ('rect', 'ellipse') else size
        self.shape(nm, shape, x - wide / 2, y - size / 2, wide, size, fill, **more)

    def card(self, x, y, w, h, rad=14, fill='@5', nm='Card', depth=3, **more):
        """A sheet of paper that lies on the page, with a soft shadow."""
        for n in range(depth, 0, -1):
            self.rect('Shadow', x - n * 1.5, y + n * 2.2, w + n * 3, h + n * 1.4, '#000000', rad=rad + n * 1.5, o=0.06)
        self.rect(nm, x, y, w, h, fill, rad=rad or None, **more)

    def wave(self, nm, y, high, fill, turns=2, shift=0.0, up=False, **more):
        """A band with a waving edge, from the top of the page (or, `up`, from its foot)."""
        step, d = self.w / turns / 2, f'M0 {0 if not up else self.h}V{y}'
        for n in range(turns * 2):
            side = high if (n + int(shift * 2)) % 2 else -high
            d += f'C{(n + 0.36) * step:.1f} {y + side:.1f} {(n + 0.64) * step:.1f} {y + side:.1f} {(n + 1) * step:.1f} {y}'
        self.path(nm, d + f'V{0 if not up else self.h}Z', fill, **more)

    def rays(self, x, y, r, fill, count=18, nm='Rays', **more):
        """Rays from a point, every second one left out."""
        d, a = [], 2 * math.pi / count
        for n in range(0, count):
            one, two = n * a - a / 4, n * a + a / 4
            d.append(f'M{x:.1f} {y:.1f}L{x + r * math.cos(one):.1f} {y + r * math.sin(one):.1f}L{x + r * math.cos(two):.1f} {y + r * math.sin(two):.1f}Z')
        self.path(nm, ''.join(d), fill, **more)

    def dots(self, x, y, across, down, gap, r, fill, nm='Dots', **more):
        d = []
        for i in range(across):
            for j in range(down):
                u, v = x + i * gap, y + j * gap
                d.append(f'M{u - r:.1f} {v:.1f}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0Z')
        self.path(nm, ''.join(d), fill, **more)

    def bars(self, x, y, count, wide, gap, high, lean, fills, nm='Bar'):
        """Slanting bars, each from its foot at x to its head, `lean` further right."""
        for n in range(count):
            u = x + n * (wide + gap)
            self.path(nm, f'M{u} {y}h{wide}l{lean} {-high}h{-wide}Z', fills[n % len(fills)])

    def upright(self, key, x, y, w, h, c=(), nm=None, flip=False, **more):
        """A border drawing down the page: one column of it, w wide."""
        box = library.piece(key)['vb']
        self.add('pattern', nm or library.piece(key)['n'], x + w / 2 - h / 2, y + h / 2 - w / 2, h, w, art=key,
                 size=math.ceil(w * box[0] / box[1] * 100) / 100, c=list(c), r=270 if flip else 90, **more)

    # ── Words ──
    def fitted(self, words, w, size, font=None, bold=False, spread=0):
        """The size asked for, or the largest at which these words are no wider than w."""
        face = self.fonts.get((font or '@head')[1:], font)
        return round(min(size, w / width(face, words, bold, spread)), 1)

    def _title(self, x, y, w, size, al, words='{{title_first}}', sample='Certificate', fill=None, **more):
        look = dict(self.set[3])
        upper = look.get('case') == 'upper'
        size = self.fitted(sample.upper() if upper else sample, w * 0.98, size, bold=look.get('b'), spread=look.get('ls', 0))
        self.text('Title', words, x, y, w, size * 1.2, size, '@head', fill or self.ink, al, one=1, **dict(look, **more))
        return size * 1.2

    def _second(self, x, y, w, size, al, words='[{{title_rest}}]'):
        spread = 180 if self.style in ('Classic', 'Elegant', 'Minimal', 'Festive', 'Night') else 90
        size = self.fitted('CERTIFICATE OF PARTICIPATION' if words == '{{title}}' else 'OF PARTICIPATION', w * 0.97, size, '@body', True, spread)
        self.text('Title, second line', words, x, y, w, size * 1.4, size, '@body', self.lead, al, one=1, case='upper', b=1, ls=spread)

    def person(self, x, y, w, h, size, al, fill=None):
        face = self.fonts['script']
        script = face in SCRIPT
        bold = certificate_pdf.FACES[face][2] is not None and not script
        self.name(x, y, w, h, size * (1.22 if face in THIN else 1.08 if script else 0.8), '@script', fill or self.ink, al, b=1 if bold else None)

    def _event(self, x, y, w, h, size, al, fill=None, font='@head'):
        """The event's name, on one line or two."""
        look = {k: v for k, v in self.set[3].items() if k != 'ls'}
        words = self.event.upper() if look.get('case') == 'upper' else self.event
        size = self.fitted(words, w * 0.97, size, font, True)
        self.text('Event', '{{event}}', x, y, w, h, size, font, fill or self.ink, al, lh=1.05, **dict(look, b=1))

    def _spread(self, rows, top, bottom, most=15):
        """Draw rows (height, space after, how) between top and bottom, evenly and never too far apart."""
        spaces = sum(r[1] for r in rows[:-1])
        one = min(most, max(0, (bottom - top - sum(r[0] for r in rows)) / spaces))
        y = top + max(0, bottom - top - sum(r[0] for r in rows) - one * spaces) / 2
        for high, space, how in rows:
            how(y)
            y += high + space * one

    def _logo_row(self, x, w, al, logo):
        left = {'l': x, 'c': x + w / 2, 'r': x + w}[al]
        return (logo / LOGO, 1.2, lambda y: self.logo(left, y, logo, 'logo-light' if self.dark else 'logo', al))

    def _line_row(self, x, w, al, look=None):
        """The line under the name."""
        look = look or self.pick('mark', 'short', 'thin', 'double')

        def draw(y):
            y += 5
            if al == 'c':
                mid = x + w / 2
                if look == 'mark':
                    for side in (-1, 1):
                        self.rule(mid + side * 95 - 80, y, 160, sw=1.1)
                    self.shape('Mark', self.pick('diamond', 'star4', 'star8', 'hexagon'), mid - 4.5, y - 4.5, 9, 9, '@2')
                elif look == 'short':
                    self.rule(mid - 38, y, 76, sw=3)
                elif look == 'double':
                    self.rule(mid - 150, y - 1.8, 300, sw=0.8)
                    self.rule(mid - 150, y + 1.8, 300, sw=0.8)
                else:
                    self.rule(mid - 170, y, 340, sw=1)
            else:
                far = x if al == 'l' else x + w - 62
                self.rule(x if al == 'l' else x + w * 0.2, y, w * 0.8, sw=1)
                if look != 'thin':
                    self.rule(far, y, 62, sw=3.6, nm='Thick line')
        return (10, 0.7, draw)

    def words(self, x, w, top=44, bottom=436, al='c', voice='classic', title=58, name=56, logo=176, line=None, only=None, dark=None):
        """Everything that is read, from the logo to the date.
        classic   a large title over two lines, the name, the event
        headline  the event's name as the headline
        named     a label with the title, the name as the headline, a sentence
        formal    the whole title on one line and one flowing sentence, as on a diploma
        ribbon    the event's name as the headline, the title on a ribbon
        only: 'head' draws the logo and the title, 'rest' what comes after them; dark: these words stand on a dark ground."""
        was, night, x, self.as_is = self.as_is, self.dark, x if self.as_is else self.at(x, w), True
        self.dark = night if dark is None else dark
        rows = getattr(self, '_' + voice + '_rows')(x, w, al, title, name, line)
        heads = 1 if voice in ('formal', 'named') else 2
        rows = rows[:heads] if only == 'head' else rows[heads:] if only == 'rest' else rows
        self._spread(([self._logo_row(x, w, al, logo)] if logo and only != 'rest' else []) + rows, top, bottom)
        self.as_is, self.dark = was, night

    def _classic_rows(self, x, w, al, title, name, line):
        ink, soft = self.ink, self.soft
        size = self.fitted('CERTIFICATE' if self.set[3].get('case') == 'upper' else 'Certificate', w * 0.98, title,
                           bold=self.set[3].get('b'), spread=self.set[3].get('ls', 0))
        low = title <= 46                              # under a picture there is less room
        high, event, details = (51, 29, 32) if low else (62, 34, 36)
        return [(size * (1.12 if low else 1.2), 0.15, lambda y: self._title(x, y, w, title, al, fill=ink)),
                (19 if low else 22, 1.1, lambda y: self._second(x, y, w, 13.5 if low else 15.5, al)),
                (18, 0.3, lambda y: self.text('Given to', self.given, x, y, w, 18, 12.5 if low else 13, fill=soft, al=al)),
                (high, 0.3, lambda y: self.person(x, y, w, high, name, al, ink)),
                self._line_row(x, w, al, line),
                (18 if low else 19, 0.2, lambda y: self.text('For', '{{phrase}}', x, y, w, 18 if low else 19, 13 if low else 13.5, fill=soft, al=al)),
                (event, 0.35, lambda y: self._event(x, y, w, event, 22 if low else 25, al, ink)),
                (details, 0, lambda y: self.text('Details', DETAILS, x, y, w, details, 11.5 if low else 12, fill=soft, al=al, lh=1.3 if low else 1.35))]

    def _headline_rows(self, x, w, al, title, name, line, ribbon=False):
        ink, soft = self.ink, self.soft
        look = self.set[3]
        words = self.event.upper() if look.get('case') == 'upper' else self.event
        size = self.fitted(words, w * 0.97, title, bold=look.get('b', 1))
        two = size < title * 0.62                      # a long name of an event stands on two lines
        high = title * 1.5 if two else size * 1.25

        def head(y):
            if two:
                longest = max(_halves(words), key=len)
                large = min(self.fitted(longest, w * 0.93, title, bold=look.get('b', 1)), high / 2.12)
                self.text('Event', '{{event}}', x, y, w, high, round(large, 1), '@head', ink, al, lh=1.02, b=1,
                          **{k: v for k, v in look.items() if k == 'case'})
            else:
                self._event(x, y, w, high, title, al, ink)

        def ribboned(y):
            wide = min(w, 390)
            self.art(self.pick('banner-points', 'banner-tails', 'banner-folded', 'banner-double', 'banner-wave'), x + (w - wide) / 2, y - 4, wide,
                     ['@2' if self.dark else '@1', '@1' if self.dark else '@2'], 'Ribbon', h=44)
            self.text('Title', '{{title}}', x + (w - wide) / 2 + 52, y + 4, wide - 104, 24, self.fitted('CERTIFICATE OF PARTICIPATION', wide - 112, 14, '@body', True, 60),
                      '@body', '@1' if self.dark else '@5', one=1, case='upper', b=1, ls=60)
        return [(high, 0.35, head),
                (34, 1, ribboned) if ribbon else (22, 1.2, lambda y: self._second(x, y, w, 14.5, al, words='{{title}}')),
                (18, 0.3, lambda y: self.text('Given to', self.given, x, y, w, 18, 13, fill=soft, al=al)),
                (62, 0.3, lambda y: self.person(x, y, w, 62, name, al, ink)),
                self._line_row(x, w, al, line),
                (56, 0, lambda y: self.text('What for', SENTENCE, x, y, w, 56, 13, fill=soft, al=al, lh=1.4, merge={'c': ink}))]

    def _ribbon_rows(self, x, w, al, title, name, line):
        return self._headline_rows(x, w, al, title, name, line, ribbon=True)

    def _named_rows(self, x, w, al, title, name, line):
        ink, soft = self.ink, self.soft
        on = '@1' if self.dark else '@5'
        ground = '@2' if self.dark else '@1'

        def label(y):
            self.text('Title', '{{title}}', x + (13 if al == 'l' else 0), y, w - (13 if al == 'l' else 0), 26, 13, '@body', on, al, one=1, case='upper',
                      b=1, ls=90, box={'c': ground, 'px': 13, 'py': 6, 'r': self.pick(13, 3, 0, 8)})
        return [(26, 1.3, label),
                (18, 0.25, lambda y: self.text('Given to', self.given, x, y, w, 18, 13, fill=soft, al=al)),
                (74, 0.35, lambda y: self.person(x, y, w, 74, name * 1.18, al, ink)),
                self._line_row(x, w, al, line),
                (19, 0.15, lambda y: self.text('For', '{{phrase}}', x, y, w, 19, 13.5, fill=soft, al=al)),
                (title * 0.66, 0.4, lambda y: self._event(x, y, w, title * 0.66, title * 0.55, al, self.lead)),
                (36, 0, lambda y: self.text('Details', DETAILS, x, y, w, 36, 12, fill=soft, al=al, lh=1.35))]

    def _formal_rows(self, x, w, al, title, name, line):
        ink, soft = self.ink, self.soft
        look = self.set[3]
        whole = 'Certificate of Participation'
        size = self.fitted(whole.upper() if look.get('case') == 'upper' else whole, w * 0.97, title, bold=look.get('b'), spread=look.get('ls', 0))
        return [(size * 1.25, 0.9, lambda y: self._title(x, y, w, title, al, '{{title}}', whole)),
                (18, 0.3, lambda y: self.text('Given to', 'This is to certify that', x, y, w, 18, 13.5, fill=soft, al=al)),
                (64, 0.3, lambda y: self.person(x, y, w, 64, name, al, ink)),
                self._line_row(x, w, al, line),
                (78, 0, lambda y: self.text('What for', 'has been awarded this certificate ' + SENTENCE, x, y, w, 78, 14.5, fill=soft, al=al, lh=1.5,
                                            merge={'c': ink}))]

    def number(self, nm, words, x, y, w, h, size, ground, font='@head'):
        """Words on one of the page's colours: in the paper's colour or the dark one, whichever is read more easily."""
        c = self.doc['theme']['c']
        under = _tones(c[int(ground[1:]) - 1])
        best = max(('@5', '@1', '@3'), key=lambda slot: checks.contrast(_tones(c[int(slot[1:]) - 1]), under))
        self.text(nm, words, x, y, w, h, size, font, best, b=1)

    # ── The place of the QR code, and the signatures ──
    def plate(self, x, y=440, w=104, **more):
        """The code on a light plate of its own, with its middle at x."""
        self.rect('QR plate', x - w / 2, y, w, 106, '@5', stroke='@2', sw=1, rad=7, **more)
        left, was, self.as_is = self.at(x, 0) - 33, self.as_is, True
        self.code(left, y + 8, 66, fg='@1', c='@4', small=7)
        self.as_is = was

    def signed(self, x, w, y=None, al='c', c='@1', c2='@4', line='@2'):
        """The signatures alone; the code has its plate elsewhere."""
        y = y if y is not None else FOOT_TALL if self.tall else FOOT
        x, was, self.as_is = self.at(x, w), self.as_is, True
        self.signs(x, y, w, c=c, c2=c2, line=line, size=11.5, size2=8.8, gap=16, al=al)
        self.as_is = was

    def row(self, x, w, y=None, al='c', side=None):
        """The signatures, and the code in its own column at their right (in the mirror image: at their left)."""
        y = y if y is not None else FOOT_TALL if self.tall else FOOT
        side = side or ('l' if self.turned else 'r')
        x, was, self.as_is = self.at(x, w), self.as_is, True
        if al == 'l':
            al = 'r' if side == 'l' else 'l'
        self.foot(x, y, w, side, gap=16, al=al, c='@1', line='@2', size=11.5, size2=8.8)
        self.as_is = was

    def light_row(self, x, w, y=None, rad=8, edge='@2', fill='@5'):
        """On a dark page the signatures and the code stand on paper."""
        y = y if y is not None else (FOOT_TALL if self.tall else FOOT) - 2
        self.rect('Light strip', x, y - 10, w, 108, fill, stroke=edge, sw=1.2 if edge else None, rad=rad or None)
        self.row(x + 16, w - 28, y)

    def light_band(self, y=None, edge='@2'):
        """… or on a light band as wide as the page."""
        y = y if y is not None else (FOOT_TALL if self.tall else FOOT) - 18
        self.rect('Light band', 0, y, self.w, self.h - y, '@5')
        if edge:
            self.rect('Edge of the band', 0, y - 4, self.w, 4, edge)
        self.row(46, self.w - 92, y + 22)


def _halves(words):
    """The two lines a name breaks into, as even as possible."""
    parts = words.split()
    if len(parts) < 2:
        return [words]
    return min(([' '.join(parts[:n]), ' '.join(parts[n:])] for n in range(1, len(parts))), key=lambda p: max(map(len, p)))


__all__ = ['CODE_COLUMN', 'FOOT', 'FOOT_TALL', 'PICTURE', 'STYLES', 'Scene', 'fade', 'mix', 'width']
