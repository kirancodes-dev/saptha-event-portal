"""
tests/test_whats_new_and_past_events.py — UPG-731: on "What's new" the two newest
versions are open and the older ones fold, so the page isn't 34 phone screens
long. UPG-732: on a student's past events every button says what it opens.
"""
import re

import services_releases
from tests.test_integration_flow import _login, _unique, _user


def _words(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()


def test_the_two_newest_versions_are_open_and_the_older_ones_fold(real_app, monkeypatch):
    app, _db = real_app
    made = [{'version': f'9.{n}', 'date': '2026-12-01', 'title': f'Title {n}', 'items': [],
             'notes': [f'v{n} change {i}' for i in range(1, count + 1)]}
            for n, count in ((4, 15), (3, 12), (2, 3), (1, 1))]
    monkeypatch.setattr(services_releases, 'releases', lambda: made)
    page = app.test_client().get('/whats-new').get_data(as_text=True)
    cards = dict(re.findall(r'<article[^>]*data-release="([^"]+)">(.*?)</article>', page, re.S))
    assert list(cards) == ['9.4', '9.3', '9.2', '9.1']
    for n, count in ((4, 15), (3, 12), (2, 3), (1, 1)):                      # nothing is left out, and nothing twice
        assert [cards[f'9.{n}'].count(f'<li>v{n} change {i}</li>') for i in range(1, count + 1)] == [1] * count
    first = cards['9.4']
    assert first.index('v4 change 12<') < first.index('<details') < first.index('v4 change 13<')
    assert '3 more changes in this version' in _words(first)
    assert '<details' not in cards['9.3']
    for v, title in (('9.2', 'Title 2'), ('9.1', 'Title 1')):
        assert re.search(r'^\s*<details(?![^>]* open)', cards[v])
        summary = _words(re.search(r'<summary.*?</summary>', cards[v], re.S)[0])
        assert summary == f'Version {v} 1 Dec 2026 {title}'


def test_every_button_on_a_past_event_has_words(real_app):
    app, db = real_app
    email, event_id = f"{_unique('past')}@test.edu", _unique('PAST')
    _user(db, email, 'Student')
    db.collection('events').document(event_id).set({
        'title': 'Hack Night', 'date': '2026-02-01', 'status': 'completed', 'results_published': True,
        'category': 'Technical', 'is_hackathon': True, 'event_type': 'hackathon'})
    reg_id = f"REG-{_unique('p').upper()}"
    db.collection('registrations').document(reg_id).set({
        'event_id': event_id, 'event_title': 'Hack Night', 'lead_email': email, 'lead_name': 'Asha',
        'status': 'Confirmed', 'attendance': 'Present', 'event_date': '2026-02-01'})
    try:
        page = _login(app, email, 'Student').get('/participant/dashboard').get_data(as_text=True)
        card = page[page.index('class="past-card">'):]
        card = card[:card.index('</div>\n          </div>')]
        links = re.findall(r'<a [^>]*aria-label="([^"]+)"[^>]*>(.*?)</a>', card, re.S)
        assert links
        for label, inside in links:
            assert _words(inside) and _words(inside) in label, (label, inside)       # said and heard the same
        assert 'Ticket' in [_words(inside) for _, inside in links]
    finally:
        db.collection('events').document(event_id).delete()
        db.collection('registrations').document(reg_id).delete()
        db.collection('users').document(email).delete()
