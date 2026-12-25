"""
certstudio/templates/gilded.py — gold: cut corners, folded ribbons, sashes, heavy frames and long medals
(UPG-819).
"""
from ._page import LINES, WHAT, WINNERS, Page, fade, ready
from .waves import _deeper, gold, head_rule


def gem(colours, fonts, given, name, piece, ribbon, size=236):
    """Cut triangles of colour and gold in two corners, all on the middle axis, the emblem on the upper cut."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h
    for nm, fx, fy, k in (('Upper left', 0, 0, 1), ('Lower right', 1, 1, 0.82), ('Upper right', 1, 0, 0.42),
                          ('Lower left', 0, 1, 0.42)):
        side = size * k
        p.art('corner-gem', w - side if fx else 0, h - side if fy else 0, side, ['@1', '@2', '@6'], fx=fx, fy=fy,
              nm=nm + ' corner')
    p.frame((16, 1.1, gold()))
    wide = 76 if piece.startswith('rosette') else 58
    p.art(piece, 82 - wide / 2, 40 if wide == 76 else 34, wide, ['@2', ribbon, '#f4e6bb'], nm='Emblem')
    p.logo(p.cx, 48, 180, al='c')
    p.text('Title', '{{title_first}}', 201, 104, 440, 52, 42, '@head', '@1')
    p.caps('Title, second line', '[{{title_rest}}]', 201, 156, 440, 20, 14, '@body', '@4', ls=200)
    p.text('Given to', given, 201, 196, 440, 18, 13, fill='@4')
    p.name(131, 218, 580, 76, name, '@script', '@1')
    head_rule(p, 300, 220)
    p.text('What for', LINES, 141, 314, 560, 72, 14.5, lh=1.5)
    p.foot(56, 434, 610)
    return p


def folded(colours, fonts, given, name, seal):
    """Ribbons folded round two corners of a double frame; the words on one left edge."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h
    p.frame((22, 2.2, gold()), (29, 0.6, '@1'))
    p.art('corner-folded', w - 210, 0, 210, ['@1', '@2', '@6'], fx=1, nm='Upper ribbon')
    p.art('corner-folded', 0, h - 210, 210, ['@1', '@2', '@6'], fy=1, nm='Lower ribbon')
    p.logo(66, 60, 184)
    p.caps('Title', '{{title}}', 66, 128, 560, 42, 29, '@head', '@1', 'l', ls=40, one=1)
    p.rect('Gold line', 66, 176, 90, 3, gold())
    p.text('Given to', given, 66, 200, 500, 18, 13, fill='@4', al='l')
    p.name(66, 222, 640, 78, name, '@script', '@1', 'l')
    p.text('What for', WHAT, 66, 314, 600, 70, 14.5, al='l', va='t', lh=1.55)
    p.art(seal, w - 168, 206, 104, ['@2', '@1', '#f4e6bb'], nm='Seal')
    p.foot(226, 440, 560)
    return p


def vault(colours, fonts, given, name, edge, corner, centre):
    """A heavy border of ornament between two golden bars, as on a bond, with a rosette of fine lines behind."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h
    p.art(centre, p.cx - 170, 104, 340, ['@6', '@6'], h=340, nm='Fine lines')
    p.rect('Band', 0, 0, w, h, None, stroke='@1', sw=60)
    p.frame((8, 2, gold()), (36, 3.4, gold()), (43, 0.7, '@1'), motif={'corner': corner, 'edge': edge, 'size': 40,
                                                                       'es': 16, 'in': 6, 'c': ['@2', '@6']})
    p.logo(p.cx, 62, 182, al='c')
    p.text('Title', '{{title}}', 141, 118, 560, 46, 34, '@head', '@1', one=1)
    p.art('divider-star', p.cx - 110, 172, 220, ['@2', '@2'])
    p.text('Given to', given, 171, 200, 500, 18, 13, fill='@4')
    p.name(131, 222, 580, 74, name, '@script', '@1')
    p.text('What for', LINES, 141, 306, 560, 72, 14.5, lh=1.5)
    p.foot(76, 434, 690)
    return p


def sash(colours, fonts, given, name, medal, ribbon, words='WINNER'):
    """A sash runs across the upper right corner; a medal hangs from the top edge."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h
    p.art('ribbon-sash', w - 190, 0, 190, ['@1', '@2'], fx=1, nm='Sash')
    p.add('text', 'Words on the sash', w - 170, 57, 190, 26, text=words, font='@head', size=19, fill='#ffffff', al='c',
          r=45, one=1, ls=120)
    p.rect('Foot band', 0, h - 16, w, 16, '@1')
    p.rect('Foot band, gold', 0, h - 20, w, 4, gold())
    tall = medal == 'medal-long'
    p.art(medal, 54, 0 if tall else 60, 104, ['@2', ribbon, '#f4e6bb'], nm='Medal')
    left, wide = 206, 560
    p.logo(left, 44, 182)
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', left, 104, 440, 100, 41, '@head', '@1', 'l', va='t', lh=1.15)
    p.text('Given to', given, left, 214, wide, 18, 13, fill='@4', al='l')
    p.name(left, 236, wide, 78, name, '@script', '@1', 'l')
    p.rect('Gold line', left, 322, 180, 1.6, gold())
    p.text('What for', WHAT, left, 334, wide, 68, 14.5, al='l', va='t', lh=1.55)
    p.foot(56, 450, 730)
    return p


def tall_gem(colours, fonts, given, name, piece, ribbon):
    """Upright: cut corners at all four, a rosette under the logo."""
    p = Page('portrait', colours, fonts)
    w, h = p.w, p.h
    for nm, fx, fy, k in (('Upper right', 1, 0, 1), ('Lower left', 0, 1, 0.74), ('Upper left', 0, 0, 0.48),
                          ('Lower right', 1, 1, 0.48)):
        side = 230 * k
        p.art('corner-gem', w - side if fx else 0, h - side if fy else 0, side, ['@1', '@2', '@6'], fx=fx, fy=fy,
              nm=nm + ' corner')
    p.frame((16, 1.1, gold()))
    p.logo(66, 104, 196)
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 66, 182, 420, 116, 44, '@head', '@1', 'l', va='t', lh=1.18)
    p.rect('Gold line', 66, 312, 120, 2.4, gold())
    p.text('Given to', given, 66, 338, 420, 20, 14, fill='@4', al='l')
    p.name(66, 364, 463, 92, name, '@script', '@1', 'l')
    p.text('What for', WHAT, 66, 474, 420, 104, 15.5, al='l', va='t', lh=1.6)
    p.art(piece, w - 158, 588, 86, ['@2', ribbon, '#f4e6bb'], nm='Emblem')
    p.foot(110, 706, 430)
    return p


def tall_medal(colours, fonts, given, name, ribbon):
    """Upright: a medal on its long ribbon hangs down the middle, between two golden lines."""
    p = Page('portrait', colours, fonts)
    w, h = p.w, p.h
    p.rect('Head', 0, 0, w, 150, fade('@1', _deeper(p), 0))
    p.rect('Head, gold', 0, 150, w, 4, gold())
    p.art('medal-long', p.cx - 52, 0, 104, ['@2', ribbon, '#f4e6bb'], nm='Medal')
    p.logo(40, 54, 172, 'logo-light')
    p.caps('Words at the right', 'Honour\nand merit', w - 212, 54, 172, 44, 14, '@body', '#ffffff', 'r', ls=160, lh=1.4)
    p.text('Title', '{{title}}', 50, 284, 495, 56, 38, '@head', '@1', one=1)
    p.art('divider-deco', p.cx - 90, 346, 180, ['@2', '@2'])
    p.text('Given to', given, 80, 386, 435, 20, 14, fill='@4')
    p.name(50, 410, 495, 92, name, '@script', '@1')
    p.text('What for', LINES, 60, 516, 475, 96, 15.5, lh=1.55)
    p.frame((14, 1.2, gold()), nm='Fine border')
    p.foot(50, 690, 495)
    return p


SAPPHIRE = '#123a73 #c99a3a #1c2a42 #56647d #ffffff #dfe7f3'
RUBY = '#8c1a2b #cda04a #33181d #78595e #fffdfb #f6e2e2'
ONYX = '#23252b #c6a052 #24262c #62666f #ffffff #e8e8ea'
JADE = '#0d5c4b #cfa345 #16322b #55685f #ffffff #dff0ea'
AMETHYST = '#4a2374 #cfa64f #2c1c40 #695a7c #ffffff #ece3f6'
COPPER = '#7a3b1d #c98f4c #33211a #755f54 #fffcf7 #f5e5d8'
BOND = '#1f4a3d #b8934a #1e2f29 #586a62 #fdfbf3 #e6eee4'
RUPEE = '#3a2f6b #b8934a #26213f #625d7c #fdfcf6 #e7e4f1'

TEMPLATES = [
    ready(gem(SAPPHIRE, ('garamond', 'lato', 'pinyon'), 'This certificate is proudly presented to', 56,
              'rosette-award', '#a5202f'),
          'cut-sapphire', 'Cut Sapphire', 'Modern', 'triangle geometric corner blue gold rosette premium'),
    ready(gem(ONYX, ('italiana', 'raleway', 'monsieur'), 'With the highest regard for', 56, 'trophy-star', '#f8efd4'),
          'black-diamond', 'Black Diamond', 'Awards', 'triangle geometric corner black gold trophy luxury', WINNERS),
    ready(gem(RUBY, ('abril', 'opensans', 'parisienne'), 'This certificate is proudly presented to', 54,
              'badge-laurel', '#f8efd4'),
          'cut-ruby', 'Cut Ruby', 'Bold', 'triangle geometric corner red gold laurel premium'),
    ready(folded(JADE, ('tenor', 'nunito', 'alexbrush'), 'This certificate is presented to', 60, 'rosette-award'),
          'jade-ribbon', 'Jade Ribbon', 'Modern', 'ribbon fold corner green gold rosette frame'),
    ready(folded(AMETHYST, ('forum', 'jost', 'sacramento'), 'With great pride presented to', 62, 'seal-ribbons'),
          'amethyst-ribbon', 'Amethyst Ribbon', 'Modern', 'ribbon fold corner purple gold seal frame'),
    ready(vault(BOND, ('garamond', 'garamond', 'imperial'), 'This is to certify that', 74, 'edge-guilloche',
                'corner-scroll', 'guilloche-rose'),
          'treasury-bond', 'Treasury Bond', 'Classic', 'border ornate guilloche green gold bond official fine lines'),
    ready(vault(RUPEE, ('rozha', 'baskerville', 'muellerhoff'), 'This is to certify that', 76, 'edge-lace',
                'corner-filigree', 'guilloche-sun'),
          'crown-charter', 'Crown Charter', 'Classic', 'border ornate guilloche purple gold charter official'),
    ready(sash(COPPER, ('yeseva', 'dmsans', 'satisfy'), 'With hearty congratulations to', 50, 'medal-long',
               '#8d2230'),
          'copper-sash', 'Copper Sash', 'Awards', 'sash ribbon corner medal winner brown gold prize', WINNERS),
    ready(sash(SAPPHIRE, ('abril', 'worksans', 'kaushan'), 'With hearty congratulations to', 48, 'trophy-cup',
               '#123a73', 'CHAMPION'),
          'champion-sash', 'Champion Sash', 'Awards', 'sash ribbon corner trophy champion blue gold', WINNERS),
    ready(tall_gem(SAPPHIRE, ('prata', 'lato', 'allura'), 'This certificate is presented to', 62, 'rosette-award',
                   '@1'),
          'upright-sapphire', 'Upright Sapphire', 'Modern', 'triangle geometric corner blue gold rosette upright'),
    ready(tall_gem(JADE, ('dmserif', 'outfit', 'italianno'), 'This certificate is presented to', 72, 'badge-laurel',
                   '@1'),
          'upright-jade', 'Upright Jade', 'Modern', 'triangle geometric corner green gold laurel upright'),
    ready(tall_medal(ONYX, ('italiana', 'josefin', 'pinyon'), 'Awarded with great respect to', 66, '#8d2230'),
          'order-of-merit', 'Order of Merit', 'Awards', 'medal long ribbon hanging black gold upright honour',
          WINNERS),
]
