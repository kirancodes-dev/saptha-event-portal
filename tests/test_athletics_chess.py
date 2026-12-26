"""
tests/test_athletics_chess.py — UPG-615 (an athletics meet: heats, lanes,
Q and q qualifiers, finals, marks, medals and a medal table) and UPG-616 (a
Swiss-system chess tournament: pairings without rematches, byes, results and
Buchholz tie-breaks).
"""
import datetime

import pytest

import services_athletics as ath
import services_chess as chess
from tests.test_certificate_delivery import _signature, mail  # noqa: F401
from tests.test_integration_flow import _create_event, _login, _unique, _user


def _people(n, teams=('CSE', 'ECE', 'MECH')):
    return ath.people_from([(f'r{i}', {'lead_name': f'Runner {i}', 'department': teams[i % len(teams)]})
                            for i in range(n)])


# ── UPG-615: athletics ─────────────────────────────────────────────────────

def test_events_from_the_wizard_box_and_track_or_field_by_name():
    names = ath.parse_disciplines('100 m, Long jump\n4x100 m relay, long jump, Shot put')
    assert names == ['100 m', 'Long jump', '4x100 m relay', 'Shot put']
    assert [ath.kind_of(n) for n in names] == ['track', 'field', 'track', 'field']
    meet = ath.setup(_people(3), names)
    assert [p['bib'] for p in meet['people'].values()] == ['101', '102', '103']
    assert meet['people']['r1']['team'] == 'ECE'


@pytest.mark.parametrize('text,kind,value', [('12.34', 'track', 12.34), ('1:02.45', 'track', 62.45),
                                              ('1:02:03.4', 'track', 3723.4), ('5.62', 'field', 5.62),
                                              ('11.2s', 'track', 11.2)])
def test_marks_are_read_as_times_or_metres(text, kind, value):
    assert ath.parse_mark(text, kind) == value


@pytest.mark.parametrize('text,kind', [('fast', 'track'), ('1:75.0', 'track'), ('1:02', 'field'), ('-3', 'field')])
def test_impossible_marks_are_refused(text, kind):
    with pytest.raises(ath.AthleticsError):
        ath.parse_mark(text, kind)


def test_more_runners_than_lanes_run_heats_spread_like_a_snake_with_middle_lanes_first():
    meet = ath.draw(ath.setup(_people(19), ['100 m']), 'd1')
    heats = ath.find(meet, 'd1')['rounds'][0]['heats']
    assert [len(h['entries']) for h in heats] == [7, 6, 6]
    assert {e['id'] for e in heats[0]['entries']} >= {'r0', 'r5', 'r6'}     # 1, 6, 7 in the snake
    assert sorted(e['lane'] for e in heats[1]['entries']) == [2, 3, 4, 5, 6, 7]


def test_the_final_takes_q_by_place_and_q_by_time_and_medals_follow_the_final():
    meet = ath.setup(_people(16), ['200 m'])
    meet = ath.draw(meet, 'd1')
    heats = ath.find(meet, 'd1')['rounds'][0]['heats']
    with pytest.raises(ath.AthleticsError):
        ath.make_final(meet, 'd1')                     # heats not entered
    times = {}
    for h in heats:
        marks = {}
        for i, e in enumerate(h['entries']):
            t = 22.0 + i * 0.3 + (0.05 if h['no'] == 2 else 0)
            times[e['id']] = t
            marks[e['id']] = (f'{t:.2f}', '')
        meet = ath.record_marks(meet, 'd1', 0, h['no'], marks)
    meet = ath.record_marks(meet, 'd1', 0, 2, {heats[1]['entries'][-1]['id']: ('', 'DNF')})
    meet = ath.make_final(meet, 'd1')
    final = ath.find(meet, 'd1')['rounds'][1]['heats'][0]
    tags = [e['qualified'] for e in final['entries']]
    assert tags.count('Q') == 4 and tags.count('q') == 2 and len(final['entries']) == 6
    fastest = min(times, key=times.get)
    assert next(e['lane'] for e in final['entries'] if e['id'] == fastest) in (3, 4)   # a middle lane
    assert ath.final_results(ath.find(meet, 'd1')) == []                            # final not run yet
    meet = ath.record_marks(meet, 'd1', 1, 1, {e['id']: (f'{21.5 + i / 10:.2f}', '')
                                                for i, e in enumerate(final['entries'])})
    res = ath.final_results(ath.find(meet, 'd1'))
    assert [r['medal'] for r in res[:4]] == ['gold', 'silver', 'bronze', None]
    with pytest.raises(ath.AthleticsError):
        ath.record_marks(meet, 'd1', 0, 1, {heats[0]['entries'][0]['id']: ('10.0', '')})   # final is in


def test_field_events_rank_the_longest_mark_first_and_ties_share_a_place():
    meet = ath.draw(ath.setup(_people(5), ['Long jump']), 'd1')
    ids = [e['id'] for e in ath.find(meet, 'd1')['rounds'][0]['heats'][0]['entries']]
    meet = ath.record_marks(meet, 'd1', 0, 1, {ids[0]: ('5.10', ''), ids[1]: ('6.02', ''), ids[2]: ('6.02', ''),
                                               ids[3]: ('', 'NM'), ids[4]: ('4.90', '')})
    res = ath.final_results(ath.find(meet, 'd1'))
    assert [(r['id'], r['place']) for r in res] == [(ids[1], 1), (ids[2], 1), (ids[0], 3), (ids[4], 4), (ids[3], None)]
    assert [r['medal'] for r in res] == ['gold', 'gold', 'bronze', None, None]


def test_the_medal_table_counts_golds_first_by_department():
    meet = ath.setup(_people(4, teams=('CSE', 'ECE')), ['100 m', 'Shot put'])
    for did, marks in (('d1', ['11.0', '11.5', '12.0', '12.5']), ('d2', ['9.0', '10.0', '11.0', '12.0'])):
        meet = ath.draw(meet, did)
        ids = [e['id'] for e in ath.find(meet, did)['rounds'][0]['heats'][0]['entries']]
        order = sorted(ids)
        meet = ath.record_marks(meet, did, 0, 1, {x: (marks[order.index(x)], '') for x in ids})
    table = ath.medal_table(meet)
    # 100 m: r0 CSE gold, r1 ECE silver, r2 CSE bronze; shot put: r3 ECE gold, r2 CSE silver, r1 ECE bronze
    assert [(r['name'], r['gold'], r['silver'], r['bronze']) for r in table] == [('CSE', 1, 1, 1), ('ECE', 1, 1, 1)]


def test_a_heat_set_up_that_cant_fit_the_final_is_refused():
    meet = ath.setup(_people(30), ['400 m'])
    with pytest.raises(ath.AthleticsError):
        ath.draw(ath.settings(meet, 'd1', 8, 3, 2), 'd1')     # 4 heats x 3 + 2 > 8 lanes
    with pytest.raises(ath.AthleticsError):
        ath.settings(meet, 'd1', 8, 6, 4)


# ── UPG-616: chess ─────────────────────────────────────────────────────────

def _players(n):
    return [{'id': f'p{i}', 'name': f'Player {i + 1}', 'team': ''} for i in range(n)]


def _play(c, pick):
    rnd = c['rounds'][-1]
    for g in rnd['pairings']:
        if g['black']:
            c = chess.record(c, rnd['no'], g['board'], pick(g))
    return c


def test_round_one_pairs_top_half_against_bottom_half_and_an_odd_player_gets_a_bye():
    c = chess.pair_next(chess.setup(_players(7)))
    games = c['rounds'][0]['pairings']
    pairs = {frozenset((g['white'], g['black'])) for g in games if g['black']}
    assert pairs == {frozenset(p) for p in (('p0', 'p3'), ('p1', 'p4'), ('p2', 'p5'))}
    assert [g['white'] for g in games if g['black'] is None] == ['p6']
    assert chess.suggested_rounds(7) == 3 and chess.suggested_rounds(30) == 5


def test_nobody_meets_the_same_opponent_twice_and_byes_dont_repeat():
    c = chess.setup(_players(9), rounds=5)
    seen, byes = set(), []
    for _ in range(5):
        c = chess.pair_next(c)
        for g in c['rounds'][-1]['pairings']:
            if g['black'] is None:
                byes.append(g['white'])
            else:
                key = frozenset((g['white'], g['black']))
                assert key not in seen
                seen.add(key)
        c = _play(c, lambda g: '1-0' if g['board'] % 2 else '½-½')
    assert len(byes) == len(set(byes)) == 5
    assert chess.finished(c)
    with pytest.raises(chess.ChessError):
        chess.pair_next(c)


def test_a_round_must_be_complete_before_the_next_is_paired_and_results_are_checked():
    c = chess.pair_next(chess.setup(_players(4)))
    with pytest.raises(chess.ChessError):
        chess.pair_next(c)
    with pytest.raises(chess.ChessError):
        chess.record(c, 1, 1, '2-0')
    c = chess.record(c, 1, 1, '1/2-1/2')
    assert c['rounds'][0]['pairings'][0]['result'] == '½-½'


def test_the_top_seed_winning_everything_tops_the_table_and_buchholz_breaks_ties():
    c = chess.setup(_players(4), rounds=3)
    for _ in range(3):
        c = chess.pair_next(c)
        c = _play(c, lambda g: '1-0' if int(g['white'][1:]) < int(g['black'][1:]) else '0-1')
    rows = chess.standings(c)
    assert [r['id'] for r in rows] == ['p0', 'p1', 'p2', 'p3']
    assert [r['points'] for r in rows] == [3, 2, 1, 0]
    assert rows[0]['buchholz'] == 3          # beat players on 2, 1 and 0


# ── Through the pages ──────────────────────────────────────────────────────

@pytest.fixture
def meet_event(real_app):
    flask_app, db = real_app
    spoc, coord, other = (f"{_unique(p)}@test.edu" for p in ('atspoc', 'atcoord', 'atother'))
    _user(db, spoc, 'ClubSPOC')
    _user(db, coord, 'EventCoordinator')
    _user(db, other, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    event_id = _create_event(owner, db, _unique('Meet'), day, team=False)
    db.collection('events').document(event_id).update({
        'category': 'Sports', 'event_type': 'athletics',
        'staff': [{'name': 'Ay', 'email': coord, 'role': 'EventCoordinator'}],
        'details': {'disciplines': '100 m, Long jump'}})
    for i in range(10):
        db.collection('registrations').document(_unique('REG')).set({
            'event_id': event_id, 'lead_name': f'Athlete {i}', 'department': ('CSE', 'ECE')[i % 2],
            'lead_email': f"{_unique('ath')}@test.edu", 'status': 'Confirmed',
            'registered_at': f'2026-10-01 10:00:{i:02d}'})
    return {'app': flask_app, 'db': db, 'owner': owner, 'event_id': event_id,
            'coord': _login(flask_app, coord, 'EventCoordinator'), 'other': _login(flask_app, other, 'ClubSPOC')}


def _ev(d):
    return d['db'].collection('events').document(d['event_id']).get().to_dict()


def test_an_athletics_meet_through_the_pages(meet_event):
    d, eid = meet_event, meet_event['event_id']
    html = d['owner'].get(f'/athletics/{eid}').get_data(as_text=True)
    assert '100 m, Long jump' in html                                  # from the wizard's details
    d['owner'].post(f'/athletics/{eid}/setup', data={'events': '100 m, Long jump'})
    meet = _ev(d)['athletics']
    assert len(meet['people']) == 10 and [x['kind'] for x in meet['disciplines']] == ['track', 'field']
    d['owner'].post(f'/athletics/{eid}/d1/draw')
    heats = _ev(d)['athletics']['disciplines'][0]['rounds'][0]['heats']
    assert len(heats) == 2                                            # 10 runners, 8 lanes
    for h in heats:
        data = {'athlete': [e['id'] for e in h['entries']]}
        for i, e in enumerate(h['entries']):
            data[f"mark_{e['id']}"] = f'{11 + i / 10 + h["no"] / 100:.2f}'
        d['coord'].post(f"/athletics/{eid}/d1/0/{h['no']}/marks", data=data)   # the coordinator enters marks
    assert d['coord'].post(f'/athletics/{eid}/d1/final').status_code == 403   # drawing is the SPOC's
    d['owner'].post(f'/athletics/{eid}/d1/final')
    final = _ev(d)['athletics']['disciplines'][0]['rounds'][1]['heats'][0]
    data = {'athlete': [e['id'] for e in final['entries']]}
    for i, e in enumerate(final['entries']):
        data[f"mark_{e['id']}"] = f'{10.8 + i / 10:.2f}'
    d['coord'].post(f'/athletics/{eid}/d1/1/1/marks', data=data)
    # A bad mark is refused and nothing changes
    d['coord'].post(f'/athletics/{eid}/d1/1/1/marks', data={'athlete': [final['entries'][0]['id']],
                                                              f"mark_{final['entries'][0]['id']}": 'quick'})
    assert ath.final_results(_ev(d)['athletics']['disciplines'][0])[0]['mark'] == pytest.approx(10.8)
    public = d['app'].test_client().get(f'/athletics/results/{eid}')
    assert public.status_code == 200
    text = public.get_data(as_text=True)
    assert 'Medal table' in text and '10.80' in text and 'Gold' in text
    assert 'Athletics start lists' in d['app'].test_client().get(f'/event/{eid}').get_data(as_text=True)
    assert d['other'].get(f'/athletics/{eid}').status_code == 403
    assert d['other'].post(f'/athletics/{eid}/d1/draw').status_code == 403
    assert d['owner'].get(f'/athletics/{eid}').status_code == 200


def _final(rid_marks, kind='field'):
    entries = [{'id': rid, 'lane': i, 'mark': mark, 'status': ''} for i, (rid, mark) in enumerate(rid_marks, 1)]
    return [{'stage': 'final', 'heats': [{'no': 1, 'entries': entries}]}]


def test_a_medal_winners_line_names_every_medal_and_stays_short_enough():
    def meet(names):
        return {'disciplines': [{'id': f'd{i}', 'name': n, 'kind': 'field', 'lanes': 8,
                                 'rounds': _final([('a', 9.0), ('b', 8.0), ('c', 7.0), ('e', 6.0)])}
                                for i, n in enumerate(names)]}
    two = meet(['Long jump', 'Shot put'])
    two['disciplines'][1]['rounds'] = _final([('b', 9.0), ('a', 8.0), ('e', 7.0)])
    lines = ath.medal_wording(two)
    assert lines['a'] == 'for winning gold in Long jump and silver in Shot put at'
    assert lines['b'] == 'for winning gold in Shot put and silver in Long jump at'      # gold first
    assert lines['c'] == 'for winning bronze in Long jump at' and lines['e'] == 'for winning bronze in Shot put at'
    many = ath.medal_wording(meet([f'Long jump for the under {n} group' for n in range(17, 25)]))
    assert many['a'] == 'for winning 8 gold medals at'
    assert ath.unfinished(two) == [] and ath.unfinished(meet([])) == []
    two['disciplines'][0]['rounds'][0]['heats'][0]['entries'][0]['mark'] = None
    assert ath.unfinished(two) == ['Long jump']


def test_the_medal_winners_get_one_certificate_naming_their_medals(meet_event, mail):  # noqa: F811
    """From the event's creation to the certificates (UPG-349's athletics part)."""
    import services_certificates as certs
    import services_signatories
    d, eid = meet_event, meet_event['event_id']
    d['owner'].post(f'/athletics/{eid}/setup', data={'events': 'Long jump, Shot put'})

    def enter(disc, order):
        d['owner'].post(f'/athletics/{eid}/{disc}/draw')
        entries = next(x for x in _ev(d)['athletics']['disciplines'] if x['id'] == disc)['rounds'][0]['heats'][0]['entries']
        ids = sorted((e['id'] for e in entries), key=lambda x: _ev(d)['athletics']['people'][x]['bib'])
        d['coord'].post(f'/athletics/{eid}/{disc}/0/1/marks', data=dict(
            {'athlete': ids}, **{f'mark_{x}': f'{9 - order.index(i) / 10 if i in order else 3:.2f}'
                                 for i, x in enumerate(ids)}))

    def merit():
        return {c['name']: c for c in certs.for_event(eid) if c['cert_type'] == 'merit'}

    enter('d1', [0, 1, 2])
    page = d['owner'].get(f'/athletics/{eid}').get_data(as_text=True)
    assert 'data-medal-certificates-wait' in page and 'Still open: Shot put' in page
    d['owner'].post(f'/athletics/{eid}/certificates')
    assert not merit()                                            # not before every final is in
    enter('d2', [1, 3, 0])
    d['db'].collection('events').document(eid).update({'status': 'completed'})      # over, with a signatory
    services_signatories.add(d['db'], eid, name='Dr. A. Kumar', title='Principal', image=_signature(), actor='test')
    assert 'data-medal-certificates>' in d['owner'].get(f'/athletics/{eid}').get_data(as_text=True)
    for who in ('coord', 'other'):
        assert d[who].post(f'/athletics/{eid}/certificates').status_code == 403
    assert not merit()
    d['owner'].post(f'/athletics/{eid}/certificates')
    got = merit()
    assert {n: c['data']['phrase'] for n, c in got.items()} == {
        'Athlete 0': 'for winning gold in Long jump and bronze in Shot put at',
        'Athlete 1': 'for winning gold in Shot put and silver in Long jump at',
        'Athlete 2': 'for winning bronze in Long jump at', 'Athlete 3': 'for winning silver in Shot put at'}
    number = got['Athlete 1']['number']
    assert 'Athlete 1' in d['app'].test_client().get(f'/verify/{number}').get_data(as_text=True)
    d['owner'].post(f'/athletics/{eid}/certificates')             # a second press gives nobody a second one
    assert {c['number'] for c in merit().values()} == {c['number'] for c in got.values()}


def test_a_chess_swiss_through_the_pages(meet_event):
    d, eid = meet_event, meet_event['event_id']
    assert 'rounds find a clear winner' in d['owner'].get(f'/chess/{eid}').get_data(as_text=True)
    d['owner'].post(f'/chess/{eid}/setup', data={'rounds': '4'})
    assert _ev(d)['chess']['rounds_planned'] == 4
    d['coord'].post(f'/chess/{eid}/pair')
    c = _ev(d)['chess']
    games = c['rounds'][0]['pairings']
    assert len(games) == 5
    d['coord'].post(f'/chess/{eid}/pair')                             # results first: refused
    assert len(_ev(d)['chess']['rounds']) == 1
    d['coord'].post(f'/chess/{eid}/result', data={'round': '1', **{f"board_{g['board']}": '1-0' for g in games}})
    d['coord'].post(f'/chess/{eid}/pair')
    assert len(_ev(d)['chess']['rounds']) == 2
    public = d['app'].test_client().get(f'/chess/standings/{eid}').get_data(as_text=True)
    assert 'Buchholz' in public and 'Round 2' in public
    # Starting again needs the box ticked
    d['owner'].post(f'/chess/{eid}/setup', data={'rounds': '3'})
    assert _ev(d)['chess']['rounds_planned'] == 4
    assert d['other'].post(f'/chess/{eid}/pair').status_code == 403
    assert d['owner'].get(f'/chess/{eid}').status_code == 200


def test_the_spoc_dashboard_links_each_sport_to_its_own_tools(meet_event):
    d, eid = meet_event, meet_event['event_id']
    page = d['owner'].get('/spoc/dashboard').get_data(as_text=True)
    assert f'href="/athletics/{eid}"' in page
    assert f'href="/tournament/{eid}"' not in page          # athletics has no bracket
    d['db'].collection('events').document(eid).update({'event_type': 'sports_individual',
                                                       'details': {'sport': 'Chess'}})
    page = d['owner'].get('/spoc/dashboard').get_data(as_text=True)
    assert f'href="/chess/{eid}"' in page and f'href="/athletics/{eid}"' not in page


def test_two_or_three_players_get_rounds_they_can_actually_play():
    """Found 2026-12-14 by the home page review: the suggested 3 rounds were more
    than 2 players can play, so a 2-player tournament couldn't be set up."""
    import services_chess
    assert services_chess.suggested_rounds(2) == 1
    assert services_chess.suggested_rounds(3) == 3 and services_chess.suggested_rounds(4) == 3
    assert services_chess.suggested_rounds(16) == 4 and services_chess.suggested_rounds(1000) == 9
    two = services_chess.setup([{'id': 'a', 'name': 'A'}, {'id': 'b', 'name': 'B'}])
    assert two['rounds_planned'] == 1
