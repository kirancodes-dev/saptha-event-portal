"""
certstudio/templates/screens.py — displays, arcade machines, race numbers and plain grids for technical events
(UPG-819).
"""
from ._page import LINES, PLACES, WHAT, WINNERS, Page, fade, ready
from .poster import cut


def display(colours, fonts, given, name, sign, ground):
    """The display of a machine: cut frames, measuring marks, a target round the sign."""
    p = Page('landscape', colours, fonts, bg=fade('@5', '@6', 60))
    p.pattern(ground, 0, 0, p.w, p.h, 30, ['@2'], o=0.1)
    p.path('Frame', cut(34, 30, p.w - 68, 396, 26), None, stroke='@1', sw=1.6)
    p.path('Bright corners', 'M34 96V56L60 30H150M808 96V56L782 30H692M34 360V400L60 426H150M808 360V400L782 426H692',
           None, stroke='@2', sw=5)
    p.path('Marks', ''.join(f'M{34 if n % 2 else 42} {120 + 11 * n}H50' for n in range(21)), None, stroke='@2', sw=1.2,
           o=0.8)
    for r, sw, o in ((78, 1.2, 0.9), (66, 6, 0.28), (54, 1, 0.7)):
        p.shape('Target', 'ellipse', 706 - r, 142 - r, 2 * r, 2 * r, None, stroke='@1', sw=sw, o=o)
    p.art(sign, 672, 108, 68, ['@2', '@1'], nm='Sign')
    p.logo(76, 52, 176, 'logo-light')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 76, 112, 530, 92, 36, '@head', '@1', 'l', va='t', lh=1.2,
           case='upper')
    p.text('Given to', given, 76, 216, 520, 18, 13, fill='@4', al='l')
    p.name(76, 236, 690, 70, name, '@script', '@3', 'l')
    p.rect('Bar', 76, 312, 220, 4, fade('@2', '@1', 0))
    p.text('What for', WHAT, 76, 328, 690, 72, 15, al='l', va='t', lh=1.5)
    p.plate_foot(56, 464, 730, band=True, paper='#f6f9fc', edge='@2')
    return p


def pixels(rows, x, y, size):
    """A little picture of square dots from lines of text: # is a dot."""
    return ''.join(f'M{x + c * size} {y + r * size}h{size}v{size}h-{size}Z'
                   for r, row in enumerate(rows) for c, dot in enumerate(row) if dot == '#')


CUP = ('.##########.', '############', '#.########.#', '#.########.#', '##.######.##', '...######...', '....####....',
       '.....##.....', '.....##.....', '...######...', '..########..')
HEART = ('.##.##.', '#######', '#######', '.#####.', '..###..', '...#...')
SHIP = ('...##...', '..####..', '.######.', '##.##.##', '########', '..#..#..', '.#.##.#.', '#.#..#.#')
BLOCKS = ('#######', '##.#.##', '#######', '.#####.')


def arcade(colours, fonts, given, name, player, score):
    """An arcade machine's screen, everything of square dots."""
    p = Page('landscape', colours, fonts, bg='@5')
    p.pattern('pattern-dots', 0, 0, p.w, p.h, 16, ['@1'], o=0.12)
    step = 12
    p.path('Screen edge', f'M36 {24 + step}h{step}v-{step}H{806 - step}v{step}h{step}V{418 - step}h-{step}v{step}H{36 + step}'
           f'v-{step}h-{step}Z', None, stroke='@1', sw=6)
    p.path('Lives', ''.join(pixels(HEART, 68 + 26 * n, 52, 3) for n in range(3)), '@2')
    p.text('Score', score, 520, 50, 254, 20, 10, '@head', '@2', 'r')
    p.logo(p.cx, 46, 170, 'logo-light', 'c')
    for x, turn in ((72, 1), (p.w - 72 - 96, 1)):
        p.path('Player', pixels(player, x, 122, 96 / len(player[0]) * turn), '@1' if x < 400 else '@2')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 176, 118, 490, 84, 23, '@head', '@1', lh=1.65, case='upper')
    p.text('Given to', given, 176, 214, 490, 22, 17, fill='@4')
    p.name(66, 240, 710, 64, name, '@head', '@3', case='upper')
    p.text('What for', LINES, 121, 316, 600, 84, 19, lh=1.2)
    p.plate_foot(56, 464, 730, band=True, paper='#fdfdf7', edge='@2')
    return p


def race(colours, fonts, given, name, sign, mark):
    """A race number: slanted colour at the right, a checkered line, a very large number of the place."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h
    p.path('Slant, shade', f'M560 0H{w}V424H434Z', '@6')
    p.path('Slant', f'M604 0H{w}V424H478Z', fade('@1', '@3', 60))
    p.path('Slant, line', 'M590 0H598L472 424H464Z', '@2')
    p.pattern('pattern-stripes', 640, 0, 202, 424, 18, ['#ffffff'], o=0.07)
    p.art(sign, 632, 116, 168, ['@2', '#ffffff'], nm='Sign')
    p.caps('Mark', mark, 600, 50, 196, 30, 19, '@head', '#ffffff', 'r', ls=140, one=1)
    p.logo(56, 42, 178)
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 56, 96, 420, 108, 58, '@head', '@1', 'l', va='t', lh=0.94,
           case='upper', b=1)
    p.text('Given to', given, 56, 214, 400, 20, 15, fill='@4', al='l')
    p.name(56, 236, 436, 78, name, '@script', '@3', 'l', case='upper')
    p.text('What for', WHAT, 56, 326, 400, 88, 16.5, al='l', va='t', lh=1.35)
    p.strip('edge-squares', 0, 424, w, 14, ['@3'])
    p.foot(56, 462, 730)
    return p


def modular(colours, fonts, given, name, sign):
    """Upright: a strict grid of fine lines, small type in its fields, one large coloured field."""
    p = Page('portrait', colours, fonts)
    w = p.w
    p.rect('Field', 40, 40, 340, 232, '@1')
    p.rect('Small field', 388, 40, w - 428, 112, '@2')
    p.rect('Small field 2', 388, 160, w - 428, 112, '@6')
    p.art(sign, 432, 58, 76, ['@1', '#ffffff'], nm='Sign')
    p.text('Date', '[{{date}}]', 400, 172, w - 452, 88, 13, fill='@3', al='l', va='b', lh=1.3)
    p.logo(62, 62, 176, 'logo-light')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 62, 150, 300, 104, 40, '@head', '#ffffff', 'l', va='b', lh=1.1,
           b=1)
    p.rule(40, 296, w - 80, '@3', 1)
    p.text('Given to', given, 40, 308, 200, 20, 11.5, fill='@4', al='l')
    p.name(40, 340, w - 80, 112, name, '@head', '@3', 'l', b=1)
    p.rule(40, 470, w - 80, '@3', 1)
    p.text('Field name', 'Reason', 40, 482, 120, 20, 11.5, fill='@4', al='l')
    p.text('What for', '{{phrase}} **{{event}}**[, organised by the {{department}}].', 172, 480, w - 212, 108, 14.5,
           al='l', va='t', lh=1.55)
    p.rule(40, 612, w - 80, '@3', 1)
    p.text('Field name 2', 'Signed', 40, 624, 120, 20, 11.5, fill='@4', al='l')
    p.foot(40, 676, w - 80)
    return p


TEMPLATES = [
    ready(display('#38e1ff #ff8a1f #f2fbff #9fb6c9 #07131f #10314a', ('orbitron', 'exo2', 'oxanium'),
                  'Mission completed by', 48, 'badge-hexagon', 'pattern-grid'),
          'mission-control', 'Mission Control', 'Tech', 'hud display space robot futuristic dark cyan orange drone'),
    ready(display('#8dff5a #20c7a4 #f3fff0 #a5c0ad #07170f #0e3525', ('audiowide', 'chakra', 'audiowide'),
                  'Access granted to', 40, 'shield-check', 'pattern-circuit'),
          'access-granted', 'Access Granted', 'Tech', 'hud display cyber security hacker dark green ctf'),
    ready(arcade('#58e06f #ffd23f #ffffff #b9c0e8 #15123a #2b2670', ('pressstart', 'vt323', 'pressstart'),
                 'GAME OVER? NOT FOR', 22, SHIP, 'HI-SCORE 99999'),
          'arcade-hall', 'Arcade Hall', 'Tech', 'pixel retro arcade game 8 bit gaming esports dark space'),
    ready(arcade('#ff6b8b #7be0ff #ffffff #c5bfe6 #221238 #45256e', ('pressstart', 'vt323', 'pressstart'),
                 'INSERT COIN FOR', 22, CUP, 'STAGE CLEAR!'),
          'stage-clear', 'Stage Clear', 'Tech', 'pixel retro arcade game 8 bit gaming esports pink trophy', WINNERS),
    ready(race('#c81d25 #ffc21a #1c1f26 #5c626d #ffffff #f7dcdc', ('teko', 'rajdhani', 'teko'),
               'First across the line:', 62, 'trophy-cup', 'Race day'),
          'race-day', 'Race Day', 'Sports', 'race speed cycling athletics motor red yellow checkered', PLACES),
    ready(race('#0b57d0 #29d3a5 #11203a #55617a #ffffff #dbe7fb', ('exo2', 'barlow', 'russo'),
               'In the lead:', 40, 'badge-wings', 'Fast lane'),
          'fast-lane', 'Fast Lane', 'Sports', 'race speed running marathon swimming blue green checkered'),
    ready(modular('#2440ff #ffcf33 #111318 #5b6170 #ffffff #e9ecf5', ('spacegrotesk', 'spacemono', 'spacegrotesk'),
                  'Awarded to', 46, 'badge-burst'),
          'grid-system', 'Grid System', 'Modern', 'grid swiss blue yellow design upright minimal hackathon'),
    ready(modular('#0f6b5c #ff9e80 #14201d #586661 #fbfaf6 #e5eee9', ('chakra', 'worksans', 'chakra'),
                  'Awarded to', 44, 'badge-gear'),
          'spec-sheet', 'Spec Sheet', 'Tech', 'grid swiss green coral engineering upright minimal data'),
]
