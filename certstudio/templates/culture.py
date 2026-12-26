"""
certstudio/templates/culture.py — fests, music, dance, drama, film and fine arts (UPG-802).
"""
from ._page import LINES, WHAT, Page, ready


def party(colours, fonts, ribbon, given, look):
    """Bunting and falling paper, the heading on a ribbon."""
    p = Page('landscape', colours, fonts)
    if look == 'bunting':
        for x, fx in ((-8, None), (p.cx + 6, 1)):
            p.art('banner-bunting', x, 0, p.cx + 2, ['@1', '@2', '@6'], fx=fx, nm='Bunting')
        top = 74
    else:
        top = 48
        p.confetti(('@1', '@2', '@6'), ((146, 40, 550, 400), (0, 440, 842, 155)), 90)
    p.logo(p.cx, top, 184, al='c')
    p.art(ribbon, p.cx - 270, top + 56, 540, ['@1', '@2'], nm='Ribbon')
    high = 540 * p.doc['items'][-1]['h'] / p.doc['items'][-1]['w']
    p.caps('Title', '{{title}}', p.cx - 190, top + 56, 380, high * (0.8 if ribbon == 'banner-folded' else 1), 22,
           '@head', '#ffffff', ls=40, b=1, one=1)
    y = top + 56 + high
    p.text('Given to', given, 171, y + 8, 500, 20, 13, fill='@4')
    p.name(131, y + 28, 580, 70, 54, '@script', '@1')
    p.text('What for', LINES, 151, y + 104, 540, 70, 14, lh=1.5)
    p.foot(64, 458, 714)
    return p


def stage(colours, fonts, sign, given):
    """Curtains drawn aside, and light on the name."""
    p = Page('landscape', colours, fonts, bg='@5')
    p.path('Light', 'M421 0L150 430H692Z', '@6', o=0.55)
    for side, nm in ((0, 'Left curtain'), (1, 'Right curtain')):
        def x(v, turn=side):
            return p.w - v if turn else v
        p.path(nm, f'M{x(0)} 0H{x(236)}C{x(226)} 150 {x(150)} 270 {x(66)} 318L{x(60)} 336C{x(76)} 352 {x(86)} 392 '
                   f'{x(88)} 428H{x(0)}Z', '@1')
        for n, (a, b) in enumerate(((186, 46), (136, 34), (86, 20), (38, 8))):
            p.path(f'{nm}, fold {n + 1}', f'M{x(a)} 0C{x(a - 8)} 130 {x(a * 0.62)} 262 {x(b)} 322', None,
                   stroke='#000000', sw=5, o=0.16)
        p.path(f'{nm}, tie', f'M{x(0)} 312C{x(30)} 330 {x(48)} 330 {x(68)} 314L{x(64)} 338C{x(44)} 352 {x(24)} 350 '
                             f'{x(0)} 336Z', '@2')
    p.path('Pelmet', 'M0 0H842V20C812 44 772 44 742 22C712 44 672 44 642 22C612 44 572 44 542 22C512 44 472 44 442 22'
                     'C412 44 372 44 342 22C312 44 272 44 242 22C212 44 172 44 142 22C112 44 72 44 42 22C28 32 14 36 '
                     '0 36Z', '@1')
    p.logo(p.cx, 56, 172, al='c')
    p.text('Title', '{{title}}', 236, 110, 370, 80, 33, '@head', '@1', b=1, lh=1.05)
    p.text('Given to', given, 236, 196, 370, 18, 13, fill='@4')
    p.name(196, 218, 450, 70, 52, '@script', '@3')
    p.art(sign, p.cx - 17, 292, 34, ['@1', '@2'], nm='Sign')
    p.text('What for', LINES, 176, 334, 490, 72, 14, lh=1.5)
    p.rect('Stage', 0, 428, p.w, 7, '@2')
    p.foot(60, 464, 722)
    return p


def staff(colours, fonts, sign, given):
    """Five lines of music sweep over the page, with a few notes on them."""
    p = Page('landscape', colours, fonts)

    def on(t, line):
        return tuple(sum(v * k for v, k in zip(at, ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)))
                     for at in ((300, 460, 600, 850), (78 + 11 * line, 122 + 11 * line, 11 * line, 34 + 11 * line)))
    for n in range(5):
        y = 11 * n
        p.path(f'Staff line {n + 1}', f'M300 {78 + y}C460 {122 + y} 600 {y} 850 {34 + y}', None, stroke='@2', sw=1.2)
    for n, (t, line) in enumerate(((0.3, 3), (0.46, 2.5), (0.62, 3), (0.76, 2), (0.9, 3))):
        x, y = on(t, line)
        p.path(f'Note {n + 1}', f'M{x:.1f} {y:.1f}a8.5 6.2 -20 1 1 -3 -5.6L{x - 3:.1f} {y - 40:.1f}L{x + 14:.1f} '
                                f'{y - 32:.1f}V{y - 23:.1f}L{x:.1f} {y - 30:.1f}Z', '@1')
    p.logo(56, 48, 180)
    p.text('Title', '{{title}}', 56, 142, 600, 50, 36, '@head', '@1', 'l', one=1)
    p.text('Given to', given, 56, 200, 560, 18, 13, fill='@4', al='l')
    p.name(56, 222, 640, 72, 56, '@script', '@3', 'l')
    p.rule(56, 304, 730, '@2', 1)
    p.text('What for', WHAT, 56, 318, 590, 70, 14.5, al='l', va='t', lh=1.55)
    p.art(sign, 700, 322, 84, ['@1', '@2'], nm='Instrument')
    p.foot(56, 456, 730)
    return p


def ticket(colours, fonts, sign, given, stub):
    """An admission ticket: the stub on the right keeps the code."""
    p = Page('landscape', colours, fonts, bg='@1')
    p.pattern('pattern-dots', 0, 0, p.w, p.h, 20, ['@2'], o=0.25)
    # the ticket, with a bite out of its long sides where the stub begins
    p.path('Ticket', 'M52 40H622A20 20 0 0 0 662 40H790a14 14 0 0 1 14 14V541a14 14 0 0 1 -14 14H662A20 20 0 0 0 622 '
                     '555'
                     'H52a14 14 0 0 1 -14 -14V54a14 14 0 0 1 14 -14Z', '@5')
    p.add('line', 'Tear line', 642 - 215, 297.5 - 2, 430, 4, stroke='@4', sw=1.4, dash='dot', r=90)
    p.logo(72, 66, 170)
    p.art(sign, 540, 60, 62, ['@1', '@2'], nm='Sign')
    p.caps('Title', '{{title}}', 72, 136, 530, 46, 31, '@head', '@1', 'l', ls=20, b=1, one=1)
    p.text('Given to', given, 72, 190, 500, 18, 13, fill='@4', al='l')
    p.name(72, 212, 524, 72, 46, '@head', '@3', 'l', b=1)
    p.rule(72, 294, 530, '@2', 2)
    p.text('What for', LINES, 72, 308, 530, 74, 14, al='l', va='t', lh=1.5)
    p.signs(66, 440, 546, al='l')
    p.caps('Stub words', stub, 723 - 190, 220, 380, 44, 34, '@head', '@1', ls=60, b=1, r=90, one=1)
    p.code(690, 440)
    return p


def painted(colours, fonts, strokes, sign, given):
    """Free strokes of a wide brush."""
    p = Page('landscape', colours, fonts)
    for nm, x, y, w, h, c, turn in strokes:
        p.shape('Brush stroke', nm, x, y, w, h, c, r=turn)
    p.art(sign, 672, 60, 100, ['#ffffff', '@6'], nm='Sign')
    p.logo(56, 46, 184)
    p.text('Title', '{{title}}', 56, 122, 490, 48, 34, '@head', '@1', 'l', b=1, one=1)
    p.text('Given to', given, 56, 178, 500, 18, 13, fill='@4', al='l')
    p.name(56, 200, 510, 74, 56, '@script', '@3', 'l')
    p.shape('Underline', 'brush-line', 56, 278, 260, 12, '@2')
    p.text('What for', WHAT, 56, 306, 540, 72, 14.5, al='l', va='t', lh=1.55)
    p.foot(56, 456, 730)
    return p


def reel(colours, fonts, sign, given, dark):
    """Two strips of film, the words on the frame between them."""
    p = Page('landscape', colours, fonts, bg='@5')
    for y in (0, 413 if dark else 402):
        p.rect('Film', 0, y, p.w, 44, '#15161a')
        for n in range(24):
            p.rect('Hole', 11 + 35 * n, y + 13, 18, 18, '@5', rad=4)
    ink = '@1' if not dark else '@2'
    p.art(sign, 58, 78, 92, [ink, '@2'], nm='Sign')
    p.logo(786, 74, 180, 'logo-light' if dark else 'logo', 'r')
    p.caps('Title', '{{title}}', 176, 130, 610, 44, 34, '@head', ink, 'r', ls=30, b=1, one=1)
    p.text('Given to', given, 286, 180, 500, 18, 13, fill='@4', al='r')
    p.name(146, 202, 640, 74, 52, '@head', '@3', 'r')
    p.rect('Dash', 706, 284, 80, 4, '@2')
    p.text('What for', WHAT, 236, 300, 550, 72, 14.5, al='r', va='t', lh=1.55)
    if dark:
        p.plate_foot(56, 474, 730, band=True, paper='#f7f4ee')
    else:
        p.foot(56, 470, 730)
    return p


SPLASHES = (('brush1', 586, -40, 420, 170, '@1', -8), ('brush2', 620, 80, 330, 100, '@2', -8),
            ('brush3', 690, 186, 230, 60, '@6', -8))
SWEEPS = (('blob2', 606, -90, 380, 330, '@1', 0), ('blob5', 742, 170, 190, 170, '@2', 20),
          ('brush-circle', 594, 176, 104, 104, '@6', 0))

TEMPLATES = [
    ready(party('#6d28d9 #f59e0b #2a1748 #6b5f80 #fffdfa #ec4899', ('poppins', 'noto', 'greatvibes'), 'banner-folded',
                'With loud cheers for', 'bunting'),
          'bunting-day', 'Bunting Day', 'Culture', 'fest bunting ribbon party freshers purple celebration'),
    ready(party('#0f766e #f97316 #15302d #5b706d #fffefa #fbbf24', ('montserrat', 'noto', 'dancing'), 'banner-tails',
                'With loud cheers for', 'confetti'),
          'paper-rain', 'Paper Rain', 'Culture', 'fest confetti ribbon party teal orange celebration annual day'),
    ready(party('#be123c #2563eb #33131c #7b6068 #fffdfd #fbbf24', ('playfair', 'noto', 'greatvibes'), 'banner-wave',
                'With warm wishes to', 'bunting'),
          'fair-ground', 'Fair Ground', 'Culture', 'fair carnival food stall bunting red blue fun'),
    ready(stage('#8b1525 #e0a93b #2d1216 #77605e #fffaf1 #fbe7b8', ('playfair', 'noto', 'greatvibes'), 'icon-masks',
                'The spotlight is on'),
          'curtain-call', 'Curtain Call', 'Culture', 'drama theatre stage play curtain red skit mime'),
    ready(stage('#3b1a6e #d6a63d #21123c #6b607f #fdfbff #ebe0fb', ('cinzel', 'noto', 'dancing'), 'icon-stage-mic',
                'The spotlight is on'),
          'open-stage', 'Open Stage', 'Culture', 'stage talent show singing standup poetry curtain purple'),
    ready(staff('#1e3a5f #c2703d #18283c #5e6b7c #fffdf8 #e9eef5', ('playfair', 'noto', 'greatvibes'), 'icon-violin',
                'Presented with joy to'),
          'evening-raga', 'Evening Raga', 'Culture', 'music classical violin notes blue concert singing'),
    ready(staff('#7a1f5c #e8833a #35132a #7a6070 #fffaf7 #fbe5dc', ('poppins', 'noto', 'dancing'), 'icon-guitar',
                'Presented with joy to'),
          'live-band', 'Live Band', 'Culture', 'music band guitar notes concert battle of bands pink'),
    ready(ticket('#b3261e #f2b134 #2b1614 #6f5c57 #fff8e7 #fbe3b0', ('condensed', 'noto', 'dancing'), 'icon-ticket',
                 'Presented to', 'Admit one star'),
          'admit-one', 'Admit One', 'Culture', 'ticket show event fest red retro concert'),
    ready(ticket('#173f5f #3caea3 #13283a #55697a #fbfdfd #d5eeeb', ('jetbrains', 'noto', 'dancing'), 'icon-question',
                 'Presented to', 'Quiz night'),
          'quiz-ticket', 'Quiz Ticket', 'Culture', 'quiz ticket trivia night debate blue teal'),
    ready(painted('#d1345b #f2a541 #321720 #7a606a #fffdfb #3d9fae', ('poppins', 'noto', 'dancing'), SPLASHES,
                  'icon-palette', 'Presented with joy to'),
          'wet-paint', 'Wet Paint', 'Culture', 'painting art drawing brush colours pink fine arts'),
    ready(painted('#2a6f6b #ef8354 #17312f #5d716f #fffefa #f5d76e', ('montserrat', 'noto', 'greatvibes'), SWEEPS,
                  'icon-pottery', 'Presented with joy to'),
          'studio-shapes', 'Studio Shapes', 'Culture', 'art craft pottery handicraft shapes teal orange exhibition'),
    ready(reel('#1c1c1f #c0392b #232327 #6a6a70 #fdfcf8 #ece7da', ('condensed', 'noto', 'dancing'), 'icon-camera',
               'Presented to', False),
          'film-roll', 'Film Roll', 'Culture', 'film photography camera cinema strip short film'),
    ready(reel('#f4efe2 #e0b04a #fbf8ef #b8b0a0 #26262b #3a3a41', ('playfair', 'noto', 'dancing'), 'icon-film',
               'Presented to', True),
          'late-show', 'Late Show', 'Culture', 'film cinema movie dark gold short film festival'),
]
