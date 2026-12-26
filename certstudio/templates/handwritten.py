"""
certstudio/templates/handwritten.py — written by hand: a pinned note, a whiteboard, thin art-deco pen strokes
(UPG-819).
"""
from ._page import LINES, THANKS, WHAT, Page, ready


def note(colours, fonts, given, name, drawing, slots, ground):
    """A sheet of note paper held by two strips of tape, on a coloured desk."""
    p = Page('landscape', colours, fonts, bg='@6')
    p.pattern(ground, 0, 0, p.w, p.h, 40, ['@2'], o=0.22)
    p.rect('Sheet, shade', 51, 41, p.w - 92, p.h - 74, '@3', r=0.6, o=0.16)
    p.rect('Sheet', 44, 32, p.w - 88, p.h - 70, '@5')
    p.path('Lines', ''.join(f'M44 {y}H798' for y in range(118, 420, 30)), None, stroke='@6', sw=1)
    p.post(96, 32, p.h - 70, '@2', 1.2, nm='Margin')
    for x, r in ((108, -5), (620, 4)):
        p.rect('Tape', x, 18, 116, 28, '@2', r=r, o=0.5)
    p.logo(116, 58, 176)
    p.text('Title', '{{title}}', 116, 110, 480, 58, 42, '@head', '@1', 'l', one=1, b=1)
    p.path('Underline', 'M118 170C220 162 330 160 452 166C360 167 280 170 214 176', None, stroke='@2', sw=2.6)
    p.text('Given to', given, 116, 190, 480, 24, 16, fill='@4', al='l')
    p.name(116, 216, 520, 82, name, '@script', '@1', 'l')
    p.text('What for', WHAT, 116, 310, 520, 90, 17, al='l', va='t', lh=1.5)
    p.art(drawing, 654, 166, 104, slots, nm='Drawing', r=6)
    p.foot(108, 440, 668)
    return p


def whiteboard(colours, fonts, given, name, pens):
    """A whiteboard with its pens on the ledge and quick marks round the words."""
    p = Page('landscape', colours, fonts, bg='@6')
    p.rect('Board frame', 26, 22, p.w - 52, 408, '#9aa3ae', rad=12)
    p.rect('Board', 36, 32, p.w - 72, 388, '#fdfefe', rad=6)
    for n, pen in enumerate(pens):
        p.rect(f'Pen {n + 1}', 560 + 66 * n, 416, 54, 10, pen, rad=5)
        p.rect(f'Cap {n + 1}', 598 + 66 * n, 414, 18, 14, '@3', rad=4)
    p.logo(p.cx, 50, 178, al='c')
    p.text('Title', '{{title}}', 156, 104, 530, 64, 42, '@head', '@1', one=1)
    p.path('Quick line', 'M230 172C340 163 480 160 612 167C520 169 430 172 350 179', None, stroke='@2', sw=4)
    p.text('Given to', given, 171, 190, 500, 24, 16.5, fill='@4')
    p.name(111, 216, 620, 82, name, '@script', '@2')
    p.text('What for', LINES, 131, 308, 580, 88, 17, lh=1.45)
    p.path('Star', 'M92 190L106 148L122 189L84 164L130 162Z', None, stroke=pens[2], sw=3.4)
    p.path('Bulb', 'M738 196C716 178 722 142 752 142C782 142 790 176 768 196V212H738ZM742 220H764M752 128V118M786 142L794 134'
           'M718 142L710 134', None, stroke=pens[1], sw=3.4)
    p.path('Arrow', 'M92 330C112 300 118 280 108 254M96 264L107 250L122 260', None, stroke=pens[0], sw=3.4)
    p.path('Squiggle', 'M728 330C738 306 748 306 752 326S768 346 776 318', None, stroke=pens[2], sw=3.4)
    p.rect('Ledge', 0, 430, p.w, p.h - 430, '#ffffff')
    p.rule(0, 436, p.w, '@1', 2)
    p.foot(56, 462, 730, code={'bg': '#ffffff'})
    return p


def fine_pen(colours, fonts, given, name, fan):
    """Upright: hair-thin letters and lines of the twenties, a fan at the head and one at the foot."""
    p = Page('portrait', colours, fonts)
    w, h = p.w, p.h
    p.frame((24, 1, '@2'), (30, 1, '@2'), (52, 0.8, '@2', 'step', 22))
    for y, fy in ((52, 0), (h - 52 - 60, 1)):
        for x, fx in ((52, 0), (w - 112, 1)):
            p.art(fan, x, y, 60, ['@2', '@1'], fx=fx, fy=fy, nm='Corner')
    p.logo(p.cx, 96, 196, al='c')
    p.text('Title', '{{title_first}}', 66, 164, 463, 76, 58, '@head', '@1')
    p.caps('Title, second line', '[{{title_rest}}]', 66, 246, 463, 28, 18, '@body', '@2', ls=260)
    p.art('divider-deco', p.cx - 120, 290, 240, ['@2', '@1'])
    p.text('Given to', given, 66, 344, 463, 22, 15, fill='@4')
    p.name(66, 370, 463, 104, name, '@script', '@1')
    p.text('What for', LINES, 66, 492, 463, 104, 16, lh=1.6)
    p.foot(82, 664, 431)
    return p


TEMPLATES = [
    ready(note('#1f4e79 #e2725b #2b3440 #66707c #fffef8 #dce9f3', ('caveat', 'kalam', 'caveat'),
               'A little note to say well done,', 62, 'flower-daisy', ['#e2725b', '#f2b632', '#5f8f4e'],
               'pattern-dots'),
          'pinned-note', 'Pinned Note', 'Service', 'handwritten note paper tape blue friendly thanks volunteer',
          THANKS),
    ready(note('#7a3e65 #6aa84f #37293a #746579 #fffdfa #f4e3ee', ('marker', 'quicksand', 'reenie'),
               'With a big smile, for', 76, 'flower-tulip', ['#d5629a', '#5f8f4e'], 'pattern-leaves'),
          'desk-letter', 'Desk Letter', 'Service', 'handwritten note paper tape pink green teacher student friendly'),
    ready(whiteboard('#1b2a4a #d6322f #222a38 #626b7a #ffffff #dfe5ec', ('marker', 'kalam', 'marker'),
                     'Today\'s brightest idea came from', 44, ('#d6322f', '#1f74c9', '#2f9e55')),
          'whiteboard', 'Whiteboard', 'Academic', 'whiteboard marker ideas workshop startup brainstorm teaching'),
    ready(fine_pen('#3b3355 #b08d3e #2b2740 #6a647e #fffdf8 #efeaf4', ('poiret', 'josefin', 'poiret'),
                   'Presented with admiration to', 46, 'corner-deco-fan'),
          'thin-lines', 'Thin Lines', 'Elegant', 'art deco thin fine lines gold violet twenties upright'),
    ready(fine_pen('#16403b #b88746 #1d2b29 #5e6e6a #fcfdf9 #e4eeea', ('italiana', 'tenor', 'alexbrush'),
                   'Presented with admiration to', 72, 'corner-deco-sun'),
          'sunrise-deco', 'Sunrise Deco', 'Elegant', 'art deco sun fine lines green copper twenties upright'),
]
