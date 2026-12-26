"""
services_pdf_read.py — reading PDFs, one at a time (BLK-22).

PDFium, the library behind `pypdfium2`, can't be used by two threads at once:
the whole process crashes, and with it every visitor's request. The portal
answers many people from one process, so every read goes through `open_pdf`,
which makes the next one wait (a certificate takes about a tenth of a second).
Nothing else in the app may import pypdfium2 (tests/test_pdf_one_at_a_time.py).
"""
import threading
from contextlib import contextmanager

_ONE_AT_A_TIME = threading.RLock()


@contextmanager
def open_pdf(data: bytes):
    """The open document. Don't keep its pages or pictures after the block:
    `picture` gives one that can be kept."""
    with _ONE_AT_A_TIME:
        import pypdfium2
        doc = pypdfium2.PdfDocument(data)
        try:
            yield doc
        finally:
            doc.close()


def picture(page, scale: float, clear: bool = False):
    """The page as an image of its own, free of PDFium's memory; `clear` leaves
    out the white paper."""
    bitmap = page.render(scale=scale, **({'fill_color': (0, 0, 0, 0)} if clear else {}))
    try:
        return bitmap.to_pil().copy()
    finally:
        bitmap.close()


class Parts:
    """A page taken apart (UPG-815), in points from its top left corner.

    `things` are its drawings and pictures from back to front, each {'n', 'kind':
    path | picture | other, 'box', …}, a path with its outline, colours and line.
    `letters` are its characters. `without` and `alone` draw the page with only
    some of its things, as PDFium draws them. Use it inside `open_pdf` only.
    """
    MOST = 20000
    MOST_STEPS = 400_000

    def __init__(self, doc, number: int = 0):
        import pypdfium2.raw as raw
        self.raw, self.page = raw, doc[number]
        left, bottom, right, top = self.page.get_cropbox()
        turn = self.page.get_rotation() % 360
        self.start = {0: (1, 0, 0, -1, -left, top), 90: (0, 1, 1, 0, -bottom, -left),
                      180: (-1, 0, 0, 1, right, -bottom), 270: (0, -1, -1, 0, top, right)}[turn]
        self.width, self.height = self.page.get_size()
        self.things, self._of, self._steps = [], [], 0
        self._walk(self.page.raw, raw.FPDFPage_CountObjects, raw.FPDFPage_GetObject, self.start, 0)

    # ── Its things ──────────────────────────────────────────────────────────

    @staticmethod
    def _times(m, k):
        a, b, c, d, e, f = m
        p, q, r, s, t, u = k
        return a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f

    def _matrix(self, thing):
        found = self.raw.FS_MATRIX()
        if not self.raw.FPDFPageObj_GetMatrix(thing, found):
            return 1, 0, 0, 1, 0, 0
        return found.a, found.b, found.c, found.d, found.e, found.f

    def _walk(self, holder, count, get, matrix, deep, faint=1.0):
        raw = self.raw
        for i in range(count(holder)):
            thing = get(holder, i)
            if not thing:
                continue
            kind = raw.FPDFPageObj_GetType(thing)
            if kind == raw.FPDF_PAGEOBJ_FORM and deep < 12:
                seen = (self._colour(raw.FPDFPageObj_GetFillColor, thing) or (0, 0, 0, 255))[3] / 255
                if seen > 0.995 or self._worded(thing, deep):     # else a faint drawing: it stays in one piece
                    self._walk(thing, raw.FPDFFormObj_CountObjects, raw.FPDFFormObj_GetObject,
                               self._times(matrix, self._matrix(thing)), deep + 1, faint * seen)
                    continue
            if len(self._of) >= self.MOST:
                raise OverflowError("too many parts")
            row = {'n': len(self._of), 'kind': 'other', 'o': faint, 'box': self._box(thing, matrix), 'clip': self._clip(thing, matrix)}
            if kind == raw.FPDF_PAGEOBJ_TEXT:
                row['kind'] = 'text'
            elif kind == raw.FPDF_PAGEOBJ_IMAGE:
                row['kind'] = 'picture'
                row['pixels'] = self._pixels(thing)
            elif kind == raw.FPDF_PAGEOBJ_PATH:
                row.update(self._drawing(thing, matrix), kind='path')
            self._of.append(thing)
            self.things.append(row)

    def _worded(self, form, deep) -> bool:
        """Is there a word in it?"""
        raw = self.raw
        for i in range(raw.FPDFFormObj_CountObjects(form)):
            thing = raw.FPDFFormObj_GetObject(form, i)
            kind = raw.FPDFPageObj_GetType(thing)
            if kind == raw.FPDF_PAGEOBJ_TEXT or (kind == raw.FPDF_PAGEOBJ_FORM and deep < 12 and self._worded(thing, deep + 1)):
                return True
        return False

    def _corners(self, matrix, left, bottom, right, top):
        spots = [(matrix[0] * x + matrix[2] * y + matrix[4], matrix[1] * x + matrix[3] * y + matrix[5])
                 for x in (left, right) for y in (bottom, top)]
        return (min(x for x, _ in spots), min(y for _, y in spots), max(x for x, _ in spots), max(y for _, y in spots))

    def _box(self, thing, matrix):
        from ctypes import c_float
        edge = [c_float() for _ in range(4)]
        if not self.raw.FPDFPageObj_GetBounds(thing, *edge):
            return None
        return self._corners(matrix, *(e.value for e in edge))

    def _clip(self, thing, matrix):
        """The outlines the thing is cut by, [[(command, numbers), …], …]."""
        raw = self.raw
        found = raw.FPDFPageObj_GetClipPath(thing)
        count = raw.FPDFClipPath_CountPaths(found) if found else 0
        out = []
        for i in range(max(0, min(count, 20))):
            steps = raw.FPDFClipPath_CountPathSegments(found, i)
            out.append(self._outline(lambda k, i=i: raw.FPDFClipPath_GetPathSegment(found, i, k), steps, matrix))
        return [o for o in out if o]

    def _outline(self, get, count, matrix):
        from ctypes import c_float
        raw = self.raw
        self._steps += max(0, count)
        if self._steps > self.MOST_STEPS:
            raise OverflowError("too many parts")
        out, curve = [], []
        x, y = c_float(), c_float()
        for k in range(count):
            step = get(k)
            raw.FPDFPathSegment_GetPoint(step, x, y)
            at = (matrix[0] * x.value + matrix[2] * y.value + matrix[4], matrix[1] * x.value + matrix[3] * y.value + matrix[5])
            kind = raw.FPDFPathSegment_GetType(step)
            if kind == raw.FPDF_SEGMENT_BEZIERTO:
                curve.extend(at)
                if len(curve) == 6:
                    out.append(('C', tuple(curve)))
                    curve = []
            else:
                out.append(('M' if kind == raw.FPDF_SEGMENT_MOVETO or not out else 'L', at))
            if raw.FPDFPathSegment_GetClose(step) and out:
                out.append(('Z', ()))
        return out

    def _colour(self, ask, thing):
        from ctypes import c_uint
        parts = [c_uint() for _ in range(4)]
        return tuple(p.value for p in parts) if ask(thing, *parts) else None

    def _drawing(self, thing, matrix):
        from ctypes import c_float, c_int
        raw = self.raw
        whole = self._times(matrix, self._matrix(thing))
        fill, line = c_int(), c_int()
        raw.FPDFPath_GetDrawMode(thing, fill, line)
        wide = c_float()
        raw.FPDFPageObj_GetStrokeWidth(thing, wide)
        more = abs(whole[0] * whole[3] - whole[1] * whole[2]) ** 0.5
        dash, count = [], raw.FPDFPageObj_GetDashCount(thing)
        if 0 < count <= 16:
            room = (c_float * count)()
            if raw.FPDFPageObj_GetDashArray(thing, room, count):
                dash = [v * more for v in room]
        return {'d': self._outline(lambda k: raw.FPDFPath_GetPathSegment(thing, k), raw.FPDFPath_CountSegments(thing), whole),
                'fill': self._colour(raw.FPDFPageObj_GetFillColor, thing) if fill.value else None, 'evenodd': fill.value == 1,
                'stroke': self._colour(raw.FPDFPageObj_GetStrokeColor, thing) if line.value else None,
                'sw': wide.value * more, 'dash': dash, 'cap': raw.FPDFPageObj_GetLineCap(thing)}

    def _pixels(self, thing):
        from ctypes import c_uint
        w, h = c_uint(), c_uint()
        return (w.value, h.value) if self.raw.FPDFImageObj_GetImagePixelSize(thing, w, h) else (0, 0)

    # ── Its letters ─────────────────────────────────────────────────────────

    def letters(self):
        """[{'c': character, 'n': its thing, 'x', 'y': where it stands, 'to': where the next one
        would, 'size', 'turn', 'font', 'weight', 'italic', 'fill', 'stroke', 'sw', 'mode'}, …]; the
        things with a letter whose character isn't known are left out."""
        from ctypes import c_double, c_float, c_int, c_void_p, cast, create_string_buffer
        import math
        raw = self.raw
        numbers = {cast(t, c_void_p).value: n for n, t in enumerate(self._of)}
        page = self.page.get_textpage()
        out, looks, unknown = [], {}, set()
        try:
            for i in range(min(page.count_chars(), 20000)):
                thing = raw.FPDFText_GetTextObject(page, i)
                n = numbers.get(cast(thing, c_void_p).value) if thing else None
                code = raw.FPDFText_GetUnicode(page, i)
                if n is None or raw.FPDFText_IsGenerated(page, i) == 1:
                    if out and code in (32, 13, 10) and out[-1]['c'] != ' ':
                        out.append(dict(out[-1], c=' ', made=True))
                    continue
                if raw.FPDFText_HasUnicodeMapError(page, i) == 1 or code in (0, 0xFFFE, 0xFFFF, 0xFFFD) or 0xE000 <= code <= 0xF8FF:
                    unknown.add(n)
                    continue
                if n not in looks:
                    font, look = raw.FPDFTextObj_GetFont(thing), {}
                    for ask in (raw.FPDFFont_GetBaseFontName, raw.FPDFFont_GetFamilyName):
                        room = create_string_buffer(200)
                        if font and ask(font, room, 200) and room.value and not look.get('font'):
                            look['font'] = room.value.decode('utf-8', 'replace')
                    lean = c_int()
                    look['italic'] = bool(font and raw.FPDFFont_GetItalicAngle(font, lean) and lean.value)
                    look['weight'] = raw.FPDFFont_GetWeight(font) if font else 400
                    wide = c_float()
                    raw.FPDFPageObj_GetStrokeWidth(thing, wide)
                    look.update(font_=font, sw=wide.value, mode=raw.FPDFTextObj_GetTextRenderMode(thing), n=n,
                                fill=self._colour(raw.FPDFPageObj_GetFillColor, thing),
                                stroke=self._colour(raw.FPDFPageObj_GetStrokeColor, thing))
                    looks[n] = look
                x, y, m = c_double(), c_double(), raw.FS_MATRIX()
                raw.FPDFText_GetCharOrigin(page, i, x, y)
                raw.FPDFText_GetMatrix(page, i, m)
                whole = self._times(self.start, (m.a, m.b, m.c, m.d, 0, 0))
                big = raw.FPDFText_GetFontSize(page, i)
                spot = (self.start[0] * x.value + self.start[2] * y.value + self.start[4],
                        self.start[1] * x.value + self.start[3] * y.value + self.start[5])
                turn = math.degrees(math.atan2(whole[1], whole[0]))
                high = abs(whole[0] * whole[3] - whole[1] * whole[2]) / (math.hypot(whole[0], whole[1]) or 1)
                wide = c_float()
                known = looks[n]['font_'] and raw.FPDFFont_GetGlyphWidth(looks[n]['font_'], code, big, wide) and wide.value > 0
                far = (wide.value if known else 0.5 * big) * math.hypot(whole[0], whole[1])
                lean = math.degrees(math.atan2(whole[3], whole[2])) - turn - 90
                out.append(dict(looks[n], c=chr(code), x=spot[0], y=spot[1], to=far, size=big * high, turn=turn,
                                italic=looks[n]['italic'] or 8 < abs((lean + 90) % 180 - 90) < 40,
                                flip=whole[0] * whole[3] - whole[1] * whole[2] > 0))
        finally:
            page.close()
        return [row for row in out if row['n'] not in unknown], unknown

    # ── Drawn by PDFium ─────────────────────────────────────────────────────

    def without(self, hidden, scale: float):
        """The page without these things (their numbers)."""
        return self._drawn(set(hidden), scale, False)

    def alone(self, shown, scale: float):
        """Only these things, with nothing behind them."""
        return self._drawn({n for n in range(len(self._of)) if n not in set(shown)}, scale, True)

    def _drawn(self, hidden, scale, clear):
        for n in hidden:
            self.raw.FPDFPageObj_SetIsActive(self._of[n], False)
        try:
            bitmap = self.page.render(scale=scale, may_draw_forms=False, draw_annots=False, rev_byteorder=False,
                                      **({'fill_color': (0, 0, 0, 0)} if clear else {}))
            try:
                return bitmap.to_pil().copy()
            finally:
                bitmap.close()
        finally:
            for n in hidden:
                self.raw.FPDFPageObj_SetIsActive(self._of[n], True)


def locked(error: Exception) -> bool:
    """Did opening fail because the PDF asks for a password?"""
    return 'password' in str(error).lower()
