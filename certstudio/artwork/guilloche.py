"""
certstudio/artwork/guilloche.py — the fine line patterns of banknotes and share certificates (UPG-803).

Each is one or a few curves that cross themselves many times: hard to copy
well, and quiet enough to stand behind words.
"""
import math

from ._geo import GOLD, NAVY, art, cropped, dots, fill, line, ring, swing

ART = []


def add(key, name, words, parts, colours=(NAVY, GOLD)):
    size, parts = cropped(parts, 0.5)
    ART.append(art(key, name, words + ' guilloche security fine lines', 'Security patterns', size, parts, colours,
                   places=1))


def rosette(r, depth, waves, laps, width, slot=0, o=1.0, second=0.0, harmonic=0):
    """A line that swings `waves` times between two circles in `laps` rounds, about (100, 100)."""
    def at_(t):
        a = 2 * math.pi * laps * t
        rr = r + depth * math.cos(a * waves / laps) + second * math.cos(a * harmonic / laps)
        return 100 + rr * math.cos(a), 100 + rr * math.sin(a)
    return line(swing(at_, waves * 2, close=True), slot, width, o)


add('guilloche-rose', 'Guilloche rose', 'rosette seal circle', [
    rosette(66, 32, 65, 8, 0.6), rosette(66, 14, 65, 8, 0.6, 1),
    fill(ring(100, 100, 30, 29) + ring(100, 100, 27, 26.5), 0)])
add('guilloche-sun', 'Guilloche sun', 'rosette seal circle rays', [
    rosette(80, 19, 73, 10, 0.6), rosette(52, 14, 47, 6, 0.6, 1), fill(ring(100, 100, 35.4, 34.6), 0)])
add('guilloche-lace', 'Guilloche lace', 'rosette seal circle fine', [
    rosette(80, 14, 41, 5, 0.6, 0, 1, 5, 82), rosette(48, 14, 31, 5, 0.6, 1, 1, 5, 62), dots([(100, 100)], 0, 2.4)])
add('guilloche-flower', 'Guilloche flower', 'rosette seal petals', [
    rosette(58, 40, 29, 9, 0.6), rosette(38, 20, 29, 9, 0.6, 1)])
add('guilloche-ring', 'Guilloche ring', 'rosette seal frame circle empty middle', [
    rosette(86, 11, 53, 6, 0.6), rosette(86, 11, 47, 5, 0.6, 1),
    fill(ring(100, 100, 74, 73.2) + ring(100, 100, 98.6, 97.8), 0)])
add('guilloche-star', 'Guilloche star', 'rosette seal pointed', [
    *[rosette(62 - 6 * i, 26 - 2 * i, 12, 1, 0.6, i % 2) for i in range(6)],
    *[rosette(62 - 6 * i, -26 + 2 * i, 12, 1, 0.6, i % 2) for i in range(6)]])


# ── Bands ───────────────────────────────────────────────────────────────────

def strand(wide, high, waves, phase, tall, beat=0.0):
    """One line of a band: a wave whose height itself swells `beat` times."""
    def at_(t):
        swell = 1 - 0.55 * (0.5 - 0.5 * math.cos(2 * math.pi * beat * t)) if beat else 1
        return wide * t, high / 2 + tall * swell * math.sin(2 * math.pi * waves * t + phase)
    return swing(at_, int(waves * 3))


add('guilloche-band', 'Guilloche band', 'border strip wave line', [
    line(''.join(strand(400, 40, 8, k * math.pi / 6, 18) for k in range(0, 12, 2)), 0, 0.6, cap='b'),
    line(''.join(strand(400, 40, 8, k * math.pi / 6, 9) for k in range(0, 12, 2)), 1, 0.6, cap='b')])
add('guilloche-braid', 'Guilloche braid', 'border strip wave line', [
    line(''.join(strand(400, 50, 10, k * math.pi / 5, 23, 5) for k in range(10)), 0, 0.6, cap='b'),
    line('M0 25L400 25', 1, 0.6, cap='b')])


def eye(tall, phase):
    """A wave that opens in the middle and closes at both ends."""
    return swing(lambda t: (420 * t, 60
                            + tall * math.sin(math.pi * min(max(t, 0), 1)) * math.sin(2 * math.pi * 7 * t + phase)), 22)


add('guilloche-panel', 'Guilloche panel', 'name background banknote eye middle', [
    line(''.join(eye(58, k * math.pi / 5) for k in range(10)), 0, 0.6, cap='b'),
    line(''.join(eye(24, k * math.pi / 3) for k in range(6)), 1, 0.6, cap='b')])
