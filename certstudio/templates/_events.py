"""
certstudio/templates/_events.py — from one line of a table to the certificate of one event (UPG-824).

The tables are in event_sports.py, event_culture.py … A line says what one
template looks like, and a heading the shelf's topic for the lines under it:

  # Racket games
  table-tennis | took part | slant headline Modern 3 | TEAL
  table-tennis: Champion | won | podium formal Classic 4 | FLAME

The first word is the picture (artwork/event_pictures.json), whose name is the
event's, and after ':' comes what tells this template from the event's others.
Then who gets it (WHO), and the look: the arrangement (_landscapes.py and
_portraits.py), the way its words are set, the style, which of the style's fonts
and, when it is the arrangement's mirror image, the word 'turned'. Last the
colours: main, accent, paper and second accent.
"""
import re

from .. import library
from . import _portraits  # noqa: F401  (puts the upright pages among the arrangements)
from ._landscapes import LANDSCAPES, PORTRAITS
from ._page import PLACES, THANKS, ready
from ._scene import SHELF_STYLE, Scene

_COLOURS = '''
CRIMSON #781731 #c08a37 #fff9eb #b8383f / TEAL #134c45 #c69542 #fffaef #147565 / PLUM #502353 #b87c42 #fff6f0 #974a7c
RUST #872d25 #cf8b32 #fff9e9 #e76f45 / INDIGO #152d57 #b98937 #fffbf0 #138382 / WINE #512037 #b77635 #fff5eb #af456a
DUSK #2e294b #d38a54 #fffbf3 #805489 / LAGOON #133f52 #b0752f #fff9ec #c54834 / MOSS #1c3e3d #b06b36 #fdf8ec #4e8670
BRICK #701d11 #c28e29 #fff8e3 #e4511f / HARBOUR #143247 #ca852f #f9f6ee #05877d / MULBERRY #482442 #b27d36 #fffaf3 #973152
COBALT #071d50 #155bf0 #f8fcff #35c3ec / PINE #102f33 #09836b #f6fcfa #3bd6ae / VIOLET #211750 #7642da #fcf9ff #b58df4
OCEAN #102142 #0b7598 #f0fcfd #00b6cc / STEEL #14294b #2064ad #f4fbff #54d6bd / MAGENTA #2c194f #9c3974 #fff8fc #f7866a
IRIS #1d2844 #404ddc #fafbff #7bb3fd / REEF #103841 #007c8b #f6fffd #46c0a2 / INK #131742 #5246c9 #f8f9ff #25bfad
AMBER #162441 #d6531d #fffbf4 #ffb932 / GLACIER #173452 #18778a #f3fbfe #4fd4df / SKY #192b44 #006eb5 #f5fcff #4ab6fb
FLAME #0b1c37 #e34b12 #ffffff #ff8935 / HONEY #122942 #ba7b17 #fffbf3 #ffc05b / GRASS #083c3a #028365 #fbfff4 #aad639
SCARLET #162747 #cd3042 #fffbfa #ff7c60 / ROYAL #192052 #364ac8 #f8faff #58c1ec / SUNSET #231b35 #e0571a #fffaf4 #fdae38
BRONZE #162739 #9b762b #fffbf1 #ccaa63 / ROSE #481736 #bb2547 #fff9f6 #f38260 / MINT #172e45 #047881 #f7fffd #1bceaf
AZURE #062953 #0076b3 #f4fcff #34cbe2 / TORCH #0a2647 #c83717 #fffaee #fcc13b / GRAPE #311450 #7937c4 #fcfaff #f06476
FOREST #163a24 #a8792c #fbfaf0 #3f8f4f / OLIVE #37401c #a9742a #fbf9ec #7f9a3c / LEAF #12402a #2f8a3e #f9fef4 #f0a92c
SAFFRON #6a2a10 #cf7414 #fffaf0 #1f7a45 / TRICOLOUR #10386b #d9701a #fffdf8 #1a8045 / KARNATAKA #8f1420 #c98d0c #fffaeb #d8342a
NOEL #7c1a22 #b98a35 #fdf9f0 #1f6e46 / CRESCENT #0d4a40 #b58a34 #f9fbf3 #1c8f74 / GULAL #4b1660 #d02c74 #fffaf6 #f2a22c
CORAL #3a2140 #d64f4a #fff9f5 #f7a87b / BLOSSOM #5b1f45 #c0447e #fff8fa #f2a0ad / LAVENDER #35285c #7d5fc0 #faf8ff #e58fb2
DENIM #1c3557 #4a78b5 #f7faff #e08a3c / SLATE #26323f #4f6f86 #f8fafb #d98341 / GRAPHITE #23262d #6b7280 #fafafa #e2574c
COCOA #4a2a1c #a8703a #fdf8f1 #c9603f / CLAY #6b2c1e #b56a3a #fdf6ef #5d8272 / SAND #4a3b28 #a57c3f #fcf8ef #3f7f86
TURMERIC #5d3208 #c07c10 #fffaea #b83a2c / PEACOCK #0c3a55 #0b8a86 #f8fdfb #d99a2b / SEA #0d3b4f #1488a6 #f5fcfe #f2a154
CHERRY #5c0f24 #c22f45 #fffafa #d9a441 / NAVY #14233f #a9812f #fbfaf5 #3d6ea8 / GOLD #3b2c10 #a37a1e #fffcf2 #7b2f2f
ELECTRIC #14104a #3b3fe4 #f8f9ff #ec4899 / LIME #143028 #3e8e2f #fafff5 #b6d43a / BERRY #3d1140 #9a2a8a #fff9fe #f2a33a
'''
COLOURS = dict(row.strip().split(' ', 1) for row in _COLOURS.replace('\n', '/').split('/') if row.strip())

TOOK, WON, EXCELLED = 'This certificate is presented to', 'This certificate is proudly presented to', 'This certificate is awarded to'
JOINED = 'participation completion extension'
# Who a template is for: the line before the name, the kinds of certificate (services_certificates.TYPES)
# and what its picture in the gallery says
WHO = {
    'took part': (TOOK, f'{JOINED} {THANKS}', {'phrase': 'for participating in'}),
    'learnt': (TOOK, f'completion participation extension {THANKS}', {'title': 'Certificate of Completion', 'phrase': 'for successfully completing'}),
    'won': (WON, f'{PLACES} merit special_mention', {'title': 'Certificate of Merit', 'phrase': 'for securing the first place in'}),
    'excelled': (EXCELLED, f'merit special_mention {PLACES}', {'title': 'Certificate of Merit', 'phrase': 'for meritorious performance in'}),
    'served': (TOOK, f'extension participation completion {THANKS}', {'title': 'Certificate of Service', 'phrase': 'for service in'}),
    'helped': (WON, f'{THANKS} {JOINED}', {'title': 'Certificate of Appreciation', 'phrase': 'for volunteering at'}),
    'spoke': (WON, f'speaker judge organiser coordinator volunteer {JOINED}', {'title': 'Certificate of Appreciation', 'phrase': 'for sharing knowledge at'}),
    'judged': (WON, f'judge speaker coordinator organiser volunteer {JOINED}', {'title': 'Certificate of Appreciation', 'phrase': 'for serving as a judge at'}),
    'organised': (WON, f'organiser coordinator volunteer judge speaker {JOINED}', {'title': 'Certificate of Appreciation', 'phrase': 'for organising'}),
}
HOST = {'Sports': 'Department of Physical Education', 'Culture': 'Cultural Committee', 'Technology': 'Department of Computer Science',
        'Academics': 'Internal Quality Cell', 'Business': 'School of Management', 'Service': 'NSS Unit', 'Festivals': 'Student Council',
        'Awards': 'Department of Student Affairs'}
# An award or a word of thanks is no event itself: what its picture in the gallery says instead
HONOURS = {'Winners': {'event': 'Annual Fest'}, 'Excellence': {'phrase': 'for receiving the honour of'}, 'Thanks': {'event': 'Annual Fest'}}
THANKED = {'mentor': 'for mentoring the teams of', 'sponsor': 'for supporting', 'best-volunteer': 'for outstanding service at'}

# Other words people type for the same thing
ALSO = {'capture-the-flag': 'ctf', 'cycling': 'cyclothon cycling', 'just-a-minute': 'jam', 'Writing and books': 'literary',
        'artificial-intelligence': 'generative genai llm chatgpt', 'prompt-battle': 'generative genai llm chatgpt',
        'fashion-design': 'show', 'mehndi-hand': 'mehendi', 'marathon': 'run running',
        'esports': 'gaming zone', 'mobile-gaming': 'zone'}


def slug(words):
    return re.sub(r'[^a-z0-9]+', '-', words.lower().replace('×', 'x').replace("'", '').replace('’', '')).strip('-')


def scene(picture, event, who, look, colours):
    """The page a line of a table asks for, and its style."""
    name, voice, style, n, *turned = look.split()
    shape, arrangement = ('landscape', LANDSCAPES[name]) if name in LANDSCAPES else ('portrait', PORTRAITS[name])
    if style not in arrangement['styles'] or voice not in arrangement['voices'] or (turned and not arrangement['turns']):
        raise ValueError(f'{picture}: {name} has no such look: {look}')
    page = Scene(shape, COLOURS[colours], style, int(n), picture, event, WHO[who][0], bool(turned))
    page.voice = voice
    arrangement['draw'](page)
    return page


def made(shelf, table):
    """The templates of a table: one shelf of the gallery, with its topics."""
    out, topic = [], ''
    for line in table.strip().splitlines():
        if line.startswith('#'):
            topic = line.strip('# ')
            continue
        first, who, look, colours = (part.strip() for part in line.split('|'))
        subject, _, other = (part.strip() for part in first.partition(':'))
        about = library.event_picture(f'event-{subject}') or library.piece(f'event-{subject}')
        event = about['n']
        page = scene(about['id'], event, who, look, colours)
        name = f'{event}: {other}' if other else event
        words = ' '.join(dict.fromkeys(f"{name.lower()} {about['k']} {topic.lower()} {shelf.lower()} "
                                      f"{ALSO.get(subject, '')} {ALSO.get(topic, '')}".replace(':', '').split()))
        style = look.split()[2]
        template = ready(page, f'event-{slug(name)}', name, shelf, words, WHO[who][1])
        show = dict(WHO[who][2], event=event, department=HOST[shelf])
        if shelf == 'Awards':
            show.update(HONOURS.get(topic, {}), **({'phrase': THANKED[subject]} if subject in THANKED else {}))
        out.append(dict(template, topic=topic, style=SHELF_STYLE.get(style, style), show=show))
    return out
