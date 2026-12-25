"""
certstudio/templates/event_academics.py — Academics: subjects, seminars, workshops and college life (UPG-824).

One line for each template: picture and what tells it apart | who gets it | arrangement,
words, style, fonts and side | colours. _events.py says what each part means.
"""
from ._events import made

TEMPLATES = made('Academics', '''
# Science and mathematics
dna | learnt | standard classic Classic 0 | SAND
dna: Merit | excelled | aura classic Elegant 6 | OLIVE
microscope | learnt | laurels ribbon Elegant 5 | HONEY
microscope: Merit | excelled | diploma formal Classic 8 | HARBOUR
telescope | took part | halo ribbon Elegant 3 | MOSS
telescope: Organiser | organised | rosewindow ribbon Classic 4 | FOREST
mathematics | took part | papercut named Elegant 4 turned | NAVY
mathematics: Winner | won | gateway classic Classic 2 | INDIGO
mathematics: Merit | excelled | window classic Classic 6 turned | HONEY
statistics | learnt | bookends named Elegant 2 | OLIVE
statistics: Winner | won | garland formal Classic 2 | CRIMSON
molecule | took part | rose ribbon Classic 5 turned | WINE
molecule: Merit | excelled | margin named Elegant 5 | HARBOUR
prism | took part | laurels named Classic 7 | TEAL
prism: Merit | excelled | notebook classic Elegant 7 | MOSS
plant-science | took part | watermark headline Classic 4 | GRASS
plant-science: Merit | excelled | gateway formal Elegant 4 | LEAF
geology | learnt | shield classic Classic 0 turned | SAND
geology: Merit | excelled | stamp classic Elegant 0 | COCOA
geography | took part | standard headline Classic 6 turned | CLAY
geography: Winner | won | cameo headline Elegant 2 | COCOA
# Agriculture and animals
agriculture | learnt | halo classic Elegant 1 | FOREST
agriculture: Speaker | spoke | aura headline Classic 1 | LEAF
agriculture: Winner | won | rosette headline Classic 3 turned | OLIVE
food-technology | learnt | window formal Elegant 3 | HONEY
food-technology: Winner | won | diploma formal Classic 8 | GRASS
veterinary | learnt | rose headline Elegant 8 | OLIVE
veterinary: Speaker | spoke | garland headline Classic 3 | SEA
# Medicine and health
medicine | took part | papercut named Elegant 6 | MINT
medicine: Speaker | spoke | rosewindow classic Classic 8 | SEA
medicine: Organiser | organised | quilt classic Minimal 3 turned | REEF
nursing | learnt | laurels classic Classic 6 | REEF
nursing: Merit | excelled | gateway classic Elegant 6 | GLACIER
nursing: Speaker | spoke | blocks classic Modern 3 turned | SCARLET
pharmacy | took part | bookends ribbon Elegant 2 | SCARLET
pharmacy: Winner | won | medal ribbon Classic 2 | MINT
dentistry | served | standard formal Classic 7 | TEAL
dentistry: Volunteer | helped | crown formal Elegant 8 | REEF
first-aid | learnt | tide named Elegant 1 turned | REEF
first-aid: Speaker | spoke | gonfalon ribbon Classic 1 | GLACIER
mental-health | took part | halo classic Elegant 3 | LAVENDER
mental-health: Speaker | spoke | coat classic Classic 4 | CORAL
nutrition | learnt | folio classic Classic 0 turned | LEAF
nutrition: Speaker | spoke | aura headline Elegant 0 | HONEY
physiotherapy | learnt | postcard headline Elegant 5 turned | MINT
physiotherapy: Speaker | spoke | garland classic Classic 5 | REEF
psychology | learnt | brush classic Elegant 4 turned | LAVENDER
psychology: Speaker | spoke | ripple classic Modern 4 | CORAL
# Law, arts and languages
law | took part | contour headline Elegant 7 turned | COCOA
law: Winner | won | rosewindow classic Classic 4 | CRIMSON
law: Judge | judged | slant headline Modern 5 turned | NAVY
languages | took part | window headline Elegant 0 turned | HARBOUR
languages: Winner | won | cameo classic Classic 0 | MOSS
journalism | learnt | snapshot named Minimal 1 turned | SAND
journalism: Winner | won | canopy headline Elegant 3 | OLIVE
architecture | took part | laurels ribbon Elegant 8 | FOREST
architecture: Winner | won | diploma formal Classic 8 | HONEY
heritage-walk | took part | rose classic Classic 6 turned | MOSS
heritage-walk: Organiser | organised | stagefront headline Modern 0 | LAGOON
library | took part | hive named Minimal 4 turned | INDIGO
library: Organiser | organised | footage named Modern 1 | WINE
library-reader | excelled | papercut classic Elegant 4 turned | BRONZE
library-reader: Winner | won | comb classic Modern 8 | SAND
sanskrit | took part | torn classic Modern 0 turned | HARBOUR
sanskrit: Winner | won | gateway formal Classic 7 | FOREST
book-release | spoke | dome named Modern 1 | SLATE
book-release: Organiser | organised | crescent classic Elegant 1 turned | TEAL
# Seminars and conferences
conference | took part | letterhead named Minimal 5 turned | MOSS
conference: Speaker | spoke | chalkboard headline Night 4 | HARBOUR
conference: Organiser | organised | quarters named Modern 5 turned | OLIVE
seminar | took part | reel headline Modern 7 turned | HONEY
seminar: Speaker | spoke | limelight named Night 5 | FOREST
seminar: Organiser | organised | contour named Minimal 2 | SAND
webinar | took part | quilt headline Minimal 0 | NAVY
webinar: Speaker | spoke | layers headline Modern 8 | INDIGO
webinar: Organiser | organised | regal named Classic 3 | BRONZE
guest-lecture | took part | porthole named Minimal 4 | LAGOON
guest-lecture: Speaker | spoke | gonfalon headline Classic 5 | WINE
guest-lecture: Organiser | organised | blueprint headline Modern 4 turned | CRIMSON
symposium | took part | bookends classic Elegant 2 | SLATE
symposium: Speaker | spoke | margin classic Minimal 0 turned | STEEL
symposium: Organiser | organised | ribbons named Modern 3 turned | TEAL
research | learnt | sash named Modern 6 | DENIM
research: Speaker | spoke | cornerstone headline Minimal 3 turned | HARBOUR
# Workshops and courses
hands-on-workshop | learnt | standard named Classic 1 turned | OLIVE
hands-on-workshop: Speaker | spoke | notebook named Elegant 6 turned | HARBOUR
hands-on-workshop: Organiser | organised | snapshot classic Modern 2 | SAND
faculty-programme | learnt | shield named Classic 2 | HONEY
faculty-programme: Speaker | spoke | rosewindow ribbon Elegant 7 | MOSS
faculty-programme: Organiser | organised | ticket named Modern 2 | FOREST
online-course | learnt | halo named Elegant 5 | NAVY
online-course: Merit | excelled | coat headline Classic 7 | INDIGO
online-course: Organiser | organised | headline classic Modern 7 | LAGOON
short-term-course | learnt | watermark formal Classic 2 | WINE
short-term-course: Speaker | spoke | stamp named Elegant 2 | CRIMSON
bridge-course | learnt | folio formal Elegant 5 | BRONZE
bridge-course: Speaker | spoke | aura ribbon Classic 5 | STEEL
internship | learnt | window formal Classic 6 | TEAL
internship: Merit | excelled | diploma formal Elegant 7 | DENIM
internship: Speaker | spoke | neon classic Night 2 turned | OLIVE
industrial-visit | took part | tide classic Elegant 1 | SLATE
industrial-visit: Organiser | organised | garland formal Classic 1 | HARBOUR
teaching | learnt | postcard named Elegant 3 | HONEY
teaching: Merit | excelled | canopy classic Modern 1 | MOSS
# College life and results
orientation | took part | bunting headline Festive 3 | HONEY
orientation: Organiser | organised | slope named Modern 3 turned | SAND
orientation: Speaker | spoke | moonrise named Elegant 4 turned | MOSS
convocation | excelled | rose classic Festive 2 | FOREST
convocation: Completion | learnt | badge headline Modern 5 | NAVY
convocation: Volunteer | helped | brush headline Elegant 8 | GOLD
club | took part | layers headline Modern 5 | REEF
club: Member of the Year | excelled | rosette headline Elegant 4 | PEACOCK
club: Office Bearer | organised | regal named Classic 6 | NAVY
club: Guest | spoke | slope named Modern 1 turned | PLUM
alumni-meet | took part | bookends ribbon Festive 4 | OLIVE
alumni-meet: Organiser | organised | crown ribbon Classic 8 | HARBOUR
alumni-meet: Speaker | spoke | blocks named Modern 6 | INDIGO
academic-topper | excelled | bunting classic Festive 5 turned | LAGOON
academic-topper: Winner | won | podium named Classic 4 | BRONZE
academic-topper: Completion | learnt | nocturne named Elegant 6 | CRIMSON
perfect-attendance | excelled | standard headline Festive 0 | TEAL
perfect-attendance: Completion | learnt | cameo formal Classic 0 | WINE
perfect-attendance: Winner | won | rosette headline Elegant 0 | GLACIER
thesis | excelled | halo ribbon Festive 1 | SLATE
thesis: Winner | won | medal classic Classic 3 | DENIM
general-knowledge | took part | dome named Festive 6 | STEEL
general-knowledge: Merit | excelled | footage headline Modern 4 | SAND
''')
