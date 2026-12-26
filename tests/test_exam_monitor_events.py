"""
tests/test_exam_monitor_events.py — UPG-635: live updates tell nobody about
other events. The exam monitor is its event's alone, and the unused address
that sent out every announcement is gone.
"""
import json

import routes_exams
from tests.test_integration_flow import _login
from tests.test_student_staff import campus  # noqa: F401  (campus is a fixture)


def test_the_announcements_address_is_gone(campus):  # noqa: F811
    c = campus
    c['db'].collection('announcements').document('ann-private').set(
        {'event_id': c['mine'], 'message': 'Secret rehearsal', 'timestamp': '2099-01-01T00:00:00'})
    resp = c['app'].test_client().get('/live/announcements/stream')
    said = next(iter(resp.response), b'') if resp.is_streamed else resp.get_data()
    resp.close()
    c['db'].collection('announcements').document('ann-private').delete()
    assert resp.status_code == 404 and b'Secret rehearsal' not in said


def test_another_events_spoc_is_refused_the_monitor(campus):  # noqa: F811
    c = campus
    for address in (f"/spoc/proctor/{c['mine']}", f"/spoc/proctor/stream/{c['mine']}"):
        assert c['stranger'].get(address).status_code == 403
        assert c['stranger'].get(address.replace(c['mine'], 'no-such-event')).status_code in (302, 404)
        resp = c['owner'].get(address, buffered=False)
        assert resp.status_code == 200
        resp.close()
    assert not routes_exams._proctor_streams   # a closed monitor is forgotten


def test_the_owners_stream_has_only_their_events_warnings(campus, monkeypatch):  # noqa: F811
    c = campus
    monkeypatch.setattr(routes_exams._time, 'sleep', lambda s: None)
    resp = c['owner'].get(f"/spoc/proctor/stream/{c['mine']}", buffered=False)
    lines = iter(resp.response)
    assert b'CONNECTED' in next(lines)
    student = _login(c['app'], c['student'], 'Student')
    for event_id in (c['theirs'], c['mine']):
        c['reg'](event_id, c['student'])
        sent = student.post('/api/proctor/log_violation', json={'event_id': event_id, 'violation_type': 'TAB_SWITCH'})
        assert sent.status_code == 200, sent.get_data(as_text=True)
    warning = json.loads(next(lines).decode().split('data: ', 1)[1])
    assert str(routes_exams.to_uuid(warning['event_id'])) == str(routes_exams.to_uuid(c['mine']))
    rest = list(lines)   # to its end: it closes by itself, and says it is there meanwhile
    assert rest and all(line == b': still here\n\n' for line in rest)
    assert not routes_exams._proctor_streams
