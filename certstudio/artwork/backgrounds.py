"""
certstudio/artwork/backgrounds.py — large shapes for the whole page or one of its sides (UPG-803).

Drawn on the 842 × 595 page. A design may stretch, turn or mirror them; the
names say where they sit.
"""
import math
import random

from ._geo import (GOLD, NAVY, art, at, clipped, dots, ellipse, fill, line, poly, rect, regular, reverse, swing, trace,
                   turn)

ART = []
W, H = 842, 595
WHITE, BLACK = '#ffffff', '#000000'


def add(key, name, words, parts, colours=(NAVY, GOLD), size=(W, H)):
    ART.append(art(key, name, words + ' background page', 'Backgrounds', size, parts, colours, places=1))


def hill(points, x0, x1, bottom):
    """The area under a smooth line through these points (x, y), down to `bottom`."""
    return smooth(points) + f'L{x1} {bottom}L{x0} {bottom}Z'


def smooth(points, join='M'):
    """One smooth curve through the points."""
    out = f'{join}{points[0][0]} {points[0][1]}'
    for i in range(len(points) - 1):
        p0, p1, p2, p3 = points[max(0, i - 1)], points[i], points[i + 1], points[min(len(points) - 1, i + 2)]
        out += (f'C{p1[0] + (p2[0] - p0[0]) / 6:.2f} {p1[1] + (p2[1] - p0[1]) / 6:.2f} '
                f'{p2[0] - (p3[0] - p1[0]) / 6:.2f} '
                f'{p2[1] - (p3[1] - p1[1]) / 6:.2f} {p2[0]} {p2[1]}')
    return out


# ── Curves ──────────────────────────────────────────────────────────────────

add('bg-waves', 'Waves along the foot', 'curve water sea modern bottom', [
    fill(hill([(0, 470), (180, 430), (420, 500), (640, 520), (842, 440)], 0, W, H), 0, 0.18),
    fill(hill([(0, 520), (200, 470), (450, 540), (660, 540), (842, 470)], 0, W, H), 1),
    fill(hill([(0, 540), (210, 494), (450, 560), (670, 554), (842, 490)], 0, W, H), 0)], size=(W, H))


def opposite(d):
    """The same drawing in the opposite corner."""
    return turn(d, 180, W / 2, H / 2)


SWOOSHES = (('M0 0L390 0C290 70 180 100 110 190C50 270 40 380 0 450Z', 0, 0.15),
            ('M0 0L350 0C264 62 160 94 97 178C43 250 33 356 0 420Z', 1, 1),
            ('M0 0L330 0C250 60 150 90 90 170C40 240 30 340 0 400Z', 0, 1))
add('bg-swoosh', 'Corner swooshes', 'curve modern flowing two corners',
    [fill(d + opposite(d), slot, o) for d, slot, o in SWOOSHES])
add('bg-swoosh-side', 'Curved side', 'curve modern flowing left panel', [
    fill('M0 0L300 0C190 150 190 420 300 595L0 595Z', 0, 0.15), fill('M0 0L262 0C160 150 160 430 262 595L0 595Z', 1),
    fill('M0 0L246 0C146 150 146 430 246 595L0 595Z', 0)])
add('bg-arc-side', 'Round side', 'circle curve modern left panel', [
    fill('M0 0' + trace(lambda t: at(-330, H / 2, 560, -32.1 + 64.2 * t), 0, 1, 60, join='L') + 'L0 595Z', 1),
    fill('M0 0' + trace(lambda t: at(-346, H / 2, 560, -32.1 + 64.2 * t), 0, 1, 60, join='L') + 'L0 595Z', 0),
    line(''.join(trace(lambda t, r=r: at(-330, H / 2, r, -30 + 60 * t), 0, 1, 60) for r in (574, 584)), 1, 1.2,
         cap='b')])
add('bg-ribbon-curve', 'Flowing ribbon', 'curve silk band modern', [
    fill('M0 120C200 20 380 60 520 0L640 0C460 110 220 60 0 210Z', 0),
    fill('M0 210C220 60 460 110 640 0L664 0C480 124 230 78 0 228Z', 1),
    fill(opposite('M0 120C200 20 380 60 520 0L640 0C460 110 220 60 0 210Z'), 0),
    fill(opposite('M0 210C220 60 460 110 640 0L664 0C480 124 230 78 0 228Z'), 1)])


def sheaf(n, base, spread, phase, tall):
    """Many thin lines that part and meet, like a silk scarf."""
    return ''.join(swing(lambda t, k=k: (W * t, base
                                         + (k / n - 0.5) * spread * (0.25 + math.sin(math.pi * t + phase * 0.3) ** 2)
                                         + tall * math.sin(2 * math.pi * t * 1.1 + phase + k / n * 1.5)), 9)
                                         for k in range(n))


add('bg-lines-flow', 'Flowing lines', 'thin waves curve silk modern elegant',
    [line(sheaf(18, 470, 190, 0.6, 46), 0, 0.7, 0.55, cap='b')])


def contour(cx, cy, r, turned):
    """One closed height line of a hill, as points."""
    return [at(cx, cy, r * (1 + 0.14 * math.sin(math.radians(2 * a + turned))
                            + 0.08 * math.sin(math.radians(3 * a + 2 * turned))), a)
            for a in range(0, 370, 10)]


def inside(points):
    """The stretches of a line that lie on the page, each as a smooth curve."""
    runs, run = [], []
    for x, y in points:
        if 0 <= x <= W and 0 <= y <= H:
            run.append((round(x, 1), round(y, 1)))
        elif run:
            runs.append(run)
            run = []
    return ''.join(smooth(r) for r in runs + [run] if len(r) > 2)


add('bg-contours', 'Map lines', 'topographic contour hills nature', [
    line(''.join(inside(contour(cx, cy, 24 * (i + 1), turned))
                 for cx, cy, turned, n in ((90, 90, 20, 8), (770, 500, 100, 9))
                 for i in range(n)), 0, 1, 0.5)])
add('bg-blobs', 'Soft blobs', 'organic round modern colourful friendly', [
    fill('M0 0L250 0C262 60 214 92 158 100C104 108 96 168 60 196C40 212 16 214 0 206Z', 0),
    fill('M842 595L560 595C560 540 610 524 664 520C720 516 720 452 760 424C790 404 822 410 842 420Z', 0),
    fill('M842 0L842 130C800 146 762 128 750 92C738 56 700 40 700 0Z', 1),
    fill('M0 595L0 480C40 470 70 490 82 522C92 550 130 560 134 595Z', 1),
    fill(ellipse(292, 40, 13) + ellipse(520, 560, 11), 1),
    fill(ellipse(322, 24, 6) + ellipse(496, 574, 5) + ellipse(676, 30, 7) + ellipse(160, 566, 7),
                                                              0)])

# ── Straight and sharp ──────────────────────────────────────────────────────

add('bg-diagonal', 'Slanted corners', 'diagonal modern bold sport stripes', [
    fill(poly([(0, 0), (300, 0), (0, 210)]), 0), fill(poly([(318, 0), (346, 0), (0, 242), (0, 223)]), 1),
    fill(poly([(W, H), (W - 300, H), (W, H - 210)]), 0),
    fill(poly([(W - 318, H), (W - 346, H), (W, H - 242), (W, H - 223)]), 1)])
add('bg-slash', 'Slanted panel', 'diagonal modern bold side sport', [
    fill(poly([(0, 0), (300, 0), (170, H), (0, H)]), 0), fill(poly([(312, 0), (330, 0), (200, H), (182, H)]), 1),
    fill(poly([(340, 0), (346, 0), (216, H), (210, H)]), 1, 0.6)])
add('bg-chevron-side', 'Arrow side', 'chevron modern bold panel', [
    fill(poly([(0, 0), (190, 0), (300, H / 2), (190, H), (0, H)]), 0),
    fill(poly([(206, 0), (228, 0), (338, H / 2), (228, H), (206, H), (316, H / 2)]), 1)])
add('bg-stripes', 'Slanted stripes', 'diagonal sport fast modern', [
    fill(''.join(poly([(x, 0), (x + w, 0), (x + w - 150, 260), (x - 150, 260)])
                 for x, w in ((640, 26), (690, 46), (764, 14))), 0),
    fill(poly([(806, 0), (830, 0), (680, 260), (656, 260)]) + poly([(620, 0), (627, 0), (477, 260), (470, 260)]), 1),
    fill(''.join(poly([(x + 150, 335), (x + w + 150, 335), (x + w, H), (x, H)])
                 for x, w in ((60, 26), (110, 46), (14, 14))), 0),
    fill(poly([(330, 335), (354, 335), (204, H), (180, H)]), 1)])
rng = random.Random(7)


def scattered(n, gap, ok=lambda x, y: True):
    """Up to n points spread over the page, none nearer to another than `gap`."""
    points = []
    for _ in range(n * 40):
        x, y = rng.uniform(14, W - 14), rng.uniform(12, H - 12)
        if len(points) < n and ok(x, y) and all(math.dist((x, y), p) >= gap for p in points):
            points.append((x, y))
    return points


def low_poly(place, across, down):
    """Triangles in five shades between the points `place(u, v)`, u and v from 0 to 1; those inside are pushed about."""
    spots = {(i, j): place(i / across, j / down) for i in range(across + 1) for j in range(down + 1)}
    for (i, j), (x, y) in spots.items():
        if 0 < i < across and 0 < j < down:
            spots[i, j] = (x + rng.uniform(-14, 14), y + rng.uniform(-14, 14))
    shades = {}
    for i in range(across):
        for j in range(down):
            a, b, c, d = spots[i, j], spots[i + 1, j], spots[i + 1, j + 1], spots[i, j + 1]
            for corners in ((a, b, c), (a, c, d)) if (i + j) % 2 else ((a, b, d), (b, c, d)):
                shades.setdefault(rng.randrange(5), []).append(poly(corners))
    paint = {0: (WHITE, 0.24), 1: (WHITE, 0.12), 3: (BLACK, 0.14), 4: (BLACK, 0.26)}
    whole = ''.join(d for group in shades.values() for d in group)
    return [[whole, 0, 0, 0.8]] + [fill(''.join(group), *paint[k]) for k, group in sorted(shades.items()) if k in paint]


def side_field(u, v):
    return u * (208 + 34 * math.sin(v * 7.2)), v * H


def corner_field(u, v):
    return u * 360 * (1 - v), u * 262 * v


add('bg-facets-side', 'Facet side', 'low poly triangles geometric modern left panel', low_poly(side_field, 3, 8))
FACETS = low_poly(corner_field, 4, 5)
add('bg-facets-corners', 'Facet corners', 'low poly triangles geometric modern two',
    FACETS + [[opposite(part[0])] + part[1:] for part in FACETS])
add('bg-triangles', 'Triangle corners', 'geometric modern bold layered', [
    fill(poly([(0, 0), (260, 0), (0, 260)]), 0), fill(poly([(0, 120), (120, 240), (0, 360)]), 1),
    fill(poly([(180, 0), (380, 0), (280, 100)]), 1),
    fill(poly([(0, 260), (120, 140), (120, 240), (0, 360)]), WHITE, 0.2),
    fill(poly([(W, H), (W - 260, H), (W, H - 260)]), 0),
    fill(poly([(W, H - 120), (W - 120, H - 240), (W, H - 360)]), 1),
    fill(poly([(W - 180, H), (W - 380, H), (W - 280, H - 100)]), 1)])


def cells(draw, places):
    """`draw(column, row)` at these places in the top left corner, and the same turned round in the opposite one."""
    d = ''.join(draw(*place) for place in places)
    return d + opposite(d)


def square(column, row):
    return rect(column * 40, row * 40, 40, 40)


def hexagon(column, row, r=42):
    return clipped(regular(column * 78 + (row % 2) * 39, 30 + row * 67, 6, r))


def hexagon_ring(column, row):
    return hexagon(column, row) + reverse(hexagon(column, row, 39.6))


add('bg-squares', 'Square steps', 'pixel blocks geometric digital tech modern', [
    fill(cells(square, ((0, 0), (1, 0), (2, 0), (3, 0), (5, 0), (0, 1), (1, 1), (2, 1), (0, 2), (1, 2), (0, 3), (3, 2),
                        (0, 5))), 0),
    fill(cells(square, ((4, 0), (3, 1), (2, 2), (1, 3), (0, 4))), 1)])
add('bg-hexagons', 'Hexagon corners', 'honeycomb geometric tech science modern', [
    fill(cells(hexagon, ((0, 0), (1, 0), (0, 1), (0, 2), (3, 0))), 0), fill(cells(hexagon, ((1, 1), (0, 3))), 1),
    fill(cells(hexagon_ring, ((2, 0), (2, 1), (1, 2), (0, 4), (4, 0))), 0)])

# ── Rays, rings, dots ───────────────────────────────────────────────────────


def ray(a0, a1, cx, cy):
    """A ray from the middle to well outside, cut to the page's box."""
    far = 1200
    return clipped([(cx, cy), at(cx, cy, far, a0), at(cx, cy, far, a1)])


add('bg-rays', 'Sun rays', 'sunburst retro light middle',
    [fill(''.join(ray(a, a + 6, W / 2, H / 2) for a in range(0, 360, 12)), 0)], (GOLD,))
add('bg-rays-foot', 'Rising sun', 'sunburst retro light bottom', [
    fill(''.join(ray(a, a + 5, W / 2, H) for a in range(180, 360, 10)), 0)], (GOLD,))
add('bg-rings', 'Ring corners', 'circles curve modern lines', [
    line(''.join(trace(lambda t, r=r: at(0, 0, r, 90 * t), 0, 1, 40) for r in range(60, 300, 24)), 0, 1.6, cap='b'),
    line(''.join(trace(lambda t, r=r: at(W, H, r, 180 + 90 * t), 0, 1, 40) for r in range(60, 300, 24)), 1, 1.6,
         cap='b')])
HALFTONE = [((x + (y % 2) * 0.5) * 22 + 9, y * 19 + 9, 9 - 0.62 * math.hypot(x + (y % 2) * 0.5, y * 0.86))
            for x in range(15) for y in range(17)]


def halftone(slot, place):
    """Dots that get smaller away from the corner, in steps of a point."""
    return [dots([place(x, y) for x, y, r in HALFTONE if size - 0.5 <= r < size + 0.5], slot, size)
            for size in range(1, 10)]


add('bg-halftone', 'Halftone corners', 'dots comic pop modern', halftone(0, lambda x, y: (x, y))
    + halftone(1, lambda x, y: (W - x, H - y)))


def border(x, y):
    """0 in the middle of the page, 1 at its edge."""
    return max(abs(2 * x / W - 1), abs(2 * y / H - 1))


NODES = [(42 + 69 * i + rng.uniform(-17, 17), 36 + 65 * j + rng.uniform(-16, 16)) for i in range(12) for j in range(9)]
NODES = [p for p in NODES if border(*p) > 0.62]
LINKS = [(a, b) for i, a in enumerate(NODES) for b in sorted(NODES[i + 1:], key=lambda p: math.dist(a, p))[:2]
         if math.dist(a, b) < 92]


def links(low, high):
    return ''.join(poly(pair, False) for pair in LINKS if low <= min(border(*p) for p in pair) < high)


add('bg-network', 'Network', 'nodes data digital technology connect science', [
    line(links(0, 0.72), 0, 0.8, 0.25), line(links(0.72, 0.84), 0, 0.8, 0.45), line(links(0.84, 2), 0, 0.9, 0.7),
    *[dots([p for i, p in enumerate(NODES) if border(*p) > 0.78 and i % 3 == k], 0, 2.2 + 0.8 * k) for k in range(3)],
    dots([p for p in NODES if border(*p) <= 0.78], 0, 1.6, 0.4),
    dots([p for p in NODES[::5] if border(*p) > 0.78], 1, 4.2)])
WIRES = [[(0, y), (x, y), (x + down, y + down), (x + down + run, y + down)] for y, x, down, run in (
    (18, 210, 0, 90), (34, 120, 22, 150), (50, 96, 22, 96), (66, 60, 38, 130), (82, 44, 38, 60), (112, 150, 0, 50),
    (130, 60, 22, 90),
    (146, 40, 22, 56), (176, 24, 30, 90), (206, 60, 0, 40), (222, 20, 20, 30), (250, 40, 0, 24))]
add('bg-circuit', 'Circuit board', 'technology chip electronics hackathon digital', [
    line(''.join(d + opposite(d) for d in (poly(w, False) for w in WIRES)), 0, 2, cap='b'),
    fill(''.join(d + opposite(d) for d in (ellipse(*w[-1], 5) for w in WIRES)), 1),
    fill(''.join(d + opposite(d) for d in (ellipse(*w[1], 2.6) for w in WIRES)), 0)])
bits = scattered(96, 38, lambda x, y: not (120 < x < W - 120 and 78 < y < H - 78))
add('bg-confetti', 'Confetti', 'party celebration fest fun colour', [
    fill(''.join(poly([(x + 8 * math.cos(a) * u - 3.4 * math.sin(a) * v, y + 8 * math.sin(a) * u
                        + 3.4 * math.cos(a) * v)
                       for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]) for x, y in bits[k::3]
                       for a in [x * 0.7 + y]), k) for k in range(3)]
    + [dots([(x + 14, y + 6) for x, y in bits[::5] if x < 800], 1, 3.2)], (NAVY, GOLD, '#d9482b'))
SKY = scattered(88, 52)
add('bg-night', 'Starry sky', 'stars night dots dark space', [
    *[dots(SKY[k::4], 0, 1.2 + k * 0.5) for k in range(4) if k],
    fill(''.join(poly([at(x, y, (tall if k % 2 == 0 else tall * 0.17), 45 * k - 90) for k in range(8)])
                 for i, (x, y) in enumerate(SKY[::4]) for tall in [6 + 3 * (i % 3)]), 0)], (GOLD,))
add('bg-skyline', 'City skyline', 'buildings town bottom modern business', [
    fill('M0 595L0 500' + ''.join(f'L{x} {y}L{x + w} {y}' for x, w, y in (
        (0, 50, 500), (50, 36, 462), (86, 44, 520), (130, 30, 440), (160, 50, 486), (210, 40, 530), (250, 34, 470),
        (284, 60, 510), (344, 36, 456),
        (380, 46, 500), (426, 30, 430), (456, 50, 480), (506, 40, 524), (546, 36, 466), (582, 54, 506), (636, 30, 448),
        (666, 50, 490),
        (716, 42, 528), (758, 34, 474), (792, 50, 504))) + 'L842 595Z', 0, 0.35),
    fill('M0 595L0 548' + ''.join(f'L{x} {y}L{x + w} {y}' for x, w, y in (
        (0, 70, 548), (70, 40, 520), (110, 60, 560), (170, 50, 536), (220, 80, 566), (300, 44, 530), (344, 70, 556),
        (414, 50, 524), (464, 80, 562),
        (544, 44, 534), (588, 70, 564), (658, 50, 526), (708, 64, 558), (772, 70, 540))) + 'L842 595Z', 0),
    dots([(x + 9 * i, y + 12 + 11 * j)
          for x, y, n in ((94, 474, 3), (170, 496, 4), (258, 482, 2), (390, 512, 4), (464, 492, 4), (590, 518, 4),
                                                      (674, 502, 4), (766, 486, 2)) for i in range(n)
                                                      for j in range(2 + n % 2)], 1, 1.7)])
add('bg-hills', 'Hills and trees', 'nature green mountains environment forest', [
    fill(hill([(0, 470), (140, 420), (300, 480), (470, 410), (640, 470), (842, 400)], 0, W, H), 0, 0.3),
    fill(hill([(0, 520), (200, 470), (420, 530), (640, 480), (842, 520)], 0, W, H), 0, 0.55),
    fill(hill([(0, 560), (260, 530), (520, 566), (842, 540)], 0, W, H), 0),
    fill(''.join(poly([(x - 13 * s, y), (x, y - 34 * s), (x + 13 * s, y)])
                 + poly([(x - 10 * s, y - 14 * s), (x, y - 46 * s), (x + 10 * s, y - 14 * s)])
                 + rect(x - 2 * s, y - 1, 4 * s, 9 * s)
                 for x, y, s in ((60, 552, 1), (92, 550, 0.7), (150, 540, 1.1), (690, 550, 1), (730, 548, 1.3),
                     (776, 546, 0.8), (806, 545, 1.05))), 0)], ('#2d6a4f',))
add('bg-paint', 'Brush strokes', 'paint art hand creative fest', [
    fill('M0 20C120 0 240 -4 372 6L340 16L384 22L352 34L366 44C250 44 120 60 0 92Z', 0),
    fill('M0 104C80 80 170 66 262 60L240 70L270 74L238 84C150 92 70 110 0 132Z', 1),
    fill(opposite('M0 20C120 0 240 -4 372 6L340 16L384 22L352 34L366 44C250 44 120 60 0 92Z'), 0),
    fill(opposite('M0 104C80 80 170 66 262 60L240 70L270 74L238 84C150 92 70 110 0 132Z'), 1)])
