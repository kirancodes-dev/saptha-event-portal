"""
tests/test_refused_result_keeps_typing.py — UPG-728: a match result that is
refused is still in its form, open, with the reason beside it, so nobody types
two teams' runs again to correct one number.
"""
import html
import re

import pytest

import services_sports as sp
from tests.test_knockout_follows_groups import _post, _tour
from tests.test_sports_tournament import cup  # noqa: F401  (the event, its people and their logins)


@pytest.fixture
def play(cup):  # noqa: F811
    def _play(sport, fmt='knockout', **more):
        d = dict(cup, event_id=cup['event'](['Asters', 'Bees', 'Cubs', 'Dogs'])[0])
        _post(d, '/generate', 'owner', sport=sport, format=fmt, **more)
        d['m'] = next(m for m in _tour(d)['matches'] if m['home'] and m['away'])
        return d
    return _play


def _form(page, mid, end='result'):
    """The match's result form: (is it open, the reason shown, {field: value})."""
    at = re.search(rf'<details([^>]*)>(?:(?!<details).)*?/match/{mid}/(?:cricket/)?{end}"(.*?)</form>', page, re.S)
    why = re.search(r'data-refused-result[^>]*>(.*?)</div>', at[0], re.S)
    fields = {}
    for tag in re.findall(r'<input[^>]*>', at[2]):
        name, value = re.search(r'name="([^"]+)"', tag)[1], re.search(r'value="([^"]*)"', tag)[1]
        if 'type="checkbox"' not in tag or ' checked' in tag:
            fields[name] = value
    for name, options in re.findall(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', at[2], re.S):
        fields[name] = (re.findall(r'<option value="([^"]*)" selected', options) or [''])[0]
    fields.pop('csrf_token', None)
    return ' open' in at[1], html.unescape(re.sub(r'<[^>]+>', '', why[1])).strip() if why else '', fields


def _page(d, who='owner'):
    return d[who].get(f"/tournament/{d['event_id']}").get_data(as_text=True)


def test_a_refused_score_stays_typed_with_the_reason_beside_it(play):
    d = play('kabaddi', rules='pkl12')
    typed = {'home_score': '31', 'away_score': '31', 'winner': d['m']['away'], 'tb_way': 'shootout',
             'tb_home': '6', 'tb_away': '4'}
    page = _post(d, f"/match/{d['m']['id']}/result", **typed)
    is_open, why, fields = _form(page, d['m']['id'])
    assert is_open and fields == typed
    assert why.startswith('Not saved: The shootout score says')
    assert page.count('data-refused-result') == 1                                   # that match only
    assert sp._find(_tour(d)['matches'], d['m']['id'])['status'] == 'scheduled'

    is_open, why, fields = _form(_page(d), d['m']['id'])                            # once: then what is saved
    assert (is_open, why, fields['home_score']) == (False, '', '0')
    assert 'Result saved.' in (page := _post(d, f"/match/{d['m']['id']}/result", **dict(typed, tb_home='2')))
    assert 'data-refused-result' not in page


def test_a_refused_set_score_stays_typed(play):
    d = play('volleyball', best_of=3)
    typed = {'set1_home': '25', 'set1_away': '20', 'set2_home': '25', 'set2_away': '24'}
    is_open, why, fields = _form(_post(d, f"/match/{d['m']['id']}/result", **typed), d['m']['id'])
    assert is_open and why.startswith('Not saved: ') and 'Set 2' in why
    assert {k: v for k, v in fields.items() if v} == typed


def test_a_refused_cricket_result_stays_typed(play):
    d = play('cricket')
    typed = {'home_runs': '88', 'home_wickets': '4', 'home_overs': '9.7', 'away_runs': '70', 'away_wickets': '10',
             'away_overs': '8.2', 'first': 'away', 'reduced': 'yes', 'winner': ''}
    page = _post(d, f"/match/{d['m']['id']}/cricket/result", **typed)
    is_open, why, fields = _form(page, d['m']['id'])
    assert is_open and why.startswith('Not saved: ') and fields == typed
    page = _post(d, f"/match/{d['m']['id']}/cricket/result", **dict(typed, home_overs='9.5'))
    assert 'data-refused-result' not in page
    assert sp._find(_tour(d)['matches'], d['m']['id'])['status'] == 'played'


def test_what_was_typed_is_shown_to_nobody_else_and_not_on_another_event(play):
    d, other = play('football'), play('football')
    mid = d['m']['id']
    d['owner'].post(f"/tournament/{d['event_id']}/match/{mid}/result", data={'home_score': '-3', 'away_score': '<b>2'})
    assert 'data-refused-result' not in _page(d, 'coord')
    page = _page(d)
    assert 'data-refused-result' in page and '<b>2' not in page
    d['owner'].post(f"/tournament/{d['event_id']}/match/{mid}/result", data={'home_score': '-3', 'away_score': '2'})
    assert 'data-refused-result' not in _page(other)
