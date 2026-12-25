"""certstudio/artwork/badges.py — shields, badges, trophies and podiums (UPG-803)."""
import math

from ._geo import (GOLD, NAVY, art, at, bent, both, cropped, ellipse, fill, line, move, place,
                   poly, rect,
                   regular, ring, rounded, scallops, star, taper, turn)
from ._motif import facets, sprig

ART = []
WHITE, BLACK, RED = '#ffffff', '#000000', '#b3262c'


def add(key, name, words, parts, colours=(NAVY, GOLD), cat='Badges'):
    size, parts = cropped(parts, 0.5)
    ART.append(art(key, name, words, cat, size, parts, colours))


def shield(cx, y, w, h, kind='classic'):
    """An empty shield, w wide and h high."""
    a, b = w / 2, h
    d = {'classic': f'M{-a} 0L{a} 0L{a} {b * .5}C{a} {b * .74} {a * .5} {b * .9} 0 {b}C{-a * .5} {b * .9} {-a} '
                    f'{b * .74} {-a} {b * .5}Z',
         'crown': f'M0 0C{a * .3} {b * .09} {a * .7} {b * .09} {a} {b * .05}L{a} {b * .52}C{a} {b * .76} {a * .5} '
                  f'{b * .9} 0 {b}'
                  f'C{-a * .5} {b * .9} {-a} {b * .76} {-a} {b * .52}L{-a} {b * .05}C{-a * .7} {b * .09} {-a * .3} '
                  f'{b * .09} 0 0Z',
         'cut': f'M{-a * .72} 0L{a * .72} 0L{a} {b * .14}L{a} {b * .62}L0 {b}L{-a} {b * .62}L{-a} {b * .14}Z'}[kind]
    return move(d, cx, y)


def branch(cx, cy, r, start, end, count, length, wide):
    x, y = at(cx, cy, r, start)
    bend = math.degrees(1 / r)
    stem = bent(x, y, start + 90, [(math.radians(end - start) * r, bend, bend)])
    return both(stem.brush(taper(1.6, 0.5)) + sprig(stem, 0.08, 0.96, count, length, wide, open_=34, shrink=0.3), cx)


# ── Shields ─────────────────────────────────────────────────────────────────

light, dark = facets(50, 50, 5, 25, 10)
add('shield-star', 'Star shield', 'crest award sport club', [
    fill(shield(50, 0, 96, 116), 1), fill(shield(50, 4.4, 87, 107), 0), line(shield(50, 9, 78, 97), 1, 1.2),
    fill(light + dark, 1),
    fill(light, WHITE, 0.3)])
add('shield-chevrons', 'Chevron shield', 'crest sport ncc rank stripes', [
    fill(shield(50, 0, 96, 116, 'crown'), 0), line(shield(50, 5, 86, 106, 'crown'), 1, 1.8),
    fill(''.join(poly([(18, y + 16), (50, y), (82, y + 16), (82, y + 26), (50, y + 10), (18, y + 26)])
                 for y in (44, 60)), 1),
    fill(poly(star(50, 28, 5, 11, 4.4)), 1)])
add('shield-book', 'Book shield', 'crest school college academic university study', [
    fill(shield(50, 0, 96, 116, 'crown'), 1), fill(shield(50, 5, 87, 106, 'crown'), 0),
    fill(both('M49 44C40 37 28 36 19 38L19 68C28 66 40 67 49 73Z', 50), 1),
    line(both('M44 47.6C37 44 30 43.2 24 44M44 54.6C37 51 30 50.2 24 51M44 61.6C37 58 30 57.2 24 58', 50), 0, 1.6),
    fill(poly(star(50, 24, 5, 8.4, 3.4)) + both(poly(star(32, 25, 5, 5, 2)), 50), 1),
    fill(both('M50 86C44 84 38 81 34 77L34 80C38 84 44 87 50 89Z', 50), 1)])
add('shield-quarters', 'Quartered shield', 'crest heraldic royal classic', [
    fill(shield(50, 0, 96, 116), 1), fill(shield(50, 4, 88, 108), 0),
    fill('M50 4L94 4L94 58L50 58Z' + 'M50 58L6 58C6 84 28 101 50 112Z', 1, 0.9), line(shield(50, 4, 88, 108), 1, 2.4),
    fill(poly(star(28, 32, 5, 12, 5)) + ring(72, 78, 10, 6), 1),
    fill(poly(star(72, 32, 5, 12, 5)) + ring(30, 78, 10, 6), 0)])
add('shield-cut', 'Angular shield', 'modern esport gaming tech sport', [
    fill(shield(50, 0, 96, 112, 'cut'), 0), fill(shield(50, 5, 86, 101, 'cut'), 1),
    fill(shield(50, 8, 80, 94, 'cut'), 0),
    fill(poly([(30, 34), (50, 24), (70, 34), (70, 46), (50, 36), (30, 46)])
         + poly([(30, 54), (50, 44), (70, 54), (70, 66), (50, 56), (30, 66)])
         + poly([(38, 78), (50, 64), (62, 78), (50, 88)]), 1)])
add('shield-check', 'Shield with tick', 'secure approved safe cyber verified', [
    fill(shield(50, 0, 92, 112, 'crown'), 0), fill('M50 0C36 5.6 18 5.6 4 5.6L4 58C4 85 27 101 50 112Z', WHITE, 0.14),
    line(poly([(30, 56), (45, 71), (72, 40)], False), 1, 9)])

# ── Badges ──────────────────────────────────────────────────────────────────

BAND = poly([(-12, 70), (20, 70), (20, 94), (-12, 94), (-4, 82)])
add('badge-ribbon', 'Round badge with ribbon', 'award title empty words stamp', [
    fill(scallops(60, 60, 28, 58), 0), fill(ring(60, 60, 51, 49.4) + ring(60, 60, 46.5, 45.8), 1),
    fill(poly(star(60, 40, 5, 15, 6)), 1),
    fill(both(poly(star(36, 48, 5, 7, 2.8)), 60), 1), fill(both(BAND, 60), 1), fill(both(BAND, 60), BLACK, 0.24),
    fill(both(poly([(6, 88), (20, 88), (20, 94)]), 60), 1),
    fill(both(poly([(6, 88), (20, 88), (20, 94)]), 60), BLACK, 0.55),
    fill(rect(6, 64, 108, 24), 1), fill(rect(6, 66.6, 108, 0.8) + rect(6, 84.6, 108, 0.8), 0)])
add('badge-laurel', 'Laurel badge', 'award winner first academic', [
    fill(ellipse(60, 60, 40), 0), fill(ring(60, 60, 37, 35.8), 1), fill(branch(60, 60, 50, 100, 248, 11, 17, 7), 1),
    fill(poly(star(60, 61, 5, 22, 9)), 1)])
add('badge-burst', 'Burst badge', 'new special sale star modern', [
    fill(poly(star(60, 60, 20, 59, 50)), 0), fill(ring(60, 60, 45, 43.6), 1),
    fill(poly(star(60, 61.6, 5, 28, 11.6)), 1)])
add('badge-hexagon', 'Hexagon badge', 'technology code developer hackathon modern', [
    fill(rounded(regular(60, 60, 6, 60), 8), 1), fill(rounded(regular(60, 60, 6, 54), 7), 0),
    line(both(poly([(44, 44), (28, 60), (44, 76)], False), 60), 1, 6), line('M67 38L53 82', 1, 6)])
teeth = ''.join(turn(rounded([(51, 0), (69, 0), (72, 14), (48, 14)], [3, 3, 0, 0]), 36 * i, 60, 60) for i in range(10))
add('badge-gear', 'Gear badge', 'engineering workshop machine technology', [
    fill(teeth + ellipse(60, 60, 49), 0), fill(ellipse(60, 60, 37), 1), fill(ellipse(60, 60, 33.4), 0),
    fill('M52 78L68 78L66 84L54 84Z' 'M60 32C48 32 41 41 41 51C41 59 46 64 49 68L52 75L68 75L71 68C74 64 79 59 79 '
                                     '51C79 41 72 32 60 32Z', 1),
    line('M54 74L54 60L49 54M66 74L66 60L71 54M54 60L66 60', 0, 2)])
add('badge-wings', 'Winged star', 'pilot air ncc hero sport', [
    fill(''.join(both(place(f'M0 0L{n} -{n * .3:.1f}C{n + 6} -{n * .22:.1f} {n + 4} {5 - n * .12:.1f} {n - 4} '
                            f'{7 - n * .1:.1f}L0 9Z', 66, y), 60)
                 for n, y in ((78, 42), (64, 53), (48, 64))), 0),
    fill(ellipse(60, 56, 25), 0), fill(ellipse(60, 56, 22), 1), fill(poly(star(60, 57, 5, 17, 7)), 0)])
add('badge-crown', 'Crown', 'king queen royal winner champion', [
    fill('M10 78L2 26L32 48L55 10L78 48L108 26L100 78Z', 1), fill(rect(10, 82, 90, 11, 2), 1),
    fill(ellipse(2, 22, 6) + ellipse(55, 6, 7) + ellipse(108, 22, 6), 1),
    fill('M55 10L78 48L108 26L100 78L55 78Z', BLACK, 0.1), fill(poly([(55, 48), (63, 58), (55, 68), (47, 58)])
                                                               + both(ellipse(30, 62, 4), 55), 0)])

# ── Trophies ────────────────────────────────────────────────────────────────

CUP = 'M24 6L96 6C96 40 88 64 66 72L66 86L54 86L54 72C32 64 24 40 24 6Z'
HANDLE = 'M25 16L4 16C2 42 14 58 38 60L35 52C20 50 12 40 12 24L26 24Z'
BASE = 'M42 98C42 90 48 86 54 84L66 84C72 86 78 90 78 98Z'
add('trophy-cup', 'Trophy cup', 'award winner first champion gold prize', [
    fill(both(HANDLE, 60), 0), fill(both(HANDLE, 60), BLACK, 0.16), fill(CUP, 0),
    fill('M34 12L44 12C44 38 48 54 54 64C40 56 34 38 34 12Z', WHITE, 0.35),
    fill('M96 6C96 40 88 64 66 72L66 86L60 86L60 6Z', BLACK, 0.1), fill(rect(20, 0, 80, 9, 3) + BASE, 0),
    fill(rect(34, 98, 52, 18, 2), 1),
    fill(rect(44, 103, 32, 8, 1), 0)], (GOLD, NAVY), 'Trophies')
add('trophy-star', 'Star trophy cup', 'award winner champion prize', [
    fill(both(HANDLE, 60), 0), fill(both(HANDLE, 60), BLACK, 0.16), fill(CUP, 0),
    fill('M96 6C96 40 88 64 66 72L66 86L60 86L60 6Z', BLACK, 0.1),
    fill(rect(20, 0, 80, 9, 3) + BASE, 0), fill(poly(star(60, 36, 5, 17, 7)), 1), fill(rect(34, 98, 52, 18, 2), 1)],
    (GOLD, NAVY), 'Trophies')
add('trophy-slim', 'Slim cup', 'award winner elegant tall prize', [
    fill('M20 0L80 0C82 30 74 54 54 62L54 88C56 98 66 102 74 104L26 104C34 102 44 98 46 88L46 62C26 54 18 30 20 0Z', 0),
    fill('M50 0L80 0C82 30 74 54 54 62L54 88C56 98 66 102 74 104L50 104Z', BLACK, 0.12),
    fill('M27 5L35 5C35 28 38 42 45 52C32 46 26 28 27 5Z', WHITE, 0.4),
    line(both('M21 10C6 4 -2 14 4 26C8 34 18 38 26 42', 50), 0, 4), fill(rect(20, 104, 60, 14, 2), 1),
    fill(ellipse(50, 74, 7, 3.4), 0)],
    (GOLD, NAVY), 'Trophies')
light, dark = facets(50, 40, 5, 42, 17)
add('trophy-statue', 'Star on a stand', 'award film drama prize statue', [
    fill('M44 66L56 66L60 100L40 100Z', 0), fill('M50 66L56 66L60 100L50 100Z', BLACK, 0.14), fill(light + dark, 0),
    fill(light, WHITE, 0.35),
    fill(dark, BLACK, 0.1), fill(poly([(30, 100), (70, 100), (74, 108), (26, 108)]), 0),
    fill(rect(18, 108, 64, 18, 2), 1)], (GOLD, NAVY), 'Trophies')
add('trophy-crystal', 'Crystal award', 'glass modern corporate prize plaque', [
    fill(poly([(50, 0), (84, 22), (74, 100), (26, 100), (16, 22)]), 0),
    fill(poly([(50, 0), (84, 22), (74, 100), (50, 100)]), BLACK, 0.12),
    fill(poly([(50, 0), (16, 22), (50, 34)]), WHITE, 0.5), fill(poly([(50, 0), (84, 22), (50, 34)]), WHITE, 0.25),
    fill(poly([(16, 22), (50, 34), (32, 100), (26, 100)]), WHITE, 0.22), fill(poly(star(50, 62, 5, 14, 5.8)), 1),
    fill(rect(14, 100, 72, 14, 2), 1)], ('#9cc3dd', NAVY), 'Trophies')
add('trophy-shield', 'Shield on a stand', 'award sport rolling prize wood', [
    fill(poly([(24, 104), (76, 104), (86, 118), (14, 118)]), 1), fill(shield(50, 0, 92, 108), 1),
    fill(shield(50, 7, 76, 90), 0),
    fill('M50 7L88 7L88 52C88 73.6 69 88 50 97Z', BLACK, 0.12), line(shield(50, 12, 66, 78), 1, 1.2),
    fill(poly(star(50, 47, 5, 20, 8.4)), 1)],
    (GOLD, '#5a3420'), 'Trophies')
podium = [(0, 46, 44, 40), (44, 22, 44, 64), (88, 58, 44, 28)]
add('trophy-podium', 'Winners podium', 'first second third places winners sport stand', [
    fill(''.join(rect(x, y, w, h) for x, y, w, h in podium), 0),
    fill(rect(0, 46, 44, 5) + rect(44, 22, 44, 5) + rect(88, 58, 44, 5), 1),
    fill(rect(0, 46, 44, 40) + rect(88, 58, 44, 28), BLACK, 0.16), fill(poly(star(66, 10, 5, 11, 4.6)), 1),
    fill(place('M-1 -16L5.5 -16L5.5 11L10 11L10 16L-9 16L-9 11L-1 11L-1 -8.5L-7.5 -5.6L-9.4 -10.4Z', 66, 54, 0, 0.9),
         1)], cat='Trophies')
add('trophy-laurel', 'Trophy with laurel', 'award winner champion wreath gold', [
    fill(branch(60, 62, 56, 104, 240, 11, 18, 7.4), 1), fill(both(place(HANDLE, 24, 30, 0, 0.6), 60), 0),
    fill(place(CUP, 24, 30, 0, 0.6) + place(rect(20, 0, 80, 9, 3) + BASE, 24, 30, 0, 0.6), 0),
    fill(place('M96 6C96 40 88 64 66 72L66 86L60 86L60 6Z', 24, 30, 0, 0.6), BLACK, 0.1),
    fill(rect(45, 88.8, 30, 9, 1.4), 1),
    fill(poly(star(60, 52, 5, 9, 3.7)), 1)], (GOLD, NAVY), 'Trophies')
