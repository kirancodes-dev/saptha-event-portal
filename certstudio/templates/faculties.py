"""
certstudio/templates/faculties.py — medicine, science, law, business, courses and school visits (UPG-802).
"""
import math

from ._page import LINES, WHAT, Page, fade, ready


def pulse(colours, fonts, sign, given):
    """One heartbeat runs across the page and through the sign in its middle."""
    p = Page('landscape', colours, fonts)
    p.rect('Head', 0, 0, p.w, 14, '@1')
    beat = ('L{0} 118L{1} 104L{2} 118L{3} 118L{4} 78L{5} 152L{6} 110L{7} 118')
    for nm, start, end, at in (('Heartbeat, left', 0, 366, (96, 106, 118, 146, 160, 176, 188, 200)),
                               ('Heartbeat, right', 476, 842, (572, 582, 594, 622, 636, 652, 664, 676))):
        p.path(nm, f'M{start} 118' + beat.format(*at) + f'H{end}', None, stroke='@2', sw=2.4)
    p.shape('Ring', 'ellipse', p.cx - 48, 70, 96, 96, '@6', stroke='@2', sw=2)
    p.art(sign, p.cx - 29, 89, 58, ['@1', '@2'], nm='Sign')
    p.logo(p.cx, 26, 150, al='c')
    p.text('Title', '{{title}}', 121, 178, 600, 46, 34, '@head', '@1', b=1, one=1)
    p.text('Given to', given, 171, 228, 500, 18, 13, fill='@4')
    p.name(131, 250, 580, 66, 48, '@head', '@3')
    p.text('What for', LINES, 151, 326, 540, 70, 14, lh=1.5)
    p.rule(64, 426, 714, '@6', 1.5)
    p.foot(64, 456, 714)
    return p


def orbits(colours, fonts, sign, given, dark=False):
    """A sign in the middle of its orbits, half off the right edge."""
    p = Page('landscape', colours, fonts)
    x, y = 742, 214
    p.shape('Sky', 'ellipse', x - 250, y - 250, 500, 500, '@6')
    for n, (r, at) in enumerate(((112, 212), (166, 150), (220, 196))):
        p.shape(f'Orbit {n + 1}', 'ellipse', x - r, y - r, 2 * r, 2 * r, None, stroke='@2', sw=1.3)
        a, s = math.radians(at), 9 + 3 * n
        p.shape(f'Body {n + 1}', 'ellipse', x + r * math.cos(a) - s, y + r * math.sin(a) - s, 2 * s, 2 * s,
                ('@2', '@1', '@2')[n])
    p.shape('Core', 'ellipse', x - 62, y - 62, 124, 124, '@1')
    p.art(sign, x - 40, y - 40, 80, ['#ffffff' if not dark else '@5', '@6' if not dark else '@2'], nm='Sign')
    p.logo(56, 48, 184, 'logo-light' if dark else 'logo')
    p.text('Title', '{{title}}', 56, 124, 430, 88, 36, '@head', '@1', 'l', b=1, lh=1.08)
    p.text('Given to', given, 56, 224, 420, 18, 13, fill='@4', al='l')
    p.name(56, 246, 424, 66, 46, '@head', '@3', 'l')
    p.text('What for', LINES, 56, 326, 460, 74, 14, al='l', va='t', lh=1.5)
    if dark:
        p.plate_foot(56, 474, 730, band=True, edge='@2')
    else:
        p.foot(56, 472, 730)
    return p


def court(colours, fonts, sign, given):
    """The front of a court house: two fluted columns under a low gable."""
    p = Page('landscape', colours, fonts)
    p.path('Gable', 'M421 26L800 92H42Z', '@1')
    p.path('Gable, inside', 'M421 42L716 86H126Z', '@6')
    p.art(sign, p.cx - 17, 48, 34, ['@1', '@2'], nm='Sign')
    p.rect('Beam', 42, 96, 758, 12, '@1')
    p.rect('Beam line', 42, 111, 758, 2, '@2')
    for nm, x in (('Left column', 58), ('Right column', 718)):
        p.path(f'{nm}, head', f'M{x} 118H{x + 66}V126C{x + 66} 134 {x + 58} 136 {x + 54} 140H{x + 12}'
                              f'C{x + 8} 136 {x} 134 {x} 126Z', '@2')
        p.rect(nm, x + 12, 140, 42, 268, '@6')
        for n in range(4):
            p.rect(f'{nm}, flute {n + 1}', x + 16.5 + 9.2 * n, 148, 4.4, 252, '@2', rad=2.2, o=0.55)
        p.path(f'{nm}, foot', f'M{x + 8} 408H{x + 58}V414H{x + 66}V424H{x}V414H{x + 8}Z', '@2')
    p.rect('Step', 42, 426, 758, 5, '@1')
    p.logo(p.cx, 130, 176, al='c')
    p.text('Title', '{{title}}', 151, 184, 540, 48, 35, '@head', '@1', one=1)
    p.text('Given to', given, 171, 234, 500, 18, 13, fill='@4', i=1)
    p.name(146, 256, 550, 64, 44, '@script', '@3')
    p.text('What for', LINES, 151, 332, 540, 72, 14, lh=1.5)
    p.foot(56, 456, 730)
    return p


def growth(colours, fonts, given, line):
    """Bars that rise to the right, standing on the line above the signatures."""
    p = Page('landscape', colours, fonts)
    highs = (54, 92, 78, 132, 168, 214, 286)
    for n, high in enumerate(highs):
        p.rect(f'Bar {n + 1}', 556 + 34 * n, 424 - high, 26, high, fade('@1', '@6') if n % 2 else fade('@2', '@6'))
    if line:
        d = 'L'.join(f'{569 + 34 * n} {424 - high - 24}' for n, high in enumerate(highs))
        p.path('Trend', 'M' + d, None, stroke='@1', sw=2.5)
        for n, high in enumerate(highs):
            p.shape(f'Point {n + 1}', 'ellipse', 569 + 34 * n - 4.5, 424 - high - 28.5, 9, 9, '@5', stroke='@1', sw=2.2)
    p.rule(56, 424, 730, '@1', 2)
    p.logo(56, 46, 184)
    p.text('Title', '{{title}}', 56, 118, 480, 92, 40, '@head', '@1', 'l', b=1, lh=1.06)
    p.text('Given to', given, 56, 220, 420, 18, 13, fill='@4', al='l')
    p.name(56, 242, 470, 66, 44, '@head', '@3', 'l')
    p.text('What for', LINES, 56, 322, 470, 74, 14, al='l', va='t', lh=1.5)
    p.foot(56, 456, 730)
    return p


def record(colours, fonts, sign, sub, given, rows):
    """A course record: what was done stands at the right as a short list."""
    p = Page('landscape', colours, fonts)
    p.rect('Details paper', 566, 0, 276, 424, '@6')
    p.rect('Details edge', 566, 0, 4, 424, '@2')
    p.shape('Sign plate', 'squircle', 598, 46, 62, 62, '@1')
    p.art(sign, 611, 59, 36, ['#ffffff', '@2'], nm='Sign')
    p.caps('Details heading', 'Record', 674, 64, 130, 26, 13, '@head', '@1', 'l', b=1)
    p.text('Details', '\n'.join(rows), 598, 130, 216, 270, 12.5, fill='@3', al='l', va='t', lh=2)
    p.logo(56, 48, 184)
    p.text('Title', '{{title}}', 56, 122, 480, 44, 32, '@head', '@1', 'l', b=1, one=1)
    p.text('Under the title', sub, 56, 166, 480, 22, 14, fill='@4', al='l')
    p.rect('Dash', 56, 200, 60, 4, '@2')
    p.text('Given to', given, 56, 220, 480, 18, 13, fill='@4', al='l')
    p.name(56, 242, 480, 66, 42, '@head', '@3', 'l')
    p.text('What for', WHAT, 56, 322, 480, 74, 14, al='l', va='t', lh=1.55)
    p.rule(0, 424, p.w, '@2', 1)
    p.foot(56, 456, 730)
    return p


ROWS = ('[Course  **{{course}}**]', '[Topic  **{{topic}}**]', '[Dates  **{{date}}**]', '[Venue  **{{venue}}**]',
        '[Hours  **{{hours}}**]', '[Grade  **{{grade}}**]', '[Issued  **{{issued_on}}**]')


def board(colours, given):
    """A school board in its wooden frame, written on with chalk."""
    p = Page('landscape', colours, ('playfair', 'noto', 'homemade'), bg='@6')
    p.rect('Wood', 32, 30, 778, 402, fade('#8a5a33', '#b07c4a', 90), rad=8)
    p.rect('Board', 46, 44, 750, 374, fade('@5', '@1', 35), rad=3)
    p.rect('Ledge', 120, 428, 602, 10, '#7a4e2b', rad=3)
    for x, w, c in ((160, 46, '#ffffff'), (216, 30, '@2'), (620, 62, '#40454f')):
        p.rect('Chalk', x, 421, w, 8, c, rad=3)
    p.logo(p.cx, 62, 176, 'logo-light', 'c')
    for key, x, y in (('icon-atom', 76, 74), ('icon-ruler', 690, 72), ('icon-bulb', 78, 312), ('icon-books', 692, 314)):
        p.art(key, x, y, 72, ['#ffffff', '@2'], o=0.5)
    p.text('Title', '{{title}}', 151, 120, 540, 50, 36, '@head', '#ffffff', one=1)
    p.path('Chalk line', 'M306 176C360 170 430 182 536 174', None, stroke='@2', sw=2.4)
    p.text('Given to', given, 171, 186, 500, 20, 13, fill='#e4eae4')
    p.name(171, 210, 500, 76, 36, '@script', '@2')
    p.text('What for', LINES, 171, 300, 500, 72, 14, fill='#ffffff', lh=1.5)
    p.foot(56, 462, 730, code={'fg': '#1f2a26', 'bg': '@6', 'c': '#4d5a55'}, c='#1f2a26', c2='#4d5a55', line='#4d5a55')
    return p


def notebook(colours, given):
    """A page torn from a squared exercise book, written by hand."""
    p = Page('landscape', colours, ('poppins', 'noto', 'homemade'), bg='@1')
    p.rect('Shadow', 54, 38, 746, 534, '#000000', o=0.18, rad=4)
    p.rect('Sheet', 46, 30, 750, 535, '@5', rad=4)
    p.pattern('pattern-grid', 46, 30, 750, 396, 16, ['@6'], rad=4)
    for n in range(15):
        p.shape('Hole', 'ellipse', 58, 48 + 25 * n, 11, 11, '@1')
    p.post(98, 30, 396, '@2', 1.4, 'Margin')
    p.logo(118, 52, 176)
    p.art('icon-pencil', 706, 52, 60, ['@1', '@2'])
    p.text('Title', '{{title}}', 118, 116, 620, 46, 34, '@head', '@1', 'l', b=1, one=1)
    p.shape('Underline', 'brush-line', 118, 164, 330, 9, '@2')
    p.text('Given to', given, 118, 186, 500, 18, 13, fill='@4', al='l')
    p.name(118, 214, 580, 80, 34, '@script', '@1', 'l')
    p.text('What for', WHAT, 118, 306, 580, 72, 14.5, al='l', va='t', lh=1.6)
    p.rule(46, 426, 750, '@6', 1.2)
    p.foot(74, 452, 702)
    return p


TEMPLATES = [
    ready(pulse('#0b5c6b #e0475b #17323a #59717a #ffffff #e4f3f5', ('montserrat', 'noto', 'dancing'),
                'icon-stethoscope', 'This certificate is presented to'),
          'steady-pulse', 'Steady Pulse', 'Science', 'medical health hospital nursing doctor heartbeat teal clinic'),
    ready(pulse('#a01c2c #d9384a #33161b #7a5f64 #fffdfd #fbe6e8', ('poppins', 'noto', 'dancing'), 'icon-heart-hand',
                'With gratitude to'),
          'kind-heart', 'Kind Heart', 'Service', 'health camp heart care red first aid medical volunteer check up'),
    ready(orbits('#1f3b8c #f08a24 #1a2440 #5c6784 #ffffff #e6ecfb', ('poppins', 'noto', 'dancing'), 'icon-atom',
                 'Presented to'),
          'first-orbit', 'First Orbit', 'Science', 'physics science atom orbit blue exhibition fair'),
    ready(orbits('#8ab4ff #ffc857 #f3f6ff #aab6d6 #0d1430 #1a2550', ('montserrat', 'noto', 'dancing'), 'icon-planet',
                 'Presented to', dark=True),
          'far-planet', 'Far Planet', 'Science', 'space astronomy planet night dark blue star telescope'),
    ready(orbits('#0f6b4f #8bc34a #14322a #567169 #fdfffc #e4f4e8', ('playfair', 'noto', 'dancing'), 'icon-dna',
                 'Presented to'),
          'living-cell', 'Living Cell', 'Science', 'biology dna biotechnology life science green research'),
    ready(court('#3b2417 #a8783a #2a1c14 #6f5f54 #fffdf8 #f3e9d8', ('playfair', 'tinos', 'greatvibes'), 'icon-scales',
                'This certificate is awarded to'),
          'high-court', 'High Court', 'Academic', 'law legal moot court justice advocate column brown'),
    ready(court('#1c3557 #b08d3c #1b2636 #5d6878 #ffffff #e8edf4', ('cinzel', 'tinos', 'dancing'), 'icon-gavel',
                'Conferred with honour on'),
          'assembly', 'Assembly', 'Academic', 'debate parliament mun law assembly public speaking column blue'),
    ready(growth('#123c69 #18a999 #14263b #586a7d #ffffff #e6f4f3', ('montserrat', 'noto', 'dancing'), 'Awarded to',
                 False),
          'rising-bars', 'Rising Bars', 'Modern', 'business finance commerce economics chart management growth'),
    ready(growth('#5b2a86 #f2994a #2a1a3b #6c6080 #fffefd #f3eafa', ('poppins', 'noto', 'dancing'), 'Awarded to', True),
          'big-pitch', 'Big Pitch', 'Modern', 'startup business plan pitch marketing entrepreneur chart purple'),
    ready(record('#17415f #e58f2e #1a2b38 #5b6c79 #ffffff #edf3f7', ('montserrat', 'noto', 'dancing'), 'icon-clipboard',
                 'Workshop and hands-on training', 'This certificate is awarded to', ROWS),
          'course-record', 'Course Record', 'Academic',
          'workshop training course hours grade record completion details',
          'completion participation'),
    ready(record('#7b2d26 #c9a227 #2e1c1a #6f5d5a #fffefb #f8f0e4', ('playfair', 'noto', 'dancing'), 'icon-book',
                 'Faculty Development Programme', 'This certificate is awarded to', ROWS),
          'faculty-programme', 'Faculty Programme', 'Academic', 'fdp faculty development teachers course record maroon',
          'completion participation'),
    ready(record('#0d5c4a #ef6f4d #15302a #58706a #fdfffe #e9f5f1', ('poppins', 'noto', 'dancing'), 'icon-briefcase',
                 'Internship and industry training', 'This certificate is awarded to', ROWS),
          'internship-days', 'Internship Days', 'Academic', 'internship industry company training project work green',
          'completion participation'),
    ready(board('#1f4a3d #ffd166 #1f2a26 #4d5a55 #2c6151 #f7f4ea', 'Well done'),
          'school-board', 'School Board', 'Academic', 'school outreach chalkboard teacher class green board quiz'),
    ready(notebook('#2454a4 #e4572e #1d2a44 #5f6b85 #fffffe #dbe7f8', 'Full marks to'),
          'exercise-book', 'Exercise Book', 'Academic', 'school notebook essay writing handwriting squared pencil'),
]
