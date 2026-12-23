"""
tests/test_final_follows_heats.py — UPG-702: an athletics heat corrected after
its final was drawn. While the final has no marks it is drawn again by itself
and the page says so; once it has marks the correction is refused with a reason.
"""
import pytest

import services_athletics as ath
from tests.test_athletics_chess import _ev, meet_event  # noqa: F401  (a meet of ten, its people and their logins)


def _rounds(d):
    return ath.find(_ev(d)['athletics'], 'd1')['rounds']


def _finalists(d):
    return [e['id'] for e in _rounds(d)[1]['heats'][0]['entries']]


def _marks(d, round_index, no, marks):
    """Each athlete's time, or a status such as DNF."""
    data = {'athlete': list(marks)}
    for x, mark in marks.items():
        data[('status_' if mark in ath.STATUSES else 'mark_') + x] = mark
    page = d['coord'].post(f"/athletics/{d['event_id']}/d1/{round_index}/{no}/marks", data=data, follow_redirects=True)
    return page.get_data(as_text=True).replace('&#39;', "'")


@pytest.fixture
def drawn(meet_event):  # noqa: F811
    """100 m: two heats of five run, two of each and the fastest two others drawn in the final."""
    d, eid = meet_event, meet_event['event_id']
    d['owner'].post(f'/athletics/{eid}/setup', data={'events': '100 m'})
    d['owner'].post(f'/athletics/{eid}/d1/settings', data={'lanes': '8', 'advance_place': '2', 'advance_time': '0'})
    d['owner'].post(f'/athletics/{eid}/d1/draw')
    d['heats'] = {}
    for h in _rounds(d)[0]['heats']:
        d['heats'][h['no']] = {e['id']: f"{11 + i / 10 + h['no'] / 100:.2f}" for i, e in enumerate(h['entries'])}
        _marks(d, 0, h['no'], d['heats'][h['no']])
    d['owner'].post(f'/athletics/{eid}/d1/final')
    assert len(_finalists(d)) == 4
    return d


SAYS = 'This changed the final, so it was drawn again from the heats: check its athletes and their lanes.'


def test_a_corrected_heat_draws_a_final_without_marks_again_and_says_so(drawn):
    d = drawn
    ids = list(d['heats'][1])
    page = _marks(d, 0, 1, {ids[0]: '14.00'})                          # the fastest was really the slowest
    assert 'Marks saved.' in page and SAYS in page
    assert ids[0] not in _finalists(d) and set(ids[1:3]) <= set(_finalists(d)) and len(_finalists(d)) == 4
    public = d['app'].test_client().get(f"/athletics/results/{d['event_id']}")
    assert public.status_code == 200


def test_a_correction_that_changes_nothing_in_the_final_leaves_it_alone(drawn):
    d = drawn
    before = _rounds(d)[1]
    page = _marks(d, 0, 1, {list(d['heats'][1])[-1]: '15.00'})         # last before, last now
    assert 'Marks saved.' in page and 'drawn again' not in page and _rounds(d)[1] == before


def test_a_heat_opened_again_waits_and_the_final_follows_its_marks(drawn):
    d = drawn
    ids, before = list(d['heats'][1]), _finalists(d)
    page = _marks(d, 0, 1, {ids[0]: ''})                               # its time is being checked
    assert 'drawn again' not in page and _finalists(d) == before
    assert SAYS in _marks(d, 0, 1, {ids[0]: 'DQ'}) and ids[0] not in _finalists(d)


def test_a_final_nobody_can_run_is_taken_away(drawn):
    d = drawn
    for no, heat in d['heats'].items():
        page = _marks(d, 0, no, {x: 'DNS' for x in list(heat)[no - 1:]})
    assert 'the final was taken away' in page and len(_rounds(d)) == 1


def test_once_the_final_has_marks_the_heats_are_kept_with_a_reason(drawn):
    d = drawn
    final, heats = _finalists(d), _rounds(d)[0]
    _marks(d, 1, 1, {final[0]: '10.90'})
    page = _marks(d, 0, 1, {list(d['heats'][1])[0]: '14.00'})
    assert "The final has marks, so its heats can't change now. Take the final's marks out first." in page
    assert _finalists(d) == final and _rounds(d)[0] == heats
    _marks(d, 1, 1, {final[0]: ''})                                    # taken out: the heat can be put right
    assert SAYS in _marks(d, 0, 1, {list(d['heats'][1])[0]: '14.00'})
