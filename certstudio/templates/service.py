"""
certstudio/templates/service.py — social service, nature, cadets, and thanks to those who helped (UPG-802).
"""
import math

from ._page import LINES, THANKS, Page, fade, ready


def _hills(p):
    p.shape('Sun', 'ellipse', 620, 34, 62, 62, '@2')
    p.path('Far hills', 'M0 142C120 104 220 98 330 122C430 144 520 78 650 100C730 112 790 92 842 98V184H0Z', '@1',
           o=0.35)
    p.path('Middle hills', 'M0 158C90 128 190 126 290 144C400 164 470 120 580 128C680 134 760 146 842 126V184H0Z', '@1',
           o=0.6)
    p.path('Near hills', 'M0 172C140 146 260 152 400 164C540 174 700 150 842 158V184H0Z', '@1')
    for x, y, w in ((396, 104, 44), (440, 116, 34), (540, 98, 50), (704, 96, 46), (748, 108, 36), (300, 116, 32)):
        p.shape('Tree', 'tree', x, y, w, w * 1.25, '@1')


def _city(p):
    p.shape('Sun', 'ellipse', 408, 34, 56, 56, '@2')
    for nm, tone, houses in (
            ('Houses behind', 0.35, ((250, 70, 46), (306, 96, 60), (376, 60, 40), (470, 92, 56), (540, 64, 44),
                                     (596, 104, 52), (660, 74, 60), (734, 98, 48), (790, 66, 52))),
            ('Houses', 1, ((0, 40, 62), (70, 58, 44), (122, 36, 70), (200, 62, 52), (262, 44, 58), (330, 76, 46),
                           (386, 38, 72), (466, 66, 48), (524, 46, 62), (594, 78, 50), (654, 48, 66), (728, 72, 54),
                           (790, 50, 52)))):
        p.path(nm, ''.join(f'M{x} 178V{178 - high}H{x + w}V178Z' for x, high, w in houses), '@1', o=tone)
        if tone == 1:
            panes = ''.join(f'M{x + dx} {184 - high + dy}h6v8h-6Z' for x, high, w in houses
                            for dx in range(9, w - 12, 13) for dy in range(4, high - 18, 15))
            p.path('Windows', panes, '@2')
    p.rect('Street', 0, 178, p.w, 6, '@2')


def _sea(p):
    p.path('Setting sun', 'M571.5 164A62 62 0 1 1 672.5 164Z', '@2')
    for x, y in ((420, 52), (458, 68), (748, 58)):
        p.path('Bird', f'M{x} {y}q8 -9 15 0q7 -9 15 0', None, stroke='@1', sw=1.8)
    for n, (y, tone) in enumerate(((118, 0.3), (136, 0.6), (154, 1))):
        d = f'M{-40 - 30 * n} {y}' + ''.join('q30 -13 60 0t60 0' for _ in range(8)) + 'V184H-120Z'
        p.path(f'Wave {n + 1}', d, '@1', o=tone)


def scene(colours, fonts, picture, given):
    """A small landscape across the head of the page."""
    p = Page('landscape', colours, fonts)
    p.rect('Sky', 0, 0, p.w, 184, fade('@6', '@5'))
    picture(p)
    p.logo(56, 30, 176)
    p.text('Title', '{{title}}', 121, 204, 600, 46, 34, '@head', '@1', b=1, one=1)
    p.text('Given to', given, 171, 252, 500, 18, 13, fill='@4')
    p.name(131, 272, 580, 66, 50, '@script', '@3')
    p.text('What for', LINES, 151, 348, 540, 70, 14, lh=1.5)
    p.foot(56, 464, 730)
    return p


def sash(colours, fonts, badge, badge_colours, motto, given, wide=96):
    """A medal on its broad striped ribbon at the head of the page."""
    p = Page('landscape', colours, fonts)
    # the stripes run from the top edge down to the medal, from both sides
    for n, c in enumerate(('@1', '@2', '@6', '@2', '@1')):
        a, b = 214 + 22 * n, 236 + 22 * n
        p.path(f'Ribbon stripe {2 * n + 1}', f'M{a} 0H{b}L{367 + 21.6 * n + 21.6:.1f} 96H{367 + 21.6 * n:.1f}Z', c)
        p.path(f'Ribbon stripe {2 * n + 2}',
               f'M{842 - a} 0H{842 - b}L{475 - 21.6 * n - 21.6:.1f} 96H{475 - 21.6 * n:.1f}Z',
               c)
    p.art(badge, p.cx - wide / 2, 72, wide, badge_colours, nm='Medal')
    p.logo(46, 40, 156)
    p.text('Motto', motto, 640, 40, 156, 38, 12, fill='@4', al='r', i=1, lh=1.4)
    p.caps('Title', '{{title}}', 121, 198, 600, 44, 31, '@head', '@1', ls=50, b=1, one=1)
    p.text('Given to', given, 171, 244, 500, 18, 13, fill='@4')
    p.name(131, 264, 580, 68, 46, '@head', '@3')
    p.rule(p.cx - 60, 344, 120, '@2', 3)
    p.text('What for', LINES, 151, 354, 540, 72, 14, lh=1.5)
    p.foot(56, 458, 730)
    return p


def symbol(colours, fonts, shape, box, sign, sign_at, heading, given, accent='@2'):
    """One huge symbol at the right, partly off the page, with a sign inside it."""
    p = Page('landscape', colours, fonts)
    x, y, w, h = box
    p.shape('Symbol, outer', shape, x - 24, y - 26, w + 48, h + 48, '@6')
    p.shape('Symbol', shape, x, y, w, h, fade('@1', '@2', 60))
    p.art(sign, *sign_at, ['#ffffff', '@6'], nm='Sign')
    p.logo(56, 48, 184)
    p.text('Heading', heading, 56, 120, 480, 58, 44, '@head', '@1', 'l', b=1, one=1)
    p.caps('Title', '{{title}}', 56, 178, 480, 22, 13, fill=accent, al='l', ls=140, b=1)
    p.text('Given to', given, 56, 214, 460, 18, 13, fill='@4', al='l')
    p.name(56, 236, 464, 68, 46, '@head', '@3', 'l')
    p.text('What for', LINES, 56, 318, 480, 74, 14, al='l', va='t', lh=1.5)
    p.foot(56, 460, 730)
    return p


def letter(colours, fonts, edge, stamp, thanks, size=58):
    """A letter of thanks with its stamp, signed at the foot."""
    p = Page('landscape', colours, fonts)
    if edge == 'stripes':
        for n, colour in enumerate(('@1', '@2')):
            across = ''.join(f'M{24 * k + 12 * n} {y}h12l-7 14h-12Z' for k in range(36) for y in (0, 581))
            down = ''.join(f'M{x} {24 * k + 12 * n}v12l14 7v-12Z' for k in range(25) for x in (0, 828))
            p.path(f'Edge {n + 1}', across + down, colour)
        p.path('Edge corners', 'M0 0h14v14h-14ZM828 0h14v14h-14ZM0 581h14v14h-14ZM828 581h14v14h-14Z', '@1')
    else:
        p.frame((22, 1, '@2', 'round', 14))
        p.strip('edge-vine', 60, 26, 722, 16, ['@1', '@2'])
        p.strip('edge-vine', 60, 553, 722, 16, ['@1', '@2'], fy=1)
    p.shape('Stamp', 'stamp', 700, 44, 84, 98, '@6', stroke='@2', sw=0.8)
    p.art(stamp, 717, 68, 50, ['@1', '@2'], nm='Stamp picture')
    for n, r in enumerate((30, 23)):
        p.shape('Postmark', 'ellipse', 676 - r, 116 - r, 2 * r, 2 * r, None, stroke='@4', sw=1, o=0.55)
    for n in range(3):
        p.path('Postmark lines', f'M556 {106 + 10 * n}q11 -7 22 0t22 0t22 0t22 0', None, stroke='@4', sw=1, o=0.55)
    p.logo(66, 52, 184)
    p.text('Thanks', 'Thank you', 66, 112, 400, 74, size, '@script', '@1', 'l', one=1)
    p.text('Dear', 'Dear', 66, 200, 60, 20, 14, fill='@4', al='l')
    p.name(66, 220, 640, 66, 38, '@head', '@3', 'l')
    p.text('What for', thanks, 66, 300, 660, 96, 15, al='l', va='t', lh=1.65)
    p.text('Title', '{{title}}', 66, 408, 500, 20, 12, fill='@4', al='l', i=1)
    p.foot(60, 456, 722)
    return p


def soundwave(colours, fonts, sign, given, what):
    """A voice drawn as bars, from edge to edge."""
    p = Page('landscape', colours, fonts, bg='@5')
    p.rect('Band', 0, 0, p.w, 150, '@1')
    for n in range(69):
        x = 10.5 + 12 * n
        if abs(x - 421) < 72:
            continue
        high = 14 + 58 * abs(math.sin(n * 0.31) * math.cos(n * 0.83)) + 26 * abs(math.sin(n * 1.7))
        p.rect('Voice', x, 75 - high / 2, 5, high, '@2' if n % 5 else '@6', rad=2.5)
    p.shape('Ring', 'ellipse', p.cx - 60, 15, 120, 120, '@5')
    p.art(sign, p.cx - 38, 37, 76, ['@1', '@2'], nm='Sign')
    p.logo(p.cx, 164, 170, al='c')
    p.text('Title', '{{title}}', 121, 216, 600, 44, 32, '@head', '@1', b=1, one=1)
    p.text('Given to', given, 171, 262, 500, 18, 13, fill='@4')
    p.name(131, 282, 580, 62, 44, '@head', '@3')
    p.text('What for', what, 131, 352, 580, 72, 14, lh=1.5)
    p.foot(56, 462, 730)
    return p


def scorecards(colours, fonts, given):
    """Three judges' cards held up at the right."""
    p = Page('landscape', colours, fonts)
    p.path('Ground', 'M560 0H842V424H500Z', '@6')
    for x, y, c, turn, mark in ((566, 96, '@1', -9, '9'), (742, 104, '@1', 9, '9'), (650, 70, '@2', 0, '10')):
        lean = math.radians(turn)
        p.rect('Handle', x + 34 - 108 * math.sin(lean), y - 12 + 108 * math.cos(lean), 12, 124, '#9a6b3f', rad=5,
               r=turn)
        p.shape('Card', 'rounded', x, y, 80, 100, c, r=turn, stroke='@5', sw=3)
        p.text('Score', mark, x, y + 10, 80, 80, 46, '@head', '#ffffff', b=1, r=turn, one=1)
    p.logo(56, 48, 184)
    p.text('Title', '{{title}}', 56, 118, 470, 86, 36, '@head', '@1', 'l', b=1, lh=1.08)
    p.text('Given to', given, 56, 214, 420, 18, 13, fill='@4', al='l')
    p.name(56, 236, 440, 66, 44, '@head', '@3', 'l')
    p.text('What for', LINES, 56, 318, 440, 74, 14, al='l', va='t', lh=1.5)
    p.rule(0, 424, p.w, '@1', 2)
    p.foot(56, 460, 730)
    return p


NOTE = ('our warm thanks {{phrase}} **{{event}}**[, held on {{date}}]. '
        'Your time, care and hard work made it a day to remember.')
TALK = '{{phrase}} **{{event}}**\n[on the topic “{{topic}}”]\n[organised by the {{department}}][ on {{date}}]'

TEMPLATES = [
    ready(scene('#1f6b45 #f2b632 #1b3326 #5a7164 #fffffc #dff0f7', ('poppins', 'noto', 'dancing'), _hills,
                'With thanks from nature and from us to'),
          'green-hills', 'Green Hills', 'Service', 'environment tree planting nature eco club green hills sunrise'),
    ready(scene('#2b4a78 #f4a53c #1d2b44 #5d6a82 #fffefb #e6eef9', ('montserrat', 'noto', 'dancing'), _city,
                'Presented with thanks to'),
          'our-town', 'Our Town', 'Service', 'city community service social drive clean up town street blue'),
    ready(scene('#12698a #f58b54 #15303d #56707c #fffefc #dff2f6', ('playfair', 'noto', 'greatvibes'), _sea,
                'Presented with thanks to'),
          'sea-breeze', 'Sea Breeze', 'Service', 'beach water sea ocean clean up wave sunset lake'),
    ready(sash('#17305e #c0272d #18223a #5a6377 #ffffff #8fc3e8', ('montserrat', 'noto', 'dancing'), 'shield-star',
               ['@1', '#d9b24a'], 'Discipline, duty\nand unity', 'Awarded with honour to'),
          'parade-ground', 'Parade Ground', 'Service', 'ncc cadet parade camp discipline shield ribbon navy red sky'),
    ready(sash('#2f5233 #c9a227 #1f2f21 #5f6d60 #fffffb #efe6c4', ('condensed', 'noto', 'dancing'), 'shield-chevrons',
               ['@1', '@2'], 'Service before self', 'Awarded with honour to'),
          'camp-ribbon', 'Camp Ribbon', 'Service', 'nss camp special service scout volunteer green gold ribbon'),
    ready(sash('#7a1531 #d8a32b #30121c #735c65 #fffdfa #f6e3c0', ('playfair', 'noto', 'dancing'), 'medal-star',
               ['#d8a32b', '#f3d27a', '@1'], 'For good work,\nwell done', 'Awarded with honour to', 72),
          'roll-of-service', 'Roll of Service', 'Awards', 'service award medal ribbon maroon gold honour long service'),
    ready(symbol('#b3122a #e4405a #32131a #7a5e64 #fffefe #fbe4e7', ('poppins', 'noto', 'dancing'), 'drop',
                 (560, 26, 280, 372), 'icon-heart-hand', (642, 196, 116), 'The gift of life', 'With gratitude to'),
          'gift-of-life', 'Gift of Life', 'Service', 'blood donation camp donor red drop life saver health'),
    ready(symbol('#2c6e49 #74b857 #1c3325 #5b7163 #fffffc #e7f4e2', ('montserrat', 'noto', 'dancing'), 'leaf-round',
                 (560, 44, 300, 340), 'icon-sapling', (642, 156, 112), 'A greener day', 'With thanks to', '@4'),
          'greener-day', 'A Greener Day', 'Service', 'environment plant tree green leaf earth day sustainability'),
    ready(symbol('#7b3fa0 #d65ca0 #2c1a38 #6d5f78 #fffeff #f5e8f7', ('poppins', 'noto', 'dancing'), 'heart',
                 (536, 70, 330, 306), 'icon-people', (640, 150, 122), 'Hand in hand', 'With warm thanks to'),
          'hand-in-hand', 'Hand in Hand', 'Service', 'community women empowerment charity heart social care purple'),
    ready(letter('#1f4e8c #d6403a #1e2a3e #616d80 #fffefa #eaf1fb', ('playfair', 'noto', 'greatvibes'), 'stripes',
                 'icon-dove', NOTE),
          'air-mail', 'Air Mail', 'Service', 'thank you letter post mail volunteer appreciation stamp stripes', THANKS),
    ready(letter('#3f6b52 #b98a4b #26352c #66736a #fffdf6 #eef3e8', ('tinos', 'tinos', 'homemade'), 'vine',
                 'icon-tree', NOTE, 40),
          'garden-letter', 'Garden Letter', 'Elegant',
          'thank you letter volunteer appreciation handwriting leaves green',
          THANKS),
    ready(soundwave('#21264d #f26b5b #1e2136 #61657c #ffffff #f7c9a9', ('poppins', 'noto', 'dancing'),
                    'icon-microphone',
                    'With sincere thanks to our guest', TALK),
          'keynote', 'Keynote', 'Academic', 'speaker resource person guest lecture seminar talk webinar microphone',
          'speaker judge'),
    ready(soundwave('#0f5257 #f4b942 #15302f #5b7071 #fffffc #a6dcd0', ('montserrat', 'noto', 'dancing'),
                    'icon-headphones', 'Presented to', LINES),
          'on-the-air', 'On the Air', 'Culture', 'radio podcast voice singing recording audio teal wave'),
    ready(scorecards('#23395d #e2703a #1d2839 #5f6a7c #ffffff #fdeee4', ('poppins', 'noto', 'dancing'),
                     'With thanks to our judge'),
          'perfect-ten', 'Perfect Ten', 'Service', 'judge jury score cards panel evaluation thanks', 'judge'),
]
