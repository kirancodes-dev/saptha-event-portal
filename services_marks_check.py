"""services_marks_check.py: how the judges' marks compare, for the organiser to
read before publishing the results (UPG-669).

Everything is counted from the marks as they are, on the event's own scale, and
nothing here changes one. Two judges are compared only on entries they both
marked: a judge who had the stronger teams isn't called generous for it.
"""
from services_leaderboard import _excluded, judge_score
from services_registration_state import entrant

FAR = 0.10       # a judge runs high or low from this share of the full marks
APART = 0.20     # judges this far apart on one entry: worth a second look


def _number(value):
    """2 decimals at most, and no ".0"."""
    value = round(float(value), 2)
    return int(value) if value == int(value) else value


def compare(regs: list, judges: list, to_score: dict, out_of: float, stranded=()) -> dict:
    """`regs`: registration dicts carrying their `id`; `judges`: [{'email',
    'name'}] listed for the event; `to_score`: {email: ids that judge has to
    mark now}; `out_of`: the criteria's marks added up; `stranded`: ids whose
    judge stands aside (UPG-166), still to be marked by somebody."""
    entries = {str(r['id']): r for r in regs if not _excluded(r)}
    marks, names = {}, {str(j['email']).strip().lower(): j.get('name') or j['email'] for j in judges}
    for reg_id, reg in entries.items():
        for email, given in (reg.get('scores') or {}).items():
            mark = judge_score(given)
            if mark is None:
                continue
            email = str(email).strip().lower()
            marks.setdefault(email, {})[reg_id] = mark
            named = given.get('judge_name') if isinstance(given, dict) else ''
            if named or email not in names:
                names[email] = named or email
    every = [m for given in marks.values() for m in given.values()]
    out_of = max([float(out_of or 0)] + every) or 100.0
    to_score = {str(e).strip().lower(): {str(i) for i in ids if str(i) in entries} for e, ids in to_score.items()}

    rows = []
    for email in sorted(names, key=lambda e: str(names[e]).lower()):
        given = marks.get(email, {})
        left = to_score.get(email, set()) - set(given)
        gaps = []
        for reg_id, mark in given.items():
            others = [m[reg_id] for e, m in marks.items() if e != email and reg_id in m]
            if others:
                gaps.append(mark - sum(others) / len(others))
        gap = sum(gaps) / len(gaps) if gaps else None
        level = ('none' if gap is None else 'lower' if gap <= -FAR * out_of
                 else 'higher' if gap >= FAR * out_of else 'same')
        rows.append({
            'email': email, 'name': names[email], 'scored': len(given), 'of': len(given) + len(left),
            'left': sorted(entrant(entries[i]) for i in left),
            'average': _number(sum(given.values()) / len(given)) if given else None,
            'low': _number(min(given.values())) if given else None,
            'high': _number(max(given.values())) if given else None,
            'shared': len(gaps), 'gap': _number(abs(gap)) if gap is not None else None, 'level': level,
        })

    apart, by_entry = [], {}
    for email, given in marks.items():
        for reg_id, mark in given.items():
            by_entry.setdefault(reg_id, []).append((mark, names[email]))
    for reg_id, got in by_entry.items():
        spread = max(got)[0] - min(got)[0]
        if len(got) > 1 and spread >= APART * out_of:
            apart.append({'id': reg_id, 'name': entrant(entries[reg_id]), 'spread': _number(spread),
                          'marks': [{'judge': j, 'mark': _number(m)} for m, j in sorted(got, key=lambda g: g[0])]})
    apart.sort(key=lambda a: (-a['spread'], a['name'].lower()))
    waiting = set().union({str(i) for i in stranded if str(i) in entries}, *to_score.values())
    return {
        'judges': rows, 'apart': apart, 'out_of': _number(out_of), 'marks': len(every),
        'scored': len(by_entry), 'entries': len(waiting | set(by_entry)),
        'average': _number(sum(every) / len(every)) if every else None,
        'unscored': sorted(entrant(entries[i]) for i in waiting - set(by_entry)),
    }
