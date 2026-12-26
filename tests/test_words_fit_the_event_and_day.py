"""
tests/test_words_fit_the_event_and_day.py — UPG-713 on the real database layer.

Seven small places said something that wasn't true of the event or the day: the
event page's "Event is live or completed" on day one, Key dates with the first
day only, a QR "1 day before the event" on the day itself, laboratories on a
singing contest's ticket, a "Schedule & Timetable Optimizer", "Close
registration" for a fest nobody registers for, and a judge's "No teams assigned
yet" with nothing to do about it.
"""
import re

import pytest

import services_registration_state as registration_state
from tests import headless
from tests.test_event_creation import _create, _event_id, _fest, _form, spoc  # noqa: F401
from tests.test_event_creation import _day as day
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_spoc_one_screen import _panel


def _said(n):
    return registration_state.day_text(day(n))


def _singing(s, first, last, **fields):
    """A singing contest from day `first` to day `last`, open for registration."""
    event_id = _event_id(_create(s['client'], _form('cultural_competition', _unique('Solo Singing'), **{
        'date': day(10), 'end_date': day(11),
        'detail_cultural_competition__discipline': 'Music', 'detail_cultural_competition__performance_size': 'Solo',
        'participation_type': 'Individual', 'team_min': '1', 'team_max': '1'})))
    s['db'].collection('events').document(event_id).update(dict(_dates(first, last), **fields))
    return event_id


def _dates(first, last):
    return {'date': day(first), 'end_date': day(last), 'time': '00:00', 'status': 'registration_open',
            'reg_deadline': day(last), 'start_datetime': f'{day(first)}T00:00:00',
            'end_datetime': f'{day(last)}T23:59:00'}


def _public(s, event_id):
    resp = s['app'].test_client().get(f'/event/{event_id}')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def _words(html):
    return ' '.join(re.sub(r'<[^>]+>', ' ', html).split())


# ── 1 and 2: the event page ──────────────────────────────────────────────────

def test_the_event_page_says_whether_it_is_on_today_goes_on_or_is_over(spoc):  # noqa: F811
    s, pages = spoc, {}
    two_days = _singing(s, 0, 1)
    pages[f'The event is on until {_said(1)}'] = _public(s, two_days)
    pages['The event is on today'] = _public(s, _singing(s, 0, 0))
    s['db'].collection('events').document(two_days).update(_dates(-1, 0))              # its second day
    second_day = _public(s, two_days)
    s['db'].collection('events').document(two_days).update(_dates(-2, -1))
    pages['The event is over'] = _public(s, two_days)
    fest = _fest(s)
    s['db'].collection('events').document(fest).update(_dates(-1, 1))
    pages[f'The fest is on until {_said(1)}'] = _public(s, fest)

    play, browser = headless.chromium()
    try:
        page = browser.new_page()
        page.route('**/*', headless._serve_static)
        for words, html in list(pages.items()) + [('The event is on today', second_day)]:
            page.set_content(html, wait_until='domcontentloaded')
            page.wait_for_function("() => !document.querySelector('#cd-inner').innerText.includes('--')")
            assert page.inner_text('#cd-inner').strip() == words
    finally:
        browser.close()
        play.stop()


def test_key_dates_give_every_day(spoc):  # noqa: F811
    s = spoc

    def key_date(event_id):
        return re.search(r'<div class="tl-label">(Event dates?)</div>\s*<div class="tl-val">([^<]*)</div>(.*?)</div>\s*</div>',
                         _public(s, event_id), re.S).groups()
    label, days, _ = key_date(_singing(s, 3, 4))
    assert (label, days) == ('Event dates', f'{_said(3)} – {_said(4)}')
    label, days, _ = key_date(_singing(s, 0, 0))
    assert (label, days) == ('Event date', _said(0))
    fest = _fest(s)
    s['db'].collection('events').document(fest).update(dict(_dates(5, 7), time=''))
    label, days, rest = key_date(fest)
    assert (label, days) == ('Event dates', f'{_said(5)} – {_said(7)}')
    assert 'Time to be announced' not in rest                     # each event in a fest has its own time


@pytest.mark.parametrize('status, words', [('completed', 'The event is over'), ('cancelled', 'The event is cancelled')])
def test_an_event_ended_early_or_called_off_is_not_on(status, words):
    assert registration_state.started_words({'date': day(0), 'end_date': day(1), 'status': status}) == words
    registration_state.started_words({'date': '', 'end_date': day(1)})        # no first day: still an answer


# ── 3: after registering ─────────────────────────────────────────────────────

@pytest.mark.parametrize('first, last, ready', [(0, 0, True), (-1, 0, True), (1, 2, True), (5, 6, False)],
                         ids=['on its day', 'second day', 'the day before', 'days away'])
def test_the_confirmation_says_where_the_qr_ticket_is(spoc, first, last, ready):  # noqa: F811
    s = spoc
    event_id = _singing(s, first, last)
    client = s['app'].test_client()
    resp = client.post(f'/forms/submit/{event_id}', data={
        'privacy_consent': 'yes', 'full_name': 'Lena Lead', 'email': f"{_unique('lead')}@test.edu",
        'phone': '9876543210', 'usn': '1SN22CS300',
        'performance_title': 'Vande Mataram', 'art_subgenre': 'Classical Music / Vocal'})
    with client.session_transaction() as sess:
        assert resp.headers.get('Location') == '/registration/confirmed', sess.get('_flashes')
    said = _words(client.get('/registration/confirmed').get_data(as_text=True))
    assert ('QR entry ticket is ready in your dashboard' in said) is ready
    assert ('1 day before the event' in said) is not ready


# ── 4: the ticket ────────────────────────────────────────────────────────────

def test_a_singing_contests_ticket_has_no_laboratories(spoc):  # noqa: F811
    s = spoc
    event_id, lead, reg_id = _singing(s, 0, 1), f"{_unique('lead')}@test.edu", _unique('REG')
    _user(s['db'], lead, 'Student')
    s['db'].collection('registrations').document(reg_id).set({
        'event_id': event_id, 'lead_name': 'Lena Lead', 'lead_email': lead, 'status': 'Confirmed'})
    page = _login(s['app'], lead, 'Student').get(f'/ticket/{reg_id}').get_data(as_text=True)
    back = page[page.index('data-ticket-guidelines'):]
    back = back[:back.index('</ul>')]
    assert 'college ID card' in back and 'laborator' not in page.lower()


# ── 5 and 6: the organiser's pages ───────────────────────────────────────────

def test_the_clash_page_is_called_what_it_does(spoc):  # noqa: F811
    s = spoc
    for event_id in (_singing(s, 0, 1), _fest(s)):
        html = s['client'].get(f'/spoc/schedule/optimize/{event_id}').get_data(as_text=True)
        assert re.search(r'<h1[^>]*>\s*Timetable check\s*</h1>', html) and 'Timetable Optimizer' not in html


def test_an_open_fest_is_not_offered_close_registration(spoc):  # noqa: F811
    s = spoc
    fest, quiz = _fest(s), _create_event(s['client'], s['db'], _unique('Quiz'), day(5), team=False)
    for event_id in (fest, quiz):
        s['db'].collection('events').document(event_id).update({'status': 'registration_open'})
    html = s['client'].get('/spoc/dashboard').get_data(as_text=True)

    def moves(event_id):
        return re.findall(r'name="target_state" value="(\w+)"', _panel(html, event_id))
    assert 'registration_closed' not in moves(fest) and 'in_progress' in moves(fest)
    assert 'Close registration' not in _panel(html, fest)
    assert 'registration_closed' in moves(quiz) and 'Close registration' in _panel(html, quiz)
    s['db'].collection('events').document(fest).update({'status': 'published'})
    html = s['client'].get('/spoc/dashboard').get_data(as_text=True)
    assert 'registration_open' in moves(fest)                      # its way on stays


# ── 7: a judge with nobody to mark ───────────────────────────────────────────

def test_a_judge_with_nobody_to_mark_is_told_what_to_do(spoc):  # noqa: F811
    s, judge = spoc, f"{_unique('judge')}@test.edu"
    _user(s['db'], judge, 'Judge')
    staff = {'staff': [{'name': 'Jay', 'email': judge, 'role': 'Judge'}],
             'organizer': {'name': 'Asha Rao', 'email': 'asha@test.edu', 'phone': ''}}
    later, today = _singing(s, 3, 4, **staff), _singing(s, 0, 1, **staff)
    client = _login(s['app'], judge, 'Judge')

    def pages(event_id):
        cards = client.get('/judge/dashboard').get_data(as_text=True)
        title = s['db'].collection('events').document(event_id).get().to_dict()['title']
        card = cards[cards.index(title):]
        page = client.get(f'/judge/event/{event_id}').get_data(as_text=True)
        empty = page[page.index('data-judge-teams-empty'):]
        return _words(card[:card.index('</article>')]), _words(empty[:empty.index('</div>')])

    for said in pages(later):
        assert f'Check-in opens on {_said(3)}' in said and 'Ask ' not in said
    for said in pages(today):
        assert 'Ask Asha Rao to check them in and give them to you' in said
    assert 'assigned yet' not in pages(today)[1]
    s['db'].collection('events').document(today).update({'open_hall_mode': True, 'organizer': {}})
    for said in pages(today):                                      # every judge marks everyone
        assert 'Ask the organiser to check them in.' in said and 'give' not in said
