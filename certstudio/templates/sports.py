"""
certstudio/templates/sports.py — sports days, tournaments and fitness: slanted colour, running lanes, medals
and score plates (UPG-802).
"""
from ._page import LINES, PLACES, WHAT, Page, fade, ready


def slant(colours, sign, given):
    """Slanted slabs of colour on the right, a leaning heading in strong narrow letters."""
    p = Page('landscape', colours, ('condensed', 'noto', 'dancing'))
    p.path('Slab 1', 'M596 0H842V424H468Z', '@1')
    p.path('Slab 2', 'M548 0H578L450 424H420Z', '@2')
    p.path('Slab 3', 'M520 0H534L406 424H392Z', '@6')
    p.path('Speed lines', 'M690 0H702L574 424H562ZM760 0H792L664 424H632ZM830 0H842V26L722 424H702Z', '#ffffff', o=0.1)
    p.shape('Sign ring', 'ellipse', 606, 122, 176, 176, None, stroke='#ffffff', sw=2.5)
    p.art(sign, 639, 155, 110, ['#ffffff', '@2'], nm='Sport')
    p.logo(48, 42, 178)
    p.text('Title', '{{title}}', 48, 108, 400, 82, 38, '@head', '@1', 'l', b=1, i=1, lh=1.02, case='upper')
    p.text('Given to', given, 48, 202, 360, 18, 13, fill='@4', al='l')
    p.name(48, 222, 372, 72, 40, '@head', '@3', 'l', b=1)
    p.rect('Dash', 48, 302, 70, 5, '@2')
    p.text('What for', LINES, 48, 318, 340, 84, 13.5, al='l', va='t', lh=1.45)
    p.foot(48, 456, 746)
    return p


def track(colours, fonts, given, sign):
    """The lanes of a running track bend round the corner."""
    p = Page('landscape', colours, fonts)
    for n in range(7):                              # seven lane lines, each a quarter of an oval
        r = 150 + 30 * n
        p.path(f'Lane {n + 1}', f'M{p.w - r} 0C{p.w - r} {r * 0.56:.0f} {p.w - r * 0.56:.0f} {r} {p.w} {r}',
               None, stroke='@2' if n in (0, 6) else '@6', sw=3 if n in (0, 6) else 2)
    p.path('Infield', 'M692 0C692 84 758 150 842 150V0Z', '@1')
    p.art(sign, 744, 22, 68, ['#ffffff', '@2'], nm='Sport')
    p.logo(56, 48, 184)
    p.caps('Title', '{{title}}', 56, 126, 470, 46, 34, '@head', '@1', 'l', ls=20, b=1, one=1)
    p.text('Given to', given, 56, 184, 430, 18, 13, fill='@4', al='l')
    p.name(56, 206, 500, 78, 46, '@head', '@3', 'l', b=1)
    p.rect('Start line', 56, 296, 480, 4, fade('@2', '@1', 0))
    p.text('What for', WHAT, 56, 312, 560, 70, 15, al='l', va='t', lh=1.5)
    p.foot(56, 452, 730)
    p.rect('Track edge', 0, p.h - 16, p.w, 16, '@1')
    p.rule(0, p.h - 21, p.w, '@2', 2)
    return p


def score(colours, fonts, badge, badge_colours, place, given):
    """For places: a score plate in the middle with the place itself, large."""
    p = Page('landscape', colours, fonts, bg='@5')
    p.path('Left wedge', f'M0 0H210L96 {p.h}H0Z', '@1')
    p.path('Right wedge', f'M{p.w} 0H{p.w - 96}L{p.w - 210} {p.h}H{p.w}Z', '@1')
    p.path('Left line', f'M216 0H224L110 {p.h}H102Z', '@2')
    p.path('Right line', f'M{p.w - 90} 0H{p.w - 82}L{p.w - 196} {p.h}H{p.w - 204}Z', '@2')
    p.logo(452, 32, 168, al='c')
    p.art(badge, 60, 64, 108, badge_colours, nm='Medal')
    p.caps('Place', place, 212, 84, 480, 64, 50, '@head', '@1', ls=20, b=1, one=1)
    p.caps('Title', '{{title}}', 212, 148, 480, 20, 13, fill='@4', ls=260)
    p.text('Given to', given, 212, 184, 480, 18, 13, fill='@4')
    p.name(217, 204, 470, 74, 46, '@head', '@3', b=1)
    p.rule(362, 288, 180, '@2', 3)
    p.text('What for', LINES, 202, 300, 480, 72, 14, lh=1.5)
    p.plate_foot(60, 446, 722, paper='#ffffff', edge='@2', rad=4)
    return p


def league(colours, fonts, signs, given):
    """A row of small sports signs over a strong band: for sports days with many games."""
    p = Page('landscape', colours, fonts)
    p.rect('Band', 0, 0, p.w, 128, '@1')
    p.path('Band edge', 'M0 128H842V140L0 156Z', '@2')
    p.logo(56, 42, 184, 'logo-light')
    for n, sign in enumerate(signs):
        p.art(sign, 786 - 58 * (len(signs) - n) + 12, 43, 42, ['#ffffff', '@2'], nm='Sport')
    p.text('Title', '{{title}}', 121, 176, 600, 48, 36, '@head', '@1', b=1, i=1, case='upper', one=1)
    p.text('Given to', given, 171, 230, 500, 18, 13, fill='@4')
    p.name(111, 252, 620, 70, 48, '@head', '@3', b=1)
    p.text('What for', LINES, 151, 334, 540, 72, 14, lh=1.5)
    p.foot(56, 452, 730)
    return p


GAMES = ('icon-cricket', 'icon-football', 'icon-volleyball', 'icon-badminton', 'icon-basketball', 'icon-kabaddi')
MIND = ('icon-chess', 'icon-carrom', 'icon-tabletennis', 'icon-puzzle')

TEMPLATES = [
    ready(slant('#b91c1c #fbbf24 #2a1111 #75605f #ffffff #f3d9d6', 'icon-football', 'Presented to'),
          'kick-off', 'Kick Off', 'Sports', 'football soccer red yellow slanted tournament match'),
    ready(slant('#0b3d91 #f97316 #0f1c38 #58657f #ffffff #d6e2f7', 'icon-cricket', 'Presented to'),
          'boundary', 'Boundary', 'Sports', 'cricket blue orange slanted tournament match league'),
    ready(slant('#14532d #facc15 #11261a #56695d #ffffff #d7ecdc', 'icon-badminton', 'Presented to'),
          'smash', 'Smash', 'Sports', 'badminton tennis green yellow slanted tournament'),
    ready(track('#9f2d20 #f2a541 #2c1713 #74605a #fffdfa #efd3c8', ('condensed', 'noto', 'dancing'), 'Presented to',
                'icon-runner'),
          'inside-lane', 'Inside Lane', 'Sports', 'running athletics track marathon sports day red'),
    ready(track('#0369a1 #14b8a6 #0f2536 #56707f #fbfeff #cfe8f3', ('montserrat', 'noto', 'dancing'), 'Presented to',
                'icon-swimmer'),
          'eight-lanes', 'Eight Lanes', 'Sports', 'swimming pool cycling marathon blue teal athletics'),
    ready(score('#1e293b #d9a520 #18202e #5d6675 #ffffff #e6eaf0', ('condensed', 'noto', 'dancing'), 'medal-star',
                [], '{{position}}', 'Presented to'),
          'podium-plate', 'Podium Plate', 'Sports', 'winner first second third place medal gold dark', PLACES),
    ready(score('#7f1d1d #f4b740 #2b1212 #755f5f #ffffff #f6e3e0', ('montserrat', 'noto', 'dancing'), 'trophy-cup', [],
                '{{position}}', 'Presented to'),
          'trophy-plate', 'Trophy Plate', 'Sports', 'winner champion cup place red gold final', PLACES),
    ready(league('#1f2937 #f59e0b #1b222e #5f6875 #ffffff #e5e7eb', ('condensed', 'noto', 'dancing'), GAMES,
                 'Presented to'),
          'games-day', 'Games Day', 'Sports', 'sports day games many cricket football volleyball league'),
    ready(league('#3730a3 #34d399 #1d1b45 #62618a #ffffff #e0e2fb', ('montserrat', 'noto', 'dancing'), MIND,
                 'Presented to'),
          'indoor-league', 'Indoor League', 'Sports', 'indoor games chess carrom table tennis puzzle quiz purple'),
]
