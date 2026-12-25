"""
certstudio/svgpath.py — SVG path data, made plain (UPG-800).

The artwork, the shapes and the outlines of a design are SVG paths. `plain`
turns any path (relative commands, arcs, quadratics, shorthands) into absolute
M, L, C and Z only, which is all that the two engines need to understand.
"""
import math
import re
from functools import lru_cache
from typing import List, Tuple

_NUMBER = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')
_COUNT = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'A': 7, 'Z': 0}
_ALLOWED = re.compile(r'^[MmLlHhVvCcSsQqTtAaZz0-9eE+\-.,\s]*$')
Segment = Tuple[str, Tuple[float, ...]]


class PathError(ValueError):
    pass


def _tokens(d: str):
    """(command, numbers) for each command; arc flags may be written without a space."""
    if not _ALLOWED.match(d):
        raise PathError("a path may hold only path commands and numbers")
    i, n, command, args = 0, len(d), None, []
    while i < n:
        ch = d[i]
        if ch in ' ,\t\r\n':
            i += 1
            continue
        if ch.isalpha() and ch not in 'eE':
            if command is not None:
                yield command, args
            command, args, i = ch, [], i + 1
            continue
        if command is None:
            raise PathError("a path starts with M")
        if command in 'Aa' and len(args) % 7 in (3, 4):      # a flag is one digit
            if ch not in '01':
                raise PathError("an arc's flag is 0 or 1")
            args.append(float(ch))
            i += 1
            continue
        m = _NUMBER.match(d, i)
        if not m:
            raise PathError(f"unexpected {ch!r} in a path")
        args.append(float(m.group()))
        i = m.end()
    if command is not None:
        yield command, args


def _arc(x0, y0, rx, ry, turn, large, sweep, x, y) -> List[Tuple[float, ...]]:
    """An elliptical arc as cubic curves (the SVG specification's conversion)."""
    if rx == 0 or ry == 0 or (x0 == x and y0 == y):
        return [(x0, y0, x, y, x, y)]
    rx, ry, phi = abs(rx), abs(ry), math.radians(turn % 360)
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    xp, yp = cos * dx + sin * dy, -sin * dx + cos * dy
    grow = xp * xp / (rx * rx) + yp * yp / (ry * ry)
    if grow > 1:
        rx, ry = rx * math.sqrt(grow), ry * math.sqrt(grow)
    top = rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp
    below = rx * rx * yp * yp + ry * ry * xp * xp
    k = math.sqrt(max(0.0, top / below)) if below else 0.0
    if bool(large) == bool(sweep):
        k = -k
    cxp, cyp = k * rx * yp / ry, -k * ry * xp / rx
    cx, cy = cos * cxp - sin * cyp + (x0 + x) / 2, sin * cxp + cos * cyp + (y0 + y) / 2
    start = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
    sweep_by = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx) - start
    if sweep and sweep_by < 0:
        sweep_by += 2 * math.pi
    elif not sweep and sweep_by > 0:
        sweep_by -= 2 * math.pi
    pieces = max(1, math.ceil(abs(sweep_by) / (math.pi / 2) - 1e-9))
    step = sweep_by / pieces
    t = 4 / 3 * math.tan(step / 4)
    out = []
    for i in range(pieces):
        a, b = start + i * step, start + (i + 1) * step

        def at(px, py):
            return cx + cos * rx * px - sin * ry * py, cy + sin * rx * px + cos * ry * py
        p1 = at(math.cos(a) - t * math.sin(a), math.sin(a) + t * math.cos(a))
        p2 = at(math.cos(b) + t * math.sin(b), math.sin(b) - t * math.cos(b))
        p3 = (x, y) if i == pieces - 1 else at(math.cos(b), math.sin(b))
        out.append(p1 + p2 + p3)
    return out


@lru_cache(maxsize=4096)
def segments(d: str) -> Tuple[Segment, ...]:
    """The path as absolute ('M', (x, y)), ('L', (x, y)), ('C', (x1, y1, x2, y2, x, y)) and ('Z', ())."""
    out: List[Segment] = []
    x = y = sx = sy = 0.0
    last_c = last_q = None
    for command, args in _tokens(d):
        upper, rel = command.upper(), command.islower()
        need = _COUNT[upper]
        if not out and upper != 'M':
            raise PathError("a path starts with M")
        if need == 0:
            if args:
                raise PathError("Z takes no numbers")
            out.append(('Z', ()))
            x, y, last_c, last_q = sx, sy, None, None
            continue
        if not args or len(args) % need:
            raise PathError(f"{command} needs {need} numbers")
        for i in range(0, len(args), need):
            v = args[i:i + need]
            ox, oy = (x, y) if rel else (0.0, 0.0)
            if upper == 'M' and i == 0:
                x, y = v[0] + ox, v[1] + oy
                sx, sy = x, y
                out.append(('M', (x, y)))
                last_c = last_q = None
            elif upper in 'ML':
                x, y = v[0] + ox, v[1] + oy
                out.append(('L', (x, y)))
                last_c = last_q = None
            elif upper == 'H':
                x = v[0] + ox
                out.append(('L', (x, y)))
                last_c = last_q = None
            elif upper == 'V':
                y = v[0] + oy
                out.append(('L', (x, y)))
                last_c = last_q = None
            elif upper in 'CS':
                if upper == 'C':
                    x1, y1, v = v[0] + ox, v[1] + oy, v[2:]
                else:
                    x1, y1 = (2 * x - last_c[0], 2 * y - last_c[1]) if last_c else (x, y)
                x2, y2, nx, ny = v[0] + ox, v[1] + oy, v[2] + ox, v[3] + oy
                out.append(('C', (x1, y1, x2, y2, nx, ny)))
                x, y, last_c, last_q = nx, ny, (x2, y2), None
            elif upper in 'QT':
                if upper == 'Q':
                    qx, qy, v = v[0] + ox, v[1] + oy, v[2:]
                else:
                    qx, qy = (2 * x - last_q[0], 2 * y - last_q[1]) if last_q else (x, y)
                nx, ny = v[0] + ox, v[1] + oy
                out.append(('C', (x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y),
                                  nx + 2 / 3 * (qx - nx), ny + 2 / 3 * (qy - ny), nx, ny)))
                x, y, last_q, last_c = nx, ny, (qx, qy), None
            else:
                nx, ny = v[5] + ox, v[6] + oy
                out.extend(('C', c) for c in _arc(x, y, v[0], v[1], v[2], v[3], v[4], nx, ny))
                x, y, last_c, last_q = nx, ny, None, None
    if not out:
        raise PathError("the path is empty")
    return tuple(out)


def number(v: float, places: int = 2) -> str:
    """A short number: 12.50 → 12.5, -0 → 0."""
    text = f'{v:.{places}f}'.rstrip('0').rstrip('.') if places else f'{v:.0f}'
    return '0' if text in ('-0', '') else text


def plain(d: str, places: int = 2) -> str:
    """The same path with absolute M, L, C and Z only, one space between everything."""
    return ' '.join(c + (' ' + ' '.join(number(v, places) for v in vs) if vs else '') for c, vs in segments(d))


def bounds(d: str) -> Tuple[float, float, float, float]:
    """(left, top, right, bottom) of the path's points and curve handles' real extent."""
    xs, ys, x, y = [], [], 0.0, 0.0
    for command, v in segments(d):
        if command in 'ML':
            x, y = v
            xs.append(x)
            ys.append(y)
        elif command == 'C':
            for axis, values in ((0, xs), (1, ys)):
                p0, p1, p2, p3 = ((x, y)[axis],) + v[axis::2]
                a, b, c = -p0 + 3 * p1 - 3 * p2 + p3, 2 * (p0 - 2 * p1 + p2), p1 - p0
                roots = []
                if abs(a) < 1e-12:
                    if abs(b) > 1e-12:
                        roots = [-c / b]
                else:
                    under = b * b - 4 * a * c
                    if under >= 0:
                        roots = [(-b + math.sqrt(under)) / (2 * a), (-b - math.sqrt(under)) / (2 * a)]
                for t in roots:
                    if 0 < t < 1:
                        values.append((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2
                                      + t ** 3 * p3)
                values.append(p3)
            x, y = v[4], v[5]
    if not xs:
        return 0.0, 0.0, 0.0, 0.0
    return min(xs), min(ys), max(xs), max(ys)
