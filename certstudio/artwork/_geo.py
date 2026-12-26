"""
certstudio/artwork/_geo.py — the geometry the artwork is computed with (UPG-803).

Every shape and artwork is made by small functions, not typed in. A path is an
SVG string with absolute M, L, C and Z only. Curves are worked out finely as
points and then fitted with as few cubic curves as keep them true, so a path
is smooth and short.
"""
import math
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from ..svgpath import bounds, segments

KAPPA = 0.5522847498
Point = Tuple[float, float]


# ── Writing and moving paths ────────────────────────────────────────────────

def _n(v: float, places: int) -> str:
    # the small push makes a number on the border round the same way on every computer
    text = f'{v + 1e-7:.{places}f}'
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    if text.startswith('0.'):
        text = text[1:]
    elif text.startswith('-0.'):
        text = '-' + text[2:]
    return '0' if text in ('-0', '', '-') else text


def write(segs, places: int = 3) -> str:
    return ''.join(c + ' '.join(_n(v, places) for v in vs) for c, vs in segs)


def tidy(d: str, places: int = 2) -> str:
    """The finished path: plain commands and short numbers."""
    return write(segments(d), places)


def tf(d: str, a=1.0, b=0.0, c=0.0, e=1.0, dx=0.0, dy=0.0) -> str:
    """The path through the matrix (a b c e dx dy)."""
    out = []
    for command, v in segments(d):
        out.append((command, tuple(n for i in range(0, len(v), 2)
                                   for n in (a * v[i] + c * v[i + 1] + dx, b * v[i] + e * v[i + 1] + dy))))
    return write(out, 4)


def move(d: str, dx: float, dy: float = 0) -> str:
    return tf(d, dx=dx, dy=dy)


def scale(d: str, sx: float, sy: Optional[float] = None, cx: float = 0, cy: float = 0) -> str:
    sy = sx if sy is None else sy
    return tf(d, sx, 0, 0, sy, cx - sx * cx, cy - sy * cy)


def turn(d: str, degrees: float, cx: float = 0, cy: float = 0) -> str:
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return tf(d, c, s, -s, c, cx - c * cx + s * cy, cy - s * cx - c * cy)


def reverse(d: str) -> str:
    """The path drawn the other way round. A mirrored path is, so that it adds
    to what it lies over instead of cutting a hole in it."""
    out, run = [], []

    def close():
        if not run:
            return
        points = [(c, v) for c, v in run if c != 'Z']
        ends = [v[-2:] for _, v in points]
        out.append(('M', ends[-1]))
        for i in range(len(points) - 1, 0, -1):
            command, v = points[i]
            out.append(('L', ends[i - 1]) if command == 'L' else ('C', (*v[2:4], *v[:2], *ends[i - 1])))
        if run[-1][0] == 'Z':
            out.append(('Z', ()))
        run.clear()

    for command, v in segments(d):
        if command == 'M':
            close()
        run.append((command, v))
    close()
    return write(out, 4)


def flip(d: str, x: Optional[float] = None, y: Optional[float] = None) -> str:
    """Mirrored left to right about x, or top to bottom about y."""
    if x is not None:
        d = reverse(tf(d, -1, 0, 0, 1, 2 * x, 0))
    if y is not None:
        d = reverse(tf(d, 1, 0, 0, -1, 0, 2 * y))
    return d


def swap(d: str) -> str:
    """Mirrored in the diagonal: x and y change places."""
    return reverse(tf(d, 0, 1, 1, 0))


def place(d: str, x: float, y: float, degrees: float = 0, size: float = 1) -> str:
    """The path sized, turned about 0, 0 and moved there."""
    return move(turn(scale(d, size), degrees), x, y)


def around(d: str, n: int, cx: float, cy: float, start: float = 0) -> str:
    """The path n times round a middle."""
    return ''.join(turn(d, start + 360 * i / n, cx, cy) for i in range(n))


def both(d: str, x: float) -> str:
    """The path and its mirror image about x."""
    return d + flip(d, x=x)


# ── Straight and round ──────────────────────────────────────────────────────

def poly(points: Iterable[Point], close: bool = True) -> str:
    points = list(points)
    return write([('M', points[0])] + [('L', p) for p in points[1:]] + ([('Z', ())] if close else []), 4)


def clipped(points: Iterable[Point], x0: float = 0, y0: float = 0, x1: float = 842, y1: float = 595) -> str:
    """The part of a polygon inside a box; the page, unless another box is given."""
    points = list(points)
    for axis, limit, sign in ((0, x0, 1), (0, x1, -1), (1, y0, 1), (1, y1, -1)):
        out = []
        for i, p in enumerate(points):
            q = points[i - 1]
            inside, before = sign * (p[axis] - limit) >= 0, sign * (q[axis] - limit) >= 0
            if inside != before:
                t = (limit - q[axis]) / (p[axis] - q[axis])
                out.append((q[0] + (p[0] - q[0]) * t, q[1] + (p[1] - q[1]) * t))
            if inside:
                out.append(p)
        points = out
    return poly(points) if len(points) > 2 else ''


def rect(x: float, y: float, w: float, h: float, r: float = 0) -> str:
    if r <= 0:
        return poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
    return rounded([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], min(r, w / 2, h / 2))


def ellipse(cx: float, cy: float, rx: float, ry: Optional[float] = None, back: bool = False) -> str:
    ry = rx if ry is None else ry
    kx, ky = rx * KAPPA, ry * KAPPA
    d = write([('M', (cx + rx, cy)), ('C', (cx + rx, cy + ky, cx + kx, cy + ry, cx, cy + ry)),
               ('C', (cx - kx, cy + ry, cx - rx, cy + ky, cx - rx, cy)),
               ('C', (cx - rx, cy - ky, cx - kx, cy - ry, cx, cy - ry)),
               ('C', (cx + kx, cy - ry, cx + rx, cy - ky, cx + rx, cy)), ('Z', ())], 4)
    return reverse(d) if back else d


def ring(cx: float, cy: float, outer: float, inner: float) -> str:
    """A ring with a real hole: the inner circle runs the other way."""
    return ellipse(cx, cy, outer) + ellipse(cx, cy, inner, back=True)


def arc(cx: float, cy: float, r: float, a0: float, a1: float, ry: Optional[float] = None, join: str = 'M') -> str:
    """An open arc from angle a0 to a1 (0 right, 90 down); join 'L' goes on from a path before it."""
    ry = r if ry is None else ry
    n = max(1, math.ceil(abs(a1 - a0) / 60 - 1e-9))
    step = math.radians((a1 - a0) / n)
    k = 4 / 3 * math.tan(step / 4)
    a = math.radians(a0)
    segs = [(join, (cx + r * math.cos(a), cy + ry * math.sin(a)))]
    for _ in range(n):
        b = a + step
        segs.append(('C', (cx + r * (math.cos(a) - k * math.sin(a)), cy + ry * (math.sin(a) + k * math.cos(a)),
                           cx + r * (math.cos(b) + k * math.sin(b)), cy + ry * (math.sin(b) - k * math.cos(b)),
                           cx + r * math.cos(b), cy + ry * math.sin(b))))
        a = b
    return write(segs, 4)


def band(cx: float, cy: float, outer: float, inner: float, a0: float, a1: float) -> str:
    """A piece of a ring."""
    return arc(cx, cy, outer, a0, a1) + arc(cx, cy, inner, a1, a0, join='L') + 'Z'


def wedge(cx: float, cy: float, r: float, a0: float, a1: float) -> str:
    return arc(cx, cy, r, a0, a1) + f'L{_n(cx, 4)} {_n(cy, 4)}Z'


def at(cx: float, cy: float, r: float, degrees: float) -> Point:
    a = math.radians(degrees)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def regular(cx: float, cy: float, n: int, r: float, first: float = -90) -> List[Point]:
    return [at(cx, cy, r, first + 360 * i / n) for i in range(n)]


def star(cx: float, cy: float, n: int, outer: float, inner: float, first: float = -90) -> List[Point]:
    return [at(cx, cy, inner if i % 2 else outer, first + 180 * i / n) for i in range(2 * n)]


def rounded(points: Sequence[Point], r, close: bool = True) -> str:
    """A polygon with rounded corners; r is one radius or one for each corner."""
    points = [np.array(p, float) for p in points]
    n = len(points)
    radii = list(r) if isinstance(r, (list, tuple)) else [r] * n
    segs = []
    for i, p in enumerate(points):
        if not close and i in (0, n - 1):
            segs.append(('M' if not segs else 'L', tuple(p)))
            continue
        before, after = points[i - 1] - p, points[(i + 1) % n] - p
        la, lb = np.hypot(*before), np.hypot(*after)
        if radii[i] <= 0 or la < 1e-9 or lb < 1e-9:
            segs.append(('M' if not segs else 'L', tuple(p)))
            continue
        ua, ub = before / la, after / lb
        half = math.acos(max(-1.0, min(1.0, float(ua @ ub)))) / 2
        cut = min(radii[i] / max(math.tan(half), 1e-6), la / 2, lb / 2)
        radius = cut * math.tan(half)
        sweep = math.pi - 2 * half
        k = 4 / 3 * math.tan(sweep / 4) * radius
        a, b = p + ua * cut, p + ub * cut
        segs.append(('M' if not segs else 'L', tuple(a)))
        segs.append(('C', tuple(a - ua * k) + tuple(b - ub * k) + tuple(b)))
    return write(segs + ([('Z', ())] if close else []), 4)


# ── Fitting curves to points ────────────────────────────────────────────────

def _unit(v):
    length = math.hypot(v[0], v[1])
    return v / length if length > 1e-12 else np.array([1.0, 0.0])


def _bezier(points, u, t1, t2):
    first, last = points[0], points[-1]
    b0, b1, b2, b3 = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u ** 2 * (1 - u), u ** 3
    a1, a2 = b1[:, None] * t1, b2[:, None] * t2
    rest = points - ((b0 + b1)[:, None] * first + (b2 + b3)[:, None] * last)
    c00, c01, c11 = (a1 * a1).sum(), (a1 * a2).sum(), (a2 * a2).sum()
    x0, x1 = (a1 * rest).sum(), (a2 * rest).sum()
    det = c00 * c11 - c01 * c01
    span = math.hypot(*(last - first))
    if abs(det) > 1e-12:
        al, ar = (x0 * c11 - x1 * c01) / det, (c00 * x1 - c01 * x0) / det
    else:
        al = ar = span / 3
    if al < 1e-4 * span or ar < 1e-4 * span or al > 4 * span or ar > 4 * span:
        al = ar = span / 3
    return np.array([first, first + t1 * al, last + t2 * ar, last])


def _on(b, u):
    v = 1 - u
    return ((v ** 3)[:, None] * b[0] + (3 * u * v * v)[:, None] * b[1] + (3 * u * u * v)[:, None] * b[2]
            + (u ** 3)[:, None] * b[3])


def _fit(points, t1, t2, error, out):
    if len(points) == 2:
        d = math.hypot(*(points[1] - points[0])) / 3
        out.append(np.array([points[0], points[0] + t1 * d, points[1] + t2 * d, points[1]]))
        return
    steps = np.hypot(*np.diff(points, axis=0).T)
    u = np.concatenate([[0], np.cumsum(steps)])
    u = u / u[-1] if u[-1] > 0 else np.linspace(0, 1, len(points))
    for _ in range(5):
        b = _bezier(points, u, t1, t2)
        off = _on(b, u) - points
        far = (off * off).sum(1)
        worst = int(far.argmax())
        if far[worst] <= error * error:
            out.append(b)
            return
        if far[worst] > 30 * error * error:
            break
        d1 = 3 * (b[1:] - b[:-1])
        d2 = 2 * (d1[1:] - d1[:-1])
        v = 1 - u
        q1 = (v * v)[:, None] * d1[0] + (2 * u * v)[:, None] * d1[1] + (u * u)[:, None] * d1[2]
        q2 = v[:, None] * d2[0] + u[:, None] * d2[1]
        below = (q1 * q1).sum(1) + (off * q2).sum(1)
        u = np.clip(u - np.where(np.abs(below) > 1e-12, (off * q1).sum(1) / np.where(below == 0, 1, below), 0), 0, 1)
        if (np.diff(u) < 0).any():
            break
    middle = min(max(worst, 1), len(points) - 2)
    t = _unit(points[middle - 1] - points[middle + 1])
    _fit(points[:middle + 1], t1, t, error, out)
    _fit(points[middle:], -t, t2, error, out)


def fit(points, error: float = 0.05, join: str = 'M', close: bool = False) -> str:
    """Smooth cubic curves through these points. With close, one smooth loop."""
    points = np.asarray(points, float)
    keep = np.concatenate([[True], np.hypot(*np.diff(points, axis=0).T) > 1e-6])
    points = points[keep]
    out: list = []
    if close:
        if np.hypot(*(points[0] - points[-1])) > 1e-6:
            points = np.vstack([points, points[:1]])
        t = _unit(points[1] - points[-2])
        _fit(points, t, -t, error, out)
    else:
        _fit(points, _unit(points[1] - points[0]), _unit(points[-2] - points[-1]), error, out)
    segs = [(join, tuple(points[0]))] + [('C', tuple(b[1]) + tuple(b[2]) + tuple(b[3])) for b in out]
    return write(segs + ([('Z', ())] if close else []), 4)


def trace(fn: Callable[[float], Point], t0: float = 0, t1: float = 1, n: int = 160, error: float = 0.05,
          close: bool = False, join: str = 'M') -> str:
    """The curve of a function of t."""
    return fit([fn(t0 + (t1 - t0) * i / n) for i in range(n + 1)], error, join, close)


def swing(fn: Callable[[float], Point], n: int, close: bool = False) -> str:
    """The curve of fn(0 … 1) in exactly n pieces that run in its own direction
    at every joint: short, for even waves."""
    step, eps = 1 / n, 1e-5
    spots = [np.asarray(fn(i * step), float) for i in range(n + 1)]
    runs = [(np.asarray(fn(i * step + eps), float) - np.asarray(fn(i * step - eps), float)) / (2 * eps) * step / 3
            for i in range(n + 1)]
    segs = [('M', tuple(spots[0]))]
    segs += [('C', (*(spots[i] + runs[i]), *(spots[i + 1] - runs[i + 1]), *spots[i + 1])) for i in range(n)]
    return write(segs + ([('Z', ())] if close else []), 4)


def wave(cx: float, cy: float, fn: Callable[[float], float], n: int = 360, error: float = 0.04) -> str:
    """A closed curve whose distance from the middle is fn(angle in degrees)."""
    return trace(lambda t: at(cx, cy, fn(t), t - 90), 0, 360, n, error, close=True)


def scallops(cx: float, cy: float, n: int, r: float, depth: float = 1.0, inward: bool = False) -> str:
    """A seal's edge of n round bumps; r is the distance to the points between them."""
    half = math.pi / n
    chord = 2 * r * math.sin(half)
    small = chord / 2 / max(0.05, min(depth, 1))
    points = regular(cx, cy, n, r, -90 - 180 / n)
    d = f'M{_n(points[0][0], 4)} {_n(points[0][1], 4)}'
    for i in range(n):
        x, y = points[(i + 1) % n]
        d += f'A{small:.4f} {small:.4f} 0 0 {0 if inward else 1} {_n(x, 4)} {_n(y, 4)}'
    return write(segments(d + 'Z'), 4)


# ── Strokes with a changing width ───────────────────────────────────────────

class Stem:
    """A curved line as fine points: the middle of a stroke, a stem or a scroll."""

    def __init__(self, points):
        self.p = np.asarray(points, float)
        steps = np.hypot(*np.diff(self.p, axis=0).T)
        self.s = np.concatenate([[0], np.cumsum(steps)])
        self.long = float(self.s[-1])
        d = np.gradient(self.p, axis=0)
        self.a = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))

    def at(self, t: float) -> Tuple[float, float, float]:
        """(x, y, direction in degrees) at t, 0…1 along the length."""
        s = t * self.long
        return (float(np.interp(s, self.s, self.p[:, 0])), float(np.interp(s, self.s, self.p[:, 1])),
                math.degrees(float(np.interp(s, self.s, self.a))))

    def beside(self, t: float, off: float) -> Tuple[float, float, float]:
        """The same, `off` to the right of the way it runs."""
        x, y, a = self.at(t)
        r = math.radians(a)
        return x - math.sin(r) * off, y + math.cos(r) * off, a

    def line(self, error: float = 0.05) -> str:
        return fit(self.p, error)

    def brush(self, width, error: float = 0.05, t0: float = 0, t1: float = 1, ends: str = 'pp') -> str:
        """An outline around the line. width is a number or a function of t (the
        full width there); ends: p pointed or cut straight, r round."""
        n = max(24, int(len(self.p) * (t1 - t0)))
        fn = width if callable(width) else (lambda _t: width)
        left, right = [], []
        for i in range(n + 1):
            t = t0 + (t1 - t0) * i / n
            w = fn(t) / 2
            x, y, _a = self.beside(t, -w)
            left.append((x, y))
            x, y, _a = self.beside(t, w)
            right.append((x, y))
        d = fit(left, error)
        for end, t, points, side in ((ends[1], t1, right[::-1], -1), (ends[0], t0, None, 1)):
            w = fn(t) / 2
            if end == 'r' and w > 0.01:
                x, y, a = self.at(t)
                start = a - 90 if side < 0 else a + 90
                d += arc(x, y, w, start, start + 180, join='L')
            if points is not None:
                d += fit(points, error, join='L')
        return d + 'Z'


def bent(x: float, y: float, heading: float, parts: Sequence[Tuple[float, float, float]], step: float = 0.4) -> Stem:
    """A line that starts at x, y in this direction and bends as told: each part
    is (length, degrees per unit at its start, at its end). A steady change of
    bending is what makes a scroll look drawn by hand."""
    points = [(x, y)]
    a = math.radians(heading)
    for length, k0, k1 in parts:
        n = max(4, int(length / step))
        ds = length / n
        for i in range(n):
            k = math.radians(k0 + (k1 - k0) * (i + 0.5) / n)
            a += k * ds / 2
            x, y = x + math.cos(a) * ds, y + math.sin(a) * ds
            a += k * ds / 2
            points.append((x, y))
    return Stem(points)


def along(d: str, n: int = 40) -> Stem:
    """The line of an open path, as a stem."""
    points, here = [], None
    for command, v in segments(d):
        if command in 'ML':
            if command == 'L' and here is not None:
                points += [(here[0] + (v[0] - here[0]) * i / n, here[1] + (v[1] - here[1]) * i / n)
                           for i in range(1, n + 1)]
            else:
                points.append(v)
            here = v
        elif command == 'C':
            u = np.linspace(0, 1, n + 1)[1:]
            points += [tuple(p) for p in _on(np.array([here, v[:2], v[2:4], v[4:]], float), u)]
            here = v[4:]
    return Stem(points)


def swell(most: float, least: float = 0.0, peak: float = 0.5, power: float = 1.0) -> Callable[[float], float]:
    """A width that grows to `most` at `peak` and falls to `least` at both ends."""
    def width(t):
        u = t / peak if t < peak else (1 - t) / (1 - peak)
        return least + (most - least) * math.sin(math.pi / 2 * max(0.0, min(1.0, u))) ** power
    return width


def taper(first: float, last: float, power: float = 1.0) -> Callable[[float], float]:
    return lambda t: last + (first - last) * (1 - t) ** power


# ── Leaves and petals (their foot at 0, 0, pointing right) ──────────────────

def leaf(length: float, width: float, bend: float = 0.0, belly: float = 0.42, tip: float = 0.0) -> str:
    """A pointed leaf; bend curves its tip down (or up when negative)."""
    w, b, y = width / 2, belly * length, bend * length
    return write([('M', (0, 0)), ('C', (b * 0.35, -w * 1.1, b * 1.25, -w * 1.25, length * 0.78, -w * 0.45 + y * 0.45)),
                  ('C', (length * 0.88, -w * 0.18 + y * 0.66, length * 0.96, y * 0.86, length, y + tip)),
                  ('C', (length * 0.9, w * 0.35 + y * 0.92, length * 0.8, w * 0.72 + y * 0.62,
                         length * 0.62, w * 0.98 + y * 0.32)),
                  ('C', (length * 0.42, w * 1.2 + y * 0.08, b * 0.4, w * 0.9, 0, 0)), ('Z', ())], 4)


def petal(length: float, width: float, round_: float = 0.6) -> str:
    """A symmetrical petal: round_ 0 is pointed like a lotus, 1 a round end."""
    w = width / 2
    x1, y1 = length * (0.28 + 0.1 * round_), w * (1.55 - 0.3 * round_)
    x2, y2 = length * (0.72 + 0.28 * round_), w * (1.05 + 0.42 * round_)
    return write([('M', (0, 0)), ('C', (x1, -y1, x2, -y2, length, 0)), ('C', (x2, y2, x1, y1, 0, 0)), ('Z', ())], 4)


def drop(length: float, width: float) -> str:
    """A drop: pointed at 0, 0, round at its far end."""
    r = width / 2
    c = length - r
    a = math.degrees(math.acos(min(1, r / c))) if c > r else 60
    x, y = at(c, 0, r, 180 + a)
    return f'M0 0L{x:.4f} {y:.4f}' + arc(c, 0, r, 180 + a, 540 - a, join='L') + 'Z'


# ── An artwork ──────────────────────────────────────────────────────────────

NAVY, GOLD = '#0c1240', '#c9a020'


def fill(d: str, slot=0, o: float = 1, e: bool = False) -> list:
    more = {**({'o': o} if o < 1 else {}), **({'e': 1} if e else {})}
    return [d, slot, None, 0] + ([more] if more else [])


def line(d: str, slot=0, width: float = 1, o: float = 1, cap: str = 'r') -> list:
    more = {**({'o': o} if o < 1 else {}), **({'cap': cap} if cap != 'b' else {})}
    return [d, None, slot, width] + ([more] if more else [])


def dots(points: Iterable[Point], slot=0, r: float = 1, o: float = 1) -> list:
    """Many round dots of one size, as lines of almost no length with round ends: an eighth of the size of circles."""
    return line(''.join(f'M{x:.2f} {y:.2f}L{x + 0.1:.2f} {y:.2f}' for x, y in points), slot, 2 * r, o)


def extent(parts: list) -> Tuple[float, float, float, float]:
    """The box round these parts, with the width of their lines."""
    boxes = [(bounds(p[0]), p[3] / 2 if p[2] is not None else 0) for p in parts]
    return (min(b[0] - w for b, w in boxes), min(b[1] - w for b, w in boxes),
            max(b[2] + w for b, w in boxes), max(b[3] + w for b, w in boxes))


def cropped(parts: list, pad: float = 0) -> Tuple[Tuple[float, float], list]:
    """(size, parts) of a drawing moved so that its box starts at 0, 0."""
    x0, y0, x1, y1 = extent(parts)
    return (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), [[move(p[0], pad - x0, pad - y0)] + p[1:] for p in parts]


def art(key: str, name: str, words: str, cat: str, vb: Sequence[float], parts: list, colours=(NAVY, GOLD),
        places: Optional[int] = None) -> dict:
    """A finished artwork as library.py describes it. Neighbouring parts with
    the same paint are put together; colours nothing is drawn with are left out."""
    places = places or (1 if max(vb) >= 90 else 2)
    out: List[list] = []
    for part in parts:
        d, rest = tidy(part[0], places), part[1:]
        both_ways = rest[0] is not None and rest[1] is not None
        plain = not both_ways and not (len(rest) > 3 and (rest[3].get('e') or rest[3].get('o')))
        if out and plain and out[-1][1:] == rest:
            out[-1][0] += d
        else:
            out.append([d] + rest)
    used = [v for p in out for v in p[1:3] if isinstance(v, int)]
    return {'id': key, 'n': name, 'k': words, 'cat': cat, 'vb': [round(v, 2) for v in vb],
            'c': list(colours)[:max(used, default=-1) + 1], 'p': out}


def shape(key: str, name: str, words: str, cat: str, d: str, e: bool = False, places: int = 2) -> dict:
    """A finished shape in its 100 × 100 box."""
    return {'id': key, 'n': name, 'k': words, 'cat': cat, 'd': tidy(d, places), **({'e': 1} if e else {})}


def into(d: str, x: float = 0, y: float = 0, w: float = 100, h: float = 100, keep: bool = False) -> str:
    """The path stretched into this box, or fitted inside it with its proportions."""
    x0, y0, x1, y1 = bounds(d)
    sx, sy = w / (x1 - x0), h / (y1 - y0)
    if keep:
        sx = sy = min(sx, sy)
    dx, dy = x + (w - sx * (x1 - x0)) / 2, y + (h - sy * (y1 - y0)) / 2
    return tf(d, sx, 0, 0, sy, dx - sx * x0, dy - sy * y0)
