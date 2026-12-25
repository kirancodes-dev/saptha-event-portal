"""
certstudio/importing/code.py — the QR code on a design made somewhere else.

Such a design has no place for the code that proves a certificate, or a sample
code. `found` sees whether a part of the page is a QR code; `place` looks for the
calmest free spot, near a lower corner where one looks for it, and never over
words, over the room a person needs to sign, or at the edge a printer cuts off.
"""
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image

from ..checks import QR_LEAST
from ..document import size
from .common import mixed

SIDE = 66.0                                                  # 23 mm with its margin, as in our own templates
EDGE = 24.0                                                  # points to the edge of the page
ROUND = 5.0                                                  # empty round the code and its margin
MARGIN = 4                                                   # in the code's own squares
LABEL = 11.0                                                 # the line with the number under it
STEP = 4
CALM = 0.004                                                 # so much of the place may have something in it
SIGNING = 44.0                                               # a signature stands so high above its line
BESIDE = 16.0                                                # and the code stands so far from the ends of that line, if there is room


# ── Is there a code already? ────────────────────────────────────────────────

def _finder() -> np.ndarray:
    dark = np.ones((7, 7), bool)
    dark[1:6, 1:6] = False
    dark[2:5, 2:5] = True
    return dark


def is_code(grey: np.ndarray) -> bool:
    """Is this picture (light = high) a QR code? Its three corner squares say so."""
    if min(grey.shape) < 21 or int(grey.max()) - int(grey.min()) < 90:
        return False
    dark = grey < (int(grey.max()) + int(grey.min())) / 2
    rows, columns = np.flatnonzero(dark.any(axis=1)), np.flatnonzero(dark.any(axis=0))
    dark = dark[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
    high, wide = dark.shape
    if min(high, wide) < 21 or abs(high - wide) > 0.06 * max(high, wide) or not 0.25 < dark.mean() < 0.75:
        return False
    wanted = _finder()
    for modules in range(21, 78, 4):
        ys = ((np.arange(modules) + 0.5) * high / modules).astype(int)
        xs = ((np.arange(modules) + 0.5) * wide / modules).astype(int)
        cells = dark[np.ix_(ys, xs)]
        if all((corner == wanted).sum() >= 47 for corner in (cells[:7, :7], cells[:7, -7:], cells[-7:, :7])) \
                and not cells[7, :8].any() and not cells[:8, 7].any():
            return True
    return False


def found(doc: dict, page: Image.Image) -> List[dict]:
    """The items of the design that are a QR code, or all its little squares."""
    k = page.width / size(doc)[0]
    grey = np.asarray(page.convert('L'))
    out = []
    for item in doc['items']:
        near = min(item['w'], item['h'])
        if item['t'] not in ('image', 'path', 'shape') or item.get('hide') or item.get('r') or not 24 <= near <= 260 \
                or abs(item['w'] - item['h']) > 0.12 * near:
            continue
        x, y = max(0, int(item['x'] * k) - 1), max(0, int(item['y'] * k) - 1)
        part = grey[y:int((item['y'] + item['h']) * k) + 2, x:int((item['x'] + item['w']) * k) + 2]
        if part.size and is_code(part):
            out.append(item)
    return out


# ── Where a new one goes ────────────────────────────────────────────────────

def _to_sign_on(item: dict, width: float, height: float) -> bool:
    """A short level line in the lower half; from a PDF it comes as a very flat box."""
    level = item['t'] == 'line' or (item['t'] in ('shape', 'path') and item['h'] <= 3)
    return level and not item.get('r') and 60 <= item['w'] <= 0.34 * width and item['y'] > 0.5 * height


def _kept_free(doc: dict, beside: float) -> List[Tuple[float, float, float, float]]:
    """Areas that look empty and aren't: a text's whole box when the words change, and where people sign."""
    width, height = size(doc)
    out = []
    for item in doc['items']:
        if item.get('hide'):
            continue
        x, y, w, h = item['x'], item['y'], item['w'], item['h']
        if item['t'] == 'text':
            if '{{' in item['text'] or w * h < 0.12 * width * height:
                out.append((x, y, x + w, y + h))
            if '___' in item['text'] or '....' in item['text']:
                out.append((x, y - SIGNING, x + w, y + h))
        elif item['t'] == 'signs':
            out.append((x, y, x + w, y + h))
        elif _to_sign_on(item, width, height):
            middle = y + h / 2
            out.append((x - beside, middle - SIGNING, x + w + beside, middle + 4))
    return out


def _totals(values: np.ndarray) -> np.ndarray:
    return np.pad(values.astype(np.float64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)


def _over(totals: np.ndarray, xs, ys, w: int, h: int) -> np.ndarray:
    """The mean over every box with its corner at (x, y)."""
    a, b = np.ix_(ys, xs), np.ix_(ys + h, xs)
    c, d = np.ix_(ys, xs + w), np.ix_(ys + h, xs + w)
    return (totals[d] - totals[c] - totals[b] + totals[a]) / (w * h)


def place(doc: dict, page: Image.Image, label: bool = True) -> dict:
    """{'items': what to add to the design, 'calm': was there an empty place?}. `page` is the design as a picture."""
    roomy = _place(doc, page, label, BESIDE)
    return roomy if roomy['calm'] else _place(doc, page, label, 0.0)


def _place(doc: dict, page: Image.Image, label: bool, room: float) -> dict:
    width, height = (int(n) for n in size(doc))
    image = page.convert('RGB').resize((width, height), Image.BOX)
    pixels = np.asarray(image, dtype=np.int16)
    edge = np.zeros((height, width), dtype=np.int16)
    edge[:, 1:] = np.abs(np.diff(pixels, axis=1)).max(axis=2)
    edge[1:, :] = np.maximum(edge[1:, :], np.abs(np.diff(pixels, axis=0)).max(axis=2))
    busy, drawn = edge > 14, edge > 44                      # what is a little uneven is paper, not a drawing
    for x0, y0, x1, y1 in _kept_free(doc, room):
        busy[max(0, int(y0)):max(0, int(y1) + 1), max(0, int(x0)):max(0, int(x1) + 1)] = True
        drawn[max(0, int(y0)):max(0, int(y1) + 1), max(0, int(x0)):max(0, int(x1) + 1)] = True
    totals = _totals(busy)
    beside = 11.0 if label else 0.0                          # the number is a little wider than the code
    best = _spot(totals, width, height, ROUND + beside, LABEL if label else 0.0)
    if best[2] > CALM and beside:
        near = _spot(totals, width, height, ROUND, LABEL)
        if near[2] <= CALM:
            best, beside = near, ROUND
    # On old or rough paper a corner is better than a smooth place far from every corner
    rough = _spot(_totals(drawn), width, height, ROUND, LABEL if label else 0.0)
    paper = rough[2] <= CALM and (best[2] > CALM or best[3] - rough[3] > 0.1)
    left, top, filled, _far = rough if paper else best
    calm = filled <= CALM
    area = pixels[int(top):int(top + SIDE), int(left):int(left + SIDE)].reshape(-1, 3)
    return {'items': _items(left, top, area, calm and not paper, beside if label else None), 'calm': calm}


def _spot(totals: np.ndarray, width: int, height: int, side: float, under: float) -> Tuple[float, float, float, float]:
    """(left, top, how much is in its way, how far it is from the best corner) of the best place for the code, with `side` empty beside it."""
    w, h = int(SIDE + 2 * side), int(SIDE + under + 2 * ROUND)
    xs = np.arange(int(EDGE - ROUND), width - int(EDGE - ROUND) - w + 1, STEP)
    ys = np.arange(int(EDGE - ROUND), height - int(EDGE - ROUND) - h + 1, STEP)
    filled = _over(totals, xs, ys, w, h)
    # A lower corner first, then the middle below, then an upper corner
    cx, cy = (xs + w / 2) / width, (ys + h / 2) / height
    far = np.full(filled.shape, 9.0)
    for px, py, less in ((0.9, 0.86, 0.0), (0.1, 0.86, 0.03), (0.5, 0.88, 0.1), (0.9, 0.14, 0.24), (0.1, 0.14, 0.27)):
        far = np.minimum(far, less + np.hypot((cx[None, :] - px) * 1.2, cy[:, None] - py))
    calm = filled <= CALM
    worth = np.where(calm, far, 99.0) if calm.any() else filled * 3 + far * 0.4
    row, column = np.unravel_index(np.argmin(worth), far.shape)
    return float(xs[column] + side), float(ys[row] + ROUND), float(filled[row, column]), float(far[row, column])


def _items(left: float, top: float, area: np.ndarray, calm: bool, beside: Optional[float]) -> List[dict]:
    middle = [int(n) for n in np.median(area, axis=0)]
    behind = '#' + ''.join(f'{n:02x}' for n in middle)
    light = 0.299 * middle[0] + 0.587 * middle[1] + 0.114 * middle[2]
    bare = calm and light > 214                              # on light paper the code's own paper has the same colour
    out = []
    if not calm:
        out.append({'id': 'qr-paper', 't': 'shape', 'shape': 'rect', 'nm': 'Paper of the QR code', 'fill': '#ffffff', 'x': left - 3,
                    'y': top - 3, 'w': SIDE + 6, 'h': SIDE + (LABEL if beside is not None else 0) + 6, 'rad': 4})
    out.append({'id': 'qr', 't': 'qr', 'x': left, 'y': top, 'w': SIDE, 'h': SIDE, 'fg': '#000000', 'bg': behind if bare else '#ffffff',
                'pad': MARGIN})
    if beside is not None:
        paint = '#333a4d' if not calm or light > 140 else mixed('#ffffff', behind, 0.15)
        more = beside if calm else 0
        out.append({'id': 'qr-number', 't': 'text', 'text': 'No. {{number}}', 'x': left - more, 'y': top + SIDE, 'w': SIDE + 2 * more,
                    'h': LABEL, 'size': 6.6, 'font': 'noto', 'fill': paint, 'al': 'c', 'va': 'm', 'one': 1})
    return out


def instead(item: dict, doc: dict) -> dict:
    """The checking code in the place of the file's own, not smaller than phones need."""
    width, height = size(doc)
    side = max(min(item['w'], item['h']) * 1.1, QR_LEAST + 3)
    x = min(max(item['x'] + (item['w'] - side) / 2, 8), width - side - 8)
    y = min(max(item['y'] + (item['h'] - side) / 2, 8), height - side - 8)
    return {'id': 'qr', 't': 'qr', 'x': x, 'y': y, 'w': side, 'h': side, 'fg': '#000000', 'bg': '#ffffff', 'pad': MARGIN}


def biggest(codes: List[dict]) -> Optional[dict]:
    return max(codes, key=lambda i: i['w'] * i['h'], default=None)
