"""
tests/test_event_types_more.py — UPG-594..UPG-596: more sports with their own
scoring rules, suggested judging criteria for each judged kind of event (and
each cultural discipline), and more technical, fun and sports event types.
The new types are also created end to end by tests/test_event_creation.py,
which runs over every key in TYPES.
"""
import services_event_types as et
import services_sport_rules as rules_mod
from tests.test_integration_flow import _login, _unique, _user


def test_every_sport_in_the_wizard_has_its_own_rules():
    for sport in et.SPORTS:
        key = rules_mod.sport_key(sport)
        assert key == 'other' if sport == 'Other' else key != 'other', sport


def test_new_sports_score_the_right_way():
    beach = rules_mod.rules_for('Beach volleyball')
    assert (beach['set_points'], beach['decider_points'], tuple(beach['roster'])) == (21, 15, (2, 3))
    squash = rules_mod.rules_for('Squash')
    assert squash['best_of'] == 5 and squash['set_points'] == 11
    rules_mod.check_set(squash, 0, 12, 10)
    assert rules_mod.rules_for('Tug of war')['draws'] is False
    assert rules_mod.rules_for('Futsal')['kind'] == 'goals'
    assert rules_mod.rules_for('Ball badminton')['kind'] == 'points'   # no longer scored as badminton


def test_new_event_types_are_in_the_wizard():
    for key, group in (('robotics', 'competition'), ('ctf', 'competition'), ('ideathon', 'competition'),
                       ('design_challenge', 'competition'), ('fun_event', 'cultural'), ('run_ride', 'sports')):
        assert et.TYPES[key]['group'] == group and et.TYPES[key]['competitive']


def test_judged_types_suggest_their_own_criteria():
    for key in ('hackathon', 'paper_presentation', 'project_expo', 'debate', 'robotics', 'ideathon',
                'design_challenge', 'cultural_competition'):
        rubric = et.TYPES[key]['rubric']
        assert len(rubric) >= 3, key
        assert all(name and 0 < score <= 100 for name, score, _ in rubric), key
    by = et.TYPES['cultural_competition']['rubrics_by_discipline']
    assert set(by) == set(et.CULTURAL_DISCIPLINES) - {'Other'}
    assert by['Dance'][0][0] == 'Choreography'
    assert et.TYPES['seminar']['rubric'] == []                        # not judged


def test_the_wizard_page_carries_the_criteria_for_the_script(real_app):
    flask_app, db = real_app
    email = f"{_unique('wzspoc')}@test.edu"
    _user(db, email, 'ClubSPOC')
    page = _login(flask_app, email, 'ClubSPOC').get('/spoc/create_event')
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'Choreography' in html and 'Robotics competition' in html and 'Beach volleyball' in html


def test_picking_a_sport_can_set_the_team_size():
    rosters = et.TYPES['sports_tournament']['sport_rosters']
    assert rosters['Volleyball'] == [6, 14] and rosters['Beach volleyball'] == [2, 3]
    assert 'Other' not in rosters
    js = open('static/js/pages/spoc__create_event.js', encoding='utf-8').read()
    assert 'sport_rosters' in js
