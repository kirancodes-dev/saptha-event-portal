"""certstudio/artwork/dividers.py — dividers and flourishes to put between or under words (UPG-803)."""
import math

from ._geo import (GOLD, NAVY, arc, art, band, bent, both, cropped, ellipse, fill, leaf, line, move, petal, place, poly,
                   rect,
                   ring, star, swell, taper, trace, turn)
from ._motif import beads, curl, lotus, scroll, sprig

ART = []


def add(key, name, words, parts, colours=(NAVY, GOLD), cat='Dividers'):
    """The drawings below are 240 wide with their middle at x = 120; the box is cut to what is drawn."""
    size, parts = cropped(parts)
    ART.append(art(key, name, words + ' divider line separator flourish', cat, size, parts, colours))


def rule(x0, x1, y, thick):
    """A line that is thick towards the middle of the page and runs out to a point."""
    return poly([(x0, y), (x1, y - thick / 2), (x1, y + thick / 2)])


def diamond(x, y, r):
    return poly([(x, y - r), (x + r, y), (x, y + r), (x - r, y)])


# ── Lines with a middle ─────────────────────────────────────────────────────

add('divider-diamond', 'Diamond line', 'simple classic elegant', [
    fill(both(rule(0, 106, 8, 1.6), 120), 0), fill(diamond(120, 8, 7), 1), fill(both(diamond(107, 8, 3), 120), 0)])
add('divider-dots', 'Dotted middle', 'simple three dots', [
    fill(both(rule(0, 100, 6, 1.4), 120), 0), fill(ellipse(120, 6, 4) + both(ellipse(108, 6, 2.6), 120), 1)])
add('divider-star', 'Star line', 'award winner', [
    fill(both(rule(0, 98, 11, 1.6), 120), 0), fill(poly(star(120, 11.8, 5, 10.4, 4.2)), 1),
    fill(both(poly(star(103, 11.4, 5, 5, 2)), 120), 0)])
add('divider-double', 'Double line', 'simple two rules formal',
    [fill(rect(0, 0, 240, 2), 0), fill(rect(30, 6, 180, 0.9), 1)])
add('divider-wave', 'Wave line', 'curve simple soft water', [
    line(trace(lambda t: (t, 8 + 5 * math.sin((t - 120) / 20 * math.pi)), 10, 230, 200), 0, 1.6),
    fill(both(ellipse(2.4, 8, 2.4), 120), 1)])
add('divider-arrow', 'Arrow', 'feather direction bohemian', [
    line('M20 9L214 9', 0, 1.4, cap='b'),
    fill(poly([(240, 9), (222, 2), (226, 9), (222, 16)]) + rect(212, 8.3, 14, 1.4), 0),
    fill(''.join(poly([(10 + 8 * i, 9), (2 + 8 * i, 1), (8 + 8 * i, 1), (16 + 8 * i, 9), (8 + 8 * i, 17),
                       (2 + 8 * i, 17)])
                 for i in range(4)), 1)])
add('divider-deco', 'Art deco divider', 'gatsby twenties geometric fan', [
    fill(both(rect(0, 21, 92, 1.4) + rect(28, 17, 62, 1.1) + rect(56, 13.2, 32, 1.1), 120), 0),
    fill(''.join(band(120, 23, 21, 8.6, 184 + 25 * i, 202 + 25 * i) for i in range(7)), 0),
    fill(arc(120, 23, 6.4, 180, 360) + 'Z', 1)])
add('divider-deco-steps', 'Stepped lines', 'art deco gatsby twenties geometric', [
    fill(both(rect(0, 9, 104, 1.6) + rect(20, 4.6, 80, 1.2) + rect(20, 14, 80, 1.2) + rect(40, 0.6, 56, 0.9)
              + rect(40, 18.4, 56, 0.9),
              120), 0), fill(diamond(120, 9.8, 9.8), 1), fill(diamond(120, 9.8, 4.6), 0)])
add('divider-chevrons', 'Speed stripes', 'sport stripes chevron modern', [
    fill(both(rect(0, 6, 78, 2), 120), 0),
    fill(''.join(poly([(90 + 14 * i, 0), (97 + 14 * i, 0), (92 + 14 * i, 14), (85 + 14 * i, 14)]) for i in range(5)),
         1)])
add('divider-circuit', 'Circuit divider', 'technology chip node hackathon', [
    line(both('M1 10L64 10L72 3L92 3M52 10L60 17L84 17M100 10L109 10', 120), 0, 1.5),
    fill(both(ring(95, 3, 3, 1.4) + ring(87, 17, 3, 1.4), 120), 1), fill(rect(109, 5, 22, 10, 2), 0),
    fill(rect(113, 8, 14, 4, 1), 1)])
add('divider-code', 'Code divider', 'brackets programming developer hackathon', [
    fill(both(rect(0, 9, 90, 1.8), 120), 0), line(both(poly([(108, 2), (99, 10), (108, 18)], False), 120), 0, 2.6),
    line('M123.4 1L116.6 19', 1, 2.6)])
add('divider-heartbeat', 'Heartbeat line', 'medical ecg pulse health blood donation', [
    line(poly([(1, 22), (84, 22), (90, 15), (96, 22), (104, 22), (109, 27), (117, 3), (126, 37), (131, 22), (140, 22),
               (147, 13),
               (154, 22), (239, 22)], False), 0, 2)], colours=(NAVY,))
head = ellipse(0, 0, 4.4, 3.4)
stave = [trace(lambda t, k=k: (t, 12 + 4 * k + 5 * math.sin(t / 120 * math.pi)), 0, 240, 80, 0.03) for k in range(5)]
add('divider-music', 'Music divider', 'notes stave song concert', [
    line(''.join(stave), 0, 0.8, cap='b'),
    fill(''.join(turn(move(head, x, y), -18, x, y) + rect(x + 3, y - 17, 1.5, 17)
                 for x, y in ((60, 29), (122, 22), (140, 19), (190, 15)))
         + poly([(125, 5), (144.5, 2), (144.5, 6.5), (125, 9.5)]) + 'M64.5 12C65 17 71 18 69 25C70 20 66 18.5 63 18Z',
         1)])

# ── Leaves and flowers ──────────────────────────────────────────────────────

br = bent(120, 12, 0, [(52, -0.24, 0.3), (52, 0.3, -0.2)])
add('divider-laurel', 'Leaf divider', 'laurel branch leaves nature award', [
    fill(both(br.brush(taper(1.6, 0.5)) + sprig(br, 0.1, 0.97, 9, 13, 5.6, open_=34, shrink=0.5), 120), 0),
    fill(ellipse(120, 12, 3.6), 1)])
add('divider-lotus', 'Lotus divider', 'indian padma flower traditional festival', [
    fill(both(rule(0, 90, 25, 1.4), 120), 0), *lotus(120, 28, 27), fill(both(ellipse(94, 25, 1.9), 120), 1)])
vine = bent(120, 14, 24, [(26, -2, -2), (34, 1.9, 1.9), (30, -2.1, -2.1), (22, 1.8, 3)])
add('divider-vine', 'Vine divider', 'leaf garden nature floral climbing', [
    line(both(vine.line(), 120), 0, 1.3),
    fill(both(sprig(vine, 0.12, 0.95, 9, 11, 5, sides='x', open_=48, shrink=0.3) + place(leaf(9, 4), *vine.at(1)), 120),
         0),
    fill(ellipse(120, 14, 3.4)
         + both(beads([vine.beside(t, o)[:2] for t, o in ((0.24, -5), (0.5, 5), (0.76, -5))], 1.5), 120), 1)])
add('divider-flower', 'Flower divider', 'floral bloom spring wedding', [
    fill(both(rule(0, 88, 14, 1.4), 120), 0),
    fill(''.join(place(petal(13, 8, 1), 120, 14, 72 * i - 90) for i in range(5)), 1),
    fill(ellipse(120, 14, 3.4), 0),
    fill(both(place(leaf(17, 7), 107, 14, 196) + place(leaf(17, 7), 107, 14, 164), 120), 0)])
add('divider-wheat', 'Wheat ears', 'harvest farm grain agriculture nature', [
    line('M20 11L220 11', 0, 1.2), fill(both(''.join(place(leaf(11, 5.4, 0.04 * s), 28 + 9 * i, 11, 180 + 30 * s)
                                                     for i in range(8) for s in (1, -1))
                                                     + place(leaf(13, 5), 26, 11, 180), 120), 1),
    fill(diamond(120, 11, 4.4), 0)])
add('divider-toran', 'Festival garland', 'indian toran mango leaves flowers diwali', [
    line(trace(lambda t: (t, 3 + 7 * abs(math.sin(math.pi * t / 60)) ** 1.0), 0.6, 239.4, 240, 0.08), 1, 1.4),
    fill(''.join(place(leaf(17, 7), x, 3 + 7 * abs(math.sin(math.pi * x / 60)), 90)
                 for x in range(10, 240, 10) if x % 60), 0),
    fill(''.join(ellipse(x, 4, 4) for x in range(4, 245, 58)), 1)])

# ── Scrolls and pen strokes ─────────────────────────────────────────────────

long_, a = scroll(116, 22, 178, 74, 12, 3.8, way=-1, lean=0.12, ball=2.1)
short, b = scroll(116, 22, 196, 34, 8, 3, way=1, lean=0.1, ball=1.7, end=2)
add('divider-scroll', 'Scroll divider', 'swirl ornate elegant classic', [
    fill(both(long_ + short + scroll(*a.at(0.4)[:2], a.at(0.4)[2] + 24, 12, 6, 2.2, ball=1.4, end=1.8, degrees=400)[0],
              120), 0),
    fill(ellipse(120, 22, 4.2), 1), fill(both(sprig(a, 0.14, 0.34, 3, 10, 4.4, sides='r', open_=34), 120), 1)])
add('divider-swirl', 'Swirl', 'curl elegant script under name', [
    fill(both(scroll(121, 20, 168, 86, 11, 3.6, way=1, lean=-0.4, degrees=420)[0], 120), 0),
    fill(both(scroll(121, 20, 152, 30, 7, 2.6, way=-1, lean=0.8, degrees=400, end=1.8)[0], 120), 1),
    fill(diamond(120, 20, 5), 1)])
add('divider-curls', 'Thin curls', 'line simple elegant swirl', [
    line(both(curl(114, 14, 180, 72, 9, 2.4, 400).line(), 120), 0, 1.4),
    line(both(curl(114, 14, 180, 40, 6, 1.8, 380, way=-1).line(), 120), 0, 1.1), fill(ellipse(120, 14, 3), 1)])
stroke = bent(8, 24, -8, [(110, 0.05, 0.15), (106, 0.05, -0.35)])
add('flourish-underline', 'Pen underline', 'swash signature stroke script name under', [
    fill(stroke.brush(swell(4.4, 0.4, 0.55)), 0),
    fill(bent(212, 25, 176, [(60, -0.02, 0.05), (60, 0.05, 0.1)]).brush(swell(2, 0.3, 0.4)), 1)])
add('flourish-swash', 'Long swash', 'calligraphy signature stroke script name under', [
    fill(scroll(20, 20, 4, 196, 10, 4, way=-1, lean=-0.03, degrees=400, peak=0.3)[0], 0),
    fill(scroll(196, 27, 183, 150, 7, 2.4, way=1, lean=0.03, degrees=400, peak=0.3)[0], 1)])
wide, a = scroll(120, 24, 172, 92, 9, 3.4, way=-1, lean=0.24, degrees=430, ball=1.8)
add('flourish-loops', 'Winged flourish', 'swash calligraphy script swirl under', [
    fill(both(wide + scroll(120, 24, 188, 62, 7, 2.6, way=1, lean=-0.2, degrees=420, ball=1.5, end=2)[0], 120), 0),
    fill(both(scroll(120, 24, 180, 34, 5, 2, way=-1, lean=0.6, degrees=380, end=1.6)[0], 120), 1),
    fill(diamond(120, 24, 4.4), 1)])
side, a = scroll(96, 32, 188, 46, 14, 4, way=1, lean=0.1, ball=2.2)
add('flourish-side', 'Side flourish', 'swirl calligraphy ornate beside name', [
    fill(side + scroll(96, 34, 170, 30, 9, 3.2, way=-1, lean=-0.4, ball=1.8, end=2)[0], 0),
    fill(sprig(a, 0.12, 0.34, 3, 11, 5, sides='l', open_=34), 1), fill(ellipse(97, 33, 3.4), 1)])
