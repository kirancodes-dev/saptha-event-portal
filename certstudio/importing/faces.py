"""
certstudio/importing/faces.py — which of our fonts stands for a font named in a file.

The same font when we have it (or the organiser added it); else one of the same
kind: a script for a script, a serif for a serif. The first of a row that exists
is used.
"""
import re
from typing import Dict, Tuple

import certificate_pdf as base

from ..fonts import NAMES

STYLE = re.compile(r'(?:[-_, ]|(?<=[a-z]))(?:thin|hairline|extra ?light|ultra ?light|light|regular|roman|book|normal|medium|'
                   r'semi ?bold|demi ?bold|demi|extra ?bold|ultra ?bold|bold|black|heavy|italic|oblique|it|bd|variable|vf|'
                   r'std|pro|mt|ps ?mt|ps)+$', re.I)
HEAVY = re.compile(r'(semi ?bold|demi|bold|black|heavy)', re.I)

# Part of a font's name → our fonts, the nearest first
NEAR = (
    (('timesnewroman', 'times', 'liberationserif', 'nimbusroman', 'termes'), ('tinos',)),
    (('arialblack', 'archivoblack'), ('archivoblack',)),
    (('condensed', 'narrow', 'antonio', 'archivo', 'dinpro', 'dinnext', 'sharpgrotesk'), ('condensed',)),
    (('arial', 'helvetica', 'liberationsans', 'nimbussans', 'arimo'), ('arimo', 'noto')),
    (('calibri', 'carlito', 'candara', 'corbel'), ('lato', 'noto')),
    (('cambria', 'caladea', 'constantia'), ('merriweather', 'tinos')),
    (('canvasans', 'notosans', 'segoeui', 'tahoma', 'verdana', 'opensans', 'sourcesans', 'droidsans'), ('opensans', 'noto')),
    (('cormorant', 'thebold', 'bellefair', 'italiana'), ('cormorant',)),
    (('garamond', 'palatino', 'bookantiqua', 'pagella', 'crimson', 'sabon', 'minion'), ('garamond', 'tinos')),
    (('trajan', 'optimusprinceps', 'marcellus', 'perpetuatitling'), ('marcellus', 'cinzel')),
    (('didot', 'bodoni'), ('bodoni', 'playfair')),
    (('playfair', 'chomsky', 'theseasons', 'gistesy', 'gildadisplay', 'gloock'), ('playfair',)),
    (('cooperblack', 'rockwell', 'alfaslab', 'bevan', 'ultra'), ('alfaslab',)),
    (('baskerville', 'georgia', 'gelasio', 'century', 'schoolbook'), ('baskerville', 'tinos')),
    (('ptserif', 'sourceserif', 'notoserif', 'garetserif', 'spectral', 'newsreader'), ('lora', 'tinos')),
    (('oldenglish', 'blackletter', 'fraktur', 'canterbury', 'olde', 'grenze'), ('unifraktur', 'cinzel')),
    (('alexbrush', 'edwardian', 'kunstler', 'snell', 'zapfino', 'palacescript', 'englishscript', 'rougescript', 'ballet', 'luxurious'),
     ('pinyon', 'greatvibes')),
    (('chancery', 'corsiva', 'vivaldi', 'zapfchancery'), ('tangerine', 'greatvibes')),
    (('segoescript', 'comic', 'inkfree', 'patrickhand', 'indieflower', 'shadowsintolight', 'hand'), ('caveat', 'dancing')),
    (('brushscript', 'yellowtail', 'cookie', 'brush'), ('kaushan', 'dancing')),
    (('signature', 'cedarville', 'mrdehaviland', 'autograph', 'brittany', 'amsterdam', 'mistral'), ('homemade',)),
    (('birthstone', 'script', 'calligraph'), ('greatvibes',)),
    (('marker',), ('marker', 'dancing')),
    (('gilroy', 'circular', 'productsans', 'googlesans', 'varela', 'fredoka', 'inter', 'urbanist', 'lexend', 'sora', 'manrope', 'garet',
      'glacial', 'figtree', 'plusjakarta'), ('poppins',)),
    (('futura', 'centurygothic', 'leaguespartan', 'spartan', 'questrial', 'avantgarde'), ('jost', 'montserrat')),
    (('gotham', 'avenir', 'metropolis', 'proximanova'), ('montserrat',)),
    (('impact', 'haettenschweiler'), ('anton', 'condensed')),
    (('leaguegothic', 'fjalla', 'oswald'), ('oswald', 'condensed')),
    (('ocra', 'terminal', 'pixel'), ('vt323', 'jetbrains')),
    (('eurostile', 'microgramma', 'bankgothic', 'michroma'), ('orbitron', 'montserrat')),
    (('mono', 'courier', 'consol', 'code', 'menlo', 'typewriter'), ('jetbrains',)),
    (('tunga', 'kartika', 'nudi', 'balootamma', 'kannada'), ('anekkannada', 'noto')),
    (('mangal', 'kokila', 'aparajita', 'utsaah', 'krutidev', 'devanagari', 'hindi'), ('mukta', 'noto')),
    (('roboto', 'ubuntu', 'publicsans', 'rubik', 'sans', 'gothic', 'grotesk'), ('lato', 'noto')),
    (('serif', 'roman', 'antiqua', 'slab', 'book'), ('lora', 'tinos')),
)


def flat(name: str) -> str:
    return re.sub(r'[^a-z0-9]', '', name.lower())


def plain(name: str) -> str:
    """The family alone: 'ABCDEF+Poppins-SemiBoldItalic' → 'Poppins'."""
    name = re.sub(r'^[A-Z]{6}\+', '', (name or '').strip().strip('\'"')).split(',')[0].strip()
    for _ in range(4):
        shorter = STYLE.sub('', name).strip(' -_,')
        if shorter == name or not shorter:
            break
        name = shorter
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', name).replace('_', ' ')[:60]


def find(name: str, own: Dict[str, str]) -> Tuple[str, bool, bool, str]:
    """(our font's key, is the weight in its name bold, the very same font?, the family's name).
    `own` is {key: name} of the fonts the organiser added."""
    family, heavy = plain(name), bool(HEAVY.search(re.sub(r'^[A-Z]{6}\+', '', name or '')))
    wanted = flat(family)
    if not wanted:
        return 'noto', heavy, True, family
    for key, label in own.items():
        if flat(plain(label)) == wanted or flat(label) == flat(name):
            return key, heavy, True, family
    for key, label in NAMES.items():
        if key in base.FACES and flat(label) == wanted:
            return key, heavy, True, family
    for parts, keys in NEAR:
        if any(flat(p) in wanted for p in parts):
            for key in keys:
                if key in base.FACES:
                    return key, heavy, False, family
    return 'noto', heavy, False, family
