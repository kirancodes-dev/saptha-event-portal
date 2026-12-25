"""
certstudio/artwork/corners.py — corner pieces for borders (UPG-803).

Each is drawn for the top left corner of the page, the corner itself at 0, 0,
and is the same on both sides of the diagonal.
"""
from ._geo import (GOLD, NAVY, art, at, band, bent, ellipse, extent, fill, leaf, line, move, petal, place, poly, rect,
                   ring,
                   star, swap, taper, turn, wedge)
from ._motif import beads, curl, facets, lotus, rose, scroll, sprig

ART = []


def add(key, name, words, parts, size=120, colours=(NAVY, GOLD)):
    """A drawing that goes a little over the corner is moved inside, the same amount both ways."""
    over = min(0, *extent(parts)[:2])
    ART.append(art(key, name, words + ' corner border', 'Corners', (size, size),
                   [[move(p[0], -over, -over)] + p[1:] for p in parts], colours))


def pair(d):
    """The drawing along the top, and its mirror image down the side."""
    return d + swap(d)


def fanned(d, n):
    """A drawing that points right, n times over the quarter circle."""
    step = 90 / n
    return ''.join(turn(d, step * (i + 0.5)) for i in range(n))


def quarter(outer, inner=0.0):
    """A quarter disc or quarter ring round the corner."""
    return band(0, 0, outer, inner, 0, 90) if inner else wedge(0, 0, outer, 0, 90)


def diamond(x, y, r):
    return poly([(x, y - r), (x + r, y), (x, y + r), (x - r, y)])


# ── Filigree and scrolls ────────────────────────────────────────────────────

stem = curl(10, 9, 0, 90, 6.4, 2, 420)
curls = [scroll(*stem.at(t)[:2], 26, run, radius, wide, ball=ball, degrees=420, end=1.8)[0]
         for t, run, radius, wide, ball in ((0.19, 13, 9, 3.2, 1.9), (0.42, 9, 6.6, 2.5, 1.5))]
add('corner-filigree', 'Filigree corner', 'scroll ornate gold classic flourish', [
    fill(pair(stem.brush(taper(4.2, 1.1)) + ''.join(curls)) + pair(ellipse(*stem.at(1)[:2], 1.5)), 0),
    fill(pair(''.join(place(leaf(n, n * 0.42, -0.1), *stem.at(t)[:2], -24) for t, n in ((0.3, 13), (0.52, 11)))), 0),
    fill(place(petal(36, 12, 0), 9, 9, 45) + pair(place(petal(22, 8, 0), 9, 9, 17)), 1), fill(ellipse(9, 9, 4.4), 0),
    fill(ellipse(38.4, 38.4, 2.2) + ellipse(43.6, 43.6, 1.6) + ellipse(47.8, 47.8, 1.1), 1)])

one, a = scroll(8, 8, 2, 46, 11, 3.6, ball=2.2, degrees=430, end=2.2)
two, b = scroll(*a.at(0.3)[:2], -6, 42, 8.6, 2.8, ball=1.7, degrees=430, end=2, way=-1)
three, c = scroll(*b.at(0.36)[:2], 4, 28, 6, 2, ball=1.2, degrees=430, end=1.6)
add('corner-scroll', 'Scroll corner', 'swirl simple elegant curl', [
    fill(pair(one + two), 0), fill(pair(three), 1), fill(place(petal(27, 10, 0), 7, 7, 45), 1),
    fill(ellipse(7, 7, 3), 0)])

add('corner-curls', 'Two curls', 'scroll line thin elegant swirl', [
    line(pair(curl(9, 9, 0, 88, 9, 2.4, 400).line()), 0, 1.5),
    line(pair(curl(9, 9, 13, 44, 8, 2.2, 390).line()), 0, 1.3),
    fill(diamond(9, 9, 6.5) + diamond(23, 23, 3.6) + diamond(31.5, 31.5, 2.4), 1)], size=108)
add('corner-swash', 'Pen stroke corner', 'calligraphy scroll script elegant swirl', [
    fill(pair(bent(5, 5, 2, [(70, 0.1, 0.1), (42, -0.1, -0.6)]).brush(taper(3.4, 0.2))), 0),
    fill(pair(scroll(14, 7, 20, 34, 13, 3.6, way=-1, lean=0.9, ball=2.2, degrees=450)[0]), 0),
    fill(pair(scroll(52, 9, 26, 16, 7, 2.4, way=-1, lean=0.8, ball=1.5, degrees=430, end=1.8)[0]), 1),
    fill(ellipse(6, 6, 3.6), 1)])

# ── Plants ──────────────────────────────────────────────────────────────────

v = bent(10, 18, -24, [(24, 1.9, 1.0), (34, 0.4, -1.5), (43, -1.3, 1.1)])
add('corner-vine', 'Vine corner', 'leaf leaves climbing plant nature garden', [
    line(pair(v.line()), 0, 1.4), fill(pair(sprig(v, 0.2, 0.9, 7, 15, 7, sides='x', open_=46, shrink=0.35)
                                            + place(leaf(11, 5), *v.at(1))), 0),
    fill(pair(beads([v.beside(t, o)[:2] for t, o in ((0.26, 7.5), (0.5, -7), (0.73, 7))], 1.9)), 1),
    fill(place(leaf(32, 14), 12, 12, 45) + pair(place(leaf(20, 8, -0.1), 12, 12, 8)), 0), fill(ellipse(12, 12, 3), 1)])
f1 = bent(28, 22, -12, [(40, 0.9, 0.2), (42, 0.2, -1.2)])
add('corner-rose', 'Flower corner', 'floral flower bloom wedding spring', [
    line(pair(f1.line()), 0, 1.4), fill(pair(sprig(f1, 0.4, 0.95, 5, 17, 8, sides='x', open_=40, shrink=0.4)
                                             + place(leaf(10, 5), *f1.at(1))), 0),
    fill(place(leaf(32, 15, 0.12), 32, 32, 20) + place(leaf(32, 15, -0.12), 32, 32, 70)
         + place(leaf(30, 13), 34, 34, 45), 0),
    *rose(26, 26, 22, 1, 0), *rose(64, 17, 10.5, 1, 0), *rose(17, 64, 10.5, 1, 0)])
g1 = bent(18, 18, -8, [(46, 0.2, 0.4), (40, 0.3, 1.4)])
g2 = bent(30, 19, 24, [(22, -0.4, 1.0), (22, 1, 4)])
add('corner-lily', 'Bud corner', 'floral flower bud lily elegant spring', [
    line(pair(g1.line()), 0, 1.3), line(pair(g2.line()), 0, 1.1),
    fill(pair(sprig(g1, 0.3, 0.86, 5, 17, 6.4, sides='x', open_=32)), 0),
    fill(pair(place(petal(18, 9, 0), *g1.at(1)) + place(petal(12, 6.5, 0), *g2.at(1))), 1),
    fill(place(petal(40, 14, 0), 10, 10, 45) + pair(place(petal(33, 11, 0), 10, 10, 20)), 1),
    fill(place(petal(24, 7, 0), 10, 10, 45), 0), fill(ellipse(10, 10, 4), 0)])


def frond(degrees, length, bend, slot):
    """A fern leaf out of the corner; its leaves begin where it stands clear of its neighbours."""
    stem = bent(2, 2, degrees, [(length, bend, bend * 0.4)])
    first = 32 / length
    leaves = sprig(stem, first, 0.97, round((1 - first) * length / 7.4), length * 0.13, 4.2, open_=46, shrink=0.5)
    return fill(stem.brush(taper(1.8, 0.5)) + leaves, slot)


add('corner-fern', 'Fern corner', 'leaf leaves tropical botanical green nature', [
    frond(24, 84, 0.12, 1), frond(66, 84, -0.12, 1), frond(4, 112, 0.05, 0), frond(86, 112, -0.05, 0),
    frond(45, 72, 0, 0)])


def blades(sizes, slot, vein):
    """Broad leaves out of the corner, each (direction, length, width), with a middle line."""
    return [fill(''.join(place(petal(n, w, 0), 2, 2, a) for a, n, w in sizes), slot),
            line(''.join(place(f'M6 0L{n * 0.8:.1f} 0', 2, 2, a) for a, n, w in sizes), vein, 1.1)]


add('corner-leaves', 'Broad leaves', 'leaf tropical botanical green nature', [
    *blades(((7, 106, 21), (83, 106, 21), (33, 64, 19), (57, 64, 19)), 0, 1),
    *blades(((20, 84, 18), (70, 84, 18), (45, 74, 18)), 1, 0)])

# ── Art deco and lines ──────────────────────────────────────────────────────

add('corner-deco-fan', 'Art deco fan', 'deco gatsby gold twenties rays', [
    fill(quarter(65, 63.4) + quarter(61, 59.4)
         + ''.join(band(0, 0, 56, 34, 3 + i * 9.33, 7.6 + i * 9.33) for i in range(9))
         + quarter(25, 12), 0),
    fill(quarter(31, 27.5) + quarter(9), 1),
    fill(pair(rect(65, 0, 55, 1.6) + rect(64.5, 5.5, 40, 1.2) + rect(64, 10.5, 25, 1.2)), 0)])
add('corner-deco-steps', 'Art deco steps', 'deco gatsby gold lines stairs', [
    line(poly([(120, 2), (42, 2), (42, 14), (28, 14), (28, 28), (14, 28), (14, 42), (2, 42), (2, 120)], False), 0, 2.4,
         cap='b'),
    line(poly([(100, 10), (50, 10), (50, 22), (36, 22), (36, 36), (22, 36), (22, 50), (10, 50), (10, 100)], False), 1,
         1.3,
         cap='b'), fill(poly([(1, 1), (23, 1), (1, 23)]), 0), fill(poly([(5, 5), (13.5, 5), (5, 13.5)]), 1)])
rays = list(zip(range(5, 90, 10), (112, 96, 82, 72, 68, 72, 82, 96, 112)))
add('corner-deco-sun', 'Art deco sunburst', 'deco gatsby rays diagonal lines', [
    fill(''.join(poly([at(0, 0, 14, a - 1.5), at(0, 0, r, a - 1.0), at(0, 0, r, a + 1.0), at(0, 0, 14, a + 1.5)])
                 for a, r in rays), 0),
    fill(''.join(ellipse(*at(0, 0, r + 4, a), 2) for a, r in rays), 1), fill(quarter(18), 0), fill(quarter(12, 9), 1)])
add('corner-line', 'Line corner', 'minimal simple modern thin', [
    line(poly([(120, 1), (1, 1), (1, 120)], False), 0, 2, cap='b'),
    line(poly([(62, 9), (9, 9), (9, 62)], False), 1, 1.2, cap='b')])
add('corner-line-cross', 'Crossed lines', 'minimal simple classic thin', [
    line(pair('M0 12L120 12'), 0, 1.6, cap='b'), line(pair('M0 20L120 20'), 1, 0.8, cap='b'),
    fill(diamond(16, 16, 9), 1)])
add('corner-line-knot', 'Looped corner', 'line loop knot classic square', [
    line(poly([(120, 1), (27, 1), (27, 27), (1, 27), (1, 120)], False), 0, 1.8, cap='b'),
    line(poly([(120, 13), (13, 13), (13, 120)], False), 0, 1.8, cap='b'),
    line(poly([(13, 13), (1, 13), (1, 1), (13, 1)]), 1, 1.8)])
add('corner-bracket', 'Bracket corner', 'minimal modern bold frame photo', [
    fill(poly([(0, 0), (60, 0), (60, 7), (7, 7), (7, 60), (0, 60)]), 0), fill(rect(14, 14, 9, 9), 1)], size=60)

# ── Geometric, technology ───────────────────────────────────────────────────

add('corner-facets', 'Facet corner', 'geometric triangle modern low poly', [
    fill(poly([(0, 0), (120, 0), (0, 120)]), 0),
    fill(poly([(0, 0), (64, 0), (38, 38)]) + poly([(0, 120), (0, 74), (38, 38), (60, 60)]), 1),
    fill(poly([(64, 0), (120, 0), (60, 60), (38, 38)]), '#ffffff', 0.16),
    fill(poly([(0, 0), (38, 38), (0, 74)]), '#000000', 0.2),
    fill(poly([(0, 120), (0, 74), (38, 38)]), '#ffffff', 0.25)])
wires = poly([(36, 26), (58, 26), (70, 14), (92, 14)],
             False) + poly([(36, 32), (62, 32), (74, 44), (84, 44)], False) + poly(
    [(36, 20), (44, 20), (60, 4), (110, 4)], False) + 'M29 1L29 18M22 1L22 18'
add('corner-circuit', 'Circuit corner', 'technology board chip electronics hackathon code', [
    line(pair(wires), 0, 1.7), fill(pair(ring(96, 14, 4, 2) + ring(88, 44, 4, 2) + ring(114, 4, 4, 2)), 1),
    fill(rect(16, 16, 22, 22, 3), 0),
    fill(rect(21, 21, 12, 12, 1.5), 1), line('M38 38L48 48', 0, 1.7), fill(ellipse(50, 50, 3.4), 0)])


def hexagon(x, y, r):
    return poly([at(x, y, r, 60 * i) for i in range(6)])


add('corner-hexagons', 'Hexagon corner', 'geometric honeycomb science technology modern', [
    fill(''.join(hexagon(x, y, 13) for x, y in ((14, 12), (36.5, 25), (14, 38), (59, 12), (14, 64))), 0),
    line(''.join(hexagon(x, y, 12) for x, y in ((81.5, 25), (36.5, 51), (59, 38), (104, 12), (36.5, 77), (14, 90))), 1,
         1.6),
    fill(hexagon(36.5, 25, 6), 1)])
add('corner-bands', 'Slanted bands', 'ribbon stripes diagonal sport modern', [
    fill(poly([(30, 0), (64, 0), (0, 64), (0, 30)]), 1), fill(poly([(74, 0), (120, 0), (0, 120), (0, 74)]), 0),
    fill(poly([(0, 0), (20, 0), (0, 20)]), 0)])
add('corner-ribbon', 'Ribbon across the corner', 'gift sash fold band award', [
    fill(poly([(44, 0), (86, 0), (0, 86), (0, 44)]), 0),
    line(poly([(49, 0), (0, 49)], False) + poly([(81, 0), (0, 81)], False), 1, 1.6, cap='b')], size=86)
add('corner-waves', 'Wave corner', 'curve water modern flowing', [
    fill('M0 0L120 0C104 30 74 22 58 42C42 62 34 98 0 120Z', 0),
    fill('M0 0L88 0C78 22 54 18 42 32C28 48 24 74 0 88Z', 1),
    fill('M0 0L56 0C48 14 34 12 27 22C18 34 14 46 0 56Z', 0)])
add('corner-arcs', 'Arc corner', 'curve circles rings modern', [
    fill(quarter(120, 104) + quarter(74, 58), 0), fill(quarter(96, 82) + quarter(28), 1),
    fill(quarter(50, 36), 0, 0.35)])

# ── Indian ──────────────────────────────────────────────────────────────────

add('corner-mandala', 'Mandala quarter', 'indian rangoli kolam traditional lotus circle', [
    fill(fanned(move(petal(34, 21, 0), 85), 6), 0), fill(fanned(move(petal(21, 10, 0), 88), 6), 1),
    fill(''.join(ellipse(*at(0, 0, 106, 15 * i), 2.2) for i in range(1, 6)), 1),
    fill(quarter(85, 80) + quarter(71, 69), 0), fill(fanned(ellipse(75.5, 0, 2.3), 16), 1),
    fill(fanned(move(petal(30, 18, 0), 38), 4), 0), fill(fanned(move(petal(18, 8, 0), 42), 4), 1),
    fill(''.join(ellipse(*at(0, 0, 61, 22.5 * i), 2.4) for i in (1, 2, 3)), 1),
    fill(quarter(39), 0), fill(quarter(34, 31.5) + fanned(move(petal(18, 11, 0), 11), 3) + quarter(9), 1)])
BUTA = 'M0 0C-14 10 -24 26 -24 42C-24 58 -13 68 0 68C15 68 25 57 25 43C25 24 6 20 0 0Z'
p1 = bent(20, 12, -4, [(56, 0.5, -0.4), (40, -0.4, 5)])
add('corner-paisley', 'Paisley corner', 'indian mango buta traditional saree silk', [
    line(pair(p1.line()), 0, 1.5), fill(place(BUTA, 6, 6, -45), 0), fill(place(BUTA, 17, 17, -45, 0.74), 1),
    fill(place(BUTA, 25.5, 25.5, -45, 0.5), 0), fill(place(petal(15, 9, 0), 34, 34, 45), 1),
    fill(pair(sprig(p1, 0.4, 0.86, 5, 13, 6, sides='x', open_=40)), 0),
    fill(pair(beads([p1.beside(t, o)[:2] for t, o in ((0.5, 7.5), (0.72, 7), (0.61, -6.5))], 1.7)), 1),
    fill(''.join(ellipse(*at(36, 36, 37, a), 1.5) for a in range(-15, 106, 12)), 1)])
add('corner-temple', 'Temple corner', 'indian gopuram mandir saree border steps', [
    fill(pair(''.join(poly([(33 + 17 * i, 5.6), (41 + 17 * i, 5.6), (41 + 17 * i, 9), (44.6 + 17 * i, 9),
                            (37 + 17 * i, 25),
                            (29.4 + 17 * i, 9), (33 + 17 * i, 9)]) for i in range(5))), 0),
    fill(pair(''.join(ellipse(37 + 17 * i, 12.5, 1.8) for i in range(5))), 1),
    fill(pair(rect(0, 0, 120, 3)), 0), fill(pair(rect(27, 3.8, 93, 1)), 1), fill(rect(0, 0, 27, 27), 0),
    fill(place(petal(23, 10, 0), 3, 3, 45) + pair(place(petal(19, 7.4, 0), 3, 3, 13)), 1)])
s1, s2 = curl(26, 10, 2, 62, 8, 2.4, 390), curl(30, 16, 30, 16, 5.4, 1.8, 380)
add('corner-lotus', 'Lotus corner', 'indian flower padma traditional festival', [
    line(pair(s1.line()), 0, 1.6), line(pair(s2.line()), 1, 1.3),
    *[[place(p[0], 9, 9, 135)] + p[1:] for p in lotus(0, 0, 36)],
    fill(pair(place(leaf(12, 5), *s1.at(0.34)[:2], -20) + place(leaf(10, 4.4), *s1.at(0.5)[:2], 34)), 0)])
grid = ((13, 13), (37, 13), (61, 13), (85, 13), (13, 37), (37, 37), (61, 37), (13, 61), (37, 61), (13, 85))
add('corner-jaali', 'Lattice corner', 'indian jali jaali screen window geometric', [
    line(''.join(diamond(x, y, 12) for x, y in grid), 0, 1.6), fill(''.join(ellipse(x, y, 3.2) for x, y in grid), 1)])
LOOP = 'M0 0C10 -13 24 -13 24 0C24 13 10 13 0 0Z'
add('corner-kolam', 'Kolam corner', 'indian rangoli dots loops line festival', [
    line(pair(''.join(place(LOOP, x, 22, a) for x, a in ((22, 0), (22, 180), (70, 180), (70, 0)))), 0, 1.5),
    fill(pair(''.join(ellipse(x, 22, 2.4) for x in (8, 36, 56, 84)) + ellipse(102, 22, 1.8)) + ellipse(40, 40, 2.4),
         1)])

# ── Stars and celebration ───────────────────────────────────────────────────

light, dark = facets(24, 24, 5, 21, 8.4)
stars = ((56, 16, 9, 12), (16, 56, 9, -12), (80, 26, 6, 20), (26, 80, 6, -20), (51, 47, 6.5, 0), (103, 12, 5.4, 8),
         (12, 103, 5.4, -8),
         (76, 52, 4, 0), (52, 76, 4, 0))
add('corner-stars', 'Star corner', 'award winner celebration night', [
    fill(light + dark, 1), fill(dark, '#000000', 0.18),
    fill(''.join(poly(star(x, y, 5, r, r * 0.4, -90 + t)) for x, y, r, t in stars), 0)])
bits = [(16, 18, 12, 20), (40, 12, 10, -35), (66, 20, 11, 60), (94, 10, 10, 10), (22, 44, 11, 75), (52, 38, 10, -20),
        (84, 40, 9, 40),
        (12, 70, 10, -50), (40, 66, 11, 25), (68, 60, 8, 80), (16, 98, 10, 15), (44, 92, 8, -40), (108, 30, 7, -20)]


def strips(chosen):
    return ''.join(place(rect(-s / 2, -s / 5, s, s / 2.5, 0.8), x, y, a) for x, y, s, a in chosen)


squiggle = bent(0, 0, 0, [(6, 24, 24), (9, -24, -24), (9, 24, 24), (5, -24, -24)]).line()
add('corner-confetti', 'Confetti corner', 'party celebration fest fun colour', [
    fill(strips(bits[::2]), 0), fill(strips(bits[1::2]), 1),
    fill(beads([(30, 28), (76, 8), (6, 34), (62, 50), (30, 82), (96, 26)], 3), 2),
    line(place(squiggle, 54, 3, 30) + place(squiggle, 30, 54, 100), 2, 1.8)], colours=(NAVY, GOLD, '#d9482b'))
