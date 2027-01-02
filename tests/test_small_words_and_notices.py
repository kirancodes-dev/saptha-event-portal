"""
tests/test_small_words_and_notices.py — on the real database layer:
UPG-735, the entry QR's messages name the day it opens and every day of the event;
UPG-736, a student's profile shows no score, only places;
UPG-737, a mark the organiser corrects is never rounded, and 0 is a mark;
UPG-738, a show's audience isn't asked about a performance, and its running
order is offered once it has performers;
UPG-739, an award given by hand says what it is for, and a second one can be given;
UPG-740, notices say only what there is: no results without places, no unnamed judge;
UPG-741, the scanner's labels can be read on its dark page.
"""
import datetime
import re

import pytest

import routes_coordinator
import services_certificates as certs
import services_event_tools
import services_hackathon_eval as ev
import services_registration_state as registration_state
import utils_email
import utils_whatsapp
from services_event_types import TYPES, apply_preset, suggested_questions
from tests.test_certificate_delivery import mail  # noqa: F401  (fixture)
from tests.test_certificate_issuing import _flash, site  # noqa: F401  (fixture)
from tests.test_integration_flow import _login, _unique, _user
from tests.test_marks_and_totals import _text
from tests.test_publish_without_marks import event  # noqa: F401  (fixture: a running event with two entries)
from tests.test_push_notifications import _sub, pushes  # noqa: F401  (fixture)
from tests.test_running_statuses import run  # noqa: F401  (fixture)
from tests.test_show_performers import evening  # noqa: F401  (fixture)
from tests.test_event_creation import spoc  # noqa: F401  (fixture)
from tests.test_ticket_every_day import _dates, _day, team  # noqa: F401  (fixture)

TODAY = datetime.date(2026, 12, 23)


# ── UPG-735: the entry QR's messages ─────────────────────────────────────────

@pytest.mark.parametrize('first, last, key, opens, days', [
    ('2026-12-28', '2026-12-30', 'before', '27 Dec 2026', '28 Dec 2026 to 30 Dec 2026'),
    ('2026-12-24', '', 'open', '23 Dec 2026', '24 Dec 2026'),
    ('2026-12-21', '2026-12-23', 'open', '20 Dec 2026', '21 Dec 2026 to 23 Dec 2026'),
    ('2026-12-20', '2026-12-22', 'over', '19 Dec 2026', '20 Dec 2026 to 22 Dec 2026'),
    ('', '', 'open', '', '')], ids=['days away', 'tomorrow', 'last day', 'over', 'no date'])
def test_the_note_about_an_entry_qr(monkeypatch, first, last, key, opens, days):
    monkeypatch.setattr(registration_state, 'today', lambda: TODAY)
    assert registration_state.ticket_note({'date': first, 'end_date': last}) == {'key': key, 'opens': opens, 'days': days}


def _ticket_words(t):
    return (_text(t['lead_client'].get(f"/ticket/{t['reg_id']}")),
            _text(t['lead_client'].get('/participant/dashboard')))


def test_a_locked_ticket_names_the_day_it_opens(team):  # noqa: F811
    _dates(team, 5, 7)
    opens = registration_state.ticket_note({'date': _day(5)})['opens']
    ticket, dashboard = _ticket_words(team)
    assert f'opens here 1 day before the event , on {opens}' in ticket or f'opens here 1 day before the event, on {opens}' in ticket
    assert f'QR opens {opens}' in dashboard


def test_a_ticket_after_the_event_says_it_is_over(team):  # noqa: F811
    _dates(team, -3, -1)
    ticket, _ = _ticket_words(team)
    assert 'The event is over' in ticket and '1 day before the event' not in ticket


@pytest.mark.parametrize('first, last, said, not_said', [
    (0, 1, 'ready now', '1 day before'), (5, 6, '1 day before the event', 'ready now')], ids=['on now', 'days away'])
def test_the_confirmation_email_says_when_the_qr_comes(monkeypatch, first, last, said, not_said):
    sent = []
    monkeypatch.setattr(utils_email, '_send', lambda to, subject, html, *a, **k: sent.append(html) or True)
    note = registration_state.ticket_note({'date': _day(first), 'end_date': _day(last)})
    utils_email.send_registration_confirmed_email('a@test.edu', 'Asha', 'Quiz', event_date=_day(first), ticket=note)
    words = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', sent[0]))
    assert said in words and not_said not in words and note['days'] in words
    # a caller with only the first day still gets a true sentence
    utils_email.send_registration_confirmed_email('a@test.edu', 'Asha', 'Quiz', event_date=_day(first))
    assert said in re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', sent[1]))


def test_the_confirmation_page_shows_every_day_of_the_event(real_app):
    app, _db = real_app
    note = registration_state.ticket_note({'date': _day(5), 'end_date': _day(7)})
    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess['reg_confirmed'] = {'reg_id': 'R1', 'event_title': 'Hack', 'event_date': _day(5), 'venue': 'Hall',
                                     'is_new_user': False, 'user_email': 'a@test.edu', 'login_email': '', 'ticket': note}
        page = _text(client.get('/registration/confirmed'))
    assert note['days'] in page and f"({note['opens']})" in page


# ── UPG-736: the profile ─────────────────────────────────────────────────────

def test_a_students_profile_shows_places_and_no_score(event):  # noqa: F811
    db, email = event['db'], f"{_unique('prof87')}@test.edu"       # an 87 in the address is no score (UPG-820)
    _user(db, email, 'Student')
    reg = next(d.id for d in db.collection('registrations').where('event_id', '==', event['id']).stream())
    ref = db.collection('registrations').document(reg)
    ref.update({'lead_email': email, 'scores': {'j@test.edu': {'total': 87.5, 'raw_total': 87.5}}})
    client = _login(event['app'], email, 'Student')
    page = _text(client.get('/profile/'))                    # still being judged
    assert '1 Attended' in page and 'Best Rank' not in page
    for leak in ('Avg Score', 'High Scorer', '87'):
        assert leak not in page.replace(email, ''), leak
    ref.update({'final_rank': 2})                            # a place is set, the results aren't out (UPG-851)
    assert 'Best Rank' not in _text(client.get('/profile/'))
    db.collection('events').document(event['id']).update({'results_published': True})    # its place is out
    page = _text(client.get('/profile/'))
    assert '#2 Best Rank' in page and 'Podium Finish' in page and 'Score' not in page


# ── UPG-737: marks ───────────────────────────────────────────────────────────

def test_a_corrected_mark_is_never_rounded_without_a_word(event):  # noqa: F811
    db, eid = event['db'], event['id']
    event['mark'](0, 80)
    reg = next(d.id for d in db.collection('registrations').where('event_id', '==', eid).stream()
               if (d.to_dict() or {}).get('scores'))

    def change(score):
        return ev.set_judge_mark(db, eid, event['now'](), reg, 'j@test.edu', score, 'spoc')

    def stored():
        return db.collection('registrations').document(reg).get().to_dict()['scores']['j@test.edu']['raw_total']
    ok, said = change('8.25')
    assert not ok and 'one decimal' in said and stored() == 80
    assert change('8.5')[0] and stored() == 8.5
    assert not change('nan')[0] and stored() == 8.5


def test_a_mark_of_zero_counts_as_marked_on_the_round_panel(event):  # noqa: F811
    event['mark'](0, 0)
    event['mark'](1, 40)
    event['db'].collection('events').document(event['id']).update({'total_rounds': 2})
    page = event['client'].get(f"/spoc/round_panel/{event['id']}")
    html, words = page.get_data(as_text=True), _text(page)
    assert '2 active participants · 2 scored' in words and 'of 2 scored participants' in words
    assert re.search(r'const scores = \[40(\.0)?, 0(\.0)?\];', html)


# ── UPG-738: a show's audience ───────────────────────────────────────────────

def test_a_shows_audience_is_not_asked_about_a_performance():
    about = {'performance_title', 'art_subgenre', 'audio_track_link', 'tech_requirements'}
    asked = {f['id'] for f in apply_preset({}, TYPES['cultural_show'])}
    assert asked == {'full_name', 'email', 'phone', 'usn'}
    assert not about & {q['id'] for q in suggested_questions(TYPES['cultural_show'])}
    assert about <= {f['id'] for f in apply_preset({}, TYPES['cultural_competition'])}      # the performers still are


def test_the_running_order_is_offered_once_a_show_has_performers(evening):  # noqa: F811
    e = evening

    def offered(event_id):
        return any(p['label'] == 'Running order' for p in services_event_tools.public_pages(e['stored'](event_id)))
    old, regs = e['event']()                                  # an order made before UPG-692: only the audience
    acts = [{'id': r, 'name': 'Someone', 'slot': '18:00'} for r in regs]
    e['db'].collection('events').document(old).update({'stage': {'acts': acts}})
    assert not offered(old) and f'/cultural/lineup/{old}' not in e['public'](old)[f'/event/{old}']
    new, _ = e['event'](performers='Raga Trio\nKathak by Leela')
    e['coord'].post(f'/cultural/{new}/order', data={'by': 'registration', 'start': '18:00', 'minutes': '10'})
    if not (e['stored'](new).get('stage') or {}).get('acts'):
        import services_cultural as sc
        stage = sc.build(sc.typed_performers(e['stored'](new)), 'registration', date=_day(3), start='18:00', minutes=10)
        e['db'].collection('events').document(new).update({'stage': stage})
    assert offered(new)


# ── UPG-739: awards by hand ──────────────────────────────────────────────────

def test_a_second_award_for_something_else_is_its_own_certificate(site, mail):  # noqa: F811
    d = site
    eid = d['event']()
    d['reg'](eid, 'Mira Merit')
    person = next(p['person_key'] for p in certs.registered_people(d['db'], eid) if p['name'] == 'Mira Merit')

    def award(note, kind='special_mention'):
        d['owner'].post(f'/certificates/events/{eid}/award', data={'person': person, 'kind': kind, 'note': note})
        return _flash(d['owner'])

    def given():
        return sorted((c['data'] or {}).get('phrase') for c in certs.for_event(eid) if c['cert_type'] == 'special_mention')
    award('for the best costume in')
    assert given() == ['for the best costume in']
    assert 'issued to Mira Merit' in award('for the best voice in')
    assert given() == ['for the best costume in', 'for the best voice in']
    for again in ('for the best costume in', 'for the best voice in', '  for the  best voice in ', ''):
        assert 'already has this certificate' in award(again), again
    assert len(given()) == 2
    page = _text(d['owner'].get(f'/certificates/events/{eid}'))
    assert '(for the best costume in)' in page and '(for the best voice in)' in page
    assert 'no longer owed' not in page


# ── UPG-740: notices ─────────────────────────────────────────────────────────

def _subscribed(event):  # noqa: F811
    """The two entrants' browsers, signed up for push."""
    for doc in event['db'].collection('registrations').where('event_id', '==', event['id']).stream():
        email = doc.to_dict()['lead_email']
        _user(event['db'], email, 'Student')
        assert _login(event['app'], email, 'Student').post('/push/subscribe', json=_sub(email[:6])).status_code == 200


@pytest.mark.parametrize('marked', [False, True], ids=['nobody marked', 'marked'])
def test_results_are_announced_only_when_somebody_has_a_place(event, pushes, marked):  # noqa: F811
    _subscribed(event)
    if marked:
        event['mark'](0, 80)
    event['client'].post(f"/spoc/publish_results/{event['id']}", data={'no_marks': 'yes'})
    assert event['now']()['results_published'] is True
    told = [p for _, p in pushes if 'Results are out' in str(p)]
    assert len(told) == (2 if marked else 0)


def test_chess_players_are_sent_to_their_standings(event, pushes):  # noqa: F811
    _subscribed(event)
    event['db'].collection('events').document(event['id']).update({'chess': {'players': [{'id': 'p1', 'name': 'Asha'}]}})
    event['client'].post(f"/spoc/publish_results/{event['id']}", data={'no_marks': 'yes'})
    told = [str(p) for _, p in pushes if 'Results are out' in str(p)]
    assert len(told) == 2 and all(f"/chess/standings/{event['id']}" in p for p in told)


@pytest.mark.parametrize('judge', ['', 'Dr Rao'], ids=['no judge', 'a judge'])
def test_a_round_reminder_names_the_room_and_only_a_real_judge(event, monkeypatch, judge):  # noqa: F811
    db, eid = event['db'], event['id']
    for doc in db.collection('registrations').where('event_id', '==', eid).stream():
        db.collection('registrations').document(doc.id).update(
            {'assigned_room': 'Lab 3', 'assigned_judge_name': judge or None, 'lead_phone': '9876543210'})
    mails, texts = [], []
    monkeypatch.setattr(routes_coordinator, 'send_broadcast_email', lambda to, subject, body, *a, **k: mails.append(body))
    monkeypatch.setattr(utils_whatsapp, '_send', lambda phone, body, *a, **k: texts.append(body) or True)
    event['client'].post(f'/coordinator/trigger_reminders/{eid}')
    assert len(mails) == 2 and len(texts) == 2
    for body in mails + texts:
        assert 'Lab 3' in body and 'TBD' not in body and 'None' not in body and 'Report by' not in body
        assert ('Judge' in body) is bool(judge) and (not judge or judge in body)
    assert '*Room:* Lab 3' in texts[0] and 'round 1' in texts[0]


# ── UPG-741: the scanner's label ─────────────────────────────────────────────

def test_the_scanners_label_is_light_on_its_dark_page():
    html = open('templates/coordinator/scan.html').read()
    label = re.search(r'<label for="scanMode"[^>]*>', html).group(0)
    assert 'text-white' in label
