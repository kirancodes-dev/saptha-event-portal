"""
tests/test_payment_state.py — UPG-642: whether someone has paid is decided in
one place, so "Paid (UPI)" is paid on every page, list, count and door, and
"UPI paid, being verified" is not.
"""
import re
from pathlib import Path

import pytest

import services_payment_state as state
from tests.test_student_staff import campus  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parent.parent
PAID = ('Paid', 'paid', 'Paid (UPI)', 'Paid (Simulation)', 'Paid (Stripe)', 'completed')
NOT_PAID = ('Pending', 'unpaid', 'UPI paid, being verified', 'UPI payment not found — pay again',
            'Refunded', 'Refund failed', 'Free', '', None)


def test_one_rule_says_who_has_paid():
    for word in PAID:
        assert state.is_paid(word) and state.is_paid({'payment_status': word}) and state.has_payment(word), word
        assert state.is_paid({'paymentStatus': word}), word
    for word in NOT_PAID:
        assert not state.is_paid(word) and not state.is_paid({'payment_status': word}), word
    # money sent or returned: the record is kept
    assert state.has_payment('Refunded') and state.has_payment('UPI paid, being verified')
    assert not state.has_payment('Pending') and not state.has_payment('Free')
    assert [state.label(w) for w in ('completed', 'paid', 'Paid (UPI)', 'refunded', '', None)] \
        == ['Paid', 'Paid', 'Paid (UPI)', 'Refunded', 'Free', 'Free']


def test_no_other_code_decides_it_by_the_word():
    """A new page that compares with 'Paid' would miss 'Paid (UPI)' again."""
    own = re.compile(r"""(==|!=|\bin)\s*\(?\s*['"]paid['"]|startswith\(\(?['"]paid""", re.I)
    found = []
    for path in [*ROOT.glob('*.py'), *ROOT.glob('tasks/*.py'), *ROOT.glob('templates/**/*.html')]:
        if path.name == 'services_payment_state.py':
            continue
        for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            if own.search(line) and re.search(r'payment_?status|pay_stat|\bps\b', line, re.I):
                found.append(f'{path.relative_to(ROOT)}:{n}: {line.strip()[:120]}')
    assert not found, found


@pytest.fixture
def fee_event(campus):  # noqa: F811
    c = campus
    c['db'].collection('events').document(c['joined']).update(
        {'entry_fee': 250, 'fees': {'regular': 250}, 'fee': 250, 'status': 'in_progress'})
    return c


def _pay(c, word, **extra):
    c['db'].collection('registrations').document(c['ticket']).update(
        dict({'payment_status': word, 'amount_paid': 250, 'fee': 250, 'attendance': 'Pending'}, **extra))


def _student(c):
    from tests.test_integration_flow import _login
    return _login(c['app'], c['student'], 'Student')


def test_the_ticket_and_the_dashboard_say_it_as_it_is(fee_event):
    c = fee_event
    student = _student(c)

    def pages():
        ticket = student.get(f"/ticket/{c['ticket']}", follow_redirects=True).get_data(as_text=True)
        box = re.search(r'<div class="label">Payment</div>\s*<div class="value">\s*(.*?)\s*</div>', ticket, re.S)
        home = student.get('/participant/dashboard').get_data(as_text=True)
        badges = re.findall(r'<span class="se-badge (se-badge--\w+)">([^<]*)</span>', home)
        return box.group(1), badges
    for word, shown in (('Paid (UPI)', 'Paid (UPI)'), ('paid', 'Paid')):
        _pay(c, word)
        said, badges = pages()
        assert said == '₹250 Paid' or said == '₹250.0 Paid', (word, said)
        assert ('se-badge--success', shown) in badges, (word, badges)
    for word in ('UPI paid, being verified', 'Refunded', 'Pending'):
        _pay(c, word)
        said, badges = pages()
        assert said == word and not [b for b in badges if b == ('se-badge--success', word)], (word, said)


def test_the_organisers_list_and_reports_count_them(fee_event):
    c = fee_event
    from services_registration_filters import apply
    other = c['reg'](c['joined'], c['person']('Student', 'Bela Waiting'), 'Bela Waiting',
                     payment_status='UPI paid, being verified', fee=250)
    _pay(c, 'Paid (UPI)')
    row = c['db'].collection('registrations').document
    asha, bela = row(c['ticket']).get().to_dict(), row(other).get().to_dict()


    def listed(pay):
        return [r['lead_name'] for r in apply([asha, bela], {'pay': pay}, {}, lambda r: None, lambda r: False)]
    assert listed('paid') == ['Asha Student'] and listed('unpaid') == ['Bela Waiting']
    import services_budget
    assert services_budget.ticket_income(c['db'], c['joined']) == 250


def test_the_door_lets_in_who_has_paid_and_no_one_else(fee_event):
    c = fee_event
    door = c['stranger']                       # the SPOC hosting this event

    def mark():
        return door.post('/coordinator/mark_attendance_granular',
                         json={'reg_id': c['ticket'], 'present_usns': ['1SN22CS007']}).get_json()
    for word in ('UPI paid, being verified', 'Pending', 'UPI payment not found — pay again'):
        _pay(c, word)
        assert mark()['message'] == 'PAYMENT PENDING!', word
        assert c['db'].collection('registrations').document(c['ticket']).get().to_dict()['attendance'] == 'Pending'
    _pay(c, 'Paid (UPI)')
    assert mark()['status'] == 'success'


def test_the_workflow_confirms_a_upi_payment():
    from services_workflow import WorkflowService
    held = {'fee': 250, 'payment_status': 'Paid (UPI)'}
    check = WorkflowService.can_transition_participant
    assert check('pending_payment', 'confirmed', held)[0], check('pending_payment', 'confirmed', held)
    ok, why = check('pending_payment', 'confirmed', dict(held, payment_status='UPI paid, being verified'))
    assert not ok and 'outstanding payment' in why


def test_the_steps_say_a_upi_payment_is_being_checked(fee_event):
    from services_event_steps import student_line
    ev = fee_event['db'].collection('events').document(fee_event['joined']).get().to_dict()

    def says(word):
        return student_line(ev, {'payment_status': word})[0]
    assert says('UPI paid, being verified')['note'] == 'The organiser is checking your payment.'
    assert says('UPI payment not found — pay again')['note'] == 'Waiting for your payment.'
    assert 'payment' not in says('Paid (UPI)')['note']


def test_a_registration_with_a_payment_is_not_deleted():
    from routes_coordinator import delete_refusal
    for word in (*PAID, 'Refunded', 'Refund failed', 'UPI paid, being verified'):
        assert 'has a payment' in delete_refusal('R1', {'payment_status': word}), word
    assert delete_refusal('R1', {'payment_status': 'Pending'}) == ''
