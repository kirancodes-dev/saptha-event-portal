"""
certstudio/artwork/patterns.py — tiles for patterns and backgrounds (UPG-803).

A tile joins with itself on all four sides. Whatever crosses one side is
drawn again at the opposite one, and everything is cut at the tile's edge.
"""
import math

from ._geo import (GOLD, NAVY, around, art, at, clipped, dots, ellipse, fill, leaf, line, move, petal, place, poly,
                   regular, star, trace, wave)

ART = []


def add(key, name, words, size, parts, colours=(NAVY,)):
    size = size if isinstance(size, tuple) else (size, size)
    ART.append(art(key, name, words + ' pattern seamless texture background', 'Patterns', size, parts, colours))


# ── Dots and lines ──────────────────────────────────────────────────────────

add('pattern-dots', 'Dot pattern', 'round points simple', 12, [dots([(3, 3), (9, 9)], 0, 1.1)])
add('pattern-dots-two', 'Two-colour dots', 'round points party', 24, [
    dots([(4, 4), (16, 16)], 0, 1.8), dots([(16, 4), (4, 16)], 1, 1.8),
    dots([(10, 10), (22, 10), (10, 22), (22, 22)], 0, 0.7)], (NAVY, GOLD))
add('pattern-grid', 'Squared paper', 'grid lines notebook graph', 20,
    [fill('M0 0L20 0L20 0.6L0.6 0.6L0.6 20L0 20Z', 0)])
add('pattern-graph', 'Graph paper', 'grid lines science engineering', 50, [
    fill('M0 0L50 0L50 1L1 1L1 50L0 50Z'
         + ''.join(poly([(1, y), (50, y), (50, y + 0.4), (1, y + 0.4)]) for y in (10, 20, 30, 40))
         + ''.join(poly([(x, 1), (x + 0.4, 1), (x + 0.4, 50), (x, 50)]) for x in (10, 20, 30, 40)), 0)])
add('pattern-stripes', 'Slanted lines', 'diagonal stripes hatch', 10, [
    fill('M-0.2 9.2L-0.2 10.2L1 10L10.2 0.8L10.2 -0.2L9 0ZM0 0L1 0L0 1ZM10 10L9 10L10 9Z', 0)])
add('pattern-diamonds', 'Diamond lines', 'lattice cross quilt', (16, 24), [
    fill('M0 0L0.8 0L8 10.8L15.2 0L16 0L16 1.2L8.8 12L16 22.8L16 24L15.2 24L8 13.2L0.8 24L0 24L0 22.8L7.2 12L0 1.2Z',
         0)])
add('pattern-plus', 'Small crosses', 'plus medical simple', 20, [
    fill(''.join(move('M-2.4 -0.6L-0.6 -0.6L-0.6 -2.4L0.6 -2.4L0.6 -0.6L2.4 -0.6L2.4 0.6L0.6 0.6L0.6 2.4L-0.6 2.4L-0.6 '
                      '0.6L-2.4 0.6Z', x, y)
                 for x, y in ((5, 5), (15, 15))), 0)])
add('pattern-chevrons', 'Chevron pattern', 'zigzag arrows bold', (24, 14), [
    fill('M-0.2 7.12L12 0L24.2 7.12L24.2 11.12L12 4L-0.2 11.12Z', 0)])
add('pattern-weave', 'Woven', 'basket texture cloth', 24, [
    fill(''.join(poly([(x, y), (x + 12, y), (x + 12, y + 1), (x, y + 1)])
                 for x, y in ((0, 2), (0, 5.5), (0, 9), (12, 14), (12, 17.5), (12, 21)))
         + ''.join(poly([(x, y), (x + 1, y), (x + 1, y + 12), (x, y + 12)])
                   for x, y in ((14, 0), (17.5, 0), (21, 0), (2, 12), (5.5, 12), (9, 12))), 0)])

# ── Geometry ────────────────────────────────────────────────────────────────

S3 = math.sqrt(3)
add('pattern-hexagons', 'Honeycomb', 'hexagon tech science bee', (3 * 10, S3 * 10), [
    line(f'M0 {S3 * 5:.3f}L5 {S3 * 5:.3f}L10 0M5 {S3 * 5:.3f}L10 {S3 * 10:.3f}M10 0L20 0M10 {S3 * 10:.3f}L20 '
         f'{S3 * 10:.3f}'
         f'M20 0L25 {S3 * 5:.3f}L20 {S3 * 10:.3f}M25 {S3 * 5:.3f}L30 {S3 * 5:.3f}', 0, 0.8, cap='b')])
add('pattern-cubes', 'Cubes', 'isometric blocks three dimensional', (S3 * 10, 30), [
    fill(''.join(clipped([(x, y), (x + S3 * 5, y + 5), (x + S3 * 5, y + 15), (x, y + 10)], 0, 0, S3 * 10, 30)
                 for x, y in ((0, 5), (S3 * 5, 20), (S3 * 5, -10))), 0, 0.9),
    fill(''.join(clipped([(x, y), (x + S3 * 5, y - 5), (x + S3 * 5, y + 5), (x, y + 10)], 0, 0, S3 * 10, 30)
                 for x, y in ((S3 * 5, 10), (0, 25), (0, -5))), 0, 0.45)])
add('pattern-triangles', 'Triangle pattern', 'geometric modern', (20, 34), [
    fill(poly([(0, 17), (10, 0), (20, 17)]) + poly([(0, 17), (0, 34), (10, 34)]) + poly([(20, 17), (20, 34), (10, 34)]),
         0)])
add('pattern-steps', 'Greek steps', 'key maze meander', 20, [
    fill('M0 0L20 0L20 14L6 14L6 6L12 6L12 8L8 8L8 12L18 12L18 2L2 2L2 20L0 20Z', 0)])
add('pattern-scales', 'Fans', 'scales waves shells japanese art deco', (24, 24), [
    line(''.join(trace(lambda t, r=r: at(12, 12, r, 180 + 180 * t), 0, 1, 24) for r in (11.6, 8, 4.4))
         + ''.join(trace(lambda t, x=x, a=a, r=r: at(x, 24, r, a + 90 * t), 0, 1, 16) for x, a in ((0, 270), (24, 180))
                   for r in (11.6, 8, 4.4)), 0,
         0.7, cap='b')])
add('pattern-circles', 'Linked circles', 'rings overlap geometric', 20, [
    line(ellipse(10, 10, 10) + ''.join(trace(lambda t, x=x, y=y, a=a: at(x, y, 10, a + 90 * t), 0, 1, 24)
                                      for x, y, a in ((0, 0, 0), (20, 0, 90), (20, 20, 180), (0, 20, 270))), 0, 0.7,
                                      cap='b')])
add('pattern-waves', 'Wave pattern', 'water sea lines soft', (30, 10), [
    line(trace(lambda t: (30 * t, 5 + 2.6 * math.sin(2 * math.pi * t))), 0, 0.8, cap='b')])
add('pattern-deco', 'Deco sunrise', 'art deco fan rays luxury', (40, 20), [
    line(''.join('M20 20L{:.2f} {:.2f}'.format(*at(20, 20, 20, a)) for a in range(200, 341, 20)) + 'M0 20L40 20', 0,
         0.7, cap='b'),
    line(trace(lambda t: at(20, 20, 19.6, 180 + 180 * t), 0, 1, 40)
         + trace(lambda t: at(20, 20, 7, 180 + 180 * t), 0, 1, 30), 1, 0.9, cap='b')],
    (NAVY, GOLD))

# ── Leaves, stars and small things ──────────────────────────────────────────

add('pattern-stars', 'Star pattern', 'night award spark', 40, [
    fill(poly(star(10, 10, 5, 4.4, 1.8)) + poly(star(30, 30, 5, 4.4, 1.8)), 0), dots([(30, 10), (10, 30)], 0, 0.9)])
add('pattern-sparks', 'Sparks', 'stars twinkle luxury', 36, [
    fill(''.join(place('M0 -5C0.6 -1.2 1.2 -0.6 5 0C1.2 0.6 0.6 1.2 0 5C-0.6 1.2 -1.2 0.6 -5 0'
                       'C-1.2 -0.6 -0.6 -1.2 0 -5Z', x, y, 0, s)
                 for x, y, s in ((9, 9, 1), (27, 27, 1), (27, 9, 0.45), (9, 27, 0.45))), 0)])
add('pattern-leaves', 'Leaves', 'nature green sprig floral', (40, 44), [
    fill(''.join(place(leaf(12, 5.4), x, y, a) for x, y in ((11, 17), (29, 37)) for a in (-90, -35, -145)), 0),
    line('M11 17L11 23M29 37L29 43', 0, 0.9)])
add('pattern-flowers', 'Little flowers', 'floral daisy cotton print', 36, [
    fill(''.join(move(around(place(petal(5, 3.4), 0, 0, 90), 5, 0, 0), x, y) for x, y in ((9, 9), (27, 27))), 0),
    dots([(9, 9), (27, 27)], 1, 1.3), dots([(27, 9), (9, 27)], 0, 0.9)], (NAVY, GOLD))
add('pattern-triangles-small', 'Scattered triangles', 'confetti party modern', 48, [
    fill(''.join(place(poly(regular(0, 0, 3, 3.2)), x, y, a)
                 for x, y, a in ((8, 10, 0), (30, 8, 40), (20, 26, 75), (42, 28, 15), (10, 42, 100),
                     (34, 42, 60))), 0)])
add('pattern-notes', 'Music notes', 'song concert sound', 44, [
    fill(''.join(move('M6 0L14 -2L14 9.6A3 2.4 0 1 1 12.6 7.6L12.6 1.6L7.4 2.9L7.4 11.4A3 2.4 0 1 1 6 9.4Z', x, y)
                 for x, y in ((3, 7), (25, 29))), 0)])
add('pattern-code', 'Code signs', 'tech hackathon programming brackets', 48, [
    line('M10 6L5 11L10 16M18 6L23 11L18 16M34 30L29 35L34 40M42 30L47 35L42 40', 0, 1.1),
    line('M15.6 5L12.4 17M39.6 29L36.4 41', 0, 1.1),
    dots([(38, 8), (38, 14), (12, 32), (12, 38)], 0, 0.9)])
add('pattern-circuit', 'Circuit', 'tech electronics chip board', 60, [
    line('M0 12L18 12L28 22L28 38L38 48L60 48M0 48L10 48L16 42M42 12L60 12M42 12L34 4L34 0M34 60L34 56M48 30L60 30M0 '
         '30L12 30', 0, 0.8, cap='b'),
    dots([(16, 42), (48, 30), (12, 30), (42, 12), (34, 56)], 0, 2)])
add('pattern-molecules', 'Molecules', 'science chemistry pharmacy lab', (60, 52), [
    line(poly(regular(18, 16, 6, 9)) + poly(regular(48, 42, 6, 9))
         + 'M25.8 11.5L34 7M18 25L18 34M40.2 37.5L32 33M48 33L48 24', 0, 0.8, cap='b'),
    dots([(35, 6.4), (18, 35), (31, 32.4), (48, 23)], 0, 1.7)])
add('pattern-formulas', 'Sums and signs', 'mathematics school plus minus study', 48, [
    line('M8 5L8 13M4 9L12 9M28 9L36 9M5.2 30.2L10.8 35.8M10.8 30.2L5.2 35.8M28 31L36 31M28 35L36 35', 0, 1),
    dots([(20, 22), (44, 22), (20, 44), (44, 44)], 0, 0.9)])

# ── Indian patterns ─────────────────────────────────────────────────────────

add('pattern-jaali', 'Jaali', 'indian lattice screen stone window star', 40, [
    line(poly(star(20, 20, 8, 12, 8.6)), 0, 1.2, cap='b'),
    line('M20 8L20 0M20 32L20 40M8 20L0 20M32 20L40 20M28.5 11.5L40 0M11.5 11.5L0 0M28.5 28.5L40 40M11.5 28.5L0 40', 0,
         1.2, cap='b')])
add('pattern-jaali-round', 'Flower jaali', 'indian lattice screen petals', 30, [
    fill(''.join(place(petal(19, 7), x, y, a)
                 for x, y, a in ((0.6, 0.6, 45), (29.4, 0.6, 135), (29.4, 29.4, 225), (0.6, 29.4, 315))), 0),
    line(ellipse(15, 15, 14.6), 0, 0.8), dots([(15, 5), (5, 15), (25, 15), (15, 25)], 0, 1)])
add('pattern-kolam', 'Kolam', 'indian rangoli dots loops south', 40, [
    line(''.join(wave(20, 20, lambda a, first=first: 13.4 + 5.8 * math.cos(math.radians(4 * (a + first))))
                 for first in (0, 45)), 0, 0.9),
    dots([(20, 20)] + [at(20, 20, 15.4, 45 * k) for k in range(8)], 0, 0.9),
    fill('M0 0L3 0L0 3ZM40 0L40 3L37 0ZM40 40L37 40L40 37ZM0 40L0 37L3 40Z', 0)])
PAISLEY = 'M0 8C-7 8 -9 1 -5 -4C-2 -8 4 -9 6 -14C10 -6 9 8 0 8Z'
add('pattern-paisley', 'Paisley', 'indian mango ambi textile sari', 44, [
    line(place(PAISLEY, 12, 14, 0) + place(PAISLEY, 34, 36, 0), 0, 0.9),
    fill(place(PAISLEY, 12, 15, 0, 0.5) + place(PAISLEY, 34, 37, 0, 0.5), 0),
    dots([(34, 12), (12, 34)], 0, 1.4),
    dots([(at(34, 12, 4, 60 * k)) for k in range(6)] + [(at(12, 34, 4, 60 * k)) for k in range(6)], 0, 0.8)])
add('pattern-buti', 'Buti', 'indian small motif sari flower textile block print', 40, [
    fill(''.join(place(petal(9, 4.6), x, y, a) for x, y in ((10, 14), (30, 34)) for a in (-90, -45, -135)) +
         ''.join(place(leaf(6, 2.6), x, y + 1, a) for x, y in ((10, 14), (30, 34)) for a in (20, 160)), 0),
    line('M10 14L10 19M30 34L30 39', 0, 0.9), dots([(30, 12), (10, 32)], 0, 0.9)])
add('pattern-ikat', 'Ikat', 'indian pochampally weave diamond textile', (32, 40), [
    fill(''.join(poly([(16, 20 - 16 * s), (16 + 12 * s, 20), (16, 20 + 16 * s), (16 - 12 * s, 20)])
                 for s in (1, 0.72, 0.44, 0.18)), 0, e=True),
    fill(poly([(0, 0), (4, 0), (0, 5.4)]) + poly([(32, 0), (32, 5.4), (28, 0)]) + poly([(0, 40), (0, 34.6), (4, 40)])
         + poly([(32, 40), (28, 40), (32, 34.6)]), 0)])
add('pattern-temple', 'Temple border rows', 'indian gopuram zari sari triangle rows', (16, 24), [
    fill('M-0.2 18L3 18L3 14L5.6 14L5.6 10L8 5L10.4 10L10.4 14L13 14L13 18L16.2 18L16.2 20L-0.2 20Z', 0),
    dots([(8, 2)], 0, 0.8)])
