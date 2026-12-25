"""
certstudio/templates/luxury.py — dark paper, gold and art-deco certificates for awards (UPG-802).
"""
from ._page import LINES, WHAT, WINNERS, Page, fade, metal, ready

# On dark paper the fifth colour is the paper itself, the third the light words
NOIR = '#d9b45b #b98a2f #f6efdd #b7ab90 #14120f #2a241a'
MIDNIGHT = '#d8b65f #a77f2c #f3efe2 #a9b1c6 #0d1730 #1a2747'
EMERALD = '#dcbc6a #a98434 #f4f0df #a9c0b2 #0b2f26 #15463a'
BURGUNDY = '#dfb96c #b0863a #f8eedd #cfb0b0 #3a0d18 #561827'
AUBERGINE = '#e0c07a #b3893f #f5eddf #bdaecb #22123a #362055'
GRAPHITE = '#dfe4ea #94a3b8 #f3f5f7 #a5afbd #1c2128 #2d343e'
IVORY_DECO = '#1d1a16 #b08d3e #26221c #6d6555 #fbf7ec #efe6cf'


def gilt(p, light='#fbf0c4', a=20):
    return metal('@1', '@2', light, a)


def deco(colours, fonts, fan, given, name=44):
    """Art deco: fans in the corners, stepped lines, capitals."""
    p = Page('landscape', colours, fonts)
    dark = p.doc['theme']['c'][2] > '#8'
    p.frame((26, 1, '@2'), (32, 2.6, '@2', 'step', 16), (40, 0.7, '@2', 'step', 16))
    for x, y, fx, fy in ((44, 44, 0, 0), (p.w - 144, 44, 1, 0)):
        p.art(fan, x, y, 100, ['@2', '@2'], fx=fx, fy=fy, nm='Corner fan')
    p.logo(p.cx, 62, 184, 'logo-light' if dark else 'logo', 'c')
    p.caps('Title', '{{title}}', 141, 126, 560, 42, 27, '@head', '@1', ls=160)
    p.art('divider-deco', p.cx - 90, 172, 180, ['@2', '@2'])
    p.text('Given to', given, 171, 204, 500, 18, 12.5, fill='@4')
    p.name(121, 226, 600, 66, name, '@head', '@3')
    p.text('What for', LINES, 151, 300, 540, 70, 13.5, lh=1.5)
    if dark:
        p.plate_foot(78, 424, 686, edge='@1', rad=0)
    else:
        p.foot(78, 440, 686)
    return p


def velvet(colours, fonts, centre, given, kind='{{title}}', wide=110):
    """Dark paper with a fine gold frame, a gold emblem and a flowing name."""
    p = Page('landscape', colours, fonts, bg={'g': 'radial', 's': [[0, '@6'], [1, '@5']]})
    p.frame((22, 1.6, gilt(p)), (28, 0.5, '@1'))
    p.logo(56, 52, 180, 'logo-light')
    p.art(centre, p.w - 60 - wide, 48, wide, ['@5', '@1'] if 'crown' in centre else ['@1', '@5'], nm='Emblem')
    p.caps('Title', kind, 56, 130, 560, 40, 28, '@head', gilt(p), 'l', ls=70)
    p.text('Given to', given, 56, 190, 500, 18, 13, fill='@4', al='l')
    p.name(56, 214, 640, 78, 62, '@script', gilt(p), 'l')
    p.rule(56, 306, 730, '@1', 0.7)
    p.text('What for', WHAT, 56, 322, 620, 70, 14.5, al='l', va='t', lh=1.55)
    p.plate_foot(56, 434, 730, 'r', edge='@1')
    return p


def starry(colours, fonts, trophy, heading, sub, given):
    """An evening of awards: a night of stars, a trophy and gold letters."""
    p = Page('landscape', colours, fonts, bg=fade('@5', '@6', 90))
    p.stars('@1', [(40, 32, 160, 50), (120, 20, 602, 400), (0, 420, 842, 175)])
    p.path('Light', 'M421 -40L250 330H592Z', fade('@6', '@5'))
    p.art(trophy, p.cx - 45, 34, 90, ['@1', '@5'] if trophy != 'trophy-laurel' else ['@1', '@2'], nm='Trophy')
    p.logo(44, 40, 150, 'logo-light')
    p.caps('Title', heading, 121, 140, 600, 54, 44, '@head', gilt(p), ls=180, b=1)
    p.caps('Heading line two', sub, 171, 194, 500, 18, 12, fill='@3', ls=320)
    p.text('Given to', given, 171, 226, 500, 18, 12.5, fill='@4')
    p.name(101, 248, 640, 72, 56, '@script', '@3')
    p.text('What for', LINES, 151, 326, 540, 72, 14, lh=1.5)
    p.plate_foot(56, 456, 730, band=True, edge=gilt(p, a=0))
    return p


def goldedge(colours, fonts, given, art):
    """A dark half with the title, an ivory half with the person: a book of honour."""
    p = Page('landscape', colours, fonts, bg='#fbf8f0')
    p.rect('Dark side', 0, 0, 300, p.h, '@5')
    p.rect('Gold edge', 300, 0, 5, p.h, gilt(p, a=90))
    p.art('guilloche-sun', -110, 330, 380, ['@1'], o=0.28)
    p.logo(42, 48, 176, 'logo-light')
    p.art(art, 42, 134, 64, ['@5', '@1'] if 'crown' in art else ['@1', '@5'], nm='Emblem')
    p.text('Title', '{{title}}', 42, 218, 236, 96, 30, '@head', gilt(p), 'l', va='t', lh=1.2)
    p.text('Given to', given, 344, 84, 450, 18, 13, fill='#6b6455', al='l')
    p.name(344, 108, 450, 76, 52, '@script', '#1d1a16', 'l')
    p.rule(344, 198, 450, '@2', 0.8)
    p.text('What for', WHAT, 344, 216, 454, 110, 15, fill='#2a261f', al='l', va='t', lh=1.6)
    p.text('Issued on', '[Issued on {{issued_on}}]', 344, 372, 440, 14, 9.5, fill='#6b6455', al='l')
    p.foot(338, 454, 460, 'r', gap=14, code={'fg': '#1d1a16', 'bg': '#fbf8f0', 'c': '#6b6455'},
           c='#1d1a16', c2='#6b6455', line='#8b8371')
    return p


def medallion(colours, fonts, medal, word, given):
    """A large medal at the left of a dark page, for one place each."""
    p = Page('landscape', colours, fonts, bg='@5')
    p.art('bg-arc-side', 0, 0, p.w, ['@6', '@1'], h=p.h)
    p.art(medal, 36, 176, 144, nm='Medal')
    left, wide = 286, 508
    p.logo(left, 46, 180, 'logo-light')
    p.caps('Title', word, left, 118, wide, 50, 38, '@head', '@1', 'l', ls=60, b=1)
    p.text('Certificate', '{{title}}', left, 168, wide, 20, 14, fill='@4', al='l')
    p.text('Given to', given, left, 204, wide, 18, 12.5, fill='@4', al='l')
    p.name(left, 224, wide, 66, 44, '@head', '@3', 'l')
    p.text('What for', WHAT, left, 304, wide - 10, 72, 14, al='l', va='t', lh=1.5)
    p.plate_foot(left + 6, 436, wide - 12, 'r', gap=14)
    return p


TEMPLATES = [
    ready(deco(NOIR, ('cinzel', 'montserrat', 'greatvibes'), 'corner-deco-fan', 'Presented with honour to'),
          'jazz-age', 'Jazz Age', 'Elegant', 'art deco black gold twenties gala evening'),
    ready(deco(IVORY_DECO, ('cinzel', 'montserrat', 'greatvibes'), 'corner-deco-steps', 'Presented with honour to'),
          'ivory-fan', 'Ivory Fan', 'Elegant', 'art deco ivory gold fan gala'),
    ready(deco(EMERALD, ('playfair', 'montserrat', 'greatvibes'), 'corner-deco-sun', 'Presented with honour to', 46),
          'emerald-hall', 'Emerald Hall', 'Elegant', 'art deco green gold sunburst'),
    ready(velvet(MIDNIGHT, ('cinzel', 'noto', 'greatvibes'), 'laurel-classic', 'With great pleasure presented to'),
          'midnight-gold', 'Midnight Gold', 'Awards', 'dark navy gold laurel luxury'),
    ready(velvet(BURGUNDY, ('playfair', 'noto', 'greatvibes'), 'badge-crown', 'With great pleasure presented to'),
          'velvet-crown', 'Velvet Crown', 'Awards', 'dark red gold crown royal luxury'),
    ready(velvet(AUBERGINE, ('playfair', 'montserrat', 'dancing'), 'seal-star', 'With great pleasure presented to'),
          'violet-night', 'Violet Night', 'Awards', 'dark purple gold star luxury'),
    ready(starry(NOIR, ('cinzel', 'montserrat', 'greatvibes'), 'trophy-cup', 'Winner', '{{title}}',
                 'The award goes to'),
          'gala-winner', 'Gala Winner', 'Awards', 'winner first prize trophy stars black gold night', 'winner'),
    ready(starry(MIDNIGHT, ('playfair', 'montserrat', 'greatvibes'), 'trophy-star', 'Star Award', '{{title}}',
                 'With applause for'),
          'star-award', 'Star Award', 'Awards', 'award stars trophy navy gold night best', WINNERS),
    ready(starry(AUBERGINE, ('cinzel', 'poppins', 'dancing'), 'trophy-laurel', 'Excellence', '{{title}}',
                 'In honour of'),
          'hall-of-fame', 'Hall of Fame', 'Awards', 'excellence award purple gold night trophy', WINNERS),
    ready(goldedge(NOIR, ('playfair', 'tinos', 'greatvibes'), 'This honour is given to', 'seal-laurel'),
          'book-of-honour', 'Book of Honour', 'Elegant', 'black gold ivory two sides honour'),
    ready(goldedge(EMERALD, ('cinzel', 'noto', 'dancing'), 'This honour is given to', 'seal-star'),
          'green-ledger', 'Green Ledger', 'Elegant', 'green gold ivory two sides honour'),
    ready(goldedge(BURGUNDY, ('playfair', 'noto', 'greatvibes'), 'This honour is given to', 'badge-crown'),
          'claret', 'Claret', 'Elegant', 'red gold ivory two sides honour'),
    ready(medallion(MIDNIGHT, ('montserrat', 'montserrat', 'greatvibes'), 'medal-gold', 'First Place', 'Won by'),
          'gold-medal', 'Gold Medal', 'Awards', 'first place winner gold medal', 'winner'),
    ready(medallion(GRAPHITE, ('montserrat', 'montserrat', 'greatvibes'), 'medal-silver', 'Runner-up', 'Won by'),
          'silver-medal', 'Silver Medal', 'Awards', 'second place runner up silver medal', 'runner_up'),
    ready(medallion('#e2a06b #a8622c #f8efe6 #c3ad9c #2a1b14 #43291d', ('montserrat', 'montserrat', 'greatvibes'),
                    'medal-bronze', 'Third Place', 'Won by'),
          'bronze-medal', 'Bronze Medal', 'Awards', 'third place bronze medal position', 'position'),
]
