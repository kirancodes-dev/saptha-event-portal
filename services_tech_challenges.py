"""
services_tech_challenges.py — the challenge board (UPG-608).

A CTF's flags, or a coding contest's expected answers, with a live scoreboard.

The board lives in the event's `tech.challenges` part (services_tech.save_part):

    settings: {opens_at, closes_at (ISO UTC), max_tries_per_minute (10),
               scoreboard_public (True), freeze_at (optional ISO UTC),
               case_sensitive (False)}
    items:    [{id, title, category, points, description, flag_hash,
                case_sensitive, hint, released, released_at}]

A flag is never stored: only an HMAC-SHA256 of its normalised text, keyed by
the event id and the app's SECRET_KEY. Each challenge keeps the case rule its
flag was hashed with, so changing the default later doesn't break old flags.

Solves are in `tech_solves` (one document per team and challenge, so a second
correct answer can't double the points) and each team's tries in `tech_tries`
(the last minute's timestamps, for the per-minute limit).
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import hmac
import io
import uuid
from typing import Dict, List, Optional, Tuple

import services_tech as st
from services_registration_state import own_team

CATEGORIES = ('Web', 'Crypto', 'Forensics', 'Pwn', 'Reverse', 'Misc', 'Algorithms', 'Output')
DEFAULT_TRIES = 10
DEFAULTS = {'opens_at': '', 'closes_at': '', 'max_tries_per_minute': DEFAULT_TRIES,
            'scoreboard_public': True, 'freeze_at': '', 'case_sensitive': False}
SOLVES, TRIES = 'tech_solves', 'tech_tries'
MAX_FLAG = 500


# ── The board's data ────────────────────────────────────────────────────────

def board(event: dict) -> dict:
    p = st.part(event, 'challenges')
    settings = dict(DEFAULTS)
    settings.update({k: v for k, v in (p.get('settings') or {}).items() if k in DEFAULTS})
    items = [dict(i) for i in (p.get('items') or []) if isinstance(i, dict)]
    return {'settings': settings, 'items': items}


def settings(event: dict) -> dict:
    return board(event)['settings']


def items(event: dict) -> List[dict]:
    return board(event)['items']


def released(event: dict) -> List[dict]:
    return [i for i in items(event) if i.get('released')]


def find(event: dict, cid) -> Optional[dict]:
    return next((i for i in items(event) if str(i.get('id')) == str(cid)), None)


def _save(db, event_id: str, event: dict, b: dict) -> None:
    st.save_part(db, event_id, event, 'challenges', {'settings': b['settings'], 'items': b['items']})


def tries_limit(event: dict) -> int:
    try:
        n = int(settings(event).get('max_tries_per_minute') or DEFAULT_TRIES)
    except (TypeError, ValueError):
        n = DEFAULT_TRIES
    return max(n, 1)


# ── Flags ───────────────────────────────────────────────────────────────────

def _secret() -> str:
    try:
        from flask import current_app
        return str(current_app.config.get('SECRET_KEY') or '')
    except RuntimeError:          # no app context
        return ''


def normalize(flag, case_sensitive: bool = False) -> str:
    text = str(flag or '').strip()
    return text if case_sensitive else text.lower()


def hash_flag(event_id, flag, case_sensitive: bool = False) -> str:
    """HMAC-SHA256 of the normalised flag, keyed by the event id and the app's secret."""
    key = (str(event_id) + _secret()).encode('utf-8')
    return hmac.new(key, normalize(flag, case_sensitive).encode('utf-8'), hashlib.sha256).hexdigest()


def _case(event: dict, challenge: dict) -> bool:
    if 'case_sensitive' in challenge:
        return bool(challenge.get('case_sensitive'))
    return bool(settings(event).get('case_sensitive'))


def check(event: dict, challenge: dict, flag) -> bool:
    """Is `flag` this challenge's flag or answer? (Says nothing about how close it was.)"""
    stored = str((challenge or {}).get('flag_hash') or '')
    if not stored or not str(flag or '').strip():
        return False
    given = hash_flag(str(event.get('id') or ''), flag, _case(event, challenge))
    return hmac.compare_digest(given, stored)


# ── The window ──────────────────────────────────────────────────────────────

def window(event: dict, when: Optional[datetime.datetime] = None) -> str:
    """'open', 'not_yet' or 'closed'."""
    when = when or st.now()
    s = settings(event)
    opens, closes = st.parse_iso(s.get('opens_at')), st.parse_iso(s.get('closes_at'))
    if opens and when < opens:
        return 'not_yet'
    if closes and when >= closes:
        return 'closed'
    return 'open'


def frozen(event: dict, when: Optional[datetime.datetime] = None) -> bool:
    at = st.parse_iso(settings(event).get('freeze_at'))
    return bool(at and (when or st.now()) >= at)


# ── Staff: settings and challenges ──────────────────────────────────────────

def _int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _yes(value) -> bool:
    return str(value or '').strip().lower() in ('1', 'yes', 'on', 'true')


def save_settings(db, event_id: str, event: dict, form) -> Tuple[bool, str]:
    from services_hackathon import parse_local
    b = board(event)
    s = dict(b['settings'])
    times = {}
    for name in ('opens_at', 'closes_at', 'freeze_at'):
        raw = str(form.get(name) or '').strip()
        when = parse_local(raw, event) if raw else None
        if raw and not when:
            return False, "Enter dates and times as shown in the date picker."
        times[name] = when
    if times['opens_at'] and times['closes_at'] and times['closes_at'] <= times['opens_at']:
        return False, "The board must close after it opens."
    for name, when in times.items():
        s[name] = st.iso(when) if when else ''
    tries = _int(form.get('max_tries_per_minute'), DEFAULT_TRIES)
    if tries < 1 or tries > 1000:
        return False, "Tries per minute must be between 1 and 1000."
    s['max_tries_per_minute'] = tries
    s['scoreboard_public'] = _yes(form.get('scoreboard_public'))
    was_case = bool(s.get('case_sensitive'))
    s['case_sensitive'] = _yes(form.get('case_sensitive'))
    b['settings'] = s
    _save(db, event_id, event, b)
    note = ''
    if was_case != s['case_sensitive'] and b['items']:
        note = (" Flags already entered keep the case rule they were saved with; "
                "enter a flag again to use the new one.")
    return True, "Challenge board settings saved." + note


def _fields(form) -> Tuple[Optional[dict], str]:
    title = str(form.get('title') or '').strip()[:200]
    if not title:
        return None, "Give the challenge a title."
    category = str(form.get('category') or '').strip()
    if category == 'other' or not category:
        category = str(form.get('category_other') or '').strip()[:60] or 'Misc'
    points = _int(form.get('points'), 0)
    if points < 1 or points > 100000:
        return None, "Points must be a whole number above 0."
    return {'title': title, 'category': category[:60], 'points': points,
            'description': str(form.get('description') or '').strip()[:10000],
            'hint': str(form.get('hint') or '').strip()[:2000]}, ''


def add(db, event_id: str, event: dict, form, actor: str = '') -> Tuple[bool, str]:
    fields, problem = _fields(form)
    if not fields:
        return False, problem
    flag = str(form.get('flag') or '')[:MAX_FLAG]
    if not flag.strip():
        return False, "Enter the flag or answer teams must submit."
    b = board(event)
    case = bool(b['settings'].get('case_sensitive'))
    release = _yes(form.get('released'))
    item = dict(fields, id=uuid.uuid4().hex[:10], case_sensitive=case,
                flag_hash=hash_flag(event_id, flag, case), released=release,
                released_at=st.iso(st.now()) if release else '', created_by=actor)
    b['items'].append(item)
    _save(db, event_id, event, b)
    return True, f"Challenge “{fields['title']}” added" + (" and released." if release else " (hidden until you release it).")


def update(db, event_id: str, event: dict, cid, form) -> Tuple[bool, str]:
    b = board(event)
    item = next((i for i in b['items'] if str(i.get('id')) == str(cid)), None)
    if not item:
        return False, "That challenge no longer exists."
    fields, problem = _fields(form)
    if not fields:
        return False, problem
    item.update(fields)
    flag = str(form.get('flag') or '')[:MAX_FLAG]
    if flag.strip():          # blank keeps the old flag
        case = bool(b['settings'].get('case_sensitive'))
        item['case_sensitive'] = case
        item['flag_hash'] = hash_flag(event_id, flag, case)
    _save(db, event_id, event, b)
    return True, f"Challenge “{item['title']}” saved."


def set_released(db, event_id: str, event: dict, cid, release: bool) -> Tuple[bool, str]:
    b = board(event)
    item = next((i for i in b['items'] if str(i.get('id')) == str(cid)), None)
    if not item:
        return False, "That challenge no longer exists."
    item['released'] = bool(release)
    if release and not item.get('released_at'):
        item['released_at'] = st.iso(st.now())
    _save(db, event_id, event, b)
    return True, f"“{item['title']}” is " + ("released: teams can see it." if release else "hidden from teams.")


def delete(db, event_id: str, event: dict, cid) -> Tuple[bool, str]:
    b = board(event)
    keep = [i for i in b['items'] if str(i.get('id')) != str(cid)]
    if len(keep) == len(b['items']):
        return False, "That challenge no longer exists."
    gone = next(i for i in b['items'] if str(i.get('id')) == str(cid))
    b['items'] = keep
    _save(db, event_id, event, b)
    return True, f"Challenge “{gone.get('title')}” deleted; its solves no longer count."


# ── Teams: submitting ───────────────────────────────────────────────────────

def solve_id(event_id, reg_id, cid) -> str:
    return f"{event_id}__{reg_id}__{cid}"


def submit(db, event_id: str, event: dict, reg_id: str, cid, flag, actor: str = '') -> Tuple[bool, str]:
    """A team's answer to one challenge: (correct, message)."""
    challenge = find(event, cid)
    if not challenge or not challenge.get('released'):
        return False, "That challenge isn't open."
    state = window(event)
    if state == 'not_yet':
        return False, "The challenge board hasn't opened yet."
    if state == 'closed':
        return False, "The challenge board has closed; no more answers are taken."
    if db.collection(SOLVES).document(solve_id(event_id, reg_id, challenge['id'])).get().exists:
        return False, "Your team has already solved this challenge."
    if not str(flag or '').strip():
        return False, "Enter a flag or answer."

    moment = st.now()
    ref = db.collection(TRIES).document(f"{event_id}__{reg_id}")
    snap = ref.get()
    tries = (snap.to_dict() or {}) if snap.exists else {}
    since = moment - datetime.timedelta(minutes=1)
    recent = [t for t in (tries.get('recent') or []) if (st.parse_iso(t) or moment) > since]
    if len(recent) >= tries_limit(event):
        return False, "Too many tries; wait a minute and try again."
    recent.append(st.iso(moment))
    correct = check(event, challenge, str(flag)[:MAX_FLAG])
    ref.set({'event_id': str(event_id), 'reg_id': str(reg_id), 'recent': recent,
             'total': int(tries.get('total') or 0) + 1,
             'wrong': int(tries.get('wrong') or 0) + (0 if correct else 1)})
    if not correct:
        return False, "Not correct. Try again."
    db.collection(SOLVES).document(solve_id(event_id, reg_id, challenge['id'])).set({
        'event_id': str(event_id), 'reg_id': str(reg_id), 'challenge_id': str(challenge['id']),
        'points': int(challenge.get('points') or 0), 'at': st.iso(moment), 'by': actor})
    return True, f"Correct! “{challenge.get('title')}” solved for {challenge.get('points')} points."


# ── The scoreboard ──────────────────────────────────────────────────────────

def solves(db, event_id: str, event: dict) -> List[dict]:
    """Every solve of a challenge that still exists, earliest first."""
    known = {str(i.get('id')) for i in items(event)}
    out = []
    for doc in db.collection(SOLVES).where('event_id', '==', str(event_id)).stream():
        s = doc.to_dict() or {}
        if str(s.get('challenge_id')) in known and st.parse_iso(s.get('at')):
            out.append(s)
    out.sort(key=lambda s: st.parse_iso(s['at']))
    return out


def public_name(reg: dict, reg_id: str = '') -> str:
    """A team's name for public pages: never an email."""
    for key in ('team_name', 'lead_name'):
        name = own_team(reg.get(key))
        if name and '@' not in name:
            return name
    return f"Team {str(reg_id)[-4:].upper()}" if reg_id else 'Team'


def scoreboard(db, event_id: str, event: dict, public: bool = False) -> dict:
    """{'rows', 'first_blood' {cid: reg_id}, 'per_challenge' {cid: [solve]}, 'frozen'}.

    Rows: reg_id, team, lead_email (staff only), score (points), solves,
    last_solve (ISO), first_bloods, solved (set of challenge ids), rank (None
    for a team with no points). The public view leaves out solves at or after
    `freeze_at`."""
    all_solves = solves(db, event_id, event)
    freeze = st.parse_iso(settings(event).get('freeze_at'))
    is_frozen = bool(public and freeze and st.now() >= freeze)
    if public and freeze:
        all_solves = [s for s in all_solves if st.parse_iso(s['at']) < freeze]
    regs = st.active_regs(db, event_id)
    names = {rid: public_name(reg, rid) for rid, reg in regs}
    first: Dict[str, str] = {}
    per: Dict[str, List[dict]] = {}
    for s in all_solves:
        if s['reg_id'] not in names:
            continue
        first.setdefault(str(s['challenge_id']), s['reg_id'])
        per.setdefault(str(s['challenge_id']), []).append(
            dict(s, team=names[s['reg_id']], first_blood=first[str(s['challenge_id'])] == s['reg_id']))
    rows = []
    for rid, reg in regs:
        mine = [s for s in all_solves if s['reg_id'] == rid]
        row = {'reg_id': rid, 'team': names[rid], 'score': sum(int(s.get('points') or 0) for s in mine),
               'solves': len(mine), 'last_solve': mine[-1]['at'] if mine else '',
               'solved': {str(s['challenge_id']) for s in mine},
               'first_bloods': sum(1 for cid, r in first.items() if r == rid)}
        if not public:
            row['lead_email'] = str(reg.get('lead_email') or reg.get('student_email') or '')
        rows.append(row)
    # more points first, then the earlier last solve; equal on both share a place
    scored = st.rank_rows([r for r in rows if r['score'] > 0], key=lambda r: (-r['score'], r['last_solve']))
    unplaced = sorted((r for r in rows if r['score'] <= 0), key=lambda r: r['team'].lower())
    for r in unplaced:
        r['rank'] = None          # no points yet: at the bottom, unplaced
    return {'rows': scored + unplaced, 'first_blood': first, 'per_challenge': per, 'frozen': is_frozen}


def team_row(board_: dict, reg_id: str) -> Optional[dict]:
    return next((r for r in board_['rows'] if r['reg_id'] == reg_id), None)


def scores_for_push(board_: dict) -> Dict[str, float]:
    return {r['reg_id']: float(r['score']) for r in board_['rows']}


def csv_text(board_: dict, event: dict) -> str:
    from services_hackathon import show
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['Rank', 'Team', 'Lead email', 'Points', 'Solves', 'First bloods', 'Last solve'])
    for r in board_['rows']:
        w.writerow([r['rank'] or '', _cell(r['team']), _cell(r.get('lead_email', '')), r['score'],
                    r['solves'], r['first_bloods'], show(r['last_solve'], event) if r['last_solve'] else ''])
    return out.getvalue()


def _cell(value) -> str:
    """Keep a spreadsheet from running a cell as a formula."""
    text = str(value or '')
    return "'" + text if text[:1] in ('=', '+', '-', '@', '\t', '\r') else text


def grouped(event: dict) -> List[Tuple[str, List[dict]]]:
    """Released challenges by category (the board's order), cheapest first."""
    groups: Dict[str, List[dict]] = {}
    for item in released(event):
        groups.setdefault(item.get('category') or 'Misc', []).append(item)
    order = {c: i for i, c in enumerate(CATEGORIES)}
    return [(cat, sorted(lst, key=lambda i: (int(i.get('points') or 0), str(i.get('title') or '').lower())))
            for cat, lst in sorted(groups.items(), key=lambda kv: (order.get(kv[0], 99), kv[0].lower()))]
