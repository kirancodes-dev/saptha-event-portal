"""
tests/test_act_size.py — UPG-684: "Solo or group" on a cultural competition and
the team size agree. Every contest started as "Individuals or teams, 1–12", so
a solo contest made each singer type a team name and took a team of three, and
a duo contest took one person or twelve. Choosing Solo, Duo or Group in the
wizard now sets who takes part (the organiser can change it), and the review
page says so when the two don't agree, for events made before this.
"""
import pytest

import services_event_types as et
from tests.test_event_creation import _create, _event_id, _form, _get, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _unique


def _contest(size, participation, low, high):
    return {'event_type': 'cultural_competition', 'details': {'performance_size': size},
            'participation_type': participation, 'is_team_event': participation != 'Individual',
            'limits': {'team_min': low, 'team_max': high}}


@pytest.mark.parametrize('size, participation, low, high, says', [
    ('Solo', 'Both', 1, 12, 'solo contest'), ('Solo', 'Team', 2, 5, 'solo contest'),
    ('Duo', 'Both', 1, 12, 'for duos'), ('Duo', 'Individual', 1, 1, 'for duos'),
    ('Group', 'Individual', 1, 1, 'for groups')])
def test_a_size_that_does_not_fit_is_named(size, participation, low, high, says):
    assert says in et.act_size_problem(_contest(size, participation, low, high))


@pytest.mark.parametrize('size, participation, low, high', [
    ('Solo', 'Individual', 1, 1), ('Duo', 'Team', 2, 2), ('Group', 'Team', 4, 12), ('Group', 'Both', 1, 12)])
def test_a_size_that_fits_says_nothing(size, participation, low, high):
    assert et.act_size_problem(_contest(size, participation, low, high)) == ''


def test_other_kinds_of_event_are_never_asked():
    for kind in et.TYPES:
        if kind != 'cultural_competition':
            assert et.act_size_problem(dict(_contest('Solo', 'Both', 1, 12), event_type=kind)) == ''
    assert et.act_size_problem({'event_type': 'cultural_competition'}) == ''


def _draft(s, size, **extra):
    key = 'cultural_competition'
    return _event_id(_create(s['client'], _form(key, _unique('Voice of Campus'),
                                                **{f'detail_{key}__performance_size': size}, **extra)))


def test_the_review_page_says_so_before_the_event_is_published(spoc):  # noqa: F811
    s = spoc
    everyone = _draft(s, 'Solo', participation_type='Both', team_min='1', team_max='12')
    page = s['client'].get(f'/spoc/event/{everyone}/review').get_data(as_text=True)
    assert 'This is a solo contest, but teams of up to 12 can register' in page
    alone = _draft(s, 'Solo', participation_type='Individual')
    assert _get(s['db'], alone)['is_team_event'] is False
    assert 'This is a solo contest, but' not in s['client'].get(f'/spoc/event/{alone}/review').get_data(as_text=True)


def test_a_solo_singer_is_not_asked_for_a_team_name(spoc):  # noqa: F811
    s = spoc
    event_id = _draft(s, 'Solo', participation_type='Individual')
    s['db'].collection('events').document(event_id).update({'status': 'registration_open'})
    form = s['app'].test_client().get(f'/forms/register/{event_id}').get_data(as_text=True)
    assert 'name="full_name"' in form and 'name="team_name"' not in form and 'member_1_name' not in form


def test_choosing_solo_duo_or_group_sets_who_takes_part(spoc):  # noqa: F811
    """In Chromium, on a phone: the choice sets the size, and the organiser can still change it."""
    from tests import headless
    cookie = spoc['client'].get_cookie('session')
    play, browser = headless.chromium()
    try:
        with headless.live_server(spoc['app']) as server:
            context = browser.new_context(viewport={'width': 375, 'height': 812})
            context.add_cookies([{'name': 'session', 'value': cookie.value, 'url': server.url}])
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f'{server.url}/spoc/create_event', wait_until='load')
            page.evaluate("() => document.querySelector('input[name=event_type][value=cultural_competition]').click()")
            choose = '''size => { const f = document.querySelector('[name=detail_cultural_competition__performance_size]');
                f.value = size; f.dispatchEvent(new Event('change', {bubbles: true}));
                return ['participation_type', 'team_min', 'team_max'].map(n => document.querySelector(`[name=${n}]`).value); }'''
            assert page.evaluate(choose, 'Solo') == ['Individual', '1', '1']
            assert page.evaluate("() => document.querySelector('#team-row').hidden") is True
            assert 'You can change it' in page.evaluate("() => document.body.innerText")
            assert page.evaluate(choose, 'Duo') == ['Team', '2', '2']
            assert page.evaluate(choose, 'Group') == ['Team', '2', '12']
            # A group size the organiser typed is kept
            page.evaluate("() => { document.querySelector('[name=team_min]').value = '6'; "
                          "document.querySelector('[name=team_max]').value = '20'; }")
            assert page.evaluate(choose, 'Group') == ['Team', '6', '20']
            assert page.evaluate('() => document.documentElement.scrollWidth') <= 375
            assert not errors
    finally:
        browser.close()
        play.stop()
