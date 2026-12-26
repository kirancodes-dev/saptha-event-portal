"""
certstudio/templates/modern.py — clean, present-day certificates: side panels, big type, cards (UPG-802).
"""
from ._page import LINES, WHAT, Page, ready

NAVY = '#12284c #e0a526 #1f2937 #64748b #ffffff #eef2f8'
TEAL = '#0f4c5c #f2a541 #1f2a30 #5f7078 #ffffff #e8f1f2'
INDIGO = '#312e81 #f97362 #1f2040 #6b6f8d #ffffff #eeefff'
BLACK = '#111111 #e4572e #1c1c1c #6b6b6b #ffffff #f2f0ec'
FOREST = '#1b4332 #95b46a #1f2a24 #5d6d63 #ffffff #edf3ea'
PLUM = '#4a1942 #e07a5f #2a1f2b #75697a #ffffff #f8eef1'
SLATE = '#334155 #0ea5a4 #1e293b #64748b #ffffff #eef2f6'
BLUE = '#1d4ed8 #f59e0b #111827 #5b6475 #ffffff #eaf0ff'


def sidebar(colours, fonts, edge, pattern, size, given, name=36):
    """A coloured panel at the left with the logo and the title; the rest at its right."""
    p = Page('landscape', colours, fonts)
    outer = {'straight': 'M0 0H246V595H0Z', 'slant': 'M0 0H278L218 595H0Z',
             'wave': 'M0 0H246C296 120 212 210 246 320C272 420 220 500 250 595H0Z'}[edge]
    p.path('Panel edge', outer, '@2')
    inner = {'straight': 'M0 0H238V595H0Z', 'slant': 'M0 0H268L208 595H0Z',
             'wave': 'M0 0H236C286 120 202 210 236 320C262 420 210 500 240 595H0Z'}[edge]
    p.path('Panel', inner, '@1')
    p.pattern(pattern, 0, 360, 206, 235, size, ['@5', '@5'], o=0.1)
    p.logo(30, 48, 168, 'logo-light')
    p.rule(32, 216, 40, '@2', 3)
    p.text('Title', '{{title}}', 30, 226, 184, 110, 26, '@head', '@5', 'l', lh=1.18, va='t', b=1)
    left, wide = 300, 494
    p.text('Given to', given, left, 92, wide, 20, 13.5, fill='@4', al='l')
    p.name(left, 122, wide, 68, name, '@head', '@1', 'l', b=1)
    p.rule(left, 206, 70, '@2', 3)
    p.text('What for', WHAT, left, 230, wide, 100, 15.5, al='l', va='t', lh=1.55)
    p.text('Issued on', '[Issued on {{issued_on}}]', left, 356, wide, 14, 9.5, fill='@4', al='l')
    p.foot(left - 4, 454, wide + 4, 'r', gap=16)
    return p


def bigtype(colours, fonts, mark, given, title=48, who='@2'):
    """The title in very large letters, everything on one left edge."""
    p = Page('landscape', colours, fonts)
    if mark == 'circle':
        p.shape('Large circle', 'ellipse', 590, -120, 380, 380, '@2')
        p.shape('Small circle', 'ellipse', 560, 208, 54, 54, '@1')
    elif mark == 'bars':
        for n, (x, h, c) in enumerate(((628, 250, '@1'), (682, 190, '@2'), (736, 290, '@1'), (790, 140, '@2'))):
            p.rect('Bar', x, 0, 54, h, c)
    else:
        p.shape('Quarter', 'quarter-circle', 612, 0, 115, 115, '@2')
        p.rect('Square', 727, 0, 115, 115, '@1')
        p.shape('Quarter', 'quarter-circle', 727, 115, 115, 115, '@6', fx=1)
        p.shape('Dot', 'ellipse', 755, 28, 58, 58, '@5')
    p.logo(56, 44, 186)
    p.text('Title', '{{title}}', 53, 118, 520, 120, title, '@head', '@1', 'l', lh=1.04, b=1, ls=-15)
    p.text('Given to', given, 56, 258, 500, 18, 13, fill='@4', al='l')
    p.name(56, 280, 690, 56, 38, '@head', who, 'l', b=1)
    p.text('What for', WHAT, 56, 344, 560, 64, 14, al='l', va='t', lh=1.5)
    p.rule(56, 432, 730, '@1', 1.2)
    p.foot(46, 454, 740, 'r')
    return p


def wing(colours, fonts, side, emblem, given, size=118, who='@1', script=False, shift=0):
    """A curved or folded shape down the left side with an emblem on it."""
    p = Page('landscape', colours, fonts)
    p.art(side, -shift, 0, p.w, ['@1', '@2'], h=p.h)
    if emblem == 'crest':
        p.logo(104, 236, size, 'crest', 'c')
    else:
        p.art(emblem, 96 - size / 2, 297 - size / 2, size, ['@2', '@5'], nm='Emblem')
    left, wide = 288, 508
    p.logo(left, 48, 180)
    p.text('Title', '{{title}}', left, 124, wide, 44, 32, '@head', '@1', 'l', one=1)
    p.rule(left, 178, 64, '@2', 3)
    p.text('Given to', given, left, 200, wide, 18, 13, fill='@4', al='l')
    p.name(left, 222, wide, 64, 50 if script else 38, '@script' if script else '@head', who, 'l')
    p.text('What for', WHAT, left, 298, wide - 20, 74, 14, al='l', va='t', lh=1.5)
    p.foot(left - 6, 446, wide + 6, 'r', gap=16)
    return p


def masthead(colours, fonts, shape, pattern, size, given, script=False):
    """A wide coloured head with the logo and the title in white."""
    p = Page('landscape', colours, fonts)
    under, over = {'arc': ('M0 0H842V160Q421 232 0 160Z', 'M0 0H842V150Q421 220 0 150Z'),
                   'slant': ('M0 0H842V150L0 214Z', 'M0 0H842V138L0 202Z'),
                   'notch': ('M0 0H842V178H471L421 206L371 178H0Z', 'M0 0H842V170H466L421 196L376 170H0Z')}[shape]
    p.path('Head edge', under, '@2')
    p.path('Head', over, '@1')
    p.pattern(pattern, 0, 0, 842, 126, size, ['@5', '@5'], o=0.07)
    p.logo(p.cx, 34, 196, 'logo-light', 'c')
    p.caps('Title', '{{title}}', 111, 98, 620, 48, 32, '@head', '@5', ls=60, b=1)
    p.text('Given to', given, 171, 226, 500, 18, 13, fill='@4')
    p.name(111, 246, 620, 64, 54 if script else 42, '@script' if script else '@head', '@1', b=None if script else 1)
    p.rule(p.cx - 30, 320, 60, '@2', 2.4)
    p.text('What for', LINES, 131, 334, 580, 72, 14, lh=1.5)
    p.foot(56, 456, 730)
    return p


def hairline(colours, fonts, style, given):
    """Nearly nothing: small letters, thin lines and a lot of paper."""
    p = Page('landscape', colours, fonts)
    if style == 'frame':
        p.frame((30, 0.7, '@1'))
    elif style == 'corners':
        for x, y, fx, fy in ((34, 34, 0, 0), (p.w - 78, 34, 1, 0), (34, p.h - 78, 0, 1), (p.w - 78, p.h - 78, 1, 1)):
            p.shape('Corner', 'bracket-corner', x, y, 44, 44, '@2', fx=fx, fy=fy)
    else:
        p.rect('Head line', 0, 0, p.w, 10, '@1')
        p.rect('Foot line', 0, p.h - 10, p.w, 10, '@1')
    p.logo(p.cx, 62, 178, al='c')
    p.caps('Title', '{{title}}', 121, 140, 600, 20, 13, fill='@4', ls=420)
    p.name(121, 178, 600, 76, 54, '@head', '@1')
    p.text('Given to', given, 171, 258, 500, 18, 12, fill='@4')
    p.rule(p.cx - 16, 292, 32, '@2', 1.6)
    p.text('What for', LINES, 151, 308, 540, 72, 13.5, lh=1.6)
    p.foot(70, 442, 702)
    return p


def editorial(colours, fonts, given):
    """Set like the front page of a good newspaper."""
    p = Page('landscape', colours, fonts)
    p.logo(44, 40, 168)
    p.text('Issued on', '{{issued_on}}', 498, 52, 300, 14, 9.5, fill='@4', al='r')
    p.rule(44, 92, 754, '@3', 3)
    p.rule(44, 97, 754, '@3', 0.6)
    p.text('Title', '{{title}}', 44, 106, 754, 72, 56, '@head', '@1', one=1, b=1)
    p.rule(44, 188, 754, '@3', 0.6)
    p.text('Given to', given, 44, 212, 200, 60, 15, '@head', '@4', 'l', i=1, va='t', lh=1.3)
    p.post(256, 208, 196, '@4', 0.6)
    p.name(276, 206, 522, 68, 46, '@head', '@2', 'l', b=1)
    p.text('What for', WHAT, 276, 284, 500, 84, 16, al='l', va='t', lh=1.5)
    p.text('Certificate of', '{{university}}\n[{{venue}}]', 44, 300, 196, 60, 10, fill='@4', al='l', va='t', lh=1.5)
    p.rule(44, 424, 754, '@3', 0.6)
    p.foot(40, 456, 758)
    return p


def card(colours, fonts, pattern, size, given, tone, accent='top', script=False, who='@1'):
    """A white card lying on patterned paper."""
    p = Page('landscape', colours, fonts, bg=tone)
    p.pattern(pattern, 0, 0, p.w, p.h, size, ['@5', '@5'], o=0.22)
    p.rect('Card shadow', 50, 47, 742, 512, '@3', rad=14, o=0.22)
    p.rect('Card', 46, 40, 750, 515, '@5', rad=14)
    if accent == 'top':
        p.path('Card head', 'M46 54A14 14 0 0 1 60 40H782A14 14 0 0 1 796 54V60H46Z', '@2')
    elif accent == 'side':
        p.path('Card side', 'M60 40H66V555H60A14 14 0 0 1 46 541V54A14 14 0 0 1 60 40Z', '@2')
    else:
        p.rect('Card line', 58, 52, 726, 491, stroke='@2', sw=1, rad=8)
    p.logo(p.cx, 82, 190, al='c')
    p.text('Title', '{{title}}', 121, 146, 600, 46, 34, '@head', '@1', b=1)
    p.text('Given to', given, 171, 200, 500, 18, 13, fill='@4')
    p.name(121, 222, 600, 62, 54 if script else 40, '@script' if script else '@head', who, b=None if script else 1)
    p.text('What for', LINES, 141, 296, 560, 72, 14, lh=1.5)
    p.rule(84, 408, 674, '@6', 1.4)
    p.foot(78, 432, 686)
    return p


TEMPLATES = [
    ready(sidebar(NAVY, ('montserrat', 'noto', 'greatvibes'), 'straight', 'pattern-hexagons', 34,
                  'This certificate is awarded to'),
          'harbour', 'Harbour', 'Modern', 'side panel navy yellow corporate clean hexagon'),
    ready(sidebar(PLUM, ('poppins', 'poppins', 'dancing'), 'wave', 'pattern-circles', 30, 'Proudly presented to'),
          'coral-wave', 'Coral Wave', 'Modern', 'side panel wave plum coral friendly soft'),
    ready(sidebar(SLATE, ('condensed', 'noto', 'greatvibes'), 'slant', 'pattern-chevrons', 26,
                  'This certificate is awarded to', 44),
          'slate-edge', 'Slate Edge', 'Modern', 'side panel slanted grey teal company business'),
    ready(bigtype(BLACK, ('poppins', 'poppins', 'greatvibes'), 'circle', 'awarded to'),
          'red-dot', 'Red Dot', 'Modern', 'swiss big letters red circle poster minimal typography'),
    ready(bigtype(BLUE, ('montserrat', 'montserrat', 'greatvibes'), 'bars', 'awarded to', 46, '@3'),
          'skyline-bars', 'Hanging Bars', 'Bold', 'big letters blue orange bars poster typography'),
    ready(bigtype(TEAL, ('poppins', 'noto', 'greatvibes'), 'tiles', 'This certificate goes to', who='@3'),
          'first-form', 'First Form', 'Modern', 'geometric big letters teal orange shapes circle square'),
    ready(wing(NAVY, ('playfair', 'montserrat', 'greatvibes'), 'bg-arc-side', 'crest', 'This is proudly presented to',
               92,
               script=True),
          'crescent', 'Crescent', 'Elegant', 'arc curve navy gold crest side elegant'),
    ready(wing(FOREST, ('playfair', 'noto', 'dancing'), 'bg-swoosh-side', 'laurel-star', 'With warm appreciation to',
               script=True),
          'green-bay', 'Green Bay', 'Elegant', 'curve green laurel star side'),
    ready(wing(INDIGO, ('montserrat', 'montserrat', 'greatvibes'), 'bg-chevron-side', 'badge-hexagon', 'Awarded to',
               116, '@2', shift=84),
          'forward', 'Forward', 'Bold', 'arrow chevron indigo coral side modern'),
    ready(wing(SLATE, ('poppins', 'poppins', 'greatvibes'), 'bg-facets-side', 'trophy-crystal', 'Awarded to',
               96, '@2'),
          'low-poly', 'Crystal Cliff', 'Modern', 'facets low poly crystal grey teal modern'),
    ready(masthead(TEAL, ('montserrat', 'montserrat', 'greatvibes'), 'arc', 'pattern-waves', 40,
                   'This certificate is presented to', True),
          'lagoon', 'Lagoon', 'Modern', 'header band curve teal orange waves'),
    ready(masthead(INDIGO, ('poppins', 'poppins', 'greatvibes'), 'slant', 'pattern-triangles', 30,
                   'This certificate is presented to'),
          'sunset-slope', 'Sunset Slope', 'Bold', 'header band slanted indigo coral'),
    ready(masthead(NAVY, ('cinzel', 'noto', 'greatvibes'), 'notch', 'pattern-diamonds', 18, 'This is to honour', True),
          'pennant', 'Pennant', 'Classic', 'header band navy gold notch formal'),
    ready(hairline(BLACK, ('playfair', 'montserrat', 'greatvibes'), 'frame', 'receives this certificate'),
          'white-space', 'White Space', 'Modern', 'minimal thin line simple clean quiet'),
    ready(hairline(FOREST, ('tinos', 'noto', 'greatvibes'), 'corners', 'receives this certificate'),
          'quiet-corners', 'Quiet Corners', 'Modern', 'minimal brackets simple clean green'),
    ready(hairline(INDIGO, ('montserrat', 'montserrat', 'greatvibes'), 'bands', 'receives this certificate'),
          'two-lines', 'Two Lines', 'Modern', 'minimal bands simple clean indigo'),
    ready(editorial(BLACK, ('playfair', 'tinos', 'greatvibes'), 'This certificate\nis awarded to'),
          'front-page', 'Front Page', 'Modern', 'newspaper editorial serif journalism media literary'),
    ready(card(TEAL, ('poppins', 'poppins', 'dancing'), 'pattern-plus', 26, 'This certificate is awarded to', '@1'),
          'plus-card', 'Plus Card', 'Modern', 'card pattern teal orange friendly'),
    ready(card(PLUM, ('playfair', 'noto', 'dancing'), 'pattern-leaves', 60, 'With thanks and appreciation to', '@2',
               'line', True, '@2'),
          'leaf-card', 'Leaf Card', 'Elegant', 'card pattern leaves coral plum soft'),
    ready(card(BLUE, ('montserrat', 'montserrat', 'greatvibes'), 'pattern-cubes', 34, 'This certificate is awarded to',
               '@1', 'side'),
          'cube-card', 'Cube Card', 'Modern', 'card pattern cubes blue orange'),
]
