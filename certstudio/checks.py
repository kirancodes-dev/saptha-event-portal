"""
certstudio/checks.py — what is wrong with a design, before it is used (UPG-801).

`problems(doc, …)` gives [{"level": "stop" | "warn", "item": id or "", "text":
what to do}], the serious ones first. A "stop" keeps a design from being used.
"""
import io
import math
from typing import Any, Dict, List, Optional

from PIL import Image, ImageChops

from . import fonts, layout, library
from .document import LOGOS, MERGE, fields_of, merged, resolve_colour, resolve_font, samples, size

LONG_NAME = 'Venkatanarasimharajuvaripeta Lakshminarayana Subramanyam'
SMALLEST = 6.5                      # points: smaller can't be read on paper
QR_LEAST, QR_STOP = 57, 40          # points with its margin: 20 mm, as on a real certificate; under 14 mm phones fail
QR_QUIET = 4                        # the empty margin every code needs round it, in its own squares
QR_SQUARES = 37                     # in the code of a certificate's address
CONTRAST = 2.4
SHRUNK = 0.55
FAINT = 44                          # a colour this near to what is behind it can't be told from it
LOST = 0.35                                 # so much of a logo or a signature may be lost; its light words are half of the university's
COVERED = 0.15                      # of the words' area; of a code a hundredth is too much
NOWHERE = '#01fe03'                 # a paper colour no design has, to see what lies on it
ROOM = 'Leave an empty edge round the code, so that phones find it.'
DEFAULT_PEOPLE = [{'name': 'Dr. Asha Menon', 'title': 'Vice Chancellor'},
                  {'name': 'Prof. Ravi Kumar', 'title': 'Dean, School of Engineering'},
                  {'name': 'Dr. Meera Iyer', 'title': 'Event Convener'}]


def _name_of(item: dict) -> str:
    if item.get('nm'):
        return f"“{item['nm']}”"
    words = item.get('text', '')
    for key, (label, _example) in MERGE.items():                # as a person says it, not as it is stored
        words = words.replace('{{' + key + '}}', label)
    words = ' '.join(words.replace('*', '').split())
    return f"“{words[:32]}{'…' if len(words) > 32 else ''}”"


def _corners(item: dict, box) -> List[tuple]:
    """The corners of a box inside an item, on the page."""
    x, y, w, h = box
    cx, cy, a = item['x'] + item['w'] / 2, item['y'] + item['h'] / 2, math.radians(item.get('r', 0))
    out = []
    for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)):
        dx, dy = px - item['w'] / 2, py - item['h'] / 2
        dx, dy = (-dx if item.get('fx') else dx), (-dy if item.get('fy') else dy)
        out.append((cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)))
    return out


def _bounds(points) -> tuple:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def ink(item: dict, values: Dict[str, Any], theme: dict, own=None) -> Optional[tuple]:
    """(the area the letters of a text really cover on the page, its layout)."""
    block = layout.text(item, values, theme, own)
    if not block.lines and not block.glyphs:
        return None
    if block.lines:
        face = block.styles[0].font
        top = block.lines[0]['y'] - face.ascent * 0.72 * block.size
        bottom = block.lines[-1]['y'] + face.descent * 0.5 * block.size
        box = (block.left, top, block.width, bottom - top)
    else:
        box = (block.left, block.top, block.width, block.height)
    return _bounds(_corners(item, box)), block


def _side(item: dict, more: float = 0) -> tuple:
    """The square a QR code is drawn in, inside its item, and `more` round it."""
    side = min(item['w'], item['h'])
    return (item['w'] - side) / 2 - more, (item['h'] - side) / 2 - more, side + 2 * more, side + 2 * more


def quiet(item: dict) -> tuple:
    """The area on the page that must stay empty for a phone to find the code."""
    square = min(item['w'], item['h']) / (QR_SQUARES + 2 * item['pad'])
    return _bounds(_corners(item, _side(item, max(0, QR_QUIET - item['pad']) * square)))


def _shared(a, b) -> float:
    """How much of the smaller area the two have in common."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    least = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w * h / least if least > 0 else 0.0


def _light(rgb) -> float:
    out = [(c / 255 / 12.92) if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def contrast(one, two) -> float:
    a, b = sorted((_light(one), _light(two)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _rgb(value: str) -> tuple:
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _inks(paint, theme) -> List[tuple]:
    if isinstance(paint, dict):
        return [_rgb(resolve_colour(c, theme)) for _at, c in paint['s']]
    return [_rgb(resolve_colour(paint, theme))] if paint else []


def _paper(doc: dict, own, pictures, logos) -> Image.Image:
    """The page without its words, at one pixel a point; of a QR code only its paper."""
    import certificate_pdf
    from . import document, pdf
    items = []
    for item in doc['items']:
        if item['t'] == 'qr' and item['bg']:
            x, y, w, h = _side(item)
            under = {'t': 'shape', 'shape': 'rect', 'fill': item['bg'], 'x': item['x'] + x, 'y': item['y'] + y, 'w': w, 'h': h}
            under.update({k: item[k] for k in ('r', 'o', 'hide') if k in item})
            items += document.clean({'items': [under]})['items']
        elif item['t'] not in ('text', 'signs', 'qr'):
            items.append(item)
    bare = dict(doc, items=items)
    made = pdf.render(bare, {}, verify_url='', own_fonts=own, pictures=pictures, logos=logos)
    return Image.open(io.BytesIO(certificate_pdf.to_png(made, 1))).convert('RGB')


def problems(doc: dict, *, values: Optional[Dict[str, Any]] = None, longest: str = LONG_NAME,
             people: Optional[List[dict]] = None, own_fonts=None, pictures=None, logos=None,
             look: bool = True) -> List[dict]:
    """What to put right. `values` are the details of a real or example
    certificate, `longest` the longest name it must take, `people` the
    signatories. `look` False leaves out the check of colours, which prints the page."""
    fonts.font(fonts.DEFAULT)
    usual = dict(samples(), **(values or {}))
    values = dict(usual, name=longest)
    people = DEFAULT_PEOPLE if people is None else people
    out: List[dict] = []
    theme, (width, height) = doc['theme'], size(doc)
    shown = [i for i in doc['items'] if not i.get('hide')]

    def say(level, text, item=None):
        out.append({'level': level, 'item': item['id'] if item else '', 'text': text})

    used = fields_of(doc)
    if 'name' not in used:
        say('stop', "The person's name isn't on the design. Add it from Details.")
    codes = [i for i in shown if i['t'] == 'qr']
    if not codes:
        say('stop', "There is no QR code, so nobody can check a certificate. Add it from Details.")
    if 'number' not in used:
        say('warn', "The certificate number isn't on the design. It helps when a code can't be scanned.")
    if 'event' not in used:
        say('warn', "The event's name isn't on the design.")
    if not any(i['t'] == 'signs' for i in shown):
        say('warn', "There is no place for signatures.")

    areas = []                                     # (item, area on the page, what it is called)
    for item in shown:
        if item['t'] == 'text':
            found = ink(item, values, theme, own_fonts)
            if not found:
                continue
            area, block = found
            areas.append((item, area, _name_of(item)))
            if block.over:
                say('stop', f"{_name_of(item)} doesn't fit its box, even at the smallest size. Make the box bigger.", item)
            elif 'name' in _fields(item) and block.scale < SHRUNK:
                say('warn', f"A long name becomes very small in {_name_of(item)}. Make its box wider.", item)
            elif block.size < SMALLEST:
                say('warn', f"{_name_of(item)} is printed at {block.size:.1f} points, too small to read.", item)
            missing = ''
            for text_, level in merged(item['text'], samples()):
                key = item.get('merge', {}).get('font') if level else None
                missing += layout.unprintable(text_, fonts.font(resolve_font(key or item['font'], theme), own_fonts))
            if missing:
                say('warn', f"{_name_of(item)} has signs that can't be printed: {' '.join(sorted(set(missing)))}", item)
        elif item['t'] == 'qr':
            areas.append((item, _bounds(_corners(item, _side(item))), 'The QR code'))
            side = min(item['w'], item['h'])
            if side < QR_STOP:
                say('stop', "The QR code is too small, and phones can't read it. Make it at least 20 mm.", item)
            elif side < QR_LEAST:
                say('warn', "The QR code is small, and some phones won't read it. Make it at least 20 mm.", item)
            if item.get('r', 0) % 90:
                say('warn', "The QR code is turned. Keep it straight, so that a phone finds it at once.", item)
            if item.get('o', 1) < 1:
                say('warn', "The QR code is faded, and some phones won't read it. Make it solid.", item)
        elif item['t'] == 'signs':
            for part in layout.signs(item, people):
                if part['t'] == 'text' and part['text']:
                    block = layout.text(part, {}, theme, own_fonts)
                    if block.over:
                        say('warn', "The names of the signatories don't fit. Make the signatures' box wider or higher.", item)
                        break
            areas.append((item, _bounds(_corners(item, (0, 0, item['w'], item['h']))), 'The signatures'))
        elif item['t'] in ('art', 'pattern', 'frame'):
            keys = [item['art']] if 'art' in item else [item.get('motif', {}).get(k) for k in ('corner', 'edge')]
            if any(k and not library.piece(k, doc) for k in keys):
                say('warn', "An element of this design is no longer in the library. Remove it and choose another.", item)

    for item, area, name in areas:
        if area[0] < -1 or area[1] < -1 or area[2] > width + 1 or area[3] > height + 1:
            say('stop' if item['t'] == 'qr' or 'name' in _fields(item) else 'warn', f"{name} goes over the edge of the page.",
                item)
    for n, (one, a, first) in enumerate(areas):
        for two, b, second in areas[n + 1:]:
            if one.get('curve') or two.get('curve'):
                continue
            code = one if one['t'] == 'qr' else two if two['t'] == 'qr' else None
            if _shared(a, b) > (0.02 if code else 0.12):
                other = second.replace('The ', 'the ', 1) if second.startswith('The ') else second
                say('warn', f"{first} and {other} are on top of each other.", two)
            elif code and _shared(quiet(code), b if code is one else a) > 0.02:
                say('warn', f"{second if code is one else first} is too close to the QR code. {ROOM}", two if code is one else one)

    if look:
        _look(doc, areas, usual, theme, say, own_fonts, pictures, logos)
        _faint(doc, people, say, own_fonts, pictures, logos)
    out.sort(key=lambda p: p['level'] != 'stop')
    return out


def _fields(item: dict) -> list:
    from .document import fields_in
    return fields_in(item.get('text', ''))


def _crowded(paper: Image.Image, area, dark, light) -> bool:
    """Is there something in this area that a phone would take for a dark square?"""
    def grey(rgb):
        return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    box = (max(0, math.ceil(area[0])), max(0, math.ceil(area[1])), min(paper.width, int(area[2])), min(paper.height, int(area[3])))
    if box[2] <= box[0] or box[3] <= box[1]:
        return False
    limit, seen = (grey(dark) + grey(light)) / 2, paper.crop(box).convert('L').histogram()
    return sum(seen[:int(limit)]) > 0.005 * sum(seen)


def _covered(doc, areas, own, pictures, logos):
    """(item, its name) for everything that a picture, a shape or an ornament above it hides."""
    seen = {}
    for item, area, name in areas:
        if item['t'] == 'qr':                      # its dots alone: what lies on its margin is told apart
            area = _bounds(_corners(item, _side(item, -item['pad'] * min(item['w'], item['h']) / (QR_SQUARES + 2 * item['pad']))))
        place = next(n for n, i in enumerate(doc['items']) if i is item)
        above = [i for i in doc['items'][place + 1:] if i['t'] not in ('text', 'signs', 'qr') and not i.get('hide')
                 and _shared(area, _bounds(_corners(i, (0, 0, i['w'], i['h'])))) > 0]
        if not above:
            continue
        key = tuple(i['id'] for i in above)
        if key not in seen:
            bare = _paper(dict(doc, bg=NOWHERE, items=above), own, pictures, logos)
            seen[key] = _apart(bare, Image.new('RGB', bare.size, _rgb(NOWHERE))).point(lambda v: 255 if v > 110 else 0)
        box = (max(0, int(area[0])), max(0, int(area[1])), min(seen[key].width, int(area[2]) + 1),
               min(seen[key].height, int(area[3]) + 1))
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        part = seen[key].crop(box).histogram()
        if part[255] > (0.01 if item['t'] == 'qr' else COVERED) * sum(part):
            yield item, name


def _look(doc, areas, usual, theme, say, own, pictures, logos):
    """Words that something covers, or that can hardly be seen on what is behind them."""
    hidden = list(_covered(doc, areas, own, pictures, logos))
    for item, name in hidden:
        # The page on the screen shows a usual name: say so when only a long one runs under something
        shorter = ink(item, usual, theme, own) if item['t'] == 'text' and 'name' in _fields(item) else None
        if shorter and not list(_covered(doc, [(item, shorter[0], name)], own, pictures, logos)):
            say('warn', f"A long name is partly covered by something above it. Bring {name} to the front.", item)
        else:
            say('warn', f"{name} {'are' if item['t'] == 'signs' else 'is'} partly covered by something above. Bring it to the front.", item)
    paper = _paper(doc, own, pictures, logos)
    for item, area, name in areas:
        box = (max(0, int(area[0])), max(0, int(area[1])), min(paper.width, int(area[2]) + 1),
               min(paper.height, int(area[3]) + 1))
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        if item['t'] == 'text':
            panel, edge = item.get('box'), item.get('outline')
            inks = [_rgb(resolve_colour(edge['c'], theme))] if edge and edge.get('hollow') else _inks(item['fill'], theme)
            behind = _inks(panel['c'], theme) if panel else [paper.crop(box).resize((1, 1), Image.BOX).getpixel((0, 0))]
        elif item['t'] == 'qr':
            inks = _inks(item['fg'], theme)
            behind = _inks(item['bg'], theme) or [paper.crop(box).resize((1, 1), Image.BOX).getpixel((0, 0))]
            if _light(inks[0]) > _light(behind[0]) or contrast(inks[0], behind[0]) < 3:
                say('stop', "The QR code must be dark on a light background, or phones can't read it.", item)
            elif not any(i is item for i, _name in hidden) and _crowded(paper, quiet(item), inks[0], behind[0]):
                say('warn', f"Something is under the edge of the QR code or touches it. {ROOM}", item)
            continue
        else:
            inks = _inks(item['c'], theme)
            behind = [paper.crop(box).resize((1, 1), Image.BOX).getpixel((0, 0))]
        average = tuple(sum(c[i] for c in inks) / len(inks) for i in range(3))
        ground = tuple(sum(c[i] for c in behind) / len(behind) for i in range(3))
        if contrast(average, ground) < CONTRAST:
            say('warn', f"{name} can hardly be seen on its background. Choose a darker or lighter colour.", item)


def _apart(one: Image.Image, other: Image.Image) -> Image.Image:
    """How far two pictures are from each other, in the colour that differs most."""
    red, green, blue = ImageChops.difference(one, other).split()
    return ImageChops.lighter(ImageChops.lighter(red, green), blue)


def _lost(ink: Image.Image, one: Image.Image, other: Image.Image) -> float:
    """How much of the ink (a mask) can't be told from what is behind it."""
    total = ink.histogram()[255]
    same = _apart(one, other).point(lambda v: 255 if v < FAINT else 0)
    return ImageChops.multiply(ink, same).histogram()[255] / total if total else 0.0


def _faint(doc, people, say, own, pictures, logos):
    """Signatures and see-through pictures, such as a logo in white, that the page behind them swallows."""
    shown = [i for i in doc['items'] if not i.get('hide')]
    clear = [i for i in shown if i['t'] == 'image' and _see_through(i, pictures)]
    signs = [i for i in shown if i['t'] == 'signs']
    if not clear and not (signs and any(p.get('image') for p in people)):
        return
    without = _paper(dict(doc, items=[i for i in doc['items'] if not any(i is c for c in clear)]), own, pictures, logos)

    def ground(item, box, source):
        area = _bounds(_corners(item, box))
        area = (max(0, int(area[0])), max(0, int(area[1])), min(source.width, int(area[2]) + 1), min(source.height, int(area[3]) + 1))
        return source.crop(area) if area[2] > area[0] and area[3] > area[1] else None
    for item in signs:
        parts = [p for p in layout.signs(item, people) if p['t'] == 'picture' and isinstance(p['image'], bytes)]
        for part in parts:
            behind = ground(item, (part['x'], part['y'], part['w'], part['h']), without)
            if behind is None:
                continue
            with Image.open(io.BytesIO(part['image'])) as kept:
                ink = kept.convert('RGBA')
            behind = behind.resize(ink.size)
            mask = ink.getchannel('A').point(lambda v: 255 if v > 90 else 0)
            if _lost(mask, Image.alpha_composite(behind.convert('RGBA'), ink).convert('RGB'), behind) > LOST:
                who = next(p.get('name') or '' for p in people if p.get('image') is part['image'])
                say('warn', f"The signature of {layout.plain_text(who)} can hardly be seen on this page. "
                            "Change it to a signature in dark ink.", item)
    if clear:
        paper = _paper(doc, own, pictures, logos)
    for item in clear:
        box = (0, 0, item['w'], item['h'])
        behind, seen = ground(item, box, without), ground(item, box, paper)
        if behind is None:
            continue
        alone = ground(item, box, _paper(dict(doc, bg=NOWHERE, items=[item]), own, pictures, logos))
        mask = _apart(alone, Image.new('RGB', alone.size, _rgb(NOWHERE))).point(lambda v: 255 if v > 110 else 0)
        if _lost(mask, seen, behind) > LOST:
            say('warn', f"{_name_of(item) if item.get('nm') else 'A picture'} can hardly be seen on what is behind it. "
                        "Use another picture, or put a shape in another colour behind it.", item)


def _see_through(item: dict, pictures) -> bool:
    """Is it a picture with see-through parts, such as a logo?"""
    if item['src'] in LOGOS:
        return True
    source = (pictures or {}).get(item['src'][6:])
    if not source:
        return False
    with Image.open(io.BytesIO(source)) as kept:
        if 'A' not in kept.getbands() and 'transparency' not in kept.info:
            return False
        return kept.convert('RGBA').getchannel('A').resize((64, 64)).getextrema()[0] < 128
