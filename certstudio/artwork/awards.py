"""
certstudio/artwork/awards.py — award rosettes and medals on long ribbons, and the layered waves and folded
corners that stand beside them on a certificate (UPG-819).

In a medal slot 0 is the metal, slot 1 the ribbon, slot 2 its stripes. In a wave or a corner slot 0 is the
main colour, slot 1 the gold edge, slot 2 the soft shade behind.
"""
from ._geo import (GOLD, NAVY, art, at, cropped, ellipse, fill, flip, move, place, poly, rect, ring, star,
                   tf)
from ._motif import facets, foil, tail
from .seals import notched

ART = []
WHITE, BLACK, PALE = '#ffffff', '#000000', '#dfe5f0'


def add(key, name, words, cat, parts, colours, size=None):
    if not size:
        size, parts = cropped(parts, 0.5)
    ART.append(art(key, name, words, cat, size, parts, colours, places=1))


# ── Medals and rosettes ─────────────────────────────────────────────────────

light, dark = facets(80, 81, 5, 27, 10.8)


def garland(cx, cy, r, slot, length, count=7):
    """Two branches of plain leaves round a middle, open at the top."""
    leaf = (f'M0 0C{length * 0.3:.1f} {-length * 0.3:.1f} {length * 0.7:.1f} {-length * 0.26:.1f} {length} 0'
            f'C{length * 0.7:.1f} {length * 0.26:.1f} {length * 0.3:.1f} {length * 0.3:.1f} 0 0Z')
    half = ''
    for n in range(count):
        a, k = 104 + n * 144 / count, 1 - 0.04 * n
        half += place(leaf, *at(cx, cy, r, a), a + 90 - 34, k) + place(leaf, *at(cx, cy, r, a + 6), a + 90 + 30, k * 0.86)
    return fill(half + flip(half, x=cx), slot)


def striped(x, y, length, width, degrees, shade=0.0):
    """A ribbon's end with a stripe along each side."""
    whole, turned = tail(x, y, length, width, degrees), 0.62
    left = tail(x, y, length, width * turned, degrees, 0.35)
    inner = tail(x, y, length, width * (turned - 0.16), degrees, 0.35)
    return [fill(whole, 1), fill(left, 2), fill(inner, 1)] + ([fill(whole, BLACK, shade)] if shade else [])


add('rosette-award', 'Award rosette', 'gold navy ribbon tails star laurel winner badge premium', 'Seals and medals', [
    *striped(58, 118, 104, 38, 108, 0.24), *striped(102, 118, 104, 38, 72),
    fill(notched(80, 80, 36, 79, 71.5), 0), *foil(80, 80, 72), fill(ring(80, 80, 62, 60.6), BLACK, 0.28),
    fill(ellipse(80, 80, 56), 1), fill(ring(80, 80, 53, 51.8), 0), garland(80, 80, 41, 0, 14),
    fill(light + dark, 0), fill(light, WHITE, 0.32)], (GOLD, NAVY, '#e7cf8a'))

add('medal-long', 'Medal on a long ribbon', 'gold navy hanging neck winner award first prize', 'Seals and medals', [
    fill(poly([(26, 0), (94, 0), (94, 170), (60, 196), (26, 170)]), 1),
    fill(rect(33, 0, 5, 175.4) + rect(82, 0, 5, 175.4), 2), fill(rect(52, 0, 16, 196), 2, 0.28),
    fill(poly([(26, 152), (60, 178), (94, 152), (94, 170), (60, 196), (26, 170)]), BLACK, 0.2),
    fill(ring(60, 202, 10, 6), 0), fill(notched(60, 262, 40, 59.5, 55), 0), *foil(60, 262, 55),
    fill(ring(60, 262, 47, 45.4), BLACK, 0.3), fill(ellipse(60, 262, 40), 1), garland(60, 262, 29.5, 0, 10.4),
    fill(''.join(move(d, -20, 181) for d in facets(80, 81, 5, 17, 6.8)), 0)], (GOLD, NAVY, '#e7cf8a'))

add('medal-pair', 'Two medals', 'gold silver doubles team pair winners sport', 'Seals and medals', [
    part for x, slot in ((46, 2), (92, 0)) for part in (
        fill(poly([(x - 22, 0), (x - 6, 0), (x + 10, 52), (x - 2, 58)]), 1),
        fill(poly([(x + 2, 58), (x - 10, 52), (x + 6, 0), (x + 22, 0)]), 1),
        fill(poly([(x - 22, 0), (x - 6, 0), (x + 10, 52), (x - 2, 58)]), BLACK, 0.2),
        fill(ellipse(x, 88, 34), slot), fill(poly([at(x, 88, 33, a) for a in (200, 230, 20, 350)]), WHITE, 0.3),
        fill(poly([at(x, 88, 33, a) for a in (242, 254, 8, 356)]), WHITE, 0.3),
        fill(ring(x, 88, 28, 26.6), BLACK, 0.3), fill(poly(star(x, 89, 5, 17, 7)), 1))], (GOLD, NAVY, '#b3bac6'))


# ── Waves and corners, whole pages wide ─────────────────────────────────────

W, H = 842, 595


def corner(a, b, sag=0.0):
    """The upper left corner of a page, cut off by one soft S from the top edge to the left one."""
    return (f'M0 0L{a} 0C{a * 0.8:.1f} {b * (0.04 + sag):.1f} {a * 0.66:.1f} {b * 0.3:.1f} {a * 0.45:.1f} {b * 0.45:.1f}'
            f'C{a * 0.26:.1f} {b * 0.6:.1f} {a * 0.05:.1f} {b * 0.62:.1f} 0 {b}Z')


def arch(side, middle):
    """The head of a page, low at both sides and high in the middle."""
    return (f'M0 0L{W} 0L{W} {side}C{W * 0.8:.1f} {side} {W * 0.72:.1f} {middle} {W / 2} {middle}'
            f'C{W * 0.28:.1f} {middle} {W * 0.2:.1f} {side} 0 {side}Z')


def foot(d):
    return flip(d, y=H / 2)


def across(d):
    return tf(d, -1, 0, 0, -1, W, H)


add('bg-tide', 'Arched waves', 'wave waves gold navy head foot curve ribbon', 'Backgrounds', [
    fill(arch(150, 28) + foot(arch(60, 12)), 2), fill(arch(128, 24) + foot(arch(47, 8)), 1),
    fill(arch(116, 18) + foot(arch(40, 4)), 0)], (NAVY, GOLD, PALE), (W, H))
add('bg-sweep', 'Swept corners', 'wave corner swoosh gold navy two corners', 'Backgrounds', [
    fill(corner(560, 330) + across(corner(420, 250)), 2), fill(corner(486, 282) + across(corner(362, 210)), 1),
    fill(corner(468, 264) + across(corner(346, 196)), 0)], (NAVY, GOLD, PALE), (W, H))
add('corner-sweep', 'Swept corner', 'wave swoosh gold navy layered curve', 'Corners', [
    fill(corner(120, 120), 2), fill(corner(106, 106), 1), fill(corner(100, 100), 0)], (NAVY, GOLD, PALE), (120, 120))
add('corner-folded', 'Folded ribbon corner', 'ribbon fold gold navy band layered', 'Corners', [
    fill('M0 0L46 0L0 46Z', 2), fill('M60 0L98 0L0 98L0 60Z', 0), fill('M52 0L57 0L0 57L0 52Z', 1),
    fill('M101 0L106 0L0 106L0 101Z', 1), fill('M60 0L98 0L79 19L41 19Z M0 60L0 98L19 79L19 41Z', BLACK, 0.18)],
    (NAVY, GOLD, PALE), (120, 120))
add('corner-gem', 'Cut gem corner', 'triangle geometric gold navy facet polygon modern', 'Corners', [
    fill('M0 0L120 0L0 78Z', 2), fill('M0 0L96 0L0 104Z', 1), fill('M0 0L88 0L0 96Z', 0),
    fill('M0 0L88 0L30 26Z', WHITE, 0.14), fill('M0 0L30 26L0 96Z', BLACK, 0.2)], (NAVY, GOLD, PALE), (120, 120))
add('ribbon-sash', 'Sash across a corner', 'ribbon winner band diagonal corner award', 'Banners', [
    fill('M118 0L170 0L0 170L0 118Z', 0), fill('M110 0L114.2 0L0 114.2L0 110Z', 1),
    fill('M174 0L178.2 0L0 178.2L0 174Z', 1),
    fill('M118 0L170 0L150 20L98 20Z', BLACK, 0.12), fill('M0 118L0 170L20 150L20 98Z', BLACK, 0.12)],
    (NAVY, GOLD), (180, 180))
