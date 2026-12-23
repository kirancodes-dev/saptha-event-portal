"""
tests/test_points_for_latecomers.py — UPG-751: someone checked in after the
event's points were given got none. Each entry now keeps whether it had its
points, so ending the event again, or marking a person present after the event,
gives them to those who have none, and to nobody twice.
"""
from tests.test_certificates import ended, mail  # noqa: F401  (fixtures)
from tests.test_end_event_once import _end, _event, _people


def _xp(d):
    return [p[0] for p in _people(d)]


def _arrive(d, who):
    d['db'].collection('registrations').document(d['people'][who][0]).update({'attendance': 'Present'})


def test_opening_the_event_again_gives_points_only_to_the_person_checked_in_since(ended):  # noqa: F811
    d = ended
    _end(d)
    assert _xp(d) == [600, 50, None]
    before = _people(d)
    d['owner'].post(f"/spoc/toggle_status/{d['event_id']}", data={'move': 'reopen'})
    _arrive(d, 'cy')
    page = _end(d).get_data(as_text=True)
    assert '1 person checked in since got theirs now' in page
    assert _people(d)[:2] == before[:2] and _people(d)[2][:2] == (50, 1)
    d['owner'].post(f"/spoc/toggle_status/{d['event_id']}", data={'move': 'reopen'})
    page = _end(d).get_data(as_text=True)                    # and again: nobody is left
    assert 'Points and badges were given the first time.' in page and _xp(d) == [600, 50, 50]


def test_someone_marked_present_after_the_event_gets_theirs_at_once(ended):  # noqa: F811
    d = ended
    _end(d)
    import datetime
    past = [(datetime.date.today() - datetime.timedelta(days=n)).isoformat() for n in (2, 1)]
    d['db'].collection('events').document(d['event_id']).update({'date': past[0], 'end_date': past[1]})
    url = f"/spoc/api/checkin/{d['event_id']}/{d['people']['cy'][0]}"
    assert d['owner'].post(url, json={'late': True}).get_json()['status'] == 'success'
    assert _xp(d) == [600, 50, 50]
    assert d['owner'].post(url, json={'late': True}).get_json()['status'] == 'already_in'
    assert _xp(d) == [600, 50, 50]


def test_marked_present_before_the_points_are_given_waits_for_them(ended):  # noqa: F811
    d = ended
    d['owner'].post(f"/spoc/publish_results/{d['event_id']}")               # finished, its points still to come
    assert not _event(d).get('points_by_person')
    import routes_spoc
    with d['app'].app_context():
        assert routes_spoc._points_for_latecomers(d['event_id']) == 0
    assert _xp(d) == [None] * 3


def test_an_event_ended_before_this_was_kept_gives_nobody_points_again(ended):  # noqa: F811
    d = ended
    _end(d)
    ref = d['db'].collection('events').document(d['event_id'])
    ref.update({'points_by_person': None, 'status': 'active'})
    for reg_id, _ in d['people'].values():
        d['db'].collection('registrations').document(reg_id).update({'points_given': None, 'attendance': 'Present'})
    people = _people(d)
    assert 'Points and badges were given the first time.' in _end(d).get_data(as_text=True) and _people(d) == people
