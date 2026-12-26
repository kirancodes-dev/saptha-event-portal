"""
tests/studio_browser.py — draws certificate designs with the browser's engine
(static/js/certstudio/draw.js) in headless Chromium, to compare them with the
PDF engine's (UPG-800). Nothing leaves the machine: see tests/headless.py.
"""
import base64
import io
import json

from PIL import Image, ImageChops, ImageFilter

from certstudio import document, fonts, layout, library, logos, pdf
from tests.headless import _serve_static, chromium

PAGE = '''<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#fff}svg{display:block}</style>
<body><script src="/static/js/certstudio/draw.js"></script></body>'''
LINK = 'https://portal.example/v/SE-2026-AB12-CD34-5'


class Studio:
    """One browser page with the engine in it. Use as a context manager."""

    def __enter__(self):
        self.p, self.browser = chromium()
        self.tab = self.browser.new_page(viewport={'width': 842, 'height': 842}, device_scale_factor=2)
        self.errors = []
        self.tab.on('pageerror', lambda e: self.errors.append(str(e)))
        self.tab.route('**/*', lambda route: route.fulfill(status=200, body=PAGE, content_type='text/html')
                       if route.request.resource_type == 'document' else _serve_static(route))
        self.tab.goto('http://localhost/studio-test')
        self.tab.evaluate('''([fonts, shapes, art, logos, qr]) => {
            window.qr = qr;
            window.pictures = {};
            window.engine = CertDraw.create({fonts, shapes, art, logos, assetUrl: id => window.pictures[id]});
        }''', [fonts.listing(), library.shapes(), {**library.art(), **{k: library.event_picture(k) for k in library.pictures()}}, {
            k: {'url': url_of(b), 'ar': r} for k, (b, r) in logos.pictures().items()}, layout.qr_rows(LINK)])
        return self

    def __exit__(self, *_exc):
        self.browser.close()
        self.p.stop()

    def picture(self, doc, values=None, people=None, pictures=None):
        """The page as the browser draws it, at 2 pixels a point."""
        w, h = document.size(doc)
        people = [dict(p, image=url_of(p['image']) if p.get('image') else None) for p in people or []]
        self.tab.evaluate('''async ([doc, values, people, pictures, w, h]) => {
            window.pictures = pictures;
            await engine.loadFonts(doc, values);
            document.querySelectorAll('body > svg:not([aria-hidden])').forEach(s => s.remove());
            const svg = document.createElementNS(CertDraw.SVG, 'svg');
            svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
            svg.style.cssText = `width:${w}px;height:${h}px`;
            svg.append(...engine.page(doc, {values, people, qr: window.qr}).map(CertDraw.dom));
            document.body.prepend(svg);
            await Promise.all(Array.from(svg.querySelectorAll('image'), i => new Promise(done => {
                const probe = new Image(); probe.onload = probe.onerror = done; probe.src = i.getAttribute('href');
            })));
            await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
        }''', [doc, values or document.samples(), people, {k: url_of(v) for k, v in (pictures or {}).items()}, w, h])
        shot = self.tab.screenshot(clip={'x': 0, 'y': 0, 'width': w, 'height': h})
        return Image.open(io.BytesIO(shot)).convert('RGB')

    def layout(self, doc, item, values=None):
        """The browser's lines and letters of one text item."""
        return self.tab.evaluate('''async ([doc, item, values]) => {
            await engine.loadFonts(doc, values);
            const b = engine.text(item, values, doc.theme);
            return {size: b.size, over: b.over, top: b.top, left: b.left, width: b.width, height: b.height,
                lines: b.lines.map(l => ({x: l.x, y: l.y, w: l.w, parts: l.parts.map(p => [p.kind, p.text, p.x, p.w])})),
                glyphs: b.glyphs.map(g => [g.x, g.y, g.r, g.w, g.part.text])};
        }''', [doc, item, values or document.samples()])


def url_of(data):
    kind = 'image/jpeg' if data[:3] == b'\xff\xd8\xff' else 'image/png'
    return f'data:{kind};base64,' + base64.b64encode(data).decode()


def printed(doc, values=None, people=None, pictures=None):
    """The same page from the PDF, at the same size."""
    import certificate_pdf
    made = pdf.render(doc, values or document.samples(), people=people, verify_url=LINK, pictures=pictures)
    w, h = document.size(doc)
    image = Image.open(io.BytesIO(certificate_pdf.to_png(made, 2))).convert('RGB')
    return made, image.resize((int(w * 2), int(h * 2))) if image.size != (w * 2, h * 2) else image


def difference(one, two):
    """(how different two pictures are on average, the share of pixels that
    are clearly different), after softening the edges a little: the two
    programs smooth the edge of a letter differently."""
    a, b = (i.filter(ImageFilter.GaussianBlur(2)) for i in (one, two))
    grey = ImageChops.difference(a, b).convert('L')
    counts = grey.histogram()
    total = sum(counts)
    return sum(i * n for i, n in enumerate(counts)) / total, sum(counts[40:]) / total


def dump(value):
    return json.dumps(value, ensure_ascii=False)
