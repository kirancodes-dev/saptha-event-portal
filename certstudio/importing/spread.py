"""
certstudio/importing/spread.py — a page of another shape, over the whole of ours.

Slides are 16:9, American paper is shorter and wider than A4. Put in the middle
they would leave empty strips beside a frame that should go round the page. So
what goes across the page (frames, bands, backgrounds) is stretched the one way
that is missing, and everything else moves along in its own shape: things that
lie on each other together, and what hangs on an edge stays on that edge.
"""
import math
from typing import List

MOST = 1.45                                                  # beyond this a page isn't spread any more
BENDS = 1.15                                                 # so far a picture of a whole page is stretched, not cut
LARGE = 0.3                                                  # in a drawing from edge to edge, pieces from this size on are stretched
ACROSS = {'shape': 0.5, 'text': 0.6, 'path': 0.8, 'image': 0.85}


def spread(items: List[dict], room, width: float, height: float):
    """Changes the items, which fill `room` (x, y, w, h) of the page, in place."""
    from .common import around
    way = 0 if room[2] < width - 0.01 else 1                 # which way there is room left
    pos, size, start, whole = ('x', 'w', room[0], room[2]) if way == 0 else ('y', 'h', room[1], room[3])
    page = width if way == 0 else height
    grown = page / whole

    def there(value: float) -> float:
        return (value - start) * grown

    small = []
    for item in items:
        box = around(item)
        low, high = max(box[way], start), min(box[way + 2], start + whole)
        if item['t'] == 'line':
            if high - low >= 0.5 * whole:
                _line(item, way, there)
                continue
        elif not item.get('r') and high - low >= ACROSS.get(item['t'], 9) * whole:
            a, b = there(item[pos]), there(item[pos] + item[size])
            if item['t'] == 'image' and grown > BENDS:
                _cut(item, way, grown)
            item[pos], item[size] = a, b - a
            continue
        small.append((box, item))
    waiting = _clusters(small)
    while waiting:
        boxes = waiting.pop()
        low, high = min(b[way] for b, _i in boxes), max(b[way + 2] for b, _i in boxes)
        if low <= start + 1 and high >= start + whole - 1 and len(boxes) > 1:
            # One drawing from edge to edge: its large pieces are stretched, the others keep their form
            large = [(b, i) for b, i in boxes if i['t'] in ('shape', 'path') and not i.get('r') and b[way + 2] - b[way] >= LARGE * whole]
            for _box, item in large:
                a, b = there(item[pos]), there(item[pos] + item[size])
                item[pos], item[size] = a, b - a
            if large:
                rest = [row for row in boxes if all(row[1] is not i for _b, i in large)]
                waiting.extend(_clusters(rest))
                continue
        if low <= start + 1 and high < start + whole - 1:
            by = -start
        elif high >= start + whole - 1 and low > start + 1:
            by = page - start - whole
        else:
            by = there((low + high) / 2) - (low + high) / 2
        for _box, item in boxes:
            item[pos] += by


def _line(item: dict, way: int, there):
    t = math.radians(item.get('r') or 0)
    cx, cy, half = item['x'] + item['w'] / 2, item['y'] + item['h'] / 2, item['w'] / 2
    ends = [[cx - half * math.cos(t), cy - half * math.sin(t)], [cx + half * math.cos(t), cy + half * math.sin(t)]]
    for end in ends:
        end[way] = there(end[way])
    (x0, y0), (x1, y1) = ends
    long = math.hypot(x1 - x0, y1 - y0)
    item.update(x=(x0 + x1 - long) / 2, y=(y0 + y1 - item['h']) / 2, w=long, r=math.degrees(math.atan2(y1 - y0, x1 - x0)))


def _cut(item: dict, way: int, grown: float):
    """A picture that would look pulled: it grows both ways, and what is too much is cut off."""
    crop = list(item.get('crop') or [0.0, 0.0, 1.0, 1.0])
    other = 1 - way
    crop[other] += crop[other + 2] * (1 - 1 / grown) / 2
    crop[other + 2] /= grown
    item['crop'] = crop


def _clusters(rows: list) -> List[list]:
    """The things that lie on each other or touch, together."""
    order = sorted(range(len(rows)), key=lambda n: rows[n][0][0])
    head = list(range(len(rows)))

    def top(n):
        while head[n] != n:
            head[n] = head[head[n]]
            n = head[n]
        return n
    open_: List[int] = []
    for n in order:
        box = rows[n][0]
        open_ = [m for m in open_ if rows[m][0][2] > box[0]]
        for m in open_:
            other = rows[m][0]
            if other[1] < box[3] and box[1] < other[3]:
                head[top(m)] = top(n)
        open_.append(n)
    out = {}
    for n, row in enumerate(rows):
        out.setdefault(top(n), []).append(row)
    return list(out.values())
