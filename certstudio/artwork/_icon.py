"""
certstudio/artwork/_icon.py — what all icons share (UPG-803).

One family: a 64 × 64 box, outlines 3 wide with round ends in the main colour
(slot 0), and one or two solid areas in the second colour (slot 1) under them.
Nothing is painted white, so an icon stands on any ground.
"""
from ._geo import GOLD, NAVY, art, dots, ellipse, fill, line, rect

BOX = (64, 64)


def ink(*paths, width=3.0):
    """Outlines in the main colour."""
    return line(''.join(paths), 0, width)


def glow(*paths):
    """Solid areas in the second colour."""
    return fill(''.join(paths), 1)


def solid(*paths, e=False):
    """Solid areas in the main colour."""
    return fill(''.join(paths), 0, e=e)


def trim(*paths, width=3.0):
    """Outlines in the second colour."""
    return line(''.join(paths), 1, width)


def spots(*points, r=2.0, slot=0):
    return dots(points, slot, r)


def circle(cx, cy, r):
    return ellipse(cx, cy, r)


def box(x, y, w, h, r=0.0):
    return rect(x, y, w, h, r)


def icon(key, name, words, cat, *parts, colours=(NAVY, GOLD)):
    return art('icon-' + key, name, words + ' icon', cat, BOX, list(parts), colours, places=1)
