"""
certstudio/templates/bharat.py — for the days of the state and the country, and more in Kannada and in Hindi,
in letters made for them (UPG-819).
"""
from ..artwork._geo import flip
from ._page import LINES, Page, fade, ready
from .indian import HINDI, KANNADA
from .waves import swell


def words_on(p, words, y, x=121, w=600, size=42, name=44, second='{{title}}', title_fill='@1'):
    """The certificate's words in one of the two languages, from the title down."""
    title, given, what, day, _kinds = words
    p.text('Title', title, x, y, w, 66, size, '@head', title_fill, lh=1.3)
    if second:
        p.caps('Title in English', second, x, y + 66, w, 18, 11, fill='@4', ls=240)
    p.text('Given to', given, x, y + 94, w, 26, 15, fill='@4', lh=1.45)
    p.name(x, y + 122, w, 66, name, '@script', '@1')
    p.text('What for', what, x, y + 192, w, 52, 16.5, lh=1.5)
    p.text('Date', day, x, y + 244, w, 22, 13, fill='@4')


def flag_waves(colours, fonts, words, head, foot, name, centre=None):
    """Two flags' colours as cloth in the wind, at the head and at the foot of the page."""
    p = Page('landscape', colours, fonts)
    w, h = p.w, p.h
    for n, (paint, more) in enumerate(head):
        p.path(f'Head cloth {n + 1}', swell(w, (0, 74 + more), (0.3, 30 + more), (0.68, 66 + more), (1, 18 + more)), paint)
    for n, (paint, more) in enumerate(foot):
        p.path(f'Foot cloth {n + 1}', flip(swell(w, (0, 12 + more), (0.32, 44 + more), (0.7, 10 + more), (1, 50 + more)), y=h / 2),
               paint)
    if centre:
        p.art(centre, p.cx - 150, 130, 300, ['@6', '@6'], h=300, nm='Mandala')
    p.logo(p.cx, 98, 178, al='c')
    if words:
        words_on(p, words, 150, name=name)
    else:
        p.text('Title', '{{title}}', 121, 148, 600, 50, 35, '@head', '@1', one=1)
        p.text('Given to', 'This certificate is presented to', 171, 208, 500, 20, 14, fill='@4')
        p.name(121, 230, 600, 76, name, '@script', '@1')
        p.text('What for', LINES, 121, 316, 600, 78, 15, lh=1.5)
    p.foot(56, 424, 730)
    return p


def crown(colours, fonts, words, drawing, divider, name):
    """Upright: half a mandala hangs from the upper edge like a crown, a border of ornament closes the page."""
    p = Page('portrait', colours, fonts)
    w, h = p.w, p.h
    p.shape('Half circle, edge', 'ellipse', p.cx - 246, -262, 492, 492, '@2')
    p.shape('Half circle', 'ellipse', p.cx - 238, -262, 476, 484, fade('@1', '@3', 90))
    p.art(drawing, p.cx - 206, -206, 412, ['@2', '@1'], h=412, nm='Mandala', o=0.55)
    p.rect('Logo plate', p.cx - 112, 36, 224, 74, '@5', rad=12)
    p.logo(p.cx, 48, 196, al='c')
    title, given, what, day, _kinds = words
    p.text('Title', title, 50, 250, 495, 80, 52, '@head', '@1', lh=1.3)
    p.caps('Title in English', '{{title}}', 60, 330, 475, 20, 12, fill='@4', ls=240)
    p.art(divider, p.cx - 100, 358, 200, ['@2', '@1'])
    p.text('Given to', given, 60, 398, 475, 48, 16, fill='@4', lh=1.45)
    p.name(50, 448, 495, 86, name, '@script', '@1')
    p.text('What for', what, 60, 544, 475, 76, 17.5, lh=1.5)
    p.text('Date', day, 60, 622, 475, 24, 14, fill='@4')
    p.foot(50, 676, 495)
    p.strip('edge-temple', 0, h - 34, w, 34, ['@1', '@2'])
    return p


def splashes(colours, fonts, words, name, blots):
    """Powder colours thrown from all sides."""
    p = Page('landscape', colours, fonts)
    for n, (shape, x, y, size, fill, turn) in enumerate(blots):
        p.shape(f'Colour {n + 1}', shape, x, y, size, size, fill, r=turn, o=0.92)
    p.confetti(['@2', '@1', '#2f9e8f'], [(150, 30, 542, 565), (0, 400, 842, 195)], 46)
    p.rect('Sheet', 126, 30, 590, 392, '@5', rad=30, o=0.95)
    p.logo(p.cx, 46, 176, al='c')
    words_on(p, words, 98, 146, 550, 52, name, title_fill='@2')
    p.foot(56, 462, 730)
    return p


def _spoken(made, table, kind, key, n, words):
    return ready(made, key, n, 'Indian', words, table[kind][-1])


RAJYOTSAVA = '#a5161c #e0a100 #3a1716 #77554f #fffdf3 #fdeeb8'
TIRANGA = '#1c2f6b #e8791e #20263d #5e6478 #ffffff #eef1f8'

TEMPLATES = [
    _spoken(flag_waves(RAJYOTSAVA, ('balootamma', 'hubballi', 'akaya'), KANNADA['attended'],
                       (('#fdf0bd', 26), ('#c8161d', 9), ('#ffd21f', 0)),
                       (('#fdf0bd', 16), ('#ffd21f', 8), ('#c8161d', 0)), 48, 'seal-mandala'),
            KANNADA, 'attended', 'rajyotsava-waves', 'Rajyotsava Waves',
            'kannada rajyotsava karnataka red yellow flag november language'),
    _spoken(flag_waves(TIRANGA, ('yatra', 'mukta', 'amita'), HINDI['attended'],
                       (('#eceff7', 24), ('#ffffff', 14), ('#f4812a', 0)),
                       (('#eceff7', 18), ('#ffffff', 10), ('#1c7c3c', 0)), 44),
            HINDI, 'attended', 'tiranga-waves', 'Tiranga Waves',
            'hindi tricolour independence republic day india orange green flag'),
    ready(flag_waves(TIRANGA, ('eczar', 'lato', 'tangerine'), None,
                     (('#f4812a', 20), ('#ffffff', 12), ('#1c7c3c', 0)),
                     (('#1c7c3c', 14), ('#ffffff', 7), ('#f4812a', 0)), 76, 'guilloche-ring'),
          'republic-parade', 'Republic Parade', 'Indian',
          'tricolour independence republic day india orange green parade patriotic'),
    _spoken(crown('#5b1532 #d2a03c #2e1420 #75596a #fffbf3 #f5e4d8', ('tirokannada', 'benne', 'tirokannada'),
                  KANNADA['thanks'], 'seal-mandala', 'divider-lotus', 44),
            KANNADA, 'thanks', 'hampi-crown', 'Hampi Crown', 'kannada mandala temple maroon gold thanks upright'),
    _spoken(crown('#0f4a55 #d99a2b #12323a #55707a #fcfdf8 #dff0ec', ('tirohindi', 'eczar', 'amita'), HINDI['thanks'],
                  'guilloche-flower', 'divider-toran', 40),
            HINDI, 'thanks', 'ganga-crown', 'Ganga Crown', 'hindi mandala teal gold thanks appreciation upright'),
    _spoken(crown('#7c2d12 #e0a030 #3a1c10 #7a6052 #fffaf0 #f8e5c9', ('serifkannada', 'anekkannada', 'akaya'),
                  KANNADA['won'], 'guilloche-sun', 'divider-flower', 48),
            KANNADA, 'won', 'mysuru-crown', 'Mysuru Crown', 'kannada winner sun orange gold dasara palace upright'),
    _spoken(splashes('#5a2a82 #d81b60 #33213f #6f5f7c #fffefb #f3e6f7', ('modak', 'mukta', 'modak'), HINDI['won'], 40, (
        ('splash', -70, -70, 330, '#f6a81c', 0), ('blob3', 610, -90, 330, '#e0457b', 40),
        ('splash', 606, 118, 310, '#2f9e8f', 120), ('blob5', -120, 150, 280, '#6a45b8', 10))),
            HINDI, 'won', 'holi-colours', 'Holi Colours', 'hindi holi colour splash festival fun winner pink yellow'),
]
