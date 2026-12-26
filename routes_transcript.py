"""routes_transcript.py — the verified co-curricular transcript (UPG-179).

/participant/transcript               what the transcript will list, with a year choice
/participant/transcript.pdf           issue a numbered transcript and download it
/transcript/<number>.pdf              download an issued one again (its owner or an admin)
/transcript/verify/<number>           public check: valid, with the printed totals, or not found
"""
from flask import Blueprint, Response, abort, render_template, request, session

from models import db
from utils import login_required, log_action
import services_transcript as tr

transcript_bp = Blueprint('transcript', __name__)


def _year():
    return str(request.values.get('year') or '').strip()[:9]


def _pdf_response(record):
    return Response(tr.pdf(record), mimetype='application/pdf', headers={
        'Content-Disposition': f"attachment; filename=transcript-{record['number']}.pdf",
        'Cache-Control': 'private, no-store'})


@transcript_bp.route('/participant/transcript')
@login_required
def preview():
    email = session.get('user_id')
    body = tr.contents(db, email, _year())
    return render_template('participant/transcript.html', body=body, year=_year(), years=tr.years_for(db, email))


@transcript_bp.route('/participant/transcript.pdf', methods=['GET', 'POST'])
@login_required
def download():
    email = session.get('user_id')
    record = tr.issue(db, email, session.get('name') or session.get('user_name') or '', _year())
    log_action(db, 'TRANSCRIPT_ISSUED', f"Transcript {record['number']} issued to {email}")
    return _pdf_response(record)


@transcript_bp.route('/transcript/<number>.pdf')
@login_required
def again(number):
    record = tr.get(db, number)
    if not record:
        abort(404)
    if not tr.may_download(record, session):
        abort(403)
    return _pdf_response(record)


@transcript_bp.route('/transcript/verify/<number>')
def verify(number):
    record = tr.get(db, number)
    if not record:
        return render_template('participant/transcript_verify.html', record=None, number=number[:20]), 404
    return render_template('participant/transcript_verify.html', record=record, number=record['number'])
