"""UPG-852: what still got in a newcomer's way after the first round. A paid
event nobody could pay, a confirmation without the ticket, a form builder made
for a wide screen, pages the dark theme left unreadable, and no page to ask for
help on."""
import re
import types

import pytest

from tests.headless import until
from tests.test_integration_flow import PASSWORD, _create_event, _login, _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

PHONE = {'width': 375, 'height': 812}


@pytest.fixture
def site(real_app):
    app, db = real_app
    s = types.SimpleNamespace(app=app, db=db, spoc=f"{_unique('roundtwo')}@test.edu")
    _user(db, s.spoc, 'ClubSPOC', name='Leela Nair')
    s.client = _login(app, s.spoc, 'ClubSPOC')

    def event(date='2031-06-01', team=False, fee=0, **fields):
        event_id = _create_event(s.client, db, _unique('Round two'), date, fee=fee, team=team)
        if fields:
            db.collection('events').document(event_id).update(fields)
        return event_id

    def student(name='Asha Rao'):
        email = f"{_unique('student')}@test.edu"
        _user(db, email, 'Student', name=name)
        return email, _login(app, email, 'Student')
    s.event, s.student = event, student
    s.ev = lambda event_id: db.collection('events').document(event_id).get().to_dict()
    return s


@pytest.fixture(scope='module')
def browser():
    from tests.headless import chromium
    p, browser = chromium()
    yield browser
    browser.close()
    p.stop()


@pytest.fixture
def screen(site, browser):
    """`screen(email, role)`: a page signed in as them, on a phone unless told otherwise."""
    from tests.headless import live_server
    opened = []
    with live_server(site.app) as server:
        def open_(email=None, role='Student', size=PHONE, dark=False):
            context = browser.new_context(viewport=size, reduced_motion='reduce')
            opened.append(context)
            _routes(context, server.url)
            context.add_init_script("localStorage.setItem('spoc-dashboard-tour-completed', 'true');"
                                    + ("localStorage.setItem('ds-theme', 'dark');" if dark else ''))
            page = context.new_page()
            page.set_default_timeout(8000)
            page.asked, page.errors = [], []
            page.on('pageerror', lambda e: page.errors.append(str(e)))
            page.home = server.url
            if email:
                _login_in_browser(page, server.url, email, role)
            return page
        yield open_
        for context in opened:
            context.close()


def _html(client, path):
    answer = client.get(path)
    assert answer.status_code == 200, (path, answer.status_code, answer.headers.get('Location'))
    return answer.get_data(as_text=True).replace('&#39;', "'").replace('&#34;', '"')


def _part(html, mark):
    """The element carrying this data- mark, up to its closing tag."""
    found = re.search(rf'<(\w+)[^>]*\b{mark}\b.*?</\1>', html, re.S)
    return found.group(0) if found else ''


# ── A fee nobody can pay ─────────────────────────────────────────────────────

ORGANISER = {'name': 'Music Club', 'email': 'music@test.edu', 'phone': '+91 80 1234 5678'}


def _pending(client, event_id, email):
    with client.session_transaction() as s:
        s['pending_reg_data'] = {'event_id': event_id, 'lead_email': email, 'lead_name': 'Asha Rao', 'members': []}


def test_a_fee_nobody_can_pay_is_said_first_with_whom_to_ask(site):
    event = site.event(fee=200, organizer=ORGANISER)
    email, student = site.student()
    form = _html(student, f'/forms/register/{event}')
    said = _part(form, 'data-no-way-to-pay')
    assert "can't be paid here yet" in said and 'mailto:music@test.edu' in said and 'tel:+918012345678' in said
    assert form.index('data-no-way-to-pay') < form.index('<fieldset class="reg-section')
    _pending(student, event, email)
    checkout = _html(student, f'/payment/checkout/{event}')
    assert 'mailto:music@test.edu' in _part(checkout, 'data-no-way-to-pay')
    assert re.search(r'id="rzp-section" class="d-none"', checkout)                       # no button that only refuses


def test_with_a_upi_id_nothing_is_said_and_they_can_pay(site):
    event = site.event(fee=200, organizer=ORGANISER, upi={'vpa': 'club@oksbi', 'payee': 'Club'})
    email, student = site.student()
    assert 'data-no-way-to-pay' not in _html(student, f'/forms/register/{event}')
    _pending(student, event, email)
    checkout = _html(student, f'/payment/checkout/{event}')
    assert 'data-no-way-to-pay' not in checkout and 'club@oksbi' in checkout
    assert 'data-no-way-to-pay' not in _html(student, f'/forms/register/{site.event()}')   # a free event


def test_the_organiser_hears_that_nobody_can_pay_and_where_to_mend_it(site):
    event = site.event(fee=200)
    mend = f'/payment/upi/settings/{event}'
    assert mend in _part(_html(site.client, f'/spoc/event/{event}/review'), 'data-no-way-to-pay')
    from services_event_steps import next_steps
    for stage in ('draft', 'open'):
        steps = next_steps(event, site.ev(event), stage)
        assert ('Choose how people pay', mend) in [step[:2] for step in steps], stage
        assert next_steps(event, dict(site.ev(event), upi={'vpa': 'club@oksbi'}), stage) == [
            step for step in steps if step[1] != mend]
    assert site.client.get(mend).status_code == 200


def test_a_practice_payment_says_so_before_it_is_pressed(site, monkeypatch):
    monkeypatch.setenv('PAYMENT_SIMULATION', '1')
    event = site.event(fee=200)
    email, student = site.student()
    _pending(student, event, email)
    checkout = _html(student, f'/payment/checkout/{event}')
    assert 'takes no money' in _part(checkout, 'data-test-payment')
    assert 'Razorpay payment window' not in checkout and 'data-no-way-to-pay' not in checkout


def test_the_demo_can_show_a_payment(tmp_path):
    import demo
    env = demo.settings(str(tmp_path), 5001)
    assert env['PAYMENT_SIMULATION'] == 'true' and env['FLASK_ENV'] != 'production'
