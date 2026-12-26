"""
tests/test_refused_pages.py — UPG-653: a page someone may not open answers
with a portal page that says so and has a way back, not the browser's bare text.
"""
import datetime

import pytest
from tests.test_integration_flow import _create_event, _login, _unique, _user


@pytest.fixture
def two(real_app):
    app, db = real_app
    owner, other = (f"{_unique('refused')}@test.local" for _ in range(2))
    for email in (owner, other):
        _user(db, email, 'ClubSPOC', name='Refused SPOC')
    client = _login(app, owner, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=20)).isoformat()
    title = _unique('Hidden plan')
    event_id = _create_event(client, db, title, day)
    yield {'app': app, 'event': event_id, 'title': title, 'other': _login(app, other, 'ClubSPOC')}
    db.collection('events').document(event_id).delete()
    for email in (owner, other):
        db.collection('users').document(email).delete()


def test_a_page_of_someone_elses_event_says_so_in_the_portals_look(two):
    resp = two['other'].get(f"/tournament/{two['event']}")
    page = resp.get_data(as_text=True)
    assert resp.status_code == 403
    assert '<h1>You can&#39;t open this page</h1>' in page and 'ask its SPOC to add you' in page
    assert 'Portal home' in page and 'Go back' in page and '/static/' in page   # styled, with a way back
    assert two['title'] not in page                                             # and it names nothing


def test_a_wrong_method_and_a_script_get_their_own_answers(two):
    wrong = two['app'].test_client().delete('/events')
    assert wrong.status_code == 405 and 'That address opens from a button' in wrong.get_data(as_text=True)
    assert 'GET' in wrong.headers['Allow']
    script = two['other'].get(f"/tournament/{two['event']}", headers={'Accept': 'application/json'})
    assert script.status_code == 403 and script.get_json()['error'] == 'forbidden'
    assert two['title'] not in script.get_data(as_text=True)


def test_every_refused_answer_has_its_page(two):
    from werkzeug.exceptions import default_exceptions
    app = two['app']
    import app as module
    for code, (heading, _) in module.REFUSED.items():
        with app.test_request_context('/anything'):
            resp = app.make_response(app.handle_user_exception(default_exceptions[code]()))
        assert resp.status_code == code and heading.replace("'", '&#39;') in resp.get_data(as_text=True)
