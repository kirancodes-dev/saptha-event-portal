"""
services_athletics.py — an athletics meet: track and field events with heats,
finals, marks and medals (UPG-615).

The meet is kept on its event as `athletics`:

    {'people': {registration id: {'name', 'team', 'bib'}},
     'disciplines': [
        {'id': 'd1', 'name': '100 m', 'kind': 'track' | 'field',
         'lanes': 8,                       # track: lanes on the track (a heat's size)
         'advance_place': 2,               # track heats: the first N of each heat go to the final (Q)
         'advance_time': 2,                # … then the next N fastest across the heats (q)
         'entrants': [registration id, …],
         'rounds': [{'stage': 'heats' | 'final',
                     'heats': [{'no': 1, 'entries': [{'id', 'lane', 'mark', 'status'}, …]}]}]}]}

* Track events (100 m, 400 m, relays, hurdles, walks) are timed and the
  lowest time wins. More entrants than lanes run in heats, dealt like a snake
  draft so they spread, then the final; each heat's first `advance_place`
  (Q) and the next `advance_time` fastest (q) go through, the fastest in the
  middle lanes.
* Field events (long jump, shot put, javelin…) are measured and the longest
  mark wins; everyone is in one final, in the order drawn.
* A mark is a time ("12.34", "1:02.45", "2:05:30.1") or a distance in metres
  ("5.62"); an athlete can also be DNS (didn't start), DNF (didn't finish),
  DQ (disqualified) or NM (no mark). Equal marks share a place.
* The final's first three take gold, silver and bronze, and the medal table
  counts them by team (department or college as registered) or athlete.

Everything here is pure (no database), so it's tested on its own.
"""
from __future__ import annotations

import math
import re

FIELD_WORDS = ('jump', 'vault', 'put', 'throw', 'discus', 'javelin', 'hammer', 'shot')
STATUSES = ('DNS', 'DNF', 'DQ', 'NM')
MEDALS = ('gold', 'silver', 'bronze')
LANE_ORDER = {8: [4, 5, 3, 6, 2, 7, 1, 8], 6: [3, 4, 2, 5, 1, 6], 9: [5, 4, 6, 3, 7, 2, 8, 1, 9],
              4: [2, 3, 1, 4], 5: [3, 2, 4, 1, 5], 7: [4, 3, 5, 2, 6, 1, 7], 10: [5, 6, 4, 7, 3, 8, 2, 9, 1, 10]}


class AthleticsError(ValueError):
    pass


class TooManyThrough(AthleticsError):
    """A tie for the last place through leaves more athletes than the final has lanes (UPG-730)."""


def _int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def kind_of(name: str) -> str:
    low = str(name or '').lower()
    return 'field' if any(w in low for w in FIELD_WORDS) else 'track'


def parse_disciplines(text) -> list:
    """Event names from the wizard's 'Events' box: commas or new lines, duplicates dropped."""
    seen, out = set(), []
    for part in re.split(r'[,\n;]+', str(text or '')):
        name = ' '.join(part.split())[:60]
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out[:40]


def _team_of(reg: dict) -> str:
    for key in ('department', 'dept', 'branch', 'college'):
        for src in (reg, reg.get('answers') or {}, reg.get('form_data') or {}):
            if isinstance(src, dict) and str(src.get(key) or '').strip():
                return str(src[key]).strip()[:60]
    team = reg.get('team_name')
    return str(team).strip()[:60] if team not in (None, '', 'Individual') else ''


def people_from(registrations: list) -> dict:
    """{id: {'name', 'team', 'bib'}} for (id, registration) pairs in registration order; bibs from 101."""
    people = {}
    for i, (rid, r) in enumerate(registrations):
        name = r.get('team_name') if r.get('team_name') not in (None, '', 'Individual') and r.get('members') \
            else (r.get('lead_name') or r.get('team_name') or rid)
        people[rid] = {'name': str(name)[:80], 'team': _team_of(r), 'bib': str(101 + i)}
    return people


def setup(people: dict, names: list, old: dict = None) -> dict:
    """A meet of the named events, everyone entered in each. Events already set up
    (by name) keep their entrants, heats and marks."""
    if not names:
        raise AthleticsError("Name at least one event, such as 100 m or long jump.")
    old = old or {}
    kept = {d['name'].lower(): d for d in old.get('disciplines') or []}
    discs = []
    for i, name in enumerate(names):
        if name.lower() in kept:
            discs.append(kept[name.lower()])
            continue
        discs.append({'id': f"d{i + 1}", 'name': name, 'kind': kind_of(name), 'lanes': 8,
                      'advance_place': 2, 'advance_time': 2, 'entrants': list(people), 'rounds': []})
    used = {d['id'] for d in discs}
    n = 0
    for d in discs:                      # ids stay unique when old and new events mix
        if list(x['id'] for x in discs).count(d['id']) > 1:
            while f"d{n}" in used:
                n += 1
            d['id'] = f"d{n}"
            used.add(d['id'])
    merged = dict(old.get('people') or {})
    for k, v in people.items():
        merged.setdefault(k, v)
    return {'people': merged, 'disciplines': discs}


def find(meet: dict, disc_id: str) -> dict:
    for d in meet.get('disciplines') or []:
        if d['id'] == disc_id:
            return d
    raise AthleticsError("No such event in this meet.")


def _copy(meet: dict) -> dict:
    import copy
    return copy.deepcopy(meet)


# ── Marks ──────────────────────────────────────────────────────────────────

def parse_mark(text, kind: str):
    """Seconds for a time ('12.34', '1:02.45', '1:02:03.4'), metres for a distance ('5.62')."""
    raw = str(text or '').strip().lower().rstrip('sm').strip()
    if raw == '':
        return None
    try:
        if kind == 'track':
            parts = [float(p) for p in raw.split(':')]
            if len(parts) > 3 or any(p < 0 for p in parts) or any(p >= 60 for p in parts[1:]):
                raise ValueError
            secs = 0.0
            for p in parts:
                secs = secs * 60 + p
        else:
            if ':' in raw:
                raise ValueError
            secs = float(raw)
    except ValueError:
        raise AthleticsError(f"'{text}' isn't a {'time (12.34 or 1:02.45)' if kind == 'track' else 'distance in metres (5.62)'}.") from None
    if secs <= 0 or secs > 100000:
        raise AthleticsError(f"'{text}' is out of range.")
    return round(secs, 3)


def show_mark(value, kind: str) -> str:
    if value is None:
        return ''
    if kind == 'field':
        return f"{value:.2f} m"
    whole = int(value // 60)
    secs = value - whole * 60
    digits = 2 if abs(secs - round(secs, 2)) < 0.0005 else 3      # a photo finish's thousandths stay (UPG-730)
    shown = f"{secs:0{digits + 3}.{digits}f}"
    if whole >= 60:
        return f"{whole // 60}:{whole % 60:02d}:{shown}"
    return f"{whole}:{shown}" if whole else f"{secs:.{digits}f}"


def typed_as(e: dict, kind: str) -> tuple:
    """An entry's (mark, status) as the marks form shows them in its boxes."""
    return show_mark(e.get('mark'), kind).replace(' m', ''), str(e.get('status') or '')


def _better_key(kind):
    return (lambda e: e['mark']) if kind == 'track' else (lambda e: -e['mark'])


def ranking(heat: dict, kind: str) -> list:
    """The heat's entries best first with 'place' (equal marks share one); DNS/DNF/DQ/NM last, unplaced."""
    valid = sorted([dict(e) for e in heat.get('entries') or [] if e.get('mark') is not None and not e.get('status')],
                   key=_better_key(kind))
    place, prev = 0, None
    for i, e in enumerate(valid):
        if e['mark'] != prev:
            place = i + 1
            prev = e['mark']
        e['place'] = place
    rest = [dict(e, place=None) for e in heat.get('entries') or [] if e.get('status') or e.get('mark') is None]
    return valid + rest


def heat_done(heat: dict) -> bool:
    return all(e.get('mark') is not None or e.get('status') for e in heat.get('entries') or [])


def record_marks(meet: dict, disc_id: str, round_index: int, heat_no: int, marks: dict) -> dict:
    """Enter a heat's marks: {athlete id: (mark text, status)}. Blank leaves a mark out."""
    meet = _copy(meet)
    d = find(meet, disc_id)
    try:
        rnd = d['rounds'][round_index]
        heat = next(h for h in rnd['heats'] if h['no'] == heat_no)
    except (IndexError, StopIteration):
        raise AthleticsError("No such heat.") from None
    if rnd['stage'] == 'heats' and len(d['rounds']) > round_index + 1 and \
            any(e.get('mark') is not None or e.get('status') for h in d['rounds'][-1]['heats'] for e in h['entries']):
        raise AthleticsError("The final has marks, so its heats can't change now. Take the final's marks out first.")
    for e in heat['entries']:
        if e['id'] not in marks:
            continue
        text, status = marks[e['id']]
        status = str(status or '').strip().upper()
        if status and status not in STATUSES:
            raise AthleticsError("Status must be DNS, DNF, DQ or NM.")
        e['status'] = status
        e['mark'] = None if status else parse_mark(text, d['kind'])
    return meet


# ── Heats and finals ───────────────────────────────────────────────────────

def _lanes_for(count: int, lanes: int) -> list:
    order = LANE_ORDER.get(lanes) or list(range(1, lanes + 1))
    return order[:count]


def _heat(no, ids, lanes, kind):
    if kind == 'field':
        return {'no': no, 'entries': [{'id': x, 'lane': i + 1, 'mark': None, 'status': ''} for i, x in enumerate(ids)]}
    lane_list = _lanes_for(len(ids), lanes)
    return {'no': no, 'entries': sorted(({'id': x, 'lane': lane_list[i], 'mark': None, 'status': ''}
                                         for i, x in enumerate(ids)), key=lambda e: e['lane'])}


def settings(meet: dict, disc_id: str, lanes, advance_place, advance_time, entrants: list = None) -> dict:
    meet = _copy(meet)
    d = find(meet, disc_id)
    lanes, ap, at = _int(lanes, 8), _int(advance_place, 2), _int(advance_time, 0)
    if not 2 <= lanes <= 12:
        raise AthleticsError("A track has 2 to 12 lanes.")
    if ap < 1 or at < 0 or ap + at > lanes:
        raise AthleticsError("At least one goes through from each heat, and the final can't be bigger than the lanes.")
    if d['rounds'] and d['rounds'][0]['stage'] == 'heats' and \
            (lanes, ap, at) != (d['lanes'], d['advance_place'], d['advance_time']):      # (UPG-729)
        _fits_the_final(len(d['rounds'][0]['heats']), ap, at, lanes)
        if len(d['rounds']) > 1 and _any_mark(d['rounds'][1:]):
            raise AthleticsError("The final has marks, so who goes through can't change now. "
                                 "Take the final's marks out first.")
    d.update(lanes=lanes, advance_place=ap, advance_time=at)
    if entrants is not None:
        if d['rounds']:
            raise AthleticsError("The heats are drawn: draw them again to change who's in.")
        known = set(meet.get('people') or {})
        d['entrants'] = [x for x in entrants if x in known]
    return meet


def _any_mark(rounds: list) -> bool:
    return any(e.get('mark') is not None or e.get('status') for r in rounds for h in r['heats'] for e in h['entries'])


def _fits_the_final(heats: int, by_place: int, by_time: int, lanes: int) -> None:
    if by_place * heats + by_time > lanes:
        raise AthleticsError(f"{heats} heats with {by_place} through from each and {by_time} "
                             f"fastest losers is more than {lanes} lanes in the final; lower them.")


def draw(meet: dict, disc_id: str) -> dict:
    """Draw the first round: heats if there are more entrants than lanes (track), else straight to the final."""
    meet = _copy(meet)
    d = find(meet, disc_id)
    ids = list(d.get('entrants') or [])
    if len(ids) < 2:
        raise AthleticsError("An event needs at least 2 athletes.")
    if any(e.get('mark') is not None or e.get('status') for r in d['rounds'] for h in r['heats'] for e in h['entries']):
        raise AthleticsError("Marks have been entered; they'd be lost by a new draw.")
    if d['kind'] == 'field' or len(ids) <= d['lanes']:
        d['rounds'] = [{'stage': 'final', 'heats': [_heat(1, ids, d['lanes'], d['kind'])]}]
        return meet
    count = math.ceil(len(ids) / d['lanes'])
    _fits_the_final(count, d['advance_place'], d['advance_time'], d['lanes'])
    buckets = [[] for _ in range(count)]
    for i, x in enumerate(ids):            # snake: 1 2 3 3 2 1 …
        lap, pos = divmod(i, count)
        buckets[pos if lap % 2 == 0 else count - 1 - pos].append(x)
    d['rounds'] = [{'stage': 'heats', 'heats': [_heat(i + 1, b, d['lanes'], 'track') for i, b in enumerate(buckets)]}]
    return meet


def qualifiers(d: dict) -> list:
    """[(athlete id, 'Q' | 'q')] from the heats, best first."""
    heats = d['rounds'][0]['heats']
    q_place, rest = [], []
    for h in heats:
        ranked = ranking(h, 'track')
        for e in ranked:
            if e['place'] is not None and e['place'] <= d['advance_place']:
                q_place.append(e)
            elif e['place'] is not None:
                rest.append(e)
    key = _better_key('track')
    out = [(e['id'], 'Q') for e in sorted(q_place, key=key)]
    by_time = min(d['advance_time'], max(d['lanes'] - len(out), 0))      # a tie by place takes its lane first (UPG-730)
    out += [(e['id'], 'q') for e in sorted(rest, key=key)[:by_time]]
    return out


def _tied_out(meet: dict, d: dict) -> str:
    """Who shares the last place through, when they don't all fit in the final (UPG-730)."""
    people = meet.get('people') or {}
    ties = []
    for h in d['rounds'][0]['heats']:
        ranked = [e for e in ranking(h, 'track') if e['place'] is not None and e['place'] <= d['advance_place']]
        if len(ranked) > d['advance_place']:
            last = [e for e in ranked if e['place'] == ranked[-1]['place']]
            names = [people.get(e['id'], {}).get('name') or e['id'] for e in last]
            ties.append(f"{', '.join(names[:-1])} and {names[-1]} have the same time in heat {h['no']}")
    return '; '.join(ties)


def make_final(meet: dict, disc_id: str) -> dict:
    meet = _copy(meet)
    d = find(meet, disc_id)
    if not d['rounds'] or d['rounds'][0]['stage'] != 'heats':
        raise AthleticsError("This event goes straight to its final.")
    if not all(heat_done(h) for h in d['rounds'][0]['heats']):
        raise AthleticsError("Enter every heat's marks (or DNS/DNF/DQ) first.")
    if len(d['rounds']) > 1 and _any_mark(d['rounds'][1:]):
        raise AthleticsError("The final has results; it can't be drawn again.")
    q = qualifiers(d)
    if len(q) < 2:
        raise AthleticsError("Fewer than 2 athletes have a time to go through.")
    if len(q) > d['lanes']:
        tied = _tied_out(meet, d)
        raise TooManyThrough(f"{len(q)} athletes go through but the final has {d['lanes']} lanes" + (
            f": {tied}. Enter their times to a thousandth of a second (11.304), or lower how many go through."
            if tied else ". Lower how many go through."))
    final = _heat(1, [x for x, _ in q], d['lanes'], 'track')
    marks = dict(q)
    for e in final['entries']:
        e['qualified'] = marks[e['id']]
    d['rounds'] = d['rounds'][:1] + [{'stage': 'final', 'heats': [final]}]
    return meet


def follow_heats(meet: dict, disc_id: str) -> tuple:
    """(the meet, what to tell the person): a final drawn from the heats is drawn
    again when a corrected heat changes who runs in it or in which lane, as the
    knockout after the groups is (UPG-702, UPG-688). A final with marks stays as
    it is; while a heat is open again the final waits."""
    d = find(meet, disc_id)
    if len(d['rounds']) < 2 or _any_mark(d['rounds'][1:]) or not all(heat_done(h) for h in d['rounds'][0]['heats']):
        return meet, ''
    try:
        again = make_final(meet, disc_id)
    except TooManyThrough as exc:              # a tie to settle first (UPG-730)
        out = _copy(meet)
        find(out, disc_id)['rounds'] = d['rounds'][:1]
        return out, f"{exc} Until then the final was taken away."
    except AthleticsError:                     # nobody is left to run it
        out = _copy(meet)
        find(out, disc_id)['rounds'] = d['rounds'][:1]
        return out, "Fewer than 2 athletes have a time now, so the final was taken away."
    if find(again, disc_id)['rounds'][1] == d['rounds'][1]:
        return meet, ''
    return again, "This changed the final, so it was drawn again from the heats: check its athletes and their lanes."


def final_results(d: dict) -> list:
    """The final's ranking with medals, once the final is fully entered; [] before."""
    if not d.get('rounds') or d['rounds'][-1]['stage'] != 'final':
        return []
    heat = d['rounds'][-1]['heats'][0]
    if not heat_done(heat):
        return []
    out = []
    for e in ranking(heat, d['kind']):
        p = e.get('place')
        e['medal'] = MEDALS[p - 1] if p and p <= 3 else None
        out.append(e)
    return out


def medal_table(meet: dict) -> list:
    """[{'name', 'gold', 'silver', 'bronze', 'total'}] by team (or athlete when no team), best first."""
    people = meet.get('people') or {}
    rows = {}
    for d in meet.get('disciplines') or []:
        for e in final_results(d):
            if not e['medal']:
                continue
            who = people.get(e['id'], {})
            key = who.get('team') or who.get('name') or e['id']
            row = rows.setdefault(key, {'name': key, 'gold': 0, 'silver': 0, 'bronze': 0, 'total': 0})
            row[e['medal']] += 1
            row['total'] += 1
    return sorted(rows.values(), key=lambda r: (-r['gold'], -r['silver'], -r['bronze'], r['name']))


def winners(meet: dict) -> list:
    """[{'name', 'medals': [{'medal', 'place', 'id', 'name', 'team'}]}] for each event whose final is entered."""
    people = (meet or {}).get('people') or {}
    out = []
    for d in (meet or {}).get('disciplines') or []:
        medals = [{'medal': e['medal'], 'place': e['place'], 'id': e['id'],
                   'name': people.get(e['id'], {}).get('name') or e['id'], 'team': people.get(e['id'], {}).get('team') or ''}
                  for e in final_results(d) if e['medal']]
        if medals:
            out.append({'name': d['name'], 'medals': medals})
    return out


def unfinished(meet: dict) -> list:
    """The names of the events whose final isn't fully entered yet."""
    return [d['name'] for d in meet.get('disciplines') or [] if not final_results(d)]


MEDAL_LINE = re.compile(r'^for winning .*\b(gold|silver|bronze)\b.* at$')     # a line `medal_wording` wrote


def medal_wording(meet: dict, limit: int = 160) -> dict:
    """{registration id: "for winning gold in 100 m and silver in Long jump at"}: a
    person holds one merit certificate an event, so it names every medal (UPG-346).
    A line too long for the certificate counts the medals instead."""
    won = {}
    for d in meet.get('disciplines') or []:
        for e in final_results(d):
            if e['medal']:
                won.setdefault(e['id'], []).append((MEDALS.index(e['medal']), d['name']))

    def listed(parts):
        return parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' and ' + parts[-1]

    out = {}
    for rid, medals in won.items():
        medals.sort(key=lambda m: m[0])                    # gold first, then in the meet's order
        line = f"for winning {listed([f'{MEDALS[m]} in {name}' for m, name in medals])} at"
        if len(line) > limit:
            counts = [(sum(1 for m, _ in medals if m == i), name) for i, name in enumerate(MEDALS)]
            line = f"for winning {listed([f'{n} {name}' for n, name in counts if n])} " \
                   f"medal{'s' if len(medals) > 1 else ''} at"
        out[rid] = line
    return out


def progress(d: dict) -> str:
    if not d.get('rounds'):
        return 'Not drawn'
    if final_results(d):
        return 'Results final'
    stage = d['rounds'][-1]['stage']
    return 'Final' if stage == 'final' else 'Heats'


def has_marks(d: dict) -> bool:
    return _any_mark(d.get('rounds') or [])
