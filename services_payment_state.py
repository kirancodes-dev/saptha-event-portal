"""
services_payment_state.py — whether a registration is paid: one rule (UPG-642).

The portal writes "Paid", "Paid (UPI)", "Paid (Simulation)", and older records
hold "paid", "completed" and "Paid (Stripe)". "UPI paid, being verified" is the
student's word, not yet checked, so it isn't paid.
"""


def status(reg) -> str:
    """The payment state as written, small letters; takes a registration or the state itself."""
    if isinstance(reg, dict):
        reg = reg.get('payment_status') or reg.get('paymentStatus')
    return str(getattr(reg, 'value', reg) or '').strip().lower()


def is_paid(reg) -> bool:
    now = status(reg)
    return now == 'completed' or now.startswith('paid')


def has_payment(reg) -> bool:
    """Money was sent or returned for it, so its record must be kept."""
    return is_paid(reg) or status(reg).startswith(('refund', 'upi paid'))


def label(reg) -> str:
    """The state in words: 'Paid (UPI)', 'Pending', 'Free'."""
    raw = reg.get('payment_status') or reg.get('paymentStatus') if isinstance(reg, dict) else reg
    text = str(getattr(raw, 'value', raw) or '').strip()
    if text.lower() == 'completed':
        return 'Paid'
    return (text[:1].upper() + text[1:]) if text else 'Free'
