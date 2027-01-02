"""routes_budget.py — event budgets (UPG-504).

/spoc/budgets                 the SPOC's events with budget, spent and balance
/budgets/<event_id>           one event's ledger (its SPOC or an admin)
/budgets/<event_id>/add       add a budget, expense or income line
/budgets/item/<id>/delete     remove a line
/budgets/item/<id>/bill       attach the bill file (POST) or download it (GET, UPG-511)
/admin/budgets                every event, with a CSV download
"""
import csv
import io

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, session

from models import db
from utils import login_required, role_required, log_action
import services_budget as sb

budget_bp = Blueprint('budget', __name__)

ADMIN_ROLES = ['SuperAdmin', 'Super Admin', 'UniversityAdmin', 'Admin']


def _event(event_id):
    from services_permission import can
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        abort(404)
    ev = dict(doc.to_dict() or {}, id=doc.id)
    if session.get('role') not in ADMIN_ROLES and not can(session, 'edit_event', ev, db=db):
        abort(403)
    return ev


def _may_see_bills(ev):
    """The organiser, admins and whoever may approve the event (UPG-511)."""
    from services_permission import can
    return (session.get('role') in ADMIN_ROLES or can(session, 'edit_event', ev, db=db)
            or can(session, 'approve_event', ev, db=db))


def _rows(events):
    out = []
    for ev in events:
        s = sb.summary(db, ev['id'])
        out.append({'ev': ev, 's': s})
    return sorted(out, key=lambda r: str(r['ev'].get('date') or ''), reverse=True)


@budget_bp.route('/spoc/budgets')
@login_required
@role_required('ClubSPOC')
def spoc_budgets():
    me = session.get('user_id')
    events = [dict(d.to_dict() or {}, id=d.id) for d in db.collection('events').where('spoc_id', '==', me).stream()]
    return render_template('budget/list.html', rows=_rows(events), admin=False)


@budget_bp.route('/admin/budgets')
@login_required
@role_required(ADMIN_ROLES)
def admin_budgets():
    events = [dict(d.to_dict() or {}, id=d.id) for d in db.collection('events').stream()]
    rows = _rows(events)
    if request.args.get('format') == 'csv':
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(['Event', 'Date', 'Budget', 'Spent', 'Money in', 'Balance', 'Expenses without a bill'])
        from services_export import safe_rows
        w.writerows(safe_rows([r['ev'].get('title'), r['ev'].get('date'), r['s']['budget'], r['s']['actual'],
                               r['s']['money_in'], r['s']['balance'], r['s']['missing_bills']] for r in rows))
        return Response(buf.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename=budgets.csv'})
    return render_template('budget/list.html', rows=rows, admin=True)


@budget_bp.route('/budgets/<event_id>')
@login_required
def event_budget(event_id):
    ev = _event(event_id)
    lines = sb.items(db, event_id)
    return render_template('budget/event.html', ev=ev, lines=lines, s=sb.summary(db, event_id, lines),
                           categories=sb.CATEGORIES, sources=sb.INCOME_SOURCES)


@budget_bp.route('/budgets/<event_id>/add', methods=['POST'])
@login_required
def add_line(event_id):
    _event(event_id)
    f = request.form
    try:
        upload = request.files.get('bill_file')
        data = upload.read(sb.BILL_MB * 1024 * 1024 + 1) if upload and upload.filename else b''
        if data and f.get('kind') != 'expense':
            raise ValueError('Bills go on expense lines.')
        if data and not sb.bill_kind(data):
            raise ValueError('Upload the bill as a PDF, JPEG or PNG.')
        if len(data) > sb.BILL_MB * 1024 * 1024:
            raise ValueError(f'The bill is larger than {sb.BILL_MB} MB. Scan it at a lower resolution, or as a PDF.')
        item = sb.add_item(db, event_id, f.get('kind'), f.get('category'), f.get('label'), f.get('amount'),
                           f.get('note'), f.get('bill_no'), actor=session.get('user_id') or '')
        if data:
            sb.attach_bill(db, item, data, upload.filename, actor=session.get('user_id') or '')
        log_action(db, 'BUDGET_LINE_ADDED', f"{session.get('user_id')} added {item['kind']} "
                                            f"{item['amount']} ({item['category']}) to {event_id}")
        flash('Added.', 'success')
    except ValueError as exc:
        flash(str(exc), 'warning')
    return redirect(f'/budgets/{event_id}')


@budget_bp.route('/budgets/item/<item_id>/delete', methods=['POST'])
@login_required
def delete_line(item_id):
    item = sb.get_item(db, item_id)
    if not item:
        abort(404)
    _event(item['event_id'])
    sb.delete_item(db, item_id)
    log_action(db, 'BUDGET_LINE_DELETED', f"{session.get('user_id')} removed {item['kind']} "
                                          f"{item['amount']} from {item['event_id']}")
    flash('Removed.', 'info')
    return redirect(f"/budgets/{item['event_id']}")


@budget_bp.route('/budgets/item/<item_id>/bill', methods=['POST'])
@login_required
def upload_bill(item_id):
    item = sb.get_item(db, item_id)
    if not item:
        abort(404)
    _event(item['event_id'])
    upload = request.files.get('bill_file')
    data = upload.read(sb.BILL_MB * 1024 * 1024 + 1) if upload and upload.filename else b''
    try:
        sb.attach_bill(db, item, data, upload.filename if upload else '', actor=session.get('user_id') or '')
        log_action(db, 'BUDGET_BILL_ADDED', f"{session.get('user_id')} attached a bill to {item_id}")
        flash('Bill attached.', 'success')
    except sb.BillError as exc:
        flash(str(exc), 'warning')
    return redirect(f"/budgets/{item['event_id']}")


@budget_bp.route('/budgets/item/<item_id>/bill')
@login_required
def download_bill(item_id):
    item = sb.get_item(db, item_id)
    if not item or not item.get('bill_file'):
        abort(404)
    doc = db.collection('events').document(item['event_id']).get()
    if not doc.exists:
        abort(404)
    if not _may_see_bills(dict(doc.to_dict() or {}, id=doc.id)):
        abort(403)
    from utils_storage import StorageError
    try:
        data = sb.read_bill(item)
    except StorageError:
        abort(404)
    bill = item['bill_file']
    return Response(data, mimetype=bill.get('type') or 'application/octet-stream', headers={
        'Content-Disposition': f"attachment; filename=bill-{item_id}.{bill.get('ext') or 'bin'}",
        'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, no-store'})
