"""
routes_ai_matching.py  —  AI Judge–Team Matching
=================================================
Uses Gemini to intelligently match judges to teams
based on project domain vs judge area of expertise.

Replaces the random shuffle in allocate_rooms with a semantic
matching pass: Gemini reads every team's project title + abstract
and every judge's expertise, then returns an optimal assignment
matrix with per-match confidence scores and reasoning.

Flow
----
1. POST /ai/match_judges/<event_id>
   - Reads all judges (from event.staff) and their expertise
     (from users collection, falls back to expertise in form)
   - Reads all registrations and their project_title / project_desc
     (from form_answers or top-level fields)
   - Builds a structured prompt → Gemini → parses JSON response
   - Saves the proposed match plan to events/<id>/ai_match_plan
   - Returns JSON {status, matches, unmatched, reasoning}

2. GET  /ai/match_status/<event_id>
   - Returns the saved plan so the UI can display it without re-calling Gemini

3. POST /ai/apply_match/<event_id>
   - Takes the confirmed plan from request body
   - Writes assigned_judge_email + assigned_judge_name + assigned_room
     to each registration
   - Marks events/<id>.ai_match_applied = True

4. POST /ai/update_expertise/<event_id>
   - AJAX endpoint: saves a judge's expertise string to their user doc
   - Called before running the match so expertise is always fresh

Firestore writes
----------------
  events/<id>:
    ai_match_plan      {matches, reasoning, generated_at}
    ai_match_applied   True/False

  registrations/<reg_id>:
    assigned_judge_email
    assigned_judge_name
    assigned_room        (same as judge's name — 1 judge = 1 room model)

  users/<email>:
    expertise            free-text, e.g. "Machine Learning, Computer Vision"
"""

import datetime
import json
import logging
import os
import re

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, session
try:
    from google import genai
except ImportError:
    genai = None
try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None

import services_gemini
from models import db
from services_registration_state import entrant
from utils import login_required, role_required, log_action

logger   = logging.getLogger(__name__)
ai_bp    = Blueprint('ai', __name__, url_prefix='/ai')

COORD_ROLES = ['ClubSPOC', 'Coordinator', 'SuperAdmin', 'Super Admin']


def _may_run_ai_for(event_id) -> bool:
    """Only the event's own SPOC, its coordinators or an admin (UPG-508)."""
    if session.get('role') in ('SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin'):
        return True
    doc = db.collection('events').document(str(event_id)).get() if event_id else None
    if not doc or not doc.exists:
        return True   # the route answers its own "not found"
    from services_permission import can
    return can(session, 'view_analytics', dict(doc.to_dict() or {}, id=doc.id), db=db)


@ai_bp.before_request
def _event_scope():
    """Every per-event AI page and action is limited to that event's staff (UPG-508)."""
    args = request.view_args or {}
    event_id = args.get('event_id')
    if not event_id and args.get('reg_id'):
        reg = db.collection('registrations').document(args['reg_id']).get()
        event_id = (reg.to_dict() or {}).get('event_id') if reg.exists else None
    if not session.get('user_id') or not event_id or _may_run_ai_for(event_id):
        return None
    log_action(db, 'AI_SCOPE_DENIED', f"{session.get('user_id')} refused AI tools for event {event_id}")
    if request.method == 'GET' and not request.path.startswith(('/ai/match_status', '/ai/summaries')):
        abort(403)
    return jsonify({'status': 'error', 'message': 'This event is not yours'}), 403


# ── helpers ──────────────────────────────────────────────

def _ff(f, op, v):
    return FieldFilter(f, op, v)


NOT_SET_UP = "AI matching isn't set up; assign judges manually."


def _ai_configured() -> bool:
    """Gemini or Zoho QuickML is configured. Without either there is nothing
    to match with, and the page says so instead of failing (UPG-109)."""
    return bool(current_app.config.get('GEMINI_API_KEY') or os.environ.get('GEMINI_API_KEY')
                or os.environ.get('ZOHO_AUTH_TOKEN') or os.environ.get('CATALYST_AUTH_TOKEN'))


def _gemini_client():
    api_key = current_app.config.get('GEMINI_API_KEY', '')
    if not api_key:
        raise RuntimeError('GEMINI_API_KEY not configured.')
    return genai.Client(api_key=api_key)


def _project_info(reg: dict) -> dict:
    """Extract project title and description from a registration dict."""
    answers = reg.get('form_answers', {})

    # Try common field names used in form builder
    title = (
        reg.get('project_title') or
        answers.get('project_title') or answers.get('Project Title') or
        answers.get('title') or answers.get('project_name') or
        answers.get('Project Name') or
        'Unnamed Project'            # never the name of somebody who entered alone: this goes to the AI (UPG-873)
    )
    desc = (
        reg.get('project_desc') or reg.get('abstract') or
        answers.get('project_desc') or answers.get('Project Description') or
        answers.get('abstract') or answers.get('Abstract') or
        answers.get('problem_statement') or answers.get('Problem Statement') or
        answers.get('description') or answers.get('Description') or
        ''
    )
    domain = (
        answers.get('domain') or answers.get('Domain') or
        answers.get('track') or answers.get('Track') or
        answers.get('category') or ''
    )
    return {'title': str(title)[:120], 'desc': str(desc)[:300], 'domain': str(domain)[:60]}


def _without_people(text: str, reg: dict) -> str:
    """A project's text without the addresses, phone numbers and names of its own people."""
    text = re.sub(r'[^\s@<>]+@[^\s@<>]+', '…', str(text))
    text = re.sub(r'\+?\d[\d\s-]{8,}\d', '…', text)
    for person in [{'name': reg.get('lead_name')}, *(m for m in reg.get('members') or [] if isinstance(m, dict))]:
        name = str(person.get('name') or '').strip()
        if len(name) > 2:
            text = re.sub(r'(?<!\w)' + re.escape(name) + r'(?!\w)', '…', text, flags=re.I)
    return text


def _match_prompt(event_title: str, given: dict) -> str:
    judges, teams = given['judges'], given['teams']
    share = len(teams) // max(len(judges), 1)
    judges_block = '\n'.join(f'  {j["judge"]}: expertise: {j["expertise"]}' for j in judges)
    teams_block = '\n'.join(f'  {t["team"]}: Title: {t["title"]} | Domain: {t["domain"]} | Abstract: {t["abstract"]}'
                            for t in teams)
    return f"""You are an expert academic event coordinator for {event_title}.

Your task: assign each judge to a group of teams, matching judge expertise to team project domains as closely as possible. Each judge must be assigned AT LEAST one team. Distribute teams as evenly as possible.

JUDGES ({len(judges)} total):
{judges_block}

TEAMS ({len(teams)} total):
{teams_block}

Rules:
- Every team must be assigned to exactly one judge.
- Distribute teams evenly (aim for {share}–{share + 2} teams per judge).
- Prefer domain/expertise match over even distribution if a strong match exists.
- If a judge's expertise is "General evaluation", assign them teams where no other judge is a better fit.
- Call judges and teams only by the codes given above.

Return ONLY valid JSON in this exact schema — no prose, no markdown fences:
{{
  "matches": [
    {{
      "judge": "J1",
      "assigned_teams": [
        {{
          "team": "Team-1",
          "match_reason": "<one sentence why this judge fits this team>",
          "confidence": <integer 60-100>
        }}
      ]
    }}
  ],
  "overall_reasoning": "<2-3 sentence summary of the matching strategy used>"
}}"""


def _plan_of(answer, judges: list, regs: list) -> dict | None:
    """The AI's answer, which knows only codes, as the plan this portal keeps: with the
    judges' and teams' own names, every entry with one judge. What names no judge or
    team of this event is left out; None when nothing usable is left (UPG-873)."""
    by_judge = {f'j{i}': j for i, j in enumerate(judges, 1)}
    by_team = {f'team-{i}': r for i, r in enumerate(regs, 1)}

    def code(value):
        return str(value or '').strip().lower()

    def named(text):
        text = re.sub(r'\bTeam-\d+\b', lambda m: by_team.get(code(m[0]), {}).get('team_name', m[0]), str(text or ''), flags=re.I)
        return re.sub(r'\bJ\d+\b', lambda m: by_judge.get(code(m[0]), {}).get('name', m[0]), text)

    def percent(value):
        try:
            value = float(value)
            return max(0, min(100, round(value * 100 if 0 < value <= 1 else value)))
        except (TypeError, ValueError, OverflowError):
            return 0

    answer = answer if isinstance(answer, dict) else {}
    rows = [m for m in answer.get('matches') or [] if isinstance(m, dict)]
    given: dict = {j['email']: [] for j in judges}
    left = dict(by_team)
    for row in rows:
        judge = by_judge.get(code(row.get('judge')))
        teams = row.get('assigned_teams') if isinstance(row.get('assigned_teams'), list) else [row]   # Gemini's rows, Zoho's rows
        for item in teams if judge else []:
            team = left.pop(code(item.get('team')), None) if isinstance(item, dict) else None
            if team:
                given[judge['email']].append({
                    'reg_id': team['reg_id'], 'team_name': team['team_name'],
                    'match_reason': named(item.get('match_reason') or item.get('reasoning')),
                    'confidence': percent(item.get('confidence') or item.get('confidence_score'))})
    scores = [t['confidence'] for teams in given.values() for t in teams]
    if not scores:
        return None
    for team in left.values():   # what the AI left out goes to the judge with the fewest teams
        min(given.values(), key=len).append({'reg_id': team['reg_id'], 'team_name': team['team_name'],
                                             'match_reason': 'Auto-assigned (fallback)', 'confidence': 60})
    names = {j['email']: j['name'] for j in judges}
    return {'matches': [{'judge_email': email, 'judge_name': names[email], 'assigned_teams': teams}
                        for email, teams in given.items() if teams],
            'overall_reasoning': named(answer.get('overall_reasoning') or answer.get('reasoning')),
            'avg_confidence': round(sum(scores) / len(scores)), 'unmatched_count': len(left)}


# =========================================================
# 1. RUN AI MATCHING
# =========================================================
@ai_bp.route('/match_judges/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def match_judges(event_id):
    """
    POST /ai/match_judges/<event_id>
    Runs Gemini matching and saves the plan. Returns JSON.
    """
    try:
        event_doc = db.collection('events').document(event_id).get()
        if not event_doc.exists:
            return jsonify({'status': 'error', 'message': 'Event not found'}), 404

        event_data = event_doc.to_dict()
        event_title = event_data.get('title', 'Event')
        if not _ai_configured():   # nothing saved, nothing called (UPG-109)
            return jsonify({'status': 'not_configured', 'message': NOT_SET_UP}), 503

        # ── 1. Collect judges + their expertise ──────────────
        raw_judges = [s for s in event_data.get('staff', []) if s.get('role') == 'Judge']
        if not raw_judges:
            return jsonify({'status': 'error', 'message': 'No judges assigned to this event yet. Add judges first via the Assign Staff panel.'}), 400

        judges = []
        for j in raw_judges:
            user_doc = db.collection('users').document(j['email']).get()
            expertise = ''
            if user_doc.exists:
                expertise = user_doc.to_dict().get('expertise', '')
            judges.append({
                'email':     j['email'],
                'name':      j['name'],
                'expertise': expertise or 'General evaluation',
            })

        # ── 2. Collect registrations + project info ───────────
        regs_raw = list(
            db.collection('registrations')
              .where(filter=_ff('event_id', '==', event_id))
              .stream()
        )
        regs = []
        for r in regs_raw:
            d = r.to_dict()
            if d.get('is_eliminated'):
                continue
            proj = {k: _without_people(v, d) for k, v in _project_info(d).items()}
            regs.append({
                'reg_id':    r.id,
                'team_name': entrant(d, r.id),
                'title':     proj['title'],
                'desc':      proj['desc'],
                'domain':    proj['domain'],
            })

        if not regs:
            return jsonify({'status': 'error', 'message': 'No confirmed registrations yet.'}), 400

        # ── 3. Ask, by code and not by name (UPG-873) ─────────
        given = {
            'judges': [{'judge': f'J{i}', 'expertise': j['expertise']} for i, j in enumerate(judges, 1)],
            'teams': [{'team': f'Team-{i}', 'title': r['title'], 'domain': r['domain'], 'abstract': r['desc']}
                      for i, r in enumerate(regs, 1)],
        }
        plan = None
        try:
            from zoho_zia import match_teams_zia
            plan = _plan_of(match_teams_zia(given['judges'], given['teams']), judges, regs)
            if not plan:
                raise RuntimeError('Zoho QuickML gave no usable match plan')   # try Gemini (UPG-65)
        except Exception as z_err:
            logger.warning("Zoho Zia match engine skipped: %s. Falling back to Gemini Client.", z_err)
            raw = services_gemini.ask(_gemini_client(), _match_prompt(event_title, given)).text.strip()
            if raw.startswith('```'):   # markdown fences
                raw = raw.split('\n', 1)[1] if '\n' in raw else raw[3:]
                raw = raw.rsplit('```', 1)[0].strip()
            plan = _plan_of(json.loads(raw), judges, regs)
            if not plan:
                raise json.JSONDecodeError('no judge and team in the answer', raw[:80], 0)

        plan['generated_at']  = datetime.datetime.now(datetime.timezone.utc).isoformat()
        plan['event_id']      = event_id

        # ── 6. Save plan to Firestore ─────────────────────────
        db.collection('events').document(event_id).update({
            'ai_match_plan':    plan,
            'ai_match_applied': False,
        })

        log_action(db, 'AI_MATCH_GENERATED',
                   f'AI match plan for {event_id}: {len(regs)} teams → {len(judges)} judges')

        return jsonify({'status': 'ok', 'plan': plan})

    except json.JSONDecodeError as exc:
        logger.error('Gemini returned non-JSON: %s', exc)
        return jsonify({'status': 'error', 'message': 'AI returned an unreadable response. Please try again.'}), 500
    except Exception as exc:
        logger.error('AI matching error: %s', exc)
        return jsonify({'status': 'error', 'message': str(exc)}), 500


# =========================================================
# 2. GET SAVED MATCH PLAN
# =========================================================
@ai_bp.route('/match_status/<event_id>')
@login_required
@role_required(COORD_ROLES)
def match_status(event_id):
    """GET /ai/match_status/<event_id> — returns saved plan JSON."""
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        return jsonify({'status': 'error', 'message': 'Event not found'}), 404

    data = event_doc.to_dict()
    plan = data.get('ai_match_plan')
    if not plan:
        return jsonify({'status': 'none'})

    return jsonify({
        'status':   'ok',
        'plan':     plan,
        'applied':  data.get('ai_match_applied', False),
    })


# =========================================================
# 3. APPLY MATCH PLAN TO FIRESTORE
# =========================================================
@ai_bp.route('/apply_match/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def apply_match(event_id):
    """
    POST /ai/apply_match/<event_id>
    Body: {matches: [...]}  (same structure as plan.matches)
    Writes assigned_judge_email, assigned_judge_name, assigned_room
    to each registration.
    """
    try:
        body    = request.get_json() or {}
        matches = body.get('matches', [])
        if not matches:
            # Fall back to saved plan
            event_doc = db.collection('events').document(event_id).get()
            matches   = event_doc.to_dict().get('ai_match_plan', {}).get('matches', [])

        applied = 0
        # Nobody marks their own entry (UPG-633) or one they said they know
        # (UPG-166): such a team goes to the judge with the fewest teams who
        # can take it, or stays without one
        import services_judge_conflicts
        import services_own_entry
        load = {m['judge_email']: len(m.get('assigned_teams', [])) for m in matches}
        names = {m['judge_email']: m['judge_name'] for m in matches}
        usns = {email: services_own_entry.usn_of(db, email) for email in names}
        left = []
        for match in matches:
            for team in match.get('assigned_teams', []):
                judge_email = match['judge_email']
                reg_id = team.get('reg_id')
                if not reg_id:
                    continue
                reg = db.collection('registrations').document(reg_id).get()
                entry = (reg.to_dict() or {}) if reg.exists else {}
                if services_judge_conflicts.why_not(entry, judge_email, usns[judge_email]):
                    others = [e for e in names if not services_judge_conflicts.why_not(entry, e, usns[e])]
                    if not others:
                        left.append(str(entry.get('team_name') or reg_id))
                        continue
                    judge_email = min(others, key=lambda e: load[e])
                    load[judge_email] += 1
                judge_name = names[judge_email]
                # Use judge name as room label (clean, readable on tickets)
                room_label = f"Judge: {judge_name}"
                db.collection('registrations').document(reg_id).update({
                    'assigned_judge_email': judge_email,
                    'assigned_judge_name':  judge_name,
                    'assigned_room':        room_label,
                })
                applied += 1

        db.collection('events').document(event_id).update({
            'ai_match_applied':    True,
            'ai_match_applied_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
        log_action(db, 'AI_MATCH_APPLIED',
                   f'Applied AI match for event {event_id}: {applied} assignments')

        return jsonify({'status': 'ok', 'applied': applied,
                        'message': f'{applied} teams assigned to judges successfully.'
                                   + (f" Not assigned, because every judge is in the team or knows it: {', '.join(left)}."
                                      if left else '')})

    except Exception as exc:
        logger.error('Apply match error: %s', exc)
        return jsonify({'status': 'error', 'message': str(exc)}), 500


# =========================================================
# 4. UPDATE JUDGE EXPERTISE (AJAX)
# =========================================================
@ai_bp.route('/update_expertise/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def update_expertise(event_id):
    """
    POST /ai/update_expertise/<event_id>
    Body: {email: str, expertise: str}
    Saves what one of this event's judges knows, on their account (UPG-639).
    """
    body      = request.get_json(silent=True) or {}
    email     = str(body.get('email') or '').strip().lower()
    expertise = str(body.get('expertise') or '').strip()[:300]

    if not email:
        return jsonify({'status': 'error', 'message': 'Email required'}), 400

    event = db.collection('events').document(event_id).get()
    judges = {str(s.get('email') or '').strip().lower() for s in ((event.to_dict() or {}).get('staff') or [])
              if s.get('role') == 'Judge'} if event.exists else set()
    account = db.collection('users').document(email)
    if email not in judges or not account.get().exists:
        return jsonify({'status': 'error', 'message': 'That person is not a judge of this event.'}), 404
    account.update({'expertise': expertise})
    return jsonify({'status': 'ok', 'message': f'Expertise saved for {email}'})


# =========================================================
# 5. AI MATCHING PAGE (HTML)
# =========================================================
@ai_bp.route('/match_page/<event_id>')
@login_required
@role_required(COORD_ROLES)
def match_page(event_id):
    """GET /ai/match_page/<event_id> — full matching UI page."""
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        return redirect('/coordinator/dashboard')

    event_data       = event_doc.to_dict()
    event_data['id'] = event_id

    # Collect judges with their saved expertise
    raw_judges = [s for s in event_data.get('staff', []) if s.get('role') == 'Judge']
    judges = []
    for j in raw_judges:
        ud = db.collection('users').document(j['email']).get()
        expertise = ud.to_dict().get('expertise', '') if ud.exists else ''
        judges.append({
            'email':     j['email'],
            # staff entries made by some paths carry no name (UPG-59)
            'name':      j.get('name') or ((ud.to_dict() or {}).get('name') if ud.exists else '') or j['email'],
            'expertise': expertise,
        })

    # Collect registrations with project info
    regs_raw = list(
        db.collection('registrations')
          .where(filter=_ff('event_id', '==', event_id))
          .stream()
    )
    teams = []
    for r in regs_raw:
        d = r.to_dict()
        if d.get('is_eliminated'):
            continue
        proj = _project_info(d)
        teams.append({
            'reg_id':     r.id,
            'team_name':  entrant(d, r.id),
            'lead_name':  d.get('lead_name', ''),
            'title':      proj['title'],
            'desc':       proj['desc'],
            'domain':     proj['domain'],
            'assigned_judge_email': d.get('assigned_judge_email', ''),
            'assigned_judge_name':  d.get('assigned_judge_name', ''),
        })

    saved_plan = event_data.get('ai_match_plan')
    applied    = event_data.get('ai_match_applied', False)

    return render_template(
        'coordinator/ai_matching.html',
        event      = event_data,
        judges     = judges,
        teams      = teams,
        saved_plan = saved_plan,
        applied    = applied,
        ai_configured = _ai_configured(),   # UPG-109
        user_name  = session.get('name'),
    )


# =========================================================
# ─── AI RESULT SUMMARIES ────────────────────────────────
# =========================================================

def _criterion_names(criteria) -> list:
    """The criteria's names. Events made in the wizard store each criterion as
    {name, description, max_score}; older ones as plain strings (UPG-502: a dict
    criterion crashed the summaries with "unhashable type: 'dict'")."""
    if isinstance(criteria, dict):
        criteria = list(criteria.keys())
    if not isinstance(criteria, (list, tuple)):
        criteria = [criteria] if criteria else []
    names = []
    for c in criteria:
        if isinstance(c, dict):
            c = c.get('name') or c.get('title') or c.get('label') or ''
        c = str(c or '').strip()
        if c and c not in names:
            names.append(c)
    return names or ['Overall Score']


def _criterion_maxes(criteria) -> dict:
    """{name: its maximum mark}, 100 for one saved without a maximum, as on
    the judge's page (UPG-637)."""
    if isinstance(criteria, dict):
        given = {str(k).strip(): v for k, v in criteria.items()}
    else:
        given = {str(c.get('name') or c.get('title') or c.get('label') or '').strip(): c.get('max_score')
                 for c in (criteria if isinstance(criteria, (list, tuple)) else []) if isinstance(c, dict)}
    return {name: _num(given.get(name)) if _num(given.get(name)) > 0 else 100.0 for name in _criterion_names(criteria)}


def _num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _build_score_block(reg_data: dict, criteria: list) -> dict:
    """
    Given a registration dict and the event's judging_criteria list,
    returns a tidy dict ready for the Gemini prompt and for storage.
    """
    from services_leaderboard import judge_score, score_of
    criteria = _criterion_names(criteria)
    scores      = reg_data.get('scores', {})      # {judge_email: {details, total, remarks}}
    per_judge   = []
    all_remarks = []

    for judge_email, entry in scores.items():
        if not isinstance(entry, dict):
            continue
        total   = judge_score(entry) or 0.0   # the marks added up, as on every board (UPG-756)
        details = entry.get('details') or {}   # {criterion: value}
        if not isinstance(details, dict):
            details = {}
        remarks = (entry.get('remarks') or '').strip()
        per_judge.append({
            'judge':   entry.get('judge_name', judge_email),
            'total':   total,
            'details': details,
            'remarks': remarks,
        })
        if remarks:
            all_remarks.append(remarks)

    avg_total = score_of(reg_data)[0] or 0.0   # less a time penalty

    # Per-criterion averages across all judges
    crit_avgs = {}
    for c in criteria:
        vals = [_num(pj['details'].get(c, 0)) for pj in per_judge if c in pj['details']]
        crit_avgs[c] = round(sum(vals) / len(vals), 1) if vals else 0.0

    return {
        'avg_total':  avg_total,
        'crit_avgs':  crit_avgs,
        'remarks':    all_remarks,
        'judge_count': len(per_judge),
    }


def _build_summary_prompt(event_title: str, criteria: list,
                           teams_data: list, event_category: str) -> str:
    """
    Builds the batch prompt sent to Gemini for all teams.
    teams_data: list of dicts with reg_id, team_name, lead_name,
                score_block, rank, project_title, project_domain
    """
    maxes = _criterion_maxes(criteria)
    criteria = _criterion_names(criteria)
    teams_block = ''
    for t in teams_data:
        sb = t['score_block']
        crit_lines = '\n'.join(
            f'      {c}: {sb["crit_avgs"].get(c, "N/A")} of {maxes[c]:g}'
            for c in criteria
        )
        remarks_text = ' | '.join(sb['remarks']) if sb['remarks'] else 'No remarks provided.'
        teams_block += f"""
  [{t['reg_id']}]
  Team: {t['team_name']}  |  Lead: {t['lead_name']}  |  Rank: #{t['rank']}
  Project: {t.get('project_title', t['team_name'])}  |  Domain: {t.get('project_domain', 'General')}
  Average Score: {sb['avg_total']:g} of {sum(maxes.values()):g}  |  Judges: {sb['judge_count']}
  Per-criterion averages:
{crit_lines}
  Judge remarks: {remarks_text}
"""

    return f"""You are the official result summariser for {event_title} ({event_category}) at Sapthagiri NPS University.

For each team below, write a structured performance summary that will be shown:
  1. To the SPOC/Coordinator as a full review
  2. To the student on their personal dashboard (encouraging, constructive)

Teams and their scores:
{teams_block}

For EVERY team, write a JSON object with this exact schema:
{{
  "reg_id": "<from above>",
  "headline": "<one punchy sentence ≤12 words — e.g. 'Strong technical depth, presentation needs polish'>",
  "strengths": ["<strength 1>", "<strength 2>", "<strength 3 if warranted>"],
  "improvements": ["<area 1>", "<area 2>"],
  "narrative": "<3–4 sentences: what the team did well, where they can grow, encouragement. Warm professional tone. Reference actual criterion scores if they are notably high or low.>",
  "student_message": "<1–2 sentences shown only to the student. Warm, personal, forward-looking. Never mention exact scores here.>"
}}

Return a JSON array of these objects — one per team, in the same order as listed above.
Return ONLY valid JSON. No prose, no markdown fences, no preamble.
"""


def _score_summary(team: dict) -> dict:
    """A plain summary from the scores alone, for when Gemini can't be used
    (UPG-502): strongest and weakest criteria and the judges' remarks."""
    sb = team['score_block']
    avgs = sorted(((v, k) for k, v in (sb.get('crit_avgs') or {}).items()), reverse=True)
    rank = team.get('rank')
    strengths = [f"{k} ({v:g})" for v, k in avgs[:2] if v > 0] or ['Completed the evaluation']
    improvements = [f"{k} ({v:g})" for v, k in avgs[-1:] if len(avgs) > 1] or ['Ask the judges for detailed feedback']
    remarks = sb.get('remarks') or []
    narrative = (f"Ranked #{rank} with an average of {sb.get('avg_total', 0):g} from "
                 f"{sb.get('judge_count', 0)} judge{'s' if sb.get('judge_count', 0) != 1 else ''}.")
    if avgs:
        narrative += f" Strongest in {avgs[0][1]}"
        narrative += f", with most room to grow in {avgs[-1][1]}." if len(avgs) > 1 else '.'
    if remarks:
        narrative += ' Judges said: ' + ' | '.join(remarks[:3])
    return {
        'reg_id':          team['reg_id'],
        'headline':        f"Rank #{rank}, average score {sb.get('avg_total', 0):g}",
        'strengths':       strengths,
        'improvements':    improvements,
        'narrative':       narrative,
        'student_message': 'Thank you for taking part. Your scorecard shows where you shone and what to work on next.',
        'source':          'scores',
    }


@ai_bp.route('/generate_summaries/<event_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def generate_summaries(event_id):
    """
    POST /ai/generate_summaries/<event_id>
    Batch-generates AI summaries for all scored teams.
    Saves each summary to registrations/<reg_id>.ai_summary
    and a summary index to events/<event_id>.ai_summaries_generated.
    Returns JSON {status, count, summaries[]}.
    """
    try:
        event_doc  = db.collection('events').document(event_id).get()
        if not event_doc.exists:
            return jsonify({'status': 'error', 'message': 'Event not found'}), 404

        event_data = event_doc.to_dict()
        criteria   = event_data.get('judging_criteria', ['Overall Score'])
        event_title    = event_data.get('title', 'Event')
        event_category = event_data.get('category', 'General')

        # ── 1. Collect all scored registrations + build leaderboard ──
        regs_raw = list(
            db.collection('registrations')
              .where(filter=_ff('event_id', '==', event_id))
              .stream()
        )
        scored = []
        for r in regs_raw:
            d = r.to_dict()
            if d.get('is_eliminated'):
                continue
            if not d.get('scores'):
                continue
            sb = _build_score_block(d, criteria)
            proj = _project_info(d)
            scored.append({
                'reg_id':         r.id,
                'team_name':      entrant(d, r.id),
                'lead_name':      d.get('lead_name', ''),
                'lead_email':     d.get('lead_email', ''),
                'score_block':    sb,
                'project_title':  proj['title'],
                'project_domain': proj['domain'],
            })

        if not scored:
            return jsonify({
                'status':  'error',
                'message': 'No scored teams found. Make sure judges have submitted scores.'
            }), 400

        # Sort by avg_total to assign ranks
        scored.sort(key=lambda x: x['score_block']['avg_total'], reverse=True)
        from services_leaderboard import for_event
        places = {str(row['id']): (row['score'], row['rank']) for row in for_event(db, event_id)
                  if row.get('rank') is not None}
        for i, t in enumerate(scored):   # the boards' place, shared by equal scores (UPG-756)
            t['rank'] = places.get(str(t['reg_id']), (None, i + 1))[1]

        # ── 2. Gemini batch call; without Gemini (no key, quota, outage or
        #       unreadable JSON) each team gets a summary from its scores (UPG-502)
        summaries = None
        source = 'gemini'
        try:
            prompt   = _build_summary_prompt(event_title, criteria, scored, event_category)
            client   = _gemini_client()
            response = services_gemini.ask(client, prompt)
            raw = response.text.strip()
            if raw.startswith('```'):
                raw = raw.split('\n', 1)[1] if '\n' in raw else raw[3:]
                raw = raw.rsplit('```', 1)[0].strip()
            summaries = json.loads(raw)        # list of summary dicts
            if not isinstance(summaries, list):
                raise ValueError('Gemini did not return a list')
        except Exception as exc:
            logger.warning('AI summaries: Gemini unavailable for %s (%s); using score summaries', event_id, exc)
            source = 'scores'
            summaries = [_score_summary(t) for t in scored]

        # ── 3. Index by reg_id for easy lookup ───────────────────────
        summary_map = {s['reg_id']: s for s in summaries if isinstance(s, dict)}

        # ── 4. Write each summary to its registration doc ─────────────
        now_ts  = datetime.datetime.now(datetime.timezone.utc).isoformat()
        written = 0
        for t in scored:
            rid     = t['reg_id']
            summary = summary_map.get(rid)
            if not summary:
                # Fallback if Gemini missed this team
                summary = {
                    'reg_id':          rid,
                    'headline':        f"Score: {t['score_block']['avg_total']:g}",
                    'strengths':       ['Good effort', 'Completed the project'],
                    'improvements':    ['Could not be auto-summarised'],
                    'narrative':       'Summary generation encountered an issue for this team.',
                    'student_message': 'Great effort! Keep building and growing.',
                }

            summary.setdefault('source', source)
            summary['generated_at'] = now_ts
            summary['avg_score']    = t['score_block']['avg_total']
            summary['rank']         = t['rank']
            summary['crit_avgs']    = t['score_block']['crit_avgs']

            # The place and score every board shows (UPG-84), never this
            # list's own: published results ran this in the background and
            # overwrote shared places and decimals a moment later (UPG-527)
            shared = places.get(str(rid))
            update = {'ai_summary': summary}
            if shared:
                update['final_score'], update['final_rank'] = shared
            db.collection('registrations').document(rid).update(update)
            written += 1

        # ── 5. Mark event as summarised ───────────────────────────────
        db.collection('events').document(event_id).update({
            'ai_summaries_generated':    True,
            'ai_summaries_generated_at': now_ts,
            'ai_summaries_count':        written,
        })
        log_action(db, 'AI_SUMMARIES_GENERATED',
                   f'{written} summaries for event {event_id}')

        return jsonify({
            'status':    'ok',
            'source':    source,
            'count':     written,
            'summaries': [summary_map.get(t['reg_id'], {}) for t in scored],
            'teams':     scored,
        })

    except json.JSONDecodeError as exc:
        logger.error('Summary JSON parse error: %s', exc)
        return jsonify({'status': 'error',
                        'message': 'Gemini returned unreadable JSON. Please try again.'}), 500
    except Exception as exc:
        logger.error('Generate summaries error: %s', exc)
        return jsonify({'status': 'error', 'message': str(exc)}), 500


@ai_bp.route('/summaries/<event_id>')
@login_required
@role_required(COORD_ROLES)
def get_summaries(event_id):
    """
    GET /ai/summaries/<event_id>
    Returns all saved summaries for an event (reads from registrations).
    """
    try:
        event_doc = db.collection('events').document(event_id).get()
        if not event_doc.exists:
            return jsonify({'status': 'error', 'message': 'Event not found'}), 404

        event_data = event_doc.to_dict()
        criteria   = event_data.get('judging_criteria', ['Overall Score'])

        regs_raw = list(
            db.collection('registrations')
              .where(filter=_ff('event_id', '==', event_id))
              .stream()
        )
        results = []
        for r in regs_raw:
            d = r.to_dict()
            if d.get('is_eliminated') or not d.get('scores'):
                continue
            sb = _build_score_block(d, criteria)
            results.append({
                'reg_id':       r.id,
                'team_name':    entrant(d, ''),
                'lead_name':    d.get('lead_name', ''),
                'lead_email':   d.get('lead_email', ''),
                'final_rank':   d.get('final_rank'),
                'final_score':  d.get('final_score', sb['avg_total']),
                'crit_avgs':    sb['crit_avgs'],
                'ai_summary':   d.get('ai_summary'),
            })

        results.sort(key=lambda x: x.get('final_rank') or 999)
        return jsonify({
            'status':    'ok',
            'results':   results,
            'generated': event_data.get('ai_summaries_generated', False),
            'criteria':  criteria,
            'event':     {
                'id':    event_id,
                'title': event_data.get('title', ''),
                'category': event_data.get('category', ''),
            },
        })

    except Exception as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 500


@ai_bp.route('/regenerate_summary/<reg_id>', methods=['POST'])
@login_required
@role_required(COORD_ROLES)
def regenerate_summary(reg_id):
    """
    POST /ai/regenerate_summary/<reg_id>
    Regenerates the AI summary for a single team.
    """
    try:
        reg_doc = db.collection('registrations').document(reg_id).get()
        if not reg_doc.exists:
            return jsonify({'status': 'error', 'message': 'Registration not found'}), 404

        reg_data   = reg_doc.to_dict()
        event_id   = reg_data.get('event_id', '')
        event_doc  = db.collection('events').document(event_id).get()
        event_data = event_doc.to_dict() if event_doc.exists else {}
        criteria   = event_data.get('judging_criteria', ['Overall Score'])

        sb   = _build_score_block(reg_data, criteria)
        proj = _project_info(reg_data)
        team = {
            'reg_id':         reg_id,
            'team_name':      entrant(reg_data, reg_id),
            'lead_name':      reg_data.get('lead_name', ''),
            'score_block':    sb,
            'project_title':  proj['title'],
            'project_domain': proj['domain'],
            'rank':           reg_data.get('final_rank', 1),
        }

        prompt   = _build_summary_prompt(
            event_data.get('title', 'Event'), criteria, [team],
            event_data.get('category', 'General'))
        client   = _gemini_client()
        response = services_gemini.ask(client, prompt)
        raw = response.text.strip()
        if raw.startswith('```'):
            raw = raw.split('\n', 1)[1] if '\n' in raw else raw[3:]
            raw = raw.rsplit('```', 1)[0].strip()

        parsed   = json.loads(raw)
        summary  = parsed[0] if isinstance(parsed, list) else parsed
        summary['generated_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        summary['avg_score']    = sb['avg_total']
        summary['crit_avgs']    = sb['crit_avgs']

        db.collection('registrations').document(reg_id).update({
            'ai_summary': summary
        })
        log_action(db, 'AI_SUMMARY_REGEN', f'Regenerated summary for {reg_id}')
        return jsonify({'status': 'ok', 'summary': summary})

    except Exception as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 500


@ai_bp.route('/results_page/<event_id>')
@login_required
@role_required(COORD_ROLES)
def results_page(event_id):
    """GET /ai/results_page/<event_id> — full results + summaries page."""
    event_doc = db.collection('events').document(event_id).get()
    if not event_doc.exists:
        return redirect('/coordinator/dashboard')

    event_data       = event_doc.to_dict()
    event_data['id'] = event_id
    criteria         = event_data.get('judging_criteria', ['Overall Score'])

    regs_raw = list(
        db.collection('registrations')
          .where(filter=_ff('event_id', '==', event_id))
          .stream()
    )
    from services_leaderboard import for_event, score_text
    places = {str(row['id']): row for row in for_event(db, event_id) if row.get('rank') is not None}
    results = []
    for r in regs_raw:
        d = r.to_dict()
        if d.get('is_eliminated') or not d.get('scores'):
            continue
        sb = _build_score_block(d, criteria)
        shown = places.get(str(r.id)) or {}   # the place and score every board shows (UPG-756)
        results.append({
            'reg_id':      r.id,
            'team_name':   entrant(d, ''),
            'lead_name':   d.get('lead_name', ''),
            'lead_email':  d.get('lead_email', ''),
            'final_rank':  shown.get('rank') or d.get('final_rank'),
            'final_score': d.get('final_score', sb['avg_total']),
            'avg_score':   sb['avg_total'],
            'score_text':  shown.get('score_text') or score_text(sb['avg_total']),
            'crit_avgs':   sb['crit_avgs'],
            'judge_count': sb['judge_count'],
            'ai_summary':  d.get('ai_summary'),
            'attendance':  d.get('attendance', 'Pending'),
        })

    results.sort(key=lambda x: (x.get('final_rank') or 999, -(x.get('avg_score') or 0)))

    return render_template(
        'coordinator/results_summary.html',
        event      = event_data,
        results    = results,
        criteria   = _criterion_names(criteria),
        maxes      = _criterion_maxes(criteria),
        summaries_generated = event_data.get('ai_summaries_generated', False),
        user_name  = session.get('name'),
    )
