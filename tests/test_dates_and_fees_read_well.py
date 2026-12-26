"""
tests/test_dates_and_fees_read_well.py — UPG-647: a date reads "22 Dec 2026"
and a fee "₹300" wherever people read them, never the stored form.
"""
import os
import re

from services_payment_state import rupees
from tests.test_event_creation import _create, _event_id, _form, spoc  # noqa: F401
from tests.test_integration_flow import _login, _unique, _user
from tests.test_upi import _start, _upi_event, mail, real_mode  # noqa: F401

TEMPLATES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'templates')
DATE = re.compile(r"(\.date\b|\bend_date\b|get\('(end_)?date'|\bdeadline\b|valid_until|reg_opens|start_datetime|event_date|\brange\.(start|end)\b|\w+_at\b)")
READ = re.compile(r"\|\s*(day|nice_date|match_when|tojson)\b|\b(show|local|local_clock)\(|strftime|\brs\.key\b|_t\(|^'Scheduled'")


def _places():
    for folder, _, files in os.walk(TEMPLATES):
        for name in sorted(f for f in files if f.endswith('.html')):
            path = os.path.join(folder, name)
            with open(path, encoding='utf-8') as f:
                text = f.read()
            plain = re.sub(r'\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}', lambda m: ' ' * len(m.group(0)), text, flags=re.S)
            for m in re.finditer(r'\{\{-?\s*(.*?)\s*-?\}\}', text, re.S):
                before = plain[:m.start()]
                # an input's value, <time datetime>, a script: read by the browser, not by people
                machine = before.rfind('<') > before.rfind('>') or before.rfind('<script') > before.rfind('</script')
                yield f'{os.path.relpath(path, TEMPLATES)}:{text.count(chr(10), 0, m.start()) + 1}', m, text, machine


def test_no_page_prints_a_stored_date_or_a_raw_amount():
    seen, raw = 0, []
    for where, m, text, machine in _places():
        if DATE.search(m.group(1)) and not machine:
            seen += 1
            if not READ.search(m.group(1)):
                raw.append((where, m.group(0)))
        if text[max(0, m.start() - 2):m.start()].strip().endswith('₹') or "'₹'" in m.group(1):
            raw.append((where, m.group(0)))
    assert seen > 60 and raw == []


def test_no_message_carries_a_stored_date():
    root, seen, raw = os.path.dirname(TEMPLATES), 0, []
    files = [f for f in os.listdir(root) if re.match(r'(utils|routes|services)_\w+\.py$', f)]
    for name in files + [f'tasks/{f}' for f in os.listdir(os.path.join(root, 'tasks')) if f.endswith('.py')]:
        with open(os.path.join(root, name), encoding='utf-8') as f:
            for n, text in enumerate(f, 1):
                for m in re.finditer(r'(\bDate:\*? ?|\bdate: |📅 |🗓 | is on )\{([^}]*)', text):
                    seen += 1
                    if 'day_text(' not in m.group(2) and 'date_str' not in m.group(2):   # made by day_text above
                        raw.append((name, n, m.group(0)))
    assert seen >= 12 and raw == []


def test_an_amount_is_written_one_way():
    assert [rupees(x) for x in (300.0, '300', 1234.5, 150000, 12345678)] == [
        '₹300', '₹300', '₹1,234.50', '₹1,50,000', '₹1,23,45,678']
    assert [rupees(x) for x in (0, None, '', -500, 'Free')] == ['₹0', '₹0', '₹0', '-₹500', 'Free']


def test_the_event_the_form_the_checkout_and_the_ticket(spoc):  # noqa: F811
    db, app = spoc['db'], spoc['app']
    event_id = _event_id(_create(spoc['client'], _form('workshop', _unique('Paid Workshop'), reg_fee='300')))
    ref = db.collection('events').document(event_id)
    ref.update({'date': '2031-12-22', 'end_date': '2031-12-22', 'reg_deadline': '2031-12-20', 'status': 'registration_open',
                'visibility': 'public', 'entry_fee': 300.0, 'fees': {'regular': 300.0}})
    student = f"{_unique('payer')}@test.edu"
    _user(db, student, 'Student', name='Pay Er')
    client = _login(app, student, 'Student')
    form = client.get(f'/forms/register/{event_id}').get_data(as_text=True)
    reg_id = _unique('REG')
    db.collection('registrations').document(reg_id).set({
        'event_id': event_id, 'event_title': 'Paid Workshop', 'lead_email': student, 'lead_name': 'Pay Er', 'status': 'Confirmed',
        'payment_status': 'Paid (UPI)', 'amount_paid': 300.0, 'registered_at': '2031-12-01 10:00:00'})
    reg_id = next(r.id for r in db.collection('registrations').where('event_id', '==', event_id).stream())
    try:
        ticket = client.get(f'/ticket/{reg_id}').get_data(as_text=True)
        event = client.get(f'/event/{event_id}').get_data(as_text=True)
        for path, page in (('event', event), ('form', form), ('ticket', ticket)):
            words = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', page, flags=re.S)
            words = re.sub(r'<[^>]+>', ' ', words)
            assert '22 Dec 2031' in words, (path, re.sub(r'\s+', ' ', words)[:900])
            assert '₹300' in words and '300.0' not in words and '2031-12-22' not in words, path
    finally:
        db.collection('registrations').document(reg_id).delete()
        ref.delete()
        db.collection('users').document(student).delete()


def test_the_checkout_page(real_app, real_mode, mail):  # noqa: F811
    app, db = real_app
    event_id = _upi_event(app, db, fee=250)
    db.collection('events').document(event_id).update({'date': '2031-12-22'})
    page = _start(app, event_id).get(f'/payment/checkout/{event_id}').get_data(as_text=True)
    assert '>22 Dec 2031<' in page and '₹250<' in page and '₹250.0' not in page
