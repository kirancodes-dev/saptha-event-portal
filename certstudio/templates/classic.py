"""
certstudio/templates/classic.py — formal certificates: ornate borders, guilloche, seals (UPG-802).
"""
from ._page import CERTIFY, LINES, WINNERS, Page, metal, ready

NAVY_GOLD = '#14213d #b8892b #22252e #5f6472 #ffffff #f7f1e1'
IVORY = '#5a1a22 #b38a3c #2b2320 #6f625a #fffdf6 #f4ead2'
FOREST = '#17402f #b08d3a #20302a #5d6b63 #fffefa #eaf0e2'
INK = '#1c1c1c #9a7b3c #222222 #666666 #ffffff #f3efe6'
PLUM = '#46244c #b99047 #2a2230 #6d6274 #fffdfb #f3eaf1'
STEEL = '#1f3a5f #8d9db0 #1e2733 #5d6877 #ffffff #eaf0f6'


def formal(colours, fonts, corner, size, divider, given, lines, script=56, wide=200):
    """Everything on the middle axis, an ornament in each corner."""
    p = Page('landscape', colours, fonts)
    p.frame(*lines, motif={'corner': corner, 'size': size, 'in': 34, 'c': ['@2', '@1']})
    p.logo(p.cx, 50, 196, al='c')
    p.caps('Title', '{{title}}', 111, 114, 620, 44, 33, '@head', '@1', ls=70)
    p.art(divider, p.cx - wide / 2, 162, wide, ['@2', '@1'])
    p.text('Given to', given, 171, 194, 500, 20, 13, fill='@4', i=1)
    p.name(121, 216, 600, 66, script)
    p.rule(p.cx - 190, 286, 380, sw=0.8)
    p.text('What for', LINES, 141, 298, 560, 66, 13.5, lh=1.5)
    p.foot(122, 406, 598)
    p.caps('Issued on', '[Issued on {{issued_on}}]', 221, 530, 400, 12, 7.5, fill='@4', ls=160)
    return p


def bordered(colours, fonts, edge, es, given, crest=False, name=('@head', 42)):
    """A border of small ornaments all round a tinted sheet, with a plain panel on it."""
    p = Page('landscape', colours, fonts, bg='@6')
    p.frame((10, 1.2, '@1'), motif={'edge': edge, 'es': es, 'size': es, 'in': 16, 'c': ['@1', '@2']})
    for x, y in ((16, 16), (p.w - 16 - es, 16), (16, p.h - 16 - es), (p.w - 16 - es, p.h - 16 - es)):
        p.rect('Corner stone', x, y, es, es, '@1')
        p.shape('Corner flower', 'star8', x + 3, y + 3, es - 6, es - 6, '@2')
    inner = 16 + es + 7
    p.rect('Panel', inner, inner, p.w - 2 * inner, p.h - 2 * inner, '@5', stroke='@2', sw=1.4)
    p.rect('Panel line', inner + 5, inner + 5, p.w - 2 * inner - 10, p.h - 2 * inner - 10, stroke='@1', sw=0.5)
    left, wide = inner + 34, p.w - 2 * inner - 68
    if crest:
        p.logo(p.cx, inner + 20, 46, 'crest', 'c')
        p.caps('University', '{{university}}', left, inner + 86, wide, 14, 10, fill='@4', ls=260)
    else:
        p.logo(p.cx, inner + 28, 204, al='c')
    p.text('Title', '{{title}}', left, inner + 106, wide, 48, 38, '@head', '@1')
    p.text('Given to', given, left, inner + 156, wide, 20, 13, fill='@4')
    p.name(left + 20, inner + 180, wide - 40, 58, name[1], name[0], '@2', b=1 if name[0] == '@head' else None)
    p.rule(p.cx - 160, inner + 243, 320, '@1', 0.6)
    p.text('What for', LINES, p.cx - 270, inner + 256, 540, 72, 14.5, lh=1.5)
    p.foot(left, p.h - inner - 112, wide)
    return p


def banknote(colours, fonts, rose, band, given):
    """Fine engraved lines, as on a share certificate."""
    p = Page('landscape', colours, fonts)
    p.art(rose, -192, 98, 330, ['@2', '@1'], o=0.45, nm='Engraving left')
    p.art(rose, p.w - 138, 98, 330, ['@2', '@1'], o=0.45, nm='Engraving right')
    p.frame((0, 14, '@5'), (14, 5, '@1'), (22, 0.6, '@1'), (26, 0.6, '@2'), (30, 0.6, '@1'))
    p.art(band, p.cx - 200, 38, 400, ['@2', '@1'], nm='Engraved band')
    p.logo(p.cx, 92, 196, al='c')
    p.caps('Title', '{{title}}', 121, 154, 600, 42, 31, '@head', '@1', ls=40, b=1)
    p.text('Given to', given, 171, 204, 500, 20, 13, fill='@4', i=1)
    p.rect('Name panel', 116, 234, 610, 66, '@6', stroke='@1', sw=0.6)
    p.rect('Name panel line', 119, 237, 604, 60, stroke='@2', sw=0.5)
    p.name(130, 239, 582, 56, 38, '@head', '@1', b=1)
    p.text('What for', LINES, 141, 312, 560, 66, 13.5, lh=1.5)
    p.foot(60, 446, 722)
    return p


def diploma(colours, fonts, seal, frame, given, script=True):
    """The crest at the head; in the signature row the code at the left and a large seal at the right."""
    p = Page('landscape', colours, fonts)
    p.frame(*frame)
    p.logo(p.cx, 48, 50, 'crest', 'c')
    p.caps('University', '{{university}}', 121, 122, 600, 20, 15, '@head', '@1', ls=220)
    p.rule(p.cx - 24, 152, 48, sw=1.2)
    p.text('Title', '{{title}}', 121, 162, 600, 52, 40, '@script' if script else '@head', '@2')
    p.text('Given to', given, 171, 217, 500, 20, 13, fill='@4')
    p.name(111, 241, 620, 56, 38, '@head', '@1', ls=20)
    p.rule(p.cx - 230, 302, 460, '@4', 0.5)
    p.text('What for', CERTIFY + LINES, 121, 312, 600, 66, 13.5, lh=1.5)
    p.code(72, 440)
    p.signs(172, 440, 488, gap=14)
    p.art(seal, 676, 414, 106, ['@2', '@1'], nm='Seal')
    return p


TEMPLATES = [
    ready(formal(NAVY_GOLD, ('cinzel', 'tinos', 'greatvibes'), 'corner-filigree', 128, 'divider-diamond',
                 'This certificate is proudly presented to',
                 [(16, 3.2, metal()), (23, 0.7, '@1')]),
          'gold-filigree', 'Gold Filigree', 'Classic', 'formal ornate gold navy corners filigree traditional official'),
    ready(formal(IVORY, ('playfair', 'tinos', 'greatvibes'), 'corner-scroll', 132, 'divider-scroll',
                 'This is presented with pride to',
                 [(14, 1, '@2'), (18, 4, '@1'), (26, 1, '@2')], 58, 84),
          'ivory-scroll', 'Ivory Scroll', 'Classic', 'formal scroll maroon ivory cream old royal corners'),
    ready(formal(FOREST, ('cinzel', 'tinos', 'dancing'), 'corner-vine', 136, 'divider-vine',
                 'This certificate is awarded to',
                 [(16, 1.6, '@1', 'round', 20), (22, 0.6, '@2', 'round', 15)], 46),
          'evergreen', 'Evergreen', 'Classic', 'green vine leaves formal nature garden border'),
    ready(bordered(NAVY_GOLD, ('playfair', 'montserrat', 'greatvibes'), 'edge-guilloche', 22,
                   'This certificate is awarded to'),
          'chancellor', 'Chancellor', 'Classic', 'border guilloche navy gold official formal university'),
    ready(bordered(INK, ('tinos', 'tinos', 'greatvibes'), 'edge-greek', 20, 'This is to honour', crest=True),
          'greek-key', 'Greek Key', 'Classic', 'greek key meander border black gold crest formal'),
    ready(bordered(PLUM, ('playfair', 'noto', 'dancing'), 'edge-lace', 20, 'Presented with pleasure to',
                   name=('@script', 46)),
          'plum-lace', 'Plum Lace', 'Elegant', 'lace border purple plum elegant soft'),
    ready(banknote(STEEL, ('tinos', 'tinos', 'greatvibes'), 'guilloche-rose', 'guilloche-band',
                   'This certificate is conferred on'),
          'engraved-steel', 'Engraved Steel', 'Classic', 'guilloche engraved security banknote bond blue official'),
    ready(banknote(FOREST, ('cinzel', 'tinos', 'greatvibes'), 'guilloche-sun', 'guilloche-braid',
                   'This certificate is awarded to'),
          'treasury', 'Treasury', 'Classic', 'guilloche engraved security banknote bond green official'),
    ready(diploma(NAVY_GOLD, ('cinzel', 'montserrat', 'greatvibes'), 'seal-ribbons',
                  [(18, 1.2, '@2'), (24, 6, '@1'), (36, 0.8, '@2')], 'This is to certify that'),
          'convocation', 'Convocation', 'Academic', 'diploma degree crest seal university academic formal'),
    ready(diploma(IVORY, ('cinzel', 'tinos', 'greatvibes'), 'seal-wax',
                  [(18, 2.4, '@2', 'notch', 18), (25, 0.8, '@1', 'notch', 18)], 'This is to certify that'),
          'wax-seal', 'Wax Seal', 'Classic', 'wax seal diploma maroon crest old letter formal'),
    ready(diploma(FOREST, ('playfair', 'tinos', 'greatvibes'), 'rosette-star',
                  [(16, 5, metal()), (27, 0.8, '@1', 'scoop', 22)], 'This is to certify that', False),
          'honours-roll', 'Honours Roll', 'Awards', 'rosette award green gold merit honours crest', WINNERS),
]
