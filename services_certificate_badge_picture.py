"""
services_certificate_badge_picture.py — the picture of a digital badge (UPG-823).

One square picture for each kind of certificate of an event: what it is for,
the event and the college, in the college's colours. It says nothing about the
person, so everybody with the same certificate has the same picture. It is
drawn by the certificate studio's own engine (certstudio/pdf.py) as a design
like any other, and is clear outside the badge.
"""
import io
from functools import lru_cache
from typing import Dict, List, Optional

SIDE = 595.0                 # the design's square, in points
PIXELS = 720                 # the picture's side
WHITE = '#ffffff'

# kind of certificate: (form, its icon, the word on the ribbon)
KINDS = {
    'participation':   ('hexagon', 'icon-star', 'Participant'),
    'completion':      ('hexagon', 'icon-check', 'Completed'),
    'extension':       ('hexagon', 'icon-heart-hand', 'Service'),
    'winner':          ('seal', 'trophy-cup', 'Winner'),
    'runner_up':       ('seal', 'trophy-star', 'Runner-up'),
    'position':        ('seal', 'medal-star', '{nth} place'),
    'merit':           ('seal', 'medal-round', 'Merit'),
    'special_mention': ('seal', 'rosette-star', 'Special mention'),
    'volunteer':       ('shield', 'icon-handshake', 'Volunteer'),
    'coordinator':     ('shield', 'icon-clipboard', 'Coordinator'),
    'organiser':       ('shield', 'icon-people', 'Organiser'),
    'judge':           ('shield', 'icon-gavel', 'Judge'),
    'speaker':         ('shield', 'icon-microphone', 'Speaker'),
}
# form: (its edge, that one's box, the field inside it, how far the field is from the edge)
FORMS = {
    'hexagon': ('hexagon-soft', (47, 12, 501, 560), 'hexagon-soft', 13),
    'seal':    ('seal28', (24, 12, 547, 547), 'ellipse', 34),
    'shield':  ('octagon-soft', (42, 25, 511, 531), 'octagon-soft', 13),
}


def _light(value: str) -> float:
    r, g, b = (int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _mixed(value: str, other: str, share: float) -> str:
    pairs = ((int(value[i:i + 2], 16), int(other[i:i + 2], 16)) for i in (1, 3, 5))
    return '#' + ''.join(f'{round(a + (b - a) * share):02x}' for a, b in pairs)


def _inside(box: tuple, by: float) -> dict:
    x, y, w, h = box
    return {'x': x + by, 'y': y + by * h / w, 'w': w - 2 * by, 'h': h - 2 * by * h / w}


def _icon(key: str, middle: float, high: float, main: str, second: str) -> dict:
    """The icon in the middle, `high` tall and never wider than 1.5 times that."""
    from certstudio import library
    piece = library.piece(key)
    w, h = piece['vb']
    scale = min(high / h, 1.5 * high / w)
    colours = [main, second, _mixed(main, second, .5)]
    return {'t': 'art', 'art': key, 'c': [colours[min(i, 2)] for i in range(len(piece['c']))],
            'x': SIDE / 2 - w * scale / 2, 'y': middle - h * scale / 2, 'w': w * scale, 'h': h * scale}


def word(kind: str, nth: str = '') -> str:
    """What stands on the ribbon."""
    return KINDS.get(kind, KINDS['participation'])[2].format(nth=nth) if nth or kind != 'position' else 'Placed'


def design(kind: str, title: str, college: str, colours: tuple, nth: str = '') -> dict:
    """The badge as a design of the certificate studio."""
    from certstudio import document
    form, icon, _ = KINDS.get(kind, KINDS['participation'])
    edge, box, field, rim = FORMS[form]
    main, second = colours
    if _light(main) > .45:                                       # white words need a dark ground
        main = _mixed(main, '#000000', .55)
    if abs(_light(second) - _light(main)) < .2:
        second = _mixed(second, WHITE, .6)
    ground = {'a': 135, 's': [[0, _mixed(main, WHITE, .16)], [1, _mixed(main, '#000000', .22)]]}
    items: List[dict] = [
        {'t': 'shape', 'shape': edge, 'fill': second, **_inside(box, 0)},
        {'t': 'shape', 'shape': field, 'fill': WHITE, **_inside(box, rim)},
        {'t': 'shape', 'shape': field, 'fill': ground, **_inside(box, rim + 9)},
        {'t': 'shape', 'shape': field, 'fill': None, 'stroke': second, 'sw': 2.5, **_inside(box, rim + 25)},
        _icon(icon, 168, 128, WHITE if icon.startswith('icon-') else second, second if icon.startswith('icon-') else WHITE),
        # the ribbon: its two ends behind, the word on the band
        {'t': 'shape', 'shape': 'rect', 'fill': _mixed(second, '#000000', .35), 'x': 22, 'y': 282, 'w': 36, 'h': 62},
        {'t': 'shape', 'shape': 'rect', 'fill': _mixed(second, '#000000', .35), 'x': 537, 'y': 282, 'w': 36, 'h': 62},
        {'t': 'shape', 'shape': 'rect', 'fill': second, 'x': 46, 'y': 262, 'w': 503, 'h': 66},
        {'t': 'text', 'text': word(kind, nth), 'case': 'upper', 'font': '@head', 'b': 1, 'size': 38, 'ls': 60, 'one': 1,
         'fill': '#111111' if _light(second) > .28 else WHITE, 'x': 62, 'y': 264, 'w': 471, 'h': 62},
        {'t': 'text', 'text': title, 'font': '@head', 'b': 1, 'size': 34, 'lh': 1.16, 'fill': WHITE,
         'x': 112, 'y': 340, 'w': 371, 'h': 94},
        {'t': 'text', 'text': college, 'font': '@body', 'size': 19, 'lh': 1.2, 'fill': _mixed(second, WHITE, .45),
         'x': 200, 'y': 438, 'w': 195, 'h': 54},
    ]
    return document.clean({'page': 'portrait', 'items': items, 'theme': {'c': [main, second],
                                                                         'f': {'head': 'poppins', 'body': 'poppins'}}})


@lru_cache(maxsize=128)
def _drawn(kind: str, title: str, college: str, colours: tuple, nth: str) -> bytes:
    from certstudio import pdf
    from services_pdf_read import open_pdf, picture
    doc = dict(design(kind, title, college, colours, nth), bg=None)
    with open_pdf(pdf.render(doc, {}, logos={})) as sheet:
        image = picture(sheet[0], PIXELS / SIDE, clear=True).convert('RGBA')
    out = io.BytesIO()
    image.crop((0, 0, PIXELS, PIXELS)).save(out, 'PNG', optimize=True)
    return out.getvalue()


def picture_of(kind: str, title: str, nth: str = '', brand: Optional[Dict[str, str]] = None) -> bytes:
    """The badge's picture (PNG) for one kind of certificate of one event."""
    import certificate_pdf
    brand = brand or certificate_pdf.branding()
    return _drawn(kind, title, brand['name'], (brand['primary'].lower(), brand['accent'].lower()), nth)
