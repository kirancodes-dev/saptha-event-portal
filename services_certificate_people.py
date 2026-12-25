"""
services_certificate_people.py — people an organiser adds to an event's
certificates from a list, and what the organiser put right by hand (UPG-805).

A list read by services_certificate_lists goes through `check`, which says for
every row what is wrong before anything is saved; `save` keeps the rows that
are right in `certificate_people`, one document per event, person and kind of
certificate. `complete` gives them to services_certificates.recipients like
anybody else the event owes a certificate, so they are issued, sent, verified
and taken back the same way. A row can be changed or removed until its
certificate is issued.

`certificate_checks` has one document per event: names corrected for the
certificates only (the registration stays as it is) and what the organiser
looked at and found right (services_certificate_check).
"""
import datetime
import hashlib
import json
import logging
import re
import unicodedata
import uuid
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

import services_certificate_lists as lists

logger = logging.getLogger(__name__)

COLLECTION = 'certificate_people'
CHECKS = 'certificate_checks'
DETAILS = tuple(k for k in lists.FIELDS if k not in ('name', 'email', 'usn', 'cert_type'))
MAX_PLACE = 999


class PeopleError(ValueError):
    """What can't be done, in words for the organiser."""


class Unsaved(PeopleError):
    """Rows still have something to put right; `checked` says what."""

    def __init__(self, checked: dict):
        super().__init__("Nothing was saved yet: put the marked rows right, or leave them out.")
        self.checked = checked


# ── Kinds of certificate in an organiser's words ────────────────────────────

_KIND_WORDS = {
    'participation': 'participation, participant, participants, participated, attendee, attended, attendance, '
                     'completion, completed, delegate, presenter, service',
    'winner': 'winner, winners, first, gold, champion, champions, topper, i',
    'runner_up': 'runner up, runners up, runner, second, silver, first runner up, ii',
    'position': 'third, bronze, second runner up, iii',
    'merit': 'merit, excellence, achievement, distinction, consolation',
    'special_mention': 'special mention, honourable mention, honorable mention, recognition',
    'volunteer': 'volunteer, volunteers, student volunteer',
    'coordinator': 'coordinator, coordinators, co ordinator, student coordinator, faculty coordinator, '
                   'event coordinator, student co ordinator, faculty co ordinator, event co ordinator',
    'organiser': 'organiser, organizer, organisers, organizers, organising committee, organizing committee, '
                 'committee member, convener, convenor',
    'judge': 'judge, judges, jury, juror, jury member, evaluator, evaluators',
    'speaker': 'speaker, speakers, resource person, guest, chief guest, guest speaker, keynote speaker, keynote, '
               'trainer, expert',
}
_KINDS = {word.strip(): kind for kind, words in _KIND_WORDS.items() for word in words.split(',')}
_PLACES = {'winner': 1, 'runner_up': 2, 'position': 3}
_NTH = re.compile(r'^(\d{1,3}) ?(st|nd|rd|th)?( (place|prize|position|rank))?$')


def kind_of(text: str) -> Tuple[Optional[str], Optional[int]]:
    """'1st prize' → ('winner', 1), 'Volunteer' → ('volunteer', None); (None, None)
    when it says no kind of certificate the portal has. 'participation' stands
    for the event's own kind (completion for a workshop)."""
    from services_certificates import TYPES
    words = ' '.join(re.sub(r"[_\-./'’]+", ' ', str(text or '').lower()).split())
    if words.replace(' ', '_') in TYPES:
        kind = words.replace(' ', '_')
        return kind, None if kind == 'position' else _PLACES.get(kind)
    words = re.sub(r'^(certificate (of|for) |certificate )|( certificate)$', '', words)
    words = re.sub(r'(?<=\w) (place|prize|position|rank|medal|medalist)$', '', words)
    place = _NTH.match(words)
    if place:
        n = int(place.group(1))
        return ('winner' if n == 1 else 'runner_up' if n == 2 else 'position', n) if n else (None, None)
    kind = _KINDS.get(words)
    return kind, _PLACES.get(kind) if kind else None


def _own_kind(kind: Optional[str], event: dict) -> Optional[str]:
    """Attending is one kind per event: participation, completion or service."""
    from services_certificates import ATTENDED_TYPES, attendance_type
    return attendance_type(event) if kind in ATTENDED_TYPES else kind


# ── Names written properly ──────────────────────────────────────────────────

_SMALL_WORDS = {'bin', 'binti', 'al', 'de', 'da', 'del', 'van', 'von', 'der', 'la', 'e', 'ibn'}
_TITLED = {'md', 'mr', 'mrs', 'ms', 'dr', 'smt', 'sri', 'shri', 'sr', 'jr', 'st', 'prof', 'mohd'}
_NOT_NAMES = {'participant', 'student', 'test', 'name', 'na', 'none', 'nil'}
_ROMAN = re.compile(r'^(ii|iii|iv|vi|vii|viii)$', re.I)


def _latin(text: str) -> bool:
    return all(ord(ch) < 0x0250 or 0x1E00 <= ord(ch) <= 0x1EFF for ch in text if ch.isalpha())


def _word(word: str, first: bool) -> str:
    """One word of a name that stands all in capitals or all in small letters."""
    letters = [ch for ch in unicodedata.normalize('NFD', word) if ch.isalpha()]
    plain = ''.join(letters).lower()
    if not letters or not _latin(word):
        return word
    if _ROMAN.match(word):
        return word.upper()
    if '.' in word.strip('.'):                         # "K.R." and "k.r.rao"
        return '.'.join(_word(part, first) for part in word.split('.'))
    if len(plain) == 1 or (len(plain) <= 3 and plain not in _TITLED and not set(plain) & set('aeiouy')):
        return word.upper()                            # initials: K, KR, K.
    if not first and plain in _SMALL_WORDS and word.islower():
        return word
    done = re.sub(r"(^|[-'’`])(\w)", lambda m: m.group(1) + m.group(2).upper(), word.lower())
    done = re.sub(r"(['’])S$", r"\1s", done)
    return re.sub(r'^Mc(\w)(?=\w{2})', lambda m: 'Mc' + m.group(1).upper(), done)


def proper_name(name: str) -> str:
    """'ASHA K. R. D'SOUZA' and 'asha k. r. d'souza' → 'Asha K. R. D'Souza'. A name
    in mixed letters is how its owner writes it: only a long word in one case is changed."""
    words = str(name or '').split()
    letters = [ch for ch in ''.join(words) if ch.isalpha()]
    if not letters:
        return ' '.join(words)
    one_case = ''.join(letters).isupper() or ''.join(letters).islower()

    def shouts(word, least):
        inside = ''.join(ch for ch in word if ch.isalpha())
        small = inside.islower() and len(inside) in (1, 3)        # "Asha rao", "Asha r"
        return (len(inside) >= least or small) and (inside.isupper() or inside.islower()) and (
            inside.lower() not in _SMALL_WORDS)
    least = 3 if any(shouts(w, 4) for w in words) else 4
    return ' '.join(_word(w, n == 0) if one_case or shouts(w, least) else w for n, w in enumerate(words))


def name_problem(name: str) -> Optional[dict]:
    """What catches the eye in a name, with how it is put right."""
    letters = ''.join(ch for ch in name if ch.isalpha() and _latin(ch))
    better = proper_name(name)
    if better != name:
        text = ('Written in CAPITAL LETTERS' if letters.isupper() else 'Written in small letters' if letters.islower()
                else 'Some words are all capitals or all small')
        return _problem('capitals', 'look', 'name', f'{text}.', better)
    if '@' in name or re.search(r'\d', name):
        return _problem('odd', 'look', 'name', 'This has numbers or signs that are unusual in a name.')
    if re.search(r'[,;/&|]| and ', name):
        return _problem('odd', 'look', 'name', 'This looks like more than one person. Each needs a row of their own.')
    if name.strip().lower() in _NOT_NAMES or len(letters) == 1 == len(name):
        return _problem('odd', 'look', 'name', "This doesn't look like a person's name.")
    return None


def _problem(code: str, level: str, field: str, text: str, better: Any = None) -> dict:
    out = {'code': code, 'level': level, 'field': field, 'text': text}
    return out if better is None else dict(out, better=better)


# ── What is kept ────────────────────────────────────────────────────────────

def _sql(statement: str, values, fetch: bool = False):
    """The documents are read and written in one go, not one by one."""
    from sqlalchemy import text
    from db_adapter import _ensure_native_table
    from db_pg import get_session
    with get_session(primary=True) as s:
        _ensure_native_table(s)
        done = s.execute(text(statement), values)
        return done.fetchall() if fetch else done.rowcount


def listed(event_id: str) -> List[dict]:
    """The people added to the event from lists, in the order they were added."""
    rows = _sql("SELECT doc_id, data_json FROM native_document_store WHERE collection_name = :c AND doc_id LIKE :i",
                {'c': COLLECTION, 'i': f'{event_id}:%'}, fetch=True)
    people = [dict(json.loads(data), id=doc_id.rsplit(':', 1)[-1]) for doc_id, data in rows]
    return sorted((p for p in people if p.get('event_id') == event_id),
                  key=lambda p: (p.get('added_at') or '', p.get('nth') or 0))


def _id(key: str, kind: str) -> str:
    return hashlib.sha256(f'{key}|{kind}'.encode()).hexdigest()[:32]


def _write(event_id: str, people: Iterable[dict]) -> None:
    rows = [{'c': COLLECTION, 'i': f"{event_id}:{p['id']}", 'd': json.dumps({k: v for k, v in p.items() if k != 'id'},
                                                                            ensure_ascii=False)} for p in people]
    if rows:
        _sql("INSERT INTO native_document_store (collection_name, doc_id, data_json, updated_at) "
             "VALUES (:c, :i, :d, CURRENT_TIMESTAMP) ON CONFLICT (collection_name, doc_id) "
             "DO UPDATE SET data_json = excluded.data_json, updated_at = CURRENT_TIMESTAMP", rows)


def _delete(event_id: str, ids: Iterable[str]) -> None:
    rows = [{'c': COLLECTION, 'i': f'{event_id}:{i}'} for i in ids]
    if rows:
        _sql("DELETE FROM native_document_store WHERE collection_name = :c AND doc_id = :i", rows)


def _marks(db, event_id: str) -> dict:
    doc = db.collection(CHECKS).document(event_id).get()
    kept = (doc.to_dict() or {}) if doc.exists else {}
    return {'names': kept.get('names') or {}, 'ok': kept.get('ok') or {}}


def found_right(db, event_id: str) -> Dict[str, str]:
    """What the organiser looked at and found right: {'<code>|<person>': the name then}."""
    return _marks(db, event_id)['ok']


# ── For services_certificates.recipients ────────────────────────────────────

def complete(db, event_id: str, event: dict, owed: List[dict]) -> List[dict]:
    """The event's own people, then those from the organiser's lists; with the
    names the organiser corrected. Somebody in both gets one certificate, with
    the list's details (a paper's title, say) on it."""
    out, by_pair = list(owed), {}
    for r in out:
        by_pair.setdefault((r['person_key'], r['cert_type']), r)
    for p in listed(event_id):
        extra = {('institution' if k == 'college' else k): p[k] for k in DETAILS if p.get(k)}
        here = by_pair.get((p['person_key'], p['cert_type']))
        if here is not None:
            here.update(extra)
            continue
        own = {}
        if p['cert_type'] == _own_kind('participation', event):
            own = {k: float(event.get(f'activity_{k}') or 0) or None for k in ('hours', 'points')}
        person = dict({'designation': '', 'institution': '', 'team': ''}, name=p['name'], email=p.get('email') or '',
                      usn=p.get('usn') or '', person_key=p['person_key'], cert_type=p['cert_type'], listed=p['id'],
                      **{**own, **extra})
        by_pair[(p['person_key'], p['cert_type'])] = person
        out.append(person)
    return with_names(db, event_id, out)


def with_names(db, event_id: str, people: List[dict]) -> List[dict]:
    """The people with the names corrected for their certificates. A correction
    counts as long as the name it corrected still stands there."""
    names = _marks(db, event_id)['names']
    for r in people if names else ():
        better = names.get(r['person_key'])
        if better and better.get('was') == r['name']:
            r['name'] = better['name']
    return people


# ── What is wrong with a list, before it is saved ───────────────────────────

def _number(text: str) -> Optional[float]:
    found = re.fullmatch(r'(\d{1,4}(?:[.,]\d{1,2})?)\s*(hours?|hrs?|h|points?|pts?|credits?)?', str(text).strip(), re.I)
    return float(found.group(1).replace(',', '.')) if found else None


class _Known:
    """The people the event has already, to find a listed one among them."""

    def __init__(self, db, event_id: str, event: dict, without: str = ''):
        import services_certificates as certs
        self.pairs = {(r['person_key'], r['cert_type']) for r in certs.recipients(db, event_id, event)
                      if not without or r.get('listed') != without}
        self.pairs |= {(c['person_key'], c['cert_type']) for c in certs.for_event(event_id)}
        people = certs.registered_people(db, event_id)
        self.by_email = {p['email']: p for p in people if p['email']}
        self.by_usn = {p['usn'].strip().upper(): p for p in people if p['usn']}
        names = Counter(p['name'].casefold() for p in people)
        self.by_name = {p['name'].casefold(): p for p in people if names[p['name'].casefold()] == 1}


def check(db, event_id: str, event: dict, people: List[dict], default_kind: str = '', without: str = '') -> dict:
    """Every row with what is wrong: {'rows', 'counts', 'kinds'}. A problem's level
    says what it does: `stop` must be put right or left out, `skip` is left out by
    itself, `look` is only pointed out, `good` is something found for the organiser.
    `without` is a listed person who is being changed, and so doesn't count as in the event."""
    known, seen, names, rows = _Known(db, event_id, event, without), {}, {}, []
    for person in people[:lists.MAX_ROWS]:
        rows.append(_checked(person, event, default_kind, known, seen, names))
    kinds = Counter(r['cert_type'] for r in rows if r['state'] in ('ready', 'look'))
    return {'rows': rows, 'counts': dict(Counter(r['state'] for r in rows)), 'kinds': dict(kinds)}


def _checked(person: dict, event: dict, default_kind: str, known: _Known, seen: dict, names: dict) -> dict:
    from services_certificates import person_key
    row = {k: lists.tidy(person.get(k, ''), limit) for k, (_label, limit) in lists.FIELDS.items()}
    row.update(line=int(person.get('line') or 0), twin=bool(person.get('twin')), out=bool(person.get('out')))
    problems: List[dict] = []
    details = [k for k in DETAILS if row[k] and k != 'position']
    row['email'] = row['email'].lower().removeprefix('mailto:')
    row['usn'] = row['usn'].upper()
    if not row['name']:
        problems.append(_problem('name', 'stop', 'name', 'The name is missing.'))
    else:
        problems += filter(None, [name_problem(row['name'])])
    _check_kind(row, event, default_kind, problems)
    _check_email(row, problems)
    for field in ('hours', 'points'):
        if row[field] and _number(row[field]) is None:
            problems.append(_problem('number', 'stop', field,
                                     f'{lists.FIELDS[field][0]} must be a number, such as 12.'))
    _find_person(row, known, problems)
    nth = 1 if row['out'] else _namesake(row, names, problems)
    # Somebody known by their USN only keeps the key the event has them under
    row['person_key'] = row.pop('found', '') or person_key(row['email'], row['usn'], row['name'],
                                                           'list' if nth == 1 else f'list-{nth}')
    if not row['out'] and not any(p['level'] in ('stop', 'skip') for p in problems):
        _check_twice(row, details, known, seen, problems)
    row['problems'] = problems
    levels = {p['level'] for p in problems}
    row['state'] = 'out' if row['out'] else next((s for s in ('stop', 'skip', 'look') if s in levels), 'ready')
    return row


def _namesake(row: dict, names: dict, problems: List[dict]) -> int:
    """Which one of the people with this name and nothing else in the list this is."""
    if not row['name'] or row['email'] or row['usn']:
        return 1
    first = names.setdefault((row['name'].casefold(), row['cert_type']), [row['line'], 0])
    if first[1] and not row['twin']:
        problems.append(_problem('same_name', 'skip', 'name',
                                 f'The same name is on line {first[0]}, and neither has an email or USN.'))
        return 1
    first[1] += 1
    return first[1]


def _check_twice(row: dict, details: List[str], known: _Known, seen: dict, problems: List[dict]) -> None:
    pair = (row['person_key'], row['cert_type'])
    if pair in seen:
        problems.append(_problem('twice', 'skip', 'name', f'The same person is on line {seen[pair]}.'))
    elif pair in known.pairs and details:
        problems.append(_problem('known', 'good', 'name',
                                 'Gets this certificate already. The details from the list are added to it.'))
    elif pair in known.pairs:
        problems.append(_problem('known', 'skip', 'name', 'Gets this certificate already.'))
    seen.setdefault(pair, row['line'])


def _check_kind(row: dict, event: dict, default_kind: str, problems: List[dict]) -> None:
    """`cert_type` becomes one of the portal's kinds, `position` a number."""
    from services_certificates import TYPES
    said, kind, place = row['cert_type'], None, None
    if said:
        kind, place = kind_of(said)
        if kind is None:
            problems.append(_problem('kind', 'stop', 'cert_type',
                                     f'“{said[:40]}” is not a kind of certificate here. Choose one.'))
    if row['position'] and (kind in _PLACES or not said):
        by_place, number = kind_of(row['position'])
        if number:
            kind, place = by_place, number             # the place decides between winner, runner-up and the others
        elif by_place and not said:
            kind = by_place                            # “Consolation” in a column of prizes
        else:
            problems.append(_problem('place', 'stop', 'position', 'The place must be a number, such as 3.'))
    if kind is None and not said:
        kind = default_kind if default_kind in TYPES else 'participation'
    kind = _own_kind(kind, event)
    if kind == 'position' and not place and not any(p['code'] == 'place' for p in problems):
        problems.append(_problem('place', 'stop', 'position', 'Which place? Write a number, such as 3.'))
    if any(p['code'] in ('kind', 'place') for p in problems):
        return                                 # what was written stays: it is still wrong when the row comes back
    if place and place > MAX_PLACE:
        place = None
    row['usual'] = not said and not row['position']    # the kind chosen for everybody, not the row's own
    row['cert_type'], row['position'] = kind or '', (place or _PLACES[kind]) if kind in ('winner', 'runner_up') else (
        place if kind == 'position' else None)


def _check_email(row: dict, problems: List[dict]) -> None:
    from utils_validation import validate_email
    if row['email'] and not validate_email(row['email']):
        better = re.sub(r'\s+', '', row['email']).replace(',', '.').strip('.;:<>')
        problems.append(_problem('email', 'stop', 'email', "This email address isn't complete or has a mistake in it.",
                                 better if validate_email(better) else None))


def _find_person(row: dict, known: _Known, problems: List[dict]) -> None:
    """The listed person among those registered, so that the certificate is the
    same person's, reaches their account and isn't made twice."""
    by_usn = known.by_usn.get(row['usn']) if row['usn'] else None
    person = known.by_email.get(row['email']) if row['email'] else by_usn
    if person:                                         # what the list leaves out, the registration knows
        for field in ('usn', 'college', 'team', 'designation'):
            row[field] = row[field] or person.get('institution' if field == 'college' else field) or ''
    if by_usn and row['email'] != by_usn['email']:
        if row['email']:
            text = f"Registered for the event with {by_usn['email'] or 'no email'}."
            problems.append(_problem('other_email', 'look', 'email', text, by_usn['email'] or None))
            return
        row['email'] = by_usn['email']
        problems.append(_problem('found', 'good', 'email', 'The email comes from their registration.'))
    elif by_usn and not row['email']:
        row['found'] = by_usn['person_key']
    elif not row['email'] and not row['usn'] and row['name']:
        same = known.by_name.get(row['name'].casefold())
        if same and (same['email'] or same['usn']) and not row['twin']:
            address = same['email'] or same['usn']
            text = f"Somebody with this name is registered ({address}). Is it the same person?"
            problems.append(_problem('registered', 'look', 'email' if same['email'] else 'usn', text, address))


# ── Saving, changing, removing ──────────────────────────────────────────────

def save(db, event_id: str, event: dict, people: List[dict], default_kind: str = '', actor: str = '',
         source: str = '') -> dict:
    """Keep the rows that are right: {'saved', 'left_out', 'batch'}. Unsaved when
    a row still has something that must be put right."""
    from utils import log_action
    if len(people) > lists.MAX_ROWS:
        raise PeopleError(f"At most {lists.MAX_ROWS:,} people go in at once.")
    checked = check(db, event_id, event, people, default_kind)
    if checked['counts'].get('stop'):
        raise Unsaved(checked)
    wanted = [r for r in checked['rows'] if r['state'] in ('ready', 'look')]
    batch, now = uuid.uuid4().hex[:12], datetime.datetime.now(datetime.timezone.utc).isoformat()
    issued = _issued(event_id)
    kept = [_kept(r, event_id, actor, now, batch, source, n) for n, r in enumerate(wanted)
            if (r['person_key'], r['cert_type']) not in issued]
    _write(event_id, kept)
    if kept:
        log_action(db, 'CERT_PEOPLE_ADDED', f"{actor}: {len(kept)} people for event {event_id} from "
                                            f"{source or 'a list'} (batch {batch})")
    return {'saved': len(kept), 'left_out': len(checked['rows']) - len(kept), 'batch': batch}


def _kept(row: dict, event_id: str, actor: str, now: str, batch: str, source: str, nth: int) -> dict:
    out = {'id': _id(row['person_key'], row['cert_type']), 'event_id': event_id, 'person_key': row['person_key'],
           'cert_type': row['cert_type'], 'added_by': actor, 'added_at': now, 'batch': batch, 'source': source[:80],
           'nth': nth}
    out.update({k: row[k] for k in ('name', 'email', 'usn') + DETAILS if row.get(k)})
    out.update({k: _number(row[k]) for k in ('hours', 'points') if row.get(k)})
    return out


def _issued(event_id: str) -> set:
    import services_certificates as certs
    return {(c['person_key'], c['cert_type']) for c in certs.for_event(event_id)}


def _one(event_id: str, person_id: str) -> dict:
    found = next((p for p in listed(event_id) if p['id'] == person_id), None)
    if found is None:
        raise PeopleError("This person isn't in the list any more.")
    if (found['person_key'], found['cert_type']) in _issued(event_id):
        raise PeopleError(f"{found['name']} has the certificate already. Correct it, or take it back, under “Send”.")
    return found


def change(db, event_id: str, event: dict, person_id: str, values: dict, actor: str = '') -> dict:
    """Change a person who was added from a list, until the certificate is issued."""
    from utils import log_action
    old = _one(event_id, person_id)
    row = {k: str(old.get(k) or '') for k in lists.FIELDS}
    row.update({k: str(v) for k, v in values.items() if k in lists.FIELDS})
    if row['cert_type'] not in _PLACES or ('cert_type' in values and 'position' not in values):
        row['position'] = ''
    checked = check(db, event_id, event, [row], without=person_id)['rows'][0]
    old_pair = (old['person_key'], old['cert_type'])
    if not (checked['email'] or checked['usn'] or old.get('email') or old.get('usn')) and (
            checked['name'].casefold() == old['name'].casefold()):
        checked['person_key'] = old['person_key']      # one of two people with this name stays the same one
    same = (checked['person_key'], checked['cert_type']) == old_pair
    stop = next((p['text'] for p in checked['problems'] if p['level'] == 'stop'
                 or (p['level'] == 'skip' and not (same and p['code'] == 'known'))), None)
    if stop:
        raise PeopleError(stop)
    new = _kept(checked, event_id, old.get('added_by', ''), old['added_at'], old.get('batch', ''),
                old.get('source', ''), old.get('nth', 0))
    _write(event_id, [dict(new, changed_by=actor)])
    if new['id'] != old['id']:
        _delete(event_id, [old['id']])
    log_action(db, 'CERT_PERSON_CHANGED',
               f"{actor}: {old['name']} → {new['name']} ({new['cert_type']}) for event {event_id}")
    return new


def remove(db, event_id: str, ids: Iterable[str] = (), batch: str = '', actor: str = '') -> int:
    """Remove listed people, or all of one list, whose certificate isn't issued: how many went."""
    from utils import log_action
    ids, issued = set(ids), _issued(event_id)
    gone = [p for p in listed(event_id) if (p['id'] in ids or (batch and p.get('batch') == batch))
            and (p['person_key'], p['cert_type']) not in issued]
    _delete(event_id, [p['id'] for p in gone])
    if gone:
        who = f'batch {batch}' if batch else ', '.join(p['name'] for p in gone[:5])
        log_action(db, 'CERT_PEOPLE_REMOVED', f"{actor}: {len(gone)} people of event {event_id} ({who})")
    return len(gone)


def batches(people: List[dict], issued: set) -> List[dict]:
    """The lists the people came from, the newest first, with how many can still be removed."""
    out: Dict[str, dict] = {}
    for p in people:
        b = out.setdefault(p.get('batch') or '', {
            'id': p.get('batch') or '', 'source': p.get('source') or '', 'at': p.get('added_at') or '',
            'by': p.get('added_by') or '', 'count': 0, 'open': 0})
        b['count'] += 1
        b['open'] += (p['person_key'], p['cert_type']) not in issued
    return sorted(out.values(), key=lambda b: b['at'], reverse=True)


# ── Names and "it's right", from the check ──────────────────────────────────

def correct_names(db, event_id: str, event: dict, names: Dict[str, str], actor: str = '') -> int:
    """Write these people's names so on their certificates of this event:
    {person_key: name}. In a list the name itself is changed; a registration
    stays as the participant wrote it."""
    import services_certificates as certs
    from utils import log_action
    names = {key: lists.tidy(name, lists.FIELDS['name'][1]) for key, name in names.items()}
    if not all(names.values()):
        raise PeopleError("A certificate needs a name.")
    marks, issued = _marks(db, event_id), {c['person_key'] for c in certs.for_event(event_id)}
    registered = {p['person_key'] for p in certs.registered_people(db, event_id)}
    from_lists, done, seen = [], [], set(issued)
    for p in listed(event_id):
        better = names.get(p['person_key'])
        if better and p['person_key'] not in issued | registered and p['name'] != better:
            from_lists.append(dict(p, name=better, changed_by=actor))
            seen.add(p['person_key'])
            done.append(f"{p['name']} → {better}")
    for r in certs.recipients(db, event_id, event):
        key, better = r['person_key'], names.get(r['person_key'])
        if better and key not in seen and r['name'] != better:
            before = marks['names'].get(key)
            was = before['was'] if before and before['name'] == r['name'] else r['name']
            marks['names'][key] = {'was': was, 'name': better}
            done.append(f"{r['name']} → {better}")
        seen.add(key)
    if done:
        _write(event_id, from_lists)
        db.collection(CHECKS).document(event_id).set(marks)
        log_action(db, 'CERT_NAMES_CORRECTED', f"{actor}: {len(done)} for event {event_id}: {'; '.join(done[:8])}")
    return len(done)


def mark_right(db, event_id: str, marks: Dict[str, str]) -> None:
    """Remember that the organiser found these right: {'<code>|<person>': the name}."""
    kept = _marks(db, event_id)
    kept['ok'].update({str(k)[:360]: str(v)[:120] for k, v in marks.items()})
    db.collection(CHECKS).document(event_id).set(kept)


# ── A certificate that is out already ───────────────────────────────────────

def correct_issued(db, event_id: str, number: str, name: str, email: str, actor: str = '') -> dict:
    """Put right the name or the email address of a certificate that was made:
    another name makes a new version of the same number, another address only
    moves it. Both are emailed again when the event emails its certificates."""
    import services_certificate_changes as changes
    import services_certificates as certs
    from utils import log_action
    from utils_validation import validate_email
    cert = certs.by_number(number)
    if not cert or cert['event_id'] != event_id or cert['status'] != 'valid':
        raise PeopleError("Only a valid certificate can be corrected.")
    name = lists.tidy(name, lists.FIELDS['name'][1])
    email = lists.tidy(email, lists.FIELDS['email'][1]).lower()
    if not name:
        raise PeopleError("A certificate needs a name.")
    if email and not validate_email(email):
        raise PeopleError("This email address isn't complete or has a mistake in it.")
    if name == cert['name'] and email == (cert['email'] or ''):
        raise PeopleError("Nothing was changed: the name and the email address are the same.")
    if email != (cert['email'] or ''):
        certs.update(cert['id'], recipient_email=email or None, emailed_at=None)
        log_action(db, 'CERT_EMAIL_CORRECTED', f"{actor}: {number} from {cert['email'] or 'none'} to {email or 'none'}")
        if name == cert['name']:
            certs.deliver(dict(cert, email=email))
    if name != cert['name']:
        cert = changes.new_version(number, actor, name=name)
        log_action(db, 'CERT_CORRECTED', f"{actor}: {number} version {cert['version']}, name now '{name}' "
                                         f"(event {event_id})")
    return certs.by_number(number)
