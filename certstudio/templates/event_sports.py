"""
certstudio/templates/event_sports.py — Sports: games, athletics and sports days (UPG-824).

One line for each template: picture and what tells it apart | who gets it | arrangement,
words, style, fonts and side | colours. _events.py says what each part means.
"""
from ._events import made

TEMPLATES = made('Sports', '''
# Racket and table games
table-tennis | took part | slant headline Bold 2 | FLAME
table-tennis: Winner | won | mosaic headline Modern 2 | CHERRY
table-tennis: Organiser | organised | standard headline Classic 2 | SUNSET
lawn-tennis | took part | shield named Bold 7 | SCARLET
lawn-tennis: Winner | won | stagefront headline Modern 7 | INDIGO
squash | took part | ribbons classic Bold 0 | PINE
squash: Winner | won | footage classic Modern 0 | NAVY
pickleball | took part | boom classic Bold 3 | TEAL
pickleball: Winner | won | crescent named Modern 3 | SKY
ball-badminton | took part | ticket named Bold 5 | ELECTRIC
ball-badminton: Winner | won | slope named Modern 5 | TORCH
snooker | took part | sash headline Bold 4 | COBALT
snooker: Winner | won | ripple headline Modern 4 | CRIMSON
carrom | took part | dome named Bold 1 | MINT
carrom: Winner | won | notebook classic Modern 1 | GRASS
carrom: Merit | excelled | window formal Classic 0 | STEEL
# Team games
hockey | took part | torn named Bold 6 | AMBER
hockey: Winner | won | victory classic Modern 6 | ROYAL
hockey: Merit | excelled | laurels named Classic 7 | LIME
handball | took part | reel named Bold 8 | RUST
handball: Winner | won | cornerstone named Modern 8 | AZURE
handball: Merit | excelled | rose named Classic 6 | BRICK
netball | took part | spotlight named Bold 8 | COBALT
netball: Winner | won | canopy named Modern 8 | GRASS
throwball-throw | took part | brush classic Bold 1 | CHERRY
throwball-throw: Winner | won | badge classic Modern 1 | TEAL
throwball-throw: Merit | excelled | regal classic Classic 1 | NAVY
kabaddi-raid | took part | headline named Bold 5 | ELECTRIC
kabaddi-raid: Winner | won | coat named Modern 5 | FLAME
kabaddi-raid: Merit | excelled | folio formal Classic 5 | PINE
kho-kho-chase | took part | letterhead named Modern 0 | SCARLET
kho-kho-chase: Winner | won | splash named Bold 0 | INDIGO
kho-kho-chase: Merit | excelled | watermark formal Classic 8 | STEEL
tug-of-war-rope: Participation | took part | tide classic Modern 4 | SUNSET
tug-of-war-rope: Winner | won | rally classic Bold 4 | TORCH
# Athletics
marathon | took part | hive headline Modern 7 | RUST
marathon: Winner | won | ribbonfall headline Bold 7 | MINT
marathon: Volunteer | helped | bunting ribbon Playful 4 | AZURE
hurdles | took part | contour classic Modern 2 | BRICK
hurdles: Winner | won | gonfalon classic Bold 2 | TORCH
javelin | took part | blocks named Modern 3 | LIME
javelin: Winner | won | medal classic Bold 3 | ROYAL
discus | took part | snapshot named Modern 6 | NAVY
discus: Winner | won | limelight named Bold 6 | SKY
pole-vault | took part | porthole named Modern 0 | CRIMSON
pole-vault: Winner | won | rosette formal Bold 0 | ELECTRIC
long-jump-sand | took part | blueprint classic Modern 7 | AMBER
long-jump-sand: Winner | won | aura classic Classic 4 | INDIGO
high-jump-bar | took part | quilt classic Modern 1 | COBALT
high-jump-bar: Winner | won | gateway classic Classic 3 | TEAL
shot-put-throw | took part | quarters headline Modern 4 | STEEL
shot-put-throw: Winner | won | crown formal Classic 7 | CHERRY
relay-baton | took part | bookends headline Playful 1 | SUNSET
relay-baton: Winner | won | podium headline Bold 1 | GRASS
cycling | took part | neon classic Night 0 | FLAME
cycling: Winner | won | diploma formal Classic 0 | SCARLET
cycling: Volunteer | helped | postcard classic Playful 0 | PINE
# Combat and strength
karate | took part | moonrise named Night 5 | AZURE
karate: Winner | won | margin named Modern 5 | SKY
karate: Completion | learnt | papercut named Playful 5 | RUST
taekwondo | took part | aurora headline Night 1 | LIME
taekwondo: Winner | won | layers headline Modern 2 | AMBER
taekwondo: Completion | learnt | torn headline Bold 2 turned | BRICK
boxing | took part | slate ribbon Playful 2 | MINT
boxing: Winner | won | cameo classic Classic 2 | CRIMSON
wrestling | took part | slant named Modern 3 turned | ROYAL
wrestling: Winner | won | rosewindow classic Classic 3 | CHERRY
judo | took part | shield headline Modern 8 turned | COBALT
judo: Winner | won | circuit headline Night 6 | SUNSET
arm-wrestling | took part | reel headline Modern 6 turned | PINE
arm-wrestling: Winner | won | garland headline Classic 1 | ELECTRIC
weightlifting | took part | sash named Bold 7 turned | TORCH
weightlifting: Winner | won | comb named Modern 7 | NAVY
# Fitness and balance
yoga | took part | dome named Modern 6 | SAFFRON
yoga: Winner | won | nocturne named Night 4 | MOSS
yoga: Completion | learnt | blocks headline Playful 6 turned | LAVENDER
gymnastics | took part | headline classic Modern 1 turned | LIME
gymnastics: Winner | won | stamp classic Playful 3 | RUST
skating | took part | ticket headline Bold 6 turned | SKY
skating: Winner | won | chalkboard ribbon Night 2 | SCARLET
fitness | took part | brush headline Bold 4 turned | ROYAL
fitness: Winner | won | gonfalon ribbon Classic 4 | INDIGO
# Water and adventure
diving | took part | boom headline Bold 3 turned | LAGOON
diving: Winner | won | coat classic Classic 6 | AZURE
rowing | took part | hive classic Modern 0 turned | OCEAN
rowing: Winner | won | mosaic classic Bold 8 | AZURE
trekking | took part | contour headline Modern 3 turned | FOREST
trekking: Organiser | organised | slope classic Bold 5 turned | AMBER
rock-climbing | learnt | tide headline Modern 2 turned | RUST
rock-climbing: Winner | won | footage headline Bold 2 | SKY
bow-and-arrow | took part | snapshot headline Modern 8 turned | CRIMSON
bow-and-arrow: Winner | won | badge headline Bold 8 | FLAME
bow-and-arrow: Completion | learnt | rose ribbon Classic 8 turned | TEAL
# E-sports and puzzles
esports | took part | neon named Digital 3 turned | GRASS
esports: Winner | won | rally named Bold 3 | STEEL
esports: Organiser | organised | quarters named Modern 4 turned | MINT
mobile-gaming | took part | blueprint headline Digital 0 turned | BRICK
mobile-gaming: Winner | won | splash headline Bold 0 | TEAL
mobile-gaming: Organiser | organised | quilt headline Modern 5 turned | AMBER
speed-cubing | took part | porthole classic Modern 4 turned | SUNSET
speed-cubing: Winner | won | comb classic Digital 4 turned | CHERRY
# Sports days and officials
torch | took part | laurels ribbon Classic 5 | COBALT
torch: Winner | won | margin headline Modern 7 turned | STEEL
torch: Organiser | organised | papercut headline Playful 7 turned | INDIGO
walkathon | took part | window headline Classic 3 turned | TORCH
walkathon: Volunteer | helped | layers named Modern 3 turned | MINT
referee | judged | letterhead headline Modern 5 turned | ELECTRIC
referee: Organiser | organised | stagefront classic Playful 5 | BRICK
sports-camp | learnt | folio classic Classic 1 turned | GRASS
sports-camp: Speaker | spoke | notebook named Modern 1 turned | PINE
fun-games | took part | standard classic Classic 5 turned | SCARLET
fun-games: Winner | won | cornerstone headline Modern 6 turned | CRIMSON
''')
