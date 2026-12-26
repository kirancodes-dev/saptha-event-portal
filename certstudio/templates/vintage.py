"""
certstudio/templates/vintage.py — diplomas in the letters of old books, and what was printed around 1900
(UPG-819).
"""
from ._page import CERTIFY, LINES, WHAT, WINNERS, Page, metal, ready
from .waves import gold

PLAIN = 'tinos'                                 # for the number under the code
INK = '#2a2118 #8c6a2f #2f261d #6f6250 #fbf5e6 #efe3c8'
OXBLOOD = '#6e1a1c #a27a36 #33201c #75604f #fcf6e9 #f1e1cc'
MOSS = '#2c4a2e #9a7a34 #26301f #667055 #fbf8ea #e6ead2'
MIDNIGHT = '#1d2b4f #a5823c #232a3d #636a80 #fbf8ee #e4e5ea'


def diploma(colours, fonts, given, name, corner, seal, ground=None):
    """A diploma in old letters: ornament in the corners, the seal between the two lowest lines."""
    p = Page('landscape', colours, fonts, bg={'g': 'radial', 's': [[0, '#fffdf6'], [1, '@5']]})
    if ground:
        p.art(ground, p.cx - 190, 90, 380, ['@6', '@6'], h=380, nm='Fine lines')
    p.frame((18, 3, '@1'), (25, 0.8, '@2'), (32, 0.8, '@2', 'scoop', 24))
    for x, fx in ((40, 0), (p.w - 146, 1)):
        p.art(corner, x, 40, 106, ['@2', '@1'], fx=fx, nm='Corner')
    p.logo(p.cx, 50, 176, al='c')
    p.text('Title', '{{title}}', 131, 104, 580, 62, 46, '@head', '@1', one=1)
    p.text('Given to', given, 171, 178, 500, 20, 14.5, fill='@4', i=1)
    p.name(141, 200, 560, 72, name, '@script', '@1')
    p.art('divider-star', p.cx - 120, 282, 240, ['@2', '@2'])
    p.text('What for', LINES, 141, 302, 560, 82, 16, lh=1.45)
    wax = seal == 'seal-wax'
    p.art(seal, p.cx - 36, 390, 72, ['#9c2a22', '#f0c7b4'] if wax else ['@2', '@1', '@6'], nm='Seal')
    p.foot(70, 456, 702, code={'font': PLAIN})
    return p


def charter(colours, fonts, given, name, edge):
    """A page from an old book: a great first letter beside the words, a woven border down the left side."""
    p = Page('landscape', colours, fonts)
    p.rect('Binding', 0, 0, 58, p.h, '@1')
    p.strip(edge, 30.5 - p.h / 2, p.cy - 14, p.h, 28, ['@2', '@6'], r=90)
    p.rect('Binding, gold', 58, 0, 3, p.h, gold(90))
    p.rect('Great letter, ground', 104, 58, 128, 128, '@1')
    p.rect('Great letter, line', 109, 63, 118, 118, None, stroke='@2', sw=1.4)
    p.text('Great letter', 'C', 104, 62, 128, 122, 104, '@head', '#fbf5e6', lh=1)
    p.logo(p.w - 56, 58, 178, al='r')
    p.text('Title', '{{title}}', 254, 118, 532, 66, 40, '@head', '@1', 'l', va='b', one=1)
    p.rule(104, 204, 682, '@2', 1.2)
    p.text('Given to', given, 104, 220, 500, 22, 15.5, fill='@4', al='l')
    p.name(104, 246, 682, 74, name, '@script', '@1', 'l')
    p.text('What for', CERTIFY + WHAT, 104, 330, 650, 84, 16.5, al='l', va='t', lh=1.5)
    p.rule(104, 424, 682, '@2', 1.2)
    p.foot(96, 448, 690, code={'font': PLAIN})
    return p


def bill(colours, fonts, given, name, shout='BY ORDER OF THE JURY', corner='notch',
         lines=('divider-star', 'divider-double')):
    """A printed bill of about 1900: many letters, each line as wide as the sheet."""
    p = Page('portrait', colours, fonts)
    p.frame((20, 4, '@1', corner, 16), (28, 1, '@2', corner, 14))
    p.logo(p.cx, 58, 190, al='c')
    p.caps('First line', shout, 60, 126, 475, 24, 15, '@body', '@2', ls=200)
    p.text('Title', '{{title_first}}', 50, 154, 495, 76, 60, '@head', '@1')
    p.art(lines[0], p.cx - 120, 236, 240, ['@2', '@1'])
    p.caps('Title, second line', '[{{title_rest}}]', 60, 262, 475, 36, 24, '@head', '@2', ls=60)
    p.rule(60, 316, 475, '@1', 2.4)
    p.text('Given to', given, 60, 334, 475, 24, 16, fill='@4')
    p.name(50, 362, 495, 92, name, '@script', '@1')
    p.rule(60, 468, 475, '@1', 2.4)
    p.text('What for', LINES, 60, 486, 475, 108, 18, lh=1.5)
    p.art(lines[1], p.cx - 120, 612, 240, ['@2', '@1'])
    p.foot(56, 680, 483, code={'font': PLAIN})
    return p


def picture_house(colours, fonts, given, name):
    """The front of a picture house: stepped golden bars, light bulbs round the title."""
    p = Page('landscape', colours, fonts)
    w = p.w
    for n, (inset, high) in enumerate(((0, 206), (26, 190), (52, 174))):
        p.rect(f'Step {n + 1}, gold', inset, 0, w - 2 * inset, high + 4, metal('@2', '#8a6417', '#fbeab4', 0))
        p.rect(f'Step {n + 1}', inset, 0, w - 2 * inset, high, ('@1', '#2c1116', '@1')[n])
    for y in (18, 158):
        p.strip('edge-beads', 70, y - 5, w - 140, 10, ['#ffe9a8', '#e0b04a'])
    p.logo(p.cx, 32, 164, 'logo-light', 'c')
    p.caps('Title', '{{title}}', 91, 84, 660, 60, 38, '@head', '#ffe9b0', ls=40, one=1)
    p.text('Given to', given, 171, 226, 500, 20, 14, fill='@4')
    p.name(121, 248, 600, 74, name, '@script', '@1')
    p.art('divider-deco-steps', p.cx - 100, 328, 200, ['@2', '@1'])
    p.text('What for', LINES, 141, 356, 560, 72, 15, lh=1.45)
    p.foot(56, 462, 730)
    return p


TEMPLATES = [
    ready(diploma(INK, ('unifraktur', 'imfell', 'unifraktur'), 'This is to certify that', 44, 'corner-filigree',
                  'seal-wax'),
          'old-diploma', 'Old Diploma', 'Classic', 'vintage blackletter gothic diploma seal parchment old book'),
    ready(diploma(OXBLOOD, ('unifrakturcook', 'almendra', 'tangerine'), 'Be it known to all that', 72,
                  'corner-scroll', 'seal-laurel', 'guilloche-sun'),
          'masters-guild', "Masters' Guild", 'Classic', 'vintage blackletter gothic guild red parchment craft'),
    ready(diploma(MOSS, ('medieval', 'medieval', 'medieval'), 'Be it known to all that', 40, 'corner-vine',
                  'seal-star'),
          'abbey-garden', 'Abbey Garden', 'Classic', 'vintage medieval green vine parchment garden old book'),
    ready(charter(MIDNIGHT, ('uncial', 'imfell', 'uncial'), 'Let it be known that', 38, 'edge-guilloche'),
          'first-folio', 'First Folio', 'Academic', 'vintage book manuscript initial letter blue celtic literature'),
    ready(charter(OXBLOOD, ('pirata', 'almendra', 'pirata'), 'Let it be known that', 56, 'edge-diamonds'),
          'red-manuscript', 'Red Manuscript', 'Academic', 'vintage book manuscript initial letter red history'),
    ready(bill('#3b2314 #a8481f #35241a #75604f #fbf3df #efdfc0', ('rye', 'imfell', 'rye'), 'Know all by these presents',
               38),
          'wild-west', 'Wild West', 'Bold', 'vintage western poster saloon wood type retro', WINNERS),
    ready(bill('#1f3a4a #b5562b #22313a #5f6f78 #fbf5e6 #e8e4d4', ('limelight', 'philosopher', 'limelight'),
               'Presented with applause to', 38, 'THE CURTAIN RISES FOR', 'scoop', ('divider-deco', 'divider-diamond')),
          'variety-theatre', 'Variety Theatre', 'Culture', 'vintage poster theatre drama stage retro deco'),
    ready(picture_house('#4a0f1c #c99a3a #351a1f #785c60 #fffaf0 #f6e6d0', ('limelight', 'josefin', 'windsong'),
                        'And the award goes to', 46),
          'picture-house', 'Picture House', 'Culture', 'cinema film theatre lights bulbs red gold retro deco', WINNERS),
]
