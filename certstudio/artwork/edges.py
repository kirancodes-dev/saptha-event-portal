"""
certstudio/artwork/edges.py — one tile of a border's side (UPG-803).

A tile is a piece of the top border: the outside is at y = 0, and its left and
right ends join. They repeat many times, so none has see-through parts.
"""
import math

from ._geo import (GOLD, NAVY, arc, art, at, band, ellipse, fill, flip, leaf, line, petal, place, poly, rect,
                   ring, star,
                   trace)
from ._motif import beads

ART = []


def add(key, name, words, w, h, parts, colours=(NAVY, GOLD)):
    ART.append(art(key, name, words + ' edge border side', 'Edges', (w, h), parts, colours))


def strip(w, y, h):
    return rect(0, y, w, h)


def diamond(x, y, r):
    return poly([(x, y - r), (x + r, y), (x, y + r), (x - r, y)])


# ── Classic ─────────────────────────────────────────────────────────────────

add('edge-greek', 'Greek key', 'meander classic fret academic', 40, 40, [
    fill(strip(40, 0, 3) + strip(40, 37, 3), 0),
    fill(poly([(0, 28.5), (4, 28.5), (4, 7.5), (36, 7.5), (36, 28.5), (40, 28.5), (40, 32.5), (32, 32.5), (32, 11.5),
               (8, 11.5),
               (8, 32.5), (0, 32.5)])
               + poly([(12, 32.5), (12, 15.5), (28, 15.5), (28, 28.5), (19, 28.5), (19, 21), (23, 21),
                                              (23, 24.5), (24, 24.5), (24, 19.5), (16, 19.5), (16, 32.5)]), 0)],
                                              (NAVY,))
add('edge-meander', 'Running key', 'greek meander classic fret simple', 30, 28, [
    fill(poly([(3.7, 3.7), (26.3, 3.7), (26.3, 20.3), (11.7, 20.3), (11.7, 10.7), (18, 10.7), (18, 13.3), (14.3, 13.3),
               (14.3, 17.7),
               (23.7, 17.7), (23.7, 6.3), (6.3, 6.3), (6.3, 25), (3.7, 25)]) + strip(30, 23.7, 2.6), 0)], (NAVY,))
STRAND = 'M0 17C4 17 7 14 9 10C11 6 14 3 18 3L24 3C20 3 17 6 15 10C13 14 10 17 6 17Z'
add('edge-rope', 'Rope', 'twist cord braid nautical', 24, 20, [
    fill(STRAND, 0), fill('M12 17C16 17 19 14 21 10C22 8 23 5.6 24 4.6L24 10.5C22.6 14 20.4 17 18 17Z'
                          'M0 4.6C1 3.6 3 3 6 3L12 3C8 3 5 6 3 10C2 12 1 14 0 15.4Z', 1),
    fill(strip(24, 0.4, 1.2) + strip(24, 18.4, 1.2), 0)])


def waves(tall, phases, w=40, y=15):
    return ''.join(trace(lambda t, a=a, p=p: (t, y + a * math.sin(2 * math.pi * t / w + p)), 0, w, 60) for a in tall
                   for p in phases)


add('edge-guilloche', 'Interlaced waves', 'guilloche twist wave bank security ribbon', 40, 30, [
    line(waves((11, 8.6, 6.2), (0, math.pi)), 0, 0.8, cap='b'),
    line(waves((11,), (math.pi / 2, -math.pi / 2)), 1, 0.8, cap='b'),
    fill(ellipse(20, 15, 1.7), 1), fill(strip(40, 0.4, 1.2) + strip(40, 28.4, 1.2), 0)])
add('edge-dentil', 'Blocks', 'dentil classic column square simple', 20, 24, [
    fill(strip(20, 0, 3) + rect(4, 7, 12, 9), 0), fill(strip(20, 20, 1.5), 1)])
add('edge-lines', 'Three lines', 'rule stripe simple classic plain', 20, 14, [
    fill(strip(20, 0, 5), 0), fill(strip(20, 8, 1.8), 1), fill(strip(20, 12.6, 1), 0)])

# ── Beads, dots and stars ───────────────────────────────────────────────────

add('edge-beads', 'Beads', 'pearl dots round necklace', 16, 16,
    [fill(ellipse(8, 8, 5), 0), fill(ellipse(6.4, 6.2, 1.5), 1)],
    colours=(GOLD, '#f1dfa4'))
add('edge-beads-mixed', 'Beads and diamonds', 'pearl dots jewel necklace', 40, 20, [
    fill(strip(40, 9.5, 1) + diamond(10, 10, 8), 0),
    fill(ellipse(26, 10, 3.4) + ellipse(34, 10, 3.4) + ellipse(10, 10, 2.4), 1)])
add('edge-dots', 'Dots', 'points simple modern round', 24, 24, [
    fill(ellipse(6, 6, 2.6) + ellipse(18, 18, 2.6), 0), fill(ellipse(18, 6, 1.4) + ellipse(6, 18, 1.4), 1)])
add('edge-stars', 'Stars', 'award winner night row', 44, 24, [
    fill(poly(star(11, 12.6, 5, 10, 4)), 1), fill(poly(star(33, 12, 4, 6, 2)), 0)])
add('edge-diamonds', 'Diamonds', 'rhombus harlequin geometric classic', 24, 24, [
    fill(diamond(12, 12, 10), 0), fill(diamond(12, 12, 5), 1),
    fill('M0 0L4 0L0 4ZM24 0L24 4L20 0ZM0 24L0 20L4 24ZM24 24L20 24L24 20Z', 0)])

# ── Waves, scallops, geometric ──────────────────────────────────────────────

add('edge-waves', 'Waves', 'water sea swimming curl', 40, 26, [
    fill(strip(40, 0, 2.4) + 'M0 24C10 24 13 6 24 6C33 6 36 16 29 18C25 19 22 15 25 13C18 13 20 24 40 24L40 26L0 26Z',
         0)], (NAVY,))
add('edge-scallop', 'Scallops', 'lace shell round soft', 24, 18, [
    fill('M0 0L24 0L24 5L0 5Z' + arc(12, 5, 12, 0, 180) + 'Z', 0), line(arc(12, 5, 8.6, 0, 180), 1, 1.4, cap='b'),
    fill(ellipse(12, 7, 2.4), 1)])
add('edge-lace', 'Lace', 'scallop delicate wedding net', 36, 24, [
    fill(strip(36, 0, 3), 0), line(arc(18, 4, 17.3, 0, 180), 0, 1.4, cap='b'),
    line(arc(18, 4, 11.6, 0, 180), 0, 0.9, cap='b'),
    fill(''.join(ellipse(*at(18, 4, 14.5, a), 1.1) for a in range(15, 180, 25)), 1),
    fill(''.join(place(petal(8, 4, 0.4), 18, 5, a) for a in (30, 60, 90, 120, 150)), 1)])
add('edge-deco-fans', 'Deco fans', 'art deco shell gatsby twenties', 40, 24, [
    fill(''.join(band(20, 22, r, r - 1.6, 180, 360) for r in (20, 15.6)) + ''.join(
        band(20, 22, 12.4, 4, 183 + 25.2 * i, 198 + 25.2 * i) for i in range(7)), 0), fill(strip(40, 22, 2), 1)])
add('edge-chevrons', 'Chevrons', 'arrow zigzag sport modern', 24, 24, [
    fill(poly([(0, 17), (12, 6), (24, 17), (24, 23), (12, 12), (0, 23)]), 0),
    fill(poly([(0, 11), (12, 0), (24, 11), (24, 13.2), (12, 2.2), (0, 13.2)]), 1)])
add('edge-triangles', 'Triangles', 'zigzag geometric tribal pennant', 24, 21, [
    fill(poly([(0, 0), (24, 0), (12, 14)]), 0), fill('M0 6L9 16.5L0 16.5ZM24 6L24 16.5L15 16.5Z', 1),
    fill(strip(24, 19, 1.6), 0)])
add('edge-circuit', 'Circuit line', 'technology board chip electronics', 60, 24, [
    line('M0 6L60 6M8 6L16 14L30 14M60 18L48 18L40 10L40 6M0 18L4 18', 0, 1.5, cap='b'),
    fill(ring(33.5, 14, 3.2, 1.6) + ring(8, 18, 3.2, 1.6) + ellipse(50, 6, 2.2), 1)])
add('edge-film', 'Film strip', 'cinema movie photography camera', 24, 22, [
    fill(rect(0, 0, 24, 22) + flip(rect(5, 5, 14, 12, 2.4), x=12), 0, e=True)], (NAVY,))
add('edge-stripes', 'Slanted stripe edge', 'barber diagonal sport airmail', 32, 14, [
    fill(poly([(6, 0), (16, 0), (10, 14), (0, 14)]), 0), fill(poly([(22, 0), (32, 0), (26, 14), (16, 14)]), 1)])
add('edge-squares', 'Checks', 'chess square racing flag sport', 16, 16, [
    fill(rect(0, 0, 8, 8) + rect(8, 8, 8, 8), 0)], (NAVY,))

# ── Leaves and flowers ──────────────────────────────────────────────────────

add('edge-laurel', 'Laurel leaves', 'leaf row award academic nature', 22, 22, [
    fill(''.join(place(leaf(17, 7, 0.06 * s), 2, 11, -30 * s) for s in (1, -1)) + strip(22, 10.5, 1), 0),
    fill(ellipse(19, 11, 1.8), 1)])
stem = trace(lambda t: (t, 15 - 6 * math.cos(math.pi * t / 30)), 0, 60, 80)
leaves = ((9, 10, -62, 0.1), (15, 15, 10, -0.1), (22, 19.6, 118, 0.1), (38, 19.6, 62, -0.1), (45, 15, 170, 0.1),
          (51, 10.6, -118, -0.1))
add('edge-vine', 'Vine', 'leaf climbing garden nature floral', 60, 34, [
    line(stem, 0, 1.3, cap='b'), fill(''.join(place(leaf(13, 6.6, b), x, y, a) for x, y, a, b in leaves), 0),
    fill(beads([(30, 14), (3, 17), (57, 17)], 2), 1)])
add('edge-flowers', 'Flower row', 'floral daisy bloom spring', 48, 26, [
    fill(strip(48, 12.5, 1) + ''.join(place(petal(11.5, 7, 1), 14, 13, 60 * i) for i in range(6)), 0),
    fill(ellipse(14, 13, 3.2), 1),
    fill(''.join(place(leaf(12, 5, 0), 37, 13, a) for a in (-35, 35, 145, 215)), 0), fill(ellipse(37, 13, 2.2), 1)])

# ── Indian ──────────────────────────────────────────────────────────────────


def fan(x, y, blades):
    return ''.join(place(petal(size, wide, 0), x, y, a) for a, size, wide in blades)


add('edge-rangoli', 'Rangoli petals', 'indian kolam festival diwali flower', 40, 28, [
    fill(strip(40, 0, 2.4) + fan(20, 5, ((90, 22, 11), (48, 22, 11), (132, 22, 11))), 0),
    fill(fan(20, 7, ((90, 13, 5), (48, 13, 5), (132, 13, 5))), 1), fill(ellipse(20, 6, 3.4), 0),
    fill(ellipse(2.8, 8, 1.7) + ellipse(37.2, 8, 1.7) + ellipse(20, 6, 1.5), 1)])
add('edge-lotus', 'Lotus row', 'indian padma flower temple festival', 44, 28, [
    fill(strip(44, 0, 2) + fan(22, 4, ((90, 22, 9), (125, 20, 8), (55, 20, 8), (158, 19, 7), (22, 19, 7))), 0),
    fill(fan(22, 4, ((107, 15, 6), (73, 15, 6), (142, 14, 5), (38, 14, 5))) + ellipse(4, 22, 1.6)
         + ellipse(40, 22, 1.6), 1)])
add('edge-temple', 'Temple border', 'indian saree gopuram mandir silk', 26, 28, [
    fill(strip(26, 0, 4)
         + poly([(0, 7), (26, 7), (21, 14), (18, 14), (15.5, 21), (13, 27), (10.5, 21), (8, 14), (5, 14)]), 0),
    fill(strip(26, 4.9, 1.1) + ellipse(13, 12, 2) + ellipse(1.7, 18, 1.5) + ellipse(24.3, 18, 1.5), 1)])
add('edge-zari', 'Zari border', 'indian saree silk gold weave traditional', 36, 40, [
    fill(strip(36, 0, 3) + strip(36, 37, 3) + diamond(18, 20, 12) + 'M0 14L6 20L0 26ZM36 14L36 26L30 20Z', 0),
    fill(strip(36, 4.4, 1.2) + strip(36, 34.4, 1.2) + ''.join(place(petal(8, 5, 0.2), 18, 20, 90 * i) for i in range(4))
         + beads([(5.4, 11), (30.6, 11), (5.4, 29), (30.6, 29)], 1.7), 1)])
add('edge-toran', 'Mango leaf garland', 'indian toran festival door leaves diwali', 36, 38, [
    fill(''.join(place(leaf(size, 9, 0), x, 3, 90) for x, size in ((7, 27), (18, 33), (29, 27))), 0),
    fill(strip(36, 0, 3) + ellipse(12.5, 4.4, 2.8) + ellipse(23.5, 4.4, 2.8) + arc(0, 4.4, 2.8, -90, 90) + 'Z'
         + arc(36, 4.4, 2.8, 90, 270) + 'Z', 1),
    line('M7 8L7 23M18 8L18 28M29 8L29 23', 1, 0.7)])
BUTA = 'M0 0C-14 10 -24 26 -24 42C-24 58 -13 68 0 68C15 68 25 57 25 43C25 24 6 20 0 0Z'
add('edge-paisley', 'Paisley row', 'indian mango buta saree silk', 34, 34, [
    fill(strip(34, 0, 2) + place(BUTA, 17, 32, 180, 0.4), 0), fill(place(BUTA, 17, 27, 180, 0.26), 1),
    fill(place(BUTA, 17, 21.4, 180, 0.12), 0),
    fill(beads([(3, 9), (31, 9), (4, 21), (30, 21)], 1.6), 1)])
add('edge-kolam', 'Kolam loops', 'indian rangoli line loop traditional', 40, 30, [
    line(waves((9.5,), (0, math.pi)), 0, 1.5, cap='b'), fill(ellipse(10, 15, 2.2) + ellipse(30, 15, 2.2), 1),
    fill(strip(40, 0.4, 1.2) + strip(40, 28.4, 1.2), 0)])
add('edge-diyas', 'Lamp row', 'indian diya deepa festival light', 36, 28, [
    fill(strip(36, 0, 2) + place('M-12 0L12 0C11 7 6 9 0 9C-6 9 -11 7 -12 0Z', 18, 17), 0),
    fill(place('M0 0C-4 -3 -4 -7 0 -12C4 -7 4 -3 0 0Z', 18, 16.4) + ellipse(2.6, 10, 1.5) + ellipse(33.4, 10, 1.5), 1)])
