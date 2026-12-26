"""
certificate_pdf.py — draws a certificate (UPG-123).

A4 landscape, in one of two styles the organiser picks per event ("classic",
"modern"), coloured per certificate type. The college's name, logo and colours
come from settings, not the code:

    COLLEGE_NAME         (default: university_info's name)
    COLLEGE_LOGO_PATH    (a file under static/, default static/img/email-logo.png)
    CERT_PRIMARY_COLOR   (default #0c1240)
    CERT_ACCENT_COLOR    (default #c9a020)

Names in Kannada or Devanagari are drawn in Noto Sans Kannada/Devanagari and
shaped with HarfBuzz; everything else in Noto Sans, or, on the organiser's
own design, in the font picked for each box (UPG-330). Text goes onto the canvas
as text, never as markup, so a value like "<b>" is printed as typed. A long
name shrinks to fit the page. The event's signatories (1 to 3, left to right)
sign at the bottom; the certificate number and a QR code to its verification
page on BASE_URL are in the corner.
"""
import io
import os
import re
from typing import List, Optional

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, shapeStr
from reportlab.pdfgen import canvas as rl_canvas

import certificate_fonts

ROOT = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(ROOT, 'static', 'fonts', 'certificate')
STYLES = ('classic', 'modern')
TYPE_ACCENTS = {'winner': '#b8860b', 'runner_up': '#7d8597', 'position': '#a0522d', 'merit': '#b8860b',
                'special_mention': '#6a4c93', 'volunteer': '#1b7f6b', 'coordinator': '#1b7f6b',
                'organiser': '#1b7f6b', 'judge': '#1b7f6b', 'speaker': '#1b7f6b'}
_FONTS = {'latin': 'CertNoto', 'kannada': 'CertNotoKannada', 'devanagari': 'CertNotoDevanagari'}
_FILES = {'latin': 'NotoSans', 'kannada': 'NotoSansKannada', 'devanagari': 'NotoSansDevanagari'}
_registered = False

# The fonts an organiser can pick for each box on their own design (UPG-330):
# key -> (label, regular file, bold file or None). Free fonts (SIL OFL 1.1),
# in static/fonts/certificate; 'noto' is the font the app always used.
FACES = {
    'noto':       ('Noto Sans (clean; the default)', 'NotoSans-Regular.ttf', 'NotoSans-Bold.ttf'),
    'poppins':    ('Poppins (modern)', 'Poppins-Regular.ttf', 'Poppins-Bold.ttf'),
    'montserrat': ('Montserrat (modern, wide)', 'Montserrat-Regular.ttf', 'Montserrat-Bold.ttf'),
    'playfair':   ('Playfair Display (elegant serif)', 'PlayfairDisplay-Regular.ttf', 'PlayfairDisplay-Bold.ttf'),
    'cinzel':     ('Cinzel (classic capitals)', 'Cinzel-Regular.ttf', 'Cinzel-Bold.ttf'),
    'tinos':      ('Tinos (looks like Times New Roman)', 'Tinos-Regular.ttf', 'Tinos-Bold.ttf'),
    'greatvibes': ('Great Vibes (script; no bold)', 'GreatVibes-Regular.ttf', None),
    'dancing':    ('Dancing Script (handwriting)', 'DancingScript-Regular.ttf', 'DancingScript-Bold.ttf'),
    'condensed':  ('Roboto Condensed (narrow, sporty)', 'RobotoCondensed-Regular.ttf', 'RobotoCondensed-Bold.ttf'),
    'jetbrains':  ('JetBrains Mono (code)', 'JetBrainsMono-Regular.ttf', 'JetBrainsMono-Bold.ttf'),
    'homemade':   ('Homemade Apple (signature; no bold)', 'HomemadeApple.ttf', None),
}
FACES.update((key, (name, f'{file}-Regular.ttf', f'{file}-Bold.ttf' if key in certificate_fonts.BOLD else None))
             for key, (name, _group, file, _words) in certificate_fonts.MORE.items())        # UPG-817
DEFAULT_FACE = 'noto'


class Face:
    """A font picked for a box: its registered regular and bold names and the
    characters it has. A character it lacks is drawn in Noto Sans instead."""

    def __init__(self, regular: str, bold: Optional[str]):
        self.regular, self.bold = regular, bold or regular
        self.chars = set(pdfmetrics.getFont(regular).face.charToGlyph)

    def has(self, ch: str) -> bool:
        return ord(ch) in self.chars


_faces: dict = {}


def builtin_face(key: str) -> Optional[Face]:
    """One of FACES, registered once; None for the default (drawn as always)."""
    if key not in FACES or key == DEFAULT_FACE:
        return None
    if key not in _faces:
        _label, regular, bold = FACES[key]
        name = f'CertFace-{key}'
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, regular)))
        if bold:
            pdfmetrics.registerFont(TTFont(name + '-Bold', os.path.join(FONT_DIR, bold)))
        _faces[key] = Face(name, name + '-Bold' if bold else None)
    return _faces[key]


def load_font(data: bytes, name: str):
    """A TrueType font from bytes, registered under `name`; TTFError when it
    isn't one ReportLab can embed (PostScript-outline .otf files aren't)."""
    font = TTFont(name, io.BytesIO(data))
    pdfmetrics.registerFont(font)
    return font


def uploaded_face(entry: dict) -> Optional[Face]:
    """An organiser's own font (UPG-330), loaded from private storage once.
    None when it can't be read: the box then prints in the default font."""
    name = f"CertUp-{str(entry.get('sha256') or '')[:16]}"
    if name not in _faces:
        try:
            from utils_storage import get_private
            load_font(entry.get('data') or get_private(entry['key']), name)     # `data`: a design file being looked at (UPG-815)
            _faces[name] = Face(name, None)
        except Exception:
            import logging
            logging.getLogger(__name__).warning("Certificate font %s couldn't be loaded; using Noto Sans",
                                                entry.get('id'))
            return None
    return _faces[name]


def face_for(key: str, design: Optional[dict] = None) -> Optional[Face]:
    """The Face for a box's font key: a ready font, or one of the design's uploaded fonts."""
    if key in FACES:
        return builtin_face(key)
    for entry in (design or {}).get('fonts') or []:
        if entry.get('id') == key:
            return uploaded_face(entry)
    return None


def _register_fonts():
    global _registered
    if _registered:
        return
    for script, name in _FONTS.items():
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, f'{_FILES[script]}-Regular.ttf')))
        pdfmetrics.registerFont(TTFont(name + '-Bold', os.path.join(FONT_DIR, f'{_FILES[script]}-Bold.ttf')))
    _registered = True


def _script(ch: str) -> str:
    code = ord(ch)
    if 0x0C80 <= code <= 0x0CFF:
        return 'kannada'
    if 0x0900 <= code <= 0x097F or 0xA8E0 <= code <= 0xA8FF:
        return 'devanagari'
    return 'latin'


def runs(text: str, face: Optional[Face] = None):
    """Split text into (script, piece) runs; spaces and marks stay with their run.
    With a chosen font, the Latin letters it has form 'face' runs (UPG-330)."""
    out: List[list] = []
    for ch in str(text or ''):
        kind = _script(ch) if (ch.isalpha() or ord(ch) > 0x08FF) else (out[-1][0] if out else 'latin')
        if face is not None and kind == 'latin' and face.has(ch):
            kind = 'face'
        elif face is not None and kind == 'face' and not face.has(ch):
            kind = 'latin'
        if out and out[-1][0] == kind:
            out[-1][1] += ch
        else:
            out.append([kind, ch])
    return [(k, s) for k, s in out]


def _font(script: str, bold: bool, face: Optional[Face] = None) -> str:
    if script == 'face' and face is not None:
        return face.bold if bold else face.regular
    return _FONTS['latin' if script == 'face' else script] + ('-Bold' if bold else '')


def _piece(script: str, piece: str, font: str, size: float):
    """What to draw for one run: Indic text shaped (joined conjuncts, placed vowel signs)."""
    return shapeStr(piece, font, size) if script not in ('latin', 'face') else piece


def text_width(text: str, size: float, bold: bool = False, face: Optional[Face] = None) -> float:
    """The drawn width, measured after shaping (shaped Indic text is narrower)."""
    _register_fonts()
    total = 0.0
    for script, piece in runs(text, face):
        font = _font(script, bold, face)
        total += pdfmetrics.stringWidth(_piece(script, piece, font, size), font, size)
    return total


def draw_text(c, x: float, y: float, text: str, size: float, bold: bool = False, align: str = 'center',
              color=None, face: Optional[Face] = None):
    """Draw text in the right font for each script, shaped where needed."""
    _register_fonts()
    width = text_width(text, size, bold, face)
    if align == 'center':
        x -= width / 2
    elif align == 'right':
        x -= width
    if color is not None:
        c.setFillColor(color)
    for script, piece in runs(text, face):
        font = _font(script, bold, face)
        drawn = _piece(script, piece, font, size)
        c.setFont(font, size)
        c.drawString(x, y, drawn)
        x += pdfmetrics.stringWidth(drawn, font, size)


def fit_size(text: str, max_width: float, size: float, minimum: float = 12, bold: bool = True,
             face: Optional[Face] = None) -> float:
    """The largest size up to `size` at which text fits max_width."""
    while size > minimum and text_width(text, size, bold, face) > max_width:
        size -= 1
    return size


def name_lines(name: str, max_width: float, size: float = 34) -> tuple:
    """(size, lines) for the recipient's name: one line down to 22 pt, else two
    lines, smaller as needed, so even a very long name stays inside the page."""
    one = fit_size(name, max_width, size, minimum=22)
    if text_width(name, one, True) <= max_width:
        return one, [name]
    two = 22
    while two > 9:
        lines = _wrap(name, max_width, two, bold=True)
        if len(lines) <= 2 and all(text_width(line, two, True) <= max_width for line in lines):
            return two, lines
        two -= 1
    return fit_size(name, max_width, 22, minimum=6), [name]


def _wrap(text: str, max_width: float, size: float, bold: bool = False, face: Optional[Face] = None) -> List[str]:
    words, lines, line = str(text or '').split(), [], ''
    for word in words:
        trial = f'{line} {word}'.strip()
        if line and text_width(trial, size, bold, face) > max_width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines or ['']


def branding() -> dict:
    """The college's name, logo and colours, from settings."""
    try:
        from university_info import UNIVERSITY
        default_name = UNIVERSITY['name']
    except Exception:
        default_name = 'University'
    logo = os.environ.get('COLLEGE_LOGO_PATH') or 'static/img/email-logo.png'
    logo_path = os.path.normpath(os.path.join(ROOT, logo))
    if not logo_path.startswith(os.path.join(ROOT, 'static')) or not os.path.isfile(logo_path):
        logo_path = ''
    brand = {'name': os.environ.get('COLLEGE_NAME') or default_name, 'logo': logo_path,
             'primary': os.environ.get('CERT_PRIMARY_COLOR') or '#0c1240',
             'accent': os.environ.get('CERT_ACCENT_COLOR') or '#c9a020'}
    try:    # what the Super Admin saved on the institution page wins (UPG-268)
        import services_institution
        from models import db
        kept = services_institution.saved(db)
        brand.update({target: kept[key] for key, target in
                      (('name', 'name'), ('primary_color', 'primary'), ('accent_color', 'accent')) if kept.get(key)})
    except Exception:
        pass
    return brand


def _color(value: str, fallback: str):
    return HexColor(value if re.fullmatch(r'#[0-9a-fA-F]{6}', str(value or '')) else fallback)


def _qr(url: str) -> ImageReader:
    import qrcode
    img = qrcode.make(url, box_size=8, border=1)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return ImageReader(buf)


def _date_line(data: dict) -> str:
    from services_certificate_design import date_text       # "3 March 2031", as in every other design
    return date_text(data)


def render(*, number: str, name: str, data: dict, cert_type: str, signatories: List[dict],
           verify_url: str, issued_on: str, style: str = 'classic',
           signature_bytes: Optional[dict] = None) -> bytes:
    """The certificate as PDF bytes. `data` is the record's wording (services_certificates.wording);
    `signature_bytes` maps a signatory id to its trimmed PNG."""
    _register_fonts()
    brand = branding()
    primary = _color(brand['primary'], '#0c1240')
    accent = _color(TYPE_ACCENTS.get(cert_type) or brand['accent'], '#c9a020')
    style = style if style in STYLES else 'classic'
    W, H = landscape(A4)
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f"{data.get('title', 'Certificate')} — {name}")
    c.setAuthor(brand['name'])
    c.setSubject(f'Certificate {number}')

    # Frame
    c.setFillColor(HexColor('#fffdf7'))
    c.rect(0, 0, W, H, fill=1, stroke=0)
    if style == 'classic':
        c.setStrokeColor(primary); c.setLineWidth(3); c.rect(20, 20, W - 40, H - 40)  # noqa: E702
        c.setStrokeColor(accent); c.setLineWidth(1.2); c.rect(30, 30, W - 60, H - 60)  # noqa: E702
    else:
        c.setFillColor(primary); c.rect(0, H - 18, W, 18, fill=1, stroke=0)  # noqa: E702
        c.setFillColor(accent); c.rect(0, 0, W, 10, fill=1, stroke=0)  # noqa: E702
        c.rect(0, 0, 14, H, fill=1, stroke=0)

    # Head: logo and college
    top = H - 62
    if brand['logo']:
        # The college's logo is light lettering made for dark backgrounds: give it a panel in its colour
        c.setFillColor(primary)
        c.roundRect(W / 2 - 125, top - 58, 250, 70, 8, fill=1, stroke=0)
        try:
            c.drawImage(ImageReader(brand['logo']), W / 2 - 115, top - 52, width=230, height=58,
                        preserveAspectRatio=True, mask='auto', anchor='c')
        except Exception:
            pass
    draw_text(c, W / 2, top - 74, brand['name'].upper(), 15, bold=True, color=primary)
    if data.get('department'):
        draw_text(c, W / 2, top - 92, data['department'], 10, color=HexColor('#55607a'))

    # Title and recipient
    draw_text(c, W / 2, H - 205, data.get('title') or 'Certificate', 30, bold=True, color=accent)
    draw_text(c, W / 2, H - 238, 'This is to certify that', 13, color=HexColor('#333a4d'))
    size, lines = name_lines(name, W - 180)
    drop = 0 if len(lines) == 1 else size + 4
    for i, line in enumerate(lines):
        draw_text(c, W / 2, H - 282 + (drop / 2 if i == 0 and drop else 0) - (drop / 2 if i else 0),
                  line, size, bold=True, color=primary)
    c.setStrokeColor(accent); c.setLineWidth(0.8)  # noqa: E702
    c.line(W / 2 - 220, H - 292 - drop / 2, W / 2 + 220, H - 292 - drop / 2)

    y = H - 314 - drop / 2
    who = ', '.join(p for p in (data.get('designation'), data.get('institution')) if p)
    if who:
        draw_text(c, W / 2, y, who, fit_size(who, W - 200, 12, bold=False), color=HexColor('#333a4d'))
        y -= 20
    sentence = f"{data.get('phrase') or 'for participating in'} {data.get('event_title') or ''}"
    if data.get('team'):
        sentence += f" as a member of {data['team']}"
    when = _date_line(data)
    if when:
        sentence += f", held on {when}"
    if data.get('hours'):
        sentence += f", {float(data['hours']):g} hours"
    if data.get('points'):
        sentence += f" ({float(data['points']):g} activity points)"
    for line in _wrap(sentence + '.', W - 200, 13)[:3]:
        draw_text(c, W / 2, y, line, 13, color=HexColor('#333a4d'))
        y -= 19

    # Signatories, left to right
    ordered = sorted(signatories or [], key=lambda s: s.get('order', 0))[:3]
    if ordered:
        slot = (W - 300) / len(ordered)
        for i, sig in enumerate(ordered):
            cx = 150 + slot * i + slot / 2
            image = (signature_bytes or {}).get(sig.get('id'))
            if image:
                try:
                    c.drawImage(ImageReader(io.BytesIO(image)), cx - 75, 146, width=150, height=48,
                                preserveAspectRatio=True, mask='auto', anchor='c')
                except Exception:
                    pass
            c.setStrokeColor(primary); c.setLineWidth(0.6)  # noqa: E702
            c.line(cx - 85, 142, cx + 85, 142)
            draw_text(c, cx, 128, sig.get('name') or '', fit_size(sig.get('name') or '', min(slot - 20, 200), 11),
                      bold=True, color=primary)
            draw_text(c, cx, 114, sig.get('title') or '',
                      fit_size(sig.get('title') or '', min(slot - 20, 210), 9, bold=False), color=HexColor('#55607a'))

    # Number, date and QR code
    c.drawImage(_qr(verify_url), W - 112, 50, width=66, height=66)
    grey = HexColor('#55607a')
    draw_text(c, W - 79, 38, 'Scan to verify', 7.5, bold=True, color=primary)
    draw_text(c, 52, 70, f'Certificate No. {number}', 9, bold=True, align='left', color=grey)
    draw_text(c, 52, 57, f'Issued on {issued_on}', 8.5, align='left', color=grey)
    draw_text(c, 52, 45, f'Verify at {verify_url}', fit_size(f'Verify at {verify_url}', W - 230, 8, bold=False),
              align='left', color=grey)
    c.showPage()
    c.save()
    return buf.getvalue()


def fit_box(text: str, max_width: float, size: float, bold: bool, face: Optional[Face] = None) -> tuple:
    """(size, lines) for text in a box: one line down to 60% of the set size,
    then two lines, then smaller, so it never leaves the box's width."""
    floor = max(6.0, size * 0.6)
    one = fit_size(text, max_width, size, minimum=floor, bold=bold, face=face)
    if text_width(text, one, bold, face) <= max_width:
        return one, [text]
    two = one
    while two >= 6:
        lines = _wrap(text, max_width, two, bold=bold, face=face)
        if len(lines) <= 2 and all(text_width(line, two, bold, face) <= max_width for line in lines):
            return two, lines
        two -= 1
    return fit_size(text, max_width, floor, minimum=3, bold=bold, face=face), [text]


QR_SIZE = 62          # about 22 mm
QR_MARGIN = 24        # about 8.5 mm from the page's edges


def qr_box(corner: str, W: float, H: float) -> tuple:
    """(x, y) of the QR code's bottom-left corner, in points from the page's bottom left."""
    left = corner in ('bl', 'tl')
    top = corner in ('tr', 'tl')
    x = QR_MARGIN if left else W - QR_MARGIN - QR_SIZE
    y = H - QR_MARGIN - QR_SIZE if top else QR_MARGIN + 10      # room for the number under it
    return x, y


def qr_place(qr: dict, W: float, H: float) -> tuple:
    """(x, y, side) of the QR code in points from the page's bottom left: where
    it was put in the first designer (UPG-553), else the chosen corner at QR_SIZE."""
    box = qr.get('box') if isinstance(qr, dict) else None
    if isinstance(box, dict):
        try:
            side = W * float(box['size']) / 100
            return W * float(box['x']) / 100, H - H * float(box['y']) / 100 - side, side
        except (KeyError, TypeError, ValueError):
            pass
    x, y = qr_box((qr or {}).get('corner') or 'br', W, H)
    return x, y, QR_SIZE


def placed_qr(qr: dict, W: float, H: float) -> tuple:
    """(side, x, y) of a QR placed by the organiser (UPG-315): its side from
    `size` (% of the page's width), its top-left corner from `x` and `y` (% of
    the page), returned as the bottom-left corner in points."""
    side = W * min(max(float(qr.get('size') or 12), 5), 30) / 100
    x = min(max(W * float(qr.get('x') or 0) / 100, 0), W - side)
    top = min(max(H * float(qr.get('y') or 0) / 100, 0), H - side)
    return side, x, H - top - side


def render_design(*, number: str, name: str, data: dict, design: dict, image: bytes, verify_url: str) -> bytes:
    """A certificate on the organiser's own design (UPG-206): the design full
    page, the name (and any other boxes switched on) where the organiser
    placed them, and the number with a small QR code in the chosen corner,
    or the QR alone in the box the organiser placed (UPG-315)."""
    from services_certificate_design import FIELDS, values
    _register_fonts()
    W, H = landscape(A4) if design.get('orientation') != 'portrait' else A4
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f"{data.get('title', 'Certificate')} — {name}")
    c.setAuthor(branding()['name'])
    c.setSubject(f'Certificate {number}')
    c.drawImage(ImageReader(io.BytesIO(image)), 0, 0, width=W, height=H)

    texts = values(name, data, number)
    for key in FIELDS:
        box = (design.get('fields') or {}).get(key) or {}
        text = str(texts.get(key) or '').strip()
        if not box.get('on') or not text:
            continue
        width = W * float(box['w']) / 100
        left = W * float(box['x']) / 100
        middle = H - H * float(box['y']) / 100            # the box's centre line
        bold = bool(box.get('bold'))
        face = face_for(str(box.get('font') or DEFAULT_FACE), design)       # UPG-330
        size, lines = fit_box(text, width, float(box['size']), bold, face)
        gap = size * 1.15
        align = box.get('align') if box.get('align') in ('left', 'center', 'right') else 'center'
        x = left if align == 'left' else left + width if align == 'right' else left + width / 2
        first = middle + gap * (len(lines) - 1) / 2 - size * 0.35
        for i, line in enumerate(lines):
            draw_text(c, x, first - gap * i, line, size, bold=bold, align=align,
                      color=_color(str(box.get('color') or ''), '#1a1a1a'), face=face)

    qr = design.get('qr') or {}
    if qr.get('corner') == 'place':          # in the organiser's box (UPG-315): the design frames it
        side, qx, qy = placed_qr(qr, W, H)
        c.drawImage(_qr(verify_url), qx, qy, width=side, height=side)
        c.showPage()
        c.save()
        return buf.getvalue()
    qx, qy, qs = qr_place(qr, W, H)
    label = f'No. {number}'
    size = fit_size(label, qs + 2 * QR_MARGIN - 8, 7 * qs / QR_SIZE, minimum=5, bold=False)
    edge = qs * 3 / 31                       # with the picture's own square: four empty squares, so phones find it (UPG-808)
    half = max(qs / 2 + edge, text_width(label, size) / 2 + 3)
    c.setFillColor(HexColor('#ffffff'))
    c.rect(qx + qs / 2 - half, qy - size - 5, 2 * half, qs + size + 5 + edge, fill=1, stroke=0)
    c.drawImage(_qr(verify_url), qx, qy, width=qs, height=qs)
    draw_text(c, qx + qs / 2, qy - size - 2, label, size, color=HexColor('#333a4d'))
    c.showPage()
    c.save()
    return buf.getvalue()


def to_png(pdf: bytes, scale: float = 2.0) -> bytes:
    """The certificate's first page as a PNG (for previews and LinkedIn)."""
    from services_pdf_read import open_pdf, picture
    with open_pdf(pdf) as doc:
        image = picture(doc[0], scale)
    buf = io.BytesIO()
    image.save(buf, format='PNG')
    return buf.getvalue()


def to_webp(pdf: bytes, longest: int) -> bytes:
    """The first page as a small picture for a web page, `longest` pixels on its long side."""
    from services_pdf_read import open_pdf, picture
    with open_pdf(pdf) as doc:
        image = picture(doc[0], longest / max(doc[0].get_size()))
    buf = io.BytesIO()
    image.save(buf, format='WEBP', quality=84, method=4)
    return buf.getvalue()


def text_of(pdf: bytes) -> str:
    """The PDF's text (tests check what a certificate says)."""
    from services_pdf_read import open_pdf
    with open_pdf(pdf) as doc:
        return '\n'.join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
