"""
tests/test_final_follows_settings.py — UPG-729: changing how many go through
from the heats draws a final without marks again. UPG-730: a tie for the last
place through can leave more athletes than lanes; the page says who is tied and
what to do, and a thousandth of a second settles it.
"""
import services_athletics as ath
from tests.test_athletics_chess import _ev, meet_event  # noqa: F401  (a meet of ten, its people and their logins)
from tests.test_final_follows_heats import SAYS, _finalists, _marks, _rounds, drawn  # noqa: F401


def _settings(d, place, time, lanes=8):
    page = d['owner'].post(f"/athletics/{d['event_id']}/d1/settings", follow_redirects=True,
                           data={'lanes': lanes, 'advance_place': place, 'advance_time': time})
    assert page.status_code == 200
    return page.get_data(as_text=True).replace('&#39;', "'")


def test_changing_how_many_go_through_draws_the_final_again_and_says_so(drawn):  # noqa: F811
    page = _settings(drawn, 3, 1)
    assert 'Event settings saved.' in page and SAYS in page
    assert len(_finalists(drawn)) == 7
    page = _settings(drawn, 3, 1)                                      # nothing changed: nothing said
    assert 'Event settings saved.' in page and SAYS not in page and len(_finalists(drawn)) == 7


def test_a_final_with_marks_keeps_its_athletes_and_its_marks(drawn):  # noqa: F811
    d, final = drawn, _finalists(drawn)
    _marks(d, 1, 1, {final[0]: '10.90'})
    before = _rounds(d)
    page = _settings(d, 3, 1)
    assert "The final has marks, so who goes through can't change now. Take the final's marks out first." in page
    assert _rounds(d) == before and ath.find(_ev(d)['athletics'], 'd1')['advance_place'] == 2
    assert 'Event settings saved.' in _settings(d, 2, 0)               # saved again as they are: nothing is lost
    assert _rounds(d) == before


def test_more_going_through_than_the_final_has_lanes_is_refused(drawn):  # noqa: F811
    page = _settings(drawn, 5, 1)
    assert '2 heats with 5 through from each and 1 fastest losers is more than 8 lanes in the final; lower them.' in page
    assert len(_finalists(drawn)) == 4


def _tie(d):
    """Four of each heat go through, and the first heat's fourth place is shared by two."""
    _settings(d, 4, 0)
    ids = list(d['heats'][1])
    return ids, _marks(d, 0, 1, {ids[3]: '11.50', ids[4]: '11.50'})


def test_a_tie_that_leaves_too_many_for_the_lanes_is_explained_and_settled_by_a_thousandth(drawn):  # noqa: F811
    d = drawn
    ids, page = _tie(d)
    people = _ev(d)['athletics']['people']
    tied = f"{people[ids[3]]['name']} and {people[ids[4]]['name']} have the same time in heat 1."
    said = f'9 athletes go through but the final has 8 lanes: {tied}'
    assert 'Marks saved.' in page and said in page and 'Until then the final was taken away.' in page
    assert len(_rounds(d)) == 1
    page = d['owner'].post(f"/athletics/{d['event_id']}/d1/final", follow_redirects=True).get_data(as_text=True)
    assert said in page and len(_rounds(d)) == 1
    page = _marks(d, 0, 1, {ids[3]: '11.496', ids[4]: '11.504'})
    assert 'value="11.496"' in page and 'value="11.504"' in page       # shown, so saving the heat again keeps them
    d['owner'].post(f"/athletics/{d['event_id']}/d1/final")
    assert len(_finalists(d)) == 8 and ids[3] in _finalists(d) and ids[4] not in _finalists(d)


def test_with_a_lane_free_everybody_tied_goes_through_before_the_fastest_losers():
    people = {f'r{i}': {'name': f'Runner {i}'} for i in range(12)}
    meet = ath.settings(ath.setup(people, ['100 m']), 'd1', 8, 2, 4)
    meet = ath.draw(meet, 'd1')
    for h in ath.find(meet, 'd1')['rounds'][0]['heats']:
        meet = ath.record_marks(meet, 'd1', 0, h['no'], {
            e['id']: (f"{11 + (min(i, 1) if h['no'] == 1 and i < 3 else i) / 10:.2f}", '') for i, e in enumerate(h['entries'])})
    through = ath.qualifiers(ath.find(meet, 'd1'))
    assert [q for _, q in through] == ['Q'] * 5 + ['q'] * 3             # three from the first heat, two from the other
    assert len(ath.find(ath.make_final(meet, 'd1'), 'd1')['rounds'][1]['heats'][0]['entries']) == 8


def test_times_show_their_thousandths_only_when_they_have_them():
    assert [ath.show_mark(x, 'track') for x in (11.3, 11.304, 9.999, 62.45, 62.456, 3723.4)] == \
        ['11.30', '11.304', '9.999', '1:02.45', '1:02.456', '1:02:03.40']
