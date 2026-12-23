"""A judge who knows a team says so, and somebody else marks it (UPG-166).

The judge declares it on their own page, before they mark that entry. From then
on the entry isn't in their list and the scoring addresses refuse it; sharing
entries out among the judges gives it to somebody else. The entry's score is the
average of the marks it did get (services_leaderboard.py), so a judge who stands
aside never lowers it. The organiser is told, sees every conflict on the Judges'
marks page, and hands the entry to another judge or takes the conflict back.

Kept on the registration as `judge_conflicts`, {judge's email: {name, reason, at}},
so it holds in every later round. An entry never sees it.
"""
import datetime
import logging

from services_leaderboard import _excluded, judge_score
from services_own_entry import OWN_ENTRY, _clean, is_in, usn_of
from services_registration_state import entrant, entry_word

logger = logging.getLogger(__name__)
CONFLICT = "You told the organiser you know this entry, so another judge marks it."
REASON_CHARS = 200


def declared(entry) -> dict:
    """{judge's email: {name, reason, at}} for one registration."""
    found = (entry or {}).get('judge_conflicts')
    return {_clean(e): (c if isinstance(c, dict) else {}) for e, c in found.items()} if isinstance(found, dict) else {}


def has(entry, email) -> bool:
    return bool(_clean(email)) and _clean(email) in declared(entry)


def why_not(entry, email, usn='') -> str:
    """Why this judge never marks this entry: they are in it (UPG-633) or know
    it (UPG-166). '' when they may."""
    if is_in(entry, email, usn):
        return OWN_ENTRY
    return CONFLICT if has(entry, email) else ''


def _marked(entry, email) -> bool:
    return any(_clean(e) == _clean(email) and judge_score(s) is not None for e, s in (entry.get('scores') or {}).items())


def _entries(db, event_id) -> list:
    return [dict(doc.to_dict() or {}, id=doc.id)
            for doc in db.collection('registrations').where('event_id', '==', str(event_id)).stream()]


# ── The judge ───────────────────────────────────────────────────────────────

def for_judge(db, event_id, event, email) -> dict:
    """{'choices': entries they can still say they know, 'mine': the ones they said}."""
    usn, choices, mine = usn_of(db, email), [], []
    for entry in _entries(db, event_id):
        if _excluded(entry):
            continue
        row = {'id': entry['id'], 'name': entrant(entry), 'lead': str(entry.get('lead_name') or '').strip()}
        if has(entry, email):
            mine.append(dict(row, reason=declared(entry)[_clean(email)].get('reason') or ''))
        elif not is_in(entry, email, usn) and not _marked(entry, email):
            choices.append(row)
    names = [c['name'].lower() for c in choices]
    for row in choices:      # two entries of one name are told apart by who leads them
        if names.count(row['name'].lower()) > 1 and row['lead'] != row['name']:
            row['name'] = f"{row['name']} ({row['lead']})"
    if event.get('results_published'):
        choices = []
    return {'choices': sorted(choices, key=lambda r: r['name'].lower()), 'mine': sorted(mine, key=lambda r: r['name'].lower())}


def declare(db, event_id, event, reg_id, email, name, reason='') -> tuple:
    """(noted, what to tell the judge)."""
    ref = db.collection('registrations').document(str(reg_id or '-'))
    doc = ref.get()
    entry = (doc.to_dict() or {}) if doc.exists else {}
    word, email = entry_word(event), _clean(email)
    if str(entry.get('event_id') or '') != str(event_id) or _excluded(entry):
        return False, f"Choose a {word} that is still in this event."
    who = entrant(entry)
    if event.get('results_published'):
        return False, "The results are out, so this can't be changed now."
    if is_in(entry, email, usn_of(db, email)):
        return False, OWN_ENTRY
    if has(entry, email):
        return True, f"The organiser already knows. You don't mark {who}."
    if _marked(entry, email):
        return False, f"You have already marked {who} in this round, so this can't be noted now. Tell the organiser."
    kept = dict(declared(entry))
    kept[email] = {'name': str(name or '').strip() or email, 'reason': ' '.join(str(reason or '').split())[:REASON_CHARS],
                   'at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}
    ref.update({'judge_conflicts': kept})
    _tell_organiser(db, event_id, event, kept[email], who)
    return True, f"Noted. You don't mark {who}, and the organiser has been told."


def _tell_organiser(db, event_id, event, conflict, who) -> None:
    import services_naac
    to = services_naac.organiser_email(event) or _clean(event.get('created_by'))
    if not to:
        return
    from routes_notifications_v2 import create_notification
    try:
        create_notification(db, user_email=to, notif_type='judge_conflict', title="A judge can't mark an entry",
                            message=f"{conflict['name']} knows {who} ({event.get('title') or 'your event'}), so another judge has to mark it.",
                            link=f'/spoc/judging/audit/{event_id}')
    except Exception as exc:
        logger.warning('The organiser was not told of a conflict: %s', exc)


# ── The organiser ───────────────────────────────────────────────────────────

def for_organiser(db, regs, judges, *, everyone: bool, if_free: bool) -> list:
    """Every conflict in the event with who marks that entry instead. `regs` carry
    their `id`; `everyone`: each judge marks each entry; `if_free`: an entry given
    to nobody is marked by all."""
    usns, rows = {j['email']: usn_of(db, j['email']) for j in judges}, []
    for entry in regs:
        if not declared(entry) or _excluded(entry):
            continue
        able = [dict(j, name=j['name'] or j['email']) for j in judges if not why_not(entry, j['email'], usns[j['email']])]
        given = [j for j in able if j['email'] == _clean(entry.get('assigned_judge_email'))]
        markers = able if everyone else given or (able if if_free else [])
        for email, conflict in declared(entry).items():
            rows.append({'id': entry['id'], 'entry': entrant(entry), 'email': email, 'judge': conflict.get('name') or email,
                         'reason': conflict.get('reason') or '', 'at': conflict.get('at') or '',
                         'markers': [j['name'] for j in markers], 'here': entry.get('attendance') == 'Present',
                         'can_take': [j for j in able if j not in markers]})
    return sorted(rows, key=lambda r: (bool(r['markers']), r['entry'].lower(), r['judge'].lower()))


def hand_over(db, event_id, event, judges, reg_id, email) -> tuple:
    """Give an entry somebody knows to another judge: (done, what to tell the organiser)."""
    ref = db.collection('registrations').document(str(reg_id or '-'))
    doc = ref.get()
    entry = (doc.to_dict() or {}) if doc.exists else {}
    if str(entry.get('event_id') or '') != str(event_id) or not declared(entry) or _excluded(entry):
        return False, f"That {entry_word(event)} has no conflict noted in this event."
    who = entrant(entry)
    judge = next((j for j in judges if j['email'] == _clean(email)), None)
    if judge is None:
        return False, "Choose one of this event's judges."
    name = judge['name'] or judge['email']
    if why_not(entry, judge['email'], usn_of(db, judge['email'])):
        return False, f"{name} can't mark {who} either."
    given = {'assigned_judge_email': judge['email'], 'assigned_judge_name': name}
    room = str(entry.get('assigned_room') or '')
    if room.startswith('Judge: '):       # AI matching names the room after the judge
        given['assigned_room'] = room = f'Judge: {name}'
    ref.update(given)
    return True, f"{name} marks {who} now." + (f" The room is still {room}." if room and not room.startswith('Judge: ') else '')


def take_back(db, event_id, event, reg_id, email) -> tuple:
    """Remove a conflict noted by mistake: (done, what to tell the organiser)."""
    ref = db.collection('registrations').document(str(reg_id or '-'))
    doc = ref.get()
    entry = (doc.to_dict() or {}) if doc.exists else {}
    if str(entry.get('event_id') or '') != str(event_id) or not has(entry, email):
        return False, "That conflict isn't noted any more."
    kept = declared(entry)
    gone = kept.pop(_clean(email))
    ref.update({'judge_conflicts': kept})
    return True, f"{gone.get('name') or email} can mark {entrant(entry)} again."
