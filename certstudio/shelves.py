"""
certstudio/shelves.py — where every template stands in the picker (UPG-824).

A template has a shelf (what kind of event), a topic on that shelf and a style.
The tables of event templates name their own; the older templates are placed here:
shelf | topic: the templates' ids. A new template that names no topic must be
added here, or `python -m certstudio.build` stops and says so.
"""
from . import fonts

ORDER = ['Sports', 'Culture', 'Technology', 'Academics', 'Business', 'Service', 'Festivals', 'Awards', 'Professional', 'Any event']
ABOUT = {
    'Sports': 'Games, matches, races and sports days', 'Culture': 'Dance, music, stage, art, writing and food',
    'Technology': 'Coding, robots, engineering, science projects', 'Academics': 'Subjects, seminars, workshops and results',
    'Business': 'Management games, finance, careers and travel', 'Service': 'Health, environment, NSS and NCC, helping others',
    'Festivals': 'Festivals, national days and college days', 'Awards': 'Winners, excellence and thanks',
    'Professional': 'Training, internships, staff awards, membership', 'Any event': 'Designs that suit everything',
}
ICONS = {'Sports': 'fa-futbol', 'Culture': 'fa-masks-theater', 'Technology': 'fa-microchip', 'Academics': 'fa-graduation-cap',
         'Business': 'fa-chart-line', 'Service': 'fa-hand-holding-heart', 'Festivals': 'fa-fire', 'Awards': 'fa-trophy',
         'Professional': 'fa-briefcase', 'Any event': 'fa-certificate'}
STYLES = ['Classic', 'Elegant', 'Modern', 'Minimal', 'Bold', 'Playful', 'Festive', 'Night']

TABLE = '''
Sports | Racket and table games: smash indoor-league event-mixed-doubles event-blitz-chess event-badminton-singles event-chess event-badminton-doubles event-rapid-chess
Sports | Team games: match-day kick-off boundary cup-final event-kabaddi event-t20-cricket event-football event-cricket event-throwball event-basketball event-volleyball event-penalty-shootout event-box-cricket event-kho-kho event-free-throw-challenge event-futsal event-beach-volleyball event-3x3-basketball
Sports | Athletics: race-day fast-lane inside-lane event-100-m-sprint event-high-jump event-cross-country event-long-jump event-relay-race event-shot-put
Sports | Combat and strength: title-fight event-tug-of-war
Sports | Fitness and balance: event-target-shooting event-archery event-darts
Sports | Water and adventure: eight-lanes event-backstroke event-freestyle-swimming event-medley-relay
Sports | E-sports and puzzles: arcade-hall stage-clear power-up
Sports | Sports days and officials: games-day podium-plate trophy-plate final-whistle street-champion
Culture | Dance: event-classical-dance event-folk-dance event-group-dance event-folk-arts red-carpet
Culture | Music: evening-raga live-band song-card on-the-air neon-club event-instrumental-music event-percussion event-fusion-ensemble event-solo-singing event-battle-of-the-bands event-classical-music event-rhythm-ensemble
Culture | Speaking and quiz: quiz-ticket assembly loud-and-clear event-open-mic
Culture | Writing and books: first-folio red-manuscript event-storytelling event-creative-writing event-poetry-recital
Culture | Stage: curtain-call open-stage variety-theatre event-stage-play event-mime event-street-theatre
Culture | Art and craft: wet-paint studio-shapes arts-tiles event-mehndi-art event-floral-design event-mandala-art event-live-sketching event-painting event-rangoli event-poster-design event-collage-art event-folk-painting
Culture | Photo and film: film-roll late-show picture-house day-in-pictures event-photography event-short-film event-campus-documentary
Culture | Food and fun: fair-ground summer-fair admit-one warm-neon wild-west
Culture | Fashion and looks: event-fashion-showcase event-traditional-attire
Technology | Coding and web: code-window light-editor cloud-nine event-competitive-programming event-cloud-computing event-code-debugging event-web-development
Technology | AI and data: event-machine-learning event-data-visualisation event-data-analytics event-business-intelligence
Technology | Cyber security and blockchain: green-screen green-network access-granted event-computer-networks
Technology | Robotics and drones: robot-lab mission-control event-robot-design event-robotics-challenge event-automation-challenge event-autonomous-rover
Technology | Electronics and space: silicon lift-off event-internet-of-things event-aerospace-design event-microelectronics event-embedded-systems event-space-technology
Technology | Mechanical and civil: blueprint site-plan heavy-duty spec-sheet event-mechanical-design event-materials-science event-3d-modelling event-cad-design event-engineering-expo
Technology | Energy and smart living: event-green-technology
Technology | Hackathons, projects and papers: night-shift hive-night neon-circuit tech-tiles event-hackathon event-digital-innovation event-research-showcase
Technology | Design and media: event-product-design
Academics | Science and mathematics: first-orbit far-planet living-cell teal-spine science-tiles blue-ribbon-fair event-physics-symposium event-science-exhibition event-science-quiz event-chemistry-quiz
Academics | Medicine and health: steady-pulse
Academics | Law, arts and languages: high-court
Any event | Kannada and Hindi: kannada-participation kannada-appreciation kannada-winner kannada-upright kannada-silk hindi-participation hindi-appreciation hindi-winner hindi-silk hindi-upright
Academics | Seminars and conferences: keynote
Academics | Workshops and courses: course-record faculty-programme internship-days workshop-record blue-belt whiteboard school-board exercise-book
Academics | College life and results: convocation university-scroll senate-hall college-banner blue-card book-spine
Business | Management games: big-pitch event-startup-pitch
Business | Finance and economics: rising-bars
Service | Health and donation: kind-heart gift-of-life
Service | Environment: green-hills sea-breeze greener-day autumn-card
Service | Community help: our-town hand-in-hand
Service | NSS and NCC: parade-ground camp-ribbon field-camp hill-walk service-record
Festivals | Festivals: holi-colours festival-of-lamps bunting-day event-festival-of-lights event-heritage-showcase
Festivals | National days: rajyotsava-waves tiranga-waves republic-parade
Festivals | College days: paper-rain festival-banner
Awards | Winners: gala-winner star-award gold-medal silver-medal bronze-medal medal-day champion-sash copper-sash black-diamond admiral racing-green violet-sweep deep-sea upright-crimson order-of-merit
Awards | Excellence: hall-of-fame honours-roll midnight-gold velvet-crown violet-night black-tie midnight-crown emerald-laurel well-done proud-picture green-portrait star-performer face-of-the-day
Awards | Thanks: roll-of-service pinned-note desk-letter folded-thanks with-our-thanks air-mail perfect-ten
Any event | Indian art: hampi-crown ganga-crown mysuru-crown marigold-ring mango-toran lotus-door peacock-mandala terracotta-lace palace-arch red-courtyard silk-zari temple-border paisley-weave morning-kolam rangoli-border palace-window temple-window welcome-toran kalash-door mandala-sunrise
Any event | Classic: gold-filigree ivory-scroll evergreen chancellor greek-key engraved-steel treasury wax-seal treasury-bond crown-charter pennant upright-filigree burgundy-scroll green-leaves old-diploma masters-guild abbey-garden golden-tide emerald-tide burgundy-tide upright-tide
Any event | Elegant: thin-lines sunrise-deco jazz-age ivory-fan emerald-hall book-of-honour green-ledger claret crescent green-bay violet-rosette evening-hills golden-night rose-dome green-curtain violet-curtain
Any event | Flowers and leaves: plum-lace spring-wreath quiet-meadow rose-garden fern-valley lily-pond eucalyptus arched-portrait leaf-card flower-crown lotus-wreath two-roses forest-letter garden-letter
Any event | Modern: cut-sapphire jade-ribbon amethyst-ribbon upright-sapphire upright-jade harbour coral-wave slate-edge red-dot first-form low-poly lagoon white-space quiet-corners two-lines front-page plus-card cube-card blue-wave violet-wave green-wave steep-slope grid-system royal-sweep teal-sweep crimson-edge blue-dome
Any event | Bold: cut-ruby skyline-bars forward sunset-slope first-word red-letter-day big-moment
'''
PLACE = {}
for _line in TABLE.strip().splitlines():
    _place, _ids = _line.split(': ')
    for _id in _ids.split():
        if _id in PLACE:
            raise ValueError(f'{_id} is on two shelves')
        PLACE[_id] = tuple(_place.split(' | '))


def _luminance(colour: str) -> float:
    r, g, b = (int(colour[n:n + 2], 16) / 255 for n in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _name(doc: dict) -> dict:
    """The item that shows the person's name."""
    return next((i for i in doc['items'] if i['t'] == 'text' and '{{name' in i['text']), {})


def _in_theme(value, given):
    """A theme's colour (@1) or font (@head), or the value itself."""
    if not (isinstance(value, str) and value.startswith('@')):
        return value
    return given[int(value[1:]) - 1] if value[1:].isdigit() else given[value[1:]]


BY_CATEGORY = {'Classic': 'Classic', 'Elegant': 'Elegant', 'Modern': 'Modern', 'Bold': 'Bold', 'Indian': 'Festive', 'Academic': 'Classic',
               'Awards': 'Elegant', 'Tech': 'Modern', 'Science': 'Modern', 'Service': 'Minimal', 'Culture': 'Playful', 'Sports': 'Bold'}
BY_FONT = {'Bold': 'Bold', 'Technical': 'Modern', 'Simple': 'Modern', 'Elegant': 'Elegant', 'Historic': 'Classic', 'Indian': 'Festive'}


def style(template: dict, doc: dict) -> str:
    """How a template looks: Night if the name stands on a dark page, otherwise
    the style its table gives, or one found from its title's font and category."""
    name = _name(doc)
    fill = _in_theme(name.get('fill'), doc['theme']['c'])
    if isinstance(fill, str) and fill.startswith('#') and _luminance(fill) > 0.6:
        return 'Night'
    if template.get('style'):
        return template['style'] if template['style'] != 'Night' else 'Classic'
    if not template['id'].startswith('event-'):
        return BY_CATEGORY[template['cat']]
    title = max((i for i in doc['items'] if i['t'] == 'text' and '{{title' in i['text']), key=lambda i: i['size'], default=name)
    return BY_FONT.get(fonts.CATEGORIES.get(_in_theme(title.get('font'), doc['theme']['f'])), 'Elegant')


def place(template: dict, doc: dict) -> dict:
    """{'shelf', 'topic', 'style'} of a template."""
    if template.get('topic'):
        shelf, topic = template['cat'], template['topic']
    elif template['id'] in PLACE:
        shelf, topic = PLACE[template['id']]
    else:
        raise ValueError(f"{template['id']} has no shelf: give it a topic or add it to certstudio/shelves.py")
    return {'shelf': shelf, 'topic': topic, 'style': style(template, doc)}


def shelves(index: list) -> list:
    """[{'n', 'icon', 'about', 'topics'}, …] in the picker's order; index: the rows of templates/index.json."""
    return [{'n': shelf, 'icon': ICONS[shelf], 'about': ABOUT[shelf],
             'topics': list(dict.fromkeys(t['topic'] for t in index if t['shelf'] == shelf))} for shelf in ORDER]


# Where an event of each kind looks first: the words that say what it is, and
# its topics. A custom event is found by its own name and has the shelf "Any event".
EVENTS = {}
for _line in '''
seminar | seminar | Academics: Seminars and conferences
guest_lecture | guest lecture | Academics: Seminars and conferences
workshop | workshop training | Academics: Workshops and courses
conference | conference paper | Academics: Seminars and conferences
webinar | webinar | Academics: Seminars and conferences
fdp | faculty development fdp | Academics: Workshops and courses; Professional: Training and courses
orientation | orientation induction freshers | Academics: College life and results; Festivals: College days
hackathon | hackathon | Technology: Hackathons, projects and papers
coding_contest | coding programming | Technology: Coding and web
quiz | quiz | Culture: Speaking and quiz
paper_presentation | paper presentation research | Technology: Hackathons, projects and papers
project_expo | project expo exhibition | Technology: Hackathons, projects and papers
debate | debate elocution | Culture: Speaking and quiz
case_competition | case study business plan | Business: Management games
robotics | robotics robot | Technology: Robotics and drones
ctf | ctf cyber security | Technology: Cyber security and blockchain
ideathon | ideathon pitch startup | Technology: Hackathons, projects and papers; Business: Management games
design_challenge | poster logo design | Technology: Design and media; Culture: Art and craft
cultural_competition | talent cultural | Culture: Stage; Culture: Dance; Culture: Music
cultural_show | concert cultural music | Culture: Music; Culture: Stage
fun_event | fun games treasure hunt | Culture: Food and fun
sports_tournament | tournament | Sports: Team games; Sports: Racket and table games; Sports: Sports days and officials
athletics | athletics track | Sports: Athletics
esports | esports gaming | Sports: E-sports and puzzles
run_ride | marathon walkathon cyclothon run | Sports: Athletics
nss_ncc | nss ncc | Service: NSS and NCC
social_drive | social volunteer drive | Service: Community help; Service: Health and donation; Service: Environment
club_activity | club | Academics: College life and results; Any event: Modern
exhibition | exhibition expo fair | Academics: Science and mathematics; Technology: Hackathons, projects and papers
placement_drive | placement recruitment interview | Business: Careers and leadership
career_fair | career alumni | Business: Careers and leadership; Academics: College life and results
fest | fest festival | Festivals: College days; Festivals: Festivals
'''.strip().splitlines():
    _type, _words, _places = _line.split(' | ')
    EVENTS[_type] = {'words': _words, 'topics': _places.split('; ')}
EVENTS['custom'] = {'words': '', 'topics': ['Any event: Elegant', 'Any event: Modern', 'Any event: Classic']}
