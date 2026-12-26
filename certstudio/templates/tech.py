"""
certstudio/templates/tech.py — hackathons, coding, robotics and engineering: neon on dark paper, an editor's
window, blueprints and big single signs (UPG-802).
"""
from ._page import LINES, WHAT, Page, fade, ready

CODE_FONTS = ('jetbrains', 'noto', 'dancing')


def neon(colours, fonts, drawing, size, given, side='l', up=40):
    """Bright words on dark paper, a drawing glowing behind the empty side, the signatures on a light foot."""
    p = Page('landscape', colours, fonts, bg=fade('@5', '@6', 0 if side == 'l' else 180))
    for n in range(5):                              # a soft light in the empty corner
        r = 330 - 55 * n
        p.shape('Glow', 'ellipse', (p.w if side == 'l' else 0) - r, 90 - r, 2 * r, 2 * r, '@2', o=0.05)
    # larger than the page, so that only its corner on the empty side is seen
    p.art(drawing, -192 if side == 'l' else -60, -up, 1094, ['@1', '@2'], fx=1 if side == 'l' else None, o=0.6)
    al, left, wide = ('l', 56, 640) if side == 'l' else ('r', p.w - 56 - 640, 640)
    p.logo(56 if side == 'l' else p.w - 56, 44, 188, 'logo-light', side)
    p.caps('Title', '{{title}}', left, 122, wide, 46, size, '@head', '@1', al, ls=40, b=1, one=1)
    p.text('Given to', given, left, 180, wide, 20, 13, fill='@4', al=al)
    p.name(left, 204, wide, 76, 52, '@head', '@3', al, b=1)
    p.rect('Glow line', left if side == 'l' else left + wide - 120, 290, 120, 3, fade('@1', '@2', 0), rad=1.5)
    p.text('What for', WHAT, left, 308, wide - 60 if side == 'l' else wide, 72, 15, al=al, va='t', lh=1.5)
    p.plate_foot(56, 474, 730, band=True, paper='#f6f8fc', edge=fade('@1', '@2', 0))
    return p


def window(colours, dark, title_bar, icon, first, given):
    """The words stand in the window of a code editor; the foot of the page is plain paper."""
    p = Page('landscape', colours, CODE_FONTS)
    p.rect('Desk', 0, 0, p.w, 262, '@6')
    ink, soft, bright = ('#e8edf5', '#93a1b8', '@2') if dark else ('@3', '@4', '@1')
    p.rect('Window', 56, 96, 730, 334, '@1', rad=10, stroke='@1', sw=1.2)
    p.path('Window ground', 'M56 126H786V420a10 10 0 0 1 -10 10H66a10 10 0 0 1 -10 -10Z',
           '#151b2b' if dark else '#ffffff')
    for n, c in enumerate(('#ff6b5e', '#ffc247', '#4cc972')):
        p.shape('Button', 'ellipse', 72 + 17 * n, 106, 10, 10, c)
    p.text('File name', title_bar, 171, 101, 500, 20, 10.5, '@head', '#ffffff')
    p.logo(56, 38, 178)
    p.text('Issued on', '[Issued on {{issued_on}}]', 486, 50, 300, 20, 10.5, '@head', '@4', 'r')
    for n in range(1, 11):
        p.text('Line number', str(n), 66, 116 + 29 * n - 8, 26, 16, 9, '@head', soft, 'r', o=0.75)
    p.text('First line', first, 112, 137, 640, 18, 12, '@head', soft, 'l')
    p.text('Title', '{{title}}', 112, 162, 650, 42, 29, '@head', bright, 'l', b=1, one=1)
    p.text('Given to', given, 112, 214, 640, 18, 12, '@head', soft, 'l')
    p.name(112, 236, 650, 74, 42, '@head', ink, 'l', b=1)
    p.text('What for', LINES, 112, 322, 540, 78, 14, fill=ink, al='l', va='t', lh=1.55)
    p.rect('Cursor', 112, 404, 9, 15, bright)
    p.art(icon, 680, 326, 78, [soft, bright], nm='Drawing')
    p.foot(56, 460, 730)
    return p


def blueprint(colours, fonts, paper, lines, sign, given):
    """A drawing sheet: fine grid, a double border with marks, and a title block for code and signatures."""
    p = Page('landscape', colours, fonts, bg=paper)
    dark = paper == '@1'
    ink, soft = ('#ffffff', '#cfe0f5') if dark else ('@3', '@4')
    p.pattern('pattern-graph', 0, 0, p.w, p.h, 60, [lines, lines], o=0.35)
    p.frame((22, 1.6, ink), (30, 0.6, ink))
    for x in range(1, 6):                          # the marks along the border of a drawing sheet
        for y in (22, p.h - 30):
            p.post(x * p.w / 6, y, 8, ink, 0.6, 'Sheet mark')
    p.logo(56, 54, 186, 'logo-light' if dark else 'logo')
    p.art(sign, p.w - 56 - 118, 54, 118, [ink, '@2'], nm='Drawing')
    p.caps('Title', '{{title}}', 56, 128, 590, 42, 29, '@head', ink, 'l', ls=60, one=1, b=1)
    p.rule(56, 180, 590, ink, 0.8)
    p.text('Given to', given, 56, 192, 590, 18, 12.5, fill=soft, al='l')
    p.name(56, 214, 720, 74, 48, '@head', '@2' if dark else '@1', 'l')
    p.text('What for', WHAT, 56, 304, 610, 70, 15, fill=ink, al='l', va='t', lh=1.5)
    p.rect('Title block', 30, 424, p.w - 60, p.h - 454, '#ffffff', stroke=ink, sw=1.2)
    p.post(150, 424, p.h - 454, '#1d3f72' if dark else '@3', 0.8, 'Block line')
    p.foot(45, 446, 740, code={'fg': '#1d2f57' if dark else '@1', 'bg': '#ffffff', 'c': '#4d5b78'}, c='#1b2440',
           c2='#4d5b78', line='#4d5b78', gap=30)
    return p


def emblem(colours, fonts, sign, plate, given):
    """One big sign on a coloured plate, with traces running from it to the words."""
    p = Page('landscape', colours, fonts)
    p.rect('Side', 0, 0, 236, p.h, fade('@1', '@2', 70))
    p.pattern('pattern-circuit', 0, 0, 236, p.h, 64, ['#ffffff', '#ffffff'], o=0.16)
    p.shape('Plate', plate, 138, 98, 196, 196, '@5', stroke='@2', sw=3)
    p.art(sign, 183, 143, 106, ['@1', '@2'], nm='Sign')
    left, wide = 366, 428
    p.logo(left, 46, 182)
    p.text('Title', '{{title}}', left, 116, wide, 44, 30, '@head', '@1', 'l', b=1, one=1)
    p.text('Given to', given, left, 170, wide, 18, 13, fill='@4', al='l')
    p.name(left, 194, wide, 78, 44, '@head', '@3', 'l', b=1)
    p.rule(left, 282, wide, '@6', 2)
    p.text('What for', WHAT, left, 296, wide, 92, 14.5, al='l', va='t', lh=1.5)
    p.plate_foot(48, 460, 746, paper='#ffffff', edge='@6', rad=10)
    return p


TEMPLATES = [
    ready(neon('#22d3ee #a78bfa #f3f7ff #a9b6d3 #0a1024 #1a1f4d', ('montserrat', 'noto', 'dancing'), 'bg-circuit', 30,
               'This certificate is presented to'),
          'neon-circuit', 'Neon Circuit', 'Tech', 'hackathon circuit dark neon cyan violet electronics coding'),
    ready(neon('#4ade80 #22d3ee #f2fff7 #a3c4b4 #07140f #0f2f2a', CODE_FONTS, 'bg-network', 27, 'awarded to', 'r', 96),
          'green-network', 'Green Network', 'Tech', 'network cyber security dark green nodes data cloud'),
    ready(neon('#ff7ac6 #ffb454 #fff5fb #cbb1cf #190a24 #3d1247', ('poppins', 'noto', 'dancing'), 'bg-hexagons', 30,
               'Proudly presented to'),
          'hive-night', 'Hive Night', 'Tech', 'hexagon dark pink orange gaming app design hackathon'),
    ready(neon('#ffd23f #ff6b35 #fffdf2 #c9c1a8 #14130d #33290f', ('condensed', 'noto', 'dancing'), 'bg-halftone', 36,
               'Proudly presented to', 'r'),
          'power-up', 'Power Up', 'Tech', 'gaming esports dark yellow orange robotics halftone'),
    ready(window('#1f3a8a #5eead4 #18213a #5d6a85 #f6f8fd #d5ddec', True, 'certificate.txt', 'icon-terminal',
                 '# issued by the university', '# presented to'),
          'code-window', 'Code Window', 'Tech', 'code terminal programming dark window coding contest hackathon'),
    ready(window('#7c2d8f #7c2d8f #2a1a35 #6d5e78 #fbf7fd #e6d8ee', False, 'certificate.md', 'icon-code',
                 '// issued by the university', '// presented to'),
          'light-editor', 'Light Editor', 'Tech', 'code editor programming light purple window web development'),
    ready(blueprint('#1b4a8f #ffd166 #15233f #5b6b88 #ffffff #dfe8f5', ('condensed', 'noto', 'dancing'), '@1',
                    '#ffffff',
                    'icon-gears', 'This certificate is presented to'),
          'blueprint', 'Blueprint', 'Tech', 'engineering drawing civil mechanical architecture blue grid'),
    ready(blueprint('#0f766e #e76f51 #17302d #58706c #fdfdf9 #dbe9e5', ('jetbrains', 'noto', 'dancing'), '@5', '@6',
                    'icon-crane', 'This certificate is presented to'),
          'site-plan', 'Site Plan', 'Tech', 'engineering drawing civil construction architecture graph paper teal'),
    ready(emblem('#1d4ed8 #06b6d4 #14213d #5c6a86 #ffffff #dbe7fb', ('montserrat', 'noto', 'dancing'), 'icon-robot',
                 'hexagon-soft', 'This certificate is presented to'),
          'robot-lab', 'Robot Lab', 'Tech', 'robot robotics automation blue artificial intelligence'),
    ready(emblem('#c2410c #f59e0b #331d10 #7a6455 #ffffff #fbe5d0', ('poppins', 'noto', 'dancing'), 'icon-rocket',
                 'ellipse', 'This certificate is presented to'),
          'lift-off', 'Lift Off', 'Tech', 'rocket startup space launch orange innovation idea pitch'),
    ready(emblem('#5b21b6 #db2777 #251641 #6d6084 #ffffff #eadffb', ('montserrat', 'noto', 'dancing'), 'icon-chip',
                 'squircle', 'This certificate is presented to'),
          'silicon', 'Silicon', 'Tech', 'chip vlsi electronics embedded purple pink semiconductor'),
    ready(emblem('#0f766e #0ea5e9 #12302f #56706f #ffffff #d5eeee', ('poppins', 'noto', 'dancing'), 'icon-cloud',
                 'octagon', 'This certificate is presented to'),
          'cloud-nine', 'Cloud Nine', 'Tech', 'cloud data computing teal blue internet course'),
]
