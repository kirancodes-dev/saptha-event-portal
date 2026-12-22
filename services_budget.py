"""Event budget ledger (UPG-504).

Each event keeps three kinds of lines in `event_budget_items`:
  budget   what the organiser planned to spend, by category
  expense  what was actually spent, with the bill or receipt number
  income   money that came in: sponsors, grants, other income

summary() gives budget against actual per category and the balance. Ticket
money is read from paid registrations, so the organiser doesn't type it twice.

An expense can carry the bill itself (UPG-511): a PDF, JPEG or PNG of at most
BILL_MB, stored privately (utils_storage.put_private) and served only to the
event's organiser, admins and whoever may approve the event.
"""
from __future__ import annotations

import datetime
import uuid

from services_payment_state import is_paid

KINDS = ('budget', 'expense', 'income')
CATEGORIES = ('Venue', 'Food', 'Prizes', 'Printing', 'Travel', 'Guests', 'Equipment', 'Marketing', 'Other')
INCOME_SOURCES = ('Sponsor', 'Grant', 'Department', 'Other')
PAID = ('paid', 'confirmed', 'success', 'completed', 'captured')
BILL_MB = 5
BILL_TYPES = {b'%PDF-': ('pdf', 'application/pdf'), b'\xff\xd8\xff': ('jpg', 'image/jpeg'),
              b'\x89PNG\r\n\x1a\n': ('png', 'image/png')}


class BillError(ValueError):
    pass


MAX_AMOUNT = 100_000_000   # ₹10 crore: above it is a typing slip, not an event line


def _money(v):
    """A rupee amount, or None: no negatives, no "inf" or "nan", nothing absurd."""
    import math
    try:
        n = round(float(str(v).replace(',', '').replace('₹', '').strip()), 2)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if math.isfinite(n) and 0 <= n <= MAX_AMOUNT else None


def add_item(db, event_id, kind, category, label, amount, note='', bill_no='', actor=''):
    if kind not in KINDS:
        raise ValueError('Pick budget, expense or income.')
    amt = _money(amount)
    if amt is None or amt == 0:
        raise ValueError('Enter an amount above zero and up to ₹10 crore, in rupees, e.g. 2500 or 2,500.50.')
    allowed = INCOME_SOURCES if kind == 'income' else CATEGORIES
    category = category if category in allowed else 'Other'
    label = (label or '').strip()[:120] or category
    iid = f"BUD-{uuid.uuid4().hex[:10].upper()}"
    item = {'id': iid, 'event_id': event_id, 'kind': kind, 'category': category, 'label': label,
            'amount': amt, 'note': (note or '').strip()[:500], 'bill_no': (bill_no or '').strip()[:120],
            'created_by': actor, 'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    db.collection('event_budget_items').document(iid).set(item)
    return item


def items(db, event_id):
    rows = [dict(d.to_dict() or {}, id=d.id)
            for d in db.collection('event_budget_items').where('event_id', '==', event_id).stream()]
    return sorted(rows, key=lambda r: (KINDS.index(r.get('kind')) if r.get('kind') in KINDS else 9,
                                       str(r.get('created_at') or '')))


def bill_kind(data):
    """(extension, content type) from the file's own first bytes, or None."""
    for magic, kind in BILL_TYPES.items():
        if data.startswith(magic):
            return kind
    return None


def attach_bill(db, item, data, filename='', actor=''):
    """Store the bill for an expense line and record it on the line."""
    import hashlib
    import secrets
    from utils_storage import put_private
    if (item or {}).get('kind') != 'expense':
        raise BillError('Bills go on expense lines.')
    if not data:
        raise BillError('Choose the bill file.')
    if len(data) > BILL_MB * 1024 * 1024:
        raise BillError(f'The bill is larger than {BILL_MB} MB. Scan it at a lower resolution, or as a PDF.')
    kind = bill_kind(data)
    if not kind:
        raise BillError('Upload the bill as a PDF, JPEG or PNG.')
    ext, ctype = kind
    key = f"budget-bills/{item['event_id']}/{item['id']}-{secrets.token_hex(6)}.{ext}"
    put_private(data, key, ctype)
    bill = {'key': key, 'type': ctype, 'ext': ext, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
            'name': (filename or f'bill.{ext}').rsplit('/', 1)[-1][:120], 'uploaded_by': actor,
            'uploaded_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    db.collection('event_budget_items').document(item['id']).update({'bill_file': bill})
    item['bill_file'] = bill
    return bill


def read_bill(item):
    from utils_storage import get_private
    bill = (item or {}).get('bill_file') or {}
    if not bill.get('key'):
        return None
    return get_private(bill['key'])


def get_item(db, item_id):
    d = db.collection('event_budget_items').document(item_id).get()
    return dict(d.to_dict() or {}, id=d.id) if d.exists else None


def delete_item(db, item_id):
    db.collection('event_budget_items').document(item_id).delete()


def ticket_income(db, event_id):
    total = 0.0
    for d in db.collection('registrations').where('event_id', '==', event_id).stream():
        r = d.to_dict() or {}
        if is_paid(r) or str(r.get('payment_status') or '').lower() in PAID:
            total += _money(r.get('amount_paid') or 0) or 0
    return round(total, 2)


def summary(db, event_id, rows=None):
    rows = items(db, event_id) if rows is None else rows
    cats = {}
    income = {}
    for r in rows:
        amt = _money(r.get('amount')) or 0
        if r.get('kind') == 'income':
            income[r.get('category') or 'Other'] = income.get(r.get('category') or 'Other', 0) + amt
            continue
        c = cats.setdefault(r.get('category') or 'Other', {'budget': 0.0, 'actual': 0.0})
        c['budget' if r.get('kind') == 'budget' else 'actual'] += amt
    for c in cats.values():
        c['left'] = round(c['budget'] - c['actual'], 2)
        c['over'] = c['actual'] > c['budget']
    tickets = ticket_income(db, event_id)
    budget = round(sum(c['budget'] for c in cats.values()), 2)
    actual = round(sum(c['actual'] for c in cats.values()), 2)
    money_in = round(sum(income.values()) + tickets, 2)
    return {'categories': dict(sorted(cats.items())), 'income': income, 'tickets': tickets,
            'budget': budget, 'actual': actual, 'money_in': money_in,
            'balance': round(money_in - actual, 2), 'over_budget': actual > budget > 0,
            'missing_bills': sum(1 for r in rows if r.get('kind') == 'expense'
                                 and not r.get('bill_no') and not r.get('bill_file'))}
