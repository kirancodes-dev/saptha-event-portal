"""
certstudio/artwork/_motif.py — pieces that several artworks share: scrolls,
sprigs, flowers, lotuses, ribbon ends, foil and faceted stars (UPG-803).
"""
import math
from typing import Sequence

from ._geo import Stem, around, at, band, bent, ellipse, fill, leaf, move, petal, place, poly, star, turn, wedge


def curl(x, y, heading, run, radius, end=2.4, degrees=440.0, *, way=1, lean=0.0):
    """The stem of a scroll: it runs on for `run` and then curls up, its radius
    falling evenly from `radius` to `end`. way 1 turns right (clockwise), -1 left."""
    k0, k1 = lean + way * math.degrees(0.1 / radius), way * math.degrees(1 / radius)
    straight, bend = run - min(run * 0.6, radius * 1.6), min(run * 0.6, radius * 1.6)
    points = [tuple(p) for p in bent(x, y, heading, [(straight, lean, k0), (bend, k0, k1)]).p]
    a = math.radians(heading + straight * (lean + k0) / 2 + bend * (k0 + k1) / 2)
    x, y = points[-1]
    n = int(degrees / 3)
    for i in range(n):
        r = radius + (end - radius) * ((i + 0.5) / n) ** 0.8
        step = math.radians(degrees / n)
        a += way * step / 2
        x, y = x + math.cos(a) * r * step, y + math.sin(a) * r * step
        a += way * step / 2
        points.append((x, y))
    return Stem(points)


def scroll(x, y, heading, run, radius, wide, *, end=2.4, degrees=440.0, way=1, lean=0.0, ball=0.0, thin=0.5, peak=0.4):
    """(outline, stem) of a scroll drawn with a broad pen; ball is the drop it ends in."""
    stem = curl(x, y, heading, run, radius, end, degrees, way=way, lean=lean)
    d = stem.brush(lambda t: thin
                   + (wide - thin) * math.sin(math.pi * min(1, t ** (math.log(0.5) / math.log(peak)))) ** 0.8, 0.06)
    if ball:
        ex, ey, a = stem.at(1)
        d += ellipse(*at(ex, ey, ball * 0.6, a + 90 * way), ball)
    return d, stem


def sprig(stem: Stem, first: float, last: float, count: int, length: float, wide: float, *, open_=38.0, shrink=0.45,
          sides='lr', bend=0.1):
    """Leaves in pairs (or on one side, or by turns with 'x') along a stem, smaller towards its end."""
    out = ''
    for i in range(count):
        t = first + (last - first) * (i / (count - 1) if count > 1 else 0)
        size = 1 - shrink * (i / max(1, count - 1))
        x, y, a = stem.at(t)
        for side in ('l', 'r'):
            if sides == 'x':
                if (i % 2 == 0) != (side == 'l'):
                    continue
            elif side not in sides:
                continue
            way = -1 if side == 'l' else 1
            out += place(leaf(length * size, wide * size, bend * way * -1), x, y, a + way * open_)
    return out


def rose(cx, cy, r, main=0, accent=1, petals=5, centre=0.24):
    """A flat flower with a lighter inner ring and a dotted middle: parts for an art."""
    return [fill(around(move(turn(petal(r, r * 1.08, 1), 0), cx, cy), petals, cx, cy, -90), main),
            fill(around(move(petal(r * 0.62, r * 0.5, 0.5), cx, cy), petals, cx, cy, -90), accent),
            fill(ellipse(cx, cy, r * centre), main), fill(ellipse(cx, cy, r * centre * 0.5), accent)]


_LOTUS = (((-160, 0.86, 0.28), (-20, 0.86, 0.28), (-128, 0.92, 0.34), (-52, 0.92, 0.34), (-90, 1.0, 0.36)),
          ((-145, 0.8, 0.28), (-35, 0.8, 0.28), (-109, 0.86, 0.32), (-71, 0.86, 0.32)),
          ((-120, 0.55, 0.22), (-60, 0.55, 0.22), (-90, 0.62, 0.26)))


def lotus(cx, cy, size, main=0, accent=1, layers=3):
    """An open lotus on its foot, seen from the front."""
    return [fill(''.join(place(petal(size * s, size * w, 0.05), cx, cy, a) for a, s, w in group),
                 (main, accent, main)[n])
            for n, group in enumerate(_LOTUS[:layers])]


def lotus_lined(cx, cy, size, main=0, edge=1, width=1.4):
    """The same lotus in one colour, each petal with its own outline."""
    return [[place(petal(size * s, size * w, 0.05), cx, cy, a), main, edge, width] for group in _LOTUS
            for a, s, w in group]


def beads(points: Sequence, r) -> str:
    return ''.join(ellipse(x, y, r if not callable(r) else r(i)) for i, (x, y) in enumerate(points))


def facets(cx, cy, n, outer, inner, first=-90.0):
    """(light side, dark side) of a star cut like a gem."""
    p = star(cx, cy, n, outer, inner, first)
    light = ''.join(poly([(cx, cy), p[i], p[(i + 1) % (2 * n)]]) for i in range(0, 2 * n, 2))
    dark = ''.join(poly([(cx, cy), p[i - 1], p[i]]) for i in range(0, 2 * n, 2))
    return light, dark


def foil(cx, cy, r, inner=0.0, turns=2, first=-60.0, strength=0.42):
    """Light and shade running round a metal disc or ring in fine steps: parts to lay over its colour."""
    def level(a):
        far = math.radians(a - first)
        light = math.cos(far * turns) * 0.8 + math.cos(far * (turns + 1)) * 0.2
        return round(light * 9)

    pieces, start = {}, 0
    for a in range(2, 362, 2):
        if a == 360 or level(a) != level(start):
            pieces[level(start)] = pieces.get(level(start), '') + (
                band(cx, cy, r, inner, start, a) if inner else wedge(cx, cy, r, start, a))
            start = a
    return [fill(d, '#ffffff' if n > 0 else '#000000', round(abs(n) / 9 * strength * (1 if n > 0 else 0.55), 2))
            for n, d in sorted(pieces.items()) if n]


def tail(x, y, length, width, degrees, notch=0.35):
    """One end of a ribbon with a swallow-tail, hanging from x, y."""
    w = width / 2
    return place(poly([(0, -w), (length, -w), (length - width * notch, 0), (length, w), (0, w)]), x, y, degrees)
