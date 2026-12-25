"""
certstudio/artwork/seals.py — seals, medals and rosettes (UPG-803).

Slot 0 is the metal, slot 1 the ribbon or the dark middle. Light and shade are
see-through white and black, so any metal or colour can be chosen.
"""
import math

from ._geo import (GOLD, NAVY, arc, around, art, at, band, bent, cropped, ellipse, fill, flip, line, move, petal,
                   poly, rect, regular, ring, rounded, scallops, star, taper, turn, wave)
from ._motif import beads, facets, foil, lotus_lined, sprig, tail

ART = []
SILVER, BRONZE, RED = '#a9b0ba', '#b0713a', '#b3262c'
WHITE, BLACK = '#ffffff', '#000000'


def add(key, name, words, parts, colours=(GOLD, NAVY), cat='Seals and medals'):
    size, parts = cropped(parts, 0.5)
    ART.append(art(key, name, words, cat, size, parts, colours))


def notched(cx, cy, n, outer, inner):
    """The toothed rim of a paper seal."""
    return poly(star(cx, cy, n, outer, inner))


def laurel(cx, cy, r, slot, length, wide, count=8, open_=34, start=100, end=246):
    """Two branches round a middle, open at the top."""
    span = math.radians(end - start)
    x, y = at(cx, cy, r, start)
    stem = bent(x, y, start + 90, [(r * span, math.degrees(1 / r), math.degrees(1 / r))])
    half = stem.brush(taper(length * 0.1, length * 0.03)) + sprig(stem, 0.08, 0.97, count, length, wide, open_=open_,
        shrink=0.35)
    return fill(half + flip(half, x=cx), slot)


NUMBERS = {
    1: 'M-1 -16L5.5 -16L5.5 11L10 11L10 16L-9 16L-9 11L-1 11L-1 -8.5L-7.5 -5.6L-9.4 -10.4Z',
    2: 'M-10 -7.4C-9.4 -13 -5.6 -16.6 0.4 -16.6C6.4 -16.6 10.2 -13 10.2 -8C10.2 -3.6 7.4 -0.6 3.6 2.8L-2 7.8'
       'C-3 8.8 -3.8 9.8 -4.2 10.8L10.6 10.8L10.6 16L-11 16C-11 10.6 -8.6 7 -4.2 3.2L0.6 -1'
       'C3 -3.2 4.2 -5 4.2 -7.4C4.2 -10 2.6 -11.6 0.2 -11.6C-2.4 -11.6 -4 -9.8 -4.4 -6.8Z',
    3: 'M-9.8 -9C-8.8 -13.8 -5 -16.6 0.2 -16.6C5.8 -16.6 9.6 -13.4 9.6 -8.6C9.6 -5 7.6 -2.2 4.4 -1'
       'C8.2 0 10.6 3 10.6 6.8C10.6 12.6 6.4 16.6 0 16.6C-5.8 16.6 -9.8 13.4 -10.6 8L-4.8 6.8'
       'C-4.4 9.8 -2.6 11.6 0 11.6C2.8 11.6 4.6 9.6 4.6 6.6C4.6 3.4 2.6 1.6 -0.6 1.6L-3 1.6L-3 -3.2L-0.8 -3.2'
       'C2 -3.2 3.8 -5 3.8 -7.8C3.8 -10.2 2.4 -11.6 0.1 -11.6C-2.2 -11.6 -3.8 -10.2 -4.2 -7.6Z'}

# ── Seals ───────────────────────────────────────────────────────────────────

light, dark = facets(60, 60, 5, 24, 9.4)
add('seal-star', 'Star seal', 'gold foil award stamp winner', [
    fill(scallops(60, 60, 36, 59), 0), *foil(60, 60, 55), fill(ring(60, 60, 47, 45.6), 1), fill(ellipse(60, 60, 41), 1),
    fill(light + dark, 0), fill(light, WHITE, 0.3), fill(beads([at(60, 60, 35, 12 * i) for i in range(30)], 1), 0)])
add('seal-plain', 'Plain seal', 'gold foil stamp empty words text round', [
    fill(scallops(60, 60, 30, 59), 0), *foil(60, 60, 54), fill(ellipse(60, 60, 47), 0),
    fill(ring(60, 60, 47, 45.4), BLACK, 0.3),
    fill(ring(60, 60, 42, 41.2), BLACK, 0.3)], (GOLD,))
add('seal-sunburst', 'Sunburst seal', 'gold foil rays stamp notary', [
    fill(notched(60, 60, 48, 59.5, 54), 0), *foil(60, 60, 53.5, turns=3), fill(ellipse(60, 60, 40), 1),
    fill(ring(60, 60, 37, 35.8), 0),
    fill(''.join(poly([at(60, 60, 12, a - 5), at(60, 60, 32 if i % 2 else 26, a), at(60, 60, 12, a + 5)])
                                                 for i, a in enumerate(range(0, 360, 15))), 0),
                                                 fill(ellipse(60, 60, 10), 0)])
add('seal-laurel', 'Laurel seal', 'gold foil stamp branch academic', [
    fill(scallops(60, 60, 44, 59, 0.8), 0), *foil(60, 60, 56), fill(ellipse(60, 60, 46), 0),
    fill(ring(60, 60, 47, 45.8), 1),
    laurel(60, 60, 30, 1, 11, 5), fill(poly(star(60, 60, 5, 13, 5.2)), 1)])
add('seal-dark', 'Dark seal', 'navy stamp round star classic', [
    fill(scallops(60, 60, 32, 59, 1), 1), fill(ring(60, 60, 50, 48), 0), fill(ring(60, 60, 45.5, 44.7), 0),
    laurel(60, 60, 31, 0, 11, 5), fill(poly(star(60, 58, 5, 14, 5.6)), 0)])
add('seal-ribbons', 'Seal with ribbons', 'gold foil stamp rosette tails award', [
    fill(tail(50, 86, 66, 27, 108) + tail(70, 86, 66, 27, 72), 1), fill(tail(50, 86, 66, 27, 108), BLACK, 0.22),
    fill(scallops(60, 60, 36, 59), 0), *foil(60, 60, 55), fill(ellipse(60, 60, 44), 0),
    fill(ring(60, 60, 44.6, 43.2), 1),
    fill(ring(60, 60, 40, 39.2), 1), fill(poly(star(60, 61.5, 5, 25, 10)), 1)])
add('seal-check', 'Verified seal', 'tick check approved genuine badge modern', [
    fill(scallops(60, 60, 14, 59, 0.75), 0), fill(ring(60, 60, 46, 44), WHITE, 0.7),
    line(poly([(40, 61), (54, 75), (81, 46)], False), WHITE, 9)], ('#1c7a4a',))
WAX = wave(60, 60, lambda t: 54 + 2.6 * math.sin(math.radians(3 * t + 20)) + 1.8 * math.sin(math.radians(5 * t + 70))
           + 1.2 * math.sin(math.radians(8 * t)))
add('seal-wax', 'Wax seal', 'red letter royal formal stamp', [
    fill(WAX, 0), fill(ring(60, 60, 43, 40), BLACK, 0.22), fill(ellipse(60, 60, 40), BLACK, 0.1),
    line(arc(60, 60, 49, 200, 262), WHITE, 3, 0.35), line(arc(60, 60, 49, 272, 280), WHITE, 3, 0.35),
    line(arc(60, 60, 41.5, 20, 120), WHITE, 1.4, 0.3), laurel(60, 60, 27, 1, 10, 4.6, 8),
    fill(poly(star(60, 59, 5, 13, 5.2)), 1)],
    (RED, '#f3c9b8'))
add('seal-wax-plain', 'Empty wax seal', 'red letter royal formal stamp', [
    fill(WAX, 0), fill(ring(60, 60, 43, 40), BLACK, 0.22), fill(ellipse(60, 60, 40), BLACK, 0.1),
    line(arc(60, 60, 49, 200, 262), WHITE, 3, 0.35), line(arc(60, 60, 49, 272, 280), WHITE, 3, 0.35),
    line(arc(60, 60, 41.5, 20, 120), WHITE, 1.4, 0.3)], (RED,))
add('seal-mandala', 'Mandala seal', 'indian rangoli kolam lotus round', [
    fill(around(move(petal(20, 15, 0), 99, 60), 16, 60, 60, 0), 0),
    fill(around(move(petal(12, 7, 0), 101, 60), 16, 60, 60, 0), 1),
    fill(ellipse(60, 60, 42), 1), fill(ring(60, 60, 39, 37.6), 0),
    fill(beads([at(60, 60, 33.6, 15 * i) for i in range(24)], 1.5), 0),
    fill(around(move(petal(20, 13, 0), 70, 60), 8, 60, 60, 22.5), 0),
    fill(around(move(petal(12, 6, 0), 73, 60), 8, 60, 60, 22.5), 1),
    fill(around(move(petal(16, 9, 0), 64, 60), 8, 60, 60, 0), 0), fill(ellipse(60, 60, 5), 1),
    fill(ellipse(60, 60, 2.6), 0)])
add('seal-lotus', 'Lotus seal', 'indian padma flower round stamp', [
    fill(scallops(60, 60, 24, 59, 0.9), 1), fill(ring(60, 60, 49, 47.4), 0),
    fill(beads([at(60, 60, 43.4, 10 * i) for i in range(36)], 0.9), 0),
    *lotus_lined(60, 77, 38),
    fill(poly([(34, 81), (86, 81), (80, 84), (40, 84)]), 0)])
add('seal-gear', 'Gear seal', 'technology engineering machine workshop', [
    fill(''.join(turn(rounded([(52, 1), (68, 1), (71, 14), (49, 14)], [2, 2, 0, 0]), 30 * i, 60, 60)
                 for i in range(12)), 1),
    fill(ellipse(60, 60, 50), 1), fill(ring(60, 60, 44, 42.4), 0), fill(ellipse(60, 60, 38), 0),
    fill(poly(star(60, 61.5, 5, 24, 9.8)), 1)])
add('seal-hexagon', 'Hexagon seal', 'technology modern science geometric', [
    fill(rounded(regular(60, 60, 6, 60), 7), 1), line(rounded(regular(60, 60, 6, 51), 5), 0, 2.2),
    line(rounded(regular(60, 60, 6, 45), 4), 0, 0.9), fill(light + dark, 0), fill(light, WHITE, 0.3)])
add('seal-deco', 'Art deco seal', 'gatsby twenties gold fan round', [
    fill(ellipse(60, 60, 58), 1), fill(ring(60, 60, 56, 54), 0),
    fill(''.join(band(60, 60, 50, 32, 15 * i + 1.6, 15 * i + 13.4) for i in range(24)), 0),
    fill(ring(60, 60, 29, 27.8), 0),
    fill(poly(star(60, 60, 8, 22, 9)), 0), fill(ellipse(60, 60, 5.6), 1)])

# ── Medals ──────────────────────────────────────────────────────────────────

for key, name, colour, ribbon, place_ in (('gold', 'Gold', GOLD, RED, 1), ('silver', 'Silver', SILVER, '#24507f', 2),
                                          ('bronze', 'Bronze', BRONZE, '#2d6a4f', 3)):
    words = f'{name.lower()} {("first winner", "second runner-up", "third")[place_ - 1]} prize sport place number'
    add(f'medal-{key}', f'{name} medal', words, [
        fill(poly([(22, 0), (46, 0), (68, 44), (50, 54)]), 1), fill(poly([(98, 0), (74, 0), (52, 44), (70, 54)]), 1),
        fill(poly([(30, 0), (38, 0), (60.6, 45), (56, 50)]) + poly([(90, 0), (82, 0), (59.4, 45), (64, 50)]), WHITE,
             0.6),
        fill(poly([(22, 0), (46, 0), (68, 44), (50, 54)]), BLACK, 0.16),
        fill(ring(60, 52, 9, 5.6), 0), fill(ellipse(60, 98, 42), 0), *foil(60, 98, 42), fill(ellipse(60, 98, 34.5), 0),
        fill(ring(60, 98, 35.4, 34), BLACK, 0.3), fill(ring(60, 98, 31, 30.2), BLACK, 0.3),
        laurel(60, 98, 25, 2, 7.4, 3.4, 9), fill(move(NUMBERS[place_], 60, 98), 2)],
        (colour, ribbon, '#3d2f08' if key == 'gold' else '#20262e' if key == 'silver' else '#3a1f0a'))
    add(f'rosette-{key}', f'{name} rosette', words + ' ribbon', [
        fill(tail(47, 88, 62, 25, 106) + tail(73, 88, 62, 25, 74), 1), fill(tail(47, 88, 62, 25, 106), BLACK, 0.2),
        fill(''.join(poly([at(60, 60, 26, a), at(60, 60, 57, a - 1), at(60, 60, 59.5, a + 7.5), at(60, 60, 57, a + 16),
                           at(60, 60, 26, a + 15)])
                     for a in range(0, 360, 15)), 1),
        fill(''.join(poly([at(60, 60, 26, a + 7.5), at(60, 60, 59.5, a + 7.5), at(60, 60, 57, a + 16),
                           at(60, 60, 26, a + 15)])
                     for a in range(0, 360, 15)), BLACK, 0.24),
        fill(ellipse(60, 60, 36), 0), *foil(60, 60, 36), fill(ellipse(60, 60, 29.5), 0),
        fill(ring(60, 60, 30.2, 29), BLACK, 0.3),
        fill(move(NUMBERS[place_], 60, 60), 2)],
        (colour, ribbon, '#3d2f08' if key == 'gold' else '#20262e' if key == 'silver' else '#3a1f0a'))

add('medal-star', 'Star medal', 'winner ribbon hero award honour', [
    fill(poly([(38, 0), (82, 0), (82, 34), (60, 48), (38, 34)]), 1),
    fill(rect(46, 0, 5, 39) + rect(69, 0, 5, 39), WHITE, 0.7),
    fill(rect(34, 0, 52, 6, 1.5), 0), fill(ring(60, 50, 6, 3.4), 0),
    *[fill(d, s, o)
      for d, s, o in ((''.join(facets(60, 94, 5, 42, 18)), 0, 1), (facets(60, 94, 5, 42, 18)[0], WHITE, 0.35),
                                    (facets(60, 94, 5, 42, 18)[1], BLACK, 0.12))],
    fill(ellipse(60, 94, 13), 1), fill(ring(60, 94, 11, 10), 0), fill(poly(star(60, 94.6, 5, 7, 2.9)), 0)])
add('medal-round', 'Medal on a ribbon', 'award sport simple modern flat', [
    fill(poly([(40, 0), (80, 0), (72, 46), (48, 46)]), 1),
    fill(poly([(54, 0), (66, 0), (64, 46), (56, 46)]), WHITE, 0.8),
    fill(ellipse(60, 80, 38), 0), fill(ellipse(60, 80, 30), BLACK, 0.14),
    fill(poly(star(60, 81, 5, 20, 8.4)), WHITE, 0.95)])

# ── Rosettes and award ribbons ──────────────────────────────────────────────

pleats = ''.join(poly([at(60, 60, 20, a), at(60, 60, 57, a), at(60, 60, 57, a + 10), at(60, 60, 20, a + 10)])
                 for a in range(0, 360, 20))
add('rosette-star', 'Star rosette', 'ribbon award winner show prize', [
    fill(tail(46, 84, 72, 24, 104) + tail(74, 84, 72, 24, 76) + tail(60, 88, 70, 22, 90), 1),
    fill(tail(60, 88, 70, 22, 90), BLACK, 0.25), fill(scallops(60, 60, 18, 59.5), 1), fill(pleats, BLACK, 0.16),
    fill(ellipse(60, 60, 38), WHITE), fill(ring(60, 60, 38, 35), 0), fill(poly(star(60, 61.6, 5, 27, 11)), 0)],
    (GOLD, RED))
add('rosette-blank', 'Empty rosette', 'ribbon award words number text', [
    fill(tail(46, 84, 66, 24, 106) + tail(74, 84, 66, 24, 74), 1), fill(tail(46, 84, 66, 24, 106), BLACK, 0.2),
    fill(scallops(60, 60, 18, 59.5), 1), fill(pleats, BLACK, 0.16), fill(ellipse(60, 60, 40), 0),
    fill(ring(60, 60, 37, 36), WHITE, 0.6)])
add('ribbon-loop', 'Awareness ribbon', 'loop health support blood service', [
    fill('M14 112L52 44C60 28 58 14 44 14C30 14 28 28 36 44L74 112L58 118L22 52C8 26 20 0 44 0C68 0 80 26 66 52'
         'L30 118Z', 0),
    fill('M44 58L51.6 44.6L66 52L52 77Z', BLACK, 0.22)], (RED,))
