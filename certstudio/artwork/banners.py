"""
certstudio/artwork/banners.py — ribbons and banners for a heading or a name (UPG-803).

Slot 0 is the ribbon, slot 1 its lines. The folds are the ribbon's own colour
with see-through black over them.
"""
import math

from ._geo import (GOLD, NAVY, art, at, band, both, cropped, ellipse, fill, line, poly, rect, rounded,
                   trace)

ART = []
BLACK, WHITE, PAPER, RED = '#000000', '#ffffff', '#f3e3bd', '#a8252f'


def add(key, name, words, parts, colours=(NAVY, GOLD)):
    size, parts = cropped(parts)
    ART.append(art(key, name, words + ' ribbon banner title heading', 'Banners', size, parts, colours))


def tails(x, y, w, h, notch, drop):
    """The two ends of a ribbon, lower than its middle part, and the folds between."""
    ends = both(poly([(x, y + drop), (x + w, y + drop), (x + w, y + h + drop), (x, y + h + drop),
                      (x + notch, y + h / 2 + drop)]), 150)
    return ends


# ── Straight ribbons, 300 wide ──────────────────────────────────────────────

def folded(h, drop, end, inset, notch, lines=True):
    """A ribbon with folded ends: its middle runs from `inset`, its ends hang `drop` lower."""
    fold = both(poly([(inset, h), (end, h), (end, h + drop)]), 150)
    parts = [fill(tails(0, 0, end, h, notch, drop), 0), fill(tails(0, 0, end, h, notch, drop), BLACK, 0.2),
             fill(fold, 0),
             fill(fold, BLACK, 0.5), fill(rect(inset, 0, 300 - 2 * inset, h), 0)]
    if lines:
        parts.append(fill(rect(inset, h * 0.09, 300 - 2 * inset, 1) + rect(inset, h * 0.91 - 1, 300 - 2 * inset, 1), 1))
    return parts


add('banner-folded', 'Folded ribbon', 'classic straight award', folded(44, 12, 56, 32, 16))
add('banner-slim', 'Slim ribbon', 'classic straight thin', folded(28, 8, 44, 28, 11, False))
add('banner-tails', 'Swallow-tail ribbon', 'flat simple straight', [
    fill(poly([(0, 0), (300, 0), (284, 20), (300, 40), (0, 40), (16, 20)]), 0),
    fill(both(rect(22, 4, 128, 1) + rect(22, 35, 128, 1), 150), 1)])
add('banner-points', 'Pointed plate', 'flat simple hexagon label', [
    fill(poly([(18, 0), (282, 0), (300, 20), (282, 40), (18, 40), (0, 20)]), 0),
    line(poly([(20, 4), (280, 4), (294.6, 20), (280, 36), (20, 36), (5.4, 20)]), 1, 1)])
add('banner-double', 'Double-fold ribbon', 'classic layered award', [
    fill(tails(0, 0, 40, 34, 13, 20), 0), fill(tails(0, 0, 40, 34, 13, 20), BLACK, 0.36),
    fill(both(rect(26, 10, 44, 34), 150), 0),
    fill(both(rect(26, 10, 44, 34), 150), BLACK, 0.18),
    fill(both(poly([(26, 44), (40, 44), (40, 54)]) + poly([(52, 34), (70, 34), (70, 44)]), 150),
                                                              0),
    fill(both(poly([(26, 44), (40, 44), (40, 54)]) + poly([(52, 34), (70, 34), (70, 44)]), 150), BLACK, 0.6),
    fill(rect(52, 0, 196, 34), 0),
    fill(rect(52, 3.4, 196, 0.9) + rect(52, 29.7, 196, 0.9), 1)], (RED, '#f1dfa4'))


# ── Curved ribbons ──────────────────────────────────────────────────────────

def bow(cx, cy, r, half, thick):
    """A ribbon on an arc: (middle part, left end, left fold)."""
    a0, a1 = -90 - half, -90 + half
    middle = band(cx, cy, r + thick / 2, r - thick / 2, a0, a1)
    shift = thick * 0.32
    outer, inner = r + thick / 2 - shift, r - thick / 2 - shift
    e0, e1 = a0 - half * 0.34, a0 + half * 0.16
    tip = at(cx, cy, r - shift, e0 + half * 0.1)
    left = band(cx, cy, outer, inner, e0, e1)
    cut = left[:-1] + f'L{tip[0]:.3f} {tip[1]:.3f}Z'
    fold = poly([at(cx, cy, r - thick / 2, a0), at(cx, cy, r - thick / 2, e1), at(cx, cy, inner, e1)])
    return middle, cut, fold


for key, name, words, r, half, thick in (('banner-arched', 'Arched ribbon', 'curved bow award', 230, 32, 40),
                                         ('banner-round', 'Deep arched ribbon', 'curved bow badge round', 130, 52, 34)):
    middle, end, fold = bow(150, r + 30, r, half, thick)
    add(key, name, words, [
        fill(both(end, 150), 0), fill(both(end, 150), BLACK, 0.2), fill(both(fold, 150), 0),
        fill(both(fold, 150), BLACK, 0.5), fill(middle, 0),
        fill(band(150, r + 30, r + thick / 2 - 3, r + thick / 2 - 4, -90 - half, -90 + half)
             + band(150, r + 30, r - thick / 2 + 4, r - thick / 2 + 3, -90 - half, -90 + half), 1)])


def flowing(y, thick, x0=0.0, x1=300.0, tall=8.0, n=1.0):
    """A strip whose upper and lower edges follow the same wave."""
    def edge(shift):
        return lambda t: (x0 + (x1 - x0) * t, y + shift + tall * math.sin(2 * math.pi * n * t))
    top, bottom = trace(edge(0)), trace(lambda t: edge(thick)(1 - t), join='L')
    return top + bottom + 'Z'


add('banner-wave', 'Waving ribbon', 'curved flowing flag soft', [
    fill(poly([(0, 26), (46, 26), (46, 64), (0, 64), (14, 45)])
         + poly([(300, 18), (254, 18), (254, 56), (300, 56), (286, 37)]), 0),
    fill(poly([(0, 26), (46, 26), (46, 64), (0, 64), (14, 45)])
         + poly([(300, 18), (254, 18), (254, 56), (300, 56), (286, 37)]), BLACK, 0.2),
    fill(poly([(30, 52), (46, 57.5), (46, 64)]) + poly([(270, 18), (254, 18), (254, 26)]), 0),
    fill(poly([(30, 52), (46, 57.5), (46, 64)]) + poly([(270, 18), (254, 18), (254, 26)]), BLACK, 0.5),
    fill(flowing(16, 38, 30, 270, 9), 0),
    line(trace(lambda t: (30 + 240 * t, 20 + 9 * math.sin(2 * math.pi * t)))
         + trace(lambda t: (30 + 240 * t, 50 + 9 * math.sin(2 * math.pi * t))),
         1, 1, cap='b')])
add('banner-brush', 'Brush stroke', 'paint modern hand ink highlight', [
    fill(trace(lambda t: (6 + 282 * t, 6 + 2.4 * math.sin(9 * t) + 1.3 * math.sin(31 * t)), 0, 1)
         + 'L300 13L288 17L297 24L286 28L293 36'
         + trace(lambda t: (288 - 280 * t, 41 + 2 * math.sin(8 * t + 1) + 1.2 * math.sin(27 * t)), 0, 1,
                                                       join='L') + 'L0 35L11 31L2 24L12 19L1 12Z', 0)], (NAVY,))

# ── Scrolls and plates ──────────────────────────────────────────────────────

add('banner-parchment', 'Parchment', 'old paper scroll royal proclamation', [
    fill(rect(14, 8, 272, 64), 0), fill(both(rect(14, 8, 9, 64), 150), BLACK, 0.12), fill(both(rounded(
        [(0, 0), (20, 0), (20, 80), (0, 80)], 9), 150), 0),
        fill(both(rounded([(0, 0), (20, 0), (20, 80), (0, 80)], 9), 150), BLACK, 0.1),
    line(both(rounded([(0.6, 0.6), (19.4, 0.6), (19.4, 79.4), (0.6, 79.4)], 9), 150)
         + both('M20 8L150 8M20 72L150 72', 150), 1, 1.2, cap='b'),
    line(both('M7 14L7 66M12.5 10L12.5 70', 150), 1, 0.7, 0.7)], (PAPER, '#8a6a2a'))
add('banner-scroll', 'Scroll banner', 'old paper curled medieval', [
    fill(both('M0 34C0 24 12 22 24 26L52 32L52 72L18 64C6 60 0 50 0 34Z', 150), 0),
    fill(both('M0 34C0 24 12 22 24 26L52 32L52 72L18 64C6 60 0 50 0 34Z', 150), BLACK, 0.18),
    fill(both('M52 58L52 72L36 58Z', 150), BLACK, 0.45),
    fill('M36 14C100 -4 200 -4 264 14L264 58C200 40 100 40 36 58Z', 0),
    line('M36 18C100 0 200 0 264 18M36 54C100 36 200 36 264 54', 1, 1, cap='b')])
add('plate-notched', 'Notched plate', 'plaque label deco frame', [
    fill(poly([(10, 0), (290, 0), (290, 10), (300, 10), (300, 40), (290, 40), (290, 50), (10, 50), (10, 40), (0, 40),
               (0, 10), (10, 10)]), 0),
    line(poly([(14, 4), (286, 4), (286, 14), (296, 14), (296, 36), (286, 36), (286, 46), (14, 46), (14, 36), (4, 36),
               (4, 14), (14, 14)]), 1, 1)])
add('plate-scooped', 'Scooped plate', 'plaque label frame elegant', [
    fill('M12 0L288 0C288 7 293 12 300 12L300 38C293 38 288 43 288 50L12 50C12 43 7 38 0 38L0 12C7 12 12 7 12 0Z', 0),
    line('M15.5 4L284.5 4C286 10.6 289.6 14 296 15.4L296 34.6C289.6 36 286 39.4 284.5 46L15.5 46C14 39.4 10.4 36 4 '
         '34.6L4 15.4'
         'C10.4 14 14 10.6 15.5 4Z', 1, 1)])
add('plate-lamp', 'Temple plate', 'plaque indian arch jharokha label', [
    fill('M22 0L278 0C278 8 284 10 290 12C286 18 290 22 300 25C290 28 286 32 290 38C284 40 278 42 278 50L22 50C22 42 '
         '16 40 10 38'
         'C14 32 10 28 0 25C10 22 14 18 10 12C16 10 22 8 22 0Z', 0),
    fill(both(ellipse(20, 25, 2.6) + ellipse(28, 25, 1.6), 150), 1),
    line('M34 4.4L266 4.4M34 45.6L266 45.6', 1, 1, cap='b')])

# ── Hanging and slanted ─────────────────────────────────────────────────────

add('banner-hanging', 'Hanging banner', 'vertical pennant tall sport school', [
    fill(rect(0, 0, 100, 8, 3), 1), fill(poly([(8, 6), (92, 6), (92, 150), (50, 128), (8, 150)]), 0),
    line(poly([(13, 6), (13, 141), (50, 121.6), (87, 141), (87, 6)], False), 1, 1.4, cap='b')])
add('banner-bookmark', 'Bookmark ribbon', 'vertical side tab tall', [
    fill(poly([(0, 0), (60, 0), (60, 130), (30, 110), (0, 130)]), 0),
    fill(rect(5, 0, 1.6, 119) + rect(53.4, 0, 1.6, 119), 1)])
add('banner-bunting', 'Bunting', 'flags party fest celebration string', [
    fill(''.join(poly([(x + 3, y(x + 3)), (x + 27, y(x + 27)), (x + 15, y(x + 15) + 27)]) for x in range(0, 300, 60)
                 for y in [lambda v: 2 + 18 * math.sin(math.pi * v / 300)]), 0),
    fill(''.join(poly([(x + 3, y(x + 3)), (x + 27, y(x + 27)), (x + 15, y(x + 15) + 27)]) for x in range(30, 300, 60)
                 for y in [lambda v: 2 + 18 * math.sin(math.pi * v / 300)]), 1),
    line(trace(lambda t: (300 * t, 2 + 18 * math.sin(math.pi * t))), 2, 1.4)], (NAVY, GOLD, '#6b7280'))
add('banner-tag', 'Label tag', 'price gift hole string', [
    fill(rounded([(0, 30), (30, 0), (200, 0), (200, 60), (30, 60)], [3, 6, 6, 6, 6]) + ellipse(32, 30, 7, back=True),
         0),
    line(rounded([(8, 30), (33, 5), (195, 5), (195, 55), (33, 55)], [2, 4, 4, 4, 4]), 1, 1)])
add('banner-flag', 'Waving flag', 'pole sport finish winner', [
    fill(rect(0, 0, 5, 140, 2) + ellipse(2.5, 0, 4.6), 1),
    fill('M5 8C30 -4 54 22 84 8C94 4 102 4 110 6L110 66C100 64 92 64 84 68C54 82 30 56 5 68Z', 0),
    fill('M5 8C16 2 26 4 36 8L36 66C26 62 16 62 5 68Z', BLACK, 0.12),
    fill('M66 13.6C72 13 78 11 84 8L84 68C78 71 72 73 66 73Z', WHITE, 0.14)])
