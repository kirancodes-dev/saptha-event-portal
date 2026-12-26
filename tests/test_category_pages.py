"""tests/test_category_pages.py — UPG-606: /cultural and /sports list their
category's events, soonest first, with each event's public pages; the home page
links them."""
import datetime

from tests.test_integration_flow import _create_event, _login, _unique, _user


def test_cultural_and_sports_pages_list_their_own_events(real_app):
    flask_app, db = real_app
    owner = f"{_unique('spoc')}@test.edu"
    _user(db, owner, 'ClubSPOC')
    c = _login(flask_app, owner, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    dance = _create_event(c, db, _unique('Dance Off'), day, team=False)
    vb = _create_event(c, db, _unique('Volley Cup'), day, team=True)
    code = _create_event(c, db, _unique('Code Rush'), day, team=False)
    db.collection('events').document(dance).update({'event_type': 'cultural_competition', 'status': 'registration_open'})
    db.collection('events').document(vb).update({'event_type': 'sports_tournament', 'sport': 'Volleyball',
                                                 'status': 'registration_open',
                                                 'tournament': {'matches': [{'id': 'm1'}]}})
    db.collection('events').document(code).update({'event_type': 'coding_contest', 'status': 'registration_open'})
    titles = {e: db.collection('events').document(e).get().to_dict()['title'] for e in (dance, vb, code)}
    anon = flask_app.test_client()

    cultural = anon.get('/cultural')
    assert cultural.status_code == 200
    html = cultural.get_data(as_text=True)
    assert titles[dance] in html and titles[vb] not in html and titles[code] not in html

    sports = anon.get('/sports')
    assert sports.status_code == 200
    html = sports.get_data(as_text=True)
    assert titles[vb] in html and titles[dance] not in html and f'/tournament/fixtures/{vb}' in html

    home = anon.get('/').get_data(as_text=True)
    assert 'href="/cultural"' in home and 'href="/sports"' in home
