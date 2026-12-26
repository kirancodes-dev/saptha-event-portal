"""
tests/test_winner_badges.py — UPG-681: ending an event worked out its own places
for the badges, so a team that was knocked out could be "Event Winner" while the
real winner got "Runner Up". The badges now follow the places everyone sees.
"""
import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user


@pytest.fixture
def ended(real_app):
    app, db = real_app
    spoc = f"{_unique('spoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC', 'Olive Organiser')
    client = _login(app, spoc, 'ClubSPOC')

    def end(entries, criteria=None, **event):
        """`entries`: {name: registration fields}. Ends the event, returns {name: badge labels}."""
        event_id = _create_event(client, db, _unique('Badges'), '2026-01-01')
        db.collection('events').document(event_id).update({
            'status': 'in_progress', 'category': 'Technical',
            'judging_criteria': criteria or [{'name': 'Overall Score', 'max_score': 100}], **event})
        people = {}
        for name, fields in entries.items():
            email = people[name] = f"{_unique(name.lower())}@test.edu"
            _user(db, email, 'Student', name)
            db.collection('registrations').document(_unique('REG')).set({
                'event_id': event_id, 'lead_email': email, 'lead_name': name, 'team_name': name, 'members': [],
                'status': 'Confirmed', 'attendance': 'Present', **fields})
        assert client.post(f'/spoc/end_event/{event_id}').status_code == 302
        users = {n: db.collection('users').document(e).get().to_dict() or {} for n, e in people.items()}
        return {n: {b[1] for b in u.get('badges') or []} for n, u in users.items()}, {n: u.get('xp') for n, u in users.items()}
    return end


def _marks(*totals, per=1):
    return {f'j{i}@test.edu': {'total': t / per, 'raw_total': t} for i, t in enumerate(totals)}


def test_a_team_that_was_knocked_out_is_not_the_winner(ended):
    badges, xp = ended({'Out': {'scores': _marks(99), 'is_eliminated': True},
                        'First': {'scores': _marks(85)}, 'Second': {'scores': _marks(50)}})
    assert {'Event Winner', 'Technical Champion'} <= badges['First'] and 'Runner Up' in badges['Second']
    assert not badges['Out'] & {'Event Winner', 'Technical Champion', 'Runner Up', 'Bronze Finish'}
    assert xp == {'First': 600, 'Second': 400, 'Out': 100}                    # it was there and marked


def test_equal_scores_share_the_place_and_points_taken_off_count(ended):
    badges, _ = ended({'Late': {'scores': _marks(90), 'penalty': 20}, 'Ann': {'scores': _marks(80, 82)},
                       'Ben': {'scores': _marks(81)}})
    assert 'Event Winner' in badges['Ann'] and 'Event Winner' in badges['Ben']
    assert 'Bronze Finish' in badges['Late'] and not badges['Late'] & {'Event Winner', 'Runner Up'}


def test_published_places_are_the_ones_used(ended):
    """A finale can turn the order round: its published places win over the first round's marks."""
    badges, _ = ended({'Led': {'scores': _marks(95), 'final_rank': 2}, 'Won': {'scores': _marks(70), 'final_rank': 1},
                       'Not in the finale': {'scores': _marks(99)}}, results_published=True)
    assert 'Event Winner' in badges['Won'] and 'Runner Up' in badges['Led']
    assert not badges['Not in the finale'] & {'Event Winner', 'Runner Up', 'Bronze Finish', 'Top Performer'}


def test_a_perfect_score_is_measured_on_the_events_own_marks(ended):
    three = [{'name': n, 'max_score': 50} for n in ('Speed', 'Style', 'Depth')]
    badges, _ = ended({'Full': {'scores': _marks(150, per=3)}, 'Good': {'scores': _marks(105, per=3)}}, criteria=three)
    assert 'Perfect Score' in badges['Full'] and 'Perfect Score' not in badges['Good']
