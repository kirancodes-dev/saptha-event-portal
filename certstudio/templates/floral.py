"""
certstudio/templates/floral.py — flowers and leaves, and certificates with a place for a picture (UPG-802).
"""
from ._page import LINES, WHAT, Page, ready

PICTURE = 'Picture (put a photo here)'


def wreath(colours, fonts, ring, tones, box, given):
    """A wreath at the left holds the title; the person at its right."""
    p = Page('landscape', colours, fonts)
    x, y, w = box
    p.art(ring, x, y, w, tones, nm='Wreath')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', x + w / 2 - 88, y + w / 2 - 36, 176, 72, 23, '@head', '@1',
           lh=1.3)
    p.logo(786, 56, 184, al='r')
    p.text('Given to', given, 420, 146, 366, 18, 13.5, fill='@4', al='r')
    p.name(406, 168, 380, 88, 56, '@script', '@1', 'r')
    p.rule(586, 268, 200, '@2', 1.4)
    p.text('What for', LINES, 406, 286, 380, 78, 14, al='r', va='t', lh=1.55)
    p.foot(56, 458, 730)
    return p


def garden(colours, fonts, corner, tones, size, divider, given):
    """Large flowers grow into the page from its upper corners."""
    p = Page('landscape', colours, fonts, bg='@5')
    p.art(corner, 0, 0, size, tones, nm='Flowers, left')
    p.art(corner, p.w - size, 0, size, tones, nm='Flowers, right', fx=1)
    p.logo(p.cx, 40, 184, al='c')
    p.text('Title', '{{title}}', 191, 104, 460, 64, 46, '@script', '@1', one=1)
    p.art(divider, p.cx - 70, 172, 140, ['@2', '@1'], nm='Ornament')
    p.text('Given to', given, 221, 204, 400, 18, 13, fill='@4', i=1)
    p.name(161, 226, 520, 72, 44, '@head', '@3')
    p.text('What for', LINES, 151, 316, 540, 74, 14, lh=1.55)
    p.rule(56, 432, 730, '@6', 1.4)
    p.foot(56, 456, 730)
    return p


def branch(colours, fonts, stem, tones, given):
    """Branches hang down a tinted strip at the right."""
    p = Page('landscape', colours, fonts)
    p.rect('Strip', 652, 0, 190, 430, '@6')
    for n, (x, y, w, turn, fx) in enumerate(((660, -60, 92, 7, None), (712, -10, 116, -5, 1), (768, -80, 96, 3, None))):
        p.art(stem, x, y, w, tones, nm=f'Branch {n + 1}', r=180 + turn, fx=fx)
    p.logo(56, 48, 184)
    p.text('Title', '{{title}}', 56, 122, 570, 54, 40, '@head', '@1', 'l', one=1)
    p.text('Given to', given, 56, 184, 500, 18, 13, fill='@4', al='l', i=1)
    p.name(56, 206, 560, 78, 58, '@script', '@3', 'l')
    p.rule(56, 296, 90, '@2', 2)
    p.text('What for', WHAT, 56, 312, 540, 74, 14.5, al='l', va='t', lh=1.6)
    p.foot(56, 458, 730)
    return p


def _picture(p, shape, x, y, w, h, line='@2', gap=6):
    """A place for a photo, that looks finished without one too."""
    p.shape('Picture frame', shape, x - gap, y - gap, w + 2 * gap, h + 2 * gap, None, stroke=line, sw=2)
    p.shape(PICTURE, shape, x, y, w, h, '@6')
    wide = min(w, h) * 0.36
    p.logo(x + w / 2, y + h / 2 - wide / 0.747 / 2, wide, 'crest', 'c')


def portrait_photo(colours, fonts, shape, box, given):
    """The person's photo at the left, their name beside it."""
    p = Page('landscape', colours, fonts)
    p.rect('Side', 0, 0, 170, 424, '@1')
    _picture(p, shape, *box)
    p.logo(786, 48, 184, al='r')
    p.text('Title', '{{title}}', 326, 112, 460, 46, 33, '@head', '@1', 'l', b=1, one=1)
    p.text('Given to', given, 326, 170, 440, 18, 13, fill='@4', al='l')
    p.name(326, 192, 460, 76, 48, '@head', '@3', 'l')
    p.rect('Dash', 326, 280, 64, 4, '@2')
    p.text('What for', LINES, 326, 298, 460, 78, 14.5, al='l', va='t', lh=1.55)
    p.rule(0, 424, p.w, '@2', 2)
    p.foot(56, 458, 730)
    return p


def group_photo(colours, fonts, given):
    """Three pictures of the day side by side at the head."""
    p = Page('landscape', colours, fonts)
    for n, (x, w) in enumerate(((0, 262), (270, 302), (580, 262))):
        p.rect(PICTURE if not n else f'{PICTURE}, {n + 1}', x, 0, w, 150, ('@6', '@1', '@6')[n])
    p.logo(p.cx, 52, 190, 'logo-light', 'c')
    for x, key in ((101, 'icon-camera'), (681, 'icon-people')):
        p.art(key, x, 45, 60, ['@1', '@2'])
    p.rect('Line under the pictures', 0, 156, p.w, 4, '@2')
    p.text('Title', '{{title}}', 121, 182, 600, 46, 34, '@head', '@1', b=1, one=1)
    p.text('Given to', given, 171, 232, 500, 18, 13, fill='@4')
    p.name(131, 254, 580, 70, 50, '@script', '@3')
    p.text('What for', LINES, 151, 334, 540, 74, 14, lh=1.55)
    p.foot(56, 458, 730)
    return p


ROSE = ['#5d8a66', '#d0597b']
TEMPLATES = [
    ready(wreath('#5c3a4d #d98ba3 #37242f #7d6a74 #fffdfb #f9e9ee', ('playfair', 'noto', 'greatvibes'),
                 'wreath-flowers', ['#7fa184', '#e294aa', '#f3c969'], (36, 50, 338),
                 'Presented with love and thanks to'),
          'spring-wreath', 'Spring Wreath', 'Elegant', 'flower wreath floral pink spring women day farewell'),
    ready(wreath('#8a4b08 #e8912d #3a2510 #7a6650 #fffcf3 #fdeed2', ('cinzel', 'noto', 'dancing'),
                 'wreath-marigold', ['#f0a024', '#d96a12', '#4f7f3a'], (36, 50, 338), 'Presented with joy to'),
          'marigold-ring', 'Marigold Ring', 'Indian', 'marigold wreath festival orange flower traditional ethnic day'),
    ready(wreath('#2f5d50 #a9c4a4 #20372f #5f746c #fffffb #ebf3ea', ('montserrat', 'noto', 'dancing'),
                 'wreath-half', ['#6f9b7d', '#c9dcc2', '#dba86b'], (36, 50, 338), 'Presented with thanks to'),
          'quiet-meadow', 'Quiet Meadow', 'Elegant', 'leaf wreath green simple nature calm yoga wellness'),
    ready(garden('#8c2f4b #c9a45c #3a1c26 #7b626a #fffdfb #f7e5e9', ('playfair', 'noto', 'greatvibes'), 'corner-rose',
                 ROSE, 190, 'divider-flower', 'Given with affection to'),
          'rose-garden', 'Rose Garden', 'Elegant', 'rose flower pink floral elegant script wedding farewell'),
    ready(garden('#24534a #b99a5b #1d312c #60736e #fffefa #e8f0ea', ('cinzel', 'noto', 'dancing'), 'corner-fern',
                 ['#3f7a63', '#a9c7a0'], 190, 'divider-laurel', 'Given with thanks to'),
          'fern-valley', 'Fern Valley', 'Elegant', 'fern leaf green botanical elegant nature forest'),
    ready(garden('#5a4a8a #c08bb5 #2a2340 #6d6784 #fffeff #efebf8', ('playfair', 'noto', 'greatvibes'), 'corner-lily',
                 ['#7f9f7a', '#8a78c2'], 190, 'divider-vine', 'Given with affection to'),
          'lily-pond', 'Lily Pond', 'Elegant', 'lily flower violet floral elegant script soft'),
    ready(branch('#33524a #c98d5a #22332e #64756f #fffefa #e9f0ea', ('playfair', 'noto', 'greatvibes'),
                 'branch-eucalyptus', ['#6d9484'], 'With grateful thanks to'),
          'eucalyptus', 'Eucalyptus', 'Elegant', 'eucalyptus branch leaf green soft minimal botanical'),
    ready(portrait_photo('#1d3f66 #e8a33d #1c2a3b #5e6b7c #ffffff #e9f0f8', ('montserrat', 'noto', 'dancing'),
                         'ellipse', (66, 108, 208, 208), 'Awarded to'),
          'face-of-the-day', 'Face of the Day', 'Modern',
          'photo picture portrait student of the year best circle blue'),
    ready(portrait_photo('#6b1f3a #d9a441 #2f1620 #735c66 #fffdfa #f8ebe6', ('playfair', 'noto', 'dancing'),
                         'arch', (76, 70, 188, 284), 'Awarded to'),
          'arched-portrait', 'Arched Portrait', 'Elegant', 'photo picture portrait arch maroon gold achiever'),
    ready(group_photo('#22315c #f0913a #1c2540 #5f6883 #ffffff #e8ecf8', ('poppins', 'noto', 'dancing'),
                      'Presented to'),
          'day-in-pictures', 'Day in Pictures', 'Modern', 'photo pictures collage memories event trip visit blue'),
]
