"""
certstudio/templates/_portraits.py — the upright arrangements of an event's certificate (UPG-824).

The same idea as in _landscapes.py on a page of 595 × 842 points: the picture
in the upper half, the words under it, the signatures and the QR code at the foot.
"""
import math

from ._landscapes import PORTRAITS, arrangement
from ._scene import Scene


def upright(styles, voices='classic headline named', dark=False, turns=False, kinds=''):
    return arrangement(styles, voices, dark, turns, kinds, where=PORTRAITS)


# ── A light page, the picture on top ────────────────────────────────────────

@upright('Modern Elegant Festive Playful')
def canopy(p: Scene):
    p.path('Canopy, back', 'M0 0H595V250C470 338 125 338 0 250Z', '@6')
    p.path('Canopy, middle', 'M0 0H595V236C470 324 125 324 0 236Z', '@2')
    p.path('Canopy', 'M0 0H595V222C470 310 125 310 0 222Z', '@1')
    p.dots(24, 26, 5, 6, 17, 1.7, '@5', o=0.3)
    p.dots(503, 26, 5, 6, 17, 1.7, '@5', o=0.3)
    p.disc(297.5, 196, 134, '@2', 'Ring behind the picture')
    p.disc(297.5, 196, 126, '@5', 'Behind the picture')
    p.picture(297.5, 196, 194)
    p.logo(297.5, 24, 160, 'logo-light', 'c')
    p.words(60, 475, 346, 686, logo=0, voice=p.voice)
    p.row(50, 495)


@upright('Bold Modern Digital', turns=True)
def slope(p):
    p.path('Third colour', 'M0 0H595V196L0 388Z', '@6')
    p.path('Second colour', 'M0 0H595V178L0 370Z', '@2')
    p.path('Slope', 'M0 0H595V158L0 350Z', '@1')
    p.path('Pattern on the slope', 'M595 0V158L298 254V0Z', '@5', o=0.05)
    p.stand(p.pick('ellipse', 'hexagon', 'octagon'), 180, 168, 256)
    p.picture(180, 168, 186)
    p.dots(390, 42, 9, 4, 18, 1.9, '@2', o=0.7)
    p.words(60, 475, 372, 686, al='l', voice=p.voice, title=60)
    p.row(50, 495, al='l')


@upright('Classic Elegant', voices='classic formal headline')
def garland(p):
    p.frame((18, 7, '@1'), (31, 1.2, '@2', p.pick('cut', 'scoop', 'notch', 'square'), 20))
    p.logo(297.5, 56, 176, al='c')
    p.art(p.pick('laurel-classic', 'laurel-full', 'laurel-olive', 'laurel-wheat'), 297.5 - 122, 118, 244, ['@2', '@6'], h=208)
    p.disc(297.5, 214, 80, '@5', 'Behind the picture')
    p.picture(297.5, 214, 138)
    p.words(70, 455, 342, 684, logo=0, voice=p.voice)
    p.row(56, 483, 696)


@upright('Bold Playful Festive')
def rally(p):
    p.rect('Upper half', 0, 0, 595, 330, '@1')
    p.rays(297.5, 330, 460, '@2', 30, o=0.3)
    p.path('Below the horizon', 'M0 330H595V842H0Z', '@5')
    p.rect('Horizon', 0, 326, 595, 8, '@2')
    p.stand(p.pick('burst40', 'seal28', 'seal-petal', 'burst24'), 297.5, 206, 288, '@2', 'Burst')
    p.disc(297.5, 206, 116, '@5', 'Behind the picture')
    p.picture(297.5, 206, 178)
    p.logo(24, 24, 140, 'logo-light')
    p.words(60, 475, 360, 686, logo=0, voice=p.voice, title=66)
    p.row(50, 495)


@upright('Elegant Festive Classic', voices='classic ribbon formal')
def gateway(p):
    p.rect('Outside the gate', 0, 0, 595, 842, '@1')
    p.pattern(p.pick('pattern-diamonds', 'pattern-jaali', 'pattern-scales', 'pattern-jaali-round'), 0, 0, 595, 842, 34, ['@2'], o=0.18)
    arch = 'M{a} 812V300C{a} 150 180 {b} 297.5 {c}C415 {b} {d} 150 {d} 300V812Z'
    p.path('Gate, edge', arch.format(a=28, b=112, c=26, d=567), '@2')
    p.path('Gate', arch.format(a=35, b=120, c=36, d=560), '@5')
    p.path('Gate, inner line', arch.format(a=45, b=130, c=50, d=550), None, stroke='@2', sw=1)
    p.disc(297.5, 226, 104, '@2', 'Behind the picture', o=0.16)
    p.rings(297.5, 226, 104, c='@2', sw=1.6, o=1)
    p.picture(297.5, 226, 158)
    p.logo(297.5, 346, 160, al='c')
    p.words(80, 435, 398, 682, logo=0, voice=p.voice, title=48, name=50)
    p.row(62, 471, 696)


@upright('Modern Elegant Minimal Playful', turns=True)
def crescent(p):
    p.disc(520, 96, 262, '@6', 'Great circle, back', o=0.35)
    p.disc(530, 84, 244, '@2', 'Great circle, edge')
    p.disc(536, 78, 236, '@1', 'Great circle')
    p.disc(430, 172, 122, '@5', 'Behind the picture')
    p.rings(430, 172, 130, c='@2', sw=2, o=1)
    p.picture(430, 172, 188)
    p.logo(50, 48, 168)
    p.disc(60, 330, 12, '@2', 'Dot')
    p.disc(92, 312, 6, '@6', 'Dot')
    p.words(56, 480, 344, 686, logo=0, al='l', voice=p.voice)
    p.row(50, 495, al='l')


@upright('Playful Festive Modern')
def ripple(p):
    p.wave('Wave, back', 306, 26, '@6', 2, 0.5)
    p.wave('Wave, middle', 292, 26, '@2', 2, 0)
    p.wave('Wave', 274, 26, '@1', 2, 0.5)
    p.disc(297.5, 170, 122, '@5', 'Behind the picture')
    p.picture(297.5, 170, 188)
    for x, y, r in ((66, 66, 15), (110, 170, 7), (54, 214, 9), (520, 62, 9), (494, 158, 14), (548, 220, 6)):
        p.shape('Bubble', p.pick('ellipse', 'star5', 'flower6', 'star8'), x - r, y - r, 2 * r, 2 * r, '@2', o=0.8)
    p.wave('Foot wave', 818, 7, '@1', 3, 0, up=True)
    p.words(60, 475, 334, 684, voice=p.voice, title=54, logo=164)
    p.row(50, 495, 694)


@upright('Minimal Modern Elegant', voices='headline classic named', turns=True)
def notebook(p):
    p.rect('Top line', 0, 0, 595, 8, '@1')
    p.rect('Accent line', 0, 8, 200, 4, '@2')
    p.logo(56, 52, 180)
    p.disc(438, 214, 128, '@2', 'Behind the picture', o=0.2)
    p.picture(438, 214, 214)
    p.text('Issued on', 'Issued on\n**{{issued_on}}**', 56, 214, 180, 40, 13, fill='@4', al='r' if p.turned else 'l', lh=1.4)
    p.post(46, 366, 300, sw=2)
    p.words(66, 470, 356, 676, logo=0, al='l', voice=p.voice)
    p.row(50, 495, al='l')


@upright('Modern Bold Playful')
def mosaic(p):
    s = 119
    fills = ('@1', '@2', '@6', '@5')
    for i in range(5):
        for j in range(3):
            if 1 <= i <= 3:
                continue
            x, y, k = i * s, j * s, (i * 2 + j * 3 + p.n) % 4
            p.rect('Tile', x, y, s, s, fills[k])
            way = (i + j + p.n) % 4
            quarter = (f'M{x} {y}H{x + s}A{s} {s} 0 0 1 {x} {y + s}Z', f'M{x + s} {y}V{y + s}A{s} {s} 0 0 1 {x} {y}Z',
                       f'M{x + s} {y + s}H{x}A{s} {s} 0 0 1 {x + s} {y}Z', f'M{x} {y + s}V{y}A{s} {s} 0 0 1 {x + s} {y + s}Z')[way]
            p.path('Quarter circle', quarter, fills[(k + 1) % 4])
    p.rect('Picture tile', s, 0, 3 * s, 3 * s, '@2', o=0.22)
    p.picture(297.5, 1.5 * s, 262)
    p.rect('Line under the tiles', 0, 3 * s, 595, 5, '@1')
    p.words(60, 475, 380, 688, voice=p.voice, title=52, name=52, logo=158)
    p.row(50, 495)


@upright('Classic Festive Bold', voices='classic headline ribbon')
def gonfalon(p):
    p.frame((16, 2, '@2'), (22, 5, '@1'))
    p.rect('Pole', 92, 40, 411, 8, '@2', rad=4)
    p.disc(90, 44, 9, '@1', 'Knob')
    p.disc(505, 44, 9, '@1', 'Knob')
    p.path('Cloth', p.pick('M150 48H445V292L297.5 350L150 292Z', 'M150 48H445V340L371 296L297.5 340L224 296L150 340Z',
                           'M150 48H445V262C445 320 370 350 297.5 350C225 350 150 320 150 262Z'), '@1')
    p.path('Cloth, seam', p.pick('M162 48V284L297.5 337L433 284V48', 'M162 48V318L224 282L297.5 325L371 282L433 318V48',
                                 'M162 48V262C162 310 232 338 297.5 338C363 338 433 310 433 262V48'), None, stroke='@2', sw=1.6)
    p.disc(297.5, 176, 104, '@5', 'Behind the picture')
    p.rings(297.5, 176, 111, c='@2', sw=2, o=1)
    p.picture(297.5, 176, 158)
    p.words(66, 463, 362, 686, logo=150, voice=p.voice, title=46, name=48)
    p.row(56, 483, 698)


@upright('Bold Playful', voices='headline classic named')
def splash(p):
    p.pattern('pattern-dots', 0, 0, 595, 340, 26, ['@2'], o=0.35)
    p.stand('blob3' if p.n % 2 else 'blob1', 297.5, 204, 330, '@6', 'Splash, back', r=20, o=0.5)
    p.stand('blob1' if p.n % 2 else 'blob3', 297.5, 200, 292, '@1', 'Splash')
    p.disc(297.5, 198, 116, '@5', 'Behind the picture')
    p.picture(297.5, 198, 178)
    p.logo(28, 26, 144)
    for x, y, r in ((70, 128, 13), (92, 296, 9), (512, 84, 9), (532, 262, 15), (486, 330, 7)):
        p.disc(x, y, r, '@2', 'Drop')
    p.bars(-20, 842, 24, 16, 16, 12, 8, ['@1', '@2'], 'Foot stripe')
    p.words(60, 475, 366, 682, logo=0, voice=p.voice, title=62)
    p.row(50, 495, 694)


@upright('Playful Elegant Minimal', voices='classic headline named')
def stamp(p):
    for y in (14, 842):
        p.bars(-20, y, 24, 14, 14, 14, 10, ['@1', '@2'], 'Airmail stripe')
    p.frame((30, 1, '@2'))
    p.stand('stamp', 324, 214, 300, '@1', r=355)
    p.rect('Stamp paper', 240, 90, 168, 248, '@5', r=355)
    p.rect('Stamp ground', 248, 98, 152, 232, '@2', r=355, o=0.25)
    p.picture(324, 214, 146, turn=355)
    p.rings(464, 112, 34, 40, c='@4', sw=1.2, o=0.7)
    for n in range(3):
        p.path('Postmark', f'M482 {98 + n * 14}C494 {90 + n * 14} 506 {106 + n * 14} 520 {98 + n * 14}S540 {90 + n * 14} 550 {98 + n * 14}', None, stroke='@4', sw=1.2, o=0.7)
    p.logo(46, 50, 136)
    p.words(70, 455, 384, 684, logo=0, voice=p.voice, title=54)
    p.row(56, 483, 694)


@upright('Festive Elegant Classic', voices='classic ribbon headline')
def aura(p):
    p.frame((16, 5, '@1'), (26, 1, '@2'), motif={'corner': p.pick('corner-lotus', 'corner-paisley', 'corner-mandala', 'corner-temple', 'corner-kolam'),
                                                'size': 92, 'in': 26, 'c': ['@1', '@2']})
    p.art(p.pick('event-mandala-16', 'event-mandala-12', 'event-mandala-14'), 297.5 - 156, 66, 312, ['@1', '@2', '@5', '@6'], 'Mandala', h=312, o=0.6)
    p.disc(297.5, 222, 90, '@5', 'Behind the picture')
    p.rings(297.5, 222, 90, c='@1', sw=3, o=1)
    p.rings(297.5, 222, 98, c='@2', sw=1.4, o=1)
    p.picture(297.5, 222, 136)
    p.words(74, 447, 388, 684, logo=156, voice=p.voice, title=44, name=46)
    p.row(62, 471, 694)


@upright('Bold Classic Modern')
def coat(p):
    p.bars(196, 330, 1, 200, 0, 340, 0, ['@2'], 'Sash')
    p.bars(222, 330, 1, 148, 0, 340, 0, ['@6'], 'Sash')
    p.stand(p.pick('shield', 'shield-round', 'shield-point'), 297.5, 196, 316, '@1', 'Shield')
    p.stand(p.pick('shield', 'shield-round', 'shield-point'), 297.5, 194, 290, '@5', 'Shield, inside')
    p.picture(297.5, 184, 170)
    p.logo(24, 24, 118)
    p.text('Issued on', '{{issued_on}}', 430, 30, 141, 20, 12, fill='@4', al='r')
    p.rect('Foot line', 0, 832, 595, 10, '@1')
    p.words(60, 475, 372, 686, logo=0, voice=p.voice)
    p.row(50, 495, 696)


@upright('Festive Elegant Classic', voices='classic ribbon formal')
def rosewindow(p):
    p.rect('Upper field', 0, 0, 595, 306, '@1')
    p.strip(p.pick('edge-guilloche', 'edge-meander', 'edge-rope', 'edge-laurel'), 0, 306, 595, 16, ['@2', '@1'])
    p.disc(297.5, 204, 158, '@5', 'Window')
    p.disc(297.5, 204, 150, '@2', 'Window, ring')
    count = 16
    for n in range(count):
        a = 2 * math.pi * n / count
        p.disc(297.5 + 129 * math.cos(a), 204 + 129 * math.sin(a), 15, ('@5', '@6', '@1')[n % (2 if p.n % 2 else 3) if n < 15 else 1], 'Pane')
    p.disc(297.5, 204, 108, '@1', 'Window, inner ring')
    p.disc(297.5, 204, 103, '@5', 'Behind the picture')
    p.picture(297.5, 204, 156)
    p.words(66, 463, 384, 686, logo=156, voice=p.voice, title=44, name=46)
    p.row(56, 483)


@upright('Modern Bold', voices='headline classic named')
def footage(p):
    p.rect('Film', 0, 96, 595, 216, '@1')
    for y in (104, 292):
        p.path('Film holes', ''.join(f'M{x} {y}h14v12h-14Z' for x in range(8, 595, 27)), '@5')
    for x, w, o in ((-70, 170, 0.34), (110, 375, 1), (495, 170, 0.34)):
        p.rect('Frame of the film', x, 124, w, 160, '@5' if o == 1 else '@2', rad=6, o=None if o == 1 else 0.5)
    p.rect('Colour of the frame', 110, 124, 375, 160, '@2', rad=6, o=0.24)
    p.picture(297.5, 204, 152)
    p.picture(197, 204, 74)
    p.picture(398, 204, 74)
    p.logo(297.5, 34, 172, al='c')
    p.words(60, 475, 334, 686, logo=0, voice=p.voice, title=64)
    p.row(50, 495)


@upright('Digital Modern', voices='headline classic named', turns=True)
def comb(p):
    r = 86
    spots = [(150, 150, '@1'), (300, 150, '@2'), (450, 150, '@6'), (75, 280, '@6'), (525, 280, '@1'), (75, 20, '@2'), (525, 20, '@2'), (225, 20, '@1'), (375, 20, '@6')]
    for x, y, fill in spots:
        p.stand('hexagon', x, y, 2 * r - 6, fill, 'Cell', o=0.16)
    p.stand('hexagon', 297.5, 190, 322, '@1', 'Great cell')
    p.stand('hexagon', 297.5, 190, 296, '@5', 'Great cell, inside')
    p.stand('hexagon', 297.5, 190, 280, None, 'Great cell, line', stroke='@2', sw=1.6)
    p.picture(297.5, 190, 186)
    for x, y, s in ((102, 106, 40), (500, 256, 52), (494, 112, 26), (92, 262, 26)):
        p.stand('hexagon', x, y, s, p.pick('@2', '@6'), 'Small cell')
    p.logo(24, 24, 126)
    p.words(60, 475, 372, 686, logo=0, voice=p.voice)
    p.row(50, 495)


@upright('Playful Festive Modern', turns=True)
def layers(p):
    top = 'M0 0H595V{a}C520 {b} 470 {c} 380 {d}C290 {e} 250 {f} 150 {g}C90 {h} 40 {i} 0 {j}Z'
    for fill, down in (('@2', 40), ('@6', 20), ('@1', 0)):
        shape = top.format(a=300 + down, b=262 + down, c=340 + down, d=314 + down, e=290 + down, f=348 + down, g=310 + down, h=286 + down, i=330 + down, j=292 + down)
        p.path('Shadow', shape, '#000000', o=0.12)
        p.path('Paper layer', top.format(a=295 + down, b=257 + down, c=335 + down, d=309 + down, e=285 + down, f=343 + down, g=305 + down, h=281 + down, i=325 + down, j=287 + down), fill)
    p.disc(299, 172, 125, '#000000', 'Shadow', o=0.15)
    p.disc(297.5, 168, 122, '@5', 'Behind the picture')
    p.picture(297.5, 168, 186)
    for x, y, r in ((58, 58, 13), (112, 200, 8), (60, 262, 10), (526, 70, 10), (486, 206, 14), (548, 190, 7)):
        p.shape('Cut-out', p.pick('star5', 'flower6', 'star8', 'ellipse'), x - r, y - r, 2 * r, 2 * r, '@5')
    p.words(60, 475, 384, 688, voice=p.voice, title=50, name=50, logo=150)
    p.row(50, 495)


@upright('Modern Minimal Elegant', voices='classic headline named', turns=True)
def margin(p):
    p.rect('Margin', 0, 0, 176, 842, '@1')
    p.rect('Margin, edge', 176, 0, 6, 842, '@2')
    p.pattern(p.pick('pattern-stripes', 'pattern-plus', 'pattern-circles', 'pattern-chevrons'), 0, 0, 176, 842, p.pick(24, 30, 36, 30), ['@5'], o=0.1)
    p.disc(176, 214, 134, '@2', 'Ring behind the picture')
    p.disc(176, 214, 126, '@5', 'Behind the picture')
    p.picture(176, 214, 194)
    p.logo(555, 48, 186, al='r')
    p.words(206, 350, 366, 690, logo=0, al='l', voice=p.voice, title=46, name=44)
    p.plate(88, 716, 120)
    p.signed(200, 372, 706, al='l')


@upright('Modern Playful Bold', voices='named headline classic')
def badge(p):
    p.rect('Table', 0, 0, 595, 842, '@1')
    p.pattern(p.pick('pattern-stripes', 'pattern-dots', 'pattern-circles', 'pattern-plus'), 0, 0, 595, 842, 26, ['@2'], o=0.16)
    p.path('Lanyard', 'M236 0L286 64H309L359 0H331L297.5 44L264 0Z', '@2')
    p.card(40, 58, 515, 746, 22)
    p.rect('Slot', 262, 74, 71, 13, '@1', rad=6.5)
    p.rect('Head of the card', 40, 100, 515, 212, '@2', o=0.24)
    p.disc(297.5, 220, 112, '@5', 'Behind the picture')
    p.rings(297.5, 220, 112, c='@1', sw=4, o=1)
    p.picture(297.5, 220, 172)
    p.words(76, 443, 350, 676, logo=160, voice=p.voice, title=48, name=48)
    p.row(62, 471, 688)


@upright('Elegant Classic Minimal', voices='classic headline formal')
def cameo(p):
    p.frame((22, 1, '@2'), (28, 1, '@2'))
    p.art(p.pick('divider-scroll', 'divider-vine', 'divider-deco'), 297.5 - 100, 44, 200, ['@2', '@1'], 'Ornament')
    p.shape('Oval, edge', 'ellipse', 297.5 - 108, 84, 216, 264, '@1')
    p.shape('Oval', 'ellipse', 297.5 - 100, 92, 200, 248, '@5')
    p.shape('Oval, line', 'ellipse', 297.5 - 93, 99, 186, 234, None, stroke='@2', sw=1.2)
    p.picture(297.5, 216, 146)
    p.words(70, 455, 366, 688, logo=156, voice=p.voice, title=50, name=50)
    p.row(56, 483, 698)


@upright('Classic Elegant', voices='formal')
def diploma(p):
    p.picture(297.5, 450, 430, o=0.09)
    edge = p.pick('edge-guilloche', 'edge-rope', 'edge-laurel', 'edge-meander')
    p.frame((18, 9, '@1'), (32, 1.4, '@2'), motif={'edge': edge, 'size': 13, 'in': 37, 'es': 15 if edge == 'edge-guilloche' else 11,    # its lines are the finest
                                                   'c': ['@2', '@1']})
    p.logo(297.5, 78, 200, al='c')
    p.disc(297.5, 220, 74, '@5', 'Behind the picture')
    p.rings(297.5, 220, 74, 81, c='@2', sw=1.8, o=1)
    p.picture(297.5, 220, 114)
    p.words(74, 447, 330, 680, logo=0, voice='formal', title=40, name=58)
    p.row(66, 463, 692)


# ── The picture in the lower half ───────────────────────────────────────────

@upright('Modern Playful Festive', voices='headline classic')
def stagefront(p):
    p.words(60, 475, 36, 420, voice=p.voice, title=60)
    p.path('Floor', 'M0 566C150 512 445 512 595 566V842H0Z', '@1')
    p.path('Floor, edge', 'M0 558C150 504 445 504 595 558V568C445 514 150 514 0 568Z', '@2')
    p.disc(297.5, 552, 118, '@2', 'Ring behind the picture')
    p.disc(297.5, 552, 111, '@5', 'Behind the picture')
    p.picture(297.5, 552, 170)
    p.light_row(36, 523, 706, 10)


@upright('Minimal Modern Elegant', voices='headline classic named', turns=True)
def cornerstone(p):
    p.words(56, 483, 40, 396, al='l', voice=p.voice, title=60)
    p.path('Quarter, edge', 'M595 420V690H325C325 541 446 420 595 420Z', '@2')
    p.path('Quarter', 'M595 430V690H335C335 546 451 430 595 430Z', '@1')
    p.disc(462, 566, 106, '@5', 'Behind the picture')
    p.picture(462, 566, 160)
    p.dots(58, 470, 8, 5, 20, 2, '@2', o=0.7)
    p.rect('Line', 0, 690, 595, 4, '@2')
    p.row(50, 495, 712, al='l')


# ── Winners ─────────────────────────────────────────────────────────────────

WINNERS = 'winner runner_up position merit special_mention'


@upright('Bold Festive Classic', voices='classic headline ribbon', kinds=WINNERS)
def medal(p):
    p.path('Ribbon, left', 'M150 0H262L330 190H236Z', '@1')
    p.path('Ribbon, right', 'M445 0H333L265 190H359Z', '@6')
    p.path('Ribbon, stripe', 'M194 0H222L296 190H270Z', '@2')
    p.path('Ribbon, stripe', 'M401 0H373L299 190H325Z', '@2')
    p.stand(p.pick('seal28', 'burst40', 'seal-petal', 'seal18'), 297.5, 248, 254, '@2', 'Medal')
    p.disc(297.5, 248, 106, '@1', 'Medal, ring')
    p.disc(297.5, 248, 99, '@5', 'Behind the picture')
    p.picture(297.5, 248, 150)
    p.logo(24, 28, 124)
    p.text('Issued on', '{{issued_on}}', 446, 34, 125, 20, 11.5, fill='@4', al='r')
    p.words(60, 475, 388, 686, logo=0, voice=p.voice, title=54, name=54)
    p.row(50, 495)


@upright('Bold Playful Modern', voices='classic headline', kinds=WINNERS)
def victory(p):
    p.confetti(['@2', '@6', '@1'], [(50, 352, 495, 490), (150, 40, 295, 300)], 34, 31 + p.n)
    p.rays(297.5, 168, 176, '@2', 22, o=0.28)
    p.disc(297.5, 160, 108, '@5', 'Behind the picture')
    p.rings(297.5, 160, 108, c='@2', sw=5, o=1)
    p.picture(297.5, 160, 162)
    for x, high, fill, place in ((132.5, 46, '@6', '2'), (352.5, 30, '@6', '3'), (242.5, 70, '@1', '1')):
        p.rect('Step', x, 344 - high, 110, high, fill)
        p.rect('Step top', x, 344 - high, 110, 5, '@2')
        p.number('Step number', place, x, 347 - high, 110, 28, 20, fill)
    p.rect('Floor', 60, 344, 475, 4, '@2')
    p.words(60, 475, 364, 686, voice=p.voice, title=52, name=52, logo=150)
    p.row(50, 495)


# ── Night pages ─────────────────────────────────────────────────────────────

@upright('Night Bold Festive', dark=True)
def limelight(p):
    p.at_night()
    p.stars('@2', [(50, 300, 495, 400), (150, 60, 295, 290)], 34, 5 + p.n)
    p.path('Light, wide', 'M250 0H345L520 372H75Z', '@5', o=0.1)
    p.path('Light, narrow', 'M272 0H323L450 372H145Z', '@5', o=0.12)
    p.shape('Spot on the floor', 'ellipse', 110, 326, 375, 50, '@2', o=0.35)
    p.disc(297.5, 206, 134, '@2', 'Ring behind the picture')
    p.disc(297.5, 206, 127, '@5', 'Behind the picture')
    p.picture(297.5, 206, 194)
    p.words(60, 475, 380, 672, logo=156, voice=p.voice, title=50, name=52)
    p.light_row(36, 523, 706, 10)


@upright('Night Classic Elegant', voices='classic formal ribbon', dark=True)
def crown(p):
    p.at_night()
    p.frame((16, 3, '@2'), (24, 0.8, '@2'), motif={'corner': p.pick('corner-filigree', 'corner-deco-fan', 'corner-scroll', 'corner-line-knot', 'corner-deco-steps'),
                                                  'size': 96, 'in': 30, 'c': ['@2', '@5']})
    p.logo(297.5, 58, 176, 'logo-light', 'c')
    p.disc(297.5, 214, 92, '@5', 'Behind the picture')
    p.rings(297.5, 214, 99, c='@2', sw=4, o=1)
    p.rings(297.5, 214, 108, c='@2', sw=1, o=1)
    p.picture(297.5, 214, 138)
    for side in (-1, 1):
        p.rule(297.5 + side * 172 - 48, 214, 96, sw=1.2)
        p.shape('Mark', 'diamond', 297.5 + side * 226 - 5, 209, 10, 10, '@2')
    p.words(70, 455, 346, 674, logo=0, voice=p.voice, title=54, name=56)
    p.light_row(50, 495, 700)


@upright('Digital Night', dark=True)
def circuit(p):
    p.at_night()
    p.pattern('pattern-graph', 0, 0, 595, 842, 38, ['@2'], o=0.14)
    p.art('event-circuit-corner', 0, 0, 190, ['@2', '@6', '@5'], 'Circuit', h=190, o=0.8)
    p.art('event-circuit-corner', 405, 0, 190, ['@2', '@6', '@5'], 'Circuit', h=190, o=0.8, fx=1)
    kind = p.pick('hexagon', 'octagon', 'rect')
    for grow, o in ((38, 0.1), (24, 0.18), (12, 0.35)):
        p.stand(kind, 297.5, 212, 246 + grow, '@2', 'Glow', o=o)
    p.stand(kind, 297.5, 212, 246, '@5', 'Behind the picture')
    p.picture(297.5, 212, 178)
    p.words(60, 475, 366, 672, logo=156, voice=p.voice, title=50, name=50)
    p.light_band(708)


@upright('Night Modern Elegant', dark=True)
def nocturne(p):
    p.at_night()
    p.stars('@2', [(50, 330, 495, 360), (150, 40, 295, 290)], 40, 11 + p.n)
    p.disc(297.5, 186, 172, '@2', 'Moonlight', o=0.12)
    p.disc(297.5, 186, 152, '@2', 'Moonlight', o=0.18)
    p.disc(297.5, 186, 130, '@5', 'Moon')
    p.picture(297.5, 186, 194)
    p.words(60, 475, 366, 652, logo=156, voice=p.voice, title=48, name=50)
    p.wave('Hill, back', 682, 18, '@2', 2, 0, up=True, o=0.55)
    p.wave('Hill, middle', 694, 16, '@6', 2, 0.5, up=True)
    p.wave('Hill', 708, 13, '@5', 2, 0, up=True)
    p.row(50, 495, 732)


@upright('Night Bold Modern', dark=True, turns=True)
def ribbonfall(p):
    p.at_night()
    p.bars(350, 842, 1, 60, 0, 842, 140, ['@2'])
    p.bars(420, 842, 1, 26, 0, 842, 140, ['@6'])
    p.bars(456, 842, 1, 10, 0, 842, 140, ['@2'])
    p.stand(p.pick('octagon', 'ellipse', 'hexagon'), 436, 200, 262, '@2', 'Ring behind the picture')
    p.stand(p.pick('octagon', 'ellipse', 'hexagon'), 436, 200, 248, '@5', 'Behind the picture')
    p.picture(436, 200, 180)
    p.rect('Behind the words', 0, 352, 595, 490, '@1')
    p.logo(50, 48, 170, 'logo-light')
    p.words(56, 483, 356, 672, logo=0, al='l', voice=p.voice, title=60)
    p.light_band(708)


@upright('Night Playful Festive', voices='classic headline ribbon', dark=True)
def chalkboard(p):
    p.at_night()
    p.pattern(p.pick('pattern-sparks', 'pattern-stars', 'pattern-plus', 'pattern-circles'), 0, 0, 595, 842, 40, ['@2'], o=0.12)
    p.frame((0, 14, '@2'), (22, 1, '@5'))
    p.rect('Paper', 170, 52, 255, 262, '@5', r=p.pick(3, 357))
    p.disc(297.5, 62, 7, '@6', 'Pin')
    p.picture(297.5, 186, 206, turn=p.pick(3, 357))
    p.words(66, 463, 336, 672, logo=156, voice=p.voice, title=50, name=52)
    p.light_row(44, 507, 702)

