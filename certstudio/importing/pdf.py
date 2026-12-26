"""
certstudio/importing/pdf.py — a PDF page (also a newer Illustrator file) as a design.

Its words become texts that can be retyped. Its plain drawings become shapes,
and everything else on it (a photo, a shading, a drawing cut by another) a
picture, drawn by PDFium itself. Then our page without its words is held against
the PDF's: where they differ, the drawings there are taken as pictures too, and
if that isn't enough, all that is behind the words comes in as one picture. So
the page always looks as it did.
"""
from typing import List, Optional

from PIL import Image, ImageChops, ImageFilter

from . import lines
from .common import DRAWN_AT, Taken, Unreadable, at, extent, growth, hexed, is_box, through
from .faces import HEAVY, plain

SHARP = 300 / 72                          # photos with more to show are drawn at 300 to the inch
MOST_ALONE = 36                           # pictures of single things; more than that are joined
APART, RESAMPLED = 22, 70                 # how different (of 255) a spot of 8 × 8 points may be, and one inside a picture
CHECKED_AT = 2                            # dots a point when the two pages are held together
ROUNDS = 5


def pages_of(data: bytes) -> int:
    with _opened(data) as doc:
        return len(doc)


def _opened(data: bytes):
    from contextlib import contextmanager
    from services_pdf_read import locked, open_pdf

    @contextmanager
    def opened():
        try:
            with open_pdf(data) as doc:
                if len(doc) < 1:
                    raise Unreadable("This PDF has no pages.")
                yield doc
        except Unreadable:
            raise
        except OverflowError:
            raise Unreadable("This drawing has more parts than can be opened. Bring it as a PNG or JPG picture.")
        except Exception as error:                           # PDFium has one kind of error for everything
            if type(error).__module__.split('.')[0] != 'pypdfium2':
                raise
            raise Unreadable("This PDF is locked with a password. Save it again without one, then bring it here." if locked(error)
                             else "This PDF can't be read. Save it again from the program it was made in, then try once more.")
    return opened()


def read(data: bytes, number: int = 1, own_fonts=None) -> Taken:
    """Page `number` (from 1) of a PDF."""
    from services_pdf_read import Parts
    with _opened(data) as doc:
        number = min(max(1, number), len(doc))
        parts = Parts(doc, number - 1)
        taken = Taken(parts.width, parts.height, own_fonts)
        taken.number, taken.pages = number, len(doc)
        _Page(taken, parts).take()
        return taken


def _solid(colour) -> tuple:
    return (hexed(*colour[:3]), colour[3] / 255) if colour else (None, 1.0)


class _Page:
    def __init__(self, taken: Taken, parts):
        self.taken, self.parts = taken, parts
        self.k = growth(taken.base)
        self._pictures, self._inks = {}, {}                  # what `alone` drew, and where its ink is

    def take(self):
        taken, parts = self.taken, self.parts
        rows, spelled = self._words()
        texts = lines.paragraphs(taken, lines.of_letters(rows))
        things = [t for t in parts.things if t['n'] not in spelled and self._seen(t)]
        left = [t for t in things if t['kind'] == 'text']
        if left:
            taken.note("Some words in this file are drawings, not letters, so they can be moved but not retyped.")
        if not texts and not left:
            taken.note("There are no letters in this file that can be retyped. Put new words on top, or cover the old ones.")
        behind = self._drawings(things, spelled)
        # Words go where they stood between the drawings
        for order, item in behind + texts:
            item['_at'] = order
        taken.items = sorted((i for _o, i in behind + texts), key=lambda i: i['_at'])
        if len(taken.items) > 6000:
            raise OverflowError
        for item in taken.items:
            del item['_at']

    def _seen(self, thing) -> bool:
        """Is it on the page at all? A space between two words has a place, and nothing to see."""
        box = thing['box']
        if thing['kind'] == 'text' and box and box[2] - box[0] < 0.01 and box[3] - box[1] < 0.01:
            return False
        return bool(box) and box[2] >= 0 and box[3] >= 0 and box[0] <= self.parts.width and box[1] <= self.parts.height

    # ── Words ───────────────────────────────────────────────────────────────

    def _words(self):
        letters, unknown = self.parts.letters()
        taken, k = self.taken, self.k
        out, spelled, refused = [], set(), set(unknown)
        for row in letters:
            if row['mode'] not in (0, 1, 2) or row['flip'] or not 3 <= row['size'] * k <= 400 or self._cut(self.parts.things[row['n']]):
                refused.add(row['n'])
        for row in letters:
            if row['n'] in refused:
                continue
            fill, o = _solid(row['fill'])
            stroke, line_o = _solid(row['stroke'])
            faint, line = self.parts.things[row['n']]['o'], None
            o, line_o = o * faint, line_o * faint
            if row['mode'] == 1:
                fill, o, line = stroke, line_o, (stroke, max(0.2, row['sw'] * k), True)
            elif row['mode'] == 2:
                line = (stroke, max(0.2, row['sw'] * k), False)
            x, y = at(taken.base, row['x'], row['y'])
            name = row.get('font', '')
            look = lines.Look(plain(name), fill, round(row['size'] * k, 1), bool(HEAVY.search(name)) or row['weight'] >= 600,
                              row['italic'] or 'italic' in name.lower() or 'oblique' in name.lower(), round(o, 3), line)
            out.append({'c': row['c'], 'n': row['n'], 'x': x, 'y': y, 'to': row['to'] * k, 'turn': row['turn'], 'look': look})
            spelled.add(row['n'])
        return out, spelled

    def _cut(self, thing) -> bool:
        """Does something cut a part of it off?"""
        box = thing['box']
        if not box:
            return True
        for outline in thing['clip']:
            edge = extent(outline)
            if edge is None or edge[0] > box[0] + 0.6 or edge[1] > box[1] + 0.6 or edge[2] < box[2] - 0.6 or edge[3] < box[3] - 0.6 \
                    or not is_box(outline + [('Z', ())], edge):
                return True
        return False

    # ── Drawings ────────────────────────────────────────────────────────────

    def _drawings(self, things: List[dict], spelled) -> list:
        shapes, alone = {}, set()
        for thing in things:
            item = self._shape(thing) if thing['kind'] == 'path' else None
            if item:
                shapes[thing['n']] = item
            else:
                alone.add(thing['n'])
        wanted = self._behind(self.parts.without(spelled, self.k * CHECKED_AT))
        made = []
        for _round in range(ROUNDS):
            made = self._made(things, shapes, alone)
            wrong = self._wrong(wanted, [i for _n, i in made])
            blamed = self._blamed(wrong, things, alone)
            if not blamed:
                if all(spot[4] < RESAMPLED for spot in wrong):
                    return made
                break
            alone |= blamed
        if not things:
            return []
        whole = self.parts.without(spelled, SHARP * self.k).convert('RGB')
        self.taken.note("The drawing behind the words is too intricate to take apart, so it came in as one picture.")
        base = self.taken.base
        return [(-1, self.taken.image(whole, x=base[4], y=base[5], w=self.parts.width * self.k, h=self.parts.height * self.k,
                                      nm='Background'))]

    def _shape(self, thing: dict) -> Optional[dict]:
        fill, o = _solid(thing['fill'])
        stroke, line_o = _solid(thing['stroke'])
        o, line_o = o * thing['o'], line_o * thing['o']
        if fill and stroke and abs(o - line_o) > 0.01:
            return None
        outline = thing['d']
        if fill:
            closed = []
            for step in outline:                             # a filled part is closed, whether it says so or not
                if step[0] == 'M' and closed and closed[-1][0] != 'Z':
                    closed.append(('Z', ()))
                closed.append(step)
            outline = closed + ([('Z', ())] if closed and closed[-1][0] != 'Z' else [])
        if self._cut(thing):
            boxes = [extent(o_) for o_ in thing['clip']]
            if stroke or not is_box(outline, extent(outline)) or not all(b and is_box(o_ + [('Z', ())], b) for b, o_ in zip(boxes, thing['clip'])):
                return None
            boxes.append(extent(outline))
            x, y, r, b = max(e[0] for e in boxes), max(e[1] for e in boxes), min(e[2] for e in boxes), min(e[3] for e in boxes)
            if r - x < 0.05 or b - y < 0.05:
                return {'gone': 1}
            outline = [('M', (x, y)), ('L', (r, y)), ('L', (r, b)), ('L', (x, b)), ('Z', ())]
        dash = 'solid'
        if thing['dash'] and any(thing['dash']) and stroke:
            dash = 'dot' if thing['dash'][0] <= 1.5 * max(thing['sw'], 0.1) else 'dash'
        return self.taken.drawn(through(self.taken.base, outline), fill, stroke, max(0.3, thing['sw'] * self.k) if stroke else 0,
                                evenodd=thing['evenodd'], dash=dash, cap={1: 'r', 2: 's'}.get(thing['cap'], 'b'),
                                o=round(o if fill else line_o, 3) if (o if fill else line_o) < 0.995 else None)

    def _made(self, things, shapes, alone) -> list:
        """The items for all things from back to front."""
        out, run, between = [], [], []
        joined = len(alone) > MOST_ALONE

        def drawn():
            for group in self._groups(run, joined):
                item = self._pictured(group)
                if item:
                    out.append((group[0]['n'], item))
            run.clear()
            between.clear()

        for thing in things:
            if thing['n'] in alone:
                if any(_meet(thing['box'], b) for b in between):
                    drawn()                                  # it lies on something that came after the run began
                run.append(thing)
                continue
            if run and (not joined or thing['box'] is None or any(_meet(thing['box'], r['box']) for r in run)):
                drawn()
            item = shapes[thing['n']]
            if not item.get('gone'):
                out.append((thing['n'], dict(item)))
                if run:
                    between.append(thing['box'])
        drawn()
        return out

    @staticmethod
    def _groups(run, joined) -> list:
        """Things that lie on each other are one picture."""
        out: List[list] = []
        for thing in run:
            meets = [g for g in out if joined or any(_meet(thing['box'], t['box']) for t in g)]
            for g in meets:
                out.remove(g)
            out.append([t for g in meets for t in g] + [thing])
        return [sorted(g, key=lambda t: t['n']) for g in out]

    def _pictured(self, group) -> Optional[dict]:
        numbers = tuple(t['n'] for t in group)
        kept = self._pictures
        if numbers not in kept:
            kept[numbers] = self._photographed(group, numbers)
        return dict(kept[numbers]) if kept[numbers] else None

    def _photographed(self, group, numbers) -> Optional[dict]:
        sharp = DRAWN_AT
        for thing in group:
            if thing['kind'] == 'picture' and thing['box'] and thing['pixels'][0] > 2.6 * (thing['box'][2] - thing['box'][0]) * self.k:
                sharp = SHARP
        scale = sharp * self.k
        image = self.parts.alone(numbers, scale)
        if image.mode != 'RGBA':
            image = image.convert('RGBA')
        box = image.getchannel('A').getbbox()
        if not box:
            return None
        image = image.crop(box)
        ink = image.getchannel('A').resize((max(1, round(image.width / sharp)), max(1, round(image.height / sharp))), Image.BOX)
        x, y = at(self.taken.base, box[0] / scale, box[1] / scale)
        self._inks.update({n: (x, y, ink) for n in numbers})
        if min(image.size) > 8:                              # a photo whose edge falls between two dots has no hole
            inner = image.getchannel('A').crop((1, 1, image.width - 1, image.height - 1))
            if inner.getextrema()[0] >= 253:
                image = image.convert('RGB')
        return self.taken.image(image, x=x, y=y, w=(box[2] - box[0]) / sharp, h=(box[3] - box[1]) / sharp)

    # ── Is it the same page? ────────────────────────────────────────────────

    def _behind(self, image: Image.Image) -> Image.Image:
        page = Image.new('RGB', (round(self.taken.width * CHECKED_AT), round(self.taken.height * CHECKED_AT)), 'white')
        page.paste(image.convert('RGB'), (round(self.taken.base[4] * CHECKED_AT), round(self.taken.base[5] * CHECKED_AT)))
        return page

    def _wrong(self, wanted: Image.Image, items: List[dict]) -> List[tuple]:
        """The spots (x, y, right, bottom) where our page isn't the PDF's."""
        ours, k = Image.new('RGB', wanted.size, 'white'), CHECKED_AT
        if items:
            sheet = self.taken.sheet(items, scale=k)
            ours.paste(sheet, (0, 0), sheet)
        base, cell = self.taken.base, 8 * k
        inside = tuple(round(n * k) for n in (base[4], base[5], self.taken.width - base[4], self.taken.height - base[5]))
        apart = ImageChops.difference(*(i.filter(ImageFilter.BoxBlur(1)) for i in (ours, wanted)))
        red, green, blue = apart.split()
        apart = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        whole = Image.new('L', wanted.size, 0)
        whole.paste(apart.crop(inside), inside[:2])
        wide, high = wanted.width // cell, wanted.height // cell
        spots = whole.crop((0, 0, wide * cell, high * cell)).resize((wide, high), Image.BOX).load()
        return [(x * 8, y * 8, x * 8 + 8, y * 8 + 8, spots[x, y]) for y in range(high) for x in range(wide) if spots[x, y] > APART]

    def _blamed(self, wrong, things, alone) -> set:
        """For each wrong spot the front drawing there, when we drew it ourselves."""
        out = set()
        for spot in wrong[:4000]:
            for thing in reversed(things):
                if self._paints(thing, spot, thing['n'] in alone):
                    if thing['n'] not in alone:
                        out.add(thing['n'])
                        break
                    if spot[4] < RESAMPLED:
                        break
        return out

    def _paints(self, thing, spot, drawn: bool) -> bool:
        """Is there something of the thing in this spot of our page?"""
        if drawn:
            x, y, ink = self._inks.get(thing['n'], (0, 0, None))
            return bool(ink and ink.crop((int(spot[0] - x), int(spot[1] - y), int(spot[2] - x) + 1, int(spot[3] - y) + 1)).getbbox())
        if not thing['box']:
            return False
        (left, top), (right, bottom) = at(self.taken.base, *thing['box'][:2]), at(self.taken.base, *thing['box'][2:])
        if not _meet(spot, (left - 1, top - 1, right + 1, bottom + 1)):
            return False
        if thing['fill']:
            return True
        edge = thing['sw'] * self.k / 2 + 1                  # only a line: is it here?
        was = start = None
        for command, v in through(self.taken.base, thing['d']):
            points = [start] if command == 'Z' else [v[i:i + 2] for i in range(0, len(v), 2)]
            if command == 'M':
                start = points[0]
            elif was and points[-1]:
                xs, ys = [p[0] for p in points] + [was[0]], [p[1] for p in points] + [was[1]]
                if _meet(spot, (min(xs) - edge, min(ys) - edge, max(xs) + edge, max(ys) + edge)):
                    return True
            was = points[-1]
        return False


def _meet(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
