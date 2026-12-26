"""
certstudio/templates/poster.py — loud ones: stencil, wood type, neon tubes, street posters, game screens
(UPG-819).
"""
from ..artwork._geo import flip
from ._page import LINES, PLACES, THANKS, WHAT, WINNERS, Page, fade, ready
from .waves import _deeper, gold, layers, swell


def rays(p, x, y, fill, count=18, far=1300, **more):
    """Light beams from one point over the whole page."""
    from math import cos, pi, sin
    d = ''
    for n in range(count):
        a, b = (2 * n * pi / count + k * pi / count for k in (0, 1))
        d += f'M{x} {y}L{x + far * cos(a):.1f} {y + far * sin(a):.1f}L{x + far * cos(b):.1f} {y + far * sin(b):.1f}Z'
    p.path('Rays', d, fill, **more)


def sunburst(colours, fonts, given, name, piece, slots, beam):
    """Rays from behind a great emblem at the left; the words on a clean sheet at the right."""
    p = Page('landscape', colours, fonts, bg='@1')
    rays(p, 150, 250, beam, 20)
    p.path('Sheet', 'M300 0H842V595H252Z', '@5')
    p.path('Edge of the sheet', 'M291 0H303L255 595H243Z', '@2')
    p.art(piece, 48, 118, 190, slots, nm='Emblem')
    left, wide = 326, 470
    p.logo(left, 40, 178)
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', left, 96, wide, 108, 42, '@head', '@1', 'l', va='t', lh=1.12)
    p.text('Given to', given, left, 214, wide, 20, 14, fill='@4', al='l')
    p.name(left, 236, wide, 72, name, '@script', '@3', 'l')
    p.rect('Short bar', left, 314, 96, 5, '@2')
    p.text('What for', WHAT, left, 330, wide, 78, 15, al='l', va='t', lh=1.5)
    p.foot(292, 452, 520)
    return p


def cut(x, y, w, h, c):
    """A plate with its four corners cut off."""
    return (f'M{x + c} {y}H{x + w - c}L{x + w} {y + c}V{y + h - c}L{x + w - c} {y + h}H{x + c}L{x} {y + h - c}'
            f'V{y + c}Z')


def stencil(colours, fonts, given, name, sign, ground):
    """A crate with stencilled letters: hazard stripes at the head, a big sign, a plain plate for the words."""
    p = Page('landscape', colours, fonts, bg='@1')
    p.pattern(ground, 0, 0, p.w, p.h, 44, ['@2'], o=0.14)
    p.strip('edge-stripes', 0, 0, p.w, 26, ['@2', '@1'])
    p.strip('edge-stripes', 0, p.h - 26, p.w, 26, ['@2', '@1'])
    p.path('Plate', cut(40, 48, p.w - 80, p.h - 96, 22), '@5')
    p.logo(70, 72, 182)
    p.art(sign, p.w - 190, 74, 118, ['@1', '@2'], nm='Sign')
    p.text('Title', '{{title_first}}\n[{{title_rest}}]', 70, 128, 560, 106, 45, '@head', '@1', 'l', va='t', lh=1.08,
           case='upper')
    p.text('Given to', given, 70, 244, 500, 18, 13, fill='@4', al='l')
    p.name(70, 262, 700, 66, name, '@script', '@3', 'l', case='upper')
    p.text('What for', WHAT, 70, 338, 690, 66, 15, al='l', va='t', lh=1.5)
    p.foot(60, 432, 720)
    return p


def neon(colours, fonts, given, name, sign):
    """Tubes of light on a brick-dark wall; the signatures on a light sheet at the foot."""
    p = Page('landscape', colours, fonts, bg={'g': 'radial', 's': [[0, '@6'], [1, '@5']]})
    p.rect('Tube', 60, 36, p.w - 120, 380, None, stroke='@1', sw=11, rad=28, o=0.22)
    p.rect('Tube, light', 60, 36, p.w - 120, 380, None, stroke='@1', sw=3, rad=28)
    p.rect('Second tube', 70, 46, p.w - 140, 360, None, stroke='@2', sw=1.4, rad=20)
    p.logo(100, 66, 172, 'logo-light')
    p.art(sign, p.w - 176, 66, 76, ['@2', '@1'], nm='Sign')
    p.text('Title', '{{title_first}}', 100, 116, 642, 78, 58, '@head', '@1')
    p.caps('Title, second line', '[{{title_rest}}]', 100, 196, 642, 24, 17, '@body', '@2', ls=320)
    p.text('Given to', given, 121, 234, 600, 18, 13, fill='@4')
    p.name(100, 254, 642, 68, name, '@script', '@3')
    p.text('What for', LINES, 121, 328, 600, 70, 14, lh=1.45)
    p.plate_foot(56, 464, 730, band=True, edge='@1')
    return p


def fair(colours, fonts, given, name, sign='burst40', divider='divider-star', waves=True):
    """Upright: a round sign like the ones of a fair, with rays behind it, over a rolling foot."""
    p = Page('portrait', colours, fonts)
    w = p.w
    rays(p, p.cx, 190, '@6', 24, 1000)
    p.path('Clean sheet', f'M0 400C150 360 440 360 {w} 400V842H0Z', '@5')
    p.shape('Sign, shade', sign, p.cx - 196, 26, 392, 392, _deeper(p, 0.7))
    p.shape('Sign', sign, p.cx - 190, 26, 380, 380, '@1')
    p.shape('Sign, ring', 'ellipse', p.cx - 152, 64, 304, 304, None, stroke='@2', sw=5)
    p.logo(p.cx, 100, 160, 'logo-light', 'c')
    p.text('Title', '{{title_first}}', p.cx - 138, 148, 276, 74, 45, '@head', '@2', one=1)
    p.caps('Title, second line', '[{{title_rest}}]', p.cx - 128, 226, 256, 28, 18, '@body', '#ffffff', ls=140, b=1,
           one=1)
    p.art(divider, p.cx - 80, 268, 160, ['@2', '@2'])
    p.text('Given to', given, 60, 430, 475, 22, 15.5, fill='@4')
    p.name(50, 454, 495, 90, name, '@script', '@1')
    p.text('What for', LINES, 60, 556, 475, 96, 16, lh=1.5)
    p.foot(50, 676, 495)
    if not waves:
        p.strip('edge-stripes', 0, p.h - 24, w, 24, ['@1', '@2'])
        return p
    layers(p, 'Foot', lambda k: flip(swell(w, (0, 26 + k), (0.4, 46 + k), (0.8, 20 + k), (1, 32 + k)), y=p.h / 2),
           (12, 5, 0), '@2')
    return p


def banner_head(colours, fonts, given, name, trophy, wall):
    """Upright: a wall of colour with giant letters down to the middle, the trophy between two worlds."""
    p = Page('portrait', colours, fonts)
    w = p.w
    p.path('Wall', f'M0 0H{w}V330L{p.cx} 396L0 330Z', fade('@1', _deeper(p, 0.55), 90))
    p.pattern(wall, 0, 0, w, 330, 46, ['#ffffff'], o=0.07)
    p.path('Wall, edge', f'M0 330L{p.cx} 396L{w} 330V340L{p.cx} 406L0 340Z', gold())
    p.logo(p.cx, 42, 190, 'logo-light', 'c')
    p.text('Title', '{{title_first}}', 30, 100, 535, 92, 74, '@head', '#ffffff', case='upper', one=1)
    p.caps('Title, second line', '[{{title_rest}}]', 60, 196, 475, 34, 24, '@head', '@2', ls=160, one=1)
    p.shape('Disc, edge', 'ellipse', p.cx - 78, 262, 156, 156, gold(45))
    p.shape('Disc', 'ellipse', p.cx - 71, 269, 142, 142, '@5')
    p.art(trophy, p.cx - 42, 290, 84, ['@2', '@1'], nm='Trophy')
    p.text('Given to', given, 60, 438, 475, 22, 15, fill='@4')
    p.name(40, 462, 515, 88, name, '@script', '@1')
    p.text('What for', LINES, 60, 564, 475, 96, 16, lh=1.5)
    p.foot(50, 690, 495)
    p.rect('Foot band', 0, p.h - 14, w, 14, '@1')
    return p


TEMPLATES = [
    ready(sunburst('#0f3d73 #f2b01e #1b2740 #55637c #ffffff #e4ecf7', ('righteous', 'worksans', 'righteous'),
                   'Hats off to', 40, 'trophy-star', ['@2', '#ffffff'], '#1d5596'),
          'big-moment', 'Big Moment', 'Bold', 'rays sunburst trophy blue yellow poster retro winner', WINNERS),
    ready(sunburst('#b3261e #ffc53d #3a1715 #7a5a56 #fffdf8 #fbe8dd', ('bungee', 'barlow', 'lobster'),
                   'A big round of applause for', 48, 'medal-star', ['@2', '#ffffff'], '#cf4a2b'),
          'street-champion', 'Street Champion', 'Sports', 'rays sunburst medal red yellow poster street winner',
          PLACES),
    ready(stencil('#2b2f33 #f5b700 #24272a #62676c #fbfaf5 #e8e6dc', ('blackops', 'barlow', 'russo'),
                  'This certificate is handed to', 40, 'badge-gear', 'pattern-diamonds'),
          'heavy-duty', 'Heavy Duty', 'Tech', 'stencil hazard stripes black yellow workshop mechanical build'),
    ready(stencil('#33472b #d8a934 #23301e #5f6b57 #fbfaf0 #e6e9d6', ('staatliches', 'rajdhani', 'staatliches'),
                  'Reported for duty:', 48, 'shield-chevrons', 'pattern-chevrons'),
          'field-camp', 'Field Camp', 'Service', 'stencil ncc camp green yellow cadet duty parade nss', ''),
    ready(neon('#35e0ff #ff4fa3 #ffffff #a9b6d6 #0b0d24 #1c1f4d', ('monoton', 'josefin', 'lobster'),
               'Tonight the lights are on for', 46, 'badge-burst'),
          'neon-club', 'Neon Club', 'Culture', 'neon lights night music dance pink blue club dj'),
    ready(neon('#ffb347 #7af0c3 #fff8ea #c3b9ae #1d1020 #3a1f3d', ('righteous', 'quicksand', 'pacifico'),
               'Tonight the lights are on for', 42, 'badge-crown'),
          'warm-neon', 'Warm Neon', 'Culture', 'neon lights night food fest orange mint cafe open mic'),
    ready(fair('#c6362c #ffd166 #3a1b18 #7a5a55 #fffaf0 #ffe9c2', ('lobster', 'baloo', 'pacifico'),
               'With a big thank you to', 46),
          'summer-fair', 'Summer Fair', 'Culture', 'fair round sign rays red yellow fun fete food stall', THANKS),
    ready(fair('#145c8a #ffd166 #17303f #56707f #f9fdff #d9effa', ('alfaslab', 'comfortaa', 'courgette'),
               'With loud cheers for', 48, 'burst24', 'divider-dots', False),
          'blue-ribbon-fair', 'Blue Ribbon Fair', 'Bold', 'fair round sign rays blue yellow fun science expo'),
    ready(banner_head('#131f3f #e2b23c #1a2340 #5a6480 #ffffff #e6e9f2', ('bebas', 'oswald', 'bebas'),
                      'The title goes to', 60, 'trophy-cup', 'pattern-chevrons'),
          'cup-final', 'Cup Final', 'Sports', 'poster upright trophy tournament league navy gold final',
          PLACES),
    ready(banner_head('#8b1420 #e9b949 #331317 #77565a #fffdfa #f7e3df', ('anton', 'barlow', 'archivoblack'),
                      'The title goes to', 44, 'trophy-laurel', 'pattern-triangles'),
          'title-fight', 'Title Fight', 'Sports', 'poster upright trophy kabaddi wrestling boxing red gold final',
          PLACES),
]
