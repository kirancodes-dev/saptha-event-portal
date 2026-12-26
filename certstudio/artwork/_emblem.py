"""
certstudio/artwork/_emblem.py — an event's large picture made from our own icons (UPG-824).

A solid badge, the event's icon large on it in light lines, and up to two more
icons in small round badges at its feet. Four colours as in every event picture:
main, accent, paper, second accent.
"""
from ._geo import art, at, ellipse, fill, line, move, place, poly, regular, rounded, scallops, star
from . import icons_arts, icons_events, icons_society, icons_technology

ICONS = {icon['id'][5:]: icon for module in (icons_arts, icons_events, icons_society, icons_technology) for icon in getattr(module, 'ART', None) or module.PICTURES}
MAIN, ACCENT, PAPER, SECOND = range(4)
COLOURS = ('#781731', '#c08a37', '#fff9eb', '#b8383f')


def drawn(name, x, y, size, ink, glow, o=1.0):
    """An icon `size` wide round x, y, its outlines and its solid areas in these colours."""
    out, by = [], size / 64
    for d, inside, stroke, width, *_ in ICONS[name]['p']:
        paint = {0: ink, 1: glow, None: None}
        d = place(move(d, -32, -32), x, y, 0, by)
        if inside is not None:
            out.append(fill(d, paint[inside], o))
        if stroke is not None:
            out.append(line(d, paint[stroke], width * by, o))
    return out


def _rays(n, inner, outer, wide, slot, first=0.0):
    out = ''
    for i in range(n):
        a = first + 360 * i / n
        out += poly([at(200, 200, inner, a - wide), at(200, 200, outer, a), at(200, 200, inner, a + wide)])
    return fill(out, slot)


def _square(side, r, turned=0.0):
    h = side / 2
    return place(rounded([(-h, -h), (h, -h), (h, h), (-h, h)], r), 200, 200, turned)


SHIELD = 'M200 28L340 74V196C340 288 282 344 200 376C118 344 60 288 60 196V74Z'
INNER_SHIELD = 'M200 52L320 92V196C320 274 270 324 200 353C130 324 80 274 80 196V92Z'
GATE = 'M72 372V180C72 92 128 28 200 28C272 28 328 92 328 180V372Z'
INNER_GATE = 'M92 352V180C92 104 140 49 200 49C260 49 308 104 308 180V352Z'

# The badges: what lies under the icon, the icon's colours, its middle and its size
BADGES = {
    'seal': ([fill(scallops(200, 200, 24, 172, 1.0), ACCENT), fill(ellipse(200, 200, 152), MAIN), line(ellipse(200, 200, 142), PAPER, 2.4, 0.75)], (PAPER, SECOND), 196, 214),
    'disc': ([line(ellipse(200, 200, 178), ACCENT, 9), fill(ellipse(200, 200, 162), MAIN), fill('M200 38A162 162 0 0 1 200 362Z', '#ffffff', 0.07)], (PAPER, ACCENT), 196, 228),
    'hexagon': ([fill(rounded(regular(200, 200, 6, 184), 26), ACCENT), fill(rounded(regular(200, 200, 6, 164), 22), MAIN), line(rounded(regular(200, 200, 6, 150), 18), SECOND, 3)], (PAPER, ACCENT), 196, 206),
    'shield': ([fill(SHIELD, SECOND), fill(INNER_SHIELD, MAIN), fill('M200 52L320 92V196C320 274 270 324 200 353Z', '#ffffff', 0.08)], (PAPER, ACCENT), 186, 200),
    'sun': ([_rays(16, 140, 186, 7, SECOND), _rays(16, 140, 172, 5, ACCENT, 11.25), fill(ellipse(200, 200, 150), MAIN), line(ellipse(200, 200, 138), ACCENT, 3)], (PAPER, SECOND), 196, 206),
    'tile': ([fill(_square(286, 58, 9), ACCENT), fill(_square(286, 58), MAIN), fill('M343 115V285A58 58 0 0 1 285 343H200V57H285A58 58 0 0 1 343 115Z', '#ffffff', 0.07)], (PAPER, SECOND), 196, 222),
    'flower': ([fill(scallops(200, 200, 8, 160, 1.0), SECOND), fill(ellipse(200, 200, 150), MAIN), line(ellipse(200, 200, 139), ACCENT, 3)], (PAPER, ACCENT), 196, 212),
    'gate': ([fill(GATE, ACCENT), fill(INNER_GATE, MAIN), fill('M200 49C260 49 308 104 308 180V352H200Z', '#ffffff', 0.07)], (PAPER, SECOND), 196, 186),
    'gem': ([fill(rounded(regular(200, 200, 8, 182, -67.5), 14), SECOND), fill(rounded(regular(200, 200, 8, 164, -67.5), 12), MAIN), line(rounded(regular(200, 200, 8, 151, -67.5), 10), PAPER, 2.2, 0.7)], (PAPER, SECOND), 196, 218),
    'burst': ([fill(poly(star(200, 200, 20, 186, 160)), ACCENT), fill(poly(star(200, 200, 20, 168, 146, -81)), MAIN), line(ellipse(200, 200, 134), SECOND, 3)], (PAPER, SECOND), 196, 198),
    # light ones: the accent under dark lines
    'coin': ([fill(ellipse(200, 200, 182), MAIN), fill(ellipse(200, 200, 166), ACCENT), line(ellipse(200, 200, 150), PAPER, 3, 0.9), fill('M200 34A166 166 0 0 1 200 366Z', '#000000', 0.09)], (MAIN, PAPER), 196, 216),
    'plaque': ([fill(rounded([(40, 82), (82, 40), (318, 40), (360, 82), (360, 318), (318, 360), (82, 360), (40, 318)], 12), MAIN),
                line(rounded([(58, 90), (90, 58), (310, 58), (342, 90), (342, 310), (310, 342), (90, 342), (58, 310)], 9), ACCENT, 3.4), fill(ellipse(200, 196, 126), SECOND)], (PAPER, ACCENT), 196, 180),
}
PLACED = {0: [], 1: [(312, 316, 60)], 2: [(84, 318, 56), (316, 318, 56)]}


def emblem(key, name, words, cat, badge, main, *others):
    parts, (ink, glow), middle, size = BADGES[badge]
    parts = list(parts)
    middle -= 8 * len(others)
    parts += [part[:4] + [dict(part[4] if len(part) > 4 else {}, o=0.2)] for part in drawn(main, 206, middle + 8, size, '#000000', '#000000')]
    parts += drawn(main, 200, middle, size, ink, glow)
    for other, (x, y, r) in zip(others, PLACED[len(others)]):
        parts += [fill(ellipse(x, y, r), MAIN), fill(ellipse(x, y, r - 5), PAPER), line(ellipse(x, y, r - 10), ACCENT, 2.4)]
        parts += drawn(other, x, y, r * 1.12, MAIN, SECOND)
    return art('event-' + key, name, words, cat, (400, 400), parts, COLOURS)


def emblems(cat, table):
    """The pictures of a table: 'key = Event name | badge icon icon icon | more words to find it by' on each line."""
    out = []
    for row in table.strip().splitlines():
        first, look, *more = (part.strip() for part in row.split('|'))
        key, name = (part.strip() for part in first.split(' = '))
        badge, *icons = look.split()
        words = [key.replace('-', ' '), *more, *(ICONS[icon]['k'].removesuffix(' icon') for icon in icons)]
        out.append(emblem(key, name, ' '.join(dict.fromkeys(' '.join(words).split())), cat, badge, *icons))
    return out
