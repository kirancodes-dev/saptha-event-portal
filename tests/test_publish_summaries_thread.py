"""
tests/test_publish_summaries_thread.py — UPG-203 on the real database layer:
when results are published (coordinator route), the job that writes the AI
summaries runs with the app and the publisher's details, and the thread
raises nothing ("Working outside of application context" before the fix).
The event's owner SPOC publishes, through the coordinator route (a plain
EventCoordinator has no publish_results permission).
"""
import threading

import flask

import routes_ai_matching
from tests.test_integration_flow import _create_event, _login, _unique, _user


def test_publishing_results_runs_the_summary_job_with_the_app_and_the_publishers_details(real_app, monkeypatch):
    flask_app, db = real_app
    owner_email = f"{_unique('sumspoc')}@test.edu"
    _user(db, owner_email, 'ClubSPOC', name='Sam Spoc')
    owner = _login(flask_app, owner_email, 'ClubSPOC')
    event_id = _create_event(owner, db, _unique('Summary Event'), '2030-06-01', fee=0, team=False)
    db.collection('registrations').document(_unique('REG')).set({
        'event_id': event_id, 'lead_name': 'Lead One', 'lead_email': f"{_unique('lead')}@test.edu",
        'team_name': 'Team One', 'status': 'Confirmed', 'scores': {'judge@test.edu': {'total': 8}}})

    # Every thread the request starts is kept, to wait for it; an exception
    # raised in one is recorded instead of only printed
    started, errors, seen = [], [], []

    class _Kept(threading.Thread):
        def start(self):
            started.append(self)
            super().start()
    monkeypatch.setattr(threading, 'Thread', _Kept)
    monkeypatch.setattr(threading, 'excepthook', lambda args: errors.append(args.exc_value))

    def fake_generate_summaries(eid):
        seen.append({'event_id': eid, 'app': flask.current_app._get_current_object(),
                     'path': flask.request.path, 'session': dict(flask.session)})
        return flask.jsonify({'status': 'success', 'count': 0})
    monkeypatch.setattr(routes_ai_matching, 'generate_summaries', fake_generate_summaries)

    with owner.session_transaction() as sess:
        sess['name'], sess['category'] = 'Sam Spoc', 'Technical'
    resp = owner.post(f'/coordinator/publish_results/{event_id}')
    assert resp.status_code == 302
    assert db.collection('events').document(event_id).get().to_dict()['results_published'] is True

    assert started                                   # the summary job runs in a thread
    for t in started:
        t.join(timeout=30)
        assert not t.is_alive()
    assert errors == []
    assert len(seen) == 1
    job = seen[0]
    assert job['event_id'] == event_id and job['app'] is flask_app
    assert job['path'] == f'/ai/generate_summaries/{event_id}'
    assert {k: job['session'].get(k) for k in ('user_id', 'role', 'name', 'category')} == {
        'user_id': owner_email, 'role': 'ClubSPOC', 'name': 'Sam Spoc', 'category': 'Technical'}


def test_a_failing_summary_job_is_logged_and_raises_nothing_in_the_thread(real_app, monkeypatch, caplog):
    flask_app, db = real_app
    owner_email = f"{_unique('sumspoc')}@test.edu"
    _user(db, owner_email, 'ClubSPOC')
    owner = _login(flask_app, owner_email, 'ClubSPOC')
    event_id = _create_event(owner, db, _unique('Summary Event'), '2030-06-01', fee=0, team=False)

    started, errors = [], []

    class _Kept(threading.Thread):
        def start(self):
            started.append(self)
            super().start()
    monkeypatch.setattr(threading, 'Thread', _Kept)
    monkeypatch.setattr(threading, 'excepthook', lambda args: errors.append(args.exc_value))

    def broken(eid):
        raise RuntimeError('model unavailable')
    monkeypatch.setattr(routes_ai_matching, 'generate_summaries', broken)

    resp = owner.post(f'/coordinator/publish_results/{event_id}', data={'no_marks': 'yes'})   # nobody is marked (UPG-710)
    assert resp.status_code == 302
    assert started
    for t in started:
        t.join(timeout=30)
    assert errors == []
    assert any('Background summary generation failed' in r.getMessage() and event_id in r.getMessage()
               for r in caplog.records)
