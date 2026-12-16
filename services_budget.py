"""Event budget ledger (UPG-504).

Each event keeps three kinds of lines in `event_budget_items`:
  budget   what the organiser planned to spend, by category
  expense  what was actually spent, with the bill or receipt number
  income   money that came in: sponsors, grants, other income

summary() gives budget against actual per category and the balance. Ticket
money is read from paid registrations, so the organiser doesn't type it twice.
"""
from __future__ import annotations

import datetime
import uuid

KINDS = ('budget', 'expense', 'income')
CATEGORIES = ('Venue', 'Food', 'Prizes', 'Printing', 'Travel', 'Guests', 'Equipment', 'Marketing', 'Other')
INCOME_SOURCES = ('Sponsor', 'Grant', 'Department', 'Other')
PAID = ('paid', 'confirmed', 'success', 'completed', 'captured')


def _money(v):
    try:
        n = round(float(str(v).replace(',', '').strip()), 2)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def add_item(db, event_id, kind, category, label, amount, note='', bill_no='', actor=''):
    if kind not in KINDS:
        raise ValueError('Pick budget, expense or income.')
    amt = _money(amount)
    if amt is None or amt == 0:
        raise ValueError('Enter an amount above zero.')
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


def get_item(db, item_id):
    d = db.collection('event_budget_items').document(item_id).get()
    return dict(d.to_dict() or {}, id=d.id) if d.exists else None


def delete_item(db, item_id):
    db.collection('event_budget_items').document(item_id).delete()


def ticket_income(db, event_id):
    total = 0.0
    for d in db.collection('registrations').where('event_id', '==', event_id).stream():
        r = d.to_dict() or {}
        status = str(r.get('payment_status') or '').lower()
        if status.startswith('paid') or status in PAID:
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
            'missing_bills': sum(1 for r in rows if r.get('kind') == 'expense' and not r.get('bill_no'))}
