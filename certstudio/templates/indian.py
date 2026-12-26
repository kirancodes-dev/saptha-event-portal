"""
certstudio/templates/indian.py — Indian ornament: door garlands, arches, sari borders, kolam; and certificates
written in Kannada and in Hindi (UPG-802).
"""
from ._page import LINES, PLACES, THANKS, WHAT, Page, ready

MARIGOLD = '#7a1f1f #d98a1f #3a1d14 #7d6050 #fffaf0 #fbe9c8'
PEACOCK = '#0f4c5c #1f8a70 #14303a #56707a #fbfdfb #dff0ea'
KUMKUM = '#8c1c2b #c9962f #33151a #7a5a5c #fffdf8 #f9ecd9'
INDIGO = '#26336b #c98a2b #1e2340 #62688a #fffdf6 #ecebf6'
LEAF = '#1f5135 #d08c1d #1f2d22 #5c6d5f #fffef6 #e8f0dc'
SILK = '#5b1a5e #c79a34 #2f1931 #75607a #fffbf4 #f3e6f1'
CLAY = '#93401f #e3a548 #3a231a #7c6558 #fff8ef #f6dfc9'


def garland(colours, fonts, edge, lamp, given, high):
    """A garland over the door, two lamps, everything on the middle axis."""
    p = Page('landscape', colours, fonts)
    p.rect('Lintel', 0, 0, p.w, 12, '@1')
    p.strip(edge, 0, 12, p.w, high, ['@2', '@1'])
    p.rect('Threshold', 0, p.h - 12, p.w, 12, '@1')
    p.rule(0, p.h - 16, p.w, '@2', 2)
    p.logo(p.cx, 88, 186, al='c')
    p.text('Title', '{{title}}', 141, 148, 560, 48, 34, '@head', '@1', b=1)
    p.art('divider-lotus', p.cx - 75, 200, 150, ['@2', '@1'])
    p.text('Given to', given, 171, 226, 500, 18, 13, fill='@4')
    p.name(146, 246, 550, 66, 54)
    p.text('What for', LINES, 151, 320, 540, 72, 14, lh=1.5)
    for x, fx in ((66, 0), (p.w - 136, 1)):
        p.art(lamp, x, 196, 70, ['@1', '@2'], fx=fx, nm='Lamp')
    p.foot(60, 458, 722)
    return p


def mandala(colours, fonts, drawing, given):
    """Half a mandala rising from the left edge: the other half lies off the page."""
    p = Page('landscape', colours, fonts)
    p.art(drawing, -240, p.cy - 240, 480, ['@1', '@2'], h=480, nm='Mandala')
    left, wide = 282, 516
    p.logo(left, 48, 180)
    p.text('Title', '{{title}}', left, 120, wide, 44, 32, '@head', '@1', 'l', one=1, b=1)
    p.art('flourish-underline', left, 166, 130, ['@2', '@2'])
    p.text('Given to', given, left, 198, wide, 18, 13, fill='@4', al='l')
    p.name(left, 220, wide, 66, 50, '@script', '@1', 'l')
    p.text('What for', WHAT, left, 298, wide - 10, 74, 14.5, al='l', va='t', lh=1.5)
    p.foot(left - 6, 448, wide + 6, 'r', gap=16)
    return p


def archway(colours, fonts, arch, pattern, size, given, top, foot):
    """Words seen through a carved arch in patterned stone."""
    p = Page('landscape', colours, fonts, bg='@1')
    p.pattern(pattern, 0, 0, p.w, p.h, size, ['@2'], o=0.4)
    p.shape('Arch edge', arch, 64, 18, p.w - 128, p.h - 18, '@2')
    p.shape('Arch', arch, 72, 27, p.w - 144, p.h - 27, '@5')
    p.logo(p.cx, top, 164, al='c')
    p.text('Title', '{{title}}', 171, top + 52, 500, 44, 31, '@head', '@1')
    p.text('Given to', given, 171, top + 104, 500, 18, 13, fill='@4')
    p.name(131, top + 124, 580, 66, 50, '@script', '@1')
    p.art('divider-lotus', p.cx - 70, top + 194, 140, ['@2', '@1'])
    p.text('What for', LINES, 151, top + 218, 540, 70, 13.5, lh=1.5)
    p.foot(p.cx - foot / 2, 466, foot)
    return p


def silk(colours, fonts, edge, given):
    """A sari's woven borders above and below, gold thread on colour."""
    p = Page('landscape', colours, fonts)
    for y, fy in ((0, 0), (p.h - 58, 1)):
        p.rect('Border cloth', 0, y, p.w, 58, '@1')
        p.strip(edge, 0, y + 9, p.w, 40, ['@2', '@2'], fy=fy)
        p.rule(0, y + 5, p.w, '@2', 1.4)
        p.rule(0, y + 53, p.w, '@2', 1.4)
    p.logo(p.cx, 80, 184, al='c')
    p.caps('Title', '{{title}}', 121, 138, 600, 42, 28, '@head', '@1', ls=80)
    p.text('Given to', given, 171, 192, 500, 18, 13, fill='@4')
    p.name(111, 214, 620, 68, 58)
    p.rule(p.cx - 110, 294, 220, '@2', 1)
    p.text('What for', LINES, 151, 306, 540, 72, 14, lh=1.5)
    p.foot(64, 426, 714)
    return p


def kolam(colours, fonts, corner, edge, size, given, tint='@5'):
    """A drawn border of kolam or rangoli all the way round."""
    p = Page('landscape', colours, fonts, bg=tint)
    p.frame((14, 1, '@2'), motif={'corner': corner, 'size': size[0], 'edge': edge, 'es': size[1], 'in': 22,
                                  'c': ['@1', '@2']})
    p.logo(p.cx, 82, 184, al='c')
    p.text('Title', '{{title}}', 151, 140, 540, 46, 33, '@head', '@1', b=1)
    p.text('Given to', given, 171, 194, 500, 18, 13, fill='@4')
    p.name(131, 216, 580, 66, 52, '@script', '@1')
    p.rule(p.cx - 90, 290, 180, '@2', 1.2)
    p.text('What for', LINES, 151, 304, 540, 72, 14, lh=1.5)
    p.foot(92, 416, 658)
    return p


# ── In Kannada and in Hindi ──
# title, before the name, after the name, the day, for whom
KANNADA = {
    'attended': ('ಪ್ರಮಾಣ ಪತ್ರ', 'ಈ ಪ್ರಮಾಣ ಪತ್ರವನ್ನು ಗೌರವಪೂರ್ವಕವಾಗಿ ನೀಡಲಾಗಿದೆ',
                 'ಇವರು **{{event}}** ಕಾರ್ಯಕ್ರಮದಲ್ಲಿ ಸಕ್ರಿಯವಾಗಿ ಭಾಗವಹಿಸಿದ್ದಾರೆ.', '[ದಿನಾಂಕ: {{date}}]', 'participation'),
    'thanks': ('ಪ್ರಶಂಸಾ ಪತ್ರ', 'ಈ ಪ್ರಶಂಸಾ ಪತ್ರವನ್ನು ಗೌರವಪೂರ್ವಕವಾಗಿ ನೀಡಲಾಗಿದೆ',
               '**{{event}}** ಕಾರ್ಯಕ್ರಮದ ಯಶಸ್ಸಿಗೆ ನೀಡಿದ ಅಮೂಲ್ಯ ಸಹಕಾರಕ್ಕಾಗಿ ಧನ್ಯವಾದಗಳು.', '[ದಿನಾಂಕ: {{date}}]', THANKS),
    'won': ('ಅಭಿನಂದನಾ ಪತ್ರ', 'ಈ ಅಭಿನಂದನಾ ಪತ್ರವನ್ನು ಸಂತೋಷದಿಂದ ನೀಡಲಾಗಿದೆ',
            '**{{event}}** ಸ್ಪರ್ಧೆಯಲ್ಲಿ ವಿಜೇತರಾಗಿದ್ದಕ್ಕಾಗಿ ಹಾರ್ದಿಕ ಅಭಿನಂದನೆಗಳು.', '[ದಿನಾಂಕ: {{date}}]', PLACES),
}
HINDI = {
    'attended': ('प्रमाण पत्र', 'यह प्रमाणित किया जाता है कि', 'ने **{{event}}** में सक्रिय रूप से भाग लिया।',
                 '[दिनांक: {{date}}]', 'participation'),
    'thanks': ('प्रशस्ति पत्र', 'यह प्रशस्ति पत्र सादर प्रदान किया जाता है',
               '**{{event}}** के सफल आयोजन में बहुमूल्य योगदान के लिए हार्दिक आभार।', '[दिनांक: {{date}}]', THANKS),
    'won': ('सम्मान पत्र', 'यह सम्मान पत्र सहर्ष प्रदान किया जाता है',
            '**{{event}}** में विजेता बनने पर हार्दिक बधाई।', '[दिनांक: {{date}}]', PLACES),
}


def native(words, colours, look, corner='corner-lotus', second='{{title}}'):
    """A certificate in the language of `words`, with the English title small under its own."""
    title, given, what, day, _kinds = words
    p = Page('landscape', colours, ('noto', 'noto', 'noto'), bg='@5')
    y, head, foot = 84, '@1', (92, 440, 658)
    if look == 'corners':
        p.frame((24, 1.4, '@1'), (30, 0.6, '@2'))
        for x, fx in ((38, 0), (p.w - 148, 1)):
            for top, fy in ((38, 0), (p.h - 148, 1)):
                p.art(corner, x, top, 110, ['@1', '@2'], fx=fx, fy=fy, nm='Corner')
        y, foot = 62, (148, 404, 546)
    elif look == 'band':
        p.rect('Head', 0, 0, p.w, 176, '@1')
        p.strip(corner, 0, 176, p.w, 30, ['@2', '@1'])
        y, head, foot = 34, '@5', (56, 456, 730)
    else:
        p.rect('Side cloth', 0, 0, 74, p.h, '@1')
        p.strip(corner, -258.5, p.cy - 26, 595, 52, ['@2', '@2'], r=90)
        p.rect('Side cloth', p.w - 74, 0, 74, p.h, '@1')
        p.strip(corner, p.w - 336.5, p.cy - 26, 595, 52, ['@2', '@2'], r=-90)
        y, foot = 48, (102, 450, 638)
    p.logo(p.cx, y, 184, 'logo-light' if look == 'band' else 'logo', 'c')
    p.text('Title', title, 141, y + 54, 560, 58, 42, '@head', head, b=1, lh=1.3)
    if second:
        p.caps('Title in English', second, 171, y + 112, 500, 18, 11, fill='@5' if look == 'band' else '@4', ls=240)
    y += {'band': 186, 'corners': 138}.get(look, 144)
    p.text('Given to', given, 121, y, 600, 22, 13.5, fill='@4', lh=1.4)
    p.name(121, y + 26, 600, 62, 40, '@head', '@1', b=1)
    p.text('What for', what, 131, y + 94, 580, 48, 15.5, lh=1.5)
    p.text('Date', day, 231, y + 144, 380, 20, 12, fill='@4')
    p.foot(*foot)
    return p


def _native(table, kind, *look, **more):
    return native(table[kind], *look, **more), table[kind][-1]


def _ready(made, key, n, words):
    return ready(made[0], key, n, 'Indian', words, made[1])


TEMPLATES = [
    ready(garland(MARIGOLD, ('playfair', 'noto', 'greatvibes'), 'edge-toran', 'icon-samay', 'Presented with joy to',
                  60),
          'mango-toran', 'Mango Toran', 'Indian', 'toran mango leaves lamp festival cultural traditional'),
    ready(garland(LEAF, ('tinos', 'noto', 'dancing'), 'edge-lotus', 'icon-kalash', 'Presented with joy to', 42),
          'lotus-door', 'Lotus Door', 'Indian', 'lotus kalash green festival traditional'),
    ready(garland(KUMKUM, ('playfair', 'tinos', 'greatvibes'), 'edge-diyas', 'icon-lamp', 'Presented with joy to', 40),
          'festival-of-lamps', 'Festival of Lamps', 'Indian', 'diya lamps deepavali lights red gold festival'),
    ready(mandala(PEACOCK, ('playfair', 'noto', 'dancing'), 'seal-mandala', 'This certificate is presented to'),
          'peacock-mandala', 'Peacock Mandala', 'Indian', 'mandala teal green half circle yoga'),
    ready(mandala(CLAY, ('montserrat', 'noto', 'greatvibes'), 'guilloche-lace', 'This certificate is presented to'),
          'terracotta-lace', 'Terracotta Lace', 'Indian', 'lace clay orange handicraft pottery art'),
    ready(archway(INDIGO, ('playfair', 'noto', 'greatvibes'), 'arch-mughal', 'pattern-jaali', 34,
                  'This certificate is presented to', 104, 650),
          'palace-arch', 'Palace Arch', 'Indian', 'arch jaali indigo gold palace heritage history'),
    ready(archway(KUMKUM, ('cinzel', 'noto', 'greatvibes'), 'arch-onion', 'pattern-buti', 30,
                  'This certificate is presented to', 118, 560),
          'red-courtyard', 'Red Courtyard', 'Indian', 'arch red gold courtyard heritage wedding'),
    ready(silk(SILK, ('cinzel', 'noto', 'greatvibes'), 'edge-zari', 'Presented with respect to'),
          'silk-zari', 'Silk and Zari', 'Indian', 'sari silk mysore zari border purple gold weaving'),
    ready(silk(LEAF, ('playfair', 'noto', 'dancing'), 'edge-temple', 'Presented with respect to'),
          'temple-border', 'Temple Border', 'Indian', 'temple border sari green gold weaving'),
    ready(silk(CLAY, ('poppins', 'noto', 'greatvibes'), 'edge-paisley', 'Presented with respect to'),
          'paisley-weave', 'Paisley Weave', 'Indian', 'paisley mango border clay teal weaving textile'),
    ready(kolam(KUMKUM, ('playfair', 'noto', 'greatvibes'), 'corner-kolam', 'edge-kolam', (72, 30),
                'This certificate is presented to'),
          'morning-kolam', 'Morning Kolam', 'Indian', 'kolam rangoli red border traditional'),
    ready(kolam(PEACOCK, ('poppins', 'noto', 'dancing'), 'corner-paisley', 'edge-rangoli', (76, 26),
                'This certificate is presented to'),
          'rangoli-border', 'Rangoli Border', 'Indian', 'rangoli paisley teal green border'),
    _ready(_native(KANNADA, 'attended', KUMKUM, 'corners'), 'kannada-participation', 'Kannada: Pramana Patra',
           'kannada participation karnataka rajyotsava regional language lotus'),
    _ready(_native(KANNADA, 'thanks', LEAF, 'band', 'edge-toran'), 'kannada-appreciation', 'Kannada: Prashamsa Patra',
           'kannada appreciation thanks volunteer guest karnataka toran'),
    _ready(_native(KANNADA, 'won', SILK, 'cloth', 'edge-zari'), 'kannada-winner', 'Kannada: Abhinandana Patra',
           'kannada winner prize felicitation karnataka silk'),
    _ready(_native(HINDI, 'attended', INDIGO, 'band', 'edge-lotus'), 'hindi-participation', 'Hindi: Pramaan Patra',
           'hindi participation hindi diwas regional language lotus'),
    _ready(_native(HINDI, 'thanks', MARIGOLD, 'cloth', 'edge-paisley'), 'hindi-appreciation', 'Hindi: Prashasti Patra',
           'hindi appreciation thanks volunteer guest paisley'),
    _ready(_native(HINDI, 'won', PEACOCK, 'corners', 'corner-mandala'), 'hindi-winner', 'Hindi: Samman Patra',
           'hindi winner prize honour mandala'),
]
