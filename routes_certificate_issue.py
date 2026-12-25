"""
routes_certificate_issue.py — making and sending an event's certificates (UPG-805):
people from a list, the check before anything goes out, and what can be done with
the certificates once they are made (send again, take back, correct, print, ZIP).

The page itself is routes_certificates.manage, with `page` and `table` from here.
Everybody here needs issue_certificates on the event. An address that does one
thing answers a script in JSON and a plain form with a notice on the page, so the
page also works where no script runs.
"""
import logging
from functools import wraps
from typing import Optional
from urllib.parse import urlencode

from flask import Blueprint, Response, abort, flash, jsonify, redirect, request, send_file, session

import services_certificate_check as check
import services_certificate_later as later
import services_certificate_lists as lists
import services_certificate_people as people
import services_certificate_print as printing
import services_certificate_runs as runs
import services_certificate_studio as studio
import services_certificate_views as views
import services_certificates as certs
from models import db
from routes_certificates import _event_or_abort
from services_institution import is_practice
from utils import log_action, login_required

logger = logging.getLogger(__name__)
certificate_issue_bp = Blueprint('certificate_issue', __name__, url_prefix='/certificates')

MAX_BODY = 6 * 1024 * 1024               # 2,000 people with every detail, as JSON
LOOK = 1400                              # pixels on the long side of the check's large picture
STATES = {'open': 'Not yet made', 'made': 'Made', 'revoked': 'Taken back', 'listed': 'Added from a list'}
SEARCHED = ('name', 'number', 'type_title', 'team', 'usn', 'email')
EXAMPLE = [['Asha K. Rao', 'asha.rao@example.com', '1SN22CS001', 'Participation', 'Example College', ''],
           ['Rahul D’Souza', 'rahul@example.com', '1SN22EC014', 'Winner', 'Example College', '1'],
           ['ಮೀನಾ ಗೌಡ', '', '1SN23IS027', 'Volunteer', 'Example College', '']]


def _wants_json() -> bool:
    return request.accept_mimetypes.best == 'application/json'


def _actor() -> str:
    return session.get('user_id', '')


def _no(event_id: str, said: str, to: str, status: int = 400, **more):
    if _wants_json():
        return jsonify(ok=False, error=said, **more), status
    flash(said, 'danger')
    return redirect(_place(event_id, to))


def _place(event_id: str, to: str) -> str:
    """Back to a step of the page, or to the list as it was filtered."""
    if request.form.get('back') == 'list':
        kept = {k: request.form[k] for k in ('q', 'kind', 'state', 'page') if request.form.get(k)}
        return f'/certificates/events/{event_id}/list' + (f'?{urlencode(kept)}' if kept else '')
    return f'/certificates/events/{event_id}#{to}'


def _does(to: str):
    """An address that does one thing for the step `to`. The view gives what to say
    (a text, or a dict with `said`), or a whole answer such as a file."""
    def wrap(f):
        @wraps(f)
        @login_required
        def do(event_id, **kwargs):
            from services_certificate_changes import ChangeError
            from utils_storage import StorageError
            event = _event_or_abort(event_id, 'issue_certificates')
            if (request.content_length or 0) > MAX_BODY:
                return _no(event_id, "This is too much at once. A list may have 2,000 people and 2 MB.", to, 413)
            try:
                made = f(event, **kwargs)
            except people.Unsaved as exc:
                return _no(event_id, exc.checked['rows'][0]['problems'][0]['text'] if len(exc.checked['rows']) == 1
                           else str(exc), to, 409, checked=exc.checked)
            except (lists.ListError, people.PeopleError, printing.PrintError, certs.CertificateError,
                    ChangeError) as exc:
                return _no(event_id, str(exc), to)
            except StorageError:
                return _no(event_id, "The stored files can't be reached just now. Try again in a minute.", to, 503)
            if not isinstance(made, (str, dict)):
                return made
            made = {'said': made} if isinstance(made, str) else made
            if _wants_json():
                return jsonify(ok=True, **made)
            flash(made['said'], 'success')
            return redirect(_place(event_id, to))
        return do
    return wrap


def _many(n: int, one: str, more: str = '') -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


# ── What the page shows ─────────────────────────────────────────────────────

def roles() -> dict:
    """The word that tells certificates with the same title apart (judges, speakers and
    organisers all get one of appreciation), '' where the title says it."""
    words = {k: studio.kind_title(k) for k in certs.TYPES}
    return {k: '' if word.lower() in certs.TYPES[k]['title'].lower() else word for k, word in words.items()}


def _planned(event: dict, owed: list) -> tuple:
    """(what is planned for later, whether it couldn't be read): the page opens either way."""
    try:
        return later.planned(event, owed), False
    except Exception:
        logger.exception("The plan of %s could not be read", event['id'])
        return None, True


def _reminders(event: dict, now: list) -> Optional[dict]:
    """Who can be reminded; None when it couldn't be read."""
    try:
        return later.reminders(event, now)
    except Exception:
        logger.exception("The reminders of %s could not be read", event['id'])
        return None


def page(event: dict, owed: list, now: list, emails: bool, missing: str, corrections: int) -> dict:
    """The four steps, the check and the runs, for the event's certificate page."""
    event_id = event['id']
    now = views.with_counts(now)
    make = check.to_make(owed, now)
    found = check.look(db, event_id, event, make, emails)
    past = [dict(runs.progress(r), id=r['id'], started_at=r.get('started_at', ''), reason=r.get('reason', ''))
            for r in runs.for_event(db, event_id)[:5]]
    valid = [c for c in now if c['status'] == 'valid']
    listed = people.listed(event_id)
    issued = {(c['person_key'], c['cert_type']) for c in now}
    planned, unread = _planned(event, owed)
    return {
        **check.steps(event, owed=owed, make=make, issued=len(valid), found=found, runs=past, missing=missing,
                      emails=emails, corrections=corrections, later=planned),
        'later': planned, 'later_unread': unread, 'suggested': later.suggested(event), 'ended': certs.event_ended(event),
        'remind': _reminders(event, now), 'practice_copy': is_practice(),
        'runs': past, 'to_make': len(make), 'groups': check.groups(found), 'kinds': check.counts(owed, make),
        'looks_wrong': sum(1 for p in found if p['problems']), 'seen': check.fingerprint(event, make),
        'made': {k: sum(certs.in_state(c, k) for c in now) for k in certs.LIST_STATES},
        'counted_since': views.began() if any(not c['counted'] and c['email'] for c in valid) else None,
        'made_kinds': [(k, studio.kind_title(k), n) for k in certs.TYPES
                       if (n := sum(c['cert_type'] == k for c in valid))],
        'choices': [(k, studio.kind_title(k)) for k in certs.TYPES
                    if k not in certs.ATTENDED_TYPES or k == certs.attendance_type(event)],
        'roles': roles(), 'orders': printing.ORDERS, 'batches': people.batches(listed, issued), 'fields': lists.FIELDS,
        'editing': next((p for p in listed if p['id'] == request.args.get('edit')
                         and (p['person_key'], p['cert_type']) not in issued), None),
    }


def table(event: dict, owed: list, now: list):
    """Who gets which certificate and where it stands: a page of rows for step 2,
    with the chosen kind, state and search."""
    from utils_pagination import paginate_items
    cert_of = {(c['person_key'], c['cert_type']): c for c in now}
    rows = [dict(r, pair=f"{r['person_key']}|{r['cert_type']}", type_title=certs.TYPES[r['cert_type']]['title'],
                 cert=cert_of.pop((r['person_key'], r['cert_type']), None), owed=True) for r in owed]
    # Awards, given by hand, and certificates issued earlier to people who are no longer owed one
    rows += [dict(name=c['name'], team='', usn=c['data'].get('usn') or '', email=c['email'] or '',
                  position=c['position'], cert_type=c['cert_type'],
                  type_title=certs.TYPES.get(c['cert_type'], {}).get('title', c['cert_type']),
                  cert=c, owed=False, why=c['data'].get('phrase') or 'award' if c['cert_type'] in certs.AWARD_TYPES
                  else 'given by hand, or no longer owed') for c in cert_of.values()]
    kind, state = request.args.get('kind', ''), request.args.get('state', '')
    rows = [dict(r, number=r['cert']['number'] if r['cert'] else '') for r in rows
            if (not kind or r['cert_type'] == kind) and _stands(r, state)]
    can = {k: certs.can_issue_type(event, k) for k in {r['cert_type'] for r in rows}}
    shown = paginate_items(rows, search_fields=SEARCHED)
    for r in shown.items:
        r['blocked'] = not can[r['cert_type']]
    return shown


def _stands(row: dict, state: str) -> bool:
    status = row['cert']['status'] if row['cert'] else ''
    return {'open': not status, 'made': status == 'valid', 'revoked': status == 'revoked',
            'listed': bool(row.get('listed'))}.get(state, True)


def filtered(event_id: str, said) -> list:
    """The certificates the list shows for these filters (q, kind, state)."""
    from routes_certificates import SEARCH_FIELDS
    from utils_pagination import matches
    q, kind, state = ((said.get(k) or '').strip() for k in ('q', 'kind', 'state'))
    return [r for r in certs.list_rows(event_id) if matches(r, q, SEARCH_FIELDS)
            and (not kind or r['cert_type'] == kind) and certs.in_state(r, state)]


# ── People from a list ──────────────────────────────────────────────────────

@certificate_issue_bp.route('/people-example.xlsx')
@login_required
def example():
    """A list to start from: the headings the portal knows, with made-up people."""
    import services_export
    columns = ['Name', 'Email', 'USN', 'Certificate', 'College', 'Place']
    return Response(services_export.to_xlsx([('People', columns, EXAMPLE)]), headers={
        'Content-Disposition': 'attachment; filename=Example_list_of_people.xlsx'},
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


def _checked(event: dict, rows: list, kind: str) -> dict:
    return people.check(db, event['id'], event, rows, kind)


def _rows(value) -> list:
    """People as the page sends them back: only what a list can have, as text."""
    kept = [p for p in value if isinstance(p, dict)] if isinstance(value, list) else []
    if not kept:
        raise people.PeopleError("There is nobody in this list yet.")
    if len(kept) > lists.MAX_ROWS:
        raise people.PeopleError(f"At most {lists.MAX_ROWS:,} people go in at once.")
    return [dict({k: str(p.get(k) if p.get(k) is not None else '') for k in lists.FIELDS},
                 line=p['line'] if isinstance(p.get('line'), int) else 0, twin=p.get('twin') is True,
                 out=p.get('out') is True) for p in kept]


@certificate_issue_bp.route('/events/<event_id>/people/read', methods=['POST'])
@_does('people')
def read_list(event):
    """A file or pasted text as a table, and its people with what is wrong. Nothing is saved."""
    upload = request.files.get('file')
    table_ = lists.read(data=upload.read(lists.MAX_BYTES + 1) if upload else b'',
                        filename=upload.filename or '' if upload else '', text=request.form.get('text', ''),
                        sheet=request.form.get('sheet', ''))
    rows = lists.people(table_['rows'], table_['match'], table_['lines'])
    return dict(said='', table=table_, **_checked(event, rows, request.form.get('kind', '')))


@certificate_issue_bp.route('/events/<event_id>/people/check', methods=['POST'])
@_does('people')
def check_list(event):
    """The same people after a column was matched by hand, or after rows were put right."""
    body = request.get_json(silent=True) or {}
    table_, kind = body.get('table'), str(body.get('kind') or '')
    if not isinstance(table_, dict):
        return dict(said='', **_checked(event, _rows(body.get('people')), kind))
    rows, match, lines = (table_.get(k) if isinstance(table_.get(k), list) else [] for k in ('rows', 'match', 'lines'))
    rows = [[str(cell) for cell in row] for row in rows if isinstance(row, list)]
    return dict(said='', **_checked(event, lists.people(rows, [str(m) for m in match], lines), kind))


@certificate_issue_bp.route('/events/<event_id>/people', methods=['POST'])
@_does('people')
def add_people(event):
    """Keep a checked list (from the script), or one person typed in the form."""
    if request.is_json:
        body = request.get_json(silent=True) or {}
        rows, kind = _rows(body.get('people')), str(body.get('kind') or '')
        source = lists.tidy(body.get('source'), 80)
    else:
        rows, kind = [{k: request.form.get(k, '') for k in lists.FIELDS}], ''
        source = 'typed in'
    saved = people.save(db, event['id'], event, rows, kind, _actor(), source)
    if not saved['saved']:
        raise people.PeopleError("Nobody was added: everybody here gets this certificate already.")
    said = f"{_many(saved['saved'], 'person', 'people')} added."
    if request.is_json:
        flash(said, 'success')             # the script opens the page again
    return dict(saved, said=said)


@certificate_issue_bp.route('/events/<event_id>/people/change', methods=['POST'])
@_does('people')
def change_person(event):
    new = people.change(db, event['id'], event, request.form.get('id', ''),
                        {k: v for k, v in request.form.items() if k in lists.FIELDS}, _actor())
    return f"Saved: {new['name']}."


@certificate_issue_bp.route('/events/<event_id>/people/remove', methods=['POST'])
@_does('people')
def remove_people(event):
    """Somebody added from a list, or a whole list, whose certificate isn't made yet."""
    gone = people.remove(db, event['id'], request.form.getlist('id'), request.form.get('batch', ''), _actor())
    if not gone:
        raise people.PeopleError("Nobody was removed: their certificates are made. Take those back instead.")
    return f"{_many(gone, 'person', 'people')} removed from the list."


# ── The check ───────────────────────────────────────────────────────────────

def _looked(event: dict) -> tuple:
    make = check.to_make(certs.recipients(db, event['id'], event), certs.for_event(event['id']))
    return make, check.look(db, event['id'], event, make, certs.emails_certificates(event['id']))


def _then(event: dict, said: str) -> dict:
    """The answer after something was put right: with where the check stands now."""
    if not _wants_json():
        return {'said': said}
    left = sum(1 for p in _looked(event)[1] if p['problems'])
    return {'said': said, 'left': left, 'step': check.looked_at(left)[1]}


def _with_problem(event: dict, code: str) -> list:
    return next((g['people'] for g in check.groups(_looked(event)[1]) if g['code'] == code), [])


@certificate_issue_bp.route('/events/<event_id>/check.json')
@login_required
def check_sheet(event_id):
    """Every certificate that will be made, as the browser needs it to draw them."""
    event = _event_or_abort(event_id, 'issue_certificates', 'edit_event')
    make, found = _looked(event)
    return jsonify(ok=True, drawing=studio.drawing(event), seen=check.fingerprint(event, make),
                   **check.sheet(event, found))


@certificate_issue_bp.route('/events/<event_id>/check.webp')
@login_required
def check_picture(event_id):
    """One certificate as it will be printed, for the pages the browser doesn't draw itself."""
    import datetime
    import certificate_pdf
    from certstudio import document
    event = _event_or_abort(event_id, 'issue_certificates', 'edit_event')
    pair = request.args.get('pair', '')
    who = next((r for r in certs.recipients(db, event_id, event)
                if f"{r['person_key']}|{r['cert_type']}" == pair), None)
    if who is None:
        abort(404)
    now = datetime.datetime.now(datetime.timezone.utc)
    pdf = certs.render(event, {'number': document.samples()['number'], 'name': who['name'],
                               'cert_type': who['cert_type'], 'data': certs.wording(event, who), 'issued_at': now})
    return Response(certificate_pdf.to_webp(pdf, LOOK), mimetype='image/webp',
                    headers={'Cache-Control': 'private, no-store'})


@certificate_issue_bp.route('/events/<event_id>/people/names', methods=['POST'])
@_does('check')
def write_names(event):
    """Names put right in the check: `key` and `name`, or everybody's whose name
    stands in capitals or small letters (`all`)."""
    if request.form.get('all'):
        names = {p['key']: p['better'] for p in _with_problem(event, 'capitals') if p['better']}
    else:
        names = dict(zip(request.form.getlist('key'), request.form.getlist('name')))
    done = people.correct_names(db, event['id'], event, names, _actor())
    if not done:
        raise people.PeopleError("Nothing was changed: the name is the same.")
    return _then(event, f"{_many(done, 'name')} written as you asked.")


@certificate_issue_bp.route('/events/<event_id>/people/right', methods=['POST'])
@_does('check')
def found_right(event):
    """The organiser looked, and it is right as it is: it isn't pointed out again.
    `mark` and `said` for one certificate, or `code` for everybody with this problem."""
    marks = {f"{request.form['code']}|{p['pair']}": p['said'] for p in _with_problem(event, request.form['code'])
             } if request.form.get('code') else {request.form.get('mark', ''): request.form.get('said', '')}
    if not any(marks):
        abort(400)
    people.mark_right(db, event['id'], marks)
    return _then(event, "Noted: right as it is." if len(marks) == 1
                 else f"Noted: all {len(marks):,} are right as they are.")


# ── Making them ─────────────────────────────────────────────────────────────

@certificate_issue_bp.route('/events/<event_id>/progress.json')
@login_required
def progress(event_id):
    """The newest run, for the page that has just started one."""
    _event_or_abort(event_id, 'issue_certificates', 'edit_event')
    newest = next(iter(runs.for_event(db, event_id)), None)
    return jsonify(ok=True, run=dict(runs.progress(newest), id=newest['id']) if newest else None)


@certificate_issue_bp.route('/events/<event_id>/runs/<run_id>/go-on', methods=['POST'])
@_does('send')
def go_on(event, run_id):
    run = runs.get(db, run_id)
    if not run or run.get('event_id') != event['id']:
        abort(404)
    runs.go_on(db, run_id, _actor())
    return dict(said="Going on where it stopped.", run=run_id)


# ── Made certificates: one, some or all of the list ─────────────────────────

# ── At a chosen time, and reminders (UPG-822) ───────────────────────────────

PRACTICE = " This is a practice portal, so nothing goes out by itself here."


@certificate_issue_bp.route('/events/<event_id>/later', methods=['POST'])
@_does('send')
def send_later(event):
    at = later.plan(db, event, request.form.get('at', ''), request.form.get('which', ''), _actor(),
                    str(session.get('name') or ''))
    return f"Planned: the certificates go out on {at}.{PRACTICE if is_practice() else ''}"


@certificate_issue_bp.route('/events/<event_id>/later/cancel', methods=['POST'])
@_does('send')
def cancel_later(event):
    return "Cancelled. No certificates go out by themselves." if later.cancel(db, event, _actor()) \
        else "The plan is taken away."


@certificate_issue_bp.route('/events/<event_id>/remind', methods=['POST'])
@_does('send')
def remind(event):
    n = later.remind(db, event, _actor())
    return f"Sending a reminder to {_many(n, 'person', 'people')}."


@certificate_issue_bp.route('/events/<event_id>/remind/auto', methods=['POST'])
@_does('send')
def remind_by_itself(event):
    days = later.automatic(db, event, request.form.get('days', ''), _actor())
    if not days:
        return "Reminders by themselves are off."
    return (f"On: whoever hasn't opened theirs {days} days after the email gets a reminder."
            f"{PRACTICE if is_practice() else ''}")


def _chosen(event: dict) -> list:
    """The certificates ticked in the list, or all that its filters show."""
    if request.form.get('all'):
        rows = filtered(event['id'], request.form)
    else:
        numbers = set(request.form.getlist('number'))
        rows = [r for r in certs.list_rows(event['id']) if r['number'] in numbers]
    if not rows:
        raise certs.CertificateError("Choose at least one certificate first.")
    return rows


@certificate_issue_bp.route('/events/<event_id>/emails', methods=['POST'])
@_does('send')
def email_again(event):
    run = runs.send_again(db, event['id'], _actor(), [c['number'] for c in _chosen(event)])
    return dict(said=f"Sending {_many(run['total'], 'email')}. You can leave this page; it goes on by itself.",
                run=run['id'])


@certificate_issue_bp.route('/events/<event_id>/take-back', methods=['POST'])
@_does('send')
def take_back(event):
    import services_certificate_changes as changes
    valid = [c for c in _chosen(event) if c['status'] == 'valid']
    if not valid:
        raise certs.CertificateError("These certificates were taken back already.")
    for cert in valid:
        changes.revoke(db, cert['number'], _actor(), request.form.get('reason', ''))
    them = 'it' if len(valid) == 1 else 'them'
    return f"{_many(len(valid), 'certificate')} taken back. Anybody who checks {them} sees that."


@certificate_issue_bp.route('/events/<event_id>/correct', methods=['POST'])
@_does('send')
def correct(event):
    cert = people.correct_issued(db, event['id'], request.form.get('number', ''), request.form.get('name', ''),
                                 request.form.get('email', ''), _actor())
    return f"Corrected: {cert['name']} ({cert['number']}, version {cert['version']})."


def _to_print(event: dict) -> list:
    """What the print file and the ZIP hold: the ticked ones, or the chosen kinds, in the chosen order."""
    numbers = [c['number'] for c in _chosen(event)] if request.form.get('all') or request.form.get('number') else []
    if not numbers and not request.form.getlist('kinds'):
        raise printing.PrintError("Choose at least one kind of certificate.")
    order = request.form.get('order', 'name')
    return printing.chosen(certs.for_event(event['id']), request.form.getlist('kinds'), numbers,
                           order if order in printing.ORDERS else 'name')


def _file(event: dict, made: tuple, action: str, suffix: str, mime: str):
    from routes_spoc import _export_name
    file, count = made
    log_action(db, action, f"{_actor()}: {count} certificates of event {event['id']}")
    answer = send_file(file, mimetype=mime, as_attachment=True, download_name=_export_name(event, suffix))
    answer.headers['Cache-Control'] = 'private, no-store'
    return answer


@certificate_issue_bp.route('/events/<event_id>/print', methods=['POST'])
@_does('send')
def print_file(event):
    """One PDF with a page for every certificate."""
    made = printing.print_file(_to_print(event), 2 if request.form.get('per_sheet') == '2' else 1,
                               f"Certificates: {event.get('title') or 'Event'}", bool(request.form.get('leave_out')))
    return _file(event, made, 'CERT_PRINT_FILE', 'Certificates_to_print.pdf', 'application/pdf')


@certificate_issue_bp.route('/events/<event_id>/zip', methods=['POST'])
@_does('send')
def zip_file(event):
    """One PDF for every certificate, and a list of them."""
    made = printing.zip_file(_to_print(event), bool(request.form.get('leave_out')))
    return _file(event, made, 'CERT_ZIP', 'Certificates.zip', 'application/zip')
