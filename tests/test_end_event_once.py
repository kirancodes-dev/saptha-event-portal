"""
tests/test_end_event_once.py — UPG-704: ending an event that is over gave
everyone their points again. Ending it a second time (an old tab, a double
click) now changes nothing and says so.
"""
from tests.test_certificates import ended, mail  # noqa: F401  (fixtures)


def _people(d):
    users = (d['db'].collection('users').document(email).get().to_dict() or {} for _, email in d['people'].values())
    return [(u.get('xp'), u.get('events_attended'), u.get('badges')) for u in users]


def _numbers(d):
    import services_certificates as certs
    return sorted(c['number'] for c in certs.for_event(d['event_id']))


def _event(d):
    return d['db'].collection('events').document(d['event_id']).get().to_dict()


def _end(d, template='1'):
    return d['owner'].post(f"/spoc/end_event/{d['event_id']}", data={'template_id': template}, follow_redirects=True)


def test_a_second_request_leaves_points_badges_and_certificates_as_they_were(ended):  # noqa: F811
    d = ended
    assert 'Event ended and achievements awarded.' in _end(d).get_data(as_text=True)
    people, numbers, event, mails = _people(d), _numbers(d), _event(d), len(d['mail'])
    assert people[0][0] == 600 and people[1][0] == 50 and people[2][0] is None and numbers
    again = _end(d, template='3').get_data(as_text=True)
    assert 'This event is over already, so nothing was changed.' in again and 'achievements awarded' not in again
    assert (_people(d), _numbers(d), _event(d), len(d['mail'])) == (people, numbers, event, mails)


def test_an_event_opened_again_by_mistake_can_be_ended_again_without_more_points(ended):  # noqa: F811
    d = ended
    _end(d)
    people = _people(d)
    d['owner'].post(f"/spoc/toggle_status/{d['event_id']}", data={'move': 'reopen'})
    assert _event(d)['status'] == 'active'
    page = _end(d).get_data(as_text=True)
    assert _event(d)['status'] == 'completed' and _people(d) == people
    assert 'Points and badges were given the first time.' in page


def test_two_requests_at_the_same_moment_give_the_points_once(ended, monkeypatch):  # noqa: F811
    """Both read the event before either has ended it."""
    import routes_spoc
    d, before = ended, _event(ended)
    monkeypatch.setattr(routes_spoc, '_event_or_abort', lambda event_id, permission: dict(before, id=event_id))
    _end(d)
    people = _people(d)
    _end(d)
    assert people[0][0] == 600 and _people(d) == people


# ── UPG-734: publishing the results marks the event finished, before anyone ended it ──

def _panel(d):
    page = d['owner'].get('/spoc/dashboard?status=all').get_data(as_text=True)
    start = page.index(f'id="detail-panel-{d["event_id"]}"')
    return page[start:page.index('<!-- /event-detail-panel -->', start)]


def _publish(d):
    return d['owner'].post(f"/spoc/publish_results/{d['event_id']}", follow_redirects=True).get_data(as_text=True)


def test_points_can_still_be_given_after_the_results_are_published(ended):  # noqa: F811
    d = ended
    assert 'data-points-due' not in _panel(d)
    said = _publish(d)
    assert 'Results have been published' in said and 'Give points and send certificates' in said
    assert _event(d)['status'] == 'completed' and [p[0] for p in _people(d)] == [None] * 3
    panel = _panel(d)
    assert 'data-points-due' in panel and 'End the event and send certificates' not in panel
    page = _end(d).get_data(as_text=True)
    assert 'Points and badges are given.' in page and 'over already' not in page
    assert [p[0] for p in _people(d)] == [600, 50, None] and _numbers(d)        # as ending it first gives
    assert 'data-points-due' not in _panel(d)
    people, numbers = _people(d), _numbers(d)
    assert 'nothing was changed' in _end(d).get_data(as_text=True)
    assert (_people(d), _numbers(d)) == (people, numbers)


def test_the_same_after_mark_as_finished_and_after_the_certificates_are_marked_done(ended):  # noqa: F811
    d = ended
    d['owner'].post(f"/spoc/toggle_status/{d['event_id']}", data={'move': 'finish'})
    assert 'data-points-due' in _panel(d)
    d['db'].collection('events').document(d['event_id']).update({'status': 'certified'})
    _end(d)
    assert [p[0] for p in _people(d)] == [600, 50, None]
    assert _event(d)['status'] == 'certified'                                   # it doesn't go back a step


def test_results_published_on_an_event_that_was_ended_ask_for_nothing_more(ended):  # noqa: F811
    d = ended
    _end(d)
    people = _people(d)
    said = _publish(d)
    assert 'Results have been published' in said and 'One thing is left' not in said and _people(d) == people
