"""
services_tech_test.py — the online test with auto-marking (UPG-607).

For quiz prelims, coding-contest MCQ rounds and workshop assessments. The
staff set the test up in the event's `tech.test` part:

    settings  {title, instructions, duration_minutes (1-300), opens_at, closes_at
               (ISO UTC), negative_marks (marks off per wrong answer, 0 = none),
               shuffle, show_score_after, published}
    questions [{id, text, options [2-6], answer (index), points (>0), explanation}]

Each registration (a team shares one) gets one attempt in the collection
`tech_attempts`, id f"{event_id}__{reg_id}": its own deadline (the duration
from the start, never past the window's close), its question order, the saved
answers and, once submitted, the marks. The correct answers never leave the
server before an attempt is submitted.

Scores go into the event's results through services_tech.push_scores, and the
top N go through to the next round through services_tech.shortlist.
"""
from __future__ import annotations

import csv
import datetime
import io
import random
import re
import uuid
from typing import Dict, List, Optional, Tuple

import services_tech as st

PART = 'test'
COLLECTION = 'tech_attempts'
GRACE_SECONDS = 30          # a submit this late after the deadline still counts its answers
MIN_OPTIONS, MAX_OPTIONS = 2, 6
MAX_QUESTIONS = 300
MAX_TEXT, MAX_OPTION, MAX_EXPLANATION = 4000, 600, 2000
LETTERS = 'ABCDEF'

DEFAULT_SETTINGS = {
    'title': 'Online test', 'instructions': '', 'duration_minutes': 30, 'opens_at': '', 'closes_at': '',
    'negative_marks': 0, 'shuffle': False, 'show_score_after': True, 'published': False,
}


# ── Reading the event ───────────────────────────────────────────────────────

def test_part(event: dict) -> dict:
    p = st.part(event, PART)
    return {'settings': settings(event), 'questions': questions(event), **{k: v for k, v in p.items()
            if k not in ('settings', 'questions')}}


def settings(event: dict) -> dict:
    raw = st.part(event, PART).get('settings')
    out = dict(DEFAULT_SETTINGS)
    if isinstance(raw, dict):
        out.update(raw)
    return out


def questions(event: dict) -> List[dict]:
    raw = st.part(event, PART).get('questions')
    return [dict(q) for q in raw if isinstance(q, dict) and q.get('id')] if isinstance(raw, list) else []


def find_question(event: dict, qid) -> Optional[dict]:
    return next((q for q in questions(event) if str(q['id']) == str(qid)), None)


def _save(db, event_id: str, event: dict, *, settings_value=None, questions_value=None) -> None:
    p = st.part(event, PART)
    p['settings'] = settings_value if settings_value is not None else settings(event)
    p['questions'] = questions_value if questions_value is not None else questions(event)
    st.save_part(db, event_id, event, PART, p)


def num(value) -> str:
    """2 → '2', 1.5 → '1.5', 0.333 → '0.33' (marks for people)."""
    try:
        f = round(float(value), 2)
    except (TypeError, ValueError):
        return '0'
    return str(int(f)) if f == int(f) else f"{f:.2f}".rstrip('0').rstrip('.')


def max_score(event: dict) -> float:
    return round(sum(float(q.get('points') or 1) for q in questions(event)), 2)


# ── The window ──────────────────────────────────────────────────────────────

def window_problem(s: dict) -> str:
    """Why the window isn't usable, or '' when it is."""
    opens, closes = st.parse_iso(s.get('opens_at')), st.parse_iso(s.get('closes_at'))
    if not opens or not closes:
        return "Set when the test opens and when it closes."
    if closes <= opens:
        return "The test must close after it opens."
    if closes <= st.now():
        return "The closing time has already passed."
    return ''


def window(event: dict, when: Optional[datetime.datetime] = None) -> str:
    """'unpublished', 'not_set', 'before', 'open' or 'closed'."""
    s = settings(event)
    if not s.get('published'):
        return 'unpublished'
    opens, closes = st.parse_iso(s.get('opens_at')), st.parse_iso(s.get('closes_at'))
    if not opens or not closes:
        return 'not_set'
    when = when or st.now()
    if when < opens:
        return 'before'
    if when >= closes:
        return 'closed'
    return 'open'


# ── Settings ────────────────────────────────────────────────────────────────

def _float(value, default=None):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def _int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def save_settings(db, event_id: str, event: dict, form) -> Tuple[bool, str]:
    """The settings form: datetime-local inputs are in the event's time zone."""
    from services_hackathon import parse_local
    s = settings(event)
    title = str(form.get('title') or '').strip()[:200]
    duration = _int(form.get('duration_minutes'))
    if duration is None or not 1 <= duration <= 300:
        return False, "The duration must be a whole number of minutes from 1 to 300."
    negative = _float(form.get('negative_marks') or 0)
    if negative is None or negative < 0 or negative > 100:
        return False, "Negative marks must be 0 (none) or a positive number of marks per wrong answer."
    raw_open, raw_close = str(form.get('opens_at') or '').strip(), str(form.get('closes_at') or '').strip()
    opens, closes = parse_local(raw_open, event), parse_local(raw_close, event)
    if (raw_open and not opens) or (raw_close and not closes):
        return False, "Enter the opening and closing times as a date and time."
    new = dict(s, title=title or 'Online test', instructions=str(form.get('instructions') or '').strip()[:5000],
               duration_minutes=duration, negative_marks=round(negative, 2),
               opens_at=st.iso(opens) if opens else '', closes_at=st.iso(closes) if closes else '',
               shuffle=str(form.get('shuffle') or '').lower() in ('1', 'on', 'yes', 'true'),
               show_score_after=str(form.get('show_score_after') or '').lower() in ('1', 'on', 'yes', 'true'))
    if opens and closes and closes <= opens:
        return False, "The test must close after it opens."
    if new.get('published') and window_problem(new):
        return False, f"The test is published, so its window must stay valid: {window_problem(new)} " \
                      "Unpublish it first to clear the window."
    _save(db, event_id, event, settings_value=new)
    return True, "Test settings saved."


def publish_problem(event: dict) -> str:
    if not questions(event):
        return "Add at least one question before publishing the test."
    return window_problem(settings(event))


def set_published(db, event_id: str, event: dict, on: bool) -> Tuple[bool, str]:
    s = settings(event)
    if on:
        why = publish_problem(event)
        if why:
            return False, f"Not published. {why}"
        s['published'] = True
        _save(db, event_id, event, settings_value=s)
        return True, "The test is published. Registered teams can start it while the window is open."
    s['published'] = False
    _save(db, event_id, event, settings_value=s)
    return True, "The test is unpublished. Nobody can start it now; attempts already started keep their answers."


# ── Questions ───────────────────────────────────────────────────────────────

def clean_question(text, options, answer, points=1, explanation='') -> Tuple[Optional[dict], str]:
    """A question as stored (without an id), or (None, why it's refused)."""
    text = str(text or '').strip()
    if not text:
        return None, "The question has no text."
    if len(text) > MAX_TEXT:
        return None, f"The question is longer than {MAX_TEXT} characters."
    opts = [str(o).strip() for o in (options or [])]
    if any(not o for o in opts):
        return None, "An option is empty."
    if not MIN_OPTIONS <= len(opts) <= MAX_OPTIONS:
        return None, f"A question needs {MIN_OPTIONS} to {MAX_OPTIONS} options (this one has {len(opts)})."
    if any(len(o) > MAX_OPTION for o in opts):
        return None, f"An option is longer than {MAX_OPTION} characters."
    if len({o.lower() for o in opts}) != len(opts):
        return None, "Two options are the same."
    ans = _int(answer)
    if ans is None or not 0 <= ans < len(opts):
        return None, "Choose which option is correct."
    pts = _float(points if points not in (None, '') else 1)
    if pts is None or pts <= 0 or pts > 1000:
        return None, "Points must be a number above 0."
    explanation = str(explanation or '').strip()
    if len(explanation) > MAX_EXPLANATION:
        return None, f"The explanation is longer than {MAX_EXPLANATION} characters."
    return {'text': text, 'options': opts, 'answer': ans, 'points': round(pts, 2),
            'explanation': explanation}, ''


def question_from_form(form) -> Tuple[Optional[dict], str]:
    """The add/edit form: option_0..option_5 (blanks dropped) and the correct
    one's letter (or index) in `answer`."""
    filled, chosen = [], str(form.get('answer') or '').strip().upper()
    chosen_index = LETTERS.index(chosen) if len(chosen) == 1 and chosen in LETTERS else _int(chosen)
    answer = None
    for i in range(MAX_OPTIONS):
        value = str(form.get(f'option_{i}') or '').strip()
        if value:
            if i == chosen_index:
                answer = len(filled)
            filled.append(value)
    if chosen_index is not None and answer is None and filled:
        return None, "The option marked correct is empty."
    return clean_question(form.get('text'), filled, answer, form.get('points'), form.get('explanation'))


def _new_id() -> str:
    return 'q' + uuid.uuid4().hex[:10]


def add_questions(db, event_id: str, event: dict, new: List[dict]) -> int:
    qs = questions(event)
    room = max(0, MAX_QUESTIONS - len(qs))
    added = [dict(q, id=_new_id()) for q in new[:room]]
    _save(db, event_id, event, questions_value=qs + added)
    return len(added)


def add_question(db, event_id: str, event: dict, form) -> Tuple[bool, str]:
    q, why = question_from_form(form)
    if not q:
        return False, f"Question not added. {why}"
    if len(questions(event)) >= MAX_QUESTIONS:
        return False, f"A test holds at most {MAX_QUESTIONS} questions."
    add_questions(db, event_id, event, [q])
    return True, "Question added."


def update_question(db, event_id: str, event: dict, qid: str, form) -> Tuple[bool, str]:
    qs = questions(event)
    i = next((n for n, q in enumerate(qs) if str(q['id']) == str(qid)), None)
    if i is None:
        return False, "That question isn't in this test any more."
    q, why = question_from_form(form)
    if not q:
        return False, f"Question not saved. {why}"
    qs[i] = dict(q, id=qs[i]['id'])
    _save(db, event_id, event, questions_value=qs)
    return True, "Question saved."


def delete_question(db, event_id: str, event: dict, qid: str) -> Tuple[bool, str]:
    qs = questions(event)
    keep = [q for q in qs if str(q['id']) != str(qid)]
    if len(keep) == len(qs):
        return False, "That question isn't in this test any more."
    if not keep and settings(event).get('published'):
        return False, "Unpublish the test before removing its last question."
    _save(db, event_id, event, questions_value=keep)
    return True, "Question removed."


def move_question(db, event_id: str, event: dict, qid: str, direction: str) -> Tuple[bool, str]:
    qs = questions(event)
    i = next((n for n, q in enumerate(qs) if str(q['id']) == str(qid)), None)
    if i is None:
        return False, "That question isn't in this test any more."
    j = i - 1 if direction == 'up' else i + 1
    if not 0 <= j < len(qs):
        return True, "Question order unchanged."
    qs[i], qs[j] = qs[j], qs[i]
    _save(db, event_id, event, questions_value=qs)
    return True, "Question moved."


# ── Bulk import ─────────────────────────────────────────────────────────────

_OPTION = re.compile(r'^(\*?)\s*([A-Fa-f])\s*[\)\.]\s*(.*)$')
_POINTS = re.compile(r'^points?\s*[:=]\s*(.*)$', re.I)
_EXPLAIN = re.compile(r'^explanation\s*[:=]\s*(.*)$', re.I)
_NUMBER = re.compile(r'^(?:q(?:uestion)?\s*)?\d{1,3}\s*[\.\):]\s+', re.I)


def parse_bulk(text) -> Tuple[List[dict], List[dict]]:
    """Questions pasted as text, a blank line between them:

        What is the capital of France?
        A) London
        *B) Paris
        C) Rome
        Points: 2
        Explanation: Paris has been the capital since 987.   (optional)

    Returns (questions, skipped): the questions as clean_question makes them,
    and for each block left out {block (1-based), first_line, reason}."""
    text = str(text or '').replace('\r\n', '\n').replace('\r', '\n')
    blocks, current = [], []
    for line in text.split('\n'):
        if line.strip():
            current.append(line.strip())
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)

    found, skipped = [], []
    for n, lines in enumerate(blocks, 1):
        q, why = _parse_block(lines)
        if q:
            found.append(q)
        else:
            skipped.append({'block': n, 'first_line': lines[0][:80], 'reason': why})
    return found, skipped


def _parse_block(lines: List[str]) -> Tuple[Optional[dict], str]:
    stem, options, correct, points, explanation = [], [], [], None, ''
    for line in lines:
        opt = _OPTION.match(line) if stem else None
        pts, exp = _POINTS.match(line), _EXPLAIN.match(line)
        if pts and options:
            if points is not None:
                return None, "It has two Points lines."
            points = pts.group(1).strip()
            if _float(points) is None or _float(points) <= 0:
                return None, f"Points must be a number above 0 (got “{points[:20]}”)."
        elif exp and options:
            explanation = exp.group(1).strip()
        elif opt:
            if points is not None or explanation:
                return None, "An option comes after the Points or Explanation line."
            letter = opt.group(2).upper()
            if len(options) >= MAX_OPTIONS or letter != LETTERS[len(options)]:
                return None, f"The options are out of order or more than {MAX_OPTIONS} (at “{line[:30]}”)."
            if not opt.group(3).strip():
                return None, f"Option {letter} is empty."
            if opt.group(1):
                correct.append(len(options))
            options.append(opt.group(3).strip())
        elif not options:
            stem.append(_NUMBER.sub('', line, count=1) if not stem else line)
        else:
            return None, f"“{line[:40]}” isn't an option (A) to F)), a Points line or an Explanation line."
    if not stem:
        return None, "It has no question text."
    if len(options) < MIN_OPTIONS:
        return None, f"It needs at least {MIN_OPTIONS} options, each on its own line starting A), B)…"
    if not correct:
        return None, "No option is marked correct (put * before the right one, e.g. *B) Paris)."
    if len(correct) > 1:
        return None, "More than one option is marked correct."
    return clean_question('\n'.join(stem), options, correct[0], points if points is not None else 1, explanation)


def import_bulk(db, event_id: str, event: dict, text) -> Tuple[int, List[dict]]:
    found, skipped = parse_bulk(text)
    room = max(0, MAX_QUESTIONS - len(questions(event)))
    if len(found) > room:
        for extra in range(room, len(found)):
            skipped.append({'block': '-', 'first_line': found[extra]['text'][:80],
                            'reason': f"The test already holds the most questions ({MAX_QUESTIONS})."})
        found = found[:room]
    added = add_questions(db, event_id, event, found) if found else 0
    return added, skipped


# ── Attempts ────────────────────────────────────────────────────────────────

def attempt_id(event_id: str, reg_id: str) -> str:
    return f"{event_id}__{reg_id}"


def get_attempt(db, event_id: str, reg_id: str) -> Optional[dict]:
    doc = db.collection(COLLECTION).document(attempt_id(event_id, reg_id)).get()
    return dict(doc.to_dict() or {}) if doc.exists else None


def deadline_of(attempt: dict) -> Optional[datetime.datetime]:
    return st.parse_iso((attempt or {}).get('deadline'))


def is_submitted(attempt: Optional[dict]) -> bool:
    return bool(attempt and attempt.get('submitted_at'))


def start(db, event_id: str, event: dict, reg_id: str, email: str) -> Tuple[bool, str, Optional[dict]]:
    """Start the registration's attempt, or continue the one it has."""
    attempt = get_attempt(db, event_id, reg_id)
    if attempt:
        if is_submitted(attempt):
            return False, "Your team has already submitted this test.", attempt
        return True, "Continuing your team's test.", attempt
    state = window(event)
    if state in ('unpublished', 'not_set'):
        return False, "The test isn't open.", None
    if state == 'before':
        return False, "The test hasn't opened yet.", None
    if state == 'closed':
        return False, "The test has closed.", None
    if not questions(event):
        return False, "The test has no questions yet.", None
    s = settings(event)
    started = st.now()
    deadline = min(started + datetime.timedelta(minutes=int(s.get('duration_minutes') or 30)),
                   st.parse_iso(s.get('closes_at')))
    order = [q['id'] for q in questions(event)]
    if s.get('shuffle'):
        random.SystemRandom().shuffle(order)
    attempt = {'event_id': str(event_id), 'reg_id': str(reg_id), 'started_by': str(email or '').lower(),
               'started_at': st.iso(started), 'deadline': st.iso(deadline), 'order': order, 'answers': {},
               'submitted_at': '', 'auto_submitted': False, 'score': None, 'correct': 0, 'wrong': 0,
               'unanswered': 0, 'max_score': max_score(event)}
    db.collection(COLLECTION).document(attempt_id(event_id, reg_id)).set(attempt)
    return True, "The test has started. Your answers save as you choose them.", attempt


def _valid_choice(event: dict, qid, choice) -> Tuple[bool, Optional[int], str]:
    q = find_question(event, qid)
    if not q:
        return False, None, "That question isn't in this test."
    if choice in (None, ''):
        return True, None, ''
    c = _int(choice)
    if c is None or not 0 <= c < len(q['options']):
        return False, None, "That isn't one of the question's options."
    return True, c, ''


def save_answer(db, event_id: str, event: dict, reg_id: str, qid, choice) -> Tuple[bool, str]:
    """One answer, while the attempt runs. An empty choice clears it."""
    attempt = get_attempt(db, event_id, reg_id)
    if not attempt:
        return False, "Start the test first."
    if is_submitted(attempt):
        return False, "The test has been submitted; answers can't change."
    deadline = deadline_of(attempt)
    if not deadline or st.now() > deadline:
        return False, "Time is up; answers can't change."
    ok, c, why = _valid_choice(event, qid, choice)
    if not ok:
        return False, why
    answers = dict(attempt.get('answers') or {})
    if c is None:
        answers.pop(str(qid), None)
    else:
        answers[str(qid)] = c
    db.collection(COLLECTION).document(attempt_id(event_id, reg_id)).update({'answers': answers})
    return True, "Saved."


def mark(event: dict, answers: Dict[str, int]) -> dict:
    """Correct: +points; wrong: -negative_marks; blank: 0. Never below 0."""
    neg = _float(settings(event).get('negative_marks'), 0) or 0
    score, correct, wrong, blank, total = 0.0, 0, 0, 0, 0.0
    answers = answers or {}
    for q in questions(event):
        pts = float(q.get('points') or 1)
        total += pts
        given = answers.get(str(q['id']))
        if given is None or given == '':
            blank += 1
        elif _int(given) == int(q['answer']):
            correct += 1
            score += pts
        else:
            wrong += 1
            score -= neg
    return {'score': max(0.0, round(score, 2)), 'correct': correct, 'wrong': wrong, 'unanswered': blank,
            'max_score': round(total, 2)}


def submit(db, event_id: str, event: dict, reg_id: str, posted: Optional[dict] = None,
           auto: bool = False) -> Tuple[bool, str, Optional[dict]]:
    """Finish and mark the attempt. Answers posted with the submit count when
    they arrive by the deadline plus GRACE_SECONDS; later ones are ignored and
    the attempt is marked on what was saved."""
    attempt = get_attempt(db, event_id, reg_id)
    if not attempt:
        return False, "Start the test first.", None
    if is_submitted(attempt):
        return True, "Your team's test was already submitted.", attempt
    answers = dict(attempt.get('answers') or {})
    deadline = deadline_of(attempt)
    when = st.now()
    late = bool(deadline and when > deadline + datetime.timedelta(seconds=GRACE_SECONDS))
    if posted and not late:
        for qid, choice in posted.items():
            ok, c, _why = _valid_choice(event, qid, choice)
            if ok and c is not None:
                answers[str(qid)] = c
    marks = mark(event, answers)
    stamp = when if not deadline or when <= deadline else deadline     # time after the deadline doesn't count
    fields = {'answers': answers, 'submitted_at': st.iso(stamp), 'auto_submitted': bool(auto), **marks}
    db.collection(COLLECTION).document(attempt_id(event_id, reg_id)).update(fields)
    attempt.update(fields)
    if late:
        return True, "Time was up, so the test was marked on the answers saved before the deadline.", attempt
    return True, "Your test has been submitted and marked.", attempt


def finish_if_due(db, event_id: str, event: dict, reg_id: str, attempt: Optional[dict]) -> Optional[dict]:
    """An unsubmitted attempt past its deadline is submitted on what was saved."""
    if attempt and not is_submitted(attempt):
        deadline = deadline_of(attempt)
        if deadline and st.now() > deadline:
            _ok, _msg, attempt = submit(db, event_id, event, reg_id, None, auto=True)
    return attempt


def finish_all_due(db, event_id: str, event: dict) -> int:
    """Mark every attempt whose time is up (the staff page does this first)."""
    done = 0
    for doc in db.collection(COLLECTION).where('event_id', '==', str(event_id)).stream():
        a = doc.to_dict() or {}
        if not is_submitted(a) and deadline_of(a) and st.now() > deadline_of(a):
            finish_if_due(db, event_id, event, str(a.get('reg_id') or ''), a)
            done += 1
    return done


def paper(event: dict, attempt: dict) -> List[dict]:
    """The questions in the attempt's order, as the participant sees them:
    no correct answer and no explanation."""
    by_id = {str(q['id']): q for q in questions(event)}
    order = [str(i) for i in (attempt.get('order') or []) if str(i) in by_id]
    order += [qid for qid in by_id if qid not in order]          # added after the start
    answers = attempt.get('answers') or {}
    out = []
    for n, qid in enumerate(order, 1):
        q = by_id[qid]
        out.append({'id': qid, 'n': n, 'text': q['text'], 'options': list(q['options']),
                    'points': q.get('points') or 1, 'chosen': _int(answers.get(qid))})
    return out


def review(event: dict, attempt: dict) -> List[dict]:
    """After submission: each question with the team's choice, the right one
    and the explanation."""
    rows = paper(event, attempt)
    by_id = {str(q['id']): q for q in questions(event)}
    for r in rows:
        q = by_id[r['id']]
        r['answer'] = int(q['answer'])
        r['explanation'] = q.get('explanation') or ''
        r['result'] = 'blank' if r['chosen'] is None else ('right' if r['chosen'] == r['answer'] else 'wrong')
    return rows


# ── Results ─────────────────────────────────────────────────────────────────

def attempts(db, event_id: str) -> List[Tuple[str, dict]]:
    return [(doc.id, doc.to_dict() or {})
            for doc in db.collection(COLLECTION).where('event_id', '==', str(event_id)).stream()]


def ranking(db, event_id: str, event: dict) -> List[dict]:
    """Every attempt as a row {reg_id, team, lead_email, score, correct, wrong,
    unanswered, started_at, submitted_at, rank}: submitted ones ranked by score,
    then the earlier submission; unfinished ones after them with rank None."""
    done, running = [], []
    for _id, a in attempts(db, event_id):
        rid = str(a.get('reg_id') or '')
        doc = db.collection('registrations').document(rid).get()
        reg = (doc.to_dict() or {}) if doc.exists else {}
        row = {'reg_id': rid, 'team': st.team_name(reg) if reg else rid,
               'lead_email': str(reg.get('lead_email') or reg.get('student_email') or ''),
               'score': a.get('score'), 'correct': a.get('correct') or 0, 'wrong': a.get('wrong') or 0,
               'unanswered': a.get('unanswered') or 0, 'started_at': a.get('started_at') or '',
               'submitted_at': a.get('submitted_at') or '', 'auto_submitted': bool(a.get('auto_submitted')),
               'max_score': a.get('max_score'), 'rank': None}
        if is_submitted(a) and row['score'] is not None:
            row['score'] = float(row['score'])
            done.append(row)
        else:
            running.append(row)
    ranked = st.rank_rows(done, key=lambda r: (-r['score'], r['submitted_at']))
    running.sort(key=lambda r: r['started_at'])
    return ranked + running


def scores_of(rows: List[dict]) -> Dict[str, float]:
    return {r['reg_id']: r['score'] for r in rows if r.get('rank')}


def _cell(value) -> str:
    text = '' if value is None else str(value)
    return "'" + text if text[:1] in ('=', '+', '-', '@', '\t', '\r') else text


def csv_text(rows: List[dict], event: dict) -> str:
    from services_hackathon import show
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['Rank', 'Team', 'Lead email', 'Score', 'Correct', 'Wrong', 'Unanswered', 'Started', 'Submitted'])
    for r in rows:
        w.writerow([r['rank'] or '', _cell(r['team']), _cell(r['lead_email']),
                    num(r['score']) if r['score'] is not None else 'not submitted',
                    r['correct'], r['wrong'], r['unanswered'],
                    show(r['started_at'], event), show(r['submitted_at'], event)])
    return buf.getvalue()
