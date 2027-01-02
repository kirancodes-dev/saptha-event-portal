"""
services_privacy_records.py — the records besides the account, registrations,
forms and feedback that are about one person (UPG-854): their tickets, waiting
list entries, assessments, project, the sessions they starred, votes and
questions, and the devices that get their notices.

`of(db, email, regs)`: what the download says about them. Marks are left out (a
team never sees them, UPG-336) and so are codes that open something (the entry
QR's text, a device's push address).
`forget(db, email, gone, regs)`: what a deletion does to them, by the rule used
for registrations: the person's details go, the row stays where an event's
numbers are counted from it.
Each kind stands alone: one that can't be read or changed is logged, and the
others still go through.
"""
import json
import logging
import re
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

DELETED_NAME = 'Deleted user'
_TICKET = ('id', 'event_id', 'registration_id', 'ticket_code', 'ticket_type', 'lead_name', 'user_email',
           'seat_assignment', 'gate_assignment', 'price', 'status', 'checked_in_at', 'created_at')
_WAITING = ('id', 'event_id', 'name', 'email', 'phone', 'status', 'joined_at')
_PROJECT = ('id', 'event_id', 'registration_id', 'team_name', 'project_title', 'tagline', 'problem_statement',
            'solution_overview', 'tech_stack', 'github_url', 'demo_url', 'video_url', 'slide_deck_url',
            'milestone_stage', 'submitted_at')
_ASSESSMENT = ('id', 'event_id', 'registration_id', 'status', 'started_at', 'submitted_at', 'answers', 'violations')


def _sql():
    from db_pg import get_session
    return get_session()


def _mine(db, collection, field, value):
    from google.cloud.firestore_v1.base_query import FieldFilter
    return [dict(d.to_dict() or {}, id=d.id) for d in
            db.collection(collection).where(filter=FieldFilter(field, '==', value)).stream()]


def _only(row, keys):
    return {k: row[k] for k in keys if row.get(k) not in (None, '')}


# ── A team-mate inside the form somebody else filled in ─────────────────────

_MEMBER_ANSWER = re.compile(r'^(member_\d+)_')


def _answer_emails(answers):
    """{'member_1': 'manu@…'}: whom each member part of a form's answers is about."""
    return {k[:-len('_email')]: str(v or '').strip().lower() for k, v in answers.items()
            if _MEMBER_ANSWER.match(k) and k.endswith('_email')}


def own_answers(answers, email: str) -> dict:
    """A form's answers without the parts about other team members."""
    answers = answers if isinstance(answers, dict) else {}
    about = _answer_emails(answers)
    return {k: v for k, v in answers.items()
            if not _MEMBER_ANSWER.match(k) or about.get(_MEMBER_ANSWER.match(k).group(1)) == email}


def without_member(reg: dict, email: str, gone: str) -> dict:
    """What changes in a registration (or the copy of one a waiting list keeps)
    when this member is taken out of it: their entry and their answers."""
    update = {}
    members = reg.get('members') or []
    if any(str((m or {}).get('email') or '').strip().lower() == email for m in members):
        update['members'] = [
            {**m, 'name': DELETED_NAME, 'email': gone, 'phone': '', 'usn': ''}
            if str((m or {}).get('email') or '').strip().lower() == email else m for m in members]
    for field in ('form_answers', 'answers'):
        answers = reg.get(field) if isinstance(reg.get(field), dict) else {}
        parts = {part for part, who in _answer_emails(answers).items() if who == email}
        if parts:
            update[field] = {k: '' if _MEMBER_ANSWER.match(k) and _MEMBER_ANSWER.match(k).group(1) in parts else v
                             for k, v in answers.items()}
    return update


# ── The download ────────────────────────────────────────────────────────────

def _tickets(db, email, regs):
    return [_only(t, _TICKET) for t in _mine(db, 'tickets', 'user_email', email)]


def _waitlist(db, email, regs):
    from services_privacy import _own_view   # their team-mates' details left out, as on a registration
    return [dict(_only(w, _WAITING), **({'registration': _own_view(w['reg_data'], email)} if w.get('reg_data') else {}))
            for w in _mine(db, 'waitlists', 'email', email)]


def _assessments(db, email, regs):
    return [_only(a, _ASSESSMENT) for a in _mine(db, 'exam_attempts', 'user_email', email)]


def _projects(db, email, regs):
    return [_only(p, _PROJECT) for reg_id in regs for p in _mine(db, 'project_submissions', 'registration_id', reg_id)]


def _sessions(db, email, regs):
    from models_pg import SessionAttendance, SessionStar
    with _sql() as s:
        came = s.query(SessionAttendance).filter(SessionAttendance.reg_id.in_(list(regs))).all() if regs else []
        return ([{'event_id': r.event_id, 'session_id': r.session_id, 'starred': True}
                 for r in s.query(SessionStar).filter(SessionStar.email == email)]
                + [{'event_id': r.event_id, 'session_id': r.session_id, 'attended_at': r.scanned_at} for r in came])


def _live(db, email, regs):
    from models_pg import LivePoll, LivePollVote, LiveQuestion, LiveQuestionVote
    with _sql() as s:
        votes = s.query(LivePollVote).filter(LivePollVote.key.endswith(f':{email}', autoescape=True)).all()
        polls = {p.id: p for p in s.query(LivePoll).filter(LivePoll.id.in_([v.poll_id for v in votes]))} if votes else {}
        out = []
        for v in votes:
            poll = polls.get(v.poll_id)
            options = json.loads(poll.options_json) if poll else []
            out.append({'poll': poll.question if poll else '',
                        'answer': [options[i] for i in json.loads(v.choices_json or '[]')
                                   if isinstance(i, int) and i < len(options)]})
        out += [{'question_asked': q.text, 'event_id': q.event_id, 'asked_at': q.created_at}
                for q in s.query(LiveQuestion).filter(LiveQuestion.asked_by == email)]
        liked = [v.question_id for v in
                 s.query(LiveQuestionVote).filter(LiveQuestionVote.key.endswith(f':{email}', autoescape=True))]
        out += [{'question_upvoted': q.text, 'event_id': q.event_id}
                for q in s.query(LiveQuestion).filter(LiveQuestion.id.in_(liked))] if liked else []
        return out


def _devices(db, email, regs):
    from models_pg import PushSubscription
    with _sql() as s:
        return [{'service': urlsplit(r.endpoint or '').hostname or '', 'since': str(r.created_at or '')}
                for r in s.query(PushSubscription).filter(PushSubscription.user_email == email)]


def _choices(db, email, regs):
    doc = db.collection('notification_preferences').document(email).get()
    return (doc.to_dict() or {}) if doc.exists else {}


SECTIONS = {'tickets': _tickets, 'waiting_lists': _waitlist, 'assessments': _assessments, 'projects': _projects,
            'agenda_sessions': _sessions, 'live_votes_and_questions': _live,
            'devices_that_get_notices': _devices, 'notice_choices': _choices}


def of(db, email: str, regs) -> dict:
    """{section: rows} for the download. `regs`: ids of the registrations they are on."""
    out = {}
    for name, read in SECTIONS.items():
        try:
            out[name] = read(db, email, list(regs))
        except Exception:
            logger.exception("Could not list %s for a data export", name)
            out[name] = []
    return out


# ── The deletion ────────────────────────────────────────────────────────────

def _forget_tickets(db, email, gone, regs):
    mine = _mine(db, 'tickets', 'user_email', email)
    for t in mine:   # the QR's text holds the name too
        db.collection('tickets').document(t['id']).update(
            {'user_email': gone, 'lead_name': DELETED_NAME, 'signed_token': '', 'qr_token': ''})
    return len(mine)


def _forget_waitlist(db, email, gone, regs):
    mine = _mine(db, 'waitlists', 'email', email)
    for w in mine:
        update = {'name': DELETED_NAME, 'email': gone, 'user_email': gone, 'phone': '', 'reg_data': {}}
        if w.get('status') == 'waiting':
            update['status'] = 'cancelled'   # nobody is there to take the place
        db.collection('waitlists').document(w['id']).update(update)
    done = len(mine)
    for doc in db.collection('waitlists').stream():   # waiting in somebody else's team
        entry = (doc.to_dict() or {}).get('reg_data') or {}
        update = without_member(entry, email, gone)
        if update:
            db.collection('waitlists').document(doc.id).update({'reg_data': {**entry, **update}})
            done += 1
    return done


def _forget_answers(db, email, gone, regs):
    """The form a lead sent says who their members are."""
    done = 0
    for doc in db.collection('form_submissions').stream():
        update = without_member({'answers': (doc.to_dict() or {}).get('answers')}, email, gone)
        if update:
            db.collection('form_submissions').document(doc.id).update(update)
            done += 1
    return done


def _forget_assessments(db, email, gone, regs):
    mine = _mine(db, 'exam_attempts', 'user_email', email)
    for a in mine:
        db.collection('exam_attempts').document(a['id']).update({'user_email': gone, 'answers': {}, 'violations': []})
    return len(mine)


def _forget_transfers(db, email, gone, regs):
    """A ticket they passed on or were given names them in its history."""
    done = 0
    for doc in db.collection('registrations').stream():
        history = (doc.to_dict() or {}).get('transfers') or []
        if not any(email in (h.get('from'), h.get('to'), h.get('by')) for h in history):
            continue
        db.collection('registrations').document(doc.id).update({'transfers': [
            {**h, **{k: gone for k in ('from', 'to', 'by') if h.get(k) == email},
             **({'from_name': DELETED_NAME} if h.get('from') == email else {})} for h in history]})
        done += 1
    return done


def _forget_live(db, email, gone, regs):
    """A vote still counts, for nobody in particular; stars only served the person."""
    from models_pg import LivePollVote, LiveQuestion, LiveQuestionVote, SessionStar
    with _sql() as s:
        done = s.query(SessionStar).filter(SessionStar.email == email).delete(synchronize_session=False)
        done += s.query(LiveQuestion).filter(LiveQuestion.asked_by == email).update(
            {'asked_by': gone}, synchronize_session=False)
        for model in (LivePollVote, LiveQuestionVote):
            for row in s.query(model).filter(model.key.endswith(f':{email}', autoescape=True)).all():
                row.key = row.key[:-len(email)] + gone
                done += 1
        s.commit()
        return done


def _forget_devices(db, email, gone, regs):
    from models_pg import PushSubscription
    with _sql() as s:
        done = s.query(PushSubscription).filter(PushSubscription.user_email == email).delete(synchronize_session=False)
        s.commit()
        return done


def _forget_choices(db, email, gone, regs):
    db.collection('notification_preferences').document(email).delete()
    return 0


def forget(db, email: str, gone: str, regs=()) -> dict:
    """Take the person out of these records; returns how many rows changed."""
    counts = {}
    for name, clear in (('tickets', _forget_tickets), ('waiting_lists', _forget_waitlist), ('answers', _forget_answers),
                        ('assessments', _forget_assessments), ('transfers', _forget_transfers),
                        ('live', _forget_live), ('devices', _forget_devices), ('choices', _forget_choices)):
        try:
            done = clear(db, email, gone, list(regs))
        except Exception:
            logger.exception("Removing a person from %s for a deletion failed", name)
            continue
        if done:
            counts[name] = done
    return counts
