"""
certstudio/templates/event_service.py — Service: health, environment and community work (UPG-824).

One line for each template: picture and what tells it apart | who gets it | arrangement,
words, style, fonts and side | colours. _events.py says what each part means.
"""
from ._events import made

TEMPLATES = made('Service', '''
# Health and donation
blood-donation | served | bunting ribbon Playful 0 | CRIMSON
blood-donation: Volunteer | helped | rally named Playful 1 | ROSE
blood-donation: Organiser | organised | boom ribbon Playful 3 | CHERRY
eye-donation | served | brush named Playful 4 turned | SEA
eye-donation: Volunteer | helped | splash named Playful 2 | LEAF
organ-donation | served | quarters classic Playful 6 turned | ROSE
organ-donation: Volunteer | helped | chalkboard classic Night 6 | CHERRY
health-camp | served | bunting headline Playful 0 turned | TEAL
health-camp: Volunteer | helped | layers named Playful 5 | SCARLET
health-camp: Organiser | organised | laurels ribbon Elegant 8 | SEA
cancer-awareness | took part | torn classic Playful 7 turned | BLOSSOM
cancer-awareness: Organiser | organised | ripple named Modern 4 | ROSE
# Environment
tree-plantation | served | boom classic Playful 5 turned | FOREST
tree-plantation: Volunteer | helped | rally classic Playful 0 | LEAF
tree-plantation: Organiser | organised | porthole classic Elegant 5 | GRASS
beach-clean-up | served | bunting classic Playful 1 | LAGOON
beach-clean-up: Volunteer | helped | splash classic Playful 3 | OCEAN
cleanliness-drive | served | papercut classic Playful 7 turned | SEA
cleanliness-drive: Volunteer | helped | stagefront classic Modern 6 | PEACOCK
cleanliness-drive: Organiser | organised | bookends classic Elegant 1 | HONEY
water-conservation | took part | reel classic Playful 6 turned | AZURE
water-conservation: Winner | won | mosaic classic Playful 2 | LAGOON
plastic-free | took part | ticket classic Playful 4 | FOREST
plastic-free: Organiser | organised | comb named Modern 3 | LEAF
energy-saving | took part | quilt named Playful 7 | MINT
energy-saving: Winner | won | crescent named Elegant 7 turned | AMBER
environment-day | took part | tide classic Playful 2 | LEAF
environment-day: Winner | won | cornerstone named Modern 2 turned | GRASS
environment-day: Organiser | organised | watermark headline Elegant 2 | MOSS
animal-welfare | served | quarters headline Playful 6 | CLAY
animal-welfare: Volunteer | helped | footage classic Modern 5 | HONEY
# Community help
village-camp | served | boom headline Playful 1 | SEA
village-camp: Volunteer | helped | aura classic Elegant 6 | LEAF
elder-care | served | brush classic Playful 5 | PEACOCK
elder-care: Volunteer | helped | notebook classic Modern 5 turned | OLIVE
teach-a-child | served | bunting classic Playful 0 turned | HARBOUR
teach-a-child: Volunteer | helped | margin classic Modern 6 turned | HONEY
food-donation | served | snapshot named Playful 4 | ROSE
food-donation: Volunteer | helped | gateway formal Classic 2 | MOSS
clothes-donation | served | postcard classic Playful 3 | SEA
clothes-donation: Volunteer | helped | stamp named Elegant 4 | GRASS
fundraiser | served | bookends headline Playful 6 | LAGOON
fundraiser: Organiser | organised | rally headline Playful 1 | CORAL
volunteer | helped | torn headline Playful 2 | LEAF
volunteer: Organiser | organised | cameo classic Elegant 3 | MINT
volunteer: Merit | excelled | neon classic Night 2 | HARBOUR
disaster-relief | served | blocks classic Playful 3 | PEACOCK
disaster-relief: Volunteer | helped | coat named Classic 4 | OLIVE
digital-literacy | served | papercut headline Playful 7 | FOREST
digital-literacy: Completion | learnt | canopy headline Modern 7 | ROSE
# Safety and awareness
road-safety | took part | boom ribbon Playful 4 turned | LEAF
road-safety: Winner | won | nocturne named Modern 2 | SEA
road-safety: Organiser | organised | contour named Elegant 2 | HARBOUR
anti-drug | took part | reel headline Playful 5 | MOSS
anti-drug: Winner | won | ribbonfall headline Modern 4 | OLIVE
women-safety | took part | window classic Elegant 7 | ROSE
women-safety: Organiser | organised | layers named Playful 0 turned | PEACOCK
voter-awareness | took part | halo named Elegant 3 | GRASS
voter-awareness: Winner | won | splash headline Playful 3 | SEA
voter-awareness: Volunteer | helped | folio named Classic 3 | HONEY
self-defence | learnt | porthole headline Playful 0 turned | CORAL
self-defence: Speaker | spoke | crown ribbon Elegant 0 | LAGOON
# NSS and NCC
nss-camp | served | sash named Bold 1 | INDIGO
nss-camp: Volunteer | helped | rosewindow formal Classic 1 | NAVY
nss-camp: Organiser | organised | slate headline Night 3 | CRIMSON
nss-camp: Merit | excelled | shield named Modern 1 | LEAF
ncc-parade | served | headline classic Bold 5 | FOREST
ncc-parade: Merit | excelled | gonfalon classic Classic 5 | OLIVE
ncc-parade: Winner | won | podium classic Modern 3 turned | NAVY
''')
