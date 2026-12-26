"""services_transcript.py — a verified co-curricular transcript (UPG-179).

One PDF per student (all years, or one academic year): the events they
attended, attended volunteer shifts, hours and points from the participation
ledger (`services_ledger.ledger_for`, the same figures as the ledger page) and
their valid certificates with numbers. Only verified records go in:
attendance marked Present, shifts the organiser marked attended, issued
certificates that are still valid. Nothing is self-reported.

Each download is recorded (`transcripts`, by its number) with the totals it
printed and a digest of its contents, so `/transcript/verify/<number>` shows
the same totals; any other number is "not found".
"""
import datetime
import hashlib
import io
import json
import secrets

TRANSCRIPTS = 'transcripts'
ADMIN_ROLES = ('SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin')


def _year_of(day_text):
    try:
        import services_naac
        return services_naac.academic_year(datetime.date.fromisoformat(str(day_text)[:10]))
    except (ValueError, TypeError):
        return ''


def contents(db, email, year=''):
    """What the transcript lists, from verified records only."""
    from services_ledger import ledger_for
    import services_certificates as certs
    email = (email or '').strip().lower()
    ledger = ledger_for(db, email)
    events = [e for e in ledger['entries'] if e['is_present']]
    shifts = [v for v in ledger['volunteer_shifts']]
    certificates = []
    for c in certs.for_person([email]):
        if c.get('status') != 'valid':
            continue
        data = c.get('data') or {}
        certificates.append({'number': c['number'], 'type': certs.TYPES.get(c['cert_type'], {}).get('title', 'Certificate'),
                             'event_title': data.get('event_title') or 'Event', 'event_id': str(c.get('event_id') or ''),
                             'issued': str(c.get('issued_at') or '')[:10]})
    if year:
        events = [e for e in events if _year_of(e['date']) == year]
        shifts = [v for v in shifts if _year_of(v.get('date') or v.get('start')) == year]
        certificates = [c for c in certificates if _year_of(c['issued']) == year]
        hours = sum(float(e['hours_earned']) for e in events) + sum(float(v['hours']) for v in shifts)
        points = sum(float(e['points_earned']) for e in events)
    else:
        hours, points = ledger['total_hours'], ledger['total_points']
    rows = [{'title': e['event_title'], 'date': str(e['date'])[:10], 'category': e['category'], 'role': 'Participant',
             'hours': float(e['hours_earned']), 'points': float(e['points_earned'])} for e in events]
    rows += [{'title': v.get('event_title') or 'Event', 'date': str(v.get('date') or v.get('start') or '')[:10],
              'category': 'Volunteering', 'role': f"Volunteer ({v.get('role') or 'shift'})",
              'hours': float(v.get('hours') or 0), 'points': 0.0} for v in shifts]
    rows.sort(key=lambda r: r['date'])
    return {'email': email, 'year': year or 'All years', 'rows': rows, 'certificates': certificates,
            'totals': {'events': len(events), 'shifts': len(shifts), 'hours': round(float(hours), 2),
                       'points': round(float(points), 2), 'certificates': len(certificates)}}


def _digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def issue(db, email, name='', year=''):
    """Record a transcript and return it (number, contents, digest)."""
    body = contents(db, email, year)
    body['name'] = name or email
    number = 'TR-' + secrets.token_hex(5).upper()
    record = {'number': number, 'email': body['email'], 'name': body['name'], 'year': body['year'],
              'totals': body['totals'], 'body': body, 'digest': _digest(body),
              'issued_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    db.collection(TRANSCRIPTS).document(number).set(record)
    return record


def get(db, number):
    number = str(number or '').strip().upper()
    if not number.startswith('TR-') or len(number) != 13:
        return None
    doc = db.collection(TRANSCRIPTS).document(number).get()
    if not doc.exists:
        return None
    record = doc.to_dict() or {}
    if record.get('digest') != _digest(record.get('body') or {}):
        return None            # changed after it was issued: not a transcript we stand behind
    return record


def may_download(record, user) -> bool:
    user = user or {}
    return (user.get('role') in ADMIN_ROLES
            or str(user.get('user_id') or '').strip().lower() == str((record or {}).get('email') or '').lower())


def verify_url(number):
    from utils_email import _base_url
    return f"{_base_url().rstrip('/')}/transcript/verify/{number}"


def pdf(record) -> bytes:
    """The transcript as a PDF, with a QR code to its verification page."""
    import qrcode
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    body, totals = record['body'], record['totals']
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=14 * mm, title=f"Co-curricular transcript {record['number']}")
    styles = getSampleStyleSheet()
    url = verify_url(record['number'])
    qr = io.BytesIO()
    qrcode.make(url).save(qr, format='PNG')
    qr.seek(0)
    story = [Paragraph('Sapthagiri NPS University', styles['Title']),
             Paragraph('Co-curricular transcript', styles['Heading2']),
             Paragraph(f"{escape(body['name'])} · {escape(body['email'])} · {escape(body['year'])}", styles['Normal']),
             Paragraph(f"Transcript number {record['number']}, issued {record['issued_at'][:10]}", styles['Normal']),
             Spacer(1, 4 * mm),
             Table([['Events attended', 'Volunteer shifts', 'Hours', 'Activity points', 'Certificates'],
                    [totals['events'], totals['shifts'], f"{totals['hours']:g}", f"{totals['points']:g}",
                     totals['certificates']]],
                   style=TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
                                     ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eef2f7'))])),
             Spacer(1, 5 * mm), Paragraph('Activities', styles['Heading3'])]
    rows = [['Date', 'Activity', 'Role', 'Hours', 'Points']] + [
        [r['date'], Paragraph(escape(r['title']), styles['Normal']), r['role'], f"{r['hours']:g}", f"{r['points']:g}"]
        for r in body['rows']] or [['', 'None yet', '', '', '']]
    story.append(Table(rows, colWidths=[24 * mm, 80 * mm, 36 * mm, 18 * mm, 18 * mm], repeatRows=1,
                       style=TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
                                         ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eef2f7')),
                                         ('VALIGN', (0, 0), (-1, -1), 'TOP')])))
    story += [Spacer(1, 5 * mm), Paragraph('Certificates', styles['Heading3'])]
    certs = [['Number', 'Certificate', 'Event', 'Issued']] + [
        [c['number'], c['type'], Paragraph(escape(c['event_title']), styles['Normal']), c['issued']]
        for c in body['certificates']]
    if len(certs) == 1:
        certs.append(['', 'None yet', '', ''])
    story.append(Table(certs, colWidths=[34 * mm, 40 * mm, 76 * mm, 26 * mm], repeatRows=1,
                       style=TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
                                         ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eef2f7'))])))
    story += [Spacer(1, 6 * mm), Image(qr, width=28 * mm, height=28 * mm),
              Paragraph(f'Check this transcript at {escape(url)}', styles['Normal']),
              Paragraph('Only verified records are listed: attendance marked present, volunteer shifts the '
                        'organiser confirmed, and certificates that are still valid.', styles['Italic'])]
    doc.build(story)
    return out.getvalue()


def years_for(db, email):
    """Academic years the student has any verified activity in, newest first."""
    body = contents(db, email)
    found = {_year_of(r['date']) for r in body['rows']} | {_year_of(c['issued']) for c in body['certificates']}
    return sorted((y for y in found if y), reverse=True)
