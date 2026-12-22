"""
tests/test_custom_events.py — UPG-531: the SPOC builds the event they want.

The kind of event is only a preset. The wizard ticks the tools that kind
uses (submissions and judging, rounds, fixtures, stage running order,
placement); the SPOC adds or removes any, and the event panel shows exactly
the tools ticked. Events saved before this keep the tools their type implies.
"""
import datetime

from services_event_types import FEATURE_KEYS, TYPES, default_features
from services_spoc_panel import kinds
from tests.test_integration_flow import _login, _unique, _user


def _day(n=20):
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


def test_each_kind_is_a_preset_of_tools():
    assert 'hackathon' in default_features(TYPES['hackathon'])
    assert 'sports' in default_features(TYPES['sports_tournament'])
    assert 'cultural' in default_features(TYPES['cultural_competition'])
    assert set(FEATURE_KEYS) == {'hackathon', 'rounds', 'sports', 'cultural', 'placement'}


def test_picked_tools_replace_the_types_tools():
    # A hackathon with only fixtures picked shows fixtures, not submissions or rounds
    shown = kinds({'event_type': 'hackathon', 'features': ['sports']})
    assert shown['sports'] and not shown['rounds'] and not shown['cultural'] and not shown['placement']
    assert not shown['hackathon']
    # Nothing picked: none of these tools
    assert not any(kinds({'event_type': 'custom', 'features': []})[k] for k in FEATURE_KEYS)
    # Saved before UPG-531 (no list): as before, a custom event shows submissions and rounds
    legacy = kinds({'event_type': 'custom'})
    assert legacy['hackathon'] and legacy['rounds']


def test_wizard_saves_the_tools_the_spoc_ticks(real_app):
    flask_app, db = real_app
    email = f"{_unique('spoc')}@snpsu.edu.in"
    _user(db, email, 'ClubSPOC')
    c = _login(flask_app, email, 'ClubSPOC')
    page = c.get('/spoc/create_event?type=sports_tournament').get_data(as_text=True)
    assert 'data-features' in page and 'name="features_set"' in page
    assert 'id="feat-sports"' in page and 'data-on-for="' in page
    sports_box = page[page.index('id="feat-sports"') - 300:page.index('id="feat-sports"') + 300]
    assert 'checked' in sports_box   # ticked by the preset
    title = _unique('Custom Mixer')
    resp = c.post('/spoc/create_event', data={
        'event_type': 'custom', 'title': title, 'category': 'Technical', 'description': 'd',
        'date': _day(), 'time': '10:00', 'reg_deadline': _day(), 'venue': 'Hall A',
        'participation_type': 'Individual', 'team_min': '1', 'team_max': '1',
        'max_participants': '50', 'reg_fee': '0', 'visibility': 'Public',
        'features_set': '1', 'features': ['sports', 'cultural'],
    })
    assert resp.status_code == 302, resp.get_data(as_text=True)[:500]
    ev = [d.to_dict() for d in db.collection('events').where('title', '==', title).stream()][0]
    assert ev['features'] == ['sports', 'cultural']
    shown = kinds(ev)
    assert shown['sports'] and shown['cultural'] and not shown['rounds'] and not shown['hackathon']
