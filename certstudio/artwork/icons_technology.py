"""certstudio/artwork/icons_technology.py — icons for technology, study and science (UPG-803)."""
from ._geo import leaf, place, regular, rounded, turn
from ._icon import box, circle, glow, icon, ink, spots, trim

TECH, STUDY, SCIENCE = 'Technology icons', 'Study icons', 'Science and health icons'


def gear(cx, cy, teeth, outer, inner):
    """A cog's outline."""
    points = []
    for i in range(teeth):
        for shift, r in ((-0.30, inner), (-0.19, outer), (0.19, outer), (0.30, inner)):
            points.append(regular(cx, cy, 1, r, 360 / teeth * (i + shift) - 90)[0])
    return rounded(points, 1.2)


ART = [
    # ── Technology ──────────────────────────────────────────────────────────
    icon('laptop', 'Laptop', 'computer notebook software', TECH, glow(box(16, 18, 32, 20, 1)),
         ink(box(11, 13, 42, 30, 3), 'M4 51H60'),
         ink('M27 51H37', width=5)),
    icon('code', 'Code window', 'programming software developer html hackathon', TECH,
         glow('M6 14a4 4 0 0 1 4-4H54a4 4 0 0 1 4 4V20H6Z'),
         ink(box(6, 10, 52, 44, 4), 'M6 20H58M23 30L16 37L23 44M41 30L48 37L41 44M35 28L29 46'),
         spots((12, 15), (18, 15), (24, 15), r=1.5)),
    icon('robot', 'Robot', 'ai artificial intelligence machine', TECH, glow(box(18, 24, 28, 14, 7)),
         ink(box(12, 17, 40, 28, 7), 'M32 17V9M6 27V36M58 27V36M22 45V54H42V45'), spots((32, 7), r=3),
         spots((25, 31), (39, 31), r=2.6)),
    icon('chip', 'Chip', 'processor electronics computer vlsi hardware', TECH, glow(box(24, 24, 16, 16, 2)),
         ink(box(16, 16, 32, 32, 4), ''.join(f'M{v} 16V7M{v} 57V48M7 {v}H16M48 {v}H57' for v in (24, 32, 40)))),
    icon('gear', 'Gear', 'engineering settings machine mechanical', TECH, glow(circle(32, 32, 8)),
         ink(gear(32, 32, 8, 26, 20), circle(32, 32, 8))),
    icon('gears', 'Two gears', 'engineering machine mechanical process', TECH,
         glow(circle(24, 26, 6), circle(46, 46, 4)),
         ink(gear(24, 26, 8, 19, 14.5), circle(24, 26, 6), width=2.8), ink(gear(47, 47, 7, 12.5, 9.2), width=2.8)),
    icon('rocket', 'Rocket', 'space launch startup', TECH, glow('M26 48Q32 62 38 48Z', circle(32, 26, 5)),
         ink('M32 5C42 13 45 26 41 44H23C19 26 22 13 32 5Z', circle(32, 26, 5),
             'M22 32L13 41V52L24 45M42 32L51 41V52L40 45')),
    icon('cloud', 'Cloud', 'computing storage server online', TECH, glow('M32 58L23 47H29V35H35V47H41Z'),
         ink('M20 45H17A12 12 0 0 1 16 21A17 17 0 0 1 48 20A12.6 12.6 0 0 1 47 45H44')),
    icon('database', 'Database', 'data storage server big data', TECH,
         glow('M12 14A20 7.5 0 0 1 52 14A20 7.5 0 0 1 12 14Z'),
         ink('M12 14A20 7.5 0 0 1 52 14A20 7.5 0 0 1 12 14V50A20 7.5 0 0 0 52 50V14M12 26A20 7.5 0 0 0 52 26M12 38A20 '
             '7.5 0 0 0 52 38')),
    icon('phone', 'Phone', 'mobile app smartphone android', TECH, glow(box(22, 14, 20, 32)),
         ink(box(17, 5, 30, 54, 5), 'M17 14H47M17 46H47'),
         spots((32, 52.6), r=2)),
    icon('wifi', 'Wireless', 'wifi network signal internet iot', TECH, glow(circle(32, 50, 5)),
         ink('M8 25A35 35 0 0 1 56 25M15.5 34A24 24 0 0 1 48.5 34M23 42.5A13 13 0 0 1 41 42.5', width=4)),
    icon('lock', 'Padlock', 'cyber security safe password', TECH, glow(box(12, 28, 40, 30, 5)),
         ink(box(12, 28, 40, 30, 5), 'M20 28V19A12 12 0 0 1 44 19V28M32 44V49'), spots((32, 41), r=3.4)),
    icon('drone', 'Drone', 'uav flying quadcopter', TECH, glow(box(23, 26, 18, 13, 4)),
         ink(box(23, 26, 18, 13, 4),
             'M23 30L12 25M41 30L52 25M12 25V18M52 25V18M4 18H20M44 18H60M26 39L21 51M38 39L43 51M15 51H26M38 51H49'),
         spots((32, 33), r=2.4)),
    icon('vr', 'Headset', 'virtual reality vr goggles augmented', TECH, glow(circle(20, 35, 5), circle(44, 35, 5)),
         ink('M12 21H52A6 6 0 0 1 58 27V43A6 6 0 0 1 52 49H43C38 49 37 42 32 42C27 42 26 49 21 49H12A6 6 0 0 1 6 '
             '43V27A6 6 0 0 1 12 21Z'
             'M16 21C18 12 46 12 48 21')),
    icon('gamepad', 'Gamepad', 'game esports gaming controller play', TECH,
         glow(circle(44, 28, 3.4), circle(50, 35, 3.4)),
         ink('M20 17H44C55 17 59 30 60 43C60 52 50 53 46 45L43 41H21L18 45C14 53 4 52 4 43C5 30 9 17 20 17ZM20 '
             '25V35M15 30H25')),
    icon('network', 'Connected nodes', 'nodes connect blockchain graph', TECH, glow(circle(32, 32, 8)),
         ink(circle(32, 32, 8), circle(11, 14, 5.5), circle(53, 14, 5.5), circle(11, 50, 5.5), circle(53, 50, 5.5),
             'M15.2 17.6L25.8 26.8M48.8 17.6L38.2 26.8M15.2 46.4L25.8 37.2M48.8 46.4L38.2 37.2')),
    icon('terminal', 'Command line', 'terminal programming coding linux', TECH,
         glow('M6 14a4 4 0 0 1 4-4H54a4 4 0 0 1 4 4V19H6Z'),
         ink(box(6, 10, 52, 44, 4), 'M15 28L24 36L15 44M30 44H42')),
    icon('car', 'Car', 'automobile vehicle electric mechanical', TECH, glow('M18 29L22 19H42L46 29Z'),
         ink('M8 47V35Q8 30 14 29L19 17H45L50 29Q56 30 56 35V47ZM14 29H50M11 47V53H18V47M46 47V53H53V47'),
         spots((17, 38), (47, 38), r=3)),
    icon('crane', 'Tower crane', 'civil construction building engineering', TECH, glow(box(40, 34, 14, 11)),
         ink('M20 58V8L58 18H6V24H58M20 8L6 18M12 58H28M47 24V34', box(40, 34, 14, 11),
             'M20 32L28 40M20 48L28 40M28 24V58', width=2.6)),

    # ── Study ───────────────────────────────────────────────────────────────
    icon('book', 'Open book', 'reading library education literature', STUDY,
         glow('M32 17C40 11 50 10 58 12V48C50 46 40 47 32 53Z'),
         ink('M32 17C24 11 14 10 6 12V48C14 46 24 47 32 53C40 47 50 46 58 48V12C50 10 40 11 32 17ZM32 17V53M13 21C18 '
             '20.5 22 21.5 26 24M13 30'
             'C18 29.5 22 30.5 26 33')),
    icon('books', 'Books', 'library reading pile education', STUDY, glow(box(12, 24, 34, 16)),
         ink(box(8, 40, 44, 14, 2), box(12, 24, 42, 16, 2), box(8, 10, 38, 14, 2), 'M16 40V54M46 24V40M15 10V24')),
    icon('cap', 'Graduation cap', 'degree convocation student graduate', STUDY,
         glow('M16 31V44C22 51 42 51 48 44V31L32 39Z'),
         ink('M32 13L60 26L32 39L4 26ZM16 32V44C22 51 42 51 48 44V32M55 29V45'), spots((55, 48), r=3)),
    icon('quill', 'Quill', 'feather pen writing literature poem essay', STUDY,
         glow('M56 6C34 8 20 22 18 44C38 42 52 28 56 6Z'),
         ink('M56 6C34 8 20 22 18 44C38 42 52 28 56 6ZM40 23L10 55M8 58H40')),
    icon('pencil', 'Pencil', 'drawing writing design edit', STUDY, glow('M38 14L50 26L22 54L10 42Z'),
         ink('M44 8Q47 5 50 8L56 14Q59 17 56 20L22 54L6 58L10 42ZM38 14L50 26')),
    icon('certificate', 'Certificate', 'diploma award document', STUDY, glow(circle(44, 40, 8)),
         ink('M33 46H9A3 3 0 0 1 6 43V13A3 3 0 0 1 9 10H55A3 3 0 0 1 58 13V43A3 3 0 0 1 55 46M15 20H49M15 28H31',
             circle(44, 40, 8),
             'M39 46V58L44 54L49 58V46')),
    icon('college', 'College building', 'university school institution pillars', STUDY, glow('M32 7L57 22H7Z'),
         ink('M32 7L57 22H7ZM6 56H58M10 50H54M15 22V50M26 22V50M38 22V50M49 22V50')),
    icon('backpack', 'School bag', 'backpack student children', STUDY, glow(box(19, 36, 26, 14, 3)),
         ink('M14 28A18 18 0 0 1 50 28V52A4 4 0 0 1 46 56H18A4 4 0 0 1 14 52ZM25 11V8A3 3 0 0 1 28 5H36A3 3 0 0 1 39 '
             '8V11M24 24H40',
             box(19, 36, 26, 14, 3), 'M14 34H9V50H14M50 34H55V50H50')),
    icon('bulb', 'Light bulb', 'idea innovation creative thinking', STUDY,
         glow('M32 14A15 15 0 0 0 22 40Q25 43 25 46H39Q39 43 42 40A15 15 0 0 0 32 14Z'),
         ink('M32 11A18 18 0 0 0 20.5 42.5Q24 45.5 24 49H40Q40 45.5 43.5 42.5A18 18 0 0 0 32 11ZM26 55H38M32 4V4.1M10 '
             '11L12 13M54 11L52 13'
             'M4 29H7M57 29H60')),
    icon('board', 'Blackboard', 'teaching class lecture training workshop', STUDY,
         glow('M20 34L28 26L34 31L44 20V38H20Z'),
         ink(box(6, 8, 52, 38, 3), 'M32 46V50M32 50L20 59M32 50L44 59M18 31L27 24L34 29L46 17')),
    icon('magnifier', 'Magnifying glass', 'search research study find', STUDY, glow(circle(27, 27, 13)),
         ink(circle(27, 27, 19), 'M41 41L57 57'),
         ink('M46 46L57 57', width=6)),
    icon('calculator', 'Calculator', 'mathematics sums accounts commerce', STUDY, glow(box(19, 13, 26, 11, 1)),
         ink(box(12, 5, 40, 54, 5), box(19, 13, 26, 11, 1)),
         spots(*[(x, y) for x in (21, 32, 43) for y in (33, 42, 51)], r=2.5)),
    icon('ruler', 'Set square and ruler', 'geometry drawing architecture mathematics design', STUDY,
         glow('M22 56V27L51 56ZM29 44V49H34Z'),
         ink('M22 58V22L58 58ZM30 42V50H38ZM6 6H15V58H6ZM6 16H10M6 26H10M6 36H10M6 46H10')),
    icon('puzzle', 'Puzzle piece', 'quiz logic problem solving', STUDY,
         glow('M10 20H22C17 9 35 9 30 20H44V34C55 29 55 47 44 42V56H10Z'),
         ink('M10 20H22C16 7 36 7 30 20H44V34C57 28 57 48 44 42V56H10V43C20 48 20 30 10 34Z')),
    icon('question', 'Quiz', 'question answer ask', STUDY,
         glow('M13 8H51A5 5 0 0 1 56 13V41A5 5 0 0 1 51 46H36L25 57V46H13A5 5 0 0 1 8 41V13A5 5 0 0 1 13 8Z'),
         ink('M13 8H51A5 5 0 0 1 56 13V41A5 5 0 0 1 51 46H36L25 57V46H13A5 5 0 0 1 8 41V13A5 5 0 0 1 13 8Z',
             'M26 21A6.5 6.5 0 1 1 34 27Q32 28 32 31'),
         spots((32, 37.5), r=2.2)),

    # ── Science and health ──────────────────────────────────────────────────
    icon('atom', 'Atom', 'physics science nuclear', SCIENCE, glow(circle(32, 32, 5.5)),
         ink(*[turn('M60 32A28 10.5 0 0 1 4 32A28 10.5 0 0 1 60 32Z', a, 32, 32) for a in (0, 60, 120)], width=2.8)),
    icon('flask', 'Flask', 'chemistry laboratory experiment science', SCIENCE,
         glow('M20 38H44L52 53Q53 56 50 56H14Q11 56 12 53Z'),
         ink('M22 6H42M26 6V24L10 52Q8 58 14 58H50Q56 58 54 52L38 24V6M19 37H45'), spots((28, 46), (36, 51), r=2)),
    icon('test-tubes', 'Test tubes', 'chemistry laboratory biology science', SCIENCE,
         glow('M13 32H23V48A5 5 0 0 1 13 48Z', 'M41 24H51V48A5 5 0 0 1 41 48Z'),
         ink('M9 7H27M12 7V48A6 6 0 0 0 24 48V7M37 7H55M40 7V48A6 6 0 0 0 52 48V7M12 32H24M40 24H52M4 58H60')),
    icon('microscope', 'Microscope', 'biology laboratory research science', SCIENCE,
         glow(place(box(-6, -13, 12, 24, 2), 27, 22, -25)),
         ink(place(box(-6, -13, 12, 24, 2) + box(-3.5, -19, 7, 6) + 'M-3.5 11V16H3.5V11', 27, 22, -25),
             'M37 16C58 20 58 48 40 54M10 58H54M20 47H38M29 47V58')),
    icon('dna', 'Dna', 'genetics biology biotechnology gene helix', SCIENCE,
         trim('M24 11H40M22.5 18H41M23 46H41M24 53H40M27 26H37M27 38H37'),
         ink('M20 4C20 22 44 24 44 40C44 48 42 54 42 60M44 4C44 22 20 24 20 40C20 48 22 54 22 60')),
    icon('telescope', 'Telescope', 'astronomy stars space', SCIENCE, glow('M8 35L42 15L48 26L14 45Z'),
         ink('M8 35L42 15L48 26L14 45ZM42 15L49 11L57 25L50 29ZM8 35L5 37L10 47L14 45M30 38L18 59M32 37L44 59'
             'M31 38V48'), spots((10, 12), (22, 8), r=1.8)),
    icon('planet', 'Planet', 'space astronomy saturn science', SCIENCE, glow(circle(32, 32, 15)),
         ink(circle(32, 32, 15), 'M18.5 26C8 32 2 40 5 44C10 50 28 42 40 34C52 26 62 16 58 12C55 9 47 11 40 15'),
         spots((12, 14), (50, 52), r=1.8)),
    icon('magnet', 'Magnet', 'physics force science', SCIENCE, glow('M8 8H22V18H8ZM42 8H56V18H42Z'),
         ink('M8 8H22V32A10 10 0 0 0 42 32V8H56V32A24 24 0 0 1 8 32ZM8 18H22M42 18H56')),
    icon('molecule', 'Molecule', 'chemistry structure compound', SCIENCE, glow(circle(32, 30, 9), circle(12, 48, 6)),
         ink(circle(32, 30, 9), circle(12, 48, 6), circle(52, 46, 6), circle(46, 10, 5),
             'M24.5 36L16.5 43.5M39.5 35.5L47 42M36.5 22L43 14.2')),
    icon('stethoscope', 'Stethoscope', 'doctor medical nursing health hospital', SCIENCE, glow(circle(49, 33, 6)),
         ink('M16 7H11V22A13 13 0 0 0 37 22V7H32M24 35V44A12.5 12.5 0 0 0 49 44V39', circle(49, 33, 6))),
    icon('heartbeat', 'Heartbeat', 'medical health cardiology pulse care', SCIENCE,
         glow('M32 56C10 41 6 31 6 23A13 13 0 0 1 32 18A13 13 0 0 1 58 23C58 31 54 41 32 56Z'),
         ink('M32 56C10 41 6 31 6 23A13 13 0 0 1 32 18A13 13 0 0 1 58 23C58 31 54 41 32 56Z'
             'M8 33H22L27 24L34 42L39 33H56')),
    icon('syringe', 'Syringe', 'vaccine injection medical nursing', SCIENCE, glow(place('M-7 2H7V20H-7Z', 34, 30, 45)),
         ink(place('M-7 -12H7V20H-7ZM-11 -12H11M0 -12V-26M-7 -26H7M0 20V36M-7 -2H-2M-7 6H-2', 34, 30, 45))),
    icon('capsule', 'Medicine', 'capsule pill pharmacy tablet', SCIENCE,
         glow(place('M-10 0H10V12A10 10 0 0 1 -10 12Z', 26, 34, 45)),
         ink(place('M-10 0H10M-10 -12A10 10 0 0 1 10 -12V12A10 10 0 0 1 -10 12Z', 26, 34, 45), circle(48, 46, 10),
             'M42 46H54')),
    icon('tooth', 'Tooth', 'dental dentist oral', SCIENCE, glow('M20 14C12 14 11 24 14 32L20 22L28 17Z'),
         ink('M32 13C22 5 8 9 8 24C8 34 14 38 15 46C16 54 18 59 22 58C27 57 25 42 32 42C39 42 37 57 42 58C46 59 48 54 '
             '49 46C50 38 56 34 56 24C56 9 42 5 32 13Z'
             'M26 16Q32 20 38 16')),
    icon('health-cross', 'Health cross', 'medical first aid hospital clinic', SCIENCE, glow(circle(32, 32, 20)),
         ink('M25 6H39V25H58V39H39V58H25V39H6V25H25Z')),
    icon('microbe', 'Microbe', 'virus bacteria microbiology biology', SCIENCE, glow(circle(32, 32, 14)),
         ink(circle(32, 32, 16), *[turn('M32 16V7M28 6H36', a, 32, 32) for a in range(0, 360, 45)], width=2.8),
         spots((27, 28), (38, 31), (30, 38), r=2.2)),
    icon('eye', 'Eye', 'vision optometry sight look', SCIENCE, glow(circle(32, 32, 9)),
         ink('M4 32C14 16 50 16 60 32C50 48 14 48 4 32Z', circle(32, 32, 9)), spots((32, 32), r=3)),
    icon('plant-lab', 'Plant science', 'botany agriculture seedling biotechnology', SCIENCE,
         glow(place(leaf(19, 11), 32, 32, -38), place(leaf(15, 9), 32, 36, -145)),
         ink(place(leaf(19, 11), 32, 32, -38), place(leaf(15, 9), 32, 36, -145), 'M32 46V32M17 46H47L43 58H21Z')),
]
