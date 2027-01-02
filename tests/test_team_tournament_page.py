"""
tests/test_team_tournament_page.py — UPG-344: a team's own tournament page,
/tournament/<event_id>/team, for its lead and members: its next match, all its
matches and results, its place in the table, its players' points where the
sport has them, its place and certificate once the results are out. Nobody
else's team shows as theirs, a stranger is refused, and the student dashboard's
ticket for a tournament links the page.
"""
import html as html_mod
import re

import pytest

import services_live_match as live
import services_players
import services_sports as sports
import services_team_page as team_page
from tests import headless
from tests.test_integration_flow import _login, _unique, _user
from tests.test_kabaddi_match_day import _start
from tests.test_kabaddi_premier_league import _generate, league  # noqa: F401
from tests.test_phone_journey import DESKTOP, PHONE, _login_in_browser, _routes
from tests.test_sports_tournament import _play, _t, cup  # noqa: F401

FOUR = ['Lions', 'Tigers', 'Bears', 'Wolves']
TEAMS = [{'id': f't{i}', 'name': f'Team {c}'} for i, c in enumerate('ABCDEFGH', start=1)]


def _squad(d, reg_id, tag, lead_name=None):
    """A team with a lead and a member who can both sign in."""
    lead, member = f"{_unique(tag + 'lead')}@test.edu", f"{_unique(tag + 'mem')}@test.edu"
    names = (lead_name or f'{tag.title()} Lead', f'{tag.title()} Member')
    for email, name in zip((lead, member), names):
        _user(d['db'], email, 'Student', name=name)
    d['db'].collection('registrations').document(reg_id).update({
        'lead_email': lead, 'lead_name': names[0],
        'members': [{'name': names[0], 'email': lead, 'role': 'Lead'}, {'name': names[1], 'email': member}]})
    return lead, member


def _open(d, event_id, email):
    resp = _login(d['app'], email, 'Student').get(f'/tournament/{event_id}/team')
    return resp.status_code, html_mod.unescape(resp.get_data(as_text=True))


def _part(page, name):
    """One section of the page: <section data-team-…>…</section>."""
    found = re.search(rf'<section[^>]*data-team-{name}\b.*?</section>', page, re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', found.group(0))) if found else ''


def _save(d, event_id, t):
    d['db'].collection('events').document(event_id).update({'tournament': t})


@pytest.fixture
def football(cup):  # noqa: F811
    """Four football teams in a league: the first match day played, the second with times and courts."""
    d = cup
    event_id, ids = d['event'](FOUR)
    d['db'].collection('events').document(event_id).update({'details': {'sport': 'Football', 'format': 'League'}})
    d['owner'].post(f'/tournament/{event_id}/generate', data={'format': 'league', 'sport': 'football'})
    t = _t(d, event_id)
    for m, court in zip([m for m in t['matches'] if m['round'] == 2], ('Ground 1', 'Ground 2')):
        t = sports.update_schedule(t, m['id'], '2030-01-12', '16:30', court)
    _save(d, event_id, t)
    for m in [m for m in t['matches'] if m['round'] == 1]:
        _play(d['owner'], event_id, m, 3, 1)
    return dict(d, event_id=event_id, ids=ids)


# ── Criterion 1: their own next match and results, and nobody else's ─────────

def test_a_member_sees_their_teams_next_match_and_results_and_another_player_theirs(football):
    d, event_id, ids = football, football['event_id'], football['ids']
    t = _t(d, event_id)
    names = sports.names(t)
    for team in ('Lions', 'Bears'):
        lead, member = _squad(d, ids[team], team.lower())
        rival = {m['round']: names[m['away'] if m['home'] == ids[team] else m['home']]
                 for m in t['matches'] if ids[team] in (m['home'], m['away'])}
        mine = {m['round']: m for m in t['matches'] if ids[team] in (m['home'], m['away'])}
        for email in (member, lead):
            status, page = _open(d, event_id, email)
            assert status == 200, page[:300]
            assert re.search(rf'<h1[^>]*>\s*{team}\s*</h1>', page), team
            nxt = _part(page, 'next')
            assert rival[2] in nxt and 'Sat 12 Jan · 4:30 PM' in nxt and mine[2]['venue'] in nxt
            assert rival[1] not in nxt and rival[3] not in nxt
            # Every one of its matches, and no match of two other teams
            cards = re.findall(r'data-team-match="(\w+)"', page)
            assert sorted(cards) == sorted(m['id'] for m in mine.values())
            won = mine[1]['winner'] == ids[team]
            assert f"{'Won' if won else 'Lost'} {'3–1' if won else '1–3'}" in _part(page, 'matches')


def test_a_member_entered_by_usn_alone_opens_the_page(football):
    d, event_id, ids = football, football['event_id'], football['ids']
    email = f"{_unique('usnonly')}@test.edu"
    usn = _unique('1AB23CS').upper()
    _user(d['db'], email, 'Student', name='Usha')
    d['db'].collection('users').document(email).update({'usn': usn})
    d['db'].collection('registrations').document(ids['Tigers']).update({'members': [{'name': 'Usha', 'usn': usn.lower()}]})
    status, page = _open(d, event_id, email)
    assert status == 200 and re.search(r'<h1[^>]*>\s*Tigers\s*</h1>', page)


def test_a_stranger_is_refused(football):
    d, event_id, ids = football, football['event_id'], football['ids']
    _squad(d, ids['Lions'], 'lions')
    stranger = f"{_unique('stranger')}@test.edu"
    _user(d['db'], stranger, 'Student')
    client = _login(d['app'], stranger, 'Student')
    resp = client.get(f'/tournament/{event_id}/team')
    assert resp.status_code == 302 and resp.headers['Location'].endswith(f'/event/{event_id}')
    with client.session_transaction() as s:
        assert any('registered for this event' in text for _, text in s['_flashes'])
    # Nobody signed in, and a cancelled team
    assert '/login' in d['app'].test_client().get(f'/tournament/{event_id}/team').headers['Location']
    lead, _ = _squad(d, ids['Wolves'], 'wolves')
    d['db'].collection('registrations').document(ids['Wolves']).update({'status': 'Cancelled'})
    assert _open(d, event_id, lead)[0] == 302
    # The organiser's staff go to the page they run it from
    resp = d['owner'].get(f'/tournament/{event_id}/team')
    assert resp.status_code == 302 and resp.headers['Location'].endswith(f'/tournament/{event_id}')
    # A fee still due: to the payment page, with the reason
    unpaid, _ = _squad(d, ids['Tigers'], 'tigers')
    d['db'].collection('registrations').document(ids['Tigers']).update({'status': 'Pending Payment'})
    resp = _login(d['app'], unpaid, 'Student').get(f'/tournament/{event_id}/team')
    assert resp.status_code == 302 and resp.headers['Location'].endswith(f"/payment/pay/{ids['Tigers']}")


# ── Which match is next ──────────────────────────────────────────────────────

def test_the_next_match_is_the_earliest_still_to_play():
    t = sports.generate(TEAMS[:4], 'league')
    mine = team_page.matches_of(t, 't1')
    assert len(mine) == 3 and team_page.next_match(t, 't1')['id'] == mine[0]['id']
    # The times decide once they are set, not the order the fixtures were made in
    t = sports.update_schedule(t, mine[0]['id'], '2030-01-14', '09:00', '')
    t = sports.update_schedule(t, mine[1]['id'], '2030-01-12', '15:00', '')
    t = sports.update_schedule(t, mine[2]['id'], '2030-01-12', '11:00', '')
    assert team_page.next_match(t, 't1')['id'] == mine[2]['id']
    # One put off waits behind the others; one being played comes first
    t = sports.postpone(t, mine[2]['id'])
    assert team_page.next_match(t, 't1')['id'] == mine[1]['id']
    assert team_page.next_match(t, 't1', live=[mine[0]['id']])['id'] == mine[0]['id']
    for m in mine:
        t = sports.record_result(t, m['id'], 1, 0)
    assert team_page.next_match(t, 't1') is None and team_page.finished(t, 't1')


def test_a_knockout_says_who_waits_and_who_is_out():
    t = sports.generate(TEAMS[:3], 'knockout')
    first = next(m for m in t['matches'] if m['status'] == 'scheduled' and m['home'] and m['away'])
    bye = next(x['id'] for x in TEAMS[:3] if x['id'] not in (first['home'], first['away']))
    assert all(m['status'] != 'bye' for m in team_page.matches_of(t, bye))      # a bye isn't a match
    assert team_page.next_match(t, bye)['stage'] == 'final'                     # it waits for the winner
    t = sports.record_result(t, first['id'], 2, 0)
    assert team_page.next_match(t, first['away']) is None and team_page.finished(t, first['away'])
    assert not team_page.finished(t, first['home'])
    # Groups: everything played, but the knockout isn't drawn yet, so the team isn't told it is out
    t = sports.generate(TEAMS, 'groups', groups=2, advance=2)
    for m in t['matches']:
        t = sports.record_result(t, m['id'], 2, 1)
    assert team_page.next_match(t, 't1') is None and not team_page.finished(t, 't1')
    t = sports.make_knockout(t)
    through = {x for m in t['matches'] if m['stage'] == 'knockout' for x in (m['home'], m['away'])}
    out = next(x['id'] for x in TEAMS if x['id'] not in through)
    assert team_page.finished(t, out) and not team_page.finished(t, next(x for x in through if x))


def test_the_third_place_match_waits_for_the_other_semi_finals_loser(cup):  # noqa: F811
    d = cup
    event_id, ids = d['event'](FOUR)
    d['db'].collection('events').document(event_id).update({'details': {'sport': 'Football', 'format': 'Knockout'}})
    d['owner'].post(f'/tournament/{event_id}/generate', data={'format': 'knockout', 'sport': 'football', 'third_place': 'yes'})
    semi = next(m for m in _t(d, event_id)['matches'] if m['round'] == 1)
    _play(d['owner'], event_id, semi, 0, 2)
    lead, _member = _squad(d, semi['home'], 'thirds')
    status, page = _open(d, event_id, lead)
    assert status == 200 and 'the loser of the other semi-final' in _part(page, 'next')
    assert 'winner of another match' not in _part(page, 'next')


def test_a_walkover_and_a_withdrawn_team_are_said_in_words():
    t = sports.generate(TEAMS[:4], 'league')
    m = team_page.matches_of(t, 't1')[0]
    t = sports.walkover(t, m['id'], 't1')
    m = next(x for x in t['matches'] if x['id'] == m['id'])
    rival = m['away'] if m['home'] == 't1' else m['home']
    assert services_players.result_for(m, 't1', None) == ('Won', 'by walkover')
    assert services_players.result_for(m, rival, None) == ('Lost', 'by walkover')


# ── The table, the players and the result ────────────────────────────────────

def test_the_place_in_the_table_is_the_tables_own(football):
    d, event_id, ids = football, football['event_id'], football['ids']
    table = sports.standings(_t(d, event_id))
    for team in ('Lions', 'Wolves'):
        lead, _ = _squad(d, ids[team], team.lower())
        _, page = _open(d, event_id, lead)
        place = [r['name'] for r in table].index(team) + 1
        said = _part(page, 'table')
        assert f"{sports._ordinal(place)} of 4" in said
        row = re.search(r'<tr[^>]*table-mine[^>]*>(.*?)</tr>', page, re.S).group(1)
        assert team in row and page.count('table-mine') == 1


def test_no_place_is_claimed_before_a_result_and_each_group_has_its_own_table(cup):  # noqa: F811
    d = cup
    event_id, ids = d['event']([f'Side {c}' for c in 'ABCDEFGH'])
    lead, _ = _squad(d, ids['Side A'], 'sidea')
    status, page = _open(d, event_id, lead)                       # no fixtures yet
    assert status == 200 and 'once the organiser makes them' in page
    d['owner'].post(f'/tournament/{event_id}/generate',
                    data={'format': 'groups', 'sport': 'volleyball', 'groups': '2', 'advance': '2'})
    t = _t(d, event_id)
    letter = next(k for k, members in t['groups'].items() if ids['Side A'] in members)
    _, page = _open(d, event_id, lead)
    said = _part(page, 'table')
    assert f'Group {letter}' in said and '1st of' not in said and 'after the first result' in said
    others = [x['name'] for x in t['teams'] if x['id'] not in t['groups'][letter]]
    assert not [n for n in others if n in said]


def test_kabaddi_shows_the_live_score_and_the_teams_own_players(league):  # noqa: F811
    d, event_id, ids = league
    t = _generate(d, event_id, ids)
    m = t['matches'][0]
    names = sports.names(t)
    lead, member = _squad(d, m['home'], 'raiders', 'Ravi Raider')
    rival, _ = _squad(d, m['away'], 'rivals', 'Tara Tackler')
    live._cache.clear()
    services_players._cache.clear()
    _start(d, event_id, m, [('home', 'raid', 2, 'Ravi Raider'), ('away', 'tackle', None, 'Tara Tackler')])
    services_players._cache.clear()
    for email, own, other, score in ((member, 'Ravi Raider', 'Tara Tackler', '2–1'),
                                     (rival, 'Tara Tackler', 'Ravi Raider', '1–2')):
        _, page = _open(d, event_id, email)
        nxt = re.search(r'<section[^>]*data-team-next.*?</section>', page, re.S).group(0)
        assert f'href="/tournament/live/{event_id}/{m["id"]}"' in nxt
        assert score in _part(page, 'next') and 'Being played now' in _part(page, 'next')
        players = _part(page, 'players')
        assert own in players and other not in players
        assert names[m['home']] in page
    # A sport with no player points has no such section
    football_id, football_ids = d['event'](FOUR)
    d['owner'].post(f'/tournament/{football_id}/generate', data={'format': 'league', 'sport': 'football'})
    lead, _ = _squad(d, football_ids['Lions'], 'lions')
    assert 'data-team-players' not in _open(d, football_id, lead)[1]


def test_the_place_and_the_persons_own_certificate_once_the_results_are_out(cup, monkeypatch):  # noqa: F811
    d = cup
    monkeypatch.setattr('utils_email.send_result_email', lambda *a: True)
    event_id, ids = d['event'](FOUR)
    lead, member = _squad(d, ids['Lions'], 'lions')
    d['owner'].post(f'/tournament/{event_id}/generate', data={'format': 'knockout'})
    for rnd in (1, 2):
        for m in [m for m in _t(d, event_id)['matches'] if m['round'] == rnd]:
            home = m['home'] == ids['Lions'] or ids['Lions'] not in (m['home'], m['away'])
            _play(d['owner'], event_id, m, 5 if home else 2, 2 if home else 5)
    _, page = _open(d, event_id, lead)
    assert 'data-team-result' not in page                                        # the SPOC hasn't published
    d['owner'].post(f'/tournament/{event_id}/publish')
    issued = [{'number': 'SE-1', 'event_id': event_id, 'status': 'valid', 'cert_type': 'winner', 'email': lead},
              {'number': 'SE-2', 'event_id': event_id, 'status': 'revoked', 'cert_type': 'winner', 'email': lead},
              {'number': 'SE-3', 'event_id': 'another', 'status': 'valid', 'cert_type': 'winner', 'email': lead}]
    monkeypatch.setattr('services_certificates.for_person',
                        lambda emails: [c for c in issued if c['email'] in [e.lower() for e in emails]])
    _, page = _open(d, event_id, lead)
    assert '1st place' in _part(page, 'result')
    assert re.findall(r'/certificates/c/(SE-\d)/pdf', page) == ['SE-1']
    _, page = _open(d, event_id, member)                                         # not issued to them yet
    assert '1st place' in _part(page, 'result') and '/certificates/c/' not in page
    assert 'once the organiser issues it' in _part(page, 'result')


# ── Criterion 2: the dashboard's ticket ──────────────────────────────────────

def test_the_dashboards_ticket_for_a_tournament_links_the_page(football, monkeypatch):
    d, event_id, ids = football, football['event_id'], football['ids']
    lead, member = _squad(d, ids['Lions'], 'lions')
    link = f'href="/tournament/{event_id}/team"'

    def dash(email):
        return _login(d['app'], email, 'Student').get('/participant/dashboard').get_data(as_text=True)

    for email in (lead, member):
        page = dash(email)
        actions = page[page.index('data-ticket-actions'):]
        assert link in actions[:actions.index('data-ticket-more')], email
    # Not before the fixtures are made, nor when the organiser left fixtures out, nor for an unpaid seat
    events, regs = d['db'].collection('events'), d['db'].collection('registrations')
    t = _t(d, event_id)
    events.document(event_id).update({'tournament': None})
    assert link not in dash(lead)
    events.document(event_id).update({'tournament': t})
    regs.document(ids['Lions']).update({'status': 'Pending Payment'})
    assert link not in dash(lead)
    regs.document(ids['Lions']).update({'status': 'Confirmed'})
    with monkeypatch.context() as patch:   # undone by itself: monkeypatch.undo() takes the test's database away too
        patch.setattr('services_event_tools.unticked', lambda event, key: key == 'fixtures')
        assert link not in dash(lead)
    # A tournament that is over keeps it, under Past events
    events.document(event_id).update({'status': 'completed'})
    page = dash(lead)
    assert link in page[page.index('class="past-card__title"'):]


# ── On a phone ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize('size', [{'width': 360, 'height': 640}, PHONE, DESKTOP], ids=['360x640', 'phone', 'desktop'])
def test_the_page_fits_the_screen_with_the_next_match_first(football, size):
    d, event_id, ids = football, football['event_id'], football['ids']
    lead, _ = _squad(d, ids['Lions'], 'lions')
    p, browser = headless.chromium()
    try:
        with headless.live_server(d['app']) as server:
            context = browser.new_context(viewport=size)
            _routes(context, server.url)
            page = context.new_page()
            _login_in_browser(page, server.url, lead, 'Student')
            with page.expect_navigation():
                page.click(f'[data-ticket-actions] a[href="/tournament/{event_id}/team"]')
            assert page.url.endswith('/team')
            assert page.evaluate('document.documentElement.scrollWidth') <= size['width']
            nxt, table = (page.locator(f'[data-team-{x}]').bounding_box() for x in ('next', 'table'))
            assert nxt['y'] + 60 < size['height'] * 0.75 and nxt['y'] < table['y'], (nxt, table)
    finally:
        browser.close()
        p.stop()
