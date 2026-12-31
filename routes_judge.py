"""
routes_judge.py  —  Judge Panel
================================
Fixes in this version
  - All .where() → filter=FieldFilter()   (no more UserWarning)
  - Open Hall Mode: when event.open_hall_mode is True, judge sees ALL
    present teams regardless of assigned_judge_email
  - Score key uses email as-is (dict key), not a sanitised version
  - /judge/leaderboard/<event_id>  — live JSON feed for AJAX refresh
  - /judge/score_inline/<reg_id>   — AJAX endpoint (returns JSON)
    so judge can score without page reload
"""
import datetime
import json

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session
try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None

class DynamicDBProxy:
    def __getattr__(self, name):
        try:
            import app as app_module
            if hasattr(app_module, 'db') and app_module.db is not None:
                return getattr(app_module.db, name)
        except Exception:
            pass
        try:
            from models import db as models_db
            return getattr(models_db, name)
        except Exception:
            raise AttributeError(f"No DB available for attribute '{name}'")

db = DynamicDBProxy()
import services_gemini
from services_registration_state import entrant, taking_part
from utils import login_required, role_required, log_action, safe_int

judge_bp    = Blueprint('judge', __name__, url_prefix='/judge')
JUDGE_ROLES = ['Judge', 'SuperAdmin', 'Super Admin']


def _ff(f, op, v):
    return FieldFilter(f, op, v)


def read_marks(criteria, sent):
    """({criterion: mark}, None), or (None, what's wrong with one). `sent(criterion)` is
    the mark as it was typed; an empty box is 0. Half marks are kept, and a mark is
    never changed without a word (UPG-712)."""
    marks = {}
    for c in criteria:
        typed = sent(c)
        try:
            mark = float(str(typed if typed is not None else '').strip() or 0)
        except ValueError:
            mark = float('nan')
        if mark != mark:
            return None, f"{c['name']} needs a number, like 8 or 8.5."
        if not 0 <= mark <= c['max_score']:
            return None, f"Score for {c['name']} must be between 0 and {c['max_score']}"
        if round(mark, 1) != mark:
            return None, f"{c['name']} takes one decimal at most, like 8.5."
        marks[c['name']] = _plain(mark)
    return marks, None


def _plain(number):
    """8.0 as 8, 25.5 as 25.5 (and 0.1 + 0.2 as 0.3)."""
    number = round(number, 1)
    return int(number) if number == int(number) else number


def normalize_criteria(raw_criteria):
    """
    Normalizes judging criteria into a consistent list of dictionaries:
    [{'name': str, 'max_score': int, 'key': str, 'slug': str, 'weight': int}]
    Handles list of strings, list of dicts, comma-separated strings, or JSON strings.
    """
    if not raw_criteria:
        raw_criteria = ['Overall Score']
    if isinstance(raw_criteria, str):
        try:
            raw_criteria = json.loads(raw_criteria)
        except Exception:
            raw_criteria = [c.strip() for c in raw_criteria.split(',') if c.strip()]
    if not isinstance(raw_criteria, list):
        raw_criteria = [raw_criteria]

    normalized = []
    for item in raw_criteria:
        if isinstance(item, dict):
            name = str(item.get('name') or item.get('criterion') or 'Overall Score').strip()
            max_score = safe_int(item.get('max_score'), default=100)
            if max_score <= 0:
                max_score = 100
            weight = safe_int(item.get('weight'), default=1)
        elif isinstance(item, str):
            name = item.strip()
            max_score = 100
            weight = 1
        else:
            name = str(item).strip()
            max_score = 100
            weight = 1
        slug = name.replace(' ', '_').lower()
        key = f"score_{slug}"
        normalized.append({
            'name': name,
            'max_score': max_score,
            'weight': weight,
            'slug': slug,
            'key': key,
        })
    return normalized or [{
        'name': 'Overall Score',
        'max_score': 100,
        'weight': 1,
        'slug': 'overall_score',
        'key': 'score_overall_score',
    }]


NOT_JUDGED = "The organisers have switched judging off for this event."
OLD_PAGE = "The judging criteria have changed since you opened this page. Reload it and mark again."


def _from_an_old_page(scores, criteria) -> bool:
    """The marks name none of the event's criteria, so each would be saved as 0 (UPG-701)."""
    sent = set(scores) - {'csrf_token', 'remarks'}
    return bool(sent) and not any(c[k] in sent for c in criteria for k in ('name', 'key', 'slug'))


def _judged(event: dict) -> bool:
    """Judges score this event: always, unless the SPOC unticked judging (UPG-583)."""
    from services_event_tools import unticked
    return not unticked(event, 'judging')


def submission_round(event: dict) -> dict | None:
    """When judges score the hackathon's submission round (UPG-298):
    {'open': True while teams can still submit}. Otherwise None."""
    import services_hackathon
    import services_hackathon_eval
    if not services_hackathon_eval.judges_score_submissions(event):
        return None
    return {'open': services_hackathon.window(event) != 'closed'}


def finale_round(event: dict) -> bool:
    """A hackathon's round after its shortlist, set to "every judge sees every
    finalist" (UPG-309): any judge scores any finalist, none assigned and none
    checked in. Without that setting the finale is judged as any round."""
    import services_hackathon
    import services_hackathon_eval
    from services_rounds import round_info
    if not services_hackathon.has_form(event) or not services_hackathon_eval.finale_open(event):
        return False
    sl = services_hackathon_eval.shortlist(event)
    return bool(sl) and round_info(event)['current'] == int(sl.get('to_round') or 0)


def judge_teams(event_id: str, event: dict, judge_email: str, usn=None) -> list:
    """The registrations this judge scores now, as (id, data) pairs. `usn`: the
    judge's, when the caller has it already for many events (UPG-825).
    Usually: checked in, still in, the current round and (unless open hall)
    assigned to this judge. In a submission round scored by judges: after
    the deadline, every team still in that submitted; a team assigned to a
    judge is that judge's only."""
    import services_judge_conflicts   # nor one they said they know (UPG-166)
    import services_own_entry   # nobody marks their own entry (UPG-633)
    if usn is None:
        usn = services_own_entry.usn_of(db, judge_email)

    def not_theirs(entry):
        return bool(services_judge_conflicts.why_not(entry, judge_email, usn))

    cur_round = event.get('active_round', 1)
    if finale_round(event):
        from services_rounds import round_teams
        return [(t['id'], t['reg']) for t in round_teams(db, event_id, event) if not not_theirs(t['reg'])]
    sub_round = submission_round(event)
    if sub_round is not None:
        if sub_round['open']:
            return []
        import services_hackathon
        submitted = {str(s.get('registration_id')) for s in services_hackathon.submissions(db, event_id)}
        regs = db.collection('registrations').where(filter=_ff('event_id', '==', event_id)).stream()
        out = []
        for r in regs:
            d = r.to_dict() or {}
            if (d.get('is_eliminated') or not taking_part(d) or d.get('current_round', 1) != cur_round
                    or r.id not in submitted or not_theirs(d)):
                continue
            mine = d.get('assigned_judge_email')
            if services_judge_conflicts.has(d, mine):   # the judge it was given to stands aside: anyone's
                mine = None
            if not event.get('open_hall_mode') and mine and mine != judge_email:
                continue
            out.append((r.id, d))
        return out
    regs = (db.collection('registrations')
              .where(filter=_ff('event_id',    '==', event_id))
              .where(filter=_ff('attendance',  '==', 'Present'))
              .stream())
    out = []
    for r in regs:
        d = r.to_dict() or {}
        if d.get('is_eliminated') or not taking_part(d) or d.get('current_round', 1) != cur_round or not_theirs(d):
            continue
        # In normal mode, only show teams assigned to this judge
        if not event.get('open_hall_mode', False) and d.get('assigned_judge_email') != judge_email:
            continue
        out.append((r.id, d))
    return out


def nobody_yet(event: dict) -> str:
    """What a judge with nobody to mark is told (UPG-713): when people appear
    here and, from the event's first day, whom to ask."""
    from services_event_contact import organiser
    from services_registration_state import checkin_window, entry_word
    sub_round = submission_round(event)
    if sub_round is not None:
        return "They appear here after the submission deadline." if sub_round['open'] else ''
    if finale_round(event):
        return ''
    everyone = event.get('open_hall_mode')
    comes = (f"{entry_word(event).capitalize()}s appear here once they are checked in"
             + ('.' if everyone else ' and given to you.'))
    window = checkin_window(event)
    if window['key'] == 'before':
        return f"{comes} Check-in opens on {window['first']}."
    who = organiser(event).get('name') or 'the organiser'
    return f"{comes} Ask {who} to check them in" + ('.' if everyone else ' and give them to you.')


def _not_theirs_refusal(reg: dict) -> str:
    """Why the signed-in judge can't mark this entry: they are in it (UPG-633)
    or told the organiser they know it (UPG-166). '' when they can."""
    import services_judge_conflicts
    from services_own_entry import usn_of
    email = session.get('user_id')
    return services_judge_conflicts.why_not(reg, email, usn_of(db, email))


def _submission_round_refusal(event: dict, reg_id: str):
    """Why this team can't be scored yet in a judges-scored submission
    round, or None."""
    sub_round = submission_round(event)
    if sub_round is None:
        return None
    if sub_round['open']:
        return "Submissions are still open. Score the teams after the submission deadline."
    import services_hackathon
    if not any(str(s.get('registration_id')) == str(reg_id)
               for s in services_hackathon.submissions(db, event['id'])):
        return "This team didn't submit, so there is nothing to score."
    return None


LOCKED = "Scoring is locked by the SPOC for this round."
NOT_IN_ROUND = "This team isn't in the current round, so it can't be scored."


def marking_refusal(event: dict, reg: dict, reg_id: str, round_num: int = 0):
    """(code, why, HTTP status) when `submit_score` below would refuse a mark for
    this entry now, else None: for the API, so it refuses the same (UPG-759).
    `round_num`: the round a request names, if any."""
    from services_rounds import can_score, round_info
    if not _judged(event):
        return 'not_judged', NOT_JUDGED, 409
    if event.get('scoring_locked'):
        return 'locked', LOCKED, 403
    current = round_info(event)['current']
    if round_num and round_num != current:
        return 'wrong_round', f"The event is in round {current}, so a mark for round {round_num} can't be saved.", 409
    if not can_score(event, reg):
        return 'wrong_round', NOT_IN_ROUND, 409
    not_yet = _submission_round_refusal(event, reg_id)
    return ('not_yet', not_yet, 409) if not_yet else None


# =========================================================
# 1. JUDGE DASHBOARD
# =========================================================
@judge_bp.route('/dashboard')
@login_required
@role_required(JUDGE_ROLES)
def dashboard():
    from services_permission import can
    email     = session.get('user_id')
    user_role = session.get('role')
    my_events = []

    from services_workflow import LIVE_STATUSES as JUDGING_STATUSES   # a kind's own stages too (BLK-21)
    # Who the judge is, asked once for the page and not for each event (UPG-825)
    import services_batch
    from services_own_entry import usn_of
    roles_once = services_batch.remembering(db, 'role_assignments')
    usn = usn_of(db, email)

    for e in db.collection('events').stream():
        data  = e.to_dict() or {}
        data['id'] = e.id
        status = str(data.get('status') or '').lower()
        if status in JUDGING_STATUSES and _judged(data) and can(session, 'score', data, db=roles_once):
            # Count scored / total teams for progress bar: the teams this judge
            # scores now, as on the event's own page (UPG-298, UPG-680)
            present = [d for _, d in judge_teams(e.id, data, email, usn=usn)]
            scored_by_me = sum(1 for d in present if email in (d.get('scores') or {}))
            data['teams_total']    = len(present)
            data['teams_scored']   = scored_by_me
            data['open_hall_mode'] = data.get('open_hall_mode', False)
            data['nobody_yet'] = '' if present else nobody_yet(data)
            my_events.append(data)

    # where somebody is waiting for this judge's marks comes first, then by date (UPG-666)
    my_events.sort(key=lambda e: (e['teams_scored'] >= e['teams_total'], str(e.get('date') or '9999')))
    return render_template('judge/dashboard.html',
                            events=my_events,
                            user_name=session.get('name'))


# =========================================================
# 2. TEAMS LIST FOR SCORING
# =========================================================
@judge_bp.route('/event/<event_id>')
@login_required
@role_required(JUDGE_ROLES)
def event_teams(event_id):
    from flask import abort
    from services_permission import can
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        return redirect('/judge/dashboard')

    event       = event_doc.to_dict()
    event['id'] = event_id
    if not can(session, 'score', event, db=db):
        abort(403)
    if not _judged(event):
        flash(NOT_JUDGED, "info")
        return redirect('/judge/dashboard')
    from services_cultural import marked_on   # as the printed sheet says (UPG-701)
    event['judging_criteria_normalized'] = marked_on(event, db)
    judge_email = session.get('user_id')
    open_hall   = event.get('open_hall_mode', False)

    teams = []
    for reg_id, d in judge_teams(event_id, event, judge_email):
        d['id']       = reg_id
        d['team_name'] = entrant(d)
        d['my_score'] = (d.get('scores') or {}).get(judge_email)
        teams.append(d)

    teams.sort(key=lambda x: entrant(x).lower())
    import services_hackathon   # a link to each team's submission (UPG-194)
    import services_judge_conflicts
    return render_template('judge/teams.html',
                            event=event, teams=teams,
                            conflicts=services_judge_conflicts.for_judge(db, event_id, event, judge_email),   # UPG-166
                            # what the page's script uses: never the phones, or another judge's marks (UPG-665)
                            cards=[{k: t.get(k) for k in ('id', 'team_name', 'my_score')} for t in teams],
                            judge_email=judge_email,
                            open_hall=open_hall,
                            nobody_yet='' if teams else nobody_yet(event),
                            is_hackathon=services_hackathon.has_form(event),
                            submission_round=submission_round(event))


@judge_bp.route('/conflict/<event_id>', methods=['GET', 'POST'])
@login_required
@role_required(JUDGE_ROLES)
def declare_conflict(event_id):
    """A judge says they know an entry, so somebody else marks it (UPG-166). Its
    own page: the scoring page names only the entries this judge marks."""
    import services_judge_conflicts
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    event = dict(doc.to_dict() or {}, id=event_id)
    if not can(session, 'score', event, db=db):
        abort(403)
    if not _judged(event):
        flash(NOT_JUDGED, "info")
        return redirect('/judge/dashboard')
    email = session.get('user_id')
    if request.method == 'GET':
        return render_template('judge/conflict.html', event=event,
                               conflicts=services_judge_conflicts.for_judge(db, event_id, event, email))
    noted, message = services_judge_conflicts.declare(
        db, event_id, event, request.form.get('entry'), email, session.get('name'), request.form.get('reason'))
    if noted:
        log_action(db, 'JUDGE_CONFLICT_NOTED', f"{email} for entry {request.form.get('entry')} in event {event_id}")
    flash(message, "success" if noted else "warning")
    return redirect(f"/judge/{'event' if noted else 'conflict'}/{event_id}")


# =========================================================
# 3. SUBMIT SCORE (form POST — full page)
# =========================================================
@judge_bp.route('/submit_score/<reg_id>', methods=['POST'])
@login_required
@role_required(JUDGE_ROLES)
def submit_score(reg_id):
    try:
        reg_ref  = db.collection('registrations').document(reg_id)
        reg_data = reg_ref.get().to_dict()
        if not reg_data:
            flash("Registration not found.", "danger")
            return redirect('/judge/dashboard')

        event_id  = reg_data.get('event_id')
        event_doc = db.collection('events').document(event_id).get().to_dict() or {}
        event_doc['id'] = event_id
        from services_permission import can
        if not can(session, 'score', event_doc, db=db):
            abort(403)
        if not _judged(event_doc):
            if request.is_json or 'json' in request.headers.get('Accept', ''):
                return jsonify({'status': 'error', 'message': NOT_JUDGED}), 409
            flash(NOT_JUDGED, "info")
            return redirect('/judge/dashboard')
        if event_doc.get('scoring_locked'):
            flash(LOCKED, "danger")
            if request.is_json or 'json' in request.headers.get('Accept', ''):
                return jsonify({'status': 'locked', 'message': LOCKED}), 403
            return "locked", 403
        own = _not_theirs_refusal(reg_data)
        if own:
            if request.is_json or 'json' in request.headers.get('Accept', ''):
                return jsonify({'status': 'error', 'message': own}), 403
            flash(own, "warning")
            return redirect(f'/judge/event/{event_id}')
        from services_rounds import can_score   # only teams still in this round (UPG-149)
        if not can_score(event_doc, reg_data):
            if request.is_json or 'json' in request.headers.get('Accept', ''):
                return jsonify({'status': 'error', 'message': NOT_IN_ROUND}), 409
            flash(NOT_IN_ROUND, "warning")
            return redirect(f'/judge/event/{event_id}'), 409
        not_yet = _submission_round_refusal(event_doc, reg_id)   # UPG-298
        if not_yet:
            if request.is_json or 'json' in request.headers.get('Accept', ''):
                return jsonify({'status': 'error', 'message': not_yet}), 409
            flash(not_yet, "warning")
            return redirect(f'/judge/event/{event_id}'), 409

        json_data = request.get_json(silent=True) or {}
        json_scores = json_data.get('scores') or {}
        from services_cultural import marked_on
        norm_criteria = marked_on(event_doc, db, given=json_scores or request.form)
        if _from_an_old_page(json_scores or request.form, norm_criteria):
            if request.is_json or 'json' in request.headers.get('Accept', ''):
                return jsonify({'status': 'error', 'message': OLD_PAGE}), 409
            flash(OLD_PAGE, "warning")
            return redirect(f'/judge/event/{event_id}')

        def sent(c):
            mark = json_scores.get(c['name'], json_scores.get(c['key'], json_scores.get(c['slug']))) if json_scores else None
            return mark if mark is not None else request.form.get(c['key'], request.form.get(c['name'], request.form.get(c['slug'])))

        score_details, wrong = read_marks(norm_criteria, sent)
        if wrong:
            if request.is_json or 'json' in request.headers.get('Accept', ''):
                return jsonify({'status': 'error', 'message': wrong}), 400
            flash(wrong, "danger")
            return redirect(f'/judge/event/{event_id}'), 400
        total_score = _plain(sum(score_details.values()))

        # A judge's score is the criteria marks added up (UPG-309): 35 + 25 + 20 is 80, not 26.7.
        # It's stored as raw_total, which every reader takes first; `total` keeps the
        # average per criterion it always held.
        avg_score = round(total_score / len(norm_criteria), 1) if norm_criteria else total_score
        avg_score = int(avg_score) if avg_score == int(avg_score) else avg_score
        out_of = sum(c['max_score'] for c in norm_criteria) or 100
        judge_email = session.get('user_id')
        # A JSON score may leave out its remarks (UPG-04: None.strip() refused every such score)
        remarks     = str((json_data.get('remarks') if json_data else request.form.get('remarks', '')) or '').strip()

        reg_ref.set({
            'scores': {
                judge_email: {
                    'details':      score_details,
                    'total':        avg_score,
                    'raw_total':    total_score,
                    'remarks':      remarks,
                    'judge_name':   session.get('name'),
                    'submitted_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }
            }
        }, merge=True)

        log_action(db, "SCORE_SUBMITTED",
                   f"Judge {judge_email} scored {reg_id} — avg {avg_score}")

        if request.is_json or 'json' in request.headers.get('Accept', ''):
            return jsonify({'status': 'ok', 'avg': avg_score, 'total': total_score, 'out_of': out_of,
                            'scores': score_details, 'message': f"Score saved: {total_score} / {out_of}"}), 200

        flash(f"Score saved: {total_score} / {out_of}", "success")
        return redirect(f'/judge/event/{event_id}')

    except Exception as exc:
        if getattr(exc, 'code', None) == 403:
            abort(403)
        if getattr(exc, 'code', None) == 400:
            abort(400)
        flash(f"Error submitting score: {exc}", "danger")
        return redirect('/judge/dashboard')


# =========================================================
# 4. SCORE VIA AJAX (returns JSON — used by scoring modal)
# =========================================================
@judge_bp.route('/score_inline/<reg_id>', methods=['POST'])
@login_required
@role_required(JUDGE_ROLES)
def score_inline(reg_id):
    """AJAX endpoint: POST JSON → returns JSON. No page reload."""
    try:
        body      = request.get_json() or {}
        scores    = body.get('scores', {})      # {criterion: value}
        remarks   = body.get('remarks', '')

        reg_ref  = db.collection('registrations').document(reg_id)
        reg_data = reg_ref.get().to_dict()
        if not reg_data:
            return jsonify({'status': 'error', 'message': 'Registration not found'}), 404

        event_doc = db.collection('events').document(reg_data['event_id']).get().to_dict() or {}
        event_doc['id'] = reg_data['event_id']
        from services_permission import can
        if not can(session, 'score', event_doc, db=db):
            return jsonify({'status': 'error', 'message': 'Forbidden'}), 403
        if not _judged(event_doc):
            return jsonify({'status': 'error', 'message': NOT_JUDGED}), 409
        if event_doc.get('scoring_locked'):
            return jsonify({'status': 'locked',
                            'message': 'Scoring is locked by the SPOC for this round.'}), 403
        own = _not_theirs_refusal(reg_data)
        if own:
            return jsonify({'status': 'error', 'message': own}), 403
        from services_rounds import can_score   # only teams still in this round (UPG-149)
        if not can_score(event_doc, reg_data):
            return jsonify({'status': 'error',
                            'message': "This team isn't in the current round, so it can't be scored."}), 409
        not_yet = _submission_round_refusal(event_doc, reg_id)   # UPG-298
        if not_yet:
            return jsonify({'status': 'error', 'message': not_yet}), 409

        from services_cultural import marked_on
        norm_criteria = marked_on(event_doc, db, given=scores)
        if _from_an_old_page(scores, norm_criteria):
            return jsonify({'status': 'error', 'message': OLD_PAGE}), 409

        score_details, wrong = read_marks(
            norm_criteria, lambda c: scores.get(c['name'], scores.get(c['key'], scores.get(c['slug']))))
        if wrong:
            return jsonify({'status': 'error', 'message': wrong}), 400
        total = _plain(sum(score_details.values()))

        # The judge's score is the marks added up, stored as raw_total (UPG-309);
        # `total` keeps the average per criterion it always held
        avg = round(total / len(norm_criteria), 1) if norm_criteria else total
        avg = int(avg) if avg == int(avg) else avg
        out_of = sum(c['max_score'] for c in norm_criteria) or 100

        judge_email = session.get('user_id')
        reg_ref.set({
            'scores': {
                judge_email: {
                    'details':      score_details,
                    'total':        avg,
                    'raw_total':    total,
                    'remarks':      remarks,
                    'judge_name':   session.get('name'),
                    'submitted_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }
            }
        }, merge=True)

        log_action(db, "SCORE_INLINE",
                   f"Judge {judge_email} scored {reg_id} (AJAX) — avg {avg}")
        return jsonify({'status': 'ok', 'avg': avg, 'total': total, 'out_of': out_of,
                        'scores': score_details, 'message': f'Score saved: {total} / {out_of}'})

    except Exception as exc:
        if getattr(exc, 'code', None) == 403:
            return jsonify({'status': 'error', 'message': 'Forbidden'}), 403
        return jsonify({'status': 'error', 'message': str(exc)}), 500


# =========================================================
# 5. LIVE LEADERBOARD JSON (AJAX polling — 10s refresh)
# =========================================================
@judge_bp.route('/leaderboard/<event_id>')
@login_required
@role_required(JUDGE_ROLES)
def leaderboard(event_id):
    """Returns JSON leaderboard for AJAX refresh on teams page."""
    # One ranking for every board (UPG-84)
    from services_leaderboard import for_event, may_see
    doc = db.collection('events').document(event_id).get()
    # This event's judges and staff, or anyone once it is public (UPG-630)
    if not doc.exists or not may_see(dict(doc.to_dict() or {}, id=event_id), db=db):
        return jsonify({'status': 'error', 'message': "This leaderboard isn't yours to see."}), 403
    board = [{'team_name': row['team_name'], 'lead_name': row['lead_name'], 'score': row['score'],
              'score_text': row['score_text'], 'penalty_text': row['penalty_text'],
              'judges': row['judges'], 'room': row['room'] or '—',
              'rank': row['rank'], 'tied': row['tied']}
             for row in for_event(db, event_id)]

    return jsonify({'status': 'ok', 'data': board})


# =========================================================
# AI SPEECH-TO-SCORE DICTATION PARSER
# =========================================================
@judge_bp.route('/speech-to-score', methods=['POST'])
@login_required
@role_required(JUDGE_ROLES)
def speech_to_score():
    try:
        import services_dictation
        body       = request.get_json() or {}
        transcript = str(body.get('transcript') or '').strip()
        criteria   = normalize_criteria(body.get('criteria'))   # each with its own maximum (UPG-694)

        if not transcript:
            return jsonify({'status': 'error', 'message': 'No speech transcript received.'}), 400

        api_key = current_app.config.get('GEMINI_API_KEY', '')
        result  = None

        if api_key:
            try:
                from google import genai
                client = genai.Client(api_key=api_key)
                raw = services_gemini.ask(client, services_dictation.ask_for(transcript, criteria)).text.strip()
                if raw.startswith('```'):
                    raw = raw.split('\n', 1)[1] if '\n' in raw else raw[3:]
                    raw = raw.rsplit('```', 1)[0].strip()
                result = json.loads(raw)
            except Exception as e:
                current_app.logger.error("Error in speech-to-score Gemini parser: %s", e)

        if not isinstance(result, dict) or not result:
            result = services_dictation.read(transcript, criteria)
        result = services_dictation.fit(result, criteria)

        return jsonify({'status': 'ok', 'result': result})

    except Exception as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 500

