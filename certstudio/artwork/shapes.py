"""
certstudio/artwork/shapes.py — the plain shapes of the studio (UPG-803).

One path each in a 100 × 100 box, for a fill, a line or a photo's outline.
`ar` is the width / height a shape looks right at when it isn't square; it
fills the whole box, so it can be stretched to any size.
"""
import math
import random

from ._geo import (along, arc, around, at, band, bent, both, ellipse, fit, flip, into, leaf, move, petal, place, poly,
                   rect, regular, ring, rounded, scallops, shape, star, swell, trace, turn, wave)

SHAPES = []


def add(key, name, words, cat, d, *, ar=None, e=False, fill=True, keep=True):
    """fill: the drawing is moved to touch the box; keep: with its own proportions."""
    if fill:
        d = into(d, keep=keep)
    entry = shape(key, name, words, cat, d, e)
    if ar:
        entry['ar'] = ar
    SHAPES.append(entry)


# ── Basic ───────────────────────────────────────────────────────────────────

add('rounded', 'Rounded square', 'box round corners card', 'Basic', rect(0, 0, 100, 100, 14))
add('squircle', 'Soft square', 'box app icon squircle photo', 'Basic', wave(50, 50, lambda t: 50 / (
    abs(math.cos(math.radians(t))) ** 4 + abs(math.sin(math.radians(t))) ** 4) ** 0.25))
add('pill', 'Pill', 'capsule button label round', 'Basic', arc(
    17, 50, 17, 90, 270, 50) + arc(83, 50, 17, -90, 90, 50, join='L') + 'Z', ar=3, keep=False)
add('triangle', 'Triangle', 'three sides up', 'Basic', poly([(50, 0), (100, 86.6), (0, 86.6)]), keep=False, ar=1.15)
add('triangle-soft', 'Rounded triangle', 'three sides soft', 'Basic', rounded(regular(50, 50, 3, 50), 12))
add('triangle-right', 'Corner triangle', 'right angle half square corner', 'Basic', poly([(0, 0), (100, 0), (0, 100)]))
add('diamond', 'Diamond', 'rhombus square turned', 'Basic', poly(regular(50, 50, 4, 50)))
add('diamond-soft', 'Rounded diamond', 'rhombus soft', 'Basic', rounded(regular(50, 50, 4, 50), 9))
add('slant', 'Slanted box', 'parallelogram sport speed', 'Basic', poly([(22, 0), (100, 0), (78, 100), (0, 100)]),
    ar=2.4)
add('slant-back', 'Box slanted back', 'parallelogram leaning rhomboid', 'Basic',
    poly([(0, 0), (78, 0), (100, 100), (22, 100)]), ar=2.4)
add('trapezoid', 'Trapezoid', 'tab base', 'Basic', poly([(20, 0), (80, 0), (100, 100), (0, 100)]), ar=2)
add('half-circle', 'Half circle', 'semicircle dome', 'Basic', arc(50, 50, 50, 180, 360) + 'Z', keep=False, ar=2)
add('quarter-circle', 'Quarter circle', 'corner round', 'Basic', arc(0, 0, 100, 0, 90) + 'L0 0Z')
add('ring', 'Ring', 'circle hole round', 'Basic', ring(50, 50, 50, 38))
add('ring-thin', 'Thin ring', 'circle line round', 'Basic', ring(50, 50, 50, 45.5))
add('pie', 'Three quarters', 'pie chart circle', 'Basic', arc(50, 50, 50, 0, 270) + 'L50 50Z', fill=False)
add('crescent', 'Crescent', 'moon night', 'Basic', arc(50, 50, 50, 300, 60) + arc(
    69.4, 50, 43.7, 97.8, 262.2, join='L') + 'Z')
add('plus', 'Plus', 'cross add medical first aid', 'Basic', rounded(
    [(34, 0), (66, 0), (66, 34), (100, 34), (100, 66), (66, 66), (66, 100), (34, 100), (34, 66), (0, 66), (0, 34),
     (34, 34)], [5, 5, 0] * 4))
add('cut-corners', 'Cut corners', 'octagon box plaque', 'Basic', poly(
    [(16, 0), (84, 0), (100, 16), (100, 84), (84, 100), (16, 100), (0, 84), (0, 16)]))
add('one-round', 'Leaf box', 'two round corners card', 'Basic', rounded(
    [(0, 0), (100, 0), (100, 100), (0, 100)], [44, 0, 44, 0]))
add('tab', 'Tab', 'round top label header', 'Basic', rounded([(0, 0), (100, 0), (100, 100), (0, 100)], [26, 26, 0, 0]),
    ar=2)

# ── Polygons ────────────────────────────────────────────────────────────────

for sides, key, name in ((5, 'pentagon', 'Pentagon'), (6, 'hexagon', 'Hexagon'), (7, 'heptagon', 'Heptagon'),
                         (8, 'octagon', 'Octagon'), (12, 'dodecagon', 'Twelve sides')):
    add(key, name, f'{sides} sides polygon tile', 'Polygons',
        poly(regular(50, 50, sides, 50, -90 if sides % 2 or sides == 6 else -90 + 180 / sides)))
add('hexagon-flat', 'Flat hexagon', '6 sides polygon tile honeycomb', 'Polygons', poly(regular(50, 50, 6, 50, 0)))
add('hexagon-soft', 'Rounded hexagon', '6 sides polygon badge tech', 'Polygons', rounded(regular(50, 50, 6, 50), 9))
add('pentagon-soft', 'Rounded pentagon', '5 sides polygon badge', 'Polygons', rounded(regular(50, 50, 5, 50), 10))
add('octagon-soft', 'Rounded octagon', '8 sides polygon badge', 'Polygons', rounded(regular(50, 50, 8, 50, -67.5), 9))
add('hexagon-ring', 'Hexagon ring', '6 sides frame hole tech', 'Polygons', poly(regular(50, 50, 6, 50)) + poly(
    regular(50, 50, 6, 39)[::-1]))
add('hexagon-wide', 'Wide hexagon', '6 sides label title plate', 'Polygons', poly(
    [(12, 0), (88, 0), (100, 50), (88, 100), (12, 100), (0, 50)]), ar=4)
add('honeycomb', 'Honeycomb', 'hexagon tiles science tech cells', 'Polygons',
    ''.join(poly(regular(x, y, 6, 15.6)) for x, y in (
    [(50, 50)] + regular(50, 50, 6, 29.5, 0))))

# ── Stars ───────────────────────────────────────────────────────────────────

add('star4', 'Four-point star', 'star sparkle spark', 'Stars', poly(star(50, 50, 4, 50, 17)))
add('sparkle', 'Sparkle', 'star shine spark twinkle', 'Stars', 'M50 0Q54 46 100 50Q54 54 50 100Q46 54 0 50Q46 46 50 0Z')
add('star5', 'Star', 'award five point', 'Stars', poly(star(50, 50, 5, 50, 19.1)))
add('star5-soft', 'Rounded star', 'award five point soft', 'Stars', rounded(star(50, 50, 5, 50, 25), [7, 2] * 5))
add('star5-fat', 'Fat star', 'award five point bold', 'Stars', poly(star(50, 50, 5, 50, 27)))
add('star6', 'Six-point star', 'star award', 'Stars', poly(star(50, 50, 6, 50, 28.9)))
add('star8', 'Eight-point star', 'star award compass', 'Stars', poly(star(50, 50, 8, 50, 33)))
add('star8-square', 'Two squares star', 'star eight pattern tile', 'Stars', poly(star(50, 50, 8, 50, 38.27)))
add('star-compass', 'Compass star', 'star direction north guide', 'Stars', poly(
    [at(50, 50, (50, 13, 27, 13)[i % 4], -90 + 22.5 * i) for i in range(16)]))
add('star12', 'Twelve-point star', 'star seal award', 'Stars', poly(star(50, 50, 12, 50, 38)))
add('star-ring', 'Star in a circle', 'star badge hole award', 'Stars', ellipse(50, 50, 50) + poly(
    star(50, 52, 5, 34, 13.4)[::-1]))
add('stars-three', 'Three stars', 'star row rating award', 'Stars', poly(star(50, 28, 5, 28, 11)) + poly(
    star(17, 36, 5, 17, 6.7)) + poly(star(83, 36, 5, 17, 6.7)), keep=False, ar=1.85)
add('stars-arc', 'Arc of stars', 'star row curve award five', 'Stars', ''.join(
    poly(star(*at(50, 88, 74, a), 5, s, s * 0.4, a))
    for a, s in ((-140, 9), (-115, 11), (-90, 13), (-65, 11), (-40, 9))),
    keep=False, ar=2.3)

# ── Seals and bursts ────────────────────────────────────────────────────────

for n, name in ((12, 'Scalloped seal, 12'), (18, 'Scalloped seal, 18'), (28, 'Scalloped seal, 28')):
    add(f'seal{n}', name, 'badge stamp scallop round award sticker', 'Seals', scallops(50, 50, n, 44, 0.92))
add('seal-wave', 'Wavy seal', 'badge stamp soft round award', 'Seals',
    wave(50, 50, lambda t: 46 + 4 * math.cos(math.radians(16 * t))))
add('seal-petal', 'Petal seal', 'badge flower round award soft', 'Seals', wave(
    50, 50, lambda t: 43 + 7 * abs(math.cos(math.radians(5 * t))) ** 0.6, n=720))
add('burst16', 'Burst, 16 points', 'star sale starburst award', 'Seals', poly(star(50, 50, 16, 50, 40)))
add('burst24', 'Burst, 24 points', 'star starburst seal award', 'Seals', poly(star(50, 50, 24, 50, 43)))
add('burst40', 'Fine burst', 'star starburst seal award coin', 'Seals', poly(star(50, 50, 40, 50, 46)))
add('burst-soft', 'Soft burst', 'star starburst seal round', 'Seals', rounded(star(50, 50, 14, 50, 40), 4))
add('seal-inward', 'Stamp edge', 'postage stamp round perforated coupon', 'Seals',
    scallops(50, 50, 22, 50, 0.8, inward=True))
add('seal-ring', 'Seal ring', 'badge frame hole scallop award', 'Seals', scallops(50, 50, 24, 45, 0.92)
    + ellipse(50, 50, 36, back=True))
add('gear', 'Gear', 'cog wheel engineering machine', 'Seals', rounded(
    [at(50, 50, r, a + 36 * i) for i in range(10) for a, r in ((-9.5, 50), (9.5, 50), (12.5, 39), (23.5, 39))], 2)
    + ellipse(50, 50, 17, back=True))
add('sun', 'Sun', 'rays shine day', 'Seals', ellipse(50, 50, 24)
    + around(rounded([(50, 0), (56.5, 19), (43.5, 19)], 2), 12, 50, 50))
add('rays', 'Rays', 'sun burst shine light', 'Seals', around(poly([(50, 50), (45.5, 0), (54.5, 0)]), 16, 50, 50))
add('spinner', 'Pinwheel', 'fan wheel turning', 'Seals',
    around('M50 50C50 30 62 14 80 10C82 28 72 44 50 50Z', 6, 50, 50))

# ── Flowers and leaves ──────────────────────────────────────────────────────

for n, w, name in ((5, 40, 'Five petals'), (6, 36, 'Six petals'), (8, 29, 'Eight petals'), (12, 21, 'Daisy')):
    add(f'flower{n}', name, 'flower bloom floral', 'Nature',
        around(move(turn(petal(50, w, 1), -90), 50, 50), n, 50, 50))
add('clover', 'Four leaves', 'clover quatrefoil luck window', 'Nature', ''.join(
    ellipse(x, y, 27) for x, y in ((27, 27), (73, 27), (73, 73), (27, 73))) + rect(27, 27, 46, 46))
add('lotus', 'Lotus', 'flower padma indian bloom', 'Nature', ''.join(place(petal(s, w, 0), 50, 70, a) for a, s, w in (
    (-168, 42, 15), (-12, 42, 15), (-145, 52, 21), (-35, 52, 21), (-118, 60, 25), (-62, 60, 25), (-90, 66, 27))),
    keep=False,
    ar=1.35)
add('leaf', 'Leaf', 'nature plant green', 'Nature', turn(leaf(100, 46, 0.12), -45))
add('leaf-round', 'Round leaf', 'nature plant green eco', 'Nature', 'M0 100C-6 40 30 0 100 0C100 70 60 106 0 100Z')
add('mango-leaf', 'Long leaf', 'mango leaf toran festival plant', 'Nature', turn(leaf(100, 24, 0.05), 90), keep=False,
    ar=0.3)
add('paisley', 'Paisley', 'mango ambi indian buta kolam', 'Nature',
    'M8 62C8 84 24 100 44 100C68 100 84 82 84 58C84 34 70 22 66 10C64 4 68 0 74 0C44 0 8 26 8 62Z', keep=False, ar=0.76)
add('drop', 'Drop', 'water blood rain donate', 'Nature', 'M50 0C62 24 82 42 82 67A32 33 0 0 1 18 67C18 42 38 24 50 0Z',
    ar=0.65,
    keep=False)
add('flame', 'Flame', 'fire energy lamp', 'Nature',
    'M54 0C60 22 86 36 86 66C86 86 70 100 50 100C30 100 14 86 14 66C14 52 22 42 30 34C32 44 36 48 42 50'
    'C38 32 42 14 54 0Z',
    keep=False, ar=0.72)
add('cloud', 'Cloud', 'sky weather computing', 'Nature',
    'M24 88A24 24 0 0 1 20 41A30 30 0 0 1 77 32A28.5 28.5 0 0 1 74 88Z', keep=False, ar=1.6)
add('mountain', 'Mountains', 'hills peak trek outdoors', 'Nature', poly(
    [(0, 100), (34, 28), (48, 56), (66, 14), (100, 100)]), keep=False, ar=1.8)
add('tree', 'Tree', 'nature environment green plant', 'Nature', ellipse(50, 26, 26) + ellipse(28, 44, 22)
    + ellipse(72, 44, 22)
    + ellipse(50, 48, 24) + poly([(45, 60), (55, 60), (59, 100), (41, 100)]))
add('laurel', 'Laurel wreath', 'award winner leaves victory', 'Nature', both(''.join(
    place(leaf(21, 9.5, -0.05), *at(50, 50, 39, a), a + 90 - 32)
    + place(leaf(19, 8.5, 0.05), *at(50, 50, 41, a), a + 90 + 28)
    for a in range(98, 236, 17)) + band(50, 50, 41.2, 39.2, 92, 240), 50))
add('laurel-branch', 'Laurel branch', 'award winner leaves victory', 'Nature', ''.join(
    place(leaf(25, 11, -0.05), *at(100, 50, 62, a), a + 90 - 32)
    + place(leaf(22, 10, 0.05), *at(100, 50, 64, a), a + 90 + 28)
    for a in range(124, 228, 13)) + band(100, 50, 64.4, 62, 118, 232), keep=False, ar=0.5)

# ── Symbols ─────────────────────────────────────────────────────────────────

add('heart', 'Heart', 'love thank you care health', 'Symbols',
    'M50 91C20 70 0 51 0 29C0 12 13 0 28 0C38 0 46 5 50 14C54 5 62 0 72 0C87 0 100 12 100 29C100 51 80 70 50 91Z',
    keep=False,
    ar=1.1)
add('check', 'Check mark', 'tick done correct yes', 'Symbols', rounded(
    [(0, 52), (15, 37), (38, 60), (85, 13), (100, 28), (38, 90)], 4), keep=False, ar=1.3)
add('bolt', 'Lightning', 'energy flash power fast', 'Symbols', rounded(
    [(60, 0), (12, 58), (44, 58), (34, 100), (88, 38), (54, 38)], 3), keep=False, ar=0.75)
add('crown', 'Crown', 'king winner champion award', 'Symbols', rounded(
    [(8, 100), (0, 22), (27, 52), (50, 0), (73, 52), (100, 22), (92, 100)], 3), keep=False, ar=1.35)
add('trophy', 'Trophy', 'cup winner champion award', 'Symbols',
    'M26 0L74 0L74 8L96 8C98 34 88 48 69 52C66 60 61 64 55 66L55 80L68 80C72 80 74 84 74 88L78 88L78 100L22 100L22 '
    '88L26 88'
    'C26 84 28 80 32 80L45 80L45 66C39 64 34 60 31 52C12 48 2 34 4 8L26 8Z'
    'M26 16L12 16C12 30 18 39 28 43C26 35 26 26 26 16Z'
    'M74 16C74 26 74 35 72 43C82 39 88 30 88 16Z', e=True, ar=0.94, keep=False)
add('medal', 'Medal', 'winner award ribbon', 'Symbols', poly([(18, 0), (42, 0), (58, 36), (40, 44)]) + poly(
    [(82, 0), (58, 0), (50, 18), (60, 42), (62, 40)]) + scallops(50, 69, 16, 28, 0.92), keep=False, ar=0.68)
add('rosette', 'Rosette', 'award ribbon winner badge', 'Symbols', scallops(50, 34, 16, 31, 0.92) + poly(
    [(32, 58), (48, 66), (38, 100), (29, 88), (16, 92)]) + poly([(68, 58), (52, 66), (62, 100), (71, 88), (84, 92)]),
    keep=False, ar=0.7)
add('infinity', 'Infinity', 'endless loop mathematics', 'Symbols',
    'M50 40C40 22 30 14 19 14C6 14 0 28 0 40C0 52 6 66 19 66C30 66 40 58 50 40Z'
    'M50 40C60 58 70 66 81 66C94 66 100 52 100 40'
    'C100 28 94 14 81 14C70 14 60 22 50 40ZM39 40C32 50 26 55 19 55C13 55 10 48 10 40C10 32 13 25 19 25'
    'C26 25 32 30 39 40Z'
    'M61 40C68 30 74 25 81 25C87 25 90 32 90 40C90 48 87 55 81 55C74 55 68 50 61 40Z', e=True, keep=False, ar=2)
QUOTE = 'M0 58C0 26 14 6 40 0L43 11C29 17 23 27 22 40L42 40L42 82L0 82Z'
add('quote', 'Quotation marks', 'words speech saying', 'Symbols', QUOTE + move(QUOTE, 55), keep=False, ar=1.2)
add('puzzle', 'Puzzle piece', 'team solve idea together', 'Symbols',
    'M0 26L30 26C24 12 32 0 44 0C56 0 64 12 58 26L82 26L82 52C96 44 106 52 106 64C106 76 96 84 82 76L82 100L56 100C62 '
    '88 56 78 '
    '44 78C32 78 26 88 32 100L0 100L0 76C12 82 24 76 24 64C24 52 12 46 0 52Z')
add('pin', 'Location pin', 'place map venue where', 'Symbols',
    'M50 0A36 36 0 0 1 86 36C86 60 62 74 50 100C38 74 14 60 14 36A36 36 0 0 1 50 0Z' + ellipse(50, 36, 14, back=True),
    keep=False, ar=0.72)
add('bookmark', 'Bookmark', 'ribbon mark book save', 'Symbols',
    poly([(0, 0), (100, 0), (100, 100), (50, 72), (0, 100)]), ar=0.6)

# ── Shields ─────────────────────────────────────────────────────────────────

add('shield', 'Shield', 'crest badge guard protect', 'Shields',
    'M0 0L100 0L100 48C100 74 80 90 50 100C20 90 0 74 0 48Z', ar=0.85)
add('shield-top', 'Shield with a crest', 'crest badge school', 'Shields',
    'M50 0C62 9 80 13 98 11C102 52 94 84 50 100C6 84 -2 52 2 11C20 13 38 9 50 0Z', keep=False, ar=0.86)
add('shield-ears', 'Knight shield', 'crest badge sport club', 'Shields',
    'M12 0C22 8 36 8 50 0C64 8 78 8 88 0L100 16C92 28 94 40 96 52C96 78 76 92 50 100C24 92 4 78 4 52C6 40 8 28 0 16Z',
    ar=0.9,
    keep=False)
add('shield-round', 'Round shield', 'crest badge soft', 'Shields',
    'M14 0L86 0C94 0 100 6 100 14L100 50A50 50 0 0 1 0 50L0 14C0 6 6 0 14 0Z')
add('shield-point', 'Pointed shield', 'crest badge home plate', 'Shields',
    poly([(0, 0), (100, 0), (100, 62), (50, 100), (0, 62)]),
    ar=0.9)
add('shield-split', 'Shield in two halves', 'crest badge parts', 'Shields',
    'M0 0L47 0L47 98.8C19 89 0 74 0 48ZM53 0L100 0L100 48C100 74 81 89 53 98.8Z', ar=0.85)

# ── Banners, labels and plaques ─────────────────────────────────────────────

add('ribbon', 'Ribbon', 'banner title fishtail', 'Banners', poly(
    [(0, 0), (100, 0), (94, 50), (100, 100), (0, 100), (6, 50)]), ar=5)
add('ribbon-left', 'Ribbon flag', 'banner tab pennant side', 'Banners',
    poly([(0, 0), (100, 0), (88, 50), (100, 100), (0, 100)]), ar=4)
add('arrow-banner', 'Arrow banner', 'pointer label title', 'Banners',
    poly([(0, 0), (90, 0), (100, 50), (90, 100), (0, 100)]), ar=4)
add('step-banner', 'Step', 'chevron arrow process label', 'Banners', poly(
    [(0, 0), (86, 0), (100, 50), (86, 100), (0, 100), (14, 50)]), ar=3)
add('ribbon-wave', 'Waving ribbon', 'banner flag title', 'Banners',
    trace(lambda t: (t, 15 - 15 * math.sin(math.pi * t / 50)), 0, 100)
    + 'L100 85' + trace(lambda t: (100 - t, 85 - 15 * math.sin(math.pi * (100 - t) / 50)), 0, 100, join='L') + 'Z',
    ar=4, fill=False)
add('ribbon-arch', 'Curved ribbon', 'banner arc title', 'Banners', band(50, 190, 190, 118, -107.5, -72.5), keep=False,
    ar=3)
add('pennant', 'Pennant', 'flag sport triangle club', 'Banners', poly([(0, 0), (100, 50), (0, 100)]), ar=2.2)
add('gonfalon', 'Hanging banner', 'flag vertical point', 'Banners',
    poly([(0, 0), (100, 0), (100, 78), (50, 100), (0, 78)]), ar=0.6)
add('gonfalon-tails', 'Hanging banner, two tails', 'flag vertical swallow', 'Banners', poly(
    [(0, 0), (100, 0), (100, 100), (50, 80), (0, 100)]), ar=0.6)
add('ticket', 'Ticket', 'coupon pass entry', 'Banners',
    'M0 0L100 0L100 30A8 20 0 0 0 100 70L100 100L0 100L0 70A8 20 0 0 0 0 30Z',
    ar=2.5)
add('stamp', 'Postage stamp', 'perforated edge mail', 'Banners', 'M0 0' + ''.join(
    f'L{5 + 10 * i} 0A2.5 2.5 0 0 0 {10 + 10 * i} 0' for i in range(9)) + 'L100 0' + ''.join(
    f'L100 {5 + 10 * i}A2.5 2.5 0 0 0 100 {10 + 10 * i}' for i in range(9)) + 'L100 100' + ''.join(
    f'L{95 - 10 * i} 100A2.5 2.5 0 0 0 {90 - 10 * i} 100' for i in range(9)) + 'L0 100' + ''.join(
    f'L0 {95 - 10 * i}A2.5 2.5 0 0 0 0 {90 - 10 * i}' for i in range(9)) + 'Z', fill=False)
add('plaque', 'Plaque', 'label scoop corners frame title', 'Banners',
    'M7 0L93 0A7 22 0 0 0 100 22L100 78A7 22 0 0 0 93 100L7 100A7 22 0 0 0 0 78L0 22A7 22 0 0 0 7 0Z', ar=3.2)
add('plaque-bracket', 'Bracket plaque', 'label curly frame title elegant', 'Banners',
    'M8 0L92 0C92 20 94 32 100 34C97 42 97 58 100 66C94 68 92 80 92 100L8 100C8 80 6 68 0 66C3 58 3 42 0 34'
    'C6 32 8 20 8 0Z', ar=3.4)
add('plaque-point', 'Pointed plaque', 'label frame title name', 'Banners',
    'M10 0L90 0C92 24 95 40 100 50C95 60 92 76 90 100L10 100C8 76 5 60 0 50C5 40 8 24 10 0Z', ar=4)
add('tag', 'Tag', 'price label string', 'Banners',
    rounded([(0, 50), (22, 0), (100, 0), (100, 100), (22, 100)], [6, 6, 8, 8, 6])
    + ellipse(17, 50, 4, 8, back=True), ar=2, fill=False)
add('cartouche', 'Cartouche', 'label frame title elegant round', 'Banners',
    'M14 0L86 0C86 12 90 16 96 16C96 30 100 40 100 50C100 60 96 70 96 84C90 84 86 88 86 100L14 100C14 88 10 84 4 84C4 '
    '70 0 60 0 50'
    'C0 40 4 30 4 16C10 16 14 12 14 0Z', ar=2.8)

# ── Arches and windows ──────────────────────────────────────────────────────

add('arch', 'Arch', 'window door photo round top', 'Arches', 'M0 100L0 36A50 36 0 0 1 100 36L100 100Z', ar=0.72)
add('arch-gothic', 'Pointed arch', 'window door church photo', 'Arches',
    'M0 100L0 48C0 26 22 10 50 0C78 10 100 26 100 48L100 100Z', ar=0.7)
add('arch-mughal', 'Mughal arch', 'window jharokha palace indian photo', 'Arches',
    'M0 100L0 38C0 30 6 26 12 27C10 18 18 12 26 14C28 7 36 6 41 7C46 6 49 3 50 0C51 3 54 6 59 7C64 6 72 7 74 14C82 12 '
    '90 18 88 27'
    'C94 26 100 30 100 38L100 100Z', ar=0.72)
add('arch-onion', 'Dome arch', 'window palace indian photo', 'Arches',
    'M8 100L8 62C-4 50 0 32 14 24C30 15 46 12 50 0C54 12 70 15 86 24C100 32 104 50 92 62L92 100Z', keep=False, ar=0.75)
add('arch-double', 'Oval window', 'photo mirror round capsule', 'Arches',
    'M0 36A50 36 0 0 1 100 36L100 64A50 36 0 0 1 0 64Z', ar=0.72)
add('temple', 'Temple tower', 'gopuram indian steps mandir', 'Arches', poly(
    [(0, 100), (0, 84), (9, 84), (9, 68), (18, 68), (18, 52), (27, 52), (27, 36), (36, 36), (36, 20), (43, 20), (43, 9),
     (50, 0),
     (57, 9), (57, 20), (64, 20), (64, 36), (73, 36), (73, 52), (82, 52), (82, 68), (91, 68), (91, 84), (100, 84),
     (100, 100)]))

# ── Speech bubbles ──────────────────────────────────────────────────────────

add('bubble', 'Speech bubble', 'talk chat comment', 'Bubbles',
    'M12 0L88 0C95 0 100 6 100 14L100 60C100 68 95 74 88 74L44 74L22 100L24 74L12 74C5 74 0 68 0 60L0 14C0 6 5 0 12 0Z',
    ar=1.3)
add('bubble-round', 'Round speech bubble', 'talk chat comment', 'Bubbles',
    'M50 0C78 0 100 18 100 41C100 64 78 82 50 82C44 82 38 81 33 80L10 100L16 72C6 64 0 53 0 41C0 18 22 0 50 0Z', ar=1.2)
add('bubble-cloud', 'Thought bubble', 'think idea dream', 'Bubbles', into(
    'M24 88A24 24 0 0 1 20 41A30 30 0 0 1 77 32A28.5 28.5 0 0 1 74 88Z', 0, 0, 100, 76) + ellipse(24, 86, 8)
    + ellipse(10, 96, 4),
    ar=1.3)
add('bubble-burst', 'Shout', 'comic burst talk loud', 'Bubbles', poly(
    [at(50, 50, (50, 34)[i % 2] * (1 + 0.09 * math.sin(i * 2.4)), -90 + 15 * i) for i in range(24)]), keep=False,
    ar=1.3)

# ── Arrows and brackets ─────────────────────────────────────────────────────

add('arrow', 'Arrow', 'right next direction', 'Arrows', poly(
    [(0, 32), (56, 32), (56, 0), (100, 50), (56, 100), (56, 68), (0, 68)]), ar=1.5)
add('arrow-thin', 'Thin arrow', 'right next direction', 'Arrows', rounded(
    [(0, 44), (76, 44), (56, 8), (68, 8), (100, 50), (68, 92), (56, 92), (76, 56), (0, 56)], 1), keep=False, ar=2.4)
add('arrow-double', 'Two-way arrow', 'both left right direction', 'Arrows', poly(
    [(0, 50), (28, 0), (28, 32), (72, 32), (72, 0), (100, 50), (72, 100), (72, 68), (28, 68), (28, 100)]), ar=2)
add('chevron', 'Chevron', 'right next direction', 'Arrows',
    poly([(0, 0), (42, 0), (100, 50), (42, 100), (0, 100), (58, 50)]), ar=0.6)
add('chevrons', 'Chevrons', 'speed fast right direction sport', 'Arrows', ''.join(
    move(poly([(0, 0), (14, 0), (40, 50), (14, 100), (0, 100), (26, 50)]), 30 * i) for i in range(3)), ar=1.4,
    keep=False)
add('arrow-curve', 'Curved arrow', 'turn round next', 'Arrows', arc(50, 66, 50, 180, 298)
    + arc(50, 66, 32, 298, 180, join='L') + 'Z'
    + poly([(60, 2), (100, 22), (62, 48)]), keep=False, ar=1.5)
BRACE = ('M100 0C48 0 40 6 40 22L40 34C40 44 28 49 0 50C28 51 40 56 40 66L40 78C40 94 48 100 100 100L100 94C72 94 64 '
         '90 64 78'
         'L64 66C64 56 56 52 40 50C56 48 64 44 64 34L64 22C64 10 72 6 100 6Z')
add('brace-left', 'Curly bracket', 'brace code set', 'Arrows', BRACE, ar=0.28)
add('brace-right', 'Curly bracket, right', 'brace code set', 'Arrows', flip(BRACE, x=50), ar=0.28)
add('bracket-corner', 'Corner bracket', 'frame angle photo focus', 'Arrows',
    poly([(0, 0), (100, 0), (100, 14), (14, 14), (14, 100), (0, 100)]))
add('code-tag', 'Code brackets', 'html programming angle tech', 'Arrows', rounded(
    [(30, 14), (38, 22), (12, 50), (38, 78), (30, 86), (-4, 50)], 1.5) + rounded(
    [(70, 14), (62, 22), (88, 50), (62, 78), (70, 86), (104, 50)], 1.5) + poly([(56, 6), (64, 8), (44, 94), (36, 92)]),
    keep=False,
    ar=1.3)

# ── Page sides: waves, slopes and swooshes ──────────────────────────────────

add('wave-bottom', 'Wave', 'page bottom sea curve', 'Page sides',
    'M0 34C18 4 34 0 50 18C66 36 82 40 100 10L100 100L0 100Z', fill=False, ar=5)
add('wave-hill', 'Hill', 'page bottom curve soft', 'Page sides', 'M0 60C30 0 70 0 100 60L100 100L0 100Z', fill=False,
    ar=5)
add('wave-swell', 'Rising wave', 'page bottom curve', 'Page sides', 'M0 78C30 88 52 6 100 0L100 100L0 100Z', fill=False,
    ar=4)
add('swoosh', 'Swoosh', 'curve sport speed corner', 'Page sides', 'M0 100C10 40 50 6 100 0C64 20 36 52 30 100Z',
    fill=False)
add('swoosh-thin', 'Thin swoosh', 'curve line speed', 'Page sides', 'M0 84C26 90 66 66 100 0C76 74 30 108 0 84Z',
    keep=False, ar=2)
add('corner-curve', 'Curved corner', 'page corner round', 'Page sides', 'M0 0L100 0C84 52 52 84 0 100Z', fill=False)
add('corner-hollow', 'Hollow corner', 'page corner scoop', 'Page sides', 'M0 0L100 0C40 6 6 40 0 100Z', fill=False)
add('slope', 'Slope', 'page bottom diagonal slant', 'Page sides', poly([(0, 60), (100, 0), (100, 100), (0, 100)]), ar=4)
add('diagonal', 'Diagonal band', 'stripe sash slant corner', 'Page sides', poly([(0, 64), (64, 0), (100, 0), (0, 100)]))
add('zigzag', 'Zigzag edge', 'page bottom teeth paper', 'Page sides', poly([(0, 100)] + [
    (100 * i / 20, 0 if i % 2 else 28) for i in range(21)] + [(100, 100)]), ar=8)
add('torn', 'Torn paper', 'page bottom rough edge', 'Page sides', (lambda r: poly([(0, 100)] + [
    (100 * i / 60, 14 + 10 * math.sin(i * 0.6) + r.uniform(-7, 7)) for i in range(61)]
    + [(100, 100)]))(random.Random(4)), ar=6)

# ── Brush strokes ───────────────────────────────────────────────────────────


def _brush(seed, rough, lean, ends):
    """A painted stroke: long, nearly straight edges and dry, ragged ends."""
    r = random.Random(seed)
    top = [(6 + 88 * i / 12, 14 + lean * math.sin(i / 12 * math.pi) * -1 + r.uniform(-rough, rough)) for i in range(13)]
    low = [(94 - 88 * i / 12, 86 + lean * math.sin(i / 12 * math.pi) * -1 + r.uniform(-rough, rough))
           for i in range(13)]

    def ragged(x, y0, y1, way):
        n, out = 7, []
        for i in range(n):
            y = y0 + (y1 - y0) * (i + 0.5) / n
            step = (y1 - y0) / n
            out += [(x + way * r.uniform(-1, 2), y - step * 0.32), (x + way * r.uniform(2, ends), y),
                    (x + way * r.uniform(-1, 2), y + step * 0.34)]
        return out
    d = fit(top, 0.4)
    d += ''.join(f'L{x:.2f} {y:.2f}' for x, y in ragged(94, 14, 86, 1))
    d += fit(low, 0.4, join='L')
    d += ''.join(f'L{x:.2f} {y:.2f}' for x, y in ragged(6, 86, 14, -1))
    return d + 'Z'


for i, (rough, lean, ends, ar) in enumerate(((2, 0, 7, 5), (4, 6, 9, 6), (6, -5, 6, 3.5)), 1):
    add(f'brush{i}', f'Brush stroke {i}', 'paint ink painted label title art', 'Brush and blobs',
        _brush(i * 7, rough, lean, ends),
        keep=False, ar=ar)
add('brush-line', 'Brush underline', 'paint ink stroke line under', 'Brush and blobs', along(
    'M0 60C24 40 46 36 66 44C80 50 92 46 100 30').brush(swell(16, 1.5, 0.3), 0.2), keep=False, ar=9)
add('brush-circle', 'Brush circle', 'paint ink ring round zen', 'Brush and blobs',
    bent(50, 6, 172, [(276, -1.32, -1.36)]).brush(
    lambda t: 3 + 11 * math.sin(math.pi * min(1, t * 1.15 + 0.06)) ** 0.7, 0.15), keep=True)


def _blob(seed, n, amount):
    r = random.Random(seed)
    waves = [(k, r.uniform(0.4, 1) / k, r.uniform(0, 360)) for k in range(2, n + 1)]
    return wave(50, 50, lambda t: 40 + amount * sum(a * math.cos(math.radians(k * t + p)) for k, a, p in waves),
                error=0.15)


for i, (seed, n, amount) in enumerate(((3, 4, 8), (12, 5, 9), (21, 3, 10), (34, 6, 9), (48, 4, 11), (57, 5, 13)), 1):
    add(f'blob{i}', f'Blob {i}', 'soft organic shape modern photo', 'Brush and blobs', _blob(seed, n, amount),
        keep=False)
add('splash', 'Paint splash', 'ink drop colour holi art', 'Brush and blobs',
    (lambda r: wave(50, 50, lambda t: 27 + 17 * abs(
    math.sin(math.radians(t * 5.5 + 20 * math.sin(math.radians(t * 2))))) ** 3
    * (0.7 + 0.5 * math.sin(math.radians(t * 3 + 40)))
    if t < 360 else 27, error=0.12) + ''.join(ellipse(*at(50, 50, r.uniform(44, 49), a), r.uniform(1.6, 3.4))
                                                  for a in (18, 75, 140, 205, 262, 330)))(random.Random(5)))
