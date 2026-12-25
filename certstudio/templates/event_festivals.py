"""
certstudio/templates/event_festivals.py — Festivals: festivals, national days and college days (UPG-824).

One line for each template: picture and what tells it apart | who gets it | arrangement,
words, style, fonts and side | colours. _events.py says what each part means.
"""
from ._events import made

TEMPLATES = made('Festivals', '''
# Festivals
ugadi | took part | aurora classic Playful 5 | SAFFRON
ugadi: Winner | won | stagefront headline Festive 5 | LEAF
dasara | took part | standard formal Festive 1 turned | BRICK
dasara: Winner | won | ripple headline Playful 1 | PLUM
deepavali | took part | rose ribbon Festive 3 | PLUM
deepavali: Winner | won | mosaic named Playful 6 | GRAPE
deepavali: Organiser | organised | spotlight named Bold 6 | TURMERIC
ganesh-festival | took part | halo ribbon Festive 4 | MULBERRY
ganesh-festival: Winner | won | badge named Playful 4 | BRICK
onam | took part | slant classic Bold 2 | TURMERIC
onam: Winner | won | rally classic Festive 7 | LEAF
onam: Organiser | organised | quilt headline Playful 7 turned | FOREST
pongal | took part | dome named Bold 3 | LEAF
pongal: Winner | won | chalkboard classic Festive 2 | TURMERIC
sankranti | took part | moonrise named Festive 0 turned | SAFFRON
sankranti: Winner | won | canopy named Playful 2 | SKY
holi | took part | tide headline Festive 2 turned | BERRY
holi: Organiser | organised | slope named Bold 4 turned | GULAL
christmas | took part | bunting headline Festive 5 | NOEL
christmas: Winner | won | crescent headline Playful 5 | NOEL
new-year | took part | ticket headline Festive 1 turned | VIOLET
new-year: Organiser | organised | footage classic Bold 1 | GOLD
eid | took part | bookends named Festive 6 | TEAL
eid: Organiser | organised | splash named Playful 6 | FOREST
navaratri | took part | papercut named Festive 3 turned | PEACOCK
navaratri: Winner | won | limelight headline Bold 5 | GULAL
# National days
independence-day | took part | boom headline Bold 8 | TRICOLOUR
independence-day: Winner | won | medal headline Festive 4 | TRICOLOUR
independence-day: Organiser | organised | watermark formal Classic 8 | TRICOLOUR
republic-day | took part | aurora headline Festive 0 turned | TRICOLOUR
republic-day: Winner | won | rosette classic Classic 2 turned | TRICOLOUR
republic-day: Organiser | organised | garland headline Elegant 5 | TRICOLOUR
kannada-rajyotsava | took part | laurels classic Classic 4 | TURMERIC
kannada-rajyotsava: Winner | won | diploma formal Elegant 8 | KARNATAKA
kannada-rajyotsava: Organiser | organised | reel named Bold 2 turned | BRICK
constitution-day | took part | standard classic Festive 7 | TRICOLOUR
constitution-day: Winner | won | victory classic Bold 7 | TRICOLOUR
gandhi-jayanti | took part | ribbons named Bold 4 turned | OLIVE
gandhi-jayanti: Winner | won | ripple classic Festive 4 | TRICOLOUR
army-day | took part | quarters named Festive 7 turned | TRICOLOUR
army-day: Service | served | cameo formal Classic 7 | TRICOLOUR
# Special days
teachers-day | excelled | window headline Festive 5 turned | MULBERRY
teachers-day: Organiser | organised | layers headline Playful 4 | BRICK
womens-day | took part | rose headline Festive 6 turned | BERRY
womens-day: Winner | won | stagefront classic Playful 3 | LAVENDER
womens-day: Merit | excelled | shield classic Bold 6 turned | ROSE
childrens-day | took part | snapshot classic Playful 1 turned | SKY
childrens-day: Winner | won | rosewindow ribbon Festive 3 | LIME
engineers-day | took part | slate classic Playful 7 turned | AMBER
engineers-day: Winner | won | aura headline Festive 1 | STEEL
engineers-day: Merit | excelled | torn named Bold 0 turned | HONEY
science-day | took part | dome named Festive 2 | OCEAN
science-day: Winner | won | coat classic Bold 3 | COBALT
science-day: Speaker | spoke | folio classic Elegant 6 turned | IRIS
yoga-day | took part | sash headline Bold 2 turned | SEA
yoga-day: Organiser | organised | gonfalon ribbon Festive 0 | MOSS
music-day | took part | postcard headline Playful 2 turned | PLUM
music-day: Winner | won | gateway ribbon Festive 3 | SAFFRON
heritage-day | took part | brush headline Playful 0 turned | CLAY
heritage-day: Organiser | organised | rally headline Festive 2 | COCOA
international-day | took part | regal named Elegant 1 | AZURE
international-day: Organiser | organised | stamp classic Playful 2 | SEA
# College days
freshers-day | took part | halo classic Festive 7 | BRICK
freshers-day: Winner | won | notebook named Elegant 4 | SAFFRON
freshers-day: Organiser | organised | slant headline Bold 7 turned | MULBERRY
farewell | took part | headline named Bold 0 turned | PLUM
farewell: Organiser | organised | badge headline Playful 0 | GRAPE
annual-day | took part | tide headline Festive 5 | TURMERIC
annual-day: Winner | won | mosaic headline Bold 5 | PEACOCK
annual-day: Merit | excelled | blueprint headline Night 5 turned | ROSE
college-fest | took part | blocks headline Playful 4 turned | CORAL
college-fest: Winner | won | margin headline Elegant 8 | HONEY
college-fest: Organiser | organised | spotlight classic Bold 8 turned | CRIMSON
college-fest: Volunteer | helped | quilt classic Festive 4 | BRICK
foundation-day | took part | contour classic Elegant 6 turned | GRAPE
foundation-day: Organiser | organised | canopy classic Playful 6 | MULBERRY
''')
