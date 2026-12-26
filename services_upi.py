"""
services_upi.py — UPI payments without a payment gateway (UPG-533).

The organiser enters the club's UPI ID once. At checkout the app builds the
UPI payment link and its QR code for the exact fee (upi://pay?pa=…&am=…), so
any UPI app (GPay, PhonePe, Paytm, BHIM…) pays it. The participant then types
the UTR (the 12-digit UPI reference their app shows). Their seat is held as
pending_payment until the payment is verified; a UTR alone never confirms a
seat outside demo mode.

How a payment is verified is pluggable (`VERIFIERS`):
  - format and uniqueness, always: 12 digits, never used before (any event);
  - statement: the organiser uploads the bank statement (CSV) and every UTR in
    it with the right amount is verified at once; the file is read, not kept;
  - manual: the organiser checked their bank app and marks it, audit-logged;
  - api: a bank or gateway API, later. BankApiVerifier is the place for it;
    set UPI_VERIFIER=api once one is written;
  - demo: outside production with PAYMENT_SIMULATION=true, a submitted UTR
    is verified at once, so the whole flow can be shown without a bank.

The UTR is stored encrypted (services_crypto) with a keyed lookup hash for the
uniqueness check; payers' details stay on the registration.
"""
import csv
import datetime
import io
import os
import re
from typing import Dict, List, Optional
from urllib.parse import quote

import services_crypto as crypto
from services_payment_state import rupees

COLLECTION = 'upi_payments'
VPA = re.compile(r'^[A-Za-z0-9.\-_]{2,256}@[A-Za-z][A-Za-z0-9.\-]{1,64}$')
UTR = re.compile(r'^\d{12}$')
SUBMITTED, VERIFIED, REJECTED = 'submitted', 'verified', 'rejected'


class UpiError(ValueError):
    pass


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


# ── The organiser's UPI ID ──────────────────────────────────────────────────

def settings(event: dict) -> Optional[dict]:
    """{'vpa', 'payee'} when the event takes UPI, else None."""
    upi = (event or {}).get('upi') or {}
    vpa = str(upi.get('vpa') or '').strip()
    return {'vpa': vpa, 'payee': str(upi.get('payee') or '').strip()} if VPA.match(vpa) else None


def clean_settings(vpa: str, payee: str) -> dict:
    vpa = str(vpa or '').strip()
    if vpa and not VPA.match(vpa):
        raise UpiError("A UPI ID looks like clubname@okaxis: letters or numbers, then @, then the bank's handle.")
    return {'vpa': vpa, 'payee': re.sub(r'\s+', ' ', str(payee or '')).strip()[:60]}


# ── The payment link and its QR ─────────────────────────────────────────────

def pay_link(vpa: str, payee: str, amount_inr: float, note: str) -> str:
    """The upi:// link every UPI app opens, for this exact amount."""
    params = [('pa', vpa), ('pn', payee or 'SapthaEvent'), ('am', f'{float(amount_inr):.2f}'),
              ('cu', 'INR'), ('tn', note[:50])]
    return 'upi://pay?' + '&'.join(f'{k}={quote(str(v), safe="@.")}' for k, v in params)


def qr_png(link: str) -> bytes:
    import qrcode
    img = qrcode.make(link, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


# ── Verifiers ──────────────────────────────────────────────────────────────

def check_utr(db, utr: str) -> str:
    """The UTR cleaned, or UpiError: not 12 digits, or already used."""
    utr = re.sub(r'\s+', '', str(utr or ''))
    if not UTR.match(utr):
        raise UpiError("The UTR is the 12-digit number your UPI app shows under the payment "
                       "(also called UPI reference or transaction ID).")
    digest = crypto.lookup_hash(utr, 'utr')
    for doc in db.collection(COLLECTION).where('utr_hash', '==', digest).limit(3).stream():
        if (doc.to_dict() or {}).get('status') != REJECTED:
            raise UpiError("This UTR was already used for a payment. Check the number, "
                           "or ask the organiser if you paid twice.")
    return utr


class BankApiVerifier:
    """A bank or gateway API that confirms a UTR and its amount. Not connected
    yet: write `verify` (return True, False, or None for "can't tell yet") and
    set UPI_VERIFIER=api."""
    name = 'api'

    def verify(self, utr: str, amount_inr: float, vpa: str) -> Optional[bool]:
        return None


def demo_mode() -> bool:
    from services_payments import simulation_enabled
    return simulation_enabled()


def verifier_name() -> str:
    if demo_mode():
        return 'demo'
    return (os.environ.get('UPI_VERIFIER') or 'manual').strip().lower()


# ── Submitting and deciding ─────────────────────────────────────────────────

def submit(db, event_id: str, reg_id: str, email: str, amount_inr: float, utr: str, vpa: str) -> dict:
    """Record the participant's UTR for a held registration. Returns the record."""
    utr = check_utr(db, utr)
    record = {'event_id': event_id, 'reg_id': reg_id, 'email': str(email or '').lower(),
              'amount_inr': round(float(amount_inr), 2), 'vpa': vpa,
              'utr_enc': crypto.encrypt(utr), 'utr_hash': crypto.lookup_hash(utr, 'utr'),
              'utr_last4': utr[-4:], 'status': SUBMITTED, 'submitted_at': _now(),
              'verifier': verifier_name()}
    _, ref = db.collection(COLLECTION).add(record)
    record['id'] = ref.id
    if record['verifier'] == 'api':
        answer = BankApiVerifier().verify(utr, record['amount_inr'], vpa)
        if answer is not None:
            record = decide(db, record['id'], VERIFIED if answer else REJECTED, 'bank API', 'api')
    elif record['verifier'] == 'demo':
        record = decide(db, record['id'], VERIFIED, 'demo mode', 'demo')
    return record


def decide(db, payment_id: str, status: str, actor: str, method: str, reason: str = '') -> dict:
    """Mark a submitted payment verified or rejected. Verifying confirms the seat."""
    if status not in (VERIFIED, REJECTED):
        raise UpiError("A payment is verified or rejected.")
    ref = db.collection(COLLECTION).document(payment_id)
    doc = ref.get()
    if not doc.exists:
        raise UpiError("That payment isn't on record.")
    record = dict(doc.to_dict() or {}, id=payment_id)
    if record.get('status') != SUBMITTED:
        return record
    changes = {'status': status, 'decided_at': _now(), 'decided_by': actor, 'method': method,
               'reason': str(reason or '')[:200]}
    ref.update(changes)
    record.update(changes)
    from utils import log_action
    log_action(db, 'UPI_PAYMENT_' + status.upper(),
               f"{actor}: registration {record.get('reg_id')} for event {record.get('event_id')}, "
               f"₹{record.get('amount_inr')}, UTR ending {record.get('utr_last4')} ({method})")
    if status == VERIFIED:
        _confirm(db, record)
    else:
        _release(db, record)
    return record


def _confirm(db, record: dict) -> None:
    """The held seat becomes a paid, confirmed registration (ticket and emails)."""
    from routes_payment import _complete_registration
    doc = db.collection('registrations').document(record['reg_id']).get()
    if not doc.exists:
        return
    reg = dict(doc.to_dict() or {})
    reg['reg_id'] = reg.get('reg_id') or record['reg_id']
    _complete_registration(record['event_id'], reg, payment_status='Paid (UPI)',
                           amount_paid=record['amount_inr'],
                           razorpay_payment_id=f"UPI-{record['utr_last4']}")


def _release(db, record: dict) -> None:
    """A rejected UTR: the registration stays held so they can pay again; it
    is marked, and the payer is told by email with the link to pay again."""
    db.collection('registrations').document(record['reg_id']).update(
        {'payment_status': 'UPI payment not found — pay again'})
    try:
        import utils_email
        event = db.collection('events').document(record['event_id']).get().to_dict() or {}
        title = event.get('title', 'the event')
        reason = f" The organiser's note: {record['reason']}" if record.get('reason') else ''
        utils_email.send_email_notification(
            record.get('email', ''), f"We couldn't find your payment for {title}",
            f"The organiser couldn't find a UPI payment with the UTR ending {record.get('utr_last4')} "
            f"for {rupees(record.get('amount_inr'))}.{reason} Your seat is still held. If you paid, reply to the "
            f"organiser with a screenshot of the payment; if not, pay here: "
            f"{utils_email._base_url()}/payment/pay/{record['reg_id']}", event_name=title)
    except Exception:   # the decision stands even if the email can't go
        pass


def for_event(db, event_id: str) -> List[dict]:
    rows = [dict(d.to_dict() or {}, id=d.id)
            for d in db.collection(COLLECTION).where('event_id', '==', event_id).stream()]
    for r in rows:
        r['utr'] = crypto.decrypt(r.get('utr_enc') or '')
    return sorted(rows, key=lambda r: r.get('submitted_at') or '', reverse=True)


# ── Bank statement matching ─────────────────────────────────────────────────

def _amounts(cells: List[str]) -> List[float]:
    out = []
    for cell in cells:
        text = cell.replace(',', '').replace('₹', '').replace('INR', '').strip()
        if re.fullmatch(r'\d+(\.\d{1,2})?', text):
            out.append(float(text))
    return out


def read_statement(data: bytes) -> Dict[str, List[float]]:
    """{utr: [amounts on that row]} from a bank statement CSV, whatever its
    columns: any 12-digit number in a row is taken as a UTR."""
    text = data.decode('utf-8-sig', errors='replace')
    found: Dict[str, List[float]] = {}
    for row in csv.reader(io.StringIO(text)):
        cells = [c.strip() for c in row]
        utrs = set(re.findall(r'(?<!\d)(\d{12})(?!\d)', ' '.join(cells)))
        if not utrs:
            continue
        amounts = [a for a in _amounts(cells) if a < 10_000_000]
        for utr in utrs:
            found.setdefault(utr, []).extend(amounts)
    return found


def match_statement(db, event_id: str, data: bytes, actor: str) -> dict:
    """Verify every submitted UTR the statement shows with the right amount.
    Returns counts: verified, wrong_amount (UTR there, amount not), not_found."""
    if len(data) > 5 * 1024 * 1024:
        raise UpiError("The statement must be 5 MB or smaller (CSV).")
    statement = read_statement(data)
    if not statement:
        raise UpiError("No UPI references (12-digit numbers) were found in that file. "
                       "Download the statement as CSV from your bank and try again.")
    counts = {'verified': 0, 'wrong_amount': 0, 'not_found': 0}
    for rec in for_event(db, event_id):
        if rec.get('status') != SUBMITTED:
            continue
        amounts = statement.get(rec['utr'])
        if amounts is None:
            counts['not_found'] += 1
        elif any(abs(a - float(rec.get('amount_inr') or 0)) < 0.01 for a in amounts):
            decide(db, rec['id'], VERIFIED, actor, 'statement')
            counts['verified'] += 1
        else:
            db.collection(COLLECTION).document(rec['id']).update({'flag': 'amount differs on the statement'})
            counts['wrong_amount'] += 1
    from utils import log_action
    log_action(db, 'UPI_STATEMENT_MATCHED', f"{actor}: event {event_id}: {counts}")
    return counts
