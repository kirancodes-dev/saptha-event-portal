"""
services_certificate_check.py — what an event's certificate page says before
anything goes out: the state of its four steps, and every certificate that will
be made with what is wrong with it (UPG-805).

The names are measured with the same sums that print them: certstudio.layout for
a design from the studio, certificate_pdf for an uploaded picture and for the
built-in pages. The details are those of services_certificates.wording, so what
the check shows is what `issue_one` prints.
"""
import datetime
import hashlib
import re
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from statistics import median
from typing import Dict, List, Optional

import services_certificate_people as people_
import services_certificate_studio as studio
import services_certificates as certs
from certstudio import document

MUCH_SMALLER = 0.72        # of the usual size of the names on this design
# Every problem in the order of its weight: code → (title, what to do about it)
PROBLEMS = {
    'letters': ('Letters that can’t be printed', 'The font has no sign for these letters, so they would be missing. '
                                                 'Write the name without them, or choose another font in the design.'),
    'fit': ('Names that don’t fit', 'Even at the smallest size the name leaves its box. Write it shorter, or make the '
                                    'box in the design wider.'),
    'capitals': ('Names in capitals or small letters', 'They are printed exactly as they stand here.'),
    'odd': ('Names that look wrong', 'Look at them once more before they are printed.'),
    'same': ('The same name more than once', 'Two people, or one person who is in the event twice?'),
    'small': ('Names printed much smaller', 'They are long, so they are printed smaller than the others to fit.'),
    'lacks': ('Details that are missing', 'The design shows this detail, and it is empty for these people.'),
    'email': ('No email address', 'The certificate is made, but it can’t be sent. Print it, or download it for them.'),
}
WEIGHTY = ('letters', 'fit')


def to_make(owed: List[dict], now: List[dict]) -> List[dict]:
    """The certificates the event owes and hasn't made (`now`: its current ones).
    One a corrected result took back is made again (services_certificates.issue_one)."""
    made = {(c['person_key'], c['cert_type']) for c in now if not certs.taken_back_by_a_correction(c)}
    return [r for r in owed if (r['person_key'], r['cert_type']) not in made]


def fingerprint(event: dict, make: List[dict]) -> str:
    """Changes when a certificate that will be made changes: a person, a name, a
    detail, the design or a signatory."""
    said = [repr(sorted((k, str(v)) for k, v in r.items() if v not in (None, ''))) for r in make]
    kept = [event.get(k) for k in ('title', 'date', 'end_date', 'cert_signatories', 'cert_style', 'cert_design',
                                   studio.FIELD)]
    return hashlib.sha256('\n'.join(sorted(said) + [repr(kept)]).encode()).hexdigest()[:16]


# ── How a name comes out on the design ──────────────────────────────────────

@lru_cache(maxsize=8192)
def _on_studio(key: str, sha256: str, used: tuple) -> tuple:
    """(scale, fits, letters nobody can print) of the name on a studio design."""
    from certstudio import layout
    kept, values = studio.frozen(key, sha256), dict(used)
    doc, scale, fits, missing = kept['doc'], 1.0, True, ''
    for item in doc['items']:
        if item['t'] != 'text' or item.get('hide'):
            continue
        fields = document.fields_in(item['text'])
        style = layout.Style(item, 1, doc['theme'], kept['fonts']) if fields else None
        for field in fields:
            missing += layout.unprintable(values.get(field) or '', style.font)
        if 'name' in fields:
            block = layout.text(item, values, doc['theme'], kept['fonts'])
            scale, fits = min(scale, block.scale), fits and not block.over
    return scale, fits, ''.join(sorted(set(missing)))


@lru_cache(maxsize=8192)
def _on_page(name: str, width: float, size: float, bold: bool, own: bool) -> tuple:
    """The same for a name on an uploaded picture (`own`) or a built-in page."""
    import certificate_pdf as page
    fitted, lines = page.fit_box(name, width, size, bold) if own else page.name_lines(name, width)
    fits = all(page.text_width(line, fitted, bold) <= width + 0.5 for line in lines)
    return fitted / size, fits, _without_sign(name)


def _without_sign(text: str) -> str:
    import certificate_pdf as page
    from reportlab.pdfbase import pdfmetrics
    page.text_width('', 10)                            # registers the fonts
    return ''.join(sorted({ch for script, piece in page.runs(text) for ch in piece
                           if not ch.isspace() and ord(ch) not in (0x200C, 0x200D)
                           and ord(ch) not in pdfmetrics.getFont(page._font(script, False)).face.charToGlyph}))


def _printed(event: dict, kind: str, values: Dict[str, str]) -> tuple:
    import certificate_pdf as page
    import services_certificate_design as design
    drawn = studio.slot(event, kind)
    if drawn:
        doc = studio.for_event(event, kind)
        used = tuple((k, values.get(k) or '') for k in document.fields_of(doc))
        return _on_studio(drawn['key'], drawn['sha256'], used)
    wide = page.landscape(page.A4)[0]
    if design.covers(event, kind):
        own = design.get(event)
        box = own['fields']['name']
        across = wide if own.get('orientation') != 'portrait' else page.A4[0]
        return _on_page(values['name'], across * float(box['w']) / 100, float(box['size']), bool(box.get('bold')), True)
    return _on_page(values['name'], wide - 180, 34, True, False)


@lru_cache(maxsize=64)
def _always_shown(key: str, sha256: str) -> tuple:
    """The details a studio design prints outside [square brackets]: when one is
    empty, something is missing on the certificate."""
    fields = []
    for item in studio.frozen(key, sha256)['doc']['items']:
        if item['t'] == 'text' and not item.get('hide'):
            fields += document.fields_in(re.sub(r'\[[^\[\]]*\]', '', item['text']))
    return tuple(dict.fromkeys(f for f in fields if f != 'name'))


# ── What is wrong, person by person ─────────────────────────────────────────

def look(db, event_id: str, event: dict, make: List[dict], emails: bool) -> List[dict]:
    """Every certificate to be made: {'pair', 'name', 'kind', 'values', 'problems', …},
    in name order. A problem the organiser found right isn't there."""
    right = people_.found_right(db, event_id)
    out = []
    for r in make:
        values = studio.person_values(event, r)
        scale, fits, missing = _printed(event, r['cert_type'], values)
        out.append({'pair': f"{r['person_key']}|{r['cert_type']}", 'key': r['person_key'], 'name': r['name'],
                    'kind': r['cert_type'], 'email': r.get('email') or '', 'usn': r.get('usn') or '', 'values': values,
                    'listed': r.get('listed') or '', 'reg': r.get('reg_id') or '', 'scale': scale,
                    'problems': _problems(event, r, values, fits, missing, emails)})
    _compare(out)
    for p in out:
        p['problems'] = [x for x in p['problems'] if right.get(f"{x['code']}|{p['pair']}") != _said(x, p)]
    return sorted(out, key=lambda p: (p['name'].casefold(), p['kind']))


def _said(problem: dict, person: dict) -> str:
    """What a "that's right" is about: it counts no more when the name or the problem changes."""
    return f"{person['name']}: {problem['text']}"[:120]


def _problems(event: dict, r: dict, values: dict, fits: bool, missing: str, emails: bool) -> List[dict]:
    out = []

    def say(code, text, **more):
        out.append(dict({'code': code, 'text': text}, **more))
    if missing:
        say('letters', f"No font has a sign for {' '.join(missing[:8])}")
    if not fits:
        say('fit', 'The name is too long for its box')
    odd = people_.name_problem(r['name'])
    if odd:
        say(odd['code'], odd['text'].rstrip('.'), **({'better': odd['better']} if odd.get('better') else {}))
    drawn = studio.slot(event, r['cert_type'])
    empty = [f for f in (_always_shown(drawn['key'], drawn['sha256']) if drawn else ()) if not values.get(f)]
    if empty:
        say('lacks', ', '.join(document.MERGE[f][0] for f in empty))
    if emails and not r.get('email'):
        say('email', 'No email address')
    return out


def _compare(found: List[dict]) -> None:
    """The problems that only show beside the others: a name twice, a name much smaller."""
    by_name = defaultdict(list)
    for p in found:                                    # “K. R. Rao” and “K R RAO” are the same name
        letters = ''.join(ch for ch in p['name'].casefold() if unicodedata.category(ch)[0] in 'LMN')
        by_name[(letters, p['kind'])].append(p)
    for same in by_name.values():
        if len(same) > 1:
            for p in same:
                p['problems'].append({'code': 'same', 'text': p['email'] or p['usn'] or 'No email or USN'})
    usual = median([p['scale'] for p in found]) if found else 1
    for p in found:
        if p['scale'] < MUCH_SMALLER * usual and not any(x['code'] == 'fit' for x in p['problems']):
            p['problems'].append({'code': 'small', 'text': f"{round(100 * p['scale'] / usual)}% of the usual size"})


def groups(found: List[dict]) -> List[dict]:
    """The problems, each kind of problem once with the people who have it."""
    who: Dict[str, List[dict]] = defaultdict(list)
    for p in found:
        for x in p['problems']:
            who[x['code']].append(dict({k: p[k] for k in ('pair', 'key', 'name', 'kind', 'listed', 'reg')},
                                       text=x['text'], better=x.get('better') or '', said=_said(x, p)))
    if 'same' in who:
        who['same'].sort(key=lambda p: (p['name'].casefold(), p['text']))
    return [{'code': code, 'title': title, 'help': help_, 'weighty': code in WEIGHTY, 'people': who[code]}
            for code, (title, help_) in PROBLEMS.items() if who.get(code)]


# ── For drawing them in the browser ─────────────────────────────────────────

def sheet(event: dict, found: List[dict]) -> dict:
    """The certificates as the page draws them: what is the same for a whole
    kind once, and for each person only what differs."""
    kinds: Dict[str, dict] = {}
    for p in found:
        kinds.setdefault(p['kind'], {'people': []})['people'].append(p)
    for kind, entry in kinds.items():
        every = [p['values'] for p in entry.pop('people')]
        entry['values'] = {k: v for k, v in every[0].items() if all(x.get(k) == v for x in every)}
        entry['title'] = studio.kind_title(kind)
        entry['doc'] = studio.for_event(event, kind)
        entry['count'] = len(every)
    return {'kinds': {k: kinds[k] for k in certs.TYPES if k in kinds},
            'people': [{'pair': p['pair'], 'name': p['name'], 'kind': p['kind'],
                        'problems': [x['code'] for x in p['problems']],
                        'values': {k: v for k, v in p['values'].items() if kinds[p['kind']]['values'].get(k) != v}}
                       for p in found]}


# ── The four steps ──────────────────────────────────────────────────────────

def _many(n: int, one: str, more: str = '') -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def steps(event: dict, *, owed: List[dict], make: List[dict], issued: int, found: List[dict], runs: List[dict],
          missing: str, emails: bool, corrections: int = 0, later: Optional[dict] = None) -> dict:
    """{'steps': [{'key', 'title', 'state', 'text'}, …], 'now', 'line', 'failed'}:
    what each step says, which one needs doing next, that in one line, and the last
    run if some of it failed. A state is `done`, `you` (needs the organiser), `wait`
    (for something before it) or `busy`. `later` is what the organiser planned
    (services_certificate_later.planned)."""
    ended = certs.event_ended(event)
    kinds = {r['cert_type'] for r in make or owed} or {certs.attendance_type(event)}
    blocked = sorted(k for k in kinds if not certs.can_issue_type(event, k))
    busy = next((r for r in runs if r['status'] in ('queued', 'running') and not r['stopped']), None)
    halted = next((r for r in runs if r['status'] in ('queued', 'running') and r['stopped']), None)
    last = runs[0] if runs else {}
    failed = last if last.get('status') == 'failed' and (make or last['what'] == 'emails') else None
    wrong = sum(1 for p in found if p['problems'])
    persons = len({r['person_key'] for r in owed})
    alone = {r['cert_type'] for r in owed} <= {'organiser'}      # who made the event page always gets one
    out = {
        'design': _design_step(event, blocked, kinds, missing),
        'people': ('done', f"{_many(len(owed), 'certificate')} for {_many(persons, 'person', 'people')}")
        if not alone else ('wait', 'Nobody yet: people come with the event') if not ended
        else ('you', 'Only the organiser so far' if owed else 'Nobody gets one yet'),
        'check': ('wait', 'Nothing to check yet') if not owed else ('done', 'Everything is made') if not make
        else looked_at(wrong),
        'send': _send_step(ended, blocked, make, issued, busy, halted, failed, corrections),
    }
    waits = later and make and not (busy or halted or failed) and later['state'] != 'started'
    if waits:
        out['send'] = ('you', 'Not sent at the planned time') if later['missed'] or later['late'] \
            else ('wait', f"Planned for {later['text'].split(', ', 1)[1]}")
    now, line = _next(event, out, ended, blocked, make, issued, wrong, busy, halted, failed, missing, emails,
                      corrections)
    if waits and later['missed']:
        now, line = 'send', f"The certificates were not sent at the planned time. {later['problem']}"
    elif waits and not later['late'] and not later['problem'] and not wrong:
        now, line = 'send', f"Nothing to do now: the certificates go out by themselves on {later['text']}."
    titles = {'design': 'Design', 'people': 'People', 'check': 'Check', 'send': 'Send'}
    return {'steps': [{'key': k, 'title': titles[k], 'state': s, 'text': t} for k, (s, t) in out.items()],
            'now': now, 'line': line, 'blocked': blocked, 'failed': failed}


def looked_at(wrong: int) -> tuple:
    """Where the check stands with `wrong` certificates that have a problem."""
    return ('you', f"{_many(wrong, 'certificate')} to look at") if wrong else ('done', 'Nothing wrong found')


def _design_step(event: dict, blocked: List[str], kinds: set, missing: str) -> tuple:
    if blocked and len(blocked) == len(kinds):
        return 'you', 'A signature is missing' if missing else 'Not ready yet'
    if blocked:
        return 'you', f"{studio.kind_title(blocked[0])} has no signature"
    names = {studio.slot(event, k)['name'] for k in kinds if studio.slot(event, k)}
    return 'done', ', '.join(sorted(names))[:60] if names else 'Ready to print'


def _send_step(ended: bool, blocked: List[str], make: List[dict], issued: int, busy, halted, failed,
               corrections: int) -> tuple:
    if busy:
        return 'busy', f"{busy['done']:,} of {busy['total']:,} made"
    if halted:
        return 'you', f"Stopped at {halted['done']:,} of {halted['total']:,}"
    if failed:
        return 'you', _many(failed['failed'], 'email') + ' not sent' if failed['what'] == 'emails' \
            else _many(failed['failed'], 'certificate') + ' not made'
    if not make and corrections:
        return 'you', f"{_many(corrections, 'correction')} asked for"
    if not make:
        return ('done', f'{issued:,} made') if issued else ('wait', 'Nothing to send yet')
    if not ended:
        return 'wait', 'After the event has ended'
    if blocked:
        return 'wait', 'After the design is ready'
    return 'you', f'{len(make):,} to make' + (f', {issued:,} made' if issued else '')


def _next(event, out, ended, blocked, make, issued, wrong, busy, halted, failed, missing, emails,
          corrections) -> tuple:
    if busy:
        return 'send', 'The certificates are being made. You can leave this page; it goes on by itself.'
    if halted:
        return 'send', f"Making them stopped at {halted['done']:,} of {halted['total']:,}. Go on where it stopped."
    if blocked:
        return 'design', missing or 'Choose a design for every kind of certificate.'
    if not ended:
        day = event.get('end_date') or event.get('date') or ''
        when = _nice(day)
        return ('people' if out['people'][0] == 'you' else 'design'), (
            f"The design is ready. Certificates can be made once the event has ended{f' ({when})' if when else ''}.")
    if out['people'][0] == 'you':
        return 'people', 'Nobody who took part gets a certificate yet. Mark who was there, or add them from a list.'
    if failed:
        what = _many(failed['failed'], 'email') + ' could not be sent' if failed['what'] == 'emails' \
            else _many(failed['failed'], 'certificate') + ' could not be made'
        return 'send', f'{what}. Look at the reason and try again.'
    if make and wrong:
        return 'check', f"Look at {_many(wrong, 'certificate')} before {'they go' if wrong > 1 else 'it goes'} out."
    if make:
        does = 'Make and email' if emails else 'Make'
        return 'send', f"{does} {_many(len(make), 'certificate')}: everything is ready."
    if corrections:
        return 'send', (f"{_many(corrections, 'person asks', 'people ask')} for another name on the certificate. "
                        "Decide below.")
    return 'send', f"Every certificate is made ({issued:,}). Print them, download them or send them again here."


def _nice(day: str) -> str:
    try:
        d = datetime.date.fromisoformat(str(day)[:10])
    except ValueError:
        return ''
    return f'{d.day} {d:%B %Y}'


def counts(owed: List[dict], make: List[dict]) -> List[dict]:
    """How many of each kind there are and how many are still to make, in the portal's order of kinds."""
    all_, left = Counter(r['cert_type'] for r in owed), Counter(r['cert_type'] for r in make)
    return [{'kind': k, 'title': studio.kind_title(k), 'count': all_[k], 'left': left[k]}
            for k in certs.TYPES if all_[k]]
