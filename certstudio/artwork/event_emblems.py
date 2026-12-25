"""
certstudio/artwork/event_emblems.py — a large emblem for each kind of event that has no drawn picture (UPG-824).

One on a line: 'key = Event name | badge icon icon icon | more words to find it
by'. The badges are in _emblem.py, the icons are the editor's own.
"""
from ._emblem import emblems

PICTURES = [
    *emblems('Sports pictures', '''
arm-wrestling = Arm Wrestling | disc biceps dumbbell trophy
diving = Diving | seal diver water stopwatch
rowing = Rowing | shield rowing trophy
trekking = Trekking | gate mountain backpack compass
rock-climbing = Rock Climbing | hexagon climber mountain
esports = E-Sports | hexagon gamepad headphones trophy | video game bgmi valorant lan
mobile-gaming = Mobile Gaming | tile phone gamepad | bgmi free fire video game
speed-cubing = Speed Cubing | gem cube stopwatch
referee = Match Officials | shield whistle stopwatch flag | umpire referee line judge technical official
torch = Annual Sports Day | sun torch runner medal | sports meet opening athletics
sports-camp = Sports Coaching Camp | burst whistle dumbbell clipboard | summer coach training
fun-games = Fun Games | flower balloons dice stopwatch | sack race lemon spoon musical chairs
'''),
    *emblems('Culture pictures', '''
model-un = Model United Nations | seal globe gavel flag | mun delegate diplomacy
stand-up = Stand-up Comedy | sun stage-mic masks | comedian open mic humour
drama = Drama | plaque masks curtain | theatre play skit street mime
puppet-show = Puppet Show | gate puppet curtain
mad-ads = Mad Ads | burst megaphone chat spark | advertisement skit
film-making = Film Making | tile film camera | short movie director
film-screening = Film Screening | disc reel ticket | documentary cinema club
pottery = Pottery | coin pottery brush | clay wheel
sculpture = Sculpture | gate bust brush | clay sand modelling
face-painting = Face Painting | flower palette masks brush | mask painting
mehndi-hand = Mehndi | seal mehndi marigold
rangoli-making = Rangoli Contest | flower rangoli lamp
hair-styling = Hair Styling | gem comb flame | beauty salon hairdo
make-up = Make-up Artistry | flower lipstick brush | bridal beauty
fashion-design = Fashion Design | disc dress scissors | designer boutique ramp
costume = Fancy Dress | burst hat masks | cosplay character
origami = Origami | tile paper-bird scissors
best-out-of-waste = Best out of Waste | coin recycle bulb scissors | craft reuse
card-making = Greeting Card Making | gem envelope heart pencil
calligraphy = Calligraphy | gate quill contract | handwriting lettering
pencil-sketch = Pencil Sketching | plaque pencil picture | drawing portrait
graffiti = Wall Painting | hexagon spray-can brush | mural street art
cartooning = Cartooning | burst chat pencil | caricature comic
embroidery = Embroidery | flower needle dress | knitting handicraft
flower-arrangement = Flower Arrangement | gate vase marigold
cooking-without-fire = Cooking without Fire | sun chef-hat bowl | fireless cookery
baking = Baking | coin cupcake chef-hat
food-festival = Food Festival | seal plate stall cupcake | street food mela
treasure-hunt = Treasure Hunt | shield treasure-map key compass
antakshari = Antakshari | flower music singer | songs film
minute-to-win = Minute to Win It | sun stopwatch dice | fun games
charades = Dumb Charades | plaque people question film
tambola = Tambola | gem ticket dice | housie bingo
landscape-photo = Photography Walk | gate camera mountain | photo walk nature
reel-making = Reel Making | tile video phone | instagram short videos
book-club = Book Club | gate books chat | reading circle review
ethnic-day = Ethnic Day | seal namaste toran umbrella-festival | traditional dress
talent-hunt = Talent Hunt | burst star microphone music | show got talent
magic-show = Magic Show | disc magic-hat spark
art-gallery = Art Exhibition | plaque picture palette
mimicry = Mimicry | shield microphone chat | voice imitation
'''),
    *emblems('Technology pictures', '''
paper-presentation = Paper Presentation | disc presentation contract | technical research
project-expo = Project Expo | hexagon gears bulb presentation | exhibition demo model
poster-presentation = Poster Presentation | plaque board magnifier
typing-race = Typing Race | tile keyboard stopwatch
video-editing = Video Editing | hexagon video scissors | film
ideathon = Ideathon | sun bulb people | idea pitch innovation
night-hackathon = 24-hour Hackathon | disc moon laptop code | overnight coding
lathe-machine = Workshop Skills | gem wrench gear | fitter turner iti trades
engine = Engine Assembly | burst piston wrench
welding = Welding | shield welder flame
hardware-hackathon = Hardware Hackathon | hexagon chip wrench plug
antenna = Wireless Communication | disc antenna wifi
data-science = Data Science | gem chart magnifier database | big data analytics kaggle
competitive-coding = Coding Contest | tile terminal stopwatch code | programming debugging
software-testing = Software Testing | shield check code magnifier | quality bug
iot-projects = IoT Projects | disc wifi home phone | internet of things sensors
tech-fest = Tech Fest | burst rocket gears chip | technical symposium
'''),
    *emblems('Academic pictures', '''
general-knowledge = Scholarship Test | seal cap pencil certificate | exam talent search entrance
symposium = Symposium | plaque college microphone people
short-term-course = Short-term Course | tile book clock check | certificate add-on value added
bridge-course = Bridge Course | gate board books | induction foundation
thesis = Best Thesis | seal books magnifier | dissertation project phd
nutrition = Nutrition | flower apple heartbeat | dietetics health food
physiotherapy = Physiotherapy | coin heartbeat dumbbell | therapy rehabilitation
psychology = Psychology | gem puzzle heart | mind counselling
club = Club Activity | hexagon people star chat | student society chapter association members meet activity
library-reader = Best Reader | gate book star | library reading
sanskrit = Sanskrit Shloka Recital | flower lotus book | vedic chanting gita
'''),
    *emblems('Business pictures', '''
stock-market = Stock Market Game | hexagon growth coins | trading shares
finance = Finance | seal college coins | banking investment
budgeting = Budget Challenge | coin piggy-bank calculator | union
marketing = Marketing | burst megaphone target | brand sales
case-study = Case Study | plaque magnifier clipboard | analysis competition
business-plan = Business Plan | disc chart bulb contract | b-plan pitch
human-resources = Human Resources | tile people clipboard | hr recruitment
best-manager = Best Manager | shield briefcase star | leadership event
entrepreneurship = Entrepreneurship | sun rocket bulb coins | startup founder e-cell
auction = Player Auction | gem gavel ticket | ipl bidding
trade-fair = Trade Fair | gate stall gift | expo market bazaar
e-commerce = E-Commerce | tile cart phone
accounting = Accounting | plaque calculator contract | tally gst audit
placement = Placement Drive | seal handshake briefcase | campus recruitment offer
career-fair = Career Fair | sun briefcase compass people | job mela
mock-interview = Mock Interview | hexagon chat clipboard | personal interview practice
group-discussion = Group Discussion | flower people chat | gd
leadership = Leadership | shield mountain people star | leader training
hotel-management = Hospitality | coin cloche chef-hat | hotel management catering
tourism = Travel and Tourism | disc plane compass
logistics = Supply Chain | hexagon truck location
economics = Economics | gem pie-chart globe
corporate-training = Corporate Training | plaque presentation people target | employee skill
digital-marketing = Digital Marketing | burst phone megaphone growth | seo social media
'''),
    *emblems('Service pictures', '''
blood-donation = Blood Donation | seal blood heart-hand
eye-donation = Eye Donation | disc eye heart | vision
beach-clean-up = Beach Clean-up | coin broom bin water | sea coast lake
cleanliness-drive = Cleanliness Drive | sun bin broom | swachh bharat
village-camp = Village Camp | gate home tree people | rural outreach unnat bharat
health-camp = Health Camp | shield stethoscope health-cross | free medical check-up
elder-care = Elder Care | flower elder home
teach-a-child = Teach a Child | tile book pencil apple | literacy school education
food-donation = Food Donation | seal bowl heart | annadana hunger
clothes-donation = Clothes Donation | gem shirt heart-hand | vastra daan
animal-welfare = Animal Welfare | flower paw heart | stray pet
disaster-relief = Disaster Relief | burst lifebuoy first-aid home | flood earthquake
road-safety = Road Safety | shield traffic-light car | helmet traffic
anti-drug = Anti-Drug Drive | hexagon no-drugs megaphone | nasha mukt
women-safety = Women's Safety | seal shield-heart venus | self defence
voter-awareness = Voter Awareness | disc ballot-box check | sveep election
water-conservation = Save Water | gate tap water | jal shakti
plastic-free = Plastic-Free Campus | coin no-plastic recycle
energy-saving = Save Energy | sun plug bulb leaf | electricity
ncc-parade = NCC Parade | shield beret flag medal | march drill
nss-camp = NSS Camp | gate tent people sun | special camp volunteers
fundraiser = Fundraiser | flower coins heart-hand | charity
volunteer = Volunteer Thanks | sun raised-hand people | thank you
cancer-awareness = Cancer Awareness | flower ribbon heart
environment-day = Environment Day | seal globe leaf tree | earth green
digital-literacy = Digital Literacy | tile laptop book | computer
organ-donation = Organ Donation | gem heartbeat heart-hand
self-defence = Self-Defence Training | burst karate shield-heart
'''),
    *emblems('Festival pictures', '''
kannada-rajyotsava = Kannada Rajyotsava | sun flag lamp gopuram | karnataka november
independence-day = Independence Day | seal flag dove | august 15 patriotic
republic-day = Republic Day | gate monument flag | january 26 constitution
ugadi = Ugadi | flower kalash toran | new year gudi padwa
dasara = Dasara | plaque elephant gopuram | mysuru dussehra
deepavali = Deepavali | flower lamp fireworks | diwali lights
ganesh-festival = Ganesh Festival | gate modak bell-temple | ganesha chaturthi
onam = Onam | disc snake-boat umbrella-festival | kerala pookalam
pongal = Pongal | sun sugarcane-pot sun | harvest tamil
sankranti = Sankranti Kites | coin kite sun | makara uttarayan
holi = Holi Celebration | burst gulal balloons | colours
christmas = Christmas Carols | gate christmas-tree bell-temple gift
new-year = New Year | disc fireworks clock | party
eid = Eid Celebration | gate crescent lantern | ramadan iftar
navaratri = Navaratri | flower folk-dancer rangoli | garba golu
teachers-day = Teachers' Day | seal apple board
womens-day = Women's Day | flower venus marigold | march 8
childrens-day = Children's Day | sun balloons kite | november 14
engineers-day = Engineers' Day | hexagon hard-hat gears ruler | visvesvaraya
science-day = National Science Day | disc atom flask | february 28 raman
freshers-day = Freshers' Day | burst backpack balloons | welcome party
farewell = Farewell | gate cap envelope | send-off seniors
annual-day = Annual Day | plaque curtain star | gathering
college-fest = College Fest | burst fireworks music ticket | inter college
yoga-day = Yoga Day | sun yoga lotus | june 21
music-day = Music Day | coin guitar music
heritage-day = World Heritage Day | plaque gopuram monument
army-day = Armed Forces Tribute | shield medal flag | kargil soldiers defence
foundation-day = Foundation Day | seal college lamp | anniversary jubilee
international-day = International Day | disc globe plane dove | culture exchange
constitution-day = Constitution Day | plaque scales contract | samvidhan law
gandhi-jayanti = Gandhi Jayanti | coin dove broom | october 2 peace
'''),
    *emblems('Award pictures', '''
runner-up = Runner-up Shield | shield trophy medal | second place
medal-set = Medal Ceremony | sun medal podium | gold silver bronze
podium = Winners' Podium | hexagon podium trophy star | first second third
star-performer = Star Performer Award | burst star microphone | best
crown = King and Queen of the Fest | gem crown star | mr ms title
best-team = Best Team | shield people trophy | group teamwork
organiser = Organiser's Thanks | tile clipboard people | committee coordinator
judge = Judge's Thanks | seal gavel star | jury
speaker = Speaker's Thanks | disc microphone presentation | guest resource person
mentor = Mentor's Thanks | sun compass bulb | guide
sponsor = Sponsor's Thanks | coin handshake star | partner donor
appreciation = Token of Appreciation | flower gift heart | thank you gratitude
student-of-the-year = Student of the Year | seal cap star trophy
innovation-award = Innovation Award | hexagon bulb gear | invention patent
best-volunteer = Best Volunteer | gem heart-hand medal
rising-star = Rising Star | gate rocket star | newcomer
lifetime-achievement = Lifetime Achievement | plaque trophy crown | honour veteran
'''),
]
