"""
tests/test_team_match_notices.py — UPG-345: teams are told when the fixtures are
out, when a match gets a time or moves, when a result is in and when they are
through to the playoffs: a notice in the portal and a browser push to each
person of exactly the teams concerned, once, linking the team's own page. No email.
"""
import json

import pytest

import services_match_notices as match_notices
import services_push
import services_sports as sp
from tests.test_certificates import mail  # noqa: F401  (every email, kept instead of sent)
from tests.test_integration_flow import _login, _unique, _user
from tests.test_knockout_follows_groups import _enter, _post, _tour
from tests.test_pkl_mode import _ok
from tests.test_push_notifications import _sub, pushes  # noqa: F401  (pushes, kept instead of sent)
from tests.test_sports_tournament import cup  # noqa: F401  (the event, its people and their logins)

TEAMS = ['Asters', 'Bees', 'Cobras', 'Drakes']


@pytest.fixture
def told(cup, pushes, mail):  # noqa: F811
    """Four teams, each with a lead and a member who turned pushes on. d['new']() is
    who has been told since it was last asked: {team: [title, …]}."""
    event_id, ids = cup['event'](TEAMS)
    d = dict(cup, event_id=event_id, ids=ids, mail=mail, people={}, browsers={})
    regs = d['db'].collection('registrations')
    for name in TEAMS:
        lead, member = (f'{_unique(name.lower() + part)}@test.edu' for part in ('lead', 'mem'))
        regs.document(ids[name]).update({'lead_email': lead, 'members': [
            {'name': 'Lead', 'email': lead, 'role': 'Lead'}, {'name': 'Member', 'email': member}]})
        d['people'][name] = (lead, member)
        for email in (lead, member):
            _user(d['db'], email, 'Student')
            sub = _sub(name.lower())
            assert services_push.subscribe(email, sub)
            d['browsers'][sub['endpoint']] = email
    seen = set()

    def notices(email):
        rows = [s.to_dict() for s in d['db'].collection('notifications_v2').where('user_email', '==', email).stream()]
        return sorted((r for r in rows if r['id'] not in seen), key=lambda r: r['created_at'])

    def new():
        out, by_push = {}, {}
        for endpoint, payload in pushes:
            by_push.setdefault(d['browsers'][endpoint], []).append(json.loads(payload))
        pushes.clear()
        for name, people in d['people'].items():
            lists = [notices(email) for email in people]
            for email, rows in zip(people, lists):
                assert all(r['link'] == f'/tournament/{event_id}/team' for r in rows)
                assert sorted((r['title'], r['message'], r['link']) for r in rows) == sorted(
                    (p['title'], p['body'], p['url']) for p in by_push.pop(email, [])), email
                seen.update(r['id'] for r in rows)
            assert [r['title'] for r in lists[0]] == [r['title'] for r in lists[1]]      # the lead and the member alike
            if lists[0]:
                out[name] = [(r['title'], r['message']) for r in lists[0]]
        assert not by_push and not d['mail']                                             # nobody else, and no email
        return out

    d['new'] = new
    return d


def _titles(news):
    return {team: [title for title, _ in rows] for team, rows in news.items()}


def _match(d, *teams):
    ids = {d['ids'][x] for x in teams}
    return next(m for m in _tour(d)['matches'] if {m['home'], m['away']} == ids)


def _v(d, m):
    names = sp.names(_tour(d))
    return f"{names[m['home']]} v {names[m['away']]}"


def _league(d, fmt='league', sport='football'):
    _post(d, '/generate', 'owner', sport=sport, format=fmt, confirm_replace='yes')
    d['title'] = d['db'].collection('events').document(d['event_id']).get().to_dict()['title']


# ── The criterion: each of the four, to exactly the teams concerned, once ────

def test_every_team_is_told_the_fixtures_are_out_once(told):
    d = told
    _league(d)
    news = d['new']()
    assert _titles(news) == {name: [f"Fixtures are out: {d['title']}"] for name in TEAMS}
    assert news['Asters'][0][1] == 'See who Asters will play and when.'
    _post(d, '/points', 'owner', points_win='2', points_draw='1', points_loss='0')     # another save: nothing new
    assert d['new']() == {}
    _league(d)                                                                        # a new draw replaces it
    assert _titles(d['new']()) == {name: [f"New fixtures: {d['title']}"] for name in TEAMS}


def test_both_teams_are_told_when_a_match_gets_a_time_and_when_it_moves(told):
    d = told
    _league(d)
    d['new']()
    m = _match(d, 'Asters', 'Cobras')
    path = f"/match/{m['id']}/schedule"
    _post(d, path, 'owner', date='2027-01-05', time='10:00', venue='Court 1')
    said = (f"Match time: {_v(d, m)}", 'Tue 5 Jan · 10:00 AM · Court 1')
    assert d['new']() == {'Asters': [said], 'Cobras': [said]}
    _post(d, path, 'owner', date='2027-01-05', time='10:00', venue='Court 1')           # saved again, the same
    assert d['new']() == {}
    _post(d, path, 'owner', date='2027-01-05', time='11:30', venue='Court 2')
    said = (f"Match changed: {_v(d, m)}", 'Now Tue 5 Jan · 11:30 AM · Court 2')
    assert d['new']() == {'Asters': [said], 'Cobras': [said]}
    _post(d, f"/match/{m['id']}/postpone", 'owner')
    said = (f"Match postponed: {_v(d, m)}", 'The organisers will give a new time.')
    assert d['new']() == {'Asters': [said], 'Cobras': [said]}
    _post(d, f"/match/{m['id']}/postpone", 'owner', action='resume')
    said = (f"Match back on: {_v(d, m)}", 'Tue 5 Jan · 11:30 AM · Court 2')
    assert d['new']() == {'Asters': [said], 'Cobras': [said]}


def test_every_time_set_in_one_go_is_one_notice_a_team(told):
    d = told
    _league(d)
    d['new']()
    _post(d, '/auto-schedule', 'owner', date='2027-01-05', start='09:00', minutes='30', courts='Court 1')
    news = d['new']()
    assert _titles(news) == {name: [f"Match times: {d['title']}"] for name in TEAMS}
    first = min((m for m in _tour(d)['matches'] if d['ids']['Bees'] in (m['home'], m['away'])), key=lambda m: m['time'])
    other = sp.names(_tour(d))[first['away'] if first['home'] == d['ids']['Bees'] else first['home']]
    assert news['Bees'][0][1] == f"Bees: 3 matches. First: {sp.when(first)} · Court 1, v {other}."


def test_both_teams_are_told_a_result_once_and_again_only_when_it_is_corrected(told):
    d = told
    _league(d)
    m = _match(d, 'Bees', 'Drakes')
    _post(d, f"/match/{m['id']}/schedule", 'owner', date='2027-01-05', time='10:00', venue='')
    d['new']()
    path = f"/match/{m['id']}/result"
    _post(d, path, home_score=1, away_score=0, live='yes')                             # still being played
    assert d['new']() == {}
    _post(d, path, home_score=2, away_score=1)
    home = sp.names(_tour(d))[m['home']]
    said = (f"Result: {_v(d, m)}", f'{home} won by 1 goal (2–1)')
    assert d['new']() == {'Bees': [said], 'Drakes': [said]}
    _post(d, path, home_score=2, away_score=1)                                         # saved again
    _post(d, f"/match/{m['id']}/clear", 'owner')                                       # taken back, and entered again
    _post(d, path, home_score=2, away_score=1)
    assert d['new']() == {}
    _post(d, path, home_score=2, away_score=2)
    said = (f"Corrected result: {_v(d, m)}", 'Match drawn 2–2')
    assert d['new']() == {'Bees': [said], 'Drakes': [said]}


def test_the_teams_that_qualified_are_told_when_the_playoffs_are_made(told):
    d = told
    _league(d, 'league_knockout')
    for m in _tour(d)['matches']:                                                      # Asters and Bees finish on top
        _enter(d, m, min((m['home'], m['away']), key=[d['ids'][x] for x in TEAMS].index))
    d['new']()
    _post(d, '/playoffs', 'owner', size='2')
    news = d['new']()
    said = f"Through to the playoffs: {d['title']}"
    assert _titles(news) == {'Asters': [said], 'Bees': [said]}
    assert news['Bees'][0][1] == 'Bees qualified. See who comes next.'
    _post(d, '/playoffs/undo', 'owner')
    _post(d, '/playoffs', 'owner', size='2')                                           # made again, the same two
    assert d['new']() == {}
    _post(d, '/playoffs/undo', 'owner')
    m = _match(d, 'Bees', 'Cobras')
    _enter(d, m, d['ids']['Cobras'], by=9)                                             # corrected: Cobras overtake Bees
    d['new']()
    _post(d, '/playoffs', 'owner', size='2')
    news = d['new']()
    assert _titles(news) == {'Cobras': [said], 'Bees': [f"Playoffs changed: {d['title']}"]}
    assert news['Bees'][0][1] == "After a correction, Bees didn't qualify."


# ── Each way a match changes ─────────────────────────────────────────────────

def test_a_kabaddi_match_scored_live_tells_both_teams_at_full_time(told):
    d = told
    _league(d, sport='kabaddi')
    d['new']()
    m = _match(d, 'Asters', 'Bees')
    d['coord'].get(f"/tournament/{d['event_id']}/match/{m['id']}/score")
    for what in (dict(op='phase', action='start'), dict(op='point', team='home', kind='raid', points=2),
                 dict(op='phase', action='half_time'), dict(op='phase', action='second_half')):
        _ok(d['coord'], d['event_id'], m, **what)
    assert d['new']() == {}
    _ok(d['coord'], d['event_id'], m, op='phase', action='full_time')
    said = (f"Result: {_v(d, m)}", f"{sp.names(_tour(d))[m['home']]} won by 2 points (2–0)")
    assert d['new']() == {'Asters': [said], 'Bees': [said]}


def test_a_team_that_withdrew_isnt_told_and_its_opponents_are_told_their_walkovers(told):
    d = told
    _league(d)
    d['new']()
    _post(d, f"/team/{d['ids']['Drakes']}/withdraw", 'owner')
    news = d['new']()
    assert set(news) == {'Asters', 'Bees', 'Cobras'}
    assert all([body for _, body in rows] == [f'{name} won by walkover'] for name, rows in news.items())


def test_a_team_that_takes_a_place_late_is_told_and_the_others_arent(told):
    d = told
    regs = d['db'].collection('registrations')
    regs.document(d['ids']['Drakes']).update({'status': 'Pending Payment'})
    _league(d)
    assert set(d['new']()) == {'Asters', 'Bees', 'Cobras'}                             # an unpaid team isn't in them
    regs.document(d['ids']['Drakes']).update({'status': 'Confirmed'})
    _post(d, '/teams/add', 'owner', new_team=d['ids']['Drakes'])
    assert _titles(d['new']()) == {'Drakes': [f"Fixtures are out: {d['title']}"]}


def test_a_tournament_from_before_is_told_only_what_is_new(told):
    """Its teams have their fixtures, times and results already."""
    d = told
    _league(d)
    first, second = _tour(d)['matches'][:2]
    _enter(d, first, first['home'])
    t = {k: v for k, v in _tour(d).items() if k != 'told'}
    d['db'].collection('events').document(d['event_id']).update({'tournament': t})
    d['new']()
    _enter(d, second, second['home'])
    names = sp.names(t)
    assert _titles(d['new']()) == {names[second[side]]: [f'Result: {_v(d, second)}'] for side in ('home', 'away')}


def test_nothing_is_sent_when_the_organiser_left_fixtures_out(told, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr('services_event_tools.unticked', lambda event, key: key == 'fixtures')
        _league(told)
    assert told['new']() == {}


def test_a_person_who_turned_score_updates_or_pushes_off_is_left_alone(told, pushes):  # noqa: F811
    d = told
    lead, member = d['people']['Asters']
    prefs = d['db'].collection('notification_preferences')
    prefs.document(lead).set({'user_email': lead, 'score_updates': False})
    prefs.document(member).set({'user_email': member, 'push_enabled': False})
    _league(d)
    m = _match(d, 'Asters', 'Bees')
    pushes.clear()
    _enter(d, m, m['home'])

    def results(email):
        return [r for r in (s.to_dict() for s in d['db'].collection('notifications_v2').where(
            'user_email', '==', email).stream()) if r['title'].startswith('Result')]
    assert not results(lead) and len(results(member)) == 1
    assert sorted(d['browsers'][endpoint] for endpoint, _ in pushes) == sorted(d['people']['Bees'])


def test_a_notice_that_fails_never_stops_the_result(told, monkeypatch):
    d = told
    _league(d)
    m = _match(d, 'Asters', 'Bees')
    with monkeypatch.context() as patch:
        patch.setattr(match_notices, 'send', lambda *a: 1 / 0)
        assert 'Result saved.' in _enter(d, m, m['home'])
    assert _match(d, 'Asters', 'Bees')['status'] == 'played'


def test_the_notice_opens_the_teams_own_page(told):
    d = told
    _league(d)
    lead = d['people']['Asters'][0]
    client = _login(d['app'], lead, 'Student')
    rows = client.get('/notifications/api/list').get_json()['notifications']
    assert rows[0]['title'] == f"Fixtures are out: {d['title']}"
    page = client.get(rows[0]['link'])
    assert page.status_code == 200 and 'Asters' in page.get_data(as_text=True)


def test_a_team_put_in_anothers_place_is_told_and_so_are_its_opponents_with_a_time(told):
    d = told
    regs = d['db'].collection('registrations')
    regs.document(d['ids']['Drakes']).update({'status': 'Pending Payment'})
    _league(d)
    m = _match(d, 'Asters', 'Cobras')
    _post(d, f"/match/{m['id']}/schedule", 'owner', date='2027-01-05', time='10:00', venue='')
    d['new']()
    regs.document(d['ids']['Drakes']).update({'status': 'Confirmed'})
    _post(d, f"/team/{d['ids']['Cobras']}/replace", 'owner', new_team=d['ids']['Drakes'])
    m = _match(d, 'Asters', 'Drakes')
    assert d['new']() == {'Asters': [(f"Match changed: {_v(d, m)}", 'Now Tue 5 Jan · 10:00 AM')],
                          'Drakes': [(f"Fixtures are out: {d['title']}", 'See who Drakes will play and when.')]}


def test_the_winner_of_a_semi_final_is_told_when_the_final_is(told):
    """Its two teams are known only now; the time was set before."""
    d = told
    _league(d, 'knockout')
    semis = [m for m in _tour(d)['matches'] if m['round'] == 1]
    final = next(m for m in _tour(d)['matches'] if m['round'] == 2)
    _post(d, f"/match/{final['id']}/schedule", 'owner', date='2027-01-05', time='16:00', venue='')
    _enter(d, semis[0], semis[0]['home'])
    d['new']()
    _enter(d, semis[1], semis[1]['away'])
    news, names = d['new'](), sp.names(_tour(d))
    final = next(m for m in _tour(d)['matches'] if m['round'] == 2)
    said = (f"Match time: {_v(d, final)}", 'Tue 5 Jan · 4:00 PM')
    assert news[names[semis[0]['home']]] == [said]
    assert said in news[names[semis[1]['away']]] and len(news[names[semis[1]['away']]]) == 2       # and its result
    assert _titles(news)[names[semis[1]['home']]] == [f"Result: {_v(d, semis[1])}"] and len(news) == 3


def test_a_final_played_again_with_another_team_is_a_new_result_for_both(told):
    """The same score as before, but a corrected semi-final sent another team to it."""
    d = told
    _league(d, 'knockout')
    semi, other, final = _tour(d)['matches'][:3]
    _enter(d, semi, semi['home'])
    _enter(d, other, other['home'])
    _post(d, f"/match/{final['id']}/result", home_score=2, away_score=0)
    for m in (final, semi):
        _post(d, f"/match/{m['id']}/clear", 'owner')
    _enter(d, semi, semi['away'])
    d['new']()
    _post(d, f"/match/{final['id']}/result", home_score=2, away_score=0)
    final = _tour(d)['matches'][2]
    said = [f'Result: {_v(d, final)}']
    names = sp.names(_tour(d))
    assert _titles(d['new']()) == {names[semi['away']]: said, names[other['home']]: said}


def test_replacing_a_team_with_results_corrects_nobodys_result(told):
    d = told
    regs = d['db'].collection('registrations')
    regs.document(d['ids']['Drakes']).update({'status': 'Pending Payment'})
    _league(d)
    m = _match(d, 'Asters', 'Cobras')
    _enter(d, m, m['home'])
    d['new']()
    regs.document(d['ids']['Drakes']).update({'status': 'Confirmed'})
    _post(d, f"/team/{d['ids']['Cobras']}/replace", 'owner', new_team=d['ids']['Drakes'])
    assert set(_titles(d['new']())) == {'Drakes'}
