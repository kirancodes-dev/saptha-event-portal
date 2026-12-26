"""
certstudio/templates/_landscapes.py — the wide arrangements of an event's certificate (UPG-824).

Each is a function that fills a Scene (842 × 595 points): what is drawn, where
the event's picture stands, where the words are and where the QR code has its
own clear place. `arrangement` lists it with the styles that suit it, the ways
of setting the words that fit, and whether it is a night page or has a mirror image.
"""
import math

from ._scene import Scene

LANDSCAPES = {}
PORTRAITS = {}


def arrangement(styles, voices='classic headline named', dark=False, turns=True, kinds='', where=LANDSCAPES):
    def keep(draw):
        where[draw.__name__] = {'draw': draw, 'styles': styles.split(), 'voices': voices.split(), 'dark': dark, 'turns': turns, 'kinds': kinds}
        return draw
    return keep


# ── The picture on one side ─────────────────────────────────────────────────

@arrangement('Modern Playful Elegant Festive')
def tide(p: Scene):
    p.path('Back wave', 'M0 0H334C292 96 372 190 326 300C288 400 360 492 312 595H0Z', '@6')
    p.path('Middle wave', 'M0 0H318C276 96 356 190 310 300C272 400 344 492 296 595H0Z', '@2')
    p.path('Front wave', 'M0 0H296C254 96 334 190 288 300C250 400 322 492 274 595H0Z', '@1')
    p.dots(24, 28, 7, 4, 17, 1.7, '@5', o=0.35)
    p.dots(24, 512, 7, 4, 17, 1.7, '@5', o=0.35)
    p.disc(143, 292, 122, '@5', 'Behind the picture')
    p.rings(143, 292, 130, c='@2', sw=2, o=1)
    p.picture(143, 292, 188)
    p.words(364, 436, al='l', voice=p.voice)
    p.row(364, 436, al='l')


@arrangement('Modern Bold Digital')
def slant(p):
    p.path('Panel', 'M0 0H322L202 595H0Z', '@1')
    p.path('Pattern on the panel', 'M0 0H322L262 298H0Z', '@5', o=0.05)
    p.path('Stripe', 'M330 0H352L232 595H210Z', '@2')
    p.path('Thin stripe', 'M360 0H367L247 595H240Z', '@6')
    p.stand(p.pick('hexagon', 'ellipse', 'octagon'), 134, 262, 232)
    p.picture(134, 262, 170)
    p.dots(26, 452, 8, 5, 18, 1.8, '@2', o=0.8)
    p.words(388, 414, al='l', voice=p.voice, title=54)
    p.row(300, 502, al='l')


@arrangement('Modern Elegant Playful Minimal')
def porthole(p):
    p.disc(62, 290, 262, '@1', 'Great circle')
    p.rings(62, 290, 274, 284, c='@2', sw=1.4, o=0.9)
    p.disc(142, 290, 132, '@5', 'Behind the picture')
    p.rings(142, 290, 141, c='@2', sw=2.4, o=1)
    p.picture(142, 290, 204)
    p.disc(316, 74, 20, '@2', 'Dot')
    p.disc(346, 116, 8, '@6', 'Dot')
    p.disc(300, 530, 13, '@6', 'Dot')
    p.disc(273, 556, 6, '@2', 'Dot')
    p.words(376, 420, al='l', voice=p.voice, title=54)
    p.row(376, 420, al='l')


@arrangement('Playful Minimal Modern', turns=True)
def snapshot(p):
    p.pattern(p.pick('pattern-graph', 'pattern-dots', 'pattern-plus', 'pattern-circles'), 0, 0, 842, 595, p.pick(34, 20, 26, 34), ['@2'], o=0.22)
    p.card(26, 26, 790, 543, rad=10, depth=0, o=0.9)
    p.frame((26, 1.4, '@2', 'round', 10))
    p.rect('Photo', 62, 104, 236, 284, '#ffffff', r=353, stroke='@4', sw=0.6)
    p.rect('Photo ground', 76, 118, 208, 208, '@2', r=353, o=0.24)
    p.picture(184, 224, 184, turn=353)
    p.rect('Tape', 132, 88, 92, 26, '@6', r=349, o=0.55)
    p.art(p.pick('divider-star', 'divider-dots', 'divider-diamond', 'divider-wave'), 108, 356, 170, ['@2', '@1'], r=353)
    p.words(334, 458, 50, 432, voice=p.voice, title=52)
    p.row(62, 726)


@arrangement('Elegant Festive Classic', voices='classic headline named formal')
def window(p):
    arch = p.pick('arch', 'arch-mughal', 'arch-gothic', 'arch-onion', 'arch-double')
    p.frame((20, 2.4, '@2'), (27, 0.8, '@1'))
    p.shape('Window', arch, 56, 58, 246, 376, '@1')
    p.shape('Window light', arch, 68, 72, 222, 362, '@2')
    p.shape('Window view', arch, 74, 79, 210, 355, '@5')
    p.rays(179, 270, 104, '@2', 24, o=0.22)
    p.picture(179, 270, 178)
    p.rect('Sill', 46, 430, 266, 10, '@1')
    p.rect('Lower sill', 56, 440, 246, 5, '@2')
    p.words(334, 456, 50, 432, voice=p.voice, title=52)
    p.row(62, 718, 456)


@arrangement('Classic Festive', voices='classic headline named formal')
def standard(p):
    p.frame((18, 5, '@1'), (28, 1, '@2'), (33, 1, '@2'))
    p.rect('Rod', 52, 44, 240, 8, '@2', rad=4)
    for x in (52, 292):
        p.disc(x, 48, 8, '@1', 'Rod end')
    shape = p.pick('gonfalon', 'gonfalon-tails', 'pennant')
    p.shape('Hanging banner', shape, 66, 52, 212, 392, '@1')
    p.shape('Inner line', shape, 76, 58, 192, 366, None, stroke='@2', sw=1.4)
    p.disc(172, 214, 84, '@5', 'Behind the picture')
    p.rings(172, 214, 90, c='@2', sw=2.6, o=1)
    p.picture(172, 214, 128)
    p.shape('Star', p.pick('star5', 'star8', 'diamond'), 160, 86, 24, 24, '@2')
    p.words(316, 470, 52, 432, voice=p.voice, title=54)
    p.row(62, 718, 456)


@arrangement('Modern Playful Digital')
def blocks(p):
    s = 148.75
    p.rect('Panel', 0, 0, 2 * s, 595, '@1')
    p.rect('Picture tile', 0, s, 2 * s, 2 * s, '@5')
    p.rect('Tint', 0, s, 2 * s, 2 * s, '@2', o=0.2)
    p.picture(s, 2 * s, 232)
    p.rect('Tile', s, 0, s, s, '@2')
    p.path('Quarter circle', f'M0 0H{s}A{s} {s} 0 0 1 0 {s}Z', '@6')
    p.path('Quarter circle', f'M{2 * s} {s}H{s}A{s} {s} 0 0 1 {2 * s} 0Z', '@5')
    p.rect('Tile', 0, 3 * s, s, s, '@6')
    p.path('Half circle', f'M0 {4 * s}A{s / 2} {s / 2} 0 0 1 {s} {4 * s}Z', '@5')
    p.path('Half circle', f'M0 {3 * s}A{s / 2} {s / 2} 0 0 0 {s} {3 * s}Z', '@2')
    p.dots(s + 26, 3 * s + 26, 5, 5, 24.2, 5, '@2')
    p.words(336, 466, al='l', voice=p.voice, title=54)
    p.row(336, 466, al='l')


@arrangement('Digital Modern Minimal')
def hive(p):
    p.art('bg-hexagons', 0, 0, 842, ['@2', '@6'], 'Faint hexagons', o=0.1)
    for x, y, size, fill, edge in ((52, 66, 116, '@6', None), (252, 78, 74, None, '@2'), (36, 456, 96, '@2', None), (270, 420, 88, None, '@6'),
                                   (18, 262, 60, None, '@2'), (304, 252, 40, '@2', None)):
        p.stand('hexagon', x, y, size, fill, 'Hexagon', stroke=edge, sw=2.4 if edge else None)
    p.stand('hexagon', 158, 252, 296, '@1', 'Great hexagon')
    p.stand('hexagon', 158, 252, 262, '@5')
    p.stand('hexagon', 158, 252, 246, None, 'Inner line', stroke='@2', sw=1.6)
    p.picture(158, 252, 186)
    p.words(352, 446, al='l', voice=p.voice, title=54)
    p.row(352, 446, al='l')


@arrangement('Playful Modern Bold Festive')
def ticket(p):
    p.rect('Ground', 0, 0, 842, 595, '@2', o=0.28)
    p.pattern(p.pick('pattern-dots', 'pattern-stripes', 'pattern-chevrons', 'pattern-stars'), 0, 0, 842, 595, p.pick(16, 14, 22, 34), ['@1'], o=0.12)
    line = 'M46 38H246A15 15 0 0 0 276 38H796A18 18 0 0 1 814 56V539A18 18 0 0 1 796 557H276A15 15 0 0 0 246 557H46A18 18 0 0 1 28 539V56A18 18 0 0 1 46 38Z'
    p.path('Shadow', line.replace('M46 38', 'M46 42'), '#000000', o=0.12)
    p.path('Ticket', line, '@5')
    p.path('Stub', 'M46 38H246A15 15 0 0 0 261 53V542A15 15 0 0 0 246 557H46A18 18 0 0 1 28 539V56A18 18 0 0 1 46 38Z', '@1')
    p.post(261, 58, 479, '@5', 2.4, 'Tear line', dash='dash')
    p.disc(145, 190, 94, '@5', 'Behind the picture')
    p.rings(145, 190, 101, c='@2', sw=2, o=1)
    p.picture(145, 190, 142)
    p.art(p.pick('divider-star', 'divider-chevrons', 'divider-diamond'), 60, 324, 170, ['@2', '@5'])
    p.plate(145, 392)
    p.words(296, 490, 62, 432, al='l', voice=p.voice, title=56)
    p.signed(296, 490, 446, al='l')


@arrangement('Bold Playful', voices='classic headline ribbon')
def boom(p):
    p.art('bg-halftone', 0, 0, 842, ['@2', '@6'], 'Halftone', o=0.3)
    p.frame((14, 5, '@1'))
    p.stand(p.pick('burst16', 'burst24', 'burst40'), 178, 250, 330, '@1', 'Burst shadow', r=6)
    p.stand(p.pick('burst16', 'burst24', 'burst40'), 170, 242, 324, '@2', 'Burst', r=6)
    p.stand(p.pick('burst16', 'burst24', 'burst-soft'), 170, 242, 252, '@5', r=14)
    p.picture(170, 242, 158)
    for x, y, r in ((330, 72, 15), (54, 446, 11), (316, 420, 9)):
        p.shape('Spark', 'star4', x - r, y - r, 2 * r, 2 * r, '@6')
    p.words(352, 440, 48, 430, voice=p.voice, title=60)
    p.row(62, 718)


@arrangement('Playful Festive Elegant')
def papercut(p):
    layers = (('@1', 336, 0), ('@6', 306, 40), ('@2', 280, 80))
    for fill, x, turn in layers:
        d = f'M0 0H{x}C{x - 60 + turn / 2} 70 {x + 46 - turn} 150 {x - 6} 230C{x - 60 + turn / 3} 310 {x + 34} 370 {x - 14} 450C{x - 48} 510 {x - 10 + turn / 4} 556 {x - 30} 595H0Z'
        if fill != '@1':
            p.path('Shadow', d, '#000000', o=0.16)
        p.path('Paper layer', d.replace(f'H{x}C', f'H{x - 6}C'), fill)
    p.disc(134, 290, 119, '#000000', 'Shadow', o=0.15)
    p.disc(132, 286, 116, '@5', 'Behind the picture')
    p.picture(132, 286, 176)
    for x, y, r in ((46, 74, 13), (112, 44, 8), (212, 96, 10), (54, 508, 9), (138, 538, 13), (214, 492, 7)):
        p.shape('Cut-out', p.pick('star5', 'flower6', 'star8', 'ellipse'), x - r, y - r, 2 * r, 2 * r, '@5')
    p.words(374, 424, al='l' if p.n % 2 else 'c', voice=p.voice, title=54)
    p.row(374, 424, al='l' if p.n % 2 else 'c')


@arrangement('Playful Elegant Minimal')
def postcard(p):
    for y in (0, 581):
        p.bars(-20, y + 14, 32, 14, 14, 14, 10, ['@1', '@2'], 'Airmail stripe')
    p.frame((30, 1, '@2'))
    p.stand('stamp', 176, 246, 300, '@1', r=356)
    p.rect('Stamp paper', 92, 122, 168, 248, '@5', r=356)
    p.rect('Stamp ground', 100, 130, 152, 232, '@2', r=356, o=0.25)
    p.picture(176, 246, 146, turn=356)
    for r in (48, 40):
        p.disc(280, 122, r, None, 'Postmark', stroke='@1', sw=1.6, o=0.55)
    p.path('Postmark waves', ''.join(f'M322 {98 + n * 12}q13 -8 26 0t26 0' for n in range(4)), None, stroke='@1', sw=1.6, o=0.4)
    p.words(326, 460, 78, 432, voice=p.voice, title=50, logo=0 if p.voice == 'classic' else 150)
    if p.voice == 'classic':
        p.logo(p.at(786), 48, 150, al='l' if p.turned else 'r')
    p.row(62, 718)


@arrangement('Bold Classic Modern', voices='classic headline named')
def shield(p):
    p.bars(-120, 595, 3, 44, 14, 595, 250, ['@1', '@2', '@6'], 'Slanting band')
    p.stand(p.pick('shield', 'shield-top', 'shield-point', 'shield-round'), 172, 254, 330, '@1', 'Shield')
    p.stand(p.pick('shield', 'shield-top', 'shield-point', 'shield-round'), 172, 254, 302, '@2', 'Shield line')
    p.stand(p.pick('shield', 'shield-top', 'shield-point', 'shield-round'), 172, 254, 290, '@5')
    p.picture(172, 240, 176)
    p.words(366, 430, al='l', voice=p.voice, title=54)
    p.row(330, 466, al='l')


@arrangement('Modern Bold Playful')
def reel(p):
    p.rect('Film', 46, 0, 226, 595, '@1')
    for x in (52, 256):
        p.path('Film holes', ''.join(f'M{x} {8 + n * 24.4:.1f}h10v13h-10z' for n in range(25)), '@5')
    for n, (tint, part) in enumerate((('@2', 0.35), ('@6', 0.2), ('@2', 0.2))):
        y = 24 + n * 186
        p.rect('Frame', 72, y, 174, 176, '@5', rad=5)
        p.rect('Tint', 72, y, 174, 176, tint, rad=5, o=part)
        p.picture(159, y + 88, (138, 156, 138)[n])
    p.words(312, 490, al='l', voice=p.voice, title=56)
    p.row(312, 490, al='l')


@arrangement('Festive Elegant Classic', voices='classic headline named ribbon')
def rose(p):
    p.frame((18, 1.2, '@2'), (24, 3, '@1'), (30, 1.2, '@2'))
    x, y = 186, 250
    p.disc(x, y, 146, '@1', 'Window')
    p.rays(x, y, 139, '@2', 16, 'Glass')
    p.path('More glass', ''.join('M{:.1f} {:.1f}L{:.1f} {:.1f}A139 139 0 0 1 {:.1f} {:.1f}Z'.format(
        x, y, *(v for a in (n * math.pi / 8 + math.pi / 32 + 0.02, (n + 1) * math.pi / 8 - math.pi / 32 - 0.02)
                for v in (x + 139 * math.cos(a), y + 139 * math.sin(a)))) for n in range(0, 16, 2)), '@6')
    p.path('Petals', ''.join(f'M{x + 118 * math.cos(n * math.pi / 8) - 9:.1f} {y + 118 * math.sin(n * math.pi / 8):.1f}a9 9 0 1 0 18 0a9 9 0 1 0 -18 0Z'
                             for n in range(16)), '@5')
    p.disc(x, y, 101, '@1', 'Ring')
    p.disc(x, y, 95, '@5', 'Behind the picture')
    p.picture(x, y, 142)
    p.words(356, 432, 50, 432, voice=p.voice, title=52)
    p.row(62, 718, 456)


@arrangement('Modern Festive Minimal Playful')
def quilt(p):
    for x, y, size, fill, part in ((160, 262, 310, '@1', 1), (160, 262, 276, '@2', 1), (160, 262, 262, '@5', 1), (30, 104, 96, '@6', 1), (290, 104, 72, '@2', 0.5),
                                   (30, 420, 72, '@2', 0.5), (290, 420, 96, '@6', 1), (160, 58, 40, '@2', 1), (160, 468, 40, '@2', 1)):
        p.stand('diamond', x, y, size, fill, 'Diamond', o=part if part < 1 else None)
    p.picture(160, 262, 142)
    p.words(362, 434, al='l', voice=p.voice, title=54)
    p.row(362, 434, al='l')


@arrangement('Bold Playful Modern')
def torn(p):
    def edge(x, seed):
        d, n, y = f'M0 0H{x}', seed, 0
        while y < 595:
            n = (n * 48271) % 2147483647
            y = min(595, y + 9 + n % 19)
            d += f'L{x + (n // 97) % 25 - 12} {y}'
        return d + 'H0Z'
    p.path('Torn paper', edge(326, 5 + p.n), '@2')
    p.path('Paper edge', edge(308, 29 + p.n), '#ffffff')
    p.path('Torn panel', edge(301, 29 + p.n), '@1')
    p.pattern(p.pick('pattern-triangles-small', 'pattern-plus', 'pattern-dots', 'pattern-sparks'), 0, 0, 280, 595, p.pick(50, 30, 18, 40), ['@5'], o=0.13)
    p.disc(146, 270, 116, '@5', 'Behind the picture')
    p.picture(146, 270, 174)
    p.words(356, 446, al='l', voice=p.voice, title=56)
    p.row(356, 446, al='l')


@arrangement('Playful Bold Elegant')
def brush(p):
    p.stand(p.pick('blob1', 'blob3', 'blob4', 'blob6'), 170, 250, 350, '@2', 'Paint', o=0.35)
    p.stand(p.pick('blob2', 'blob5', 'blob1', 'blob3'), 176, 246, 280, '@1', 'Paint')
    p.stand(p.pick('blob2', 'blob5', 'blob1', 'blob3'), 176, 246, 252, '@5')
    p.picture(176, 246, 170)
    p.shape('Brush stroke', 'brush1', 44, 408, 250, 24, '@6')
    p.shape('Splash', 'splash', 278, 58, 58, 58, '@6')
    p.shape('Brush stroke', 'brush2', 0, 566, 842, 40, '@1')
    p.words(362, 434, voice=p.voice, title=56, al='l' if p.n % 2 else 'c')
    p.row(330, 466, 448, al='l' if p.n % 2 else 'c')


@arrangement('Minimal Modern Elegant')
def contour(p):
    p.art('bg-contours', 0, 0, 842, ['@2'], 'Contour lines', o=0.4)
    p.stand(p.pick('blob2', 'blob4', 'blob6'), 172, 258, 316, '@6', 'Patch', o=0.18)
    p.disc(172, 258, 116, '@5', 'Behind the picture')
    p.rings(172, 258, 116, c='@1', sw=2.4, o=1)
    p.rings(172, 258, 124, c='@2', sw=1, o=1)
    p.picture(172, 258, 172)
    p.rect('Foot line', 0, 585, 842, 10, '@1')
    p.words(352, 440, voice=p.voice, title=54, al='l' if p.n % 2 else 'c')
    p.row(62, 718, 456)


@arrangement('Minimal Modern', voices='headline named classic')
def letterhead(p):
    p.rect('Top bar', 0, 0, 842, 12, '@1')
    p.rect('Accent bar', 0, 12, 210, 5, '@2')
    p.disc(682, 232, 128, '@2', 'Tint', o=0.16)
    p.picture(682, 232, 218)
    p.post(60, 66, 366, '@2', 3, 'Side line')
    p.words(84, 446, 58, 436, al='l', voice=p.voice, title=54)
    p.row(60, 722, al='l')


@arrangement('Modern Playful Festive')
def quarters(p):
    p.disc(842, 0, 318, '@2', 'Quarter circle', o=0.25)
    p.disc(842, 0, 318, None, 'Quarter ring', stroke='@1', sw=16)
    p.disc(842, 0, 292, None, 'Quarter ring', stroke='@2', sw=5)
    p.picture(716, 126, 190)
    p.disc(0, 595, 74, '@1', 'Quarter circle')
    p.disc(0, 595, 52, '@2', 'Quarter circle')
    p.disc(0, 595, 30, '@5', 'Quarter circle')
    p.dots(716, 372, 5, 3, 17, 2.4, '@6')
    p.words(62, 446, al='l', voice=p.voice, title=54)
    p.row(100, 688, 456, al='l')


@arrangement('Modern Digital Bold')
def headline(p):
    p.rect('Header', 0, 0, 842, 184, '@1')
    p.pattern(p.pick('pattern-diamonds', 'pattern-triangles', 'pattern-circuit', 'pattern-waves'), 0, 0, 842, 184, p.pick(26, 34, 60, 30), ['@5'], o=0.09)
    p.rect('Header line', 0, 184, 842, 7, '@2')
    p.disc(700, 190, 112, '@5', 'Behind the picture')
    p.rings(700, 190, 112, c='@2', sw=5, o=1)
    p.picture(700, 190, 164)
    voice = 'headline' if p.voice == 'headline' else 'classic'
    p.words(56, 510, 22, 174, al='l', voice=voice, title=52, only='head', dark=True, logo=150)
    p.words(56, 520, 200, 440, al='l', voice=voice, title=52, only='rest')
    p.row(56, 730, al='l')


@arrangement('Bold Modern Digital', kinds='')
def sash(p):
    p.path('Corner', 'M0 0H404L0 404Z', '@1')
    p.path('Corner stripe', 'M416 0H446L0 446V416Z', '@2')
    p.path('Thin stripe', 'M456 0H466L0 466V456Z', '@6')
    p.path('Far corner', 'M842 595H792L842 545Z', '@1')
    p.disc(136, 138, 98, '@5', 'Behind the picture')
    p.picture(136, 138, 148)
    p.words(330, 462, 40, 432, al='r' if p.n % 3 == 0 and not p.turned else 'c', voice=p.voice, title=54)
    p.row(62, 700)


@arrangement('Classic Elegant Minimal', voices='classic headline named formal')
def folio(p):
    p.rect('Page', 0, 0, 300, 595, '@2', o=0.14)
    p.strip(p.pick('edge-greek', 'edge-guilloche', 'edge-lace', 'edge-diamonds'), 24, 24, 252, 16, ['@1', '@2'])
    p.strip(p.pick('edge-greek', 'edge-guilloche', 'edge-lace', 'edge-diamonds'), 24, 555, 252, 16, ['@1', '@2'])
    p.post(300, 0, 595, '@1', 2.6, 'Fold')
    p.post(305, 0, 595, '@2', 1, 'Fold line')
    p.shape('Oval', 'ellipse', 44, 150, 212, 280, '@5', stroke='@1', sw=2)
    p.shape('Oval line', 'ellipse', 52, 158, 196, 264, None, stroke='@2', sw=1)
    p.picture(150, 290, 164)
    p.art(p.pick('divider-swirl', 'divider-scroll', 'divider-curls', 'flourish-loops'), 82, 76, 136, ['@2', '@1'], h=36)
    p.words(336, 460, voice=p.voice, title=54)
    p.row(336, 460)


# ── The picture on the middle axis ──────────────────────────────────────────

@arrangement('Classic Elegant', voices='classic ribbon named', turns=False)
def laurels(p):
    p.frame((16, 6, '@1'), (28, 1.2, '@2', p.pick('cut', 'scoop', 'notch', 'square'), 18))
    p.art(p.pick('laurel-classic', 'laurel-full', 'laurel-olive', 'laurel-wheat'), 421 - 88, 38, 176, ['@2', '@6'], h=150)
    p.disc(421, 108, 56, '@5', 'Behind the picture')
    p.picture(421, 108, 92)
    p.logo(54, 52, 160)
    p.text('Issued on', '{{issued_on}}', 628, 56, 160, 20, 11.5, fill='@4', al='r')
    p.words(150, 542, 192, 442, logo=0, voice=p.voice, title=44, name=46)
    p.row(62, 718, 458)


@arrangement('Festive Elegant', voices='classic ribbon named', turns=False)
def halo(p):
    p.art(p.pick('event-mandala-16', 'event-mandala-12', 'event-mandala-14'), 421 - 112, -14, 224, ['@1', '@2', '@5', '@6'], 'Mandala', h=224, o=0.55)
    p.disc(421, 98, 63, '@5', 'Behind the picture')
    p.rings(421, 98, 63, c='@1', sw=2.4, o=1)
    p.rings(421, 98, 69, c='@2', sw=1.2, o=1)
    p.picture(421, 98, 94)
    p.frame((14, 1.6, '@2'), (20, 0.8, '@1'), motif={'corner': p.pick('corner-lotus', 'corner-paisley', 'corner-mandala', 'corner-temple', 'corner-kolam'),
                                                       'size': 92, 'in': 20, 'c': ['@1', '@2']})
    p.logo(116, 48, 150)
    p.words(150, 542, 208, 444, logo=0, voice=p.voice, title=40, name=44)
    p.row(76, 690, 454)


@arrangement('Classic Elegant Minimal', voices='formal headline', turns=False)
def watermark(p):
    p.picture(421, 292, 400, o=0.1)
    edge = p.pick('edge-guilloche', 'edge-rope', 'edge-laurel', 'edge-meander')
    p.frame((18, 9, '@1'), (32, 1.4, '@2'), motif={'edge': edge, 'size': 13, 'in': 37, 'es': 15 if edge == 'edge-guilloche' else 11,    # its lines are the finest
                                                   'c': ['@2', '@1']})
    p.disc(730, 110, 48, '@5', 'Behind the picture')
    p.rings(730, 110, 48, c='@2', sw=1.8, o=1)
    p.picture(730, 110, 74)
    p.logo(70, 72, 176)
    p.words(110, 622, 150, 434, logo=0, voice=p.voice, title=44)
    p.row(74, 694, 446)


@arrangement('Modern Bold Festive', voices='named', turns=False)
def dome(p):
    p.disc(421, -50, 254, '@2', 'Dome edge')
    p.disc(421, -50, 243, '@1', 'Dome')
    p.rings(421, -50, 228, c='@2', sw=0.9, o=0.7)
    p.disc(421, 90, 76, '@5', 'Behind the picture')
    p.picture(421, 90, 116)
    p.logo(36, 38, 138)
    p.text('Issued on', '{{issued_on}}', 668, 46, 138, 20, 11.5, fill='@4', al='r')
    p.words(150, 542, 218, 438, logo=0, voice='named', title=50, name=48)
    p.row(62, 718)


@arrangement('Elegant Festive Playful', voices='classic headline ribbon named', turns=False)
def bookends(p):
    for x in (0, 842):
        p.disc(x, 246, 196, '@2', 'Side circle', o=0.18)
        p.disc(x, 246, 176, '@1', 'Side circle')
        p.disc(x, 246, 164, '@5', 'Side circle')
    p.picture(68, 246, 150)
    p.picture(774, 246, 150)
    p.rect('Top line', 0, 0, 842, 10, '@1')
    p.rect('Foot line', 0, 585, 842, 10, '@1')
    p.words(186, 470, 40, 434, voice=p.voice, title=52)
    p.row(62, 718, 458)


@arrangement('Playful Festive', voices='classic headline ribbon')
def bunting(p):
    for n in range(3):
        p.art('banner-bunting', n * 281 - 2, -4, 285, ['@1', '@2', '@6'], h=46)
    p.confetti(['@2', '@6', '@1'], [(306, 40, 500, 545), (40, 90, 270, 330), (40, 440, 760, 130)], 46, 11 + p.n)
    p.stand('burst-soft', 172, 256, 300, '@2', 'Splash of colour', o=0.35)
    p.disc(172, 256, 116, '@5', 'Behind the picture')
    p.rings(172, 256, 116, c='@6', sw=4, o=1)
    p.picture(172, 256, 174)
    p.words(336, 456, 62, 434, voice=p.voice, title=54)
    p.row(62, 718, 458)


# ── Winners ─────────────────────────────────────────────────────────────────

@arrangement('Bold Modern Playful Classic', voices='classic headline named', kinds='winner runner_up position merit special_mention')
def podium(p):
    p.confetti(['@2', '@6', '@1'], [(350, 0, 492, 595), (60, 60, 236, 400)], 26, 23 + p.n)
    for x, high, fill, place in ((36, 96, '@6', '2'), (222, 66, '@6', '3'), (129, 146, '@1', '1')):
        p.rect('Step', x, 540 - high, 93, high, fill)
        p.rect('Step top', x, 540 - high, 93, 7, '@2')
        p.number('Step number', place, x, 548 - high, 93, 44, 34, fill)
    p.rect('Floor', 0, 540, 332, 5, '@2')
    p.rays(175, 236, 172, '@2', 22, o=0.25)
    p.disc(175, 236, 122, '@5', 'Behind the picture')
    p.rings(175, 236, 122, c='@2', sw=6, o=1)
    p.picture(175, 236, 186)
    p.words(364, 436, al='l' if p.n % 2 else 'c', voice=p.voice, title=54)
    p.row(364, 436, al='l' if p.n % 2 else 'c')


@arrangement('Classic Elegant Bold', voices='classic headline named formal', kinds='winner runner_up position merit special_mention')
def rosette(p):
    p.frame((16, 2, '@2'), (23, 6, '@1'), (34, 1, '@2'))
    p.path('Ribbon tail', 'M604 330L560 452L598 440L620 470L668 346Z', '@6')
    p.path('Ribbon tail', 'M716 330L760 452L722 440L700 470L652 346Z', '@6')
    p.stand(p.pick('seal28', 'burst40', 'seal-petal', 'seal18'), 660, 232, 272, '@1', 'Rosette')
    p.disc(660, 232, 113, '@2', 'Rosette ring')
    p.disc(660, 232, 103, '@5', 'Behind the picture')
    p.picture(660, 232, 156)
    p.words(64, 446, 54, 432, voice=p.voice, title=52)
    p.row(62, 470, 454, side='l')


# ── Night pages ─────────────────────────────────────────────────────────────

@arrangement('Night Bold', dark=True)
def spotlight(p):
    p.at_night()
    p.path('Beam', 'M600 0H728L836 420H470Z', {'g': 'linear', 'a': 90, 's': [[0, '@5'], [1, '@1']]}, o=0.34)
    p.path('Beam', 'M842 0L760 0L560 420H842Z', {'g': 'linear', 'a': 90, 's': [[0, '@2'], [1, '@1']]}, o=0.3)
    p.shape('Stage light', 'ellipse', 520, 366, 270, 48, '@2', o=0.35)
    p.disc(655, 236, 128, '@5', 'Behind the picture')
    p.rings(655, 236, 136, c='@2', sw=2.4, o=1)
    p.picture(655, 236, 192)
    p.stars('@5', [(40, 30, 460, 420), (500, 80, 310, 330), (0, 430, 842, 165)], 34, 7 + p.n)
    p.words(56, 440, 40, 430, al='l', voice=p.voice, title=54)
    p.light_row(46, 750, 462)


@arrangement('Night Festive Playful', dark=True)
def aurora(p):
    p.at_night()
    for fill, y, high, part in (('@2', 402, 34, 0.35), ('@6', 420, 26, 0.55), ('@2', 446, 18, 0.9)):
        p.wave('Wave of light', y, high, fill, up=True, o=part, shift=0.5 if fill == '@6' else 0)
    p.stars('@5', [(330, 30, 480, 390), (46, 60, 260, 330)], 46, 19 + p.n)
    p.card(52, 74, 236, 290, rad=16, depth=2)
    p.rect('Tint', 62, 84, 216, 270, '@2', rad=10, o=0.2)
    p.picture(170, 219, 198)
    p.words(326, 470, 40, 398, al='l' if p.n % 2 else 'c', voice=p.voice, title=52, name=50)
    p.light_band(462, edge=None)


@arrangement('Night Classic Elegant', voices='classic ribbon named', dark=True, turns=False)
def regal(p):
    p.at_night()
    p.frame((14, 3, '@2'), (21, 0.8, '@2'), motif={'corner': p.pick('corner-filigree', 'corner-deco-fan', 'corner-scroll', 'corner-line-knot', 'corner-deco-steps'),
                                                     'size': 88, 'in': 27, 'c': ['@2', '@5']})
    p.disc(421, 96, 62, '@5', 'Behind the picture')
    p.rings(421, 96, 68, c='@2', sw=3.4, o=1)
    p.rings(421, 96, 75, c='@2', sw=0.9, o=1)
    p.picture(421, 96, 92)
    for side in (-1, 1):
        p.rule(421 + side * 145 - 60, 96, 120, sw=1.2)
        p.shape('Mark', 'diamond', 421 + side * 212 - 5, 91, 10, 10, '@2')
    p.words(150, 542, 180, 440, logo=0, voice=p.voice, title=44, name=46)
    p.light_row(62, 718, 456)


@arrangement('Digital Night', dark=True)
def neon(p):
    p.at_night()
    p.pattern('pattern-graph', 0, 0, 842, 595, 38, ['@2'], o=0.14)
    p.art('event-circuit-corner', 0 if not p.turned else 0, 0, 170, ['@2', '@6', '@2', '@6'], 'Circuit', o=0.5)
    shape = p.pick('hexagon', 'octagon', 'ellipse')
    for wide, part in ((14, 0.12), (8, 0.25), (2.6, 1)):
        p.stand(shape, 658, 226, 290, None, 'Glowing line', stroke='@2', sw=wide, o=part if part < 1 else None)
    p.stand(shape, 658, 226, 256, '@5')
    p.picture(658, 226, 176)
    p.words(56, 440, 44, 418, al='l', voice=p.voice, title=52)
    p.light_band(456)


@arrangement('Digital Modern Night', dark=True, voices='headline classic named')
def blueprint(p):
    p.at_night()
    p.pattern('pattern-grid', 0, 0, 842, 595, 15, ['@5'], o=0.07)
    p.pattern('pattern-graph', 0, 0, 842, 595, 75, ['@5'], o=0.1)
    p.frame((16, 1.4, '@5'), (24, 0.7, '@5'))
    x, y, s = 56, 78, 268
    p.rect('Drawing sheet', x, y, s, s, '@5')
    p.picture(x + s / 2, y + s / 2, 214)
    p.path('Measure lines', f'M{x} {y - 16}V{y - 4}M{x + s} {y - 16}V{y - 4}M{x - 16} {y}H{x - 4}M{x - 16} {y + s}H{x - 4}', None, stroke='@2', sw=1.2)
    p.add('line', 'Measure', x, y - 12, s, 4, stroke='@2', sw=1.2, a='arrow', b='arrow')
    p.add('line', 'Measure', x - 10 - s / 2, y + s / 2 - 2, s, 4, stroke='@2', sw=1.2, a='arrow', b='arrow', r=90)
    p.path('Cross marks', ''.join(f'M{u - 9} {v}h18M{u} {v - 9}v18' for u in (x, x + s) for v in (y, y + s)), None, stroke='@2', sw=1.4)
    p.words(360, 436, 44, 424, al='l', voice=p.voice, title=50)
    p.light_row(40, 762, 454, rad=0, edge='@5')


@arrangement('Night Playful', dark=True, voices='classic headline ribbon')
def slate(p):
    p.at_night()
    p.pattern(p.pick('pattern-formulas', 'pattern-notes', 'pattern-stars', 'pattern-sparks', 'pattern-molecules'), 0, 0, 842, 595, p.pick(74, 66, 60, 54, 90), ['@5'], o=0.09)
    p.frame((0, 34, '@2'), (17, 1.2, '@5'), (19, 1.2, '@1'))
    p.rect('Sheet', 60, 84, 232, 268, '@5', r=356)
    p.picture(176, 222, 196, turn=356)
    p.disc(176, 92, 9, '@6', 'Pin')
    p.disc(173, 89, 3, '@5', 'Pin light')
    p.words(326, 456, 48, 428, voice=p.voice, title=52)
    p.light_row(54, 734, 454, rad=4, edge=None)


@arrangement('Night Elegant Festive', dark=True, voices='classic headline named')
def moonrise(p):
    p.at_night()
    p.disc(648, 226, 206, '@2', 'Glow', o=0.14)
    p.disc(648, 226, 172, '@2', 'Glow', o=0.2)
    p.disc(648, 226, 140, '@5', 'Moon')
    p.picture(648, 226, 206)
    p.stars('@2', [(40, 30, 440, 420), (450, 40, 392, 380), (0, 430, 842, 165)], 30, 31 + p.n)
    p.path('Hills', 'M0 430C120 380 220 410 330 398C450 384 560 440 690 410C760 394 800 404 842 396V595H0Z', '@6', o=0.55)
    p.path('Front hills', 'M0 446C150 414 260 448 400 432C540 416 700 452 842 428V595H0Z', '@5')
    p.words(56, 420, 40, 386, al='l', voice=p.voice, title=50, name=50)
    p.row(56, 730, 464, al='l')


@arrangement('Night Bold Digital Modern', dark=True)
def ribbons(p):
    p.at_night()
    p.bars(486, 595, 3, 26, 16, 595, 180, ['@2', '@6', '@2'], 'Ribbon')
    p.path('Light side', 'M640 595L820 0H842V595Z', '@5', o=0.08)
    p.stand('octagon', 676, 224, 262, '@2', 'Edge')
    p.stand('octagon', 676, 224, 246, '@5')
    p.picture(676, 224, 182)
    p.words(56, 440, 44, 424, al='l', voice=p.voice, title=56)
    p.light_band(458)
