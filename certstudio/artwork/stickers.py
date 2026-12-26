"""
certstudio/artwork/stickers.py — stickers with the white edge of a cut-out one (UPG-818).

Each stands on its own outline, drawn first as a soft shadow and a white edge,
so it is clear on any paper. They keep their own bright colours; the empty
ones at the end carry words (static/js/certstudio/studio.sets.js).
"""
from ._geo import (arc, art, at, cropped, ellipse, fill, flip, line, move, petal, poly, rect, regular, rounded, scallops,
                   star, turn)

ART = []
WHITE, BLACK = '#ffffff', '#000000'
YELLOW, ORANGE, RED, PINK = '#ffc928', '#ff8a1f', '#e8394a', '#ff7fa8'
PURPLE, BLUE, SKY, TEAL, GREEN = '#7a4fd6', '#2566d8', '#59b8f5', '#12a594', '#2fa84f'
INK, BROWN, STEEL = '#22304f', '#8a4b20', '#c3ccda'


def edged(outline, width):
    """The white paper under a sticker: its outline filled, and drawn round."""
    made = line(outline, WHITE, width)
    return [made[0], WHITE, *made[2:]]


def sticker(key, name, words, outline, parts, *colours, edge=8.0):
    size, made = cropped([line(move(outline, 0, 1.4), BLACK, edge + 1.6, 0.14), edged(outline, edge), *parts], 0.4)
    ART.append(art('sticker-' + key, name + ' sticker', words + ' sticker', 'Stickers', size, made, colours, places=1))


def ink(d, slot, width=2.6, o=1.0):
    return line(d, slot, width, o)


def face(cx, cy, slot, k=1.0):
    """Two eyes and a smile."""
    return [fill(ellipse(cx - 9 * k, cy - 3 * k, 2.6 * k, 3.6 * k) + ellipse(cx + 9 * k, cy - 3 * k, 2.6 * k, 3.6 * k), slot),
            line(arc(cx, cy + 1 * k, 8 * k, 25, 155), slot, 2.6 * k),
            fill(ellipse(cx - 16 * k, cy + 4 * k, 3.4 * k, 2.2 * k) + ellipse(cx + 16 * k, cy + 4 * k, 3.4 * k, 2.2 * k), PINK, 0.8)]


# ── Winning ─────────────────────────────────────────────────────────────────

STAR = rounded(star(50, 50, 5, 47, 25), 5)
sticker('star', 'Smiling star', 'happy face winner good kids gold', STAR, [
    fill(STAR, 0), fill(rounded([(50, 97 - 27), *star(50, 50, 5, 47, 25)[4:7]], 3), BLACK, 0.07), *face(50, 53, 1)], YELLOW, INK)

CUP = 'M27 12L73 12C74 40 66 57 50 59C34 57 26 40 27 12Z'
EARS = 'M29 18C10 15 9 42 34 46Z'
FOOT = rect(45.5, 57, 9, 13) + rect(35, 68, 30, 7, 2.5) + rect(29, 75, 42, 12, 3)
sticker('trophy', 'Trophy', 'cup winner champion first prize gold', CUP + EARS + flip(EARS, x=50) + FOOT, [
    line('M28 19C12 17 12 41 34 45', 1, 5) , line('M72 19C88 17 88 41 66 45', 1, 5), fill(rect(45.5, 57, 9, 13), 1),
    fill(CUP, 0), fill('M60 12L73 12C74 40 66 57 50 59C60 50 62 32 60 12Z', BLACK, 0.1),
    fill('M32 16L38 16C38 30 40 40 44 48C35 42 32 30 32 16Z', WHITE, 0.5),
    fill(rect(35, 68, 30, 7, 2.5), 1), fill(rect(29, 75, 42, 12, 3), 2), fill(rect(40, 79, 20, 4, 1.5), 0),
    fill(poly(star(51, 33, 5, 11, 4.6)), WHITE)], YELLOW, '#e09a12', INK)

RIBBON = poly([(26, 4), (46, 4), (58, 36), (42, 44)])
sticker('medal', 'First-place medal', 'gold winner number one champion sport', RIBBON + flip(RIBBON, x=50) + ellipse(50, 65, 29), [
    fill(flip(RIBBON, x=50), 1), fill(RIBBON, 2), fill(ellipse(50, 65, 29), 0), fill(ellipse(50, 65, 22), BLACK, 0.12),
    line(arc(50, 65, 25.5, 190, 260), WHITE, 2.4, 0.7),
    fill('M47 77L47 58.5L41.5 61.5L39.6 56L49.5 50.5L54 50.5L54 77Z', WHITE)], YELLOW, BLUE, SKY)

TIPS = ellipse(9, 26, 5.5) + ellipse(50, 13, 6) + ellipse(91, 26, 5.5)
CROWN = rounded([(15, 72), (9, 29), (31, 47), (50, 15), (69, 47), (91, 29), (85, 72)], 1.5)
sticker('crown', 'Crown', 'king queen royal best winner', CROWN + TIPS + rect(15, 72, 70, 13, 3), [
    fill(CROWN, 0), fill(poly([(50, 15), (69, 47), (91, 29), (85, 72), (50, 72)]), BLACK, 0.08),
    fill(rect(15, 72, 70, 13, 3), 1), fill(TIPS, 1),
    fill(ellipse(50, 56, 5.5, 7), 2), fill(ellipse(31, 60, 4), 3), fill(ellipse(69, 60, 4), 3)], YELLOW, '#e09a12', RED, SKY)

GEM = [(24, 16), (76, 16), (96, 42), (50, 92), (4, 42)]
sticker('gem', 'Diamond', 'jewel best precious talent blue', rounded(GEM, 2), [
    fill(rounded(GEM, 2), 0), fill(poly([(24, 16), (34, 42), (4, 42)]) + poly([(50, 16), (66, 42), (34, 42)]), WHITE, 0.55),
    fill(poly([(76, 16), (96, 42), (66, 42)]) + poly([(34, 42), (66, 42), (50, 92)]), WHITE, 0.25),
    fill(poly([(66, 42), (96, 42), (50, 92)]), 1)], SKY, BLUE)

BOLT = rounded([(58, 3), (18, 55), (44, 57), (34, 97), (82, 40), (54, 39)], 2)
sticker('bolt', 'Lightning', 'energy fast power flash speed', BOLT, [
    fill(BOLT, 0), fill(poly([(44, 57), (34, 97), (82, 40), (70, 39.6)]), 1)], YELLOW, ORANGE)

FIRE = 'M53 3C57 24 80 34 80 61C80 82 67 95 50 95C33 95 20 82 20 63C20 48 29 40 33 27C40 33 42 40 42 46C50 36 55 22 53 3Z'
sticker('fire', 'Fire', 'flame hot burning trend passion', FIRE, [
    fill(FIRE, 0), fill('M50 44C55 57 67 62 67 76C67 87 59 93 50 93C41 93 33 87 33 77C33 65 46 59 50 44Z', 1),
    fill('M50 68C53 74 58 77 58 83C58 89 54 92 50 92C46 92 42 89 42 84C42 78 48 75 50 68Z', WHITE, 0.85)], '#ff5a1f', YELLOW)

HEART = 'M50 90C19 67 6 51 6 34C6 19 17 10 29 10C39 10 46 16 50 25C54 16 61 10 71 10C83 10 94 19 94 34C94 51 81 67 50 90Z'
sticker('heart', 'Heart', 'love thanks care like red', HEART, [
    fill(HEART, 0), line('M17 34C17 25 23 20 30 20', WHITE, 5, 0.65),
    fill('M50 90C81 67 94 51 94 34C94 22 87 13 77 10.7C90 40 70 66 40 82Z', BLACK, 0.1)], RED)

CUFF = rect(8, 45, 21, 45, 4)
THUMB = ('M34 48L47 13C49 8 62 9 62 22C62 28 60 34 58 39L82 39C91 39 95 48 90 54C95 58 94 67 88 70C90 76 87 82 81 83'
         'C81 88 77 90 72 90L48 90C42 90 38 88 34 85Z')
sticker('thumbs-up', 'Thumbs up', 'good job like well done yes hand', CUFF + THUMB, [
    fill(CUFF, 1), fill(ellipse(18.5, 81, 3), WHITE), fill(THUMB, 0),
    line('M71 54L89 54M72 69L87 69.5M71 82.5L80 83', BROWN, 2.6, 0.45)], YELLOW, BLUE)

# ── Celebrating ─────────────────────────────────────────────────────────────

CONE = rounded([(7, 94), (32, 38), (63, 69)], 3)
SPOTS = [((52, 14), 0), ((86, 24), 1), ((92, 58), 2), ((70, 42), 3), ((36, 20), 2), ((76, 84), 0)]
CURL = 'M52 48C46 38 58 34 54 24C52 18 56 12 62 12M62 56C70 50 72 62 80 58C86 55 90 60 92 66M58 44C66 38 72 34 74 22'
sticker('party', 'Party popper', 'confetti celebrate hurray festival fun', CONE + ''.join(ellipse(x, y, 5) for (x, y), _s in SPOTS)
        + 'M50 50C52 30 60 18 74 20C82 34 90 50 88 64C78 66 66 60 50 50Z', [
    line(CURL, 1, 3.4), *[fill(ellipse(x, y, 4) if n % 2 else turn(rect(x - 4, y - 4, 8, 8, 1.5), 30, x, y), slot) for n, ((x, y), slot) in enumerate(SPOTS)],
    fill(CONE, 0), fill(poly([(21, 63), (26, 51), (50, 74), (38, 80)]), 2), fill(poly([(11, 85), (14, 78), (26, 86), (17, 90)]), 2),
    fill(turn(ellipse(47.5, 53.5, 22, 6), 45, 47.5, 53.5), 3)], PURPLE, RED, YELLOW, SKY)

BALLOONS = [(29, 30, 2), (71, 28, 1), (50, 38, 0)]
sticker('balloons', 'Balloons', 'party celebrate festival fun colour', ''.join(ellipse(x, y, 19, 23) for x, y, _s in BALLOONS)
        + poly([(29, 52), (71, 50), (52, 96), (48, 96)]), [
    line('M29 53C30 70 46 76 50 95M71 51C70 70 54 76 50 95M50 62L50 95', INK, 1.6),
    *[part for x, y, s in BALLOONS for part in (fill(poly([(x - 4, y + 27), (x + 4, y + 27), (x, y + 20)]), s), fill(ellipse(x, y, 19, 23), s),
                                               line(arc(x, y, 13, 185, 250, ry=16), WHITE, 3.4, 0.6))]], RED, SKY, YELLOW)

BOX = rect(12, 44, 76, 48, 4) + rect(6, 30, 88, 17, 4)
BOW = 'M50 30C36 4 14 8 20 22C24 30 40 31 50 30Z'
sticker('gift', 'Present', 'gift box prize surprise reward', BOX + BOW + flip(BOW, x=50), [
    fill(rect(12, 44, 76, 48, 4), 0), fill(rect(12, 47, 76, 5), BLACK, 0.14), fill(rect(6, 30, 88, 17, 4), 0), fill(rect(42, 30, 16, 62), 1),
    line('M50 29C38 8 19 10 23 21C27 29 40 30 50 29M50 29C62 8 81 10 77 21C73 29 60 30 50 29', 1, 6)], PURPLE, YELLOW)

SUN = ''.join(rounded([at(50, 50, 32, a - 9), at(50, 50, 47, a), at(50, 50, 32, a + 9)], [0, 2.5, 0]) for a in range(0, 360, 30))
sticker('sun', 'Smiling sun', 'happy bright day summer morning', SUN + ellipse(50, 50, 33), [
    fill(SUN, 1), fill(ellipse(50, 50, 31), 0), *face(50, 51, 2)], YELLOW, ORANGE, INK)

# ── Ideas, study and technology ─────────────────────────────────────────────

GLASS = 'M50 5C29 5 16 20 16 38C16 51 25 57 31 67L69 67C75 57 84 51 84 38C84 20 71 5 50 5Z'
SCREW = rect(34, 69, 32, 7, 3.5) + rect(36, 78, 28, 7, 3.5) + rect(43, 87, 14, 6, 3)
sticker('idea', 'Bright idea', 'bulb light think innovation startup', GLASS + SCREW, [
    fill(GLASS, 0), fill(SCREW, 1), line('M42 66L38 42L46 48L50 41L54 48L62 42L58 66', 2, 3), line(arc(50, 38, 25, 190, 250), WHITE, 4.4, 0.75)],
    YELLOW, STEEL, ORANGE)

ROCKET = turn('M50 3C66 16 70 38 67 63L33 63C30 38 34 16 50 3Z', 40, 50, 50)
FIN = 'M34 41C22 48 18 60 19 75L36 64Z'
FINS = turn(FIN + flip(FIN, x=50), 40, 50, 50)
JET = turn('M39 65L61 65C61 80 55 87 50 97C45 87 39 80 39 65Z', 40, 50, 50)
sticker('rocket', 'Rocket', 'launch space startup fast technology fly', ROCKET + FINS + JET, [
    fill(JET, 2), fill(turn('M44 65L56 65C56 74 53 79 50 86C47 79 44 74 44 65Z', 40, 50, 50), 3), fill(FINS, 1), fill(ROCKET, 0),
    fill(turn('M50 3C58 9.5 63 18 65.5 28L34.5 28C37 18 42 9.5 50 3Z', 40, 50, 50), 1), fill(turn(ellipse(50, 42, 9), 40, 50, 50), BLUE),
    fill(turn(ellipse(50, 42, 5.6), 40, 50, 50), SKY)], '#e9eef7', RED, ORANGE, YELLOW)

SCREEN = rect(17, 16, 66, 48, 5)
DECK = rounded([(8, 68), (92, 68), (97, 80), (3, 80)], 3)
sticker('laptop', 'Laptop with code', 'computer coding programming developer hackathon', SCREEN + DECK + rect(20, 60, 60, 12), [
    fill(SCREEN, 0), fill(rect(22, 21, 56, 38, 2), 1), fill(DECK, 2), fill(rect(40, 68, 20, 4, 2), BLACK, 0.2),
    line('M39 31L30 40L39 49M61 31L70 40L61 49', 3, 3.6), line('M54 28L46 52', WHITE, 3.6)], INK, BLUE, STEEL, YELLOW)

HEAD = rect(16, 28, 68, 54, 14)
sticker('robot', 'Robot', 'technology ai machine robotics future', HEAD + ellipse(50, 11, 6) + rect(46, 12, 8, 20) + rect(8, 45, 84, 20, 5), [
    line('M50 14L50 30', 1, 4), fill(ellipse(50, 11, 6), 2), fill(rect(8, 45, 84, 20, 5), 1), fill(HEAD, 0), fill(rect(24, 38, 52, 24, 11), INK),
    fill(ellipse(38, 50, 5.4) + ellipse(62, 50, 5.4), 3), line('M39 71L61 71', INK, 3.4)], SKY, BLUE, RED, YELLOW)

BOTTLE = 'M38 8L62 8L62 14L59 14L59 38L86 82C89 88 86 93 80 93L20 93C14 93 11 88 14 82L41 38L41 14L38 14Z'
sticker('flask', 'Flask', 'science experiment chemistry laboratory research', BOTTLE, [
    fill(BOTTLE, '#e9f5fd'), fill('M29 57.5C38 53 44 62 54 59C61 57 66 55 70 56L86 82C89 88 86 93 80 93L20 93C14 93 11 88 14 82Z', 0),
    fill(ellipse(40, 74, 5) + ellipse(58, 81, 3.6) + ellipse(59, 68, 2.8), WHITE, 0.7), line(BOTTLE, 1, 3)], GREEN, INK)

TOP = [(50, 15), (97, 37), (50, 59), (3, 37)]
UNDER = 'M23 45L23 67C34 79 66 79 77 67L77 45L50 58Z'
sticker('graduate', 'Graduation cap', 'study degree academic student topper', rounded(TOP, 2) + UNDER + rect(83, 38, 9, 38, 3), [
    fill(UNDER, 1), fill(rounded(TOP, 2), 0), fill(poly([(50, 59), (97, 37), (50, 37), (3, 37)]), BLACK, 0.16),
    line('M50 37L87 42L87 60', 2, 2.8), fill(rounded([(83, 60), (91, 60), (92.5, 76), (81.5, 76)], 1), 2)], BLUE, INK, YELLOW)

PAGE = 'M50 25C40 15 22 13 6 18L6 78C22 73 40 75 50 84Z'
sticker('book', 'Open book', 'read study literature story library', PAGE + flip(PAGE, x=50), [
    fill(move(PAGE + flip(PAGE, x=50), 0, 5), 0), fill('M50 25C41 17 26 15 12 18L12 73C26 70 41 72 50 80Z', '#fffaf0'),
    fill('M50 25C59 17 74 15 88 18L88 73C74 70 59 72 50 80Z', '#f1e9d8'), line('M20 32C28 31 36 32 42 36M20 44C28 43 36 44 42 48M20 56C28 55 36 56 42 60', 1, 2.4, 0.6),
    line('M80 32C72 31 64 32 58 36M80 44C72 43 64 44 58 48M80 56C72 55 64 56 58 60', 1, 2.4, 0.6)], TEAL, INK)

SCROLL = 'M16 20L84 20C90 20 90 32 84 32L84 74L16 74L16 32C10 32 10 20 16 20Z'
sticker('diploma', 'Certificate', 'scroll diploma award paper degree', SCROLL + ellipse(70, 74, 11) + poly([(63, 80), (77, 80), (79, 97), (61, 97)]), [
    fill(SCROLL, 0), fill('M16 20L84 20C90 20 90 32 84 32L16 32C10 32 10 20 16 20Z', BLACK, 0.1),
    line('M28 43L72 43M28 53L60 53M28 63L52 63', INK, 3, 0.55), fill(poly([(63, 80), (70, 84), (67, 97), (62, 93), (57, 95)]) + poly([(77, 80), (70, 84), (73, 97), (78, 93), (83, 95)]), 2),
    fill(scallops(70, 74, 12, 11.5), 2), fill(ellipse(70, 74, 6), 1)], '#fdf0cf', YELLOW, RED)

BULL = ellipse(46, 54, 41)
sticker('target', 'On target', 'goal aim focus success arrow', BULL + poly([(46, 54), (78, 10), (96, 26), (92, 32)]), [
    fill(BULL, 0), fill(ellipse(46, 54, 31), WHITE), fill(ellipse(46, 54, 21), 0), fill(ellipse(46, 54, 10), WHITE),
    line('M46 54L82 18', 1, 4), fill(poly([(76, 24), (77, 12), (88, 2), (89, 12), (98, 13), (88, 23)]), 1)], RED, INK)

# ── Arts ────────────────────────────────────────────────────────────────────

BOARD = 'M50 10C24 10 5 27 5 50C5 72 22 90 44 90C54 90 56 83 53 76C50 68 55 63 64 63L78 63C90 63 95 55 95 45C95 25 76 10 50 10Z'
sticker('paint', 'Paint palette', 'art colours drawing painting craft', BOARD, [
    fill(BOARD, 0), fill(ellipse(29, 37, 7.5), 1), fill(ellipse(49, 26, 7.5), 2), fill(ellipse(71, 32, 7.5), 3), fill(ellipse(24, 58, 7.5), 4),
    fill(ellipse(38, 74, 5), WHITE)], '#e2b07a', RED, YELLOW, BLUE, GREEN)

GRIP = turn('M43 44L57 44L54 92L46 92Z', 35, 50, 50)
sticker('sing', 'Microphone', 'singing music voice speech stage', GRIP + turn(ellipse(50, 26, 20), 35, 50, 50), [
    fill(GRIP, 1), fill(turn(ellipse(50, 26, 20), 35, 50, 50), 0), fill(turn(rect(36, 40, 28, 8, 3), 35, 50, 50), 2),
    line(turn('M36 16L64 16M31 26L69 26M40 9L40 40M50 6L50 40M60 9L60 40', 35, 50, 50), INK, 1.6, 0.35)], STEEL, INK, YELLOW)

HEADS = turn(ellipse(24, 78, 13, 10), -20, 24, 78) + turn(ellipse(72, 70, 13, 10), -20, 72, 70)
BEAM = poly([(31, 22), (85, 10), (85, 24), (31, 36)])
sticker('music', 'Music notes', 'song singing melody band dance', HEADS + BEAM + rect(29, 24, 8, 52) + rect(77, 14, 8, 54), [
    fill(HEADS + rect(30.5, 24, 6.5, 53) + rect(78.5, 14, 6.5, 55), 0), fill(BEAM, 0), line('M34 27L82 16.5', WHITE, 2.4, 0.5)], PURPLE)

MASK = 'M10 14C36 24 64 24 90 14C96 52 78 90 50 90C22 90 4 52 10 14Z'
sticker('drama', 'Theatre mask', 'acting play stage skit happy', MASK, [
    fill(MASK, 0), fill('M50 21.6C64 21.4 78 18.6 90 14C96 52 78 90 50 90Z', BLACK, 0.08),
    fill('M22 40C28 32 38 34 42 42C36 46 28 46 22 40Z' + 'M78 40C72 32 62 34 58 42C64 46 72 46 78 40Z', 1),
    fill('M26 56C38 64 62 64 74 56C72 72 62 79 50 79C38 79 28 72 26 56Z', 1), fill('M34 69C44 66 56 66 66 69C62 76 56 79 50 79C44 79 38 76 34 69Z', 2)], YELLOW, INK, RED)

BODY = rect(6, 26, 88, 60, 8) + rounded([(32, 27), (38, 13), (62, 13), (68, 27)], 3)
sticker('photo', 'Camera', 'photography picture film media', BODY, [
    fill(BODY, 0), fill(rect(6, 38, 88, 30), 1), fill(ellipse(50, 56, 24), WHITE), fill(ellipse(50, 56, 19), INK), fill(ellipse(50, 56, 12), 2),
    line(arc(50, 56, 8, 190, 260), WHITE, 2.6, 0.8), fill(rect(74, 30, 12, 5, 2), WHITE, 0.8)], INK, TEAL, SKY)

# ── Sport ───────────────────────────────────────────────────────────────────

BALL = ellipse(50, 50, 42)
sticker('football', 'Football', 'soccer sport goal ball match', BALL, [
    fill(BALL, '#f7f9fc'), fill(poly(regular(50, 50, 5, 15)) + ''.join(poly([at(50, 50, 42, a - 17), at(50, 50, 31, a - 9), at(50, 50, 31, a + 9), at(50, 50, 42, a + 17)])
                                                              for a in range(-90, 270, 72)), 0),
    line(''.join(poly([at(50, 50, 15, a), at(50, 50, 31, a - 0.1)], False) for a in range(-90, 270, 72))
         + ''.join(poly([at(50, 50, 31, a + 9), at(50, 50, 31, a + 63)], False) for a in range(-90, 270, 72)), 0, 2.6),
    line(BALL, 0, 2.6)], INK)
sticker('basketball', 'Basketball', 'sport ball match court hoop', BALL, [
    fill(BALL, 0), line(BALL + 'M50 8L50 92M8 50L92 50M22 19C38 34 38 66 22 81M78 19C62 34 62 66 78 81', 1, 2.8),
    line(arc(50, 50, 35, 200, 245), WHITE, 4, 0.4)], ORANGE, INK)
BAT = turn(rounded([(40, 34), (60, 34), (60, 94), (40, 94)], [4, 4, 8, 8]), 42, 50, 50)
HANDLE = turn(rect(46, 3, 8, 34, 3), 42, 50, 50)
sticker('cricket', 'Bat and ball', 'cricket sport match run wicket', BAT + HANDLE + ellipse(77, 74, 14), [
    fill(HANDLE, 1), fill(BAT, 0), fill(turn(rect(51, 36, 9, 57, 4), 42, 50, 50), BLACK, 0.12), fill(ellipse(77, 74, 14), 2),
    line('M70 62C76 68 78 78 76 88', WHITE, 2.2), line('M66 65C71 71 73 78 71 86', WHITE, 1.2, 0.7)], '#e8bd7c', INK, RED)

# ── India and nature ────────────────────────────────────────────────────────

LAMP = 'M6 58C26 65 74 65 94 58C90 80 72 91 50 91C28 91 10 80 6 58Z'
WICK = 'M50 8C58 24 66 32 66 44C66 54 59 60 50 60C41 60 34 54 34 44C34 32 42 24 50 8Z'
sticker('diya', 'Diya', 'lamp deepavali diwali light festival indian', LAMP + WICK, [
    fill(WICK, 1), fill('M50 28C54 36 58 40 58 48C58 54 55 58 50 58C45 58 42 54 42 48C42 40 46 36 50 28Z', 2), fill(LAMP, 0),
    fill('M6 58C26 65 74 65 94 58C93.4 61 92.5 64 91 67C70 73 30 73 9 67C7.5 64 6.6 61 6 58Z', BLACK, 0.16),
    fill(''.join(ellipse(x, 79 - abs(x - 50) * 0.09, 2.8) for x in (26, 38, 50, 62, 74)), 2)], '#c2562a', ORANGE, YELLOW)

PETALS = [(move(turn(petal(46, 24), a), 50, 78), s) for a, s in ((-168, 1), (-12, 1), (-145, 0), (-35, 0), (-117, 1), (-63, 1), (-90, 0))]
sticker('lotus', 'Lotus', 'flower padma indian culture pink', ''.join(d for d, _s in PETALS), [
    part for d, s in PETALS for part in (fill(d, s), line(d, 2, 1.4))], '#ff8fb8', '#ffb8d2', '#c43a77')

DIAMOND = [(58, 4), (92, 44), (46, 78), (20, 34)]
sticker('kite', 'Kite', 'sankranti festival fly sky indian', rounded(DIAMOND, 2) + poly([(44, 76), (50, 78), (30, 97), (10, 92), (12, 84)]), [
    line('M46 78C40 92 28 78 14 90', INK, 1.8), fill(poly([(58, 4), (92, 44), (54, 40)]), 0), fill(poly([(58, 4), (54, 40), (20, 34)]), 1),
    fill(poly([(92, 44), (46, 78), (54, 40)]), 2), fill(poly([(46, 78), (20, 34), (54, 40)]), 3),
    fill(turn(poly([(24, 80), (34, 86), (34, 78), (24, 88)]), 20, 29, 83), 1)], RED, YELLOW, GREEN, BLUE)

POT = rounded([(28, 66), (72, 66), (66, 95), (34, 95)], 3) + rect(23, 58, 54, 11, 3)
LEAF = 'M50 40C46 18 28 10 9 12C10 32 26 46 50 40Z'
sticker('sapling', 'Young plant', 'green nature environment grow tree eco', POT + LEAF + flip(LEAF, x=50) + rect(46, 34, 8, 28), [
    line('M50 60L50 36', 1, 4.4), fill(LEAF, 0), fill(move(flip(LEAF, x=50), 0, 0), 1), line('M50 40C38 30 28 22 18 17M50 40C62 30 72 22 82 17', WHITE, 1.8, 0.6),
    fill(POT, 2), fill(rect(23, 66, 54, 4), BLACK, 0.18)], '#5cc26a', GREEN, '#c8693a')

# ── Empty ones, for words of one's own ──────────────────────────────────────

BURST = rounded(star(50, 50, 16, 49, 42), 1.6)
sticker('blank-burst', 'Empty star sticker', 'words text offer new blank burst', BURST, [
    fill(BURST, 0), line(ellipse(50, 50, 36), 1, 1.4)], RED, YELLOW, edge=6)
sticker('blank-round', 'Empty round sticker', 'words text blank circle', ellipse(50, 50, 46), [
    fill(ellipse(50, 50, 46), 0), line(ellipse(50, 50, 41), 1, 1.4)], PURPLE, YELLOW, edge=6)
CLOUDY = scallops(50, 50, 10, 48, 0.8)
sticker('blank-flower', 'Empty flower sticker', 'words text blank soft', CLOUDY, [
    fill(CLOUDY, 0), line(ellipse(50, 50, 35), 1, 1.6)], TEAL, WHITE, edge=6)
SAY = 'M14 8L122 8C130 8 134 12 134 20L134 56C134 64 130 68 122 68L48 68L30 86L32 68L14 68C6 68 2 64 2 56L2 20C2 12 6 8 14 8Z'
sticker('blank-bubble', 'Empty speech bubble', 'words text blank say wow talk', SAY, [
    fill(SAY, 0), line('M12 18L30 18', WHITE, 3.4, 0.6)], YELLOW, edge=6)
STRIP = poly([(20, 6), (150, 6), (150, 46), (20, 46)])
ENDS = poly([(24, 14), (0, 14), (10, 34), (0, 54), (34, 54)])
sticker('blank-ribbon', 'Empty ribbon sticker', 'words text blank banner', STRIP + ENDS + flip(ENDS, x=85), [
    fill(ENDS + flip(ENDS, x=85), 0), fill(ENDS + flip(ENDS, x=85), BLACK, 0.22), fill(poly([(20, 46), (34, 46), (34, 54)]) + poly([(150, 46), (136, 46), (136, 54)]), BLACK, 0.45),
    fill(STRIP, 0), line('M24 11L146 11M24 41L146 41', 1, 1.4)], RED, YELLOW, edge=6)
TICKET = 'M8 4L132 4C137 4 140 7 140 12L140 24C132 24 132 38 140 38L140 50C140 55 137 58 132 58L8 58C3 58 0 55 0 50L0 38C8 38 8 24 0 24L0 12C0 7 3 4 8 4Z'
sticker('blank-ticket', 'Empty ticket sticker', 'words text blank pass coupon', TICKET, [
    fill(TICKET, 0), line(rect(12, 11, 116, 40, 3), 1, 1.4)], BLUE, WHITE, edge=6)
ARMS = 'M50 2C62 10 78 13 94 12C97 50 84 82 50 98C16 82 3 50 6 12C22 13 38 10 50 2Z'
sticker('blank-shield', 'Empty shield sticker', 'words text blank champion team', ARMS, [
    fill(ARMS, 0), line('M50 9C61 16 75 19 88 18.6C89 50 78 77 50 91C22 77 11 50 12 18.6C25 19 39 16 50 9Z', 1, 1.8)], INK, YELLOW, edge=6)
