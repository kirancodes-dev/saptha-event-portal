"""
certstudio/templates/portrait.py — upright certificates, formal and festive, four of them in Kannada and Hindi
(UPG-802).
"""
from ._page import LINES, WHAT, WINNERS, CERTIFY, Page, metal, ready
from .indian import HINDI, KANNADA

FOOT = (45, 716, 505)


def panel(colours, fonts, corner, size, divider, seal, seal_colours, given):
    """A framed panel with ornament in its four corners; the signature row stands free below it."""
    p = Page('portrait', colours, fonts)
    p.rect('Panel', 28, 28, 539, 656, None, stroke='@1', sw=2)
    p.rect('Panel, inner line', 35, 35, 525, 642, None, stroke='@2', sw=0.7)
    for x, fx in ((43, 0), (552 - size, 1)):
        for y, fy in ((43, 0), (669 - size, 1)):
            p.art(corner, x, y, size, ['@1', '@2'], fx=fx, fy=fy, nm='Corner')
    p.logo(p.cx, 100, 200, al='c')
    p.text('Title', '{{title}}', 77, 178, 441, 50, 33, '@head', '@1', one=1, b=1)
    p.art(divider, p.cx - 80, 238, 160, ['@2', '@1'])
    p.text('Given to', given, 97, 280, 401, 20, 14, fill='@4', i=1)
    p.name(67, 306, 461, 92, 60)
    p.text('What for', LINES, 87, 418, 421, 80, 15, lh=1.55)
    p.art(seal, p.cx - 42, 540, 84, seal_colours, nm='Seal')
    p.foot(*FOOT)
    return p


def degree(colours, fonts, edge, high, watermark, seal):
    """A document with a woven border all the way round, the title on two lines and one full sentence."""
    p = Page('portrait', colours, fonts)
    p.frame((14, 1.2, '@1'), (18 + high + 4, 0.8, '@2'),
            motif={'corner': 'corner-line', 'size': 4, 'edge': edge, 'es': high, 'in': 18, 'c': ['@1', '@2']})
    p.art(watermark, p.cx - 170, 250, 340, ['@6', '@6'], nm='Watermark')
    p.logo(p.cx, 82, 212, al='c')
    p.text('Title', '{{title_first}}', 77, 166, 441, 66, 52, '@head', '@1', one=1)
    p.caps('Title, second line', '[{{title_rest}}]', 97, 234, 401, 26, 16, '@head', '@2', ls=260)
    p.text('Given to', 'This is to certify that', 97, 296, 401, 20, 14.5, fill='@4', i=1)
    p.name(67, 322, 461, 92, 58, '@script', '@3')
    p.rule(107, 422, 381, '@2', 0.8)
    p.text('What for', CERTIFY + WHAT, 92, 440, 411, 104, 15, va='t', lh=1.6)
    p.art(seal, p.cx - 40, 578, 80, ['@1', '@2'], nm='Seal')
    p.foot(56, 700, 483)
    return p


def noir(colours, fonts, emblem, tones, wide, given):
    """Dark paper, a gold emblem over the title, the signatures on ivory at the foot."""
    p = Page('portrait', colours, fonts, bg={'g': 'radial', 's': [[0, '@6'], [1, '@5']]})
    gold = metal('@1', '@2', '#fbf0c4')
    p.rect('Gold line', 24, 24, 547, 636, None, stroke='@1', sw=1.4)
    p.rect('Gold line, inner', 30, 30, 535, 624, None, stroke='@2', sw=0.6)
    p.logo(p.cx, 62, 196, 'logo-light', 'c')
    p.art(emblem, p.cx - wide / 2, 134, wide, tones, nm='Emblem')
    p.caps('Title', '{{title}}', 57, 274, 481, 44, 26, '@head', gold, ls=80, one=1)
    p.rule(p.cx - 40, 332, 80, '@1', 1.2)
    p.text('Given to', given, 97, 350, 401, 20, 14, fill='@4')
    p.name(57, 378, 481, 96, 64, '@script', gold)
    p.text('What for', LINES, 77, 496, 441, 84, 15, lh=1.55)
    p.plate_foot(*FOOT, band=True, edge='@1')
    return p


def archway(colours, fonts, arch, pattern, size, given):
    """A tall carved arch in patterned stone, the words inside it."""
    p = Page('portrait', colours, fonts, bg='@1')
    p.pattern(pattern, 0, 0, p.w, 690, size, ['@2'], o=0.4)
    p.shape('Arch edge', arch, 46, 30, 503, 660, '@2')
    p.shape('Arch', arch, 54, 40, 487, 650, '@5')
    p.rect('Floor', 0, 690, p.w, 152, '@5')
    p.rect('Floor edge', 0, 686, p.w, 4, '@2')
    p.logo(p.cx, 178, 186, al='c')
    p.text('Title', '{{title}}', 87, 246, 421, 48, 30, '@head', '@1', one=1)
    p.art('divider-lotus', p.cx - 80, 300, 160, ['@2', '@1'])
    p.text('Given to', given, 97, 344, 401, 20, 14, fill='@4')
    p.name(82, 370, 431, 92, 56)
    p.text('What for', LINES, 87, 486, 421, 80, 15, lh=1.55)
    p.foot(*FOOT)
    return p


def doorway(colours, fonts, edge, high, lamp, given):
    """A garland above, a pair of lamps, and a threshold of colour under the words."""
    p = Page('portrait', colours, fonts)
    p.rect('Lintel', 0, 0, p.w, 14, '@1')
    p.strip(edge, 0, 14, p.w, high, ['@2', '@1'])
    p.logo(p.cx, 112, 206, al='c')
    p.text('Title', '{{title}}', 57, 186, 481, 50, 35, '@head', '@1', one=1, b=1)
    p.art('divider-toran' if 'toran' in edge else 'divider-lotus', p.cx - 85, 246, 170, ['@2', '@1'])
    p.text('Given to', given, 97, 300, 401, 20, 14, fill='@4')
    p.name(57, 326, 481, 92, 62)
    p.text('What for', LINES, 77, 440, 441, 80, 15, lh=1.55)
    for x, fx in ((80, 0), (p.w - 170, 1)):
        p.art(lamp, x, 552, 90, ['@1', '@2'], fx=fx, nm='Lamp')
    p.art('icon-rangoli', p.cx - 48, 552, 96, ['@1', '@2'], nm='Rangoli')
    p.rect('Threshold', 0, 668, p.w, 10, '@1')
    p.rect('Threshold, gold', 0, 678, p.w, 3, '@2')
    p.foot(*FOOT)
    return p


def sunrise(colours, fonts, drawing, given):
    """Half a mandala comes down from the upper edge; the logo stands in its heart."""
    p = Page('portrait', colours, fonts)
    p.art(drawing, p.cx - 270, -270, 540, ['@1', '@2'], h=540, nm='Mandala')
    p.shape('Heart of the mandala', 'ellipse', p.cx - 130, -130, 260, 260, '@5', stroke='@2', sw=1.6)
    p.logo(p.cx, 36, 172, al='c')
    p.text('Title', '{{title}}', 57, 300, 481, 52, 36, '@head', '@1', one=1)
    p.text('Given to', given, 97, 366, 401, 20, 14, fill='@4', i=1)
    p.name(57, 394, 481, 96, 64)
    p.art('divider-diamond', p.cx - 90, 504, 180, ['@2', '@1'])
    p.text('What for', LINES, 77, 530, 441, 84, 15, lh=1.55)
    p.rule(45, 688, 505, '@2', 0.8)
    p.foot(*FOOT)
    return p


def wreath(colours, fonts, ring, tones, given, inner=170):
    """A wreath at the head holds the title, everything below it on the middle axis."""
    p = Page('portrait', colours, fonts)
    p.art(ring, p.cx - 165, 40, 330, tones, nm='Wreath')
    p.logo(p.cx, 158, 140, al='c')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', p.cx - inner / 2, 200, inner, 66, 21, '@head', '@1', lh=1.3)
    p.text('Given to', given, 97, 404, 401, 20, 14, fill='@4', i=1)
    p.name(57, 432, 481, 98, 66)
    p.rule(p.cx - 60, 542, 120, '@2', 1.6)
    p.text('What for', LINES, 77, 560, 441, 84, 15, lh=1.55)
    p.foot(*FOOT)
    return p


def bouquet(colours, fonts, corner, tones, given):
    """Flowers fill the two opposite corners of a fine frame above the signature row."""
    p = Page('portrait', colours, fonts)
    p.rect('Fine frame', 34, 34, 527, 640, None, stroke='@2', sw=1)
    p.art(corner, 18, 18, 210, tones, nm='Flowers above')
    p.art(corner, 367, 480, 210, tones, nm='Flowers below', r=180)
    p.logo(530, 62, 190, al='r')
    p.text('Title', '{{title}}', 82, 236, 431, 60, 46, '@script', '@1', one=1)
    p.text('Given to', given, 97, 306, 401, 20, 14, fill='@4')
    p.name(72, 332, 451, 84, 46, '@head', '@3')
    p.rule(p.cx - 45, 428, 90, '@2', 1.6)
    p.text('What for', LINES, 97, 446, 401, 80, 15, lh=1.55)
    p.foot(*FOOT)
    return p


def medal(colours, fonts, ribbon, sign, heading, given):
    """A medal on its ribbon hangs from the upper edge into the page, the logo between the ribbon's arms."""
    p = Page('portrait', colours, fonts)
    for n, (wide, colour) in enumerate(zip((56, 32, 10), ribbon)):
        out, inside = 225 + wide * 0.75, 225 - wide * 0.75      # a V, its arms parallel
        p.path(f'Ribbon {n + 1}', f'M{p.cx - out} 0H{p.cx - inside}L{p.cx} {inside * 0.69:.1f}L{p.cx + inside} 0'
                                  f'H{p.cx + out}L{p.cx} {out * 0.69:.1f}Z', colour)
    p.logo(p.cx, 32, 138, al='c')
    gold = metal('#d6a932', '#8f6a17', '#fdf0bd', 35)
    p.shape('Ring', 'ellipse', p.cx - 13, 168, 26, 26, None, stroke='#b98a25', sw=5)
    p.shape('Medal', 'ellipse', p.cx - 66, 188, 132, 132, gold)
    p.shape('Medal, inside', 'ellipse', p.cx - 55, 199, 110, 110, '#f3d67c', stroke='#a87c1e', sw=1.4)
    p.art('laurel-classic', p.cx - 46, 210, 92, ['#a87c1e'], nm='Laurel', h=88)
    if sign == 'star':
        p.shape('Star', 'star5', p.cx - 21, 232, 42, 42, '#8a6414')
    else:
        p.text('Number', sign, p.cx - 25, 226, 50, 54, 42, '@head', '#7a5710', b=1)
    p.text('Place', heading, 57, 352, 481, 66, 50, '@head', '@1', one=1, b=1)
    p.caps('Title', '{{title}}', 77, 420, 441, 20, 12, fill='@4', ls=240)
    p.text('Given to', given, 97, 466, 401, 20, 14, fill='@4')
    p.name(57, 490, 481, 88, 50, '@head', '@3')
    p.text('What for', LINES, 77, 594, 441, 78, 14.5, lh=1.5)
    p.foot(*FOOT)
    return p


def pennant(colours, fonts, shape, art, tones, given):
    """A tall banner hangs from a rod and carries the logo, a drawing and the title."""
    p = Page('portrait', colours, fonts)
    p.rect('Rod', 104, 38, 387, 7, '@2', rad=3)
    for x in (96, 485):
        p.shape('End of the rod', 'ellipse', x, 33, 16, 16, '@2')
    p.shape('Banner', shape, 128, 45, 339, 340, '@1')
    p.logo(p.cx, 72, 190, 'logo-light', 'c')
    p.art(art, p.cx - 40, 140, 80, tones, nm='Drawing')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 148, 228, 299, 78, 28, '@head', '@5', b=1, lh=1.25)
    p.text('Given to', given, 97, 414, 401, 20, 14, fill='@4')
    p.name(57, 440, 481, 92, 58, '@script', '@3')
    p.rule(p.cx - 60, 544, 120, '@2', 2)
    p.text('What for', LINES, 77, 564, 441, 84, 15, lh=1.55)
    p.foot(*FOOT)
    return p


def native(words, colours, look, art):
    """Upright certificates written in Kannada or Hindi."""
    title, given, what, day, _kinds = words
    p = Page('portrait', colours, ('noto', 'noto', 'noto'))
    if look == 'head':
        p.rect('Head', 0, 0, p.w, 262, '@1')
        p.pattern('pattern-jaali', 0, 0, p.w, 262, 40, ['@2'], o=0.22)
        p.strip(art, 0, 262, p.w, 34, ['@2', '@1'])
    else:
        p.rect('Left cloth', 0, 0, 58, 682, '@1')
        p.rect('Right cloth', p.w - 58, 0, 58, 682, '@1')
        for x, turn in ((29, 90), (p.w - 29, -90)):
            p.strip(art, x - 341, 341 - 20, 682, 40, ['@2', '@2'], r=turn)
        p.rect('Cloth hem', 0, 682, p.w, 4, '@2')
    head = look == 'head'
    p.logo(p.cx, 48 if head else 62, 206, 'logo-light' if head else 'logo', 'c')
    p.text('Title', title, 82, 124 if head else 150, 431, 72, 46, '@head', '@5' if head else '@1', b=1, lh=1.3)
    p.caps('Title in English', '{{title}}', 97, 204 if head else 230, 401, 20, 11.5, fill='@5' if head else '@4',
           ls=220)
    y = 336 if head else 296
    p.text('Given to', given, 82, y, 431, 24, 14, fill='@4', lh=1.4)
    p.name(82, y + 32, 431, 80, 42, '@head', '@1', b=1)
    p.rule(p.cx - 70, y + 126, 140, '@2', 1.4)
    p.text('What for', what, 87, y + 144, 421, 78, 16, va='t', lh=1.6)
    p.text('Date', day, 147, y + 224, 301, 22, 12.5, fill='@4')
    p.art('flower-lotus', p.cx - 38, 604, 76, ['@1', '@2'], nm='Lotus')
    p.foot(*FOOT)
    return p


def _native(table, kind, *look):
    return native(table[kind], *look), table[kind][-1]


def _ready(made, key, n, words):
    return ready(made[0], key, n, 'Indian', words + ' portrait upright', made[1])


TEMPLATES = [
    ready(panel('#1f3a5f #b8913d #1d2939 #5f6b7c #fffefa #eef2f8', ('playfair', 'noto', 'greatvibes'),
                'corner-filigree', 118, 'divider-swirl', 'seal-laurel', ['@1', '@2'],
                'This certificate is presented to'),
          'upright-filigree', 'Upright Filigree', 'Classic', 'portrait upright formal ornate blue gold seal'),
    ready(panel('#5e1f2e #b58a3a #2c171c #6f5a5f #fffdf8 #f6ece9', ('cinzel', 'noto', 'greatvibes'),
                'corner-scroll', 112, 'divider-diamond', 'seal-ribbons', ['@1', '@2'],
                'This certificate is presented to'),
          'burgundy-scroll', 'Burgundy Scroll', 'Classic', 'portrait upright formal maroon gold scroll seal'),
    ready(panel('#274c3a #ad8f45 #1c2a22 #5f6f66 #fffefa #ebf2ec', ('tinos', 'tinos', 'dancing'),
                'corner-leaves', 112, 'divider-laurel', 'seal-star', ['@1', '@2'], 'This certificate is presented to'),
          'green-leaves', 'Green Leaves', 'Classic', 'portrait upright formal green leaf classic'),
    ready(degree('#23395d #a8812f #1d2636 #5b6678 #fffdf6 #f1efe4', ('tinos', 'tinos', 'greatvibes'),
                 'edge-guilloche', 16, 'guilloche-rose', 'seal-star'),
          'university-scroll', 'University Scroll', 'Academic',
          'portrait upright degree diploma formal watermark blue'),
    ready(degree('#6a2a1c #b58a3a #2f1d17 #735f57 #fffaf0 #f7eadb', ('cinzel', 'tinos', 'greatvibes'),
                 'edge-laurel', 16, 'guilloche-sun', 'seal-sunburst'),
          'senate-hall', 'Senate Hall', 'Academic', 'portrait upright degree diploma formal brown laurel'),
    ready(noir('#d9b45b #b98a2f #f6efdd #b7ab90 #14120f #2a241a', ('cinzel', 'noto', 'greatvibes'),
               'trophy-cup', ['@1', '@5'], 96, 'Presented with honour to'),
          'black-tie', 'Black Tie', 'Awards', 'portrait upright dark black gold trophy award night', WINNERS),
    ready(noir('#d8b65f #a77f2c #f3efe2 #a9b1c6 #0d1730 #1a2747', ('playfair', 'noto', 'dancing'),
               'badge-crown', ['@5', '@1'], 124, 'Presented with honour to'),
          'midnight-crown', 'Midnight Crown', 'Awards', 'portrait upright dark blue gold crown award'),
    ready(noir('#dcbc6a #a98434 #f4f0df #a9c0b2 #0b2f26 #15463a', ('cinzel', 'noto', 'greatvibes'),
               'laurel-full', ['@1', '@2'], 126, 'Presented with honour to'),
          'emerald-laurel', 'Emerald Laurel', 'Awards', 'portrait upright dark green gold laurel honour'),
    ready(archway('#26336b #c98a2b #1e2340 #62688a #fffdf6 #ecebf6', ('playfair', 'noto', 'greatvibes'),
                  'arch-mughal', 'pattern-jaali', 36, 'This certificate is presented to'),
          'palace-window', 'Palace Window', 'Indian', 'portrait upright arch jaali indigo gold heritage'),
    ready(archway('#7c2d2d #dba13f #33191a #775d5a #fffaf1 #f8e8d4', ('cinzel', 'noto', 'dancing'),
                  'arch-gothic', 'pattern-temple', 34, 'This certificate is presented to'),
          'temple-window', 'Temple Window', 'Indian', 'portrait upright arch temple red gold heritage'),
    ready(doorway('#7a1f1f #d98a1f #3a1d14 #7d6050 #fffaf0 #fbe9c8', ('playfair', 'noto', 'greatvibes'),
                  'edge-toran', 74, 'icon-samay', 'Presented with joy to'),
          'welcome-toran', 'Welcome Toran', 'Indian', 'portrait upright toran mango leaves lamp rangoli festival'),
    ready(doorway('#1f5135 #d08c1d #1f2d22 #5c6d5f #fffef6 #e8f0dc', ('poppins', 'noto', 'dancing'),
                  'edge-lotus', 50, 'icon-kalash', 'Presented with joy to'),
          'kalash-door', 'Kalash Door', 'Indian', 'portrait upright kalash lotus green festival pongal onam'),
    ready(sunrise('#0f4c5c #c9962f #14303a #56707a #fbfdfb #dff0ea', ('playfair', 'noto', 'greatvibes'),
                  'seal-mandala', 'This certificate is presented to'),
          'mandala-sunrise', 'Mandala Sunrise', 'Indian', 'portrait upright mandala teal yoga meditation wellness'),
    ready(sunrise('#6b2c6e #c79a34 #2f1931 #75607a #fffbf4 #f3e6f1', ('cinzel', 'noto', 'dancing'),
                  'guilloche-star', 'This certificate is presented to'),
          'violet-rosette', 'Violet Rosette', 'Elegant', 'portrait upright violet gold rosette lace'),
    ready(wreath('#5c3a4d #d98ba3 #37242f #7d6a74 #fffdfb #f9e9ee', ('playfair', 'noto', 'greatvibes'),
                 'wreath-flowers', ['#7fa184', '#e294aa', '#f3c969'], 'Presented with love and thanks to'),
          'flower-crown', 'Flower Crown', 'Elegant', 'portrait upright flower wreath pink floral women day'),
    ready(wreath('#2c4a7a #d7a94b #1e2b42 #61708a #ffffff #e9eff9', ('montserrat', 'noto', 'dancing'),
                 'wreath-lotus', ['@1', '@2'], 'This certificate is awarded to'),
          'lotus-wreath', 'Lotus Wreath', 'Elegant', 'portrait upright lotus wreath blue calm'),
    ready(bouquet('#8c2f4b #c9a45c #3a1c26 #7b626a #fffdfb #f7e5e9', ('playfair', 'noto', 'greatvibes'),
                  'corner-rose', ['#5d8a66', '#d0597b'], 'Given with affection to'),
          'two-roses', 'Two Roses', 'Elegant', 'portrait upright rose floral pink farewell'),
    ready(bouquet('#24534a #b99a5b #1d312c #60736e #fffefa #e8f0ea', ('montserrat', 'noto', 'dancing'),
                  'corner-fern', ['#3f7a63', '#a9c7a0'], 'Given with thanks to'),
          'forest-letter', 'Forest Letter', 'Elegant', 'portrait upright fern leaf green botanical'),
    ready(medal('#1d3f77 #d9a531 #1b2638 #5e6a7d #ffffff #e9eff9', ('montserrat', 'noto', 'dancing'),
                ('#1d3f77', '#ffffff', '#d9a531'), '1', '{{position}}', 'Proudly awarded to'),
          'medal-day', 'Medal Day', 'Awards', 'portrait upright medal ribbon first winner sports prize', 'winner'),
    ready(medal('#8a1f2d #c9952f #2c1a1d #6f5d60 #fffdfa #f8e9e9', ('playfair', 'noto', 'dancing'),
                ('#8a1f2d', '#f2dfb0', '#8a1f2d'), 'star', 'Well done', 'Proudly awarded to'),
          'well-done', 'Well Done', 'Awards', 'portrait upright medal ribbon merit red school prize', WINNERS),
    ready(pennant('#22427a #e0a63a #1c2840 #606c84 #ffffff #e9eef9', ('poppins', 'noto', 'dancing'),
                  'gonfalon-tails', 'icon-cap', ['@5', '@2'], 'Presented to'),
          'college-banner', 'College Banner', 'Academic', 'portrait upright banner flag graduation cap blue'),
    ready(pennant('#7b2442 #e3b04b #321722 #755f68 #fffdfb #f8e8ee', ('cinzel', 'noto', 'greatvibes'),
                  'gonfalon', 'icon-masks', ['@5', '@2'], 'Presented to'),
          'festival-banner', 'Festival Banner', 'Culture', 'portrait upright banner drama theatre fest maroon'),
    _ready(_native(KANNADA, 'attended', '#8c1c2b #d9a531 #33151a #7a5a5c #fffdf8 #f9ecd9', 'head', 'edge-toran'),
           'kannada-upright', 'Kannada: Toran', 'kannada participation karnataka rajyotsava'),
    _ready(_native(KANNADA, 'thanks', '#26336b #c98a2b #1e2340 #62688a #fffdf6 #ecebf6', 'cloth', 'edge-zari'),
           'kannada-silk', 'Kannada: Silk Border', 'kannada appreciation thanks volunteer guest silk'),
    _ready(_native(HINDI, 'attended', '#1f5135 #d9a02d #1f2d22 #5c6d5f #fffef6 #e8f0dc', 'cloth', 'edge-paisley'),
           'hindi-silk', 'Hindi: Silk Border', 'hindi participation hindi diwas paisley'),
    _ready(_native(HINDI, 'won', '#5b1a5e #d1a23a #2f1931 #75607a #fffbf4 #f3e6f1', 'head', 'edge-lotus'),
           'hindi-upright', 'Hindi: Lotus Head', 'hindi winner prize honour lotus'),
]
