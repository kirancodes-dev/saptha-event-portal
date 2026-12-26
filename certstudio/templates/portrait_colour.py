"""
certstudio/templates/portrait_colour.py — upright certificates in strong colours: modern, technical, sports,
science, service and photo pages (UPG-802).
"""
import math

from ._page import LINES, THANKS, WHAT, WINNERS, Page, fade, ready
from .floral import PICTURE

FOOT = (45, 716, 505)


def _wave(y, deep, w=595):
    """A closed area with one soft wave as its lower edge."""
    return (f'M{w} 0H0V{y}C{w * 0.22} {y + deep} {w * 0.38} {y + deep} {w * 0.55} {y}'
            f'C{w * 0.7} {y - deep * 0.8} {w * 0.86} {y - deep * 0.7} {w} {y + deep * 0.5}Z')


def wave(colours, fonts, icon, given):
    """A wave of three tones at the head carries the logo and the title."""
    p = Page('portrait', colours, fonts)
    p.path('Wave, light', _wave(282, 62), '@6')
    p.path('Wave, accent', _wave(262, 58), '@2')
    p.path('Wave', _wave(240, 54), '@1')
    p.logo(45, 48, 190, 'logo-light')
    p.art(icon, 470, 44, 80, ['@5', '@2'], nm='Drawing')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 45, 114, 440, 100, 38, '@head', '@5', 'l', b=1, lh=1.2)
    p.text('Given to', given, 45, 352, 440, 20, 14.5, fill='@4', al='l')
    p.name(45, 378, 505, 96, 62, '@script', '@3', 'l')
    p.rect('Dash', 45, 490, 70, 4, '@2')
    p.text('What for', LINES, 45, 512, 505, 90, 15.5, al='l', va='t', lh=1.6)
    p.foot(*FOOT)
    return p


def spine(colours, fonts, pattern, size, given):
    """The title stands on its side in a coloured spine."""
    p = Page('portrait', colours, fonts)
    p.rect('Spine', 0, 0, 142, 676, '@1')
    p.pattern(pattern, 0, 0, 142, 676, size, ['@2'], o=0.35)
    p.rect('Edge of the spine', 142, 0, 5, 676, '@2')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 71 - 300, 338 - 52, 600, 104, 39, '@head', '@5', b=1, lh=1.15,
           r=-90)
    p.logo(550, 52, 190, al='r')
    p.text('Given to', given, 188, 206, 362, 20, 14.5, fill='@4', al='l')
    p.name(188, 234, 362, 104, 50, '@head', '@3', 'l')
    p.rect('Dash', 188, 356, 70, 4, '@2')
    p.text('What for', WHAT, 188, 380, 362, 130, 16, al='l', va='t', lh=1.65)
    p.foot(*FOOT)
    return p


def bigword(colours, fonts, given, dots):
    """The title in letters as large as the page allows, a few shapes, much white."""
    p = Page('portrait', colours, fonts)
    p.shape('Large round', 'ellipse', 404, -96, 290, 290, '@2')
    p.shape('Small round', 'ellipse', 372, 146, 58, 58, '@1')
    p.pattern(dots, 476, 204, 74, 52, 17, ['@1'], o=0.55)
    p.logo(45, 48, 180)
    p.text('Title', '{{title_first}}', 45, 250, 505, 88, 76, '@head', '@1', 'l', b=1, one=1)
    p.text('Title, second line', '[{{title_rest}}]', 45, 330, 505, 50, 38, '@head', '@3', 'l', one=1)
    p.text('Given to', given, 45, 414, 440, 20, 14.5, fill='@4', al='l')
    p.name(45, 440, 505, 88, 50, '@head', '@1', 'l')
    p.text('What for', LINES, 45, 552, 505, 88, 15.5, al='l', va='t', lh=1.6)
    p.rect('Thick line', 45, 676, 505, 5, '@1')
    p.foot(*FOOT)
    return p


def slope(colours, fonts, given, icon, side='r'):
    """The upper part of the page falls away in two slanting colours."""
    p = Page('portrait', colours, fonts)
    p.path('Slope, accent', 'M0 0H595V210L0 372Z', '@2')
    p.path('Slope', 'M0 0H595V190L0 340Z', '@1')
    p.logo(45, 48, 190, 'logo-light')
    p.art(icon, 438, 40, 104, ['@5', '@2'], nm='Drawing')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 45, 126, 400, 104, 38, '@head', '@5', 'l', b=1, lh=1.2)
    p.text('Given to', given, 45, 388, 505, 20, 14.5, fill='@4', al='r')
    p.name(75, 412, 475, 94, 56, '@script', '@1', 'r')
    p.rect('Dash', 480, 518, 70, 4, '@2')
    p.text('What for', LINES, 75, 540, 475, 90, 15.5, al='r', va='t', lh=1.6)
    p.foot(*FOOT, side)
    return p


def night(colours, fonts, drawing, long, given):
    """A dark screen edged with a drawing of light, plain paper for the signatures."""
    p = Page('portrait', colours, fonts, bg='@5')
    p.rect('Screen', 0, 0, p.w, 700, fade('@5', '@6', 60))
    p.art(drawing, p.cx - long / 2, 350 - long * 0.36, long, ['@2', '@1'], h=long * 0.72, nm='Drawing', r=90,
          o=0.75)
    p.logo(p.cx, 116, 216, 'logo-light', 'c')
    p.caps('Title', '{{title}}', 75, 222, 445, 46, 25, '@head', '@1', ls=40, b=1, one=1)
    p.rect('Line of light', p.cx - 70, 276, 140, 3, fade('@1', '@2', 0))
    p.text('Given to', given, 97, 306, 401, 20, 14, fill='@4')
    p.name(65, 338, 465, 84, 50, '@head', '@3')
    p.text('What for', LINES, 87, 460, 421, 84, 15, lh=1.55)
    p.plate_foot(*FOOT, band=True, edge='@1')
    return p


def card(colours, fonts, pattern, size, given, badge, tones):
    """A white card on patterned paper, a badge over its upper edge."""
    p = Page('portrait', colours, fonts, bg='@1')
    p.pattern(pattern, 0, 0, p.w, p.h, size, ['@2'], o=0.5)
    p.rect('Card', 36, 92, 523, 714, '@5', rad=16)
    p.shape('Round plate', 'ellipse', p.cx - 62, 32, 124, 124, '@5', stroke='@2', sw=3)
    p.art(badge, p.cx - 37, 57, 74, tones, nm='Badge')
    p.logo(p.cx, 178, 196, al='c')
    p.text('Title', '{{title}}', 66, 246, 463, 50, 32, '@head', '@1', b=1, one=1)
    p.text('Given to', given, 97, 310, 401, 20, 14, fill='@4')
    p.name(66, 338, 463, 94, 56, '@script', '@3')
    p.rule(p.cx - 45, 448, 90, '@2', 2.4)
    p.text('What for', LINES, 77, 472, 441, 84, 15, lh=1.55)
    p.rule(62, 660, 471, '@6', 1.6)
    p.foot(56, 684, 483)
    return p


def picture(colours, fonts, shape, given, head=230):
    """A place for a photo in the middle of the head, half in the colour, half on the paper."""
    p = Page('portrait', colours, fonts)
    p.rect('Head', 0, 0, p.w, head, '@1')
    p.rect('Head, lower edge', 0, head, p.w, 5, '@2')
    p.logo(p.cx, 42, 200, 'logo-light', 'c')
    x, y, w = p.cx - 95, 126, 190
    p.shape('Picture frame', shape, x - 8, y - 8, w + 16, w + 16, '@5', stroke='@2', sw=3)
    p.shape(PICTURE, shape, x, y, w, w, '@6')
    p.logo(p.cx, y + 48, 70, 'crest', 'c')
    p.text('Given to', given, 97, 344, 401, 20, 14, fill='@4')
    p.name(57, 368, 481, 88, 50, '@head', '@3')
    p.text('Title', '{{title}}', 57, 470, 481, 40, 25, '@head', '@1', b=1, one=1)
    p.text('What for', LINES, 77, 524, 441, 84, 15, lh=1.55)
    p.rule(45, 688, 505, '@6', 1.6)
    p.foot(*FOOT)
    return p


def belt(colours, fonts, given, icons):
    """The name stands white in a broad belt of colour across the page."""
    p = Page('portrait', colours, fonts)
    p.logo(p.cx, 56, 210, al='c')
    p.text('Title', '{{title_first}}', 57, 136, 481, 70, 56, '@head', '@1', b=1, one=1)
    p.caps('Title, second line', '[{{title_rest}}]', 77, 206, 441, 26, 16, '@head', '@4', ls=240)
    p.rect('Belt', 0, 262, p.w, 176, '@1')
    p.rect('Belt, upper edge', 0, 254, p.w, 4, '@2')
    p.rect('Belt, lower edge', 0, 442, p.w, 4, '@2')
    p.text('Given to', given, 97, 280, 401, 20, 14, fill='@5')
    p.name(45, 306, 505, 106, 64, '@script', '@5')
    p.text('What for', LINES, 77, 470, 441, 84, 15.5, lh=1.55)
    for n, icon in enumerate(icons):
        p.art(icon, p.cx - 118 + 90 * n, 590, 56, ['@1', '@2'], nm=f'Drawing {n + 1}')
    p.foot(*FOOT)
    return p


def _ridge(points, foot):
    return f'M{points[0][0]} {foot}' + ''.join(f'L{x} {y}' for x, y in points) + f'L{points[-1][0]} {foot}Z'


def hike(colours, fonts, sky, far, birds, given):
    """Hills and a sun between the words and the signature row."""
    p = Page('portrait', colours, fonts)
    p.rect('Sky', 0, 0, p.w, 684, sky)
    p.shape('Sun', 'ellipse', 392, 470, 92, 92, '@2')
    p.path('Hills, far', _ridge([(0, 590), (90, 536), (170, 588), (270, 512), (360, 596), (470, 544), (595, 604)], 684),
           far[0])
    p.path('Hills', _ridge([(0, 640), (120, 580), (230, 642), (340, 588), (470, 650), (595, 598)], 684), far[1])
    p.path('Hills, near', 'M0 660C120 612 210 676 330 652S500 628 595 660V684H0Z', '@1')
    for x, h in ((40, 44), (68, 58), (98, 40), (512, 46), (542, 60)):
        p.path('Tree', f'M{x} {672 - h}L{x + 13} 676H{x - 13}Z', '@1')
    if birds:
        for x, y in ((452, 446), (484, 462), (500, 438), (120, 488)):
            p.path('Bird', f'M{x} {y}q7 -8 13 0q6 -8 13 0', None, stroke='@1', sw=1.6)
    else:
        p.art('icon-tent', 416, 598, 46, ['@5', '@2'], nm='Tent')
    p.rect('Paper', 0, 684, p.w, 158, '@5')
    p.logo(p.cx, 50, 204, al='c')
    p.text('Title', '{{title}}', 57, 124, 481, 52, 35, '@head', '@1', b=1, one=1)
    p.text('Given to', given, 97, 192, 401, 20, 14, fill='@4')
    p.name(57, 218, 481, 94, 60, '@script', '@3')
    p.text('What for', LINES, 77, 332, 441, 84, 15, lh=1.55)
    p.foot(*FOOT)
    return p


def poster(colours, fonts, piece, tones, wide, heading, given):
    """Rays run out from a large drawing, as on a match-day poster."""
    p = Page('portrait', colours, fonts)
    p.rect('Field', 0, 0, p.w, 330, '@1')
    mid = (p.cx, 196)
    rays = ''
    for n in range(0, 24, 2):
        a, b = math.radians(15 * n), math.radians(15 * n + 15)
        rays += f'M{mid[0]} {mid[1]}L{mid[0] + 640 * math.cos(a):.1f} {mid[1] + 640 * math.sin(a):.1f}' \
                f'L{mid[0] + 640 * math.cos(b):.1f} {mid[1] + 640 * math.sin(b):.1f}Z'
    p.path('Rays', rays, '@5', o=0.09)
    p.path('Paper', 'M0 330L595 286V842H0Z', '@5')
    p.path('Stripe', 'M0 330L595 286V298L0 342Z', '@2')
    p.logo(45, 40, 160, 'logo-light')
    p.art(piece, p.cx - wide / 2, 88, wide, tones, nm='Drawing')
    p.text('Heading', heading, 57, 358, 481, 66, 52, '@head', '@1', b=1, one=1)
    p.caps('Title', '{{title}}', 77, 424, 441, 20, 12.5, fill='@4', ls=200)
    p.text('Given to', given, 97, 464, 401, 20, 14, fill='@4')
    p.name(57, 488, 481, 86, 50, '@head', '@3')
    p.text('What for', LINES, 77, 592, 441, 78, 14.5, lh=1.5)
    p.foot(*FOOT)
    return p


# A label goes away with its fact, and the empty line under them too.
FACTS = ''.join(f'[{label}\n**{{{{{field}}}}}**\n]\n' for label, field in (
    ('Event', 'event'), ('Date', 'date'), ('Department', 'department'), ('Hours', 'hours'), ('Place', 'venue'))).strip()


def facts(colours, fonts, given, kind, seal):
    """The words at the right, the facts of the event as a list in a tinted column."""
    p = Page('portrait', colours, fonts)
    p.rect('Upper edge', 0, 0, p.w, 12, '@1')
    p.logo(45, 52, 200)
    p.caps('Kind', kind, 330, 64, 220, 22, 11, fill='@4', al='r', ls=160)
    p.text('Title', '{{title}}', 45, 140, 505, 54, 38, '@head', '@1', 'l', b=1, one=1)
    p.rule(45, 210, 505, '@2', 2)
    p.rect('Column', 45, 236, 164, 420, '@6')
    p.text('Facts', FACTS, 61, 254, 132, 390, 12, fill='@3', al='l', va='t', lh=1.42)
    p.text('Given to', given, 240, 250, 310, 20, 14.5, fill='@4', al='l')
    p.name(240, 278, 310, 96, 42, '@head', '@3', 'l')
    p.rect('Dash', 240, 392, 60, 4, '@2')
    p.text('What for', WHAT, 240, 416, 310, 160, 16, al='l', va='t', lh=1.65)
    p.art(seal, 240, 572, 78, ['@1', '@2'], nm='Seal')
    p.foot(*FOOT)
    return p


def tiles(colours, fonts, icons, given):
    """A head of coloured tiles with drawings of the subject."""
    p = Page('portrait', colours, fonts)
    side = p.w / 5
    fills = ('@1', '@6', '@2', '@6', '@1', '@6', '@2', '@6', '@1', '@6')
    for n, (icon, fill) in enumerate(zip(icons, fills)):
        x, y = n % 5 * side, n // 5 * side
        p.rect(f'Tile {n + 1}', x, y, side + 0.3, side + 0.3, fill)
        p.art(icon, x + side / 2 - 31, y + side / 2 - 31, 62,
              {'@1': ['@5', '@2'], '@2': ['@1', '@5'], '@6': ['@1', '@2']}[fill], nm=f'Drawing {n + 1}')
    y = 2 * side
    p.logo(45, y + 34, 190)
    p.text('Title', '{{title}}', 45, y + 98, 505, 52, 38, '@head', '@1', 'l', b=1, one=1)
    p.text('Given to', given, 45, y + 164, 440, 20, 14.5, fill='@4', al='l')
    p.name(45, y + 190, 505, 88, 52, '@head', '@3', 'l')
    p.text('What for', LINES, 45, y + 298, 505, 88, 15.5, al='l', va='t', lh=1.6)
    p.rule(45, 688, 505, '@2', 1.6)
    p.foot(*FOOT)
    return p


def thanks(colours, fonts, words, art, tones, given):
    """A large handwritten word of thanks on a coloured sheet with a torn-off corner."""
    p = Page('portrait', colours, fonts)
    p.path('Sheet', 'M0 0H595V300L470 400H0Z', '@1')
    p.path('Folded corner', 'M595 300L470 400V300Z', '@2')
    p.logo(45, 48, 190, 'logo-light')
    p.art(art, 440, 44, 96, tones, nm='Drawing')
    p.text('Heading', words, 45, 150, 470, 160, 80, '@script', '@5', 'l', lh=1.05)
    p.caps('Title', '{{title}}', 45, 332, 400, 22, 12.5, fill='@5', al='l', ls=180)
    p.text('Given to', given, 45, 430, 440, 20, 14.5, fill='@4', al='l')
    p.name(45, 454, 505, 86, 48, '@head', '@3', 'l')
    p.text('What for', LINES, 45, 560, 505, 88, 15.5, al='l', va='t', lh=1.6)
    p.foot(*FOOT)
    return p


SCIENCE = 'icon-atom icon-flask icon-microscope icon-dna icon-telescope icon-magnet icon-planet icon-test-tubes ' \
          'icon-molecule icon-bulb'
TECH = ('icon-laptop icon-chip icon-robot icon-cloud icon-code icon-wifi icon-gear icon-database icon-terminal '
        'icon-drone')
ARTS = ('icon-guitar icon-palette icon-masks icon-camera icon-dancer icon-music icon-film icon-tabla icon-brush '
        'icon-pottery')
TEMPLATES = [
    ready(wave('#14508c #35b6c4 #17293b #5b6b7c #ffffff #dcf1f5', ('montserrat', 'noto', 'dancing'), 'icon-bulb',
               'Presented to'),
          'blue-wave', 'Blue Wave', 'Modern', 'portrait upright wave blue teal modern clean idea bulb'),
    ready(wave('#6a2c91 #f0a03c #2b1838 #705f7c #ffffff #f3e6fa', ('poppins', 'noto', 'greatvibes'), 'icon-masks',
               'Presented to'),
          'violet-wave', 'Violet Wave', 'Modern', 'portrait upright wave violet orange modern drama culture masks'),
    ready(wave('#0f6b4f #f2c14b #16302a #58706a #ffffff #dff3ea', ('playfair', 'noto', 'dancing'), 'icon-leaf',
               'Presented to'),
          'green-wave', 'Green Wave', 'Modern', 'portrait upright wave green yellow environment leaf nature'),
    ready(spine('#23315f #e39a3a #1c2440 #5f6784 #ffffff #e8ebf7', ('montserrat', 'noto', 'dancing'),
                'pattern-graph', 26, 'This certificate is awarded to'),
          'book-spine', 'Book Spine', 'Academic', 'portrait upright side title vertical blue graph library'),
    ready(spine('#0c5f63 #f0b04a #14302f #56706f #ffffff #def1f0', ('condensed', 'noto', 'dancing'),
                'pattern-hexagons', 34, 'This certificate is awarded to'),
          'teal-spine', 'Teal Spine', 'Science', 'portrait upright side title vertical teal chemistry hexagon'),
    ready(bigword('#1f3fd1 #ffb400 #161d3a #5b6283 #ffffff #e6eaff', ('poppins', 'noto', 'dancing'), 'Awarded to',
                  'pattern-dots'),
          'first-word', 'First Word', 'Bold', 'portrait upright large title blue yellow bold modern'),
    ready(bigword('#b3261e #1f2a44 #1f1a1a #6d6060 #fffdfb #fbe7e4', ('montserrat', 'noto', 'dancing'), 'Awarded to',
                  'pattern-plus'),
          'red-letter-day', 'Red Letter Day', 'Bold', 'portrait upright large title red navy bold modern'),
    ready(slope('#1d2f52 #f0803c #1b2438 #5e677b #ffffff #e8ecf5', ('montserrat', 'noto', 'dancing'), 'Presented to',
                'icon-briefcase'),
          'steep-slope', 'Steep Slope', 'Modern',
          'portrait upright diagonal navy orange business corporate management'),
    ready(slope('#7a1f3d #e9b44c #32141f #735f67 #fffdfb #f8e6ec', ('poppins', 'noto', 'greatvibes'), 'Presented to',
                'icon-megaphone'),
          'loud-and-clear', 'Loud and Clear', 'Bold', 'portrait upright diagonal maroon gold debate speech elocution'),
    ready(night('#4fd1e8 #7c6bff #f1f6ff #a9b8d6 #0b1226 #18224a', ('montserrat', 'noto', 'dancing'), 'bg-network', 780,
                'This certificate is awarded to'),
          'night-shift', 'Night Shift', 'Tech', 'portrait upright dark blue network hackathon coding ai data'),
    ready(night('#7ee787 #2ea98c #eefaf0 #a3bfae #0c1a16 #143028', ('jetbrains', 'noto', 'dancing'), 'bg-circuit', 920,
                'This certificate is awarded to'),
          'green-screen', 'Green Screen', 'Tech',
          'portrait upright dark green circuit electronics coding cyber security'),
    ready(card('#2456a6 #7fb2ff #1a2a44 #5c6a82 #ffffff #e6effd', ('poppins', 'noto', 'dancing'), 'pattern-triangles',
               40, 'Presented to', 'icon-cap', ['@1', '#f0a63a']),
          'blue-card', 'Blue Card', 'Academic', 'portrait upright card triangle pattern blue graduation school'),
    ready(card('#a8431f #f3b562 #3a2118 #77625a #fffdf9 #fbeadd', ('playfair', 'noto', 'dancing'), 'pattern-leaves',
               38, 'Presented to', 'icon-sapling', ['@1', '#4f8a52']),
          'autumn-card', 'Autumn Card', 'Service', 'portrait upright card leaves orange plant green club'),
    ready(card('#5b2a86 #c79bf0 #2a1a3c #6d607c #ffffff #f1e8fb', ('montserrat', 'noto', 'greatvibes'),
               'pattern-notes', 44, 'Presented to', 'icon-music', ['@1', '#f0a63a']),
          'song-card', 'Song Card', 'Culture', 'portrait upright card music notes violet singing band'),
    ready(picture('#1c3d6e #eaa63a #1b283c #5f6b7e #ffffff #e8eff9', ('poppins', 'noto', 'dancing'), 'ellipse',
                  'This certificate is awarded to'),
          'proud-picture', 'Proud Picture', 'Awards', 'portrait upright photo picture student of the year circle blue'),
    ready(picture('#1f5b45 #d8a83e #1a2e26 #5d7068 #fffefb #e4f1ea', ('playfair', 'noto', 'dancing'), 'rounded',
                  'This certificate is awarded to'),
          'green-portrait', 'Green Portrait', 'Awards', 'portrait upright photo picture square green employee month'),
    ready(belt('#0e4f79 #f2a93b #17293a #5a6b7b #ffffff #e0eff8', ('montserrat', 'noto', 'dancing'),
               'This certificate is awarded to', ('icon-presentation', 'icon-people', 'icon-certificate')),
          'blue-belt', 'Blue Belt', 'Academic', 'portrait upright band name workshop fdp training seminar blue'),
    ready(belt('#8b1e3f #e7b24a #31151f #735e66 #fffdfb #f9e6ec', ('playfair', 'noto', 'greatvibes'),
               'This certificate is awarded to', ('icon-dancer', 'icon-veena', 'icon-lamp')),
          'red-carpet', 'Red Carpet', 'Culture', 'portrait upright band name dance music classical maroon'),
    ready(belt('#1e6b3c #f4b942 #18301f #5a705f #ffffff #e2f3e7', ('condensed', 'noto', 'dancing'),
               'This certificate is awarded to', ('icon-football', 'icon-cricket', 'icon-basketball')),
          'match-day', 'Match Day', 'Sports', 'portrait upright band name sports football cricket basketball green'),
    ready(hike('#1f4e56 #f2a65a #1c3136 #566d71 #ffffff #e6f1f2', ('montserrat', 'noto', 'dancing'),
               fade('#fdfefe', '#d9ecef'), ('#a9c3c9', '#5f8d92'), False, 'Presented to'),
          'hill-walk', 'Hill Walk', 'Service', 'portrait upright mountains trek camp nss ncc nature sunrise'),
    ready(hike('#4a2f55 #ff9e6d #2c1f35 #6d5f75 #ffffff #f7ebf0', ('playfair', 'noto', 'greatvibes'),
               fade('#fffdfc', '#fde3d3'), ('#dcb8c0', '#9a7391'), True, 'Presented to'),
          'evening-hills', 'Evening Hills', 'Elegant', 'portrait upright mountains evening sunset violet orange trip'),
    ready(poster('#12356b #ffc53d #17233a #5c6880 #ffffff #e6edf9', ('condensed', 'noto', 'dancing'), 'trophy-cup',
                 ['@2', '@3'], 128, '{{position}}', 'Awarded to'),
          'final-whistle', 'Final Whistle', 'Sports', 'portrait upright trophy rays winner sports blue yellow poster',
          WINNERS),
    ready(poster('#a01c2c #ffcf56 #2f1519 #725c60 #fffdfb #fae6e8', ('montserrat', 'noto', 'dancing'), 'trophy-star',
                 ['@2', '@3'], 110, 'Star performer', 'Awarded to'),
          'star-performer', 'Star Performer', 'Awards', 'portrait upright star rays red performer talent poster',
          'merit special_mention participation'),
    ready(facts('#21476b #e08e2b #1c2b3a #5d6c7a #ffffff #e9f0f7', ('montserrat', 'noto', 'dancing'),
                'This certificate is awarded to', 'Workshop record', 'seal-star'),
          'workshop-record', 'Workshop Record', 'Academic', 'portrait upright facts hours workshop fdp training record',
          'completion participation'),
    ready(facts('#2b5d3f #c99a35 #1d2f25 #5d7065 #fffefb #e8f2ea', ('tinos', 'tinos', 'dancing'),
                'This certificate is awarded to', 'Service record', 'seal-laurel'),
          'service-record', 'Service Record', 'Service', 'portrait upright facts hours nss internship service record',
          'extension volunteer completion'),
    ready(tiles('#1b4b8f #ffb547 #182842 #5a6a83 #ffffff #e4eefb', ('poppins', 'noto', 'dancing'), SCIENCE.split(),
                'Awarded to'),
          'science-tiles', 'Science Tiles', 'Science', 'portrait upright science exhibition icons blue school lab'),
    ready(tiles('#3a2a8c #41d3bd #1e1a3c #625d82 #ffffff #eae7fb', ('montserrat', 'noto', 'dancing'), TECH.split(),
                'Awarded to'),
          'tech-tiles', 'Tech Tiles', 'Tech', 'portrait upright technology icons violet hackathon expo robotics'),
    ready(tiles('#93264f #f6b93b #35172a #755e6a #fffdfb #fbe6ee', ('poppins', 'noto', 'dancing'), ARTS.split(),
                'Awarded to'),
          'arts-tiles', 'Arts Tiles', 'Culture', 'portrait upright arts icons music dance painting film fest'),
    ready(thanks('#0f5d6b #f2a541 #15303a #577079 #ffffff #dff1f4', ('montserrat', 'noto', 'dancing'),
                 'Thank\nyou', 'icon-heart-hand', ['@5', '@2'], 'With warm thanks to'),
          'folded-thanks', 'Folded Thanks', 'Service', 'portrait upright thank you volunteer guest teal heart', THANKS),
    ready(thanks('#7d2a5a #f5b14c #311528 #745d6b #fffdfb #f9e5f0', ('playfair', 'noto', 'greatvibes'),
                 'With our\nthanks', 'icon-namaste', ['@5', '@2'], 'Presented with respect to'),
          'with-our-thanks', 'With Our Thanks', 'Service', 'portrait upright thank you guest speaker judge namaste',
          THANKS),
]
