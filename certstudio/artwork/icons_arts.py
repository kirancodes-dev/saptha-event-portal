"""certstudio/artwork/icons_arts.py — icons for sport, music, stage, art and Indian culture (UPG-803)."""
from ._geo import around, leaf, petal, place, poly, scallops, star
from ._icon import box, circle, glow, icon, ink, solid, spots, trim
from ._motif import lotus

SPORT, STAGE, INDIA = 'Sport icons', 'Music and arts icons', 'Indian culture icons'
LIMB = 5.4


def body(head, *limbs):
    """A figure of thick round strokes: a head and its limbs."""
    return [ink(*limbs, width=LIMB), spots(head, r=5)]


ART = [
    # ── Sport ───────────────────────────────────────────────────────────────
    icon('football', 'Football', 'soccer ball goal', SPORT, glow(poly(star(32, 32, 5, 10, 8.1))),
         ink(circle(32, 32, 26), poly([(32, 22), (41.5, 29), (37.900, 40), (26.100, 40), (22.500, 29)]),
             'M32 22V13L24 7.500M32 13L40 7.500M41.500 29L50 26L57 31M50 26L52 16.500M37.900 40L43.500 48L40 '
             '56.500M43.500 48L52.500 47'
             'M26.100 40L20.500 48L24 56.500M20.500 48L11.500 47M22.500 29L14 26L7 31M14 26L12 16.500', width=2.6)),
    icon('cricket', 'Cricket', 'bat ball wicket', SPORT, glow(circle(48, 47, 9)),
         ink(place('M-6 -8Q-6 -11 -3 -12V-26H3V-12Q6 -11 6 -8V22Q6 26 0 26Q-6 26 -6 22Z', 25, 33, 38),
             circle(48, 47, 9), 'M43.500 41Q48 47 45 54.500'),
         ink(place('M0 -25V-13', 25, 33, 38), width=5)),
    icon('stumps', 'Stumps', 'cricket wicket bails', SPORT, glow(circle(52, 48, 7)),
         ink('M14 14V58M27 14V58M40 14V58', width=4.4), trim('M12 9H26M29 9H42', width=4), ink('M6 58H60')),
    icon('basketball', 'Basketball', 'ball hoop court', SPORT, glow(circle(32, 32, 26)),
         ink(circle(32, 32, 26), 'M6 32H58M32 6V58M13.500 14C25 22 25 42 13.500 50M50.500 14C39 22 39 42 50.500 50')),
    icon('volleyball', 'Volleyball', 'ball net throwball', SPORT,
         glow('M32 32C36 18 32 8 26 6.700C10 11 4 24 7 38C14 30 23 28 32 32Z'),
         ink(circle(32, 32, 26),
             'M32 32C36 20 33 10 26 6.700M32 32C20 27 11 31 7 38M32 32C32 45 40 52 48 52.500M43 9C46 20 42 28 32 32'
             'M57 39'
             'C48 44 38 42 32 32M12 48.500C15 40 22 34 32 32')),
    icon('badminton', 'Badminton', 'shuttlecock racket', SPORT, glow('M23 43H41V47A9 9 0 0 1 23 47Z'),
         ink('M23 43H41V47A9 9 0 0 1 23 47ZM23 43L12 12L20 7L26 12L32 6L38 12L44 7L52 12L41 43M28.500 43L22 14M35.500 '
             '43L42 14M16.500 25H47.500')),
    icon('tabletennis', 'Table tennis', 'ping pong paddle bat', SPORT, glow('M13 13A18 18 0 0 1 44 40L36 47L9 20Z'),
         ink('M9 20C14 6 32 4 42 14C52 24 50 38 44 42Q40 46 35 45L30 40L16 56Q12 60 8.500 56Q5 52 9 48L24 34L19 29Q8 '
             '24 9 20ZM24 34L30 40'),
         ink(circle(52, 51, 5))),
    icon('tennis', 'Tennis', 'racket ball lawn', SPORT, glow(circle(51, 50, 7)),
         ink(place('M0 -29A13.500 17 0 0 1 0 5A13.500 17 0 0 1 0 -29ZM0 5V28M-7 -26V2M0 -29V5M7 -26V2M-13 -17H13'
                   'M-13 -8H13', 26, 34, -35), width=2.4),
         ink(place('M0 12V28', 26, 34, -35), width=5.5)),
    icon('hockey', 'Hockey', 'stick ball field', SPORT, glow(circle(49, 52, 6)),
         ink('M42 5L24 47Q22 52 17 50Q12 48 10 43', width=6), trim('M42 5L36.500 18', width=3)),
    icon('chess', 'Chess', 'knight horse strategy board game', SPORT,
         glow('M18 48C18 38 30 36 30 27L22 30L16 26L27 12L30 6C46 8 50 26 46 48Z'),
         ink('M18 48C18 38 30 36 30 27L22 31L15 26L27 12L30 5C46 8 50 26 46 48Z'
             'M12 58H52V54Q52 48 46 48H18Q12 48 12 54Z'), spots((30, 18), r=2)),
    icon('carrom', 'Carrom', 'board striker indoor game', SPORT, glow(circle(32, 32, 8)),
         ink(box(6, 6, 52, 52, 4), box(16, 16, 32, 32), circle(32, 32, 8), width=2.8),
         spots((12, 12), (52, 12), (12, 52), (52, 52), r=2.8)),
    icon('archery', 'Archery', 'target arrow aim bullseye goal', SPORT, glow(circle(29, 35, 8)),
         ink('M42 13.500A25 25 0 1 0 51 22.500M35 23A14 14 0 1 0 41 29M29 35L52 12M46 18V10L53 4V11L60 11L54 18Z')),
    icon('dumbbell', 'Dumbbell', 'gym fitness weight lifting strength', SPORT,
         glow(box(12, 18, 9, 28, 2), box(43, 18, 9, 28, 2)),
         ink(box(12, 18, 9, 28, 2), box(43, 18, 9, 28, 2), 'M21 32H43M6 25V39M58 25V39')),
    icon('cycling', 'Cycling', 'bicycle cycle rally', SPORT, trim(circle(15, 42, 5), circle(49, 42, 5)),
         ink(circle(15, 42, 11), circle(49, 42, 11),
             'M15 42L25 23H42L31 42ZM25 23L31 42M42 23L49 42M42 23L40 15H47M20 20H29')),
    icon('whistle', 'Whistle', 'referee umpire start', SPORT, glow(circle(22, 40, 7)),
         ink('M22 24H58V34H40Q40 56 22 56A16 16 0 0 1 22 24ZM34 24V30', circle(22, 40, 7),
             'M42 16L46 8M34 15V7M50 18L57 12')),
    icon('stopwatch', 'Stopwatch', 'timer race time clock', SPORT, glow('M32 37V21A16 16 0 0 1 48 37Z'),
         ink(circle(32, 37, 21), 'M27 6H37M32 6V16M49 16L53 20M32 37V25')),
    icon('podium', 'Podium', 'winners first second third places', SPORT, glow(box(23, 24, 18, 32)),
         ink('M5 56V38H23V24H41V44H59V56ZM23 38V56M41 44V56M30 32L33 30V40'), solid(poly(star(32, 11, 5, 8.5, 3.6)))),
    icon('runner', 'Runner', 'athletics race sprint marathon', SPORT, trim('M4 60H60M3 22H12M2 30H9', width=3),
         *body((41, 9), 'M37 19L30 34L42 40L38 53M30 34L23 46L10 46M37 19L46 28L55 23M37 19L25 20L19 29')),
    icon('kabaddi', 'Kabaddi', 'players raid tackle indian', SPORT, trim('M4 61H60', width=3),
         *body((18, 13), 'M20 23L15 37L25 43V56M15 37L10 47L4 55M20 24L33 24M20 24L10 30'),
         *body((49, 19), 'M46 28L51 40L42 45V56M51 40L56 48L60 56M46 29L37 35M46 29L56 31')),
    icon('swimmer', 'Swimmer', 'swimming pool water', SPORT, trim('M4 56Q11 50 18 56T32 56T46 56T60 56'),
         *body((49, 29), 'M12 40L34 28L24 18L36 11'), ink('M4 47Q11 41 18 47T32 47T46 47T60 47')),
    icon('yoga', 'Yoga', 'meditation asana health sitting calm', SPORT, glow(circle(32, 30, 24)),
         *body((32, 13), 'M32 24V41M32 25L20 34L14 45M32 25L44 34L50 45M10 55L32 44L54 55M10 55H26M54 55H38')),
    icon('karate', 'Martial arts', 'karate judo kick taekwondo', SPORT, trim('M23 30H32', width=4.4),
         *body((21, 11), 'M24 21L27 35L54 22M27 35L20 46L24 58M24 22L36 25M24 22L13 27L18 34')),
    icon('weightlifter', 'Weightlifter', 'strength power gym', SPORT, trim('M8 6V20M56 6V20', width=5),
         *body((32, 21), 'M32 32V42L20 48V58M32 42L44 48V58M32 32L18 26V13M32 32L46 26V13'), ink('M8 13H56')),

    # ── Music, stage, art ───────────────────────────────────────────────────
    icon('microphone', 'Microphone', 'singing speech anchor voice', STAGE, glow(box(22, 6, 20, 32, 10)),
         ink(box(22, 6, 20, 32, 10), 'M13 28A19 19 0 0 0 51 28M32 47V58M22 58H42M22 22H28M22 29H28')),
    icon('stage-mic', 'Stage microphone', 'singing karaoke solo concert', STAGE, glow(circle(43, 21, 13)),
         ink(circle(43, 21, 13), 'M34 30L12 58L6 52L34 30M33.500 12.500L51.500 30.500M31 24L40 33')),
    icon('headphones', 'Headphones', 'dj music listen audio', STAGE,
         glow(box(8, 34, 12, 20, 5), box(44, 34, 12, 20, 5)),
         ink('M8 40V32A24 24 0 0 1 56 32V40', box(8, 34, 12, 20, 5), box(44, 34, 12, 20, 5))),
    icon('music', 'Music note', 'song melody concert', STAGE, glow('M22 12L52 6V17L22 23Z'),
         ink('M22 48V12L52 6V42M22 23L52 17'),
         solid(place(circle(0, 0, 8) + '', 15, 49), place(circle(0, 0, 8), 45, 43))),
    icon('guitar', 'Guitar', 'strings band acoustic music', STAGE, glow(place(circle(0, 12, 5), 25, 39, 45)),
         ink(place('M-3 -2V-32H3V-2C10 -2 11 6 8 10C13 15 12 26 0 26C-12 26 -13 15 -8 10C-11 6 -10 -2 -3 -2ZM-3 -32L-5 '
                   '-40H5L3 -32M-5 20H5', 27, 37, 45),
             place(circle(0, 11, 4.500), 27, 37, 45), width=2.8)),
    icon('violin', 'Violin', 'strings bow carnatic classical music', STAGE, glow(place('M-6 6H6V14H-6Z', 24, 40, 40)),
         ink(place('M-2.500 -4V-30H2.500V-4C9 -4 10 2 7 7C12 12 11 23 0 23C-11 23 -12 12 -7 7C-10 2 -9 -4 -2.500 -4ZM0 '
                   '-4V16M-5 -26H5', 24, 38, 40),
             'M59 28L30 60', width=2.8)),
    icon('tabla', 'Tabla', 'indian drums percussion classical music', STAGE,
         glow('M6 22A11 4.500 0 0 1 28 22A11 4.500 0 0 1 6 22ZM33 28A13 5 0 0 1 59 28A13 5 0 0 1 33 28Z'),
         ink('M6 22A11 4.500 0 0 1 28 22A11 4.500 0 0 1 6 22L4 52Q17 60 30 52L28 22M33 28A13 5 0 0 1 59 28A13 5 0 0 1 '
             '33 28C30 40 34 54 40 56H52C58 54 62 40 59 28'
             'M5 30L11 53L15 31L19 55L22 31L28 50M35 37L41 53L46 38L51 53L57 37', width=2.6),
             spots((17, 22), (47, 28), r=2.4)),
    icon('veena', 'Veena', 'indian strings classical carnatic music', STAGE,
         glow(circle(46, 41, 11), circle(16, 40, 7)),
         ink(circle(46, 41, 12), circle(16, 40, 7.500),
             'M4 20C2 13 11 11 11 18L58 36M6 25L36 37M4 20Q4 24 6 25M20 21L22 15M28 24L30 18M36 27L38 21M46 41L58 36'
             'M42 41H50')),
    icon('drum', 'Drum', 'dhol percussion beat festival', STAGE, glow('M8 22A24 8 0 0 1 56 22A24 8 0 0 1 8 22Z'),
         ink('M8 22A24 8 0 0 1 56 22A24 8 0 0 1 8 22V46A24 8 0 0 0 56 46V22M8 24L18 53L28 30L38 54L48 29L56 46M36 '
             '20L58 4M28 20L6 6')),
    icon('flute', 'Flute', 'bansuri bamboo wind indian classical music', STAGE,
         trim(place('M-20 0V.1M-12 0V.1', 32, 32, -35), width=4),
         ink(place('M-28 -4.500H28V4.500H-28ZM21 -4.500V4.500M-24 -4.500V4.500', 32, 32, -35)),
         spots(*[(32 + 0.82 * k, 32 - 0.57 * k) for k in (-12, -3, 6, 15)], r=2),
         glow('M46 44C46 40 52 40 54 36L56 38C56 44 50 44 50 48Z')),
    icon('piano', 'Piano', 'keyboard keys music', STAGE, glow('M6 14H58V24H6Z'),
         ink(box(6, 14, 52, 36, 3), 'M6 24H58M19 38V50M32 38V50M45 38V50'),
         solid(box(15.5, 24, 7, 15, 1), box(28.5, 24, 7, 15, 1), box(41.5, 24, 7, 15, 1))),
    icon('camera', 'Camera', 'photography photo picture', STAGE, glow(circle(32, 35, 11)),
         ink('M10 17H19L23 10H41L45 17H54A4 4 0 0 1 58 21V49A4 4 0 0 1 54 53H10A4 4 0 0 1 6 49V21A4 4 0 0 1 10 17Z',
             circle(32, 35, 11), 'M50 25V25.100'),
         ink(circle(32, 35, 4.5), width=2.4)),
    icon('video', 'Video camera', 'film short movie reels recording', STAGE, glow('M44 30L58 21V47L44 38Z'),
         ink(box(6, 24, 38, 28, 4), 'M44 33L58 23V53L44 43', circle(16, 14, 7), circle(33, 14, 7))),
    icon('film', 'Clapper board', 'film movie short direction cinema', STAGE, glow('M8 28H56V38H8Z'),
         ink('M8 28H56V54A3 3 0 0 1 53 57H11A3 3 0 0 1 8 54ZM8 28L6 18L52 7L54 17L8 28M17 15.500L24 24M29 12.500L36 '
             '21M41 9.500L48 18.500')),
    icon('palette', 'Palette', 'painting art colours drawing', STAGE,
         glow(circle(20, 24, 4.6), circle(34, 17, 4.6), circle(47, 25, 4.6), circle(17, 38, 4.6)),
         ink('M32 7C48 7 59 17 59 30C59 40 50 41 44 39C38 38 36 43 39 47C42 52 38 57 32 57C16 57 5 46 5 32'
             'C5 18 16 7 32 7Z')),
    icon('brush', 'Paint brush', 'painting art drawing colour', STAGE,
         glow('M8 56C14 54 10 44 18 39C25 36 31 43 28 49C24 57 14 58 8 56Z'),
         ink('M8 56C14 54 10 44 18 39C25 36 31 43 28 49C24 57 14 58 8 56ZM22 38L50 8Q54 4 57 7Q60 10 56 14L29 43')),
    icon('masks', 'Theatre masks', 'drama skit play acting', STAGE,
         glow('M5 11Q19 17 33 11V28C33 40 24 45 19 45C14 45 5 40 5 28Z'),
         ink('M5 11Q19 17 33 11V28C33 40 24 45 19 45C14 45 5 40 5 28ZM12 31Q19 39 26 31M39 22Q49 25 59 20V37C59 49 50 '
             '54 45 54C41 54 36 51 33 47M41 45Q46 39 52 43'),
         spots((13, 23), (25, 23), (45, 33), (54, 32), r=2.2)),
    icon('curtain', 'Stage', 'theatre curtain drama auditorium', STAGE,
         glow('M6 8H24C24 24 16 34 6 38ZM58 8H40C40 24 48 34 58 38Z'),
         ink('M4 8H60M6 8V52M58 8V52M24 8C24 24 16 34 6 38M40 8C40 24 48 34 58 38M4 52H60V58H4Z')),
    icon('scissors', 'Fashion', 'scissors tailoring design craft', STAGE, glow(circle(14, 47, 7), circle(38, 53, 7)),
         ink(circle(14, 47, 7), circle(38, 53, 7), 'M19 41L48 6M33 47L13 8M25 32V32.100M47 26H58M44 34H52M50 18H58')),
    icon('pottery', 'Pot', 'pottery clay craft art handmade', STAGE, trim('M14 34Q22 28 32 34T50 34', width=4),
         ink('M22 8H42M24 8C24 16 10 20 10 36C10 48 18 54 22 56H42C46 54 54 48 54 36C54 20 40 16 40 8M13 26H51'
             'M12 44H52')),
    icon('singer', 'Singer', 'singing voice stage solo performance', STAGE,
         trim('M46 22V58M39 58H53M46 16V20', width=3),
         *body((22, 12), 'M22 23V39L16 57M22 39L28 57M22 24L33 32L45 25M22 24L13 34L18 42')),

    # ── Indian culture ──────────────────────────────────────────────────────
    icon('lamp', 'Lamp', 'diya deepa deepavali inauguration light', INDIA,
         glow('M32 6C40 16 40 21 38 26C36 30 28 30 26 26C24 21 26 14 32 6Z'),
         ink('M32 6C40 16 40 21 38 26C36 30 28 30 26 26C24 21 26 14 32 6ZM6 36C14 34 20 38 32 38C44 38 50 34 58 36C56 '
             '50 46 54 32 54C18 54 8 50 6 36ZM24 58H40')),
    icon('samay', 'Standing lamp', 'deepa inauguration brass temple light', INDIA,
         glow('M17 4C21 9 21 13 17 14C13 13 13 9 17 4ZM47 4C51 9 51 13 47 14C43 13 43 9 47 4ZM32 2C36 7 36 11 32 12C28 '
              '11 28 7 32 2Z'),
         ink('M10 18C14 26 24 26 32 26C40 26 50 26 54 18ZM32 26V50M26 34H38M27 42H37M18 58C18 52 26 50 32 50C38 50 46 '
             '52 46 58Z')),
    icon('lotus', 'Lotus sign', 'flower padma kamala', INDIA,
         *[[place(part[0], 0, 0), 1 - part[1], None, 0] for part in lotus(32, 49, 39, 1, 0)],
         trim('M16 56H48')),
    icon('toran', 'Mango leaves', 'toran festival door ugadi pongal', INDIA,
         glow(*[place(leaf(24 - abs(k) * 2, 8), 32 + 12 * k, 17 + abs(k), 90) for k in (-1, 1)]),
         ink('M4 12Q32 24 60 12', *[place(leaf(26 - abs(k) * 2.5, 9), 32 + 12 * k, 18 - abs(k) * 1.6, 90)
                                    for k in (-2, -1, 0, 1, 2)], width=2.6),
         trim('M32 28V34M8 24V28M56 24V28', width=2.4)),
    icon('peacock-feather', 'Peacock feather', 'mor pankh krishna bird', INDIA,
         glow('M30 10C40 14 42 24 34 32C24 30 22 18 30 10Z'),
         ink('M30 4C46 8 50 26 36 38C20 36 14 16 30 4ZM35 38C36 46 32 54 24 60M41 38L50 40M42 33L54 32M28 38L20 42M23 '
             '33L12 35M36 46L44 49M33 51L25 50', width=2.8),
         solid('M31 15C36 18 36 23 33 26C28 24 28 19 31 15Z')),
    icon('elephant', 'Elephant', 'gaja animal royal mysuru dasara', INDIA, glow('M24 15H44L46 30H22Z'),
         ink('M10 26C10 18 16 13 24 14H44C54 14 58 22 58 32V52H48V41H34V52H24V40C20 40 18 38 17 36V44C17 52 7 52 7 '
             '45M10 26C8 34 10 38 7 45M22 18'
             'C28 22 28 32 22 34M58 26L61 36'), spots((15, 24), r=1.9)),
    icon('gopuram', 'Temple tower', 'gopuram south indian architecture hampi', INDIA,
         glow('M22 58V48A10 10 0 0 1 42 48V58Z'),
         ink('M8 58H56M10 58L14 42H50L54 58M16 42L20 30H44L48 42M22 30L25 19H39L42 30M27 19L29 11H35L37 19M32 11V5M22 '
             '58V52A10 9 0 0 1 42 52V58')),
    icon('rangoli', 'Rangoli', 'kolam floor drawing festival flower', INDIA,
         glow(around(place(petal(13, 8), 32, 26, -90), 8, 32, 32)),
         ink(around('M32 32C24 20 27 9 32 5C37 9 40 20 32 32Z', 8, 32, 32), width=2.4),
         spots(*[(32 + 27 * x, 32 + 27 * y) for x, y in (
             (0.38, 0.92), (0.92, 0.38), (-0.38, 0.92), (-0.92, 0.38), (0.38, -0.92), (0.92, -0.38), (-0.38, -0.92),
             (-0.92, -0.38))], r=1.6)),
    icon('kalash', 'Kalash', 'pot coconut auspicious ceremony', INDIA, glow('M24 20C24 12 29 7 32 5C35 7 40 12 40 20Z'),
         ink('M24 20C24 12 29 7 32 5C35 7 40 12 40 20M20 22H44M24 22C24 28 11 29 11 41C11 50 20 56 24 57H40C44 56 53 '
             '50 53 41C53 29 40 28 40 22'
             'M24 20C16 21 11 16 9 9C16 9 22 13 24 20ZM40 20C48 21 53 16 55 9C48 9 42 13 40 20ZM12 38H52'),
             spots((22, 46), (32, 46), (42, 46), r=1.8)),
    icon('bell-temple', 'Temple bell', 'ghanta puja sound', INDIA, glow('M16 46C22 38 18 20 32 20C46 20 42 38 48 46Z'),
         ink('M14 48C24 38 16 18 32 18C48 18 40 38 50 48ZM32 18V8', circle(32, 6, 2.500), 'M20 38H44'),
         solid(circle(32, 54, 4.5))),
    icon('marigold', 'Marigold', 'genda flower garland festival', INDIA, glow(scallops(32, 32, 10, 24, 0.8)),
         ink(scallops(32, 32, 10, 24, 0.8), scallops(32, 32, 8, 14, 0.8), width=2.8), spots((32, 32), r=4)),
    icon('namaste', 'Namaste', 'hands joined welcome greeting respect', INDIA,
         glow('M8 47L18 40L25 49L15 59ZM56 47L46 40L39 49L49 59Z'),
         ink('M32 6V44C32 50 28 52 25 49L18 41C18 30 23 22 27 11C28 7 32 5 32 9C32 5 36 7 37 11C41 22 46 30 46 41L39 '
             '49C36 52 32 50 32 44'
             'M8 47L18 40L25 49L15 59ZM56 47L46 40L39 49L49 59Z')),
    icon('kite', 'Kite', 'patang sankranti sky festival', INDIA, glow('M38 6L54 24L34 40Z'),
         ink('M38 6L54 24L34 40L18 22ZM38 6L34 40M18 22L54 24M34 40C32 50 24 44 20 50C17 55 12 58 6 57M22 45L17 43M25 '
             '50L22 55')),
    icon('dancer', 'Classical dancer', 'bharatanatyam dance mudra', INDIA,
         glow('M32 36L18 43L25 57Q32 61 39 57L46 43Z'),
         *body((32, 12), 'M32 22V36L16 43L23 57H17M32 36L48 43L41 57H47M32 23L18 26L11 14M32 23L46 26L55 20'),
         spots((37, 6), r=2.6)),
    icon('folk-dancer', 'Folk dancer', 'dance dandiya garba festival', INDIA, glow('M28 33L14 52H46L36 33Z'),
         *body((33, 11), 'M32 21V33M32 22L20 18L16 8M32 22L45 24L52 14M24 52L22 60M36 52L40 60'),
         ink('M28 33L14 52H46L36 33Z'), trim('M10 4L22 11M46 9L58 18')),
    icon('umbrella-festival', 'Festival umbrella', 'chatri dasara procession kerala', INDIA,
         glow('M6 28Q10 8 32 8Q54 8 58 28Z'),
         ink('M6 28Q10 8 32 8Q54 8 58 28ZM32 8V60M20 28Q21 14 32 8Q43 14 44 28M32 8V3'),
         spots((6, 34), (15, 34), (24, 34), (40, 34), (49, 34), (58, 34), r=1.8)),
]
