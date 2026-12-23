"""
tests/test_two_officials_at_once.py — UPG-733: on an athletics meet or in a chess
round, two officials entering results at the same time both keep what they entered.
"""
import re
import threading

import pytest

import services_athletics
import services_chess
from tests.test_athletics_chess import _ev, meet_event  # noqa: F401
from tests.test_integration_flow import _login


def _another(d):
    """The coordinator on their own phone."""
    staff = _ev(d)['staff'][0]['email']
    return _login(d['app'], staff, 'EventCoordinator')


def _boxes(client, path, action):
    """What a browser sends from the form that posts to `action`, as the page shows it now."""
    html = client.get(path).get_data(as_text=True)
    form = re.search(rf'<form[^>]*action="{re.escape(action)}".*?</form>', html, re.S).group(0)
    data = {}
    for tag in re.findall(r'<input[^>]*>', form):
        name, value = re.search(r'name="([^"]*)"', tag), re.search(r'value="([^"]*)"', tag)
        data.setdefault(name.group(1), []).append(value.group(1) if value else '')
    for name, options in re.findall(r'<select name="([^"]*)".*?>(.*?)</select>', form, re.S):
        chosen = re.search(r'<option value="([^"]*)"\s+selected', options)
        data[name] = [chosen.group(1) if chosen else '']
    data.pop('csrf_token', None)
    return data


def _at_the_same_moment(monkeypatch, module, name, second):
    """The first call of module.name waits while another request, `second`, is made."""
    real, state = getattr(module, name), {}

    def slow(*args, **kwargs):
        if not state:
            state['other'] = threading.Thread(target=second)
            state['other'].start()
            state['other'].join(1.5)             # finished, or waiting for its turn
        return real(*args, **kwargs)
    monkeypatch.setattr(module, name, slow)
    return state


# ── Athletics ──────────────────────────────────────────────────────────────

@pytest.fixture
def meet(meet_event):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    d['owner'].post(f'/athletics/{eid}/setup', data={'events': '100 m, Long jump'})
    for disc in ('d1', 'd2'):
        d['owner'].post(f'/athletics/{eid}/{disc}/settings', data={'lanes': '8', 'advance_place': '2', 'advance_time': '0'})
        d['owner'].post(f'/athletics/{eid}/{disc}/draw')
    return d


def _heat(d, disc, no=1):
    found = next(x for x in _ev(d)['athletics']['disciplines'] if x['id'] == disc)
    return next(h for h in found['rounds'][0]['heats'] if h['no'] == no)['entries']


def test_marks_of_two_events_saved_at_the_same_moment_are_both_kept(meet, monkeypatch):
    d, eid = meet, meet['event_id']
    runner, jumper = _heat(d, 'd1')[0]['id'], _heat(d, 'd2')[0]['id']
    pit = _another(d)
    state = _at_the_same_moment(monkeypatch, services_athletics, 'record_marks', lambda: pit.post(
        f'/athletics/{eid}/d2/0/1/marks', data={'athlete': [jumper], f'mark_{jumper}': '5.62'}))
    d['owner'].post(f'/athletics/{eid}/d1/0/1/marks', data={'athlete': [runner], f'mark_{runner}': '11.20'})
    state['other'].join(20)
    assert _heat(d, 'd1')[0]['mark'] == 11.2
    assert _heat(d, 'd2')[0]['mark'] == 5.62


def test_two_officials_share_one_heat_without_blanking_each_others_marks(meet):
    d, eid, other = meet, meet['event_id'], _another(meet)
    path, action = f'/athletics/{eid}', f'/athletics/{eid}/d1/0/1/marks'
    first, second = _heat(d, 'd1')[0]['id'], _heat(d, 'd1')[1]['id']
    mine, theirs = _boxes(d['owner'], path, action), _boxes(other, path, action)     # both pages open, no marks yet
    d['owner'].post(action, data={**mine, f'mark_{first}': '11.20'})
    other.post(action, data={**theirs, f'mark_{second}': '11.90'})
    assert [e['mark'] for e in _heat(d, 'd1')[:2]] == [11.2, 11.9]

    # The same athlete, entered differently from a page opened before: the saved mark stays, and it is said
    page = other.post(action, data={**theirs, f'mark_{first}': '12.20'}, follow_redirects=True).get_data(as_text=True)
    assert _heat(d, 'd1')[0]['mark'] == 11.2
    assert 'entered by someone else while this page was open' in page and '11.20 is kept' in page
    # From the page as it is now, it can be corrected and taken out
    now = _boxes(other, path, action)
    other.post(action, data={**now, f'mark_{first}': '12.20'})
    assert _heat(d, 'd1')[0]['mark'] == 12.2
    now = _boxes(other, path, action)
    other.post(action, data={**now, f'mark_{first}': ''})
    assert [e['mark'] for e in _heat(d, 'd1')[:2]] == [None, 11.9]


# ── Chess ──────────────────────────────────────────────────────────────────

@pytest.fixture
def round_one(meet_event):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    d['owner'].post(f'/chess/{eid}/setup', data={'rounds': '3'})
    d['owner'].post(f'/chess/{eid}/pair')
    return d


def _results(d):
    return {g['board']: g['result'] for g in _ev(d)['chess']['rounds'][0]['pairings']}


def test_two_arbiters_share_one_round_without_blanking_each_others_boards(round_one):
    d, eid, other = round_one, round_one['event_id'], _another(round_one)
    path, action = f'/chess/{eid}', f'/chess/{eid}/result'
    mine, theirs = _boxes(d['owner'], path, action), _boxes(other, path, action)     # both pages open, all playing
    d['owner'].post(action, data={**mine, 'board_1': '1-0', 'board_2': '0-1'})
    other.post(action, data={**theirs, 'board_3': '½-½'})
    assert {b: r for b, r in _results(d).items() if r} == {1: '1-0', 2: '0-1', 3: '½-½'}

    page = other.post(action, data={**theirs, 'board_1': '0-1'}, follow_redirects=True).get_data(as_text=True)
    assert _results(d)[1] == '1-0'
    assert 'Board 1' in page and 'entered by someone else while this page was open' in page and '1-0 is kept' in page
    now = _boxes(other, path, action)
    other.post(action, data={**now, 'board_1': '0-1', 'board_2': ''})                # corrected, and one put back to playing
    assert _results(d)[1] == '0-1' and not _results(d)[2] and _results(d)[3] == '½-½'


def test_boards_saved_at_the_same_moment_are_both_kept(round_one, monkeypatch):
    d, eid, other = round_one, round_one['event_id'], _another(round_one)
    state = _at_the_same_moment(monkeypatch, services_chess, 'record',
                                lambda: other.post(f'/chess/{eid}/result', data={'round': '1', 'board_2': '0-1'}))
    d['owner'].post(f'/chess/{eid}/result', data={'round': '1', 'board_1': '1-0'})
    state['other'].join(20)
    assert _results(d)[1] == '1-0' and _results(d)[2] == '0-1'


def test_a_second_press_of_pair_pairs_one_round_only(round_one):
    d, eid = round_one, round_one['event_id']
    d['owner'].post(f'/chess/{eid}/pair')
    assert len(_ev(d)['chess']['rounds']) == 1
