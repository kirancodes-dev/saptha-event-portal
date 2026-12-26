"""
certstudio/importing/presets.py — PowerPoint's ready-made shapes as outlines.

`outlines(name, w, h, adjusted)` gives [(outline, filled, lined, shade), …] in the
box 0…w × 0…h; `shade` darkens (below 0) or lightens a part of a shape. The
formulas are those of the Office file format (ECMA-376); the numbers a user can
drag in PowerPoint arrive in `adjusted`, in 1/100000 of the shorter side.
"""
import math
from typing import Dict, List, Optional, Tuple

from ..layout import box_path, oval

Part = Tuple[list, bool, bool, float]


def closed(points) -> list:
    return [('M' if n == 0 else 'L', p) for n, p in enumerate(points)] + [('Z', ())]


def opened(points) -> list:
    return [('M' if n == 0 else 'L', p) for n, p in enumerate(points)]


def arc(x: float, y: float, rx: float, ry: float, start: float, sweep: float) -> Tuple[list, float, float]:
    """The curve from (x, y), which lies at `start` degrees on an ellipse, for `sweep` degrees; and where it ends."""
    def real(a):                                             # an angle seen on the ellipse → the one on its circle
        whole = math.floor(a / 360) * 360
        t = math.radians(a - whole)
        return whole + math.degrees(math.atan2(rx * math.sin(t), ry * math.cos(t))) % 360 if rx > 0 and ry > 0 else a
    if abs(sweep) >= 360:
        begin, turn = real(start), math.copysign(360, sweep)
    else:
        begin = real(start)
        turn = real(start + sweep) - begin
        if sweep > 0 and turn < 0:
            turn += 360
        elif sweep < 0 and turn > 0:
            turn -= 360
    cx, cy = x - rx * math.cos(math.radians(begin)), y - ry * math.sin(math.radians(begin))
    count = max(1, math.ceil(abs(turn) / 90 - 1e-9))
    step = math.radians(turn / count)
    k, out, a = 4 / 3 * math.tan(step / 4), [], math.radians(begin)
    for _n in range(count):
        b = a + step
        out.append(('C', (cx + rx * (math.cos(a) - k * math.sin(a)), cy + ry * (math.sin(a) + k * math.cos(a)),
                          cx + rx * (math.cos(b) + k * math.sin(b)), cy + ry * (math.sin(b) - k * math.cos(b)),
                          cx + rx * math.cos(b), cy + ry * math.sin(b))))
        a = b
    return out, cx + rx * math.cos(a), cy + ry * math.sin(a)


class Pen:
    """An outline drawn with the format's own steps."""

    def __init__(self):
        self.out, self.x, self.y = [], 0.0, 0.0

    def go(self, x, y):
        self.out.append(('M', (x, y)))
        self.x, self.y = x, y
        return self

    def to(self, *points):
        for x, y in points:
            self.out.append(('L', (x, y)))
            self.x, self.y = x, y
        return self

    def arc(self, rx, ry, start, sweep):
        made, self.x, self.y = arc(self.x, self.y, rx, ry, start, sweep)
        self.out.extend(made)
        return self

    def curve(self, *v):
        self.out.append(('C', tuple(v)))
        self.x, self.y = v[4], v[5]
        return self

    def quad(self, x1, y1, x, y):
        a, b = self.x, self.y
        return self.curve(a + 2 / 3 * (x1 - a), b + 2 / 3 * (y1 - b), x + 2 / 3 * (x1 - x), y + 2 / 3 * (y1 - y), x, y)

    def end(self):
        self.out.append(('Z', ()))
        return self


def _around(unit, w, h) -> list:
    """Points round a centre, made to fill the box."""
    xs, ys = [p[0] for p in unit], [p[1] for p in unit]
    left, top, wide, high = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    return closed([((x - left) / wide * w, (y - top) / high * h) for x, y in unit])


def _polygon(count, w, h, first=-90.0) -> list:
    return _around([(math.cos(math.radians(first + 360 * n / count)), math.sin(math.radians(first + 360 * n / count))) for n in range(count)], w, h)


def _star(count, inner, w, h) -> list:
    unit = []
    for n in range(count * 2):
        r, a = (inner if n % 2 else 1.0), math.radians(-90 + 180 * n / count)
        unit.append((r * math.cos(a), r * math.sin(a)))
    return _around(unit, w, h)


def _corners(w, h, kinds) -> list:
    """A box whose corners (from the top left, clockwise) are ('round' | 'cut', size)."""
    p = Pen()
    (_k, a), (kb, b), (kc, c), (kd, d) = kinds
    ka = kinds[0][0]
    p.go(a, 0).to((w - b, 0))
    for kind, r, spot, start in ((kb, b, (w, b), -90), (kc, c, (w - c, h), 0), (kd, d, (0, h - d), 90), (ka, a, (a, 0), 180)):
        if start == 0:
            p.to((w, h - c))
        elif start == 90:
            p.to((d, h))
        elif start == 180:
            p.to((0, a))
        if r > 0:
            p.arc(r, r, start, 90) if kind == 'round' else p.to(spot)
    return p.end().out


STARS = {'star4': (4, 12500), 'star5': (5, 19098), 'star6': (6, 28868), 'star7': (7, 34601), 'star8': (8, 37500), 'star10': (10, 42533),
         'star12': (12, 37500), 'star16': (16, 37500), 'star24': (24, 37500), 'star32': (32, 37500),
         'irregularSeal1': (12, 30000), 'irregularSeal2': (14, 32000)}
CORNERED = {                                                 # corner by corner: which number, what it is when none is given
    'round1Rect': ('round', (None, 0, None, None), (16667,)), 'round2SameRect': ('round', (0, 0, 1, 1), (16667, 0)),
    'round2DiagRect': ('round', (0, 1, 0, 1), (16667, 0)), 'snip1Rect': ('cut', (None, 0, None, None), (16667,)),
    'snip2SameRect': ('cut', (0, 0, 1, 1), (16667, 0)), 'snip2DiagRect': ('cut', (0, 1, 0, 1), (0, 16667))}
BOXES = ('rect', 'flowChartProcess', 'textRect', 'actionButtonBlank', 'flowChartPredefinedProcess', 'flowChartInternalStorage')
SAME = {'flowChartAlternateProcess': 'roundRect', 'flowChartConnector': 'ellipse', 'flowChartExtract': 'triangle', 'flowChartDecision': 'diamond',
        'flowChartPreparation': 'hexagon',
        'straightConnector1': 'line', 'flowChartOffpageConnector': 'homePlateDown', 'flowChartOr': 'ellipse',
        'flowChartSummingJunction': 'ellipse', 'flowChartPunchedTape': 'wave'}


def outlines(name: str, w: float, h: float, adjusted: Dict[str, float]) -> Optional[List[Part]]:
    """The shape's parts from back to front, or None when we don't know it."""
    name = SAME.get(name, name)
    short, hc, vc, r, b = min(w, h), w / 2, h / 2, w, h

    def a(number: int, default: float, most: float = 1e9) -> float:
        value = adjusted.get('adj' if number == 1 and 'adj' in adjusted else f'adj{number}', default)
        return min(most, max(0, value)) / 100000

    def one(outline, filled=True, lined=True):
        return [(outline, filled, lined, 0.0)]

    if name in BOXES:
        return one(box_path(0, 0, w, h))
    if name == 'roundRect':
        size = a(1, 16667, 50000) * short
        return one(box_path(0, 0, w, h, 'round', size) if size > 0 else box_path(0, 0, w, h))
    if name in ('ellipse', 'flowChartTerminator', 'smileyFace'):
        if name == 'flowChartTerminator':
            x = w * 3475 / 21600
            return one(Pen().go(x, 0).to((r - x, 0)).arc(x, vc, -90, 180).to((x, b)).arc(x, vc, 90, 180).end().out)
        if name == 'smileyFace':
            smile = Pen().go(w * 0.24, h * 0.72).quad(hc, h * 0.92, w * 0.76, h * 0.72).out
            eyes = [(oval(w * x - w * 0.052, h * 0.35 - h * 0.052, w * 0.104, h * 0.104), True, True, -0.2) for x in (0.34, 0.66)]
            return one(oval(0, 0, w, h)) + eyes + [(smile, False, True, 0.0)]
        return one(oval(0, 0, w, h))
    if name in STARS:
        count, inner = STARS[name]
        return one(_star(count, a(1, inner, 50000) * 2 if name.startswith('star') else inner / 50000, w, h))
    if name in CORNERED:
        kind, which, given = CORNERED[name]
        sizes = [a(n + 1, value, 50000) * short for n, value in enumerate(given)]
        return one(_corners(w, h, [(kind, 0.0 if n is None else sizes[n]) for n in which]))
    if name == 'snipRoundRect':
        return one(_corners(w, h, [('round', a(1, 16667, 50000) * short), ('cut', a(2, 16667, 50000) * short), ('cut', 0), ('cut', 0)]))
    if name == 'plaque':
        s = a(1, 16667, 50000) * short
        return one(box_path(0, 0, w, h, 'scoop', s) if s > 0 else box_path(0, 0, w, h))
    if name == 'triangle':
        return one(closed([(0, b), (a(1, 50000, 100000) * w, 0), (r, b)]))
    if name == 'rtTriangle':
        return one(closed([(0, b), (0, 0), (r, b)]))
    if name == 'flowChartMerge':
        return one(closed([(0, 0), (r, 0), (hc, b)]))
    if name in ('parallelogram', 'flowChartInputOutput'):
        x = w / 5 if name != 'parallelogram' else min(w, a(1, 25000) * short)
        return one(closed([(0, b), (x, 0), (r, 0), (r - x, b)]))
    if name == 'trapezoid':
        x = min(hc, a(1, 25000) * short)
        return one(closed([(0, b), (x, 0), (r - x, 0), (r, b)]))
    if name == 'nonIsoscelesTrapezoid':
        return one(closed([(0, b), (min(hc, a(1, 25000) * short), 0), (r - min(hc, a(2, 25000) * short), 0), (r, b)]))
    if name == 'flowChartManualOperation':
        return one(closed([(0, 0), (r, 0), (0.8 * w, b), (0.2 * w, b)]))
    if name == 'flowChartManualInput':
        return one(closed([(0, h / 5), (r, 0), (r, b), (0, b)]))
    if name == 'diamond':
        return one(closed([(0, vc), (hc, 0), (r, vc), (hc, b)]))
    if name in ('pentagon', 'heptagon', 'decagon', 'dodecagon'):
        count = {'pentagon': 5, 'heptagon': 7, 'decagon': 10, 'dodecagon': 12}[name]
        return one(_polygon(count, w, h, {10: 0, 12: -75}.get(count, -90)))
    if name == 'hexagon':
        x = min(hc, a(1, 25000) * short)
        return one(closed([(0, vc), (x, 0), (r - x, 0), (r, vc), (r - x, b), (x, b)]))
    if name == 'octagon':
        return one(_corners(w, h, [('cut', a(1, 29289, 50000) * short)] * 4))
    if name == 'plus':
        s = a(1, 25000, 50000) * short
        return one(closed([(0, s), (s, s), (s, 0), (r - s, 0), (r - s, s), (r, s), (r, b - s), (r - s, b - s), (r - s, b), (s, b), (s, b - s), (0, b - s)]))
    if name == 'homePlate':
        x = min(w, a(1, 50000) * short)
        return one(closed([(0, 0), (r - x, 0), (r, vc), (r - x, b), (0, b)]))
    if name == 'homePlateDown':
        return one(closed([(0, 0), (r, 0), (r, 0.8 * h), (hc, b), (0, 0.8 * h)]))
    if name == 'chevron':
        x = min(w, a(1, 50000) * short)
        return one(closed([(0, 0), (r - x, 0), (r, vc), (r - x, b), (0, b), (x, vc)]))
    if name in ('rightArrow', 'leftArrow', 'upArrow', 'downArrow', 'leftRightArrow', 'upDownArrow', 'notchedRightArrow', 'stripedRightArrow'):
        parts = one(_arrow(name, w, h, a))
        if name == 'stripedRightArrow':
            top, tall = vc - a(1, 50000, 100000) * vc, a(1, 50000, 100000) * h
            parts = [([(c, tuple(5 * short / 32 + n * (w - 5 * short / 32) / w if i % 2 == 0 else n for i, n in enumerate(v))) for c, v in o], f, l, s) for o, f, l, s in parts]
            parts += [(box_path(x * short, top, y * short, tall), True, True, 0.0) for x, y in ((0, 1 / 32), (1 / 16, 1 / 16))]
        return parts
    if name in ('wedgeRoundRectCallout', 'wedgeEllipseCallout'):
        return one(_callout(name, w, h, adjusted, short))
    if name in ('mathPlus', 'mathMultiply', 'mathMinus', 'mathEqual', 'bentArrow', 'uturnArrow', 'quadArrow'):
        return one(_signs(name, w, h, a, short))
    if name == 'frame':
        s = a(1, 12500, 50000) * short
        return one(box_path(0, 0, w, h) + closed([(s, s), (s, b - s), (r - s, b - s), (r - s, s)]))
    if name == 'halfFrame':
        y, x = a(1, 33333) * short, a(2, 33333) * short
        x, y = min(x, w), min(y, h - h * min(x, w) / w)
        return one(closed([(0, 0), (r, 0), (r - y * w / h, y), (x, y), (x, b - x * h / w), (0, b)]))
    if name == 'corner':
        y, x = min(h, a(1, 50000) * short), min(w, a(2, 50000) * short)
        return one(closed([(0, 0), (x, 0), (x, b - y), (r, b - y), (r, b), (0, b)]))
    if name == 'diagStripe':
        s = a(1, 50000, 100000)
        return one(closed([(0, h * s), (w * s, 0), (r, 0), (0, b)]))
    if name == 'donut':
        s = a(1, 25000, 50000) * short
        return one(oval(0, 0, w, h) + _backwards(oval(s, s, w - 2 * s, h - 2 * s)) if s < short / 2 else oval(0, 0, w, h))
    if name == 'noSmoking':
        s = a(1, 18750, 50000) * short
        ring = oval(0, 0, w, h) + _backwards(oval(s, s, w - 2 * s, h - 2 * s))
        t, dx, dy = math.atan2(h, w), hc - s, vc - s
        nx, ny, x, y = math.sin(t) * s / 2, -math.cos(t) * s / 2, math.cos(t) * dx * 0.97, math.sin(t) * dy * 0.97
        return one(ring) + one(closed([(hc - x + nx, vc - y + ny), (hc + x + nx, vc + y + ny), (hc + x - nx, vc + y - ny), (hc - x - nx, vc - y - ny)]))
    if name in ('arc', 'pie', 'chord', 'blockArc'):
        return _round(name, w, h, adjusted)
    if name == 'teardrop':
        reach = min(200000, max(0, adjusted.get('adj', 100000))) / 100000
        p = Pen().go(0, vc).arc(hc, vc, 180, 90)
        x, y = hc + hc * reach, vc - vc * reach
        p.quad((hc + x) / 2, 0, x, y).quad(r, (vc + y) / 2, r, vc).arc(hc, vc, 0, 90).arc(hc, vc, 90, 90)
        return one(p.end().out)
    if name == 'heart':
        x1, x2 = w * 49 / 48, w * 10 / 48
        p = Pen().go(hc, h / 4).curve(hc + x2, -h / 3, hc + x1, h / 4, hc, b).curve(hc - x1, h / 4, hc - x2, -h / 3, hc, h / 4)
        return one(p.end().out)
    if name == 'sun':
        inner = (50000 - min(46875, max(12500, adjusted.get('adj', 25000)))) / 100000
        parts = one(oval(hc - w * inner, vc - h * inner, 2 * w * inner, 2 * h * inner))
        for n in range(8):
            t, wide = math.radians(45 * n), math.radians(12)
            near = inner * 1.17
            parts += one(closed([(hc + w * near * math.cos(t - wide), vc + h * near * math.sin(t - wide)), (hc + hc * math.cos(t), vc + vc * math.sin(t)),
                                 (hc + w * near * math.cos(t + wide), vc + h * near * math.sin(t + wide))]))
        return parts
    if name == 'moon':
        depth = a(1, 50000, 87500) * short / short * w
        p = Pen().go(r, b).arc(w, vc, 90, 180)
        p.curve(depth + (w - depth) * 0.35, h * 0.16, depth, h * 0.32, depth, vc).curve(depth, h * 0.68, depth + (w - depth) * 0.35, h * 0.84, r, b)
        return one(p.end().out)
    if name == 'lightningBolt':
        spots = ((8472, 0), (12860, 6080), (11050, 6797), (16577, 12007), (14767, 12877), (21600, 21600), (10012, 14915), (12222, 13987), (5022, 9705),
                 (7602, 8382), (0, 3890))
        return one(closed([(x / 21600 * w, y / 21600 * h) for x, y in spots]))
    if name in ('cloud', 'cloudCallout'):
        steps = ((6753, 9190, -11429249, 7426832), (5333, 7267, -8646143, 5396714), (4365, 5945, -8748475, 5983381), (4857, 6595, -7859164, 7034504),
                 (5333, 7273, -4722533, 6541615), (6775, 9220, -2776035, 7816140), (5785, 7867, 37501, 6842000), (6752, 9215, 1347096, 6910353),
                 (7720, 10543, 3974558, 4542661), (4360, 5918, -16496525, 8804134), (4345, 5945, -14809710, 9151131))
        p = Pen().go(3900 / 43200 * w, 14370 / 43200 * h)
        for rx, ry, start, sweep in steps:
            p.arc(rx / 43200 * w, ry / 43200 * h, start / 60000, sweep / 60000)
        if name == 'cloudCallout':
            x, y = _tip(w, h, adjusted)
            return one(p.end().out) + [(oval(hc + (x - hc) * n - s * short, vc + (y - vc) * n - s * short, 2 * s * short, 2 * s * short), True, True, 0.0)
                                       for n, s in ((0.86, 0.06), (0.95, 0.04), (1.0, 0.02))]
        return one(p.end().out)
    if name in ('wave', 'doubleWave'):
        lift, count = a(1, 12500 if name == 'wave' else 6250, 20000) * h, 1 if name == 'wave' else 2
        p, wide = Pen().go(0, lift), w / count
        for n in range(count):
            p.curve(wide * (n + 1 / 3), lift - lift * 10 / 3, wide * (n + 2 / 3), lift + lift * 10 / 3, wide * (n + 1), lift)
        p.to((r, b - lift))
        for n in reversed(range(count)):
            p.curve(wide * (n + 2 / 3), b - lift + lift * 10 / 3, wide * (n + 1 / 3), b - lift - lift * 10 / 3, wide * n, b - lift)
        return one(p.end().out)
    if name in ('ribbon', 'ribbon2', 'ellipseRibbon', 'ellipseRibbon2'):
        return _ribbon(name, w, h, a)
    if name in ('horizontalScroll', 'verticalScroll'):
        return _scroll(name, w, h, a(1, 12500, 25000) * short)
    if name == 'can':
        y = min(h / 2, a(1, 25000) * short / 2)
        body = Pen().go(0, y).arc(hc, y, 180, -180).to((r, b - y)).arc(hc, y, 0, 180).end().out
        return one(body) + [(oval(0, 0, w, 2 * y), True, True, 0.2)]
    if name == 'cube':
        s = a(1, 25000, 100000) * short
        return one(closed([(0, s), (r - s, s), (r - s, b), (0, b)])) + [(closed([(0, s), (s, 0), (r, 0), (r - s, s)]), True, True, 0.2),
                                                                      (closed([(r - s, s), (r, 0), (r, b - s), (r - s, b)]), True, True, -0.2)]
    if name == 'bevel':
        s = a(1, 12500, 50000) * short
        inside = [(s, s), (r - s, s), (r - s, b - s), (s, b - s)]
        outside = [(0, 0), (r, 0), (r, b), (0, b)]
        return one(closed(inside)) + [(closed([outside[n], outside[(n + 1) % 4], inside[(n + 1) % 4], inside[n]]), True, True, shade)
                                      for n, shade in enumerate((0.2, -0.4, -0.2, 0.4))]
    if name == 'foldedCorner':
        s = a(1, 16667, 50000) * short
        return one(closed([(0, 0), (r, 0), (r, b - s), (r - s, b), (0, b)])) + [
            (closed([(r - s, b), (r - s + s / 5, b - s + s / 5), (r, b - s)]), True, True, -0.2)]
    if name == 'flowChartDocument':
        return one(Pen().go(0, 0).to((r, 0), (r, h * 17322 / 21600)).curve(hc, h * 17322 / 21600, hc, h * 23922 / 21600, 0, h * 20172 / 21600).end().out)
    if name == 'flowChartDelay':
        return one(Pen().go(0, 0).to((hc, 0)).arc(hc, vc, -90, 180).to((0, b)).end().out)
    if name in ('leftBracket', 'rightBracket', 'bracketPair', 'leftBrace', 'rightBrace', 'bracePair'):
        return _brackets(name, w, h, a)
    if name in ('line', 'lineInv'):
        return one(opened([(0, 0), (r, b)] if name == 'line' else [(0, b), (r, 0)]), False)
    if name.startswith('bentConnector'):
        x = adjusted.get('adj1', 50000) / 100000 * w
        return one(opened([(0, 0), (r, 0), (r, b)] if name.endswith('2') else [(0, 0), (x, 0), (x, b), (r, b)]), False)
    if name.startswith('curvedConnector'):
        x = adjusted.get('adj1', 50000) / 100000 * w
        p = Pen().go(0, 0)
        return one((p.quad(r, 0, r, b) if name.endswith('2') else p.quad(x, 0, x, vc).quad(x, b, r, b)).out, False)
    return None


def _backwards(outline: list) -> list:
    """The same ring the other way round, so that it is a hole."""
    points, out = [outline[0][1]], []
    for command, v in outline[1:]:
        if command == 'C':
            points.append(v)
    out.append(('M', tuple(points[-1][4:6]) if len(points) > 1 else points[0]))
    for n in range(len(points) - 1, 0, -1):
        v, before = points[n], points[n - 1][-2:]
        out.append(('C', (v[2], v[3], v[0], v[1], before[0], before[1])))
    return out + [('Z', ())]


def _arrow(name, w, h, a) -> list:
    if name in ('upArrow', 'downArrow', 'upDownArrow'):
        flat = _arrow({'upArrow': 'leftArrow', 'downArrow': 'rightArrow', 'upDownArrow': 'leftRightArrow'}[name], h, w, a)
        return [(c, (v[1], v[0]) if v else v) for c, v in flat]
    short, vc = min(w, h), h / 2
    half, head = a(1, 50000, 100000) * h / 2, min(w, a(2, 50000) * short)
    top, bottom = vc - half, vc + half
    if name == 'leftRightArrow':
        head = min(head, w / 2)
        return closed([(0, vc), (head, 0), (head, top), (w - head, top), (w - head, 0), (w, vc), (w - head, h), (w - head, bottom), (head, bottom), (head, h)])
    right = [(0, top), (w - head, top), (w - head, 0), (w, vc), (w - head, h), (w - head, bottom), (0, bottom)]
    if name == 'notchedRightArrow':
        right.append((half * head / vc if vc else 0, vc))
    return closed([(w - x, y) for x, y in right] if name == 'leftArrow' else right)


def _round(name, w, h, adjusted) -> List[Part]:
    hc, vc = w / 2, h / 2
    begin, stop = {'arc': (16200000, 0), 'pie': (0, 16200000), 'chord': (2700000, 16200000), 'blockArc': (10800000, 0)}[name]
    begin, stop = adjusted.get('adj1', begin) / 60000, adjusted.get('adj2', stop) / 60000
    sweep = (stop - begin) % 360 or 360

    def spot(angle, rx, ry):
        t = math.atan2(rx * math.sin(math.radians(angle)), ry * math.cos(math.radians(angle)))
        return hc + rx * math.cos(t), vc + ry * math.sin(t)
    p = Pen().go(*spot(begin, hc, vc)).arc(hc, vc, begin, sweep)
    if name == 'arc':
        return [(p.out + [('L', (hc, vc)), ('Z', ())], True, False, 0.0), (list(p.out), False, True, 0.0)]
    if name == 'pie':
        p.to((hc, vc))
    if name == 'blockArc':
        thick = min(50000, max(0, adjusted.get('adj3', 25000))) / 100000 * min(w, h)
        rx, ry = max(0.01, hc - thick), max(0.01, vc - thick)
        p.to(spot(begin + sweep, rx, ry)).arc(rx, ry, begin + sweep, -sweep)
    return [(p.end().out, True, True, 0.0)]


def _ribbon(name, w, h, a) -> List[Part]:
    """A ribbon: its two ends, the folds (darker) and the middle; 'ribbon2' hangs upwards."""
    if name.startswith('ellipse'):
        drop, wide, bow = a(1, 25000, 100000) * h, a(2, 50000, 75000) * w, a(3, 12500, 100000) * h
        drop, bow = min(drop, h * 0.45), min(bow, h * 0.4)
    else:
        drop, wide, bow = a(1, 16667, 33333) * h, max(0.25, a(2, 50000, 75000)) * w, 0.0
    left, right, fold, high = (w - wide) / 2, (w + wide) / 2, w / 8, h - drop
    x5, x6 = min(left + fold, w / 2), max(right - fold, w / 2)

    def y(x, base):                                          # how far the bow lowers this place
        return base + bow * ((x - w / 2) / (w / 2)) ** 2

    def across(x0, x1, base):
        spots = [(x0 + (x1 - x0) * n / 12, y(x0 + (x1 - x0) * n / 12, base)) for n in range(13)]
        return spots if bow else [spots[0], spots[-1]]
    top, tall = 0.0, high - bow
    ends = [closed(across(0, x5, drop) + across(x5, 0, drop + tall) + [(w / 8 * 0.6, y(w / 16, drop + tall / 2))]),
            closed(across(w, x6, drop) + across(x6, w, drop + tall) + [(w - w / 8 * 0.6, y(w - w / 16, drop + tall / 2))])]
    folds = [closed([(left, y(left, tall)), (x5, y(x5, drop + tall)), (x5, y(x5, tall))]), closed([(right, y(right, tall)), (x6, y(x6, drop + tall)), (x6, y(x6, tall))])]
    middle = closed(across(left, right, top) + across(right, left, tall))
    parts = [(e, True, True, 0.0) for e in ends] + [(f, True, True, -0.3) for f in folds] + [(middle, True, True, 0.0)]
    if name.endswith('2'):                                   # the ends stand lower than the middle
        return parts
    return [([(c, tuple(h - n if i % 2 else n for i, n in enumerate(v))) for c, v in outline], f, s, shade) for outline, f, s, shade in parts]


def _scroll(name, w, h, s) -> List[Part]:
    if name == 'verticalScroll':
        return [([(c, tuple(n for i in range(0, len(v), 2) for n in (v[i + 1], v[i]))) for c, v in outline], f, line, shade)
                for outline, f, line, shade in _scroll('horizontalScroll', h, w, s)]
    r = s / 2
    sheet = closed([(r, s), (w - s, s), (w - s, r), (w, r), (w, h - s), (s, h - s), (s, h - r), (r, h - r)])
    return [(sheet, True, True, 0.0), (box_path(0, s, s, h - s, 'round', r), True, True, 0.0), (box_path(w - s, 0, s, h - s, 'round', r), True, True, 0.0),
            (oval(s / 4, s * 1.25, r, r), True, True, -0.2), (oval(w - s * 0.75, s / 4, r, r), True, True, -0.2)]


def _brackets(name, w, h, a) -> List[Part]:
    short = min(w, h)
    pair = name.endswith('Pair')

    def left(wide, high, mirror):
        if 'Bracket' in name or name == 'bracketPair':
            s = min(high / 2, a(1, 16667 if pair else 8333, 50000) * short)
            rx = s if pair else wide
            p = Pen().go(rx, 0).arc(rx, s, -90, -90).to((0, high - s)).arc(rx, s, 180, -90)
        else:
            s, at = min(high / 4, a(1, 8333, 25000) * short), (0.5 if pair else a(2, 50000, 100000)) * high
            rx = s if pair else wide / 2
            p = Pen().go(2 * rx, 0).arc(rx, s, -90, -90).to((rx, at - s)).arc(rx, s, 0, 90).arc(rx, s, -90, 90).to((rx, high - s)).arc(rx, s, 180, -90)
        return [(c, tuple(w - n if mirror and i % 2 == 0 else n for i, n in enumerate(v))) for c, v in p.out]
    sides = [left(w, h, False), left(w, h, True)] if pair else [left(w, h, name.startswith('right'))]
    if pair:                                                 # what is between them has the colour, they themselves the line
        inside = sides[0] + [('L', sides[1][-1][1][-2:])] + _turned_round(sides[1])[1:]
    else:
        inside = sides[0]
    return [(inside + [('Z', ())], True, False, 0.0)] + [(s, False, True, 0.0) for s in sides]


def _turned_round(outline: list) -> list:
    """An open line from its end to its beginning."""
    out, spots = [('M', tuple(outline[-1][1][-2:]))], [v[-2:] for _c, v in outline]
    for n in range(len(outline) - 1, 0, -1):
        command, v = outline[n]
        out.append(('C', (v[2], v[3], v[0], v[1], *spots[n - 1])) if command == 'C' else ('L', tuple(spots[n - 1])))
    return out


def _tip(w, h, adjusted) -> Tuple[float, float]:
    return w / 2 + w * adjusted.get('adj1', -20833) / 100000, h / 2 + h * adjusted.get('adj2', 62500) / 100000


def _callout(name, w, h, adjusted, short) -> list:
    """A speech bubble: a box or an oval with a point."""
    x, y = _tip(w, h, adjusted)
    if name == 'wedgeEllipseCallout':
        t = math.degrees(math.atan2((y - h / 2) * w, (x - w / 2) * h))
        p = Pen().go(x, y)
        first = math.radians(t + 11)
        p.to((w / 2 + w / 2 * math.cos(first), h / 2 + h / 2 * math.sin(first)))
        seen = math.degrees(math.atan2(h * math.sin(first), w * math.cos(first)))
        last = math.radians(t - 11)
        until = math.degrees(math.atan2(h * math.sin(last), w * math.cos(last)))
        return p.arc(w / 2, h / 2, seen, (until - seen) % 360).end().out
    s = min(50000, max(0, adjusted.get('adj3', 16667))) / 100000 * short if 'Round' in name else 0.0
    dx, dy = (x - w / 2) / w, (y - h / 2) / h
    side = ('right' if dx > 0 else 'left') if abs(dx) > abs(dy) else ('bottom' if dy > 0 else 'top')
    far = (dx if side in ('top', 'bottom') else dy) > 0
    low, high = (7 / 12, 10 / 12) if far else (2 / 12, 5 / 12)
    p = Pen().go(s, 0)
    if side == 'top':
        p.to((w * low, 0), (x, y), (w * high, 0))
    p.to((w - s, 0)).arc(s, s, -90, 90)
    if side == 'right':
        p.to((w, h * low), (x, y), (w, h * high))
    p.to((w, h - s)).arc(s, s, 0, 90)
    if side == 'bottom':
        p.to((w * high, h), (x, y), (w * low, h))
    p.to((s, h)).arc(s, s, 90, 90)
    if side == 'left':
        p.to((0, h * high), (x, y), (0, h * low))
    return p.to((0, s)).arc(s, s, 180, 90).end().out


def _signs(name, w, h, a, short) -> list:
    hc, vc = w / 2, h / 2
    if name in ('mathMinus', 'mathEqual'):
        x, t = w * 0.13255, a(1, 23520) * h / 2
        if name == 'mathMinus':
            return closed([(x, vc - t), (w - x, vc - t), (w - x, vc + t), (x, vc + t)])
        gap = a(2, 11760) * h / 2
        return [c for y in (vc - gap - 2 * t, vc + gap) for c in closed([(x, y), (w - x, y), (w - x, y + 2 * t), (x, y + 2 * t)])]
    if name in ('mathPlus', 'mathMultiply'):
        t = a(1, 23520) * short / 2
        if name == 'mathPlus':
            x, y = w * 0.13255, h * 0.13255
            return closed([(x, vc - t), (hc - t, vc - t), (hc - t, y), (hc + t, y), (hc + t, vc - t), (w - x, vc - t), (w - x, vc + t), (hc + t, vc + t), (hc + t, h - y),
                           (hc - t, h - y), (hc - t, vc + t), (x, vc + t)])
        turn, long = math.atan2(h, w), math.hypot(w, h) * 0.51965 / 2
        cos, sin = math.cos(turn), math.sin(turn)
        # the four arms, each to its end and back to where it meets the next
        up, over = t / cos if cos else 0, t / sin if sin else 0
        spots = [(-long * cos + t * sin, -long * sin - t * cos), (0, -up), (long * cos - t * sin, -long * sin - t * cos), (long * cos + t * sin, -long * sin + t * cos),
                 (over, 0), (long * cos + t * sin, long * sin - t * cos), (long * cos - t * sin, long * sin + t * cos), (0, up), (-long * cos + t * sin, long * sin + t * cos),
                 (-long * cos - t * sin, long * sin - t * cos), (-over, 0), (-long * cos - t * sin, -long * sin + t * cos)]
        return closed([(hc + x, vc + y) for x, y in spots])
    if name == 'quadArrow':
        head, half = a(3, 22500, 50000) * short, a(2, 22500, 50000) * short
        t = min(half, a(1, 22500) * short / 2)
        quarter = [(-half, -vc + head), (0, -vc), (half, -vc + head), (t, -vc + head), (t, -t), (hc - head, -t)]
        right = [(hc - head, -half), (hc, 0), (hc - head, half), (hc - head, t), (t, t), (t, vc - head)]
        spots = quarter + right
        return closed([(hc + x, vc + y) for x, y in spots + [(-x, -y) for x, y in spots]])
    if name == 'bentArrow':
        thick, half, head = a(1, 25000) * short, a(2, 25000, 50000) * short, a(3, 25000, 50000) * short
        bend = min(a(4, 43750) * short, w - head, h - half + thick / 2)
        inner, y = max(0.0, bend - thick), half - thick / 2
        p = Pen().go(0, h).to((0, y + bend)).arc(bend, bend, 180, 90).to((w - head, y), (w - head, 0), (w, half), (w - head, 2 * half), (w - head, y + thick), (thick + inner, y + thick))
        return (p.arc(inner, inner, -90, -90) if inner else p).to((thick, h)).end().out
    thick, half, head = a(1, 25000) * short, a(2, 25000, 25000) * short, a(3, 25000, 50000) * short
    end = a(5, 75000, 100000) * h
    bend = min(a(4, 43750) * short, (w - half + thick / 2) / 2, end - head)
    x, inner = w - half + thick / 2, max(0.0, bend - thick)
    p = Pen().go(0, h).to((0, bend)).arc(bend, bend, 180, 90).to((x - bend, 0)).arc(bend, bend, -90, 90).to((x, end - head), (w, end - head), (w - half, end), (w - 2 * half, end - head),
                                                                                                    (x - thick, end - head), (x - thick, bend))
    p = p.arc(inner, inner, 0, -90).to((bend, thick)).arc(inner, inner, -90, -90) if inner else p.to((x - thick, thick), (thick, thick))
    return p.to((thick, h)).end().out
