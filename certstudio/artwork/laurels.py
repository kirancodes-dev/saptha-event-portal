"""certstudio/artwork/laurels.py — wreaths, branches and flowers (UPG-803)."""
import math

from ._geo import (GOLD, NAVY, around, art, at, band, bent, both, cropped, drop, ellipse, fill, leaf, line, move, petal,
                   place,
                   poly, star, taper)
from ._motif import beads, curl, lotus, lotus_lined, rose, sprig

ART = []
LEAF, ROSE = '#3f6b45', '#c25b6b'


def add(key, name, words, parts, colours=(GOLD, NAVY)):
    size, parts = cropped(parts, 0.5)
    ART.append(art(key, name, words, 'Laurels and flowers', size, parts, colours))


def branch(r, start, end):
    """The left stem of a wreath round 0, 0, from its foot up; angles from 90 (the foot) to 270 (the top)."""
    x, y = at(0, 0, r, start)
    bend = math.degrees(1 / r)
    return bent(x, y, start + 90, [(math.radians(end - start) * r, bend, bend)])


def wreath(r, count, length, wide, *, start=96, end=250, open_=34, shrink=0.3, stem=1.6, sides='lr', bend=0.1):
    """Both branches of a wreath."""
    left = branch(r, start, end)
    d = left.brush(taper(stem, stem * 0.35)) + sprig(left, 0.07, 0.95, count, length, wide, open_=open_, shrink=shrink,
                                                     sides=sides,
                                                    bend=bend)
    return both(d + place(leaf(length * (1 - shrink), wide * (1 - shrink)), *left.at(1)), 0)


# ── Wreaths ─────────────────────────────────────────────────────────────────

add('laurel-classic', 'Laurel wreath', 'award winner victory academic branch leaves', [
    fill(wreath(50, 13, 21, 8.4), 0)])
add('laurel-full', 'Full laurel wreath', 'award winner victory circle round leaves', [
    fill(wreath(50, 17, 20, 8, end=266, shrink=0.1), 0),
    fill(both(place(leaf(17, 7), 0, 50, 28) + '', 0) + ellipse(0, 50, 4.4), 1)])
add('laurel-slim', 'Slim laurel', 'award thin elegant minimal branch leaves', [
    fill(wreath(52, 12, 17, 4.6, open_=26, stem=1.2, end=238, bend=0.05), 0)])
left = branch(50, 98, 246)
add('laurel-berries', 'Laurel with berries', 'olive award branch leaves fruit', [
    fill(wreath(50, 10, 20, 8, sides='lr', end=246), 0),
    fill(both(beads([left.beside(t, o)[:2] for t in (0.18, 0.36, 0.54, 0.72) for o in (-10.5, 10.5)], 2.3), 0), 1)])
add('laurel-star', 'Laurel and stars', 'award winner champion sport first', [
    fill(wreath(50, 12, 21, 8.6, end=236), 0),
    fill(poly(star(0, -48, 5, 10, 4)) + both(poly(star(-20, -45, 5, 6.4, 2.6, -100)), 0), 1)])
add('laurel-ribbon', 'Laurel with ribbon', 'award winner bow tied academic', [
    fill(wreath(50, 13, 21, 8.4, start=100), 0),
    fill(both('M0 50C-10 40 -22 42 -21 50C-20 57 -9 57 0 50Z'
              'M-2 51C-8 58 -14 66 -20 72L-12 70.5L-9 77C-5 69 -1 60 1 52Z', 0), 1),
    fill(ellipse(0, 50.5, 4.6), 1), fill(ellipse(0, 50.5, 3), 0)])
olive = branch(50, 98, 248)
add('laurel-olive', 'Olive wreath', 'peace greek branch leaves nature', [
    line(both(olive.line(), 0), 0, 1.3),
    fill(both(sprig(olive, 0.05, 0.98, 21, 19, 5, sides='x', open_=40, shrink=0.25, bend=0.05), 0), 0),
    fill(both(''.join(place(drop(7.5, 4.6), *olive.beside(t, 0)[:2], olive.at(t)[2] + s * 70)
                      for t, s in ((0.2, 1), (0.42, -1), (0.63, 1), (0.82, -1))), 0), 1)], (LEAF, '#6b7b3a'))
wheat = branch(50, 98, 236)
add('laurel-wheat', 'Wheat wreath', 'harvest farm grain agriculture ears rural', [
    line(both(wheat.line(), 0), 0, 1.4),
    fill(both(sprig(wheat, 0.4, 0.97, 11, 14, 6, open_=24, shrink=0.25, bend=0) + place(leaf(14, 6), *wheat.at(1)), 0),
         0),
    line(both(''.join(place('M0 0L20 0', *wheat.at(t)[:2], wheat.at(t)[2] + s * 22) for t in (0.8, 0.88, 0.95)
                      for s in (1, -1)), 0), 0, 0.7),
    fill(both(place(leaf(30, 6, 0.2), *wheat.at(0.1)[:2], wheat.at(0.1)[2] - 30)
              + place(leaf(26, 6, -0.2), *wheat.at(0.2)[:2], wheat.at(0.2)[2] + 30), 0), 1)], (GOLD, LEAF))
add('laurel-dots', 'Dotted wreath', 'modern simple minimal round leaves', [
    fill(both(''.join(place(petal(12, 6.4, 0.3), *at(0, 0, 47, a), a + 122) for a in range(104, 262, 13)), 0), 0),
    fill(both(''.join(ellipse(*at(0, 0, 45, a), 1.6) for a in range(98, 266, 13)), 0), 1)])
fern = branch(48, 100, 262)
add('laurel-fern', 'Fern wreath', 'botanical green nature leaves circle', [
    fill(both(fern.brush(taper(1.5, 0.5)) + sprig(fern, 0.04, 0.98, 24, 14, 3.6, open_=52, shrink=0.45), 0), 0)],
    (LEAF,))

# ── Flower wreaths ──────────────────────────────────────────────────────────


add('wreath-flowers', 'Flower wreath', 'floral wedding spring round bloom', [
    fill(''.join(place(leaf(19, 8, 0.1), *at(0, 0, 45, a), a + 90 + s * 38) for a in range(0, 360, 20)
                 for s in (1, -1)), 0),
    *[p for i, (a, r) in enumerate(((90, 14), (62, 10), (118, 10), (-90, 11), (-66, 8), (-114, 8), (0, 9), (180, 9)))
      for p in rose(*at(0, 0, 46, a), r, 1, 2)]], (LEAF, ROSE, '#f6d9c4'))
add('wreath-half', 'Flower crescent', 'floral wedding spring half round bloom', [
    fill(both(branch(48, 90, 226).brush(taper(1.8, 0.5))
              + sprig(branch(48, 90, 226), 0.12, 0.98, 11, 20, 8, open_=36, shrink=0.45), 0), 0),
    *rose(0, 48, 15, 1, 2), *rose(-24, 42, 10, 1, 2), *rose(24, 42, 10, 1, 2),
    fill(both(beads([(-38, 36), (-12, 60), (-44, 26)], 2.4), 0), 1)], (LEAF, ROSE, '#f6d9c4'))
add('wreath-lotus', 'Lotus wreath', 'indian padma flower round traditional', [
    fill(around(move(petal(13, 9, 0), 45, 0), 20, 0, 0, 0), 0),
    fill(around(move(petal(8, 4, 0), 46, 0), 20, 0, 0, 0), 1),
    fill(band(0, 0, 45.5, 43.4, 0, 180) + band(0, 0, 45.5, 43.4, 180, 360), 1),
    fill(around(ellipse(40, 0, 1.4), 40, 0, 0), 0)])
add('wreath-marigold', 'Marigold garland', 'indian festival flowers mala diwali round', [
    fill(''.join(around(move(petal(8.4, 5, 1), *at(0, 0, 46, a)), 9, *at(0, 0, 46, a)) for a in range(0, 360, 20)), 0),
    fill(''.join(ellipse(*at(0, 0, 46, a), 4.6) for a in range(0, 360, 20)), 1),
    fill(''.join(place(leaf(11, 5), *at(0, 0, 53, a), a) for a in range(10, 370, 20)), 2)],
    ('#e8871e', '#c9560f', LEAF))

# ── Single branches and flowers ─────────────────────────────────────────────

b1 = bent(4, 60, -34, [(60, 0.1, 0.35), (60, 0.35, 0.5)])
add('branch-laurel', 'Laurel branch', 'leaves award nature twig', [
    fill(b1.brush(taper(2, 0.6)) + sprig(b1, 0.12, 0.95, 9, 23, 9, open_=36, shrink=0.35)
         + place(leaf(17, 7), *b1.at(1)), 0)])
add('branch-olive', 'Olive branch', 'leaves peace nature twig', [
    line(b1.line(), 0, 1.5), fill(sprig(b1, 0.1, 0.96, 13, 24, 6.4, sides='x', open_=38, shrink=0.35, bend=0.06), 0),
    fill(''.join(place(drop(10, 6), *b1.at(t)[:2], b1.at(t)[2] + s * 74)
                 for t, s in ((0.3, -1), (0.48, 1), (0.68, -1))), 1)],
    (LEAF, '#6b7b3a'))
b2 = bent(50, 128, -92, [(60, 0.3, 0.1), (62, 0.1, -0.3)])
add('branch-eucalyptus', 'Round leaf branch', 'eucalyptus leaves wedding botanical green', [
    line(b2.line(), 0, 1.4),
    fill(''.join(place(petal(20 - 9 * t, 19 - 9 * t, 0.9), *b2.at(t)[:2], b2.at(t)[2] + s * 58)
                 for t in (0.14, 0.27, 0.4, 0.53, 0.65, 0.77, 0.87)
                 for s in (1, -1)) + place(petal(10, 9, 0.9), *b2.at(1)), 0),
    line(''.join(place(f'M0 0L{(20 - 9 * t) * 0.7:.1f} 0', *b2.at(t)[:2], b2.at(t)[2] + s * 58)
                 for t in (0.14, 0.27, 0.4, 0.53, 0.65, 0.77, 0.87) for s in (1, -1)), '#ffffff', 0.6, 0.6)], (LEAF,))
b3 = bent(10, 100, -58, [(110, 0.05, 0.5)])
add('branch-palm', 'Palm leaf', 'tropical victory nature leaf green', [
    fill(b3.brush(taper(2.4, 0.5)) + sprig(b3, 0.14, 0.98, 17, 42, 6, open_=42, shrink=0.62, bend=0.08), 0)], (LEAF,))
add('flower-rose', 'Flower', 'floral bloom spring blossom', rose(0, 0, 40, 0, 1), (ROSE, '#f6d9c4'))
add('flower-daisy', 'Daisy', 'floral bloom spring white', [
    fill(around(petal(40, 15, 0.8), 14, 0, 0), 0), fill(around(petal(26, 8, 0.8), 14, 0, 0, 13), 0),
    fill(ellipse(0, 0, 11), 1),
    fill(beads([at(0, 0, 6, 45 * i) for i in range(8)], 1.3), 2)], ('#dfe4f2', GOLD, '#8a6a10'))
add('flower-lotus', 'Lotus', 'indian padma flower festival', lotus(0, 0, 60), ('#c2487a', '#f0b8cc'))
add('flower-lotus-gold', 'Golden lotus', 'indian padma flower festival', lotus_lined(0, 0, 60, width=1.6)
    + [line(both(curl(-4, 4, 176, 34, 6, 2, 380, way=1).line(), 0), 0, 1.6)])
add('flower-hibiscus', 'Hibiscus', 'indian tropical flower floral red', [
    fill(around(petal(42, 40, 1), 5, 0, 0, -90), 0), line(around('M8 0L32 -5M8 0L34 0M8 0L32 5', 5, 0, 0, -90), 1, 1.2),
    fill(ellipse(0, 0, 8), 1), line('M0 0C8 -8 18 -14 30 -34', 2, 3),
    fill(beads([(30, -34), (26, -36), (33, -30), (24, -31), (29, -28)], 2.4), 2)],
    ('#cf3b46', '#8e1f2c', GOLD))
stem = bent(40, 110, -96, [(76, 0.3, 0.2)])
add('flower-tulip', 'Tulip', 'floral spring bloom stem', [
    line(stem.line(), 1, 3), fill(place(leaf(56, 15, 0.1), 40, 108, -118) + place(leaf(48, 14, -0.1), 40, 108, -64), 1),
    fill(move('M0 0C-20 -2 -22 -22 -17 -40C-11 -36 -7 -31 -5 -26C-4 -34 -2 -40 0 -46C2 -40 4 -34 5 -26C7 -31 11 -36 17 '
              '-40C22 -22 20 -2 0 0Z',
              *stem.at(1)[:2]), 0)], (ROSE, LEAF))
add('leaf-peepal', 'Peepal leaf', 'indian sacred fig bodhi tree heart leaf', [
    fill('M40 14C32 2 14 2 6 16C-3 32 6 54 24 68C33 75 37 84 40 112C43 84 47 75 56 68C74 54 83 32 74 16'
         'C66 2 48 2 40 14Z', 0),
    line('M40 -8L40 92M40 26L20 14M40 26L60 14M40 42L10 32M40 42L70 32M40 58L18 52M40 58L62 52', 1, 1.6),
    line('M40 -8L40 14', 0, 2.6)], (LEAF, '#dfe9c8'))
