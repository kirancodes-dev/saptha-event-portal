"""
certstudio/templates/waves.py — waves of colour with an edge of gold, on white and on dark paper, with a
rosette or a medal: the look people ask for first (UPG-819).
"""
from ..artwork._geo import flip, tf
from ._page import LINES, WHAT, WINNERS, Page, fade, ready

# main, gold, words, soft words, paper, soft shade
NAVY = '#12284c #c79a3b #1f2a3d #566079 #ffffff #e6ebf4'
PINE = '#0f4a3a #c49b41 #1c3029 #55685f #ffffff #e2eee8'
WINE = '#6b1527 #c79a4a #331a20 #77595f #fffdfa #f6e6e3'
ROYAL = '#1d3f94 #d3a33c #1e2748 #586284 #ffffff #e5ebfa'
LAGOON = '#0d4f57 #d1a84b #17343a #56707a #ffffff #def0ee'
PLUM = '#432063 #cba250 #2b1c3a #6a5b7a #ffffff #efe7f6'
STEEL = '#22303f #b9975b #222b35 #5c6773 #ffffff #e9edf1'
RACING = '#0b3b2c #cfa74a #1a2f27 #55685f #fffefa #e4ede4'
CRIMSON = '#8f1d2c #d3a24a #331a1e #78595d #ffffff #f8e5e4'
ROSE = '#9b2f5b #d9a464 #3a1c2a #7c5b6a #ffffff #fae6ee'


def gold(a=0):
    """Gold leaf: light runs over it twice."""
    return {'g': 'linear', 'a': a, 's': [[0, '#9a6d1f'], [0.18, '#e9c877'], [0.36, '#b98a35'], [0.56, '#fbeab4'],
                                         [0.78, '#b07f2c'], [1, '#e3bf6c']]}


def swell(w, *points):
    """A closed area under the page's upper edge. Its lower edge runs smoothly through (x, y), x as a part of w."""
    at = [(x * w, y) for x, y in points]
    d = f'M0 0H{w}V{at[-1][1]}'
    for (x1, y1), (x0, y0) in zip(at[:0:-1], at[-2::-1]):
        bend = (x1 - x0) * 0.42
        d += f'C{x1 - bend:.1f} {y1} {x0 + bend:.1f} {y0} {x0:.1f} {y0}'
    return d + 'Z'


def layers(p, name, make, steps, back='@6'):
    """The same wave three times, each a little higher: a soft shade, the gold edge, the colour."""
    main = fade('@1', _deeper(p), 0)
    for (nm, paint), step in zip(((', shade', back), (', gold', gold()), ('', main)), steps):
        p.path(name + nm, make(step), paint)


def _deeper(p, k=0.62):
    colour = p.doc['theme']['c'][0]
    return '#' + ''.join(f'{round(int(colour[i:i + 2], 16) * k):02x}' for i in (1, 3, 5))


def head_rule(p, y, wide=300):
    p.rect('Gold line', p.cx - wide / 2, y, wide, 1.4, gold())


def tide(colours, fonts, given, name, medal='rosette-award'):
    """The wave is deep at both sides of the head and high over the middle; a rosette hangs at the right."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h

    def head(more):
        return swell(w, (0, 124 + more), (0.5, 8 + more), (1, 124 + more))

    def foot(more):
        return flip(swell(w, (0, 44 + more), (0.3, 24 + more), (0.62, 40 + more), (1, 20 + more)), y=h / 2)
    layers(p, 'Head wave', head, (24, 9, 0))
    layers(p, 'Foot wave', foot, (14, 5, 0))
    p.logo(p.cx, 52, 172, al='c')
    p.caps('Title', '{{title_first}}', 201, 104, 440, 50, 41, '@head', '@1', ls=70)
    p.caps('Title, second line', '[{{title_rest}}]', 201, 152, 440, 20, 14, '@body', '@4', ls=220)
    p.text('Given to', given, 201, 190, 440, 18, 13, fill='@4')
    p.name(141, 210, 560, 74, name, '@script', '@1')
    head_rule(p, 290)
    p.text('What for', LINES, 141, 304, 560, 72, 14.5, lh=1.5)
    p.art(medal, w - 162, 76, 104, ['@2', '@1', '#ecd694'], nm='Rosette')
    p.foot(56, 428, 730)
    return p


def sweep(colours, fonts, given, name, art, ribbon, wide=112):
    """Two large corners, upper right and lower left, and everything on one left edge between them."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h

    def corner(a, b):
        return (f'M0 0H{a}C{a * 0.82:.1f} {b * 0.04:.1f} {a * 0.7:.1f} {b * 0.3:.1f} {a * 0.47:.1f} {b * 0.44:.1f}'
                f'C{a * 0.28:.1f} {b * 0.56:.1f} {a * 0.05:.1f} {b * 0.62:.1f} 0 {b}Z')
    layers(p, 'Upper corner', lambda k: flip(corner(430 * k, 372 * k), x=w / 2), (1.12, 1.03, 1))
    layers(p, 'Lower corner', lambda k: flip(corner(250 * k, 236 * k), y=h / 2), (1.14, 1.04, 1))
    p.art(art, w - 44 - wide, 36, wide, ['@2', ribbon, '#ecd694'], nm='Emblem')
    p.logo(58, 46, 180)
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 58, 104, 430, 88, 36, '@head', '@1', 'l', va='t', lh=1.18)
    p.text('Given to', given, 58, 206, 430, 18, 13, fill='@4', al='l')
    p.name(58, 228, 560, 76, name, '@script', '@1', 'l')
    p.rect('Gold line', 58, 310, 250, 1.4, gold())
    p.text('What for', WHAT, 58, 324, 620, 66, 14.5, al='l', va='t', lh=1.5)
    p.foot(248, 446, 548)
    return p


def ribbon_side(colours, fonts, given, name, medal, ribbon):
    """A panel with a flowing gold edge down the left side, a medal hanging in it."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h

    def side(more):
        a, b, c = 214 + more, 168 + more, 236 + more
        return (f'M0 0H{a}C{a - 8} 90 {b - 6} 120 {b} 214C{b + 6} 310 {c + 6} 340 {c} 436C{c - 4} 510 {b + 26} 540 '
                f'{b + 8} {h}H0Z')
    layers(p, 'Side', side, (30, 7, 0))
    tall = medal == 'medal-long'
    p.art(medal, 38, 0 if tall else 128, 112 if tall else 118, ['@2', ribbon, '#ecd694'], nm='Medal')
    left, wide = 292, 498
    p.logo(left + wide / 2, 46, 178, al='c')
    p.text('Title', '{{title}}', left, 104, wide, 44, 29, '@head', '@1', one=1)
    p.rect('Gold line', left + wide / 2 - 60, 154, 120, 1.4, gold())
    p.text('Given to', given, left, 176, wide, 18, 13, fill='@4')
    p.name(left, 200, wide, 78, name, '@script', '@1')
    p.text('What for', LINES, left, 296, wide, 78, 14.5, lh=1.5)
    p.foot(left - 14, 438, wide + 20)
    return p


def night(colours, fonts, given, name, emblem):
    """Dark paper with golden waves above it; the signatures stand on a light shore."""
    p = Page('landscape', colours, fonts, bg={'g': 'radial', 's': [[0, '@6'], [1, '@5']]})
    w, h = p.w, p.h
    for n, (a, b, c, o) in enumerate(((140, 16, 58, 0.35), (118, 11, 44, 0.6), (96, 6, 30, 1))):
        p.path(f'Gold wave {n + 1}', swell(w, (0, a), (0.36, b), (0.7, c), (1, b + 6)), gold(), o=o)
        p.path(f'Dark wave {n + 1}', swell(w, (0, a - 5), (0.36, b - 3), (0.7, c - 5), (1, b + 2)), '@5')
    p.path('Golden shore', flip(swell(w, (0, 178), (0.3, 156), (0.68, 176), (1, 150)), y=h / 2), gold())
    p.path('Shore', flip(swell(w, (0, 173), (0.3, 151), (0.68, 171), (1, 145)), y=h / 2), '#fbf8f0')
    p.logo(p.cx, 68, 176, 'logo-light', 'c')
    p.art(emblem, p.cx - 36, 120, 72, ['@1', '#f6e7bd'], nm='Emblem')
    p.caps('Title', '{{title}}', 121, 194, 600, 40, 27, '@head', gold(), ls=70, one=1)
    p.text('Given to', given, 171, 238, 500, 18, 12.5, fill='@4')
    p.name(121, 258, 600, 72, name, '@script', '@3')
    p.text('What for', LINES, 121, 340, 600, 64, 13.5, lh=1.45)
    p.foot(56, 464, 730, code={'fg': '#1f2430', 'bg': '#fbf8f0', 'c': '#5b6070'}, c='#1f2430', c2='#5b6070',
           line='#5b6070')
    return p


def dome(colours, fonts, given, name, medal):
    """The head of the page is one great arc with the title in it; the rosette sits on its lowest point."""
    p = Page('landscape', colours, fonts)
    for nm, paint, r in (('Arc, shade', '@6', 742), ('Arc, gold', gold(), 728), ('Arc', fade('@1', _deeper(p)), 722)):
        p.shape(nm, 'ellipse', p.cx - r, 196 - 2 * r + (r - 722), 2 * r, 2 * r, paint)
    p.logo(p.cx, 26, 176, 'logo-light', 'c')
    p.text('Title', '{{title_first}}', 171, 74, 500, 50, 40, '@head', '#ffffff', b=1)
    p.caps('Title, second line', '[{{title_rest}}]', 171, 122, 500, 18, 13, '@body', '#ffffff', ls=220)
    p.art(medal, p.cx - 36, 152, 72, ['@2', _deeper(p, 0.8), '#ecd694'], nm='Rosette')
    p.text('Given to', given, 171, 262, 500, 18, 13, fill='@4')
    p.name(121, 282, 600, 72, name, '@script', '@1')
    p.text('What for', LINES, 131, 362, 580, 68, 14, lh=1.45)
    p.foot(56, 464, 730)
    return p


def tall_tide(colours, fonts, given, name, medal):
    """Upright: a deep wave at the head carries logo and title, a low one closes the page."""
    p = Page('portrait', colours, fonts)
    w, h = p.w, p.h
    layers(p, 'Head wave', lambda k: swell(w, (0, 262 + k), (0.42, 176 + k), (0.8, 226 + k), (1, 196 + k)), (30, 8, 0))
    layers(p, 'Foot wave', lambda k: flip(swell(w, (0, 26 + k), (0.35, 48 + k), (0.75, 22 + k), (1, 40 + k)), y=h / 2),
           (14, 5, 0))
    p.logo(p.cx, 42, 200, 'logo-light', 'c')
    p.text('Title', '{{title_first}}', 60, 100, 475, 52, 42, '@head', '#ffffff')
    p.art(medal, 58, 206, 96, ['@2', _deeper(p, 0.8), '#ecd694'], nm='Rosette')
    p.caps('Title, second line', '[{{title_rest}}]', 170, 262, 380, 22, 15, '@body', '@1', 'l', ls=180)
    p.text('Given to', given, 170, 294, 380, 18, 13.5, fill='@4', al='l')
    p.name(50, 372, 495, 96, name, '@script', '@1')
    head_rule(p, 478)
    p.text('What for', LINES, 50, 498, 495, 92, 15.5, lh=1.55)
    p.foot(50, 664, 495)
    return p


def tall_curtain(colours, fonts, given, name, art):
    """Upright: waves fall down both sides of the page like a drawn curtain."""
    p = Page('portrait', colours, fonts)
    w = p.w

    def fall(more):
        a, b, c = 96 + more, 40 + more, 70 + more
        return (f'M0 0H{a}C{a + 4} 120 {b} 170 {b} 290C{b} 400 {c} 440 {c - 8} 540C{c - 18} 640 14 660 0 676Z')
    for side, turn in (('Left', lambda d: d), ('Right', lambda d: tf(d, -1, 0, 0, 1, w, 0))):
        layers(p, side + ' wave', lambda k, t=turn: t(fall(k)), (20, 5, 0))
    p.logo(p.cx, 58, 190, al='c')
    p.art(art, p.cx - 48, 126, 96, ['@2', '@1', '#ecd694'], nm='Emblem')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 122, 276, 351, 92, 34, '@head', '@1', lh=1.2)
    p.text('Given to', given, 112, 386, 371, 18, 13.5, fill='@4')
    p.name(92, 410, 411, 92, name, '@script', '@1')
    p.rect('Gold line', p.cx - 90, 510, 180, 1.4, gold())
    p.text('What for', LINES, 92, 526, 411, 98, 15, lh=1.5)
    p.foot(50, 704, 495)
    return p


TEMPLATES = [
    ready(tide(NAVY, ('marcellus', 'lato', 'pinyon'), 'This is proudly presented to', 56),
          'golden-tide', 'Golden Tide', 'Classic', 'wave waves navy gold rosette ribbon formal premium official'),
    ready(tide(PINE, ('cormorant', 'raleway', 'alexbrush'), 'With great pleasure presented to', 58, 'rosette-star'),
          'emerald-tide', 'Emerald Tide', 'Classic', 'wave waves green gold rosette ribbon formal premium'),
    ready(tide(WINE, ('bodoni', 'opensans', 'allura'), 'This is proudly presented to', 58, 'seal-ribbons'),
          'burgundy-tide', 'Burgundy Tide', 'Classic', 'wave waves red maroon gold seal ribbon formal premium'),
    ready(sweep(ROYAL, ('merriweather', 'roboto', 'parisienne'), 'This certificate is presented to', 54,
                'rosette-award', '#a5202f'),
          'royal-sweep', 'Royal Sweep', 'Modern', 'wave waves corner blue gold rosette swoosh premium'),
    ready(sweep(LAGOON, ('dmserif', 'dmsans', 'sacramento'), 'This certificate is presented to', 60, 'badge-laurel',
                '#f8efd4'),
          'teal-sweep', 'Teal Sweep', 'Modern', 'wave waves corner teal gold laurel swoosh premium'),
    ready(sweep(PLUM, ('yeseva', 'nunito', 'satisfy'), 'With pride presented to', 50, 'trophy-star', '#f8efd4', 92),
          'violet-sweep', 'Violet Sweep', 'Awards', 'wave waves corner purple gold trophy swoosh winner', WINNERS),
    ready(ribbon_side(STEEL, ('cormorantsc', 'worksans', 'italianno'), 'This certificate is presented to', 70,
                      'medal-long', '#8d2230'),
          'admiral', 'Admiral', 'Awards', 'wave ribbon side medal hanging dark grey gold honour', WINNERS),
    ready(ribbon_side(RACING, ('baskerville', 'jost', 'tangerine'), 'With warm congratulations to', 72,
                      'rosette-award', '#8a1f2d'),
          'racing-green', 'Racing Green', 'Awards', 'wave ribbon side rosette green gold winner', WINNERS),
    ready(ribbon_side(CRIMSON, ('lora', 'arimo', 'kaushan'), 'This certificate is presented to', 48, 'rosette-star',
                      '#fbeed2'),
          'crimson-edge', 'Crimson Edge', 'Modern', 'wave ribbon side rosette red gold bright'),
    ready(night('#d9b45b #a77f2c #f6f1e2 #b3b9cb #0c1530 #1b2a52', ('cinzeldeco', 'josefin', 'monsieur'),
                'With the highest regard for', 66, 'laurel-star'),
          'golden-night', 'Golden Night', 'Elegant', 'wave waves dark navy gold laurel gala evening luxury'),
    ready(night('#dcbc6a #a98434 #f2f4ec #a9c4c0 #06282b #0f4a4c', ('philosopher', 'outfit', 'courgette'),
                'With the highest regard for', 46, 'trophy-cup'),
          'deep-sea', 'Deep Sea', 'Awards', 'wave waves dark teal gold trophy gala evening winner', WINNERS),
    ready(dome(ROYAL, ('outfit', 'dmsans', 'mrdafoe'), 'This certificate is presented to', 52, 'rosette-award'),
          'blue-dome', 'Blue Dome', 'Modern', 'arc curve blue gold rosette round head bright'),
    ready(dome(ROSE, ('prata', 'quicksand', 'windsong'), 'With warm thanks to', 46, 'seal-ribbons'),
          'rose-dome', 'Rose Dome', 'Elegant', 'arc curve pink rose gold seal round head soft'),
    ready(tall_tide(NAVY, ('forum', 'lato', 'muellerhoff'), 'This is proudly presented to', 84, 'rosette-award'),
          'upright-tide', 'Upright Tide', 'Classic', 'wave waves navy gold rosette ribbon formal upright premium'),
    ready(tall_tide(CRIMSON, ('oldstandard', 'jost', 'imperial'), 'With warm congratulations to', 78, 'rosette-star'),
          'upright-crimson', 'Upright Crimson', 'Awards', 'wave waves red gold rosette ribbon upright winner',
          WINNERS),
    ready(tall_curtain(PINE, ('tenor', 'raleway', 'pinyon'), 'This certificate is presented to', 60, 'laurel-star'),
          'green-curtain', 'Green Curtain', 'Elegant', 'wave waves green gold laurel sides upright formal'),
    ready(tall_curtain(PLUM, ('marcellus', 'nunito', 'allura'), 'This certificate is presented to', 60,
                       'rosette-award'),
          'violet-curtain', 'Violet Curtain', 'Elegant', 'wave waves purple gold rosette sides upright formal'),
]
