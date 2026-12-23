"""
tests/test_cultural_stage.py — UPG-598..UPG-602: cultural competitions on the day.
The running order (a reproducible draw of lots, registration order, by hand)
with slots; backstage control (on stage, done, no-show, back to waiting) with
the time on stage and a penalty that comes off the act's score on every
board; the public line-up with who is on stage and who is next; each act's
performance details; the judges' printable score sheet; special awards and
their certificates.
"""
import datetime

import pytest

import services_cultural as sc
import services_leaderboard
from tests.test_certificate_delivery import mail  # noqa: F401  (fixture)
from tests.test_certificate_issuing import _flash, site  # noqa: F401  (fixture)
from tests.test_integration_flow import _create_event, _login, _unique, _user


def _people(n):
    return [{'id': f'r{i}', 'name': f'Act {chr(65 + i)}', 'registered_at': f'2026-10-01 10:00:{i:02d}'}
            for i in range(n)]


T0 = datetime.datetime(2026, 12, 20, 4, 30, tzinfo=datetime.timezone.utc)   # 10:00 IST


# ── Running order ───────────────────────────────────────────────────────────

def test_a_draw_of_lots_is_reproducible_from_its_number_and_covers_every_act():
    one = sc.build(_people(8), 'draw', seed='fest26')
    two = sc.build(list(reversed(_people(8))), 'draw', seed='fest26')
    assert [a['id'] for a in one['acts']] == [a['id'] for a in two['acts']]
    assert sorted(a['id'] for a in one['acts']) == [f'r{i}' for i in range(8)]
    assert one['seed'] == 'fest26'
    other = sc.build(_people(8), 'draw', seed='other1')
    assert [a['id'] for a in other['acts']] != [a['id'] for a in one['acts']]
    assert sc.build(_people(3), 'draw')['seed']                     # a number is always recorded


def test_registration_order_and_slots_with_changeover():
    s = sc.build(_people(3), 'registration', start='10:00', minutes=5, changeover=2)
    assert [(a['name'], a['slot']) for a in s['acts']] == [('Act A', '10:00'), ('Act B', '10:07'),
                                                            ('Act C', '10:14')]
    with pytest.raises(sc.StageError):
        sc.build(_people(3), 'registration', start='25:00', minutes=5)
    with pytest.raises(sc.StageError):
        sc.build(_people(3), 'registration', start='10:00', minutes=0)
    with pytest.raises(sc.StageError):
        sc.build([], 'draw')
    with pytest.raises(sc.StageError):
        sc.build(_people(2), 'alphabetical')


def test_moving_an_act_reslots_the_order_and_new_registrations_join_at_the_end():
    s = sc.build(_people(3), 'registration', start='10:00', minutes=5, changeover=0)
    s = sc.move(s, 'r2', 1)
    assert [(a['id'], a['slot']) for a in s['acts']] == [('r2', '10:00'), ('r0', '10:05'), ('r1', '10:10')]
    assert s['order_method'] == 'manual'
    people = _people(4)[1:]                                           # r0 cancelled, r3 new
    s, added, removed = sc.sync(s, people)
    assert [a['id'] for a in s['acts']] == ['r2', 'r1', 'r3'] and added == ['Act D'] and removed == ['Act A']
    assert s['acts'][-1]['slot'] == '10:10'


# ── On the day ──────────────────────────────────────────────────────────────

def test_one_act_on_stage_at_a_time_and_the_next_call_finishes_the_last():
    s = sc.build(_people(3), 'registration')
    s, finished = sc.start_act(s, 'r0', now=T0)
    assert finished is None and sc.now_next(s)['on_stage']['id'] == 'r0'
    assert sc.now_next(s)['next']['id'] == 'r1' and sc.now_next(s)['after']['id'] == 'r2'
    s, finished = sc.start_act(s, 'r1', now=T0 + datetime.timedelta(minutes=4))
    assert finished['id'] == 'r0' and finished['seconds'] == 240
    assert [a['status'] for a in s['acts']] == ['done', 'on_stage', 'waiting']
    with pytest.raises(sc.StageError):
        sc.start_act(s, 'r0', now=T0)                                  # performed already
    with pytest.raises(sc.StageError):
        sc.finish_act(s, 'r2', now=T0)                                 # not on stage


@pytest.mark.parametrize('seconds,penalty', [(300, 0), (320, 0), (331, 2), (390, 2), (391, 4), (600, 10)])
def test_going_over_the_limit_past_the_grace_costs_points_per_started_minute(seconds, penalty):
    assert sc.penalty_for(seconds, 300, 30, 2)[1] == penalty
    assert sc.penalty_for(seconds, 0, 30, 2) == (0, 0.0)              # no limit, no penalty


def test_finishing_an_act_records_its_time_and_penalty():
    s = sc.set_rules(sc.build(_people(2), 'registration'), 30, 2)
    s, _ = sc.start_act(s, 'r0', 300, now=T0)
    s, act = sc.finish_act(s, 'r0', 300, now=T0 + datetime.timedelta(minutes=7))
    assert (act['seconds'], act['overrun'], act['penalty']) == (420, 120, 4)
    s = sc.reset(s, 'r0')
    assert s['acts'][0]['status'] == 'waiting' and s['acts'][0]['penalty'] == 0


def test_a_no_show_loses_its_slot_and_can_be_undone():
    s = sc.build(_people(3), 'registration', start='10:00', minutes=5, changeover=0)
    s = sc.no_show(s, 'r0')
    assert [a['slot'] for a in s['acts']] == ['', '10:00', '10:05']
    assert sc.now_next(s)['next']['id'] == 'r1' and sc.now_next(s)['done'] == 1
    s = sc.reset(s, 'r0')
    assert [a['slot'] for a in s['acts']] == ['10:00', '10:05', '10:10']


def test_a_penalty_comes_off_the_average_judge_score_on_every_board():
    reg = {'scores': {'j1': {'total': 30}, 'j2': {'total': 34}}}
    assert services_leaderboard.score_of(reg) == (32.0, 2)
    assert services_leaderboard.score_of(dict(reg, penalty=4)) == (28.0, 2)
    assert services_leaderboard.score_of(dict(reg, penalty='junk')) == (32.0, 2)
    assert services_leaderboard.score_of({'penalty': 4}) == (None, 0)
    rows = services_leaderboard.rank([dict(reg, id='a', team_name='A', penalty=5),
                                      dict(reg, id='b', team_name='B', penalty=1)])
    assert [r['id'] for r in rows][:2] == ['b', 'a']


# ── Performance details and the score sheet ─────────────────────────────────

def test_performance_details_are_checked_against_the_time_limit_and_the_link():
    p = sc.performance_from_form({'title': '  Jai Ho ', 'minutes': '4.5', 'track_link': 'https://drive.google.com/x'},
                                 300)
    assert p['title'] == 'Jai Ho' and p['minutes'] == 4.5
    for bad in ({'title': ''}, {'title': 'x', 'minutes': '6'}, {'title': 'x', 'minutes': 'abc'},
                {'title': 'x', 'track_link': 'javascript:alert(1)'}, {'title': 'x', 'track_link': 'drive.google'}):
        with pytest.raises(sc.StageError):
            sc.performance_from_form(bad, 300)


def test_the_score_sheet_uses_the_events_criteria_else_the_disciplines():
    assert sc.criteria({'details': {'discipline': 'Dance'}})[0] == ('Choreography', 10.0)
    assert sc.criteria({'judging_criteria': [{'name': 'Voice', 'max_score': 20}]}) == [('Voice', 20.0)]
    assert sc.criteria({}) and sc.criteria({'details': {'discipline': 'Other'}})


def test_awards_name_one_act_each_and_can_be_removed():
    s = sc.build(_people(2), 'registration')
    s = sc.set_award(s, 'Best costume', 'r1')
    s = sc.set_award(s, 'best costume', 'r0')                          # one act per award
    assert sc.awards_named(s) == [{'title': 'best costume', 'id': 'r0', 'name': 'Act A'}]
    assert sc.set_award(s, 'Best costume', '')['awards'] == []
    with pytest.raises(sc.StageError):
        sc.set_award(s, 'Best costume', 'nobody')


# ── Through the routes ──────────────────────────────────────────────────────

@pytest.fixture
def show(real_app):
    flask_app, db = real_app
    spoc, coord, other, judge = (f"{_unique(p)}@test.edu" for p in ('stspoc', 'stcoord', 'stother', 'stjudge'))
    lead, stranger = f"{_unique('dancer')}@test.edu", f"{_unique('stranger')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    _user(db, coord, 'EventCoordinator')
    _user(db, other, 'ClubSPOC')
    _user(db, judge, 'Judge')
    _user(db, lead, 'Student')
    _user(db, stranger, 'Student')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    event_id = _create_event(owner, db, _unique('Dance Off'), day, team=True)
    db.collection('events').document(event_id).update({
        'category': 'Cultural', 'event_type': 'cultural_competition',
        'staff': [{'name': 'Cee', 'email': coord, 'role': 'EventCoordinator'},
                  {'name': 'Jay', 'email': judge, 'role': 'Judge'}],
        'details': {'discipline': 'Dance', 'performance_size': 'Group', 'time_limit_minutes': '5'}})
    for i, name in enumerate(['Nritya', 'Groove Gang', 'Step Up', 'Tandav']):
        rid = _unique('REG')
        db.collection('registrations').document(rid).set({
            'event_id': event_id, 'team_name': name, 'lead_name': f'{name} lead',
            'lead_email': lead if i == 0 else f"{_unique('cap')}@test.edu", 'status': 'Confirmed',
            'registered_at': f'2026-10-01 10:00:{i:02d}'})
    regs = [p['id'] for p in sc.performers(db, event_id)]      # the database's own ids, in registration order
    return {'app': flask_app, 'db': db, 'owner': owner, 'event_id': event_id, 'regs': regs,
            'coord': _login(flask_app, coord, 'EventCoordinator'), 'other': _login(flask_app, other, 'ClubSPOC'),
            'judge': _login(flask_app, judge, 'Judge'), 'lead': _login(flask_app, lead, 'Student'),
            'stranger': _login(flask_app, stranger, 'Student')}


def _stage(d):
    return d['db'].collection('events').document(d['event_id']).get().to_dict().get('stage') or {}


def _reg(d, rid):
    return d['db'].collection('registrations').document(rid).get().to_dict()


def test_the_organiser_makes_a_drawn_running_order_and_only_staff_see_the_stage(show):
    d, eid = show, show['event_id']
    page = d['owner'].get(f'/cultural/{eid}')
    assert page.status_code == 200 and 'No running order yet' in page.get_data(as_text=True)
    assert d['other'].get(f'/cultural/{eid}').status_code == 403
    assert d['lead'].get(f'/cultural/{eid}').status_code == 403
    assert d['coord'].post(f'/cultural/{eid}/order', data={'method': 'draw'}).status_code == 403
    d['owner'].post(f'/cultural/{eid}/order', data={'method': 'draw', 'seed': 'fest26', 'start': '10:00',
                                                    'minutes': '5', 'changeover': '2'})
    s = _stage(d)
    assert s['seed'] == 'fest26' and len(s['acts']) == 4 and s['acts'][1]['slot'] == '10:07'
    assert [a['id'] for a in s['acts']] == sc.draw(d['regs'], 'fest26')
    d['owner'].post(f'/cultural/{eid}/order', data={'method': 'registration'})      # no tick: kept
    assert _stage(d)['seed'] == 'fest26'
    html = d['owner'].get(f'/cultural/{eid}').get_data(as_text=True)
    assert 'Running order' in html and 'Call ' in html and 'draw number <strong>fest26' in html
    assert d['coord'].get(f'/cultural/{eid}').status_code == 200
    dash = d['owner'].get('/spoc/dashboard').get_data(as_text=True)
    assert f'/cultural/{eid}' in dash and 'Stage Manager' in dash


def test_backstage_runs_the_show_and_a_late_finish_costs_points_on_the_leaderboard(show):
    d, eid = show, show['event_id']
    d['owner'].post(f'/cultural/{eid}/order', data={'method': 'registration'})
    d['owner'].post(f'/cultural/{eid}/rules', data={'grace_seconds': '30', 'penalty_per_minute': '2'})
    first, second = d['regs'][0], d['regs'][1]
    assert d['coord'].post(f'/cultural/{eid}/act/{first}/start').status_code == 302
    assert sc.now_next(_stage(d))['on_stage']['id'] == first
    s = _stage(d)                               # seven minutes on a five-minute limit
    s['acts'][0]['started_at'] = (datetime.datetime.now(datetime.timezone.utc)
                                  - datetime.timedelta(minutes=7)).isoformat(timespec='seconds')
    d['db'].collection('events').document(eid).update({'stage': s})
    d['coord'].post(f'/cultural/{eid}/act/{second}/start')          # calling the next finishes the first
    s = _stage(d)
    assert s['acts'][0]['status'] == 'done' and s['acts'][0]['penalty'] == 4
    assert _reg(d, first)['penalty'] == 4
    d['db'].collection('registrations').document(first).update({'scores': {'j': {'total': 30}}})
    assert services_leaderboard.score_of(dict(_reg(d, first)))[0] == 26
    d['coord'].post(f'/cultural/{eid}/act/{second}/finish')
    d['coord'].post(f"/cultural/{eid}/act/{d['regs'][2]}/no-show")
    s = _stage(d)
    assert [a['status'] for a in s['acts']] == ['done', 'done', 'no_show', 'waiting']
    d['owner'].post(f'/cultural/{eid}/act/{first}/reset')
    assert _reg(d, first)['penalty'] == 0
    d['coord'].post(f"/cultural/{eid}/act/{d['regs'][3]}/move", data={'direction': 'up'})
    assert [a['id'] for a in _stage(d)['acts']].index(d['regs'][3]) == 2
    assert d['other'].post(f'/cultural/{eid}/act/{first}/start').status_code == 403
    assert d['owner'].post(f'/cultural/{eid}/act/{first}/explode').status_code == 404


def test_the_public_line_up_shows_who_is_on_and_next_and_awards_only_when_shown(show):
    d, eid = show, show['event_id']
    public = d['app'].test_client()
    assert 'Running order not out yet' in public.get(f'/cultural/lineup/{eid}').get_data(as_text=True)
    d['owner'].post(f'/cultural/{eid}/order', data={'method': 'registration', 'start': '18:00', 'minutes': '5'})
    d['owner'].post(f"/cultural/{eid}/act/{d['regs'][0]}/start")
    html = public.get(f'/cultural/lineup/{eid}').get_data(as_text=True)
    assert 'On stage now' in html and 'Nritya' in html and 'Groove Gang' in html and 'http-equiv="refresh"' in html
    d['owner'].post(f'/cultural/{eid}/awards', data={'title': 'Best choreography', 'act': d['regs'][1]})
    assert 'Best choreography' not in public.get(f'/cultural/lineup/{eid}').get_data(as_text=True)
    d['owner'].post(f'/cultural/{eid}/awards', data={'show': 'yes'})
    assert 'Best choreography' in public.get(f'/cultural/lineup/{eid}').get_data(as_text=True)
    assert d['coord'].post(f'/cultural/{eid}/awards', data={'show': 'no'}).status_code == 403
    event_page = public.get(f'/event/{eid}').get_data(as_text=True)
    assert f'/cultural/lineup/{eid}' in event_page and 'On stage now' in event_page
    d['db'].collection('events').document(eid).update({'status': 'draft'})
    assert public.get(f'/cultural/lineup/{eid}').status_code == 404


def test_a_performer_fills_in_what_they_perform_and_strangers_cannot(show):
    d, eid, rid = show, show['event_id'], show['regs'][0]
    url = f'/cultural/{eid}/entry/{rid}'
    assert d['stranger'].get(url).status_code == 403
    assert d['lead'].get(url).status_code == 200
    bad = d['lead'].post(url, data={'title': 'Jai Ho', 'minutes': '7'})
    assert bad.status_code == 400 and 'time limit' in bad.get_data(as_text=True)
    d['lead'].post(url, data={'title': 'Jai Ho', 'artist': 'A. R. Rahman', 'minutes': '4.5',
                              'track_link': 'https://drive.google.com/file/abc', 'props': '2 mics'})
    assert _reg(d, rid)['performance']['title'] == 'Jai Ho'
    dash = d['lead'].get('/participant/dashboard').get_data(as_text=True)
    assert url in dash and 'My performance' in dash
    d['owner'].post(f'/cultural/{eid}/order', data={'method': 'registration'})
    staff = d['owner'].get(f'/cultural/{eid}').get_data(as_text=True)
    assert 'Jai Ho' in staff and 'Props: 2 mics' in staff
    assert 'act <strong>1</strong>' in d['lead'].get(url).get_data(as_text=True)
    d['owner'].post(f'/cultural/{eid}/act/{rid}/start')
    d['lead'].post(url, data={'title': 'Something else'})
    assert _reg(d, rid)['performance']['title'] == 'Jai Ho'                # locked once on stage
    assert d['lead'].get(f"/cultural/{eid}/entry/{_unique('nope')}").status_code == 404


def test_judges_and_staff_print_the_score_sheet_in_running_order(show):
    d, eid = show, show['event_id']
    d['owner'].post(f'/cultural/{eid}/order', data={'method': 'draw', 'seed': 'sheet1'})
    html = d['judge'].get(f'/cultural/{eid}/score-sheet').get_data(as_text=True)
    assert 'Choreography' in html and 'Synchronisation' in html and '/ 40' in html
    names = {r: _reg(d, r)['team_name'] for r in d['regs']}
    order = [names[i] for i in sc.draw(d['regs'], 'sheet1')]
    assert [html.index(n) for n in order] == sorted(html.index(n) for n in order)
    assert d['coord'].get(f'/cultural/{eid}/score-sheet').status_code == 200
    assert d['stranger'].get(f'/cultural/{eid}/score-sheet').status_code == 403


def test_new_registrations_are_added_to_the_order_on_request(show):
    d, eid = show, show['event_id']
    d['owner'].post(f'/cultural/{eid}/order', data={'method': 'registration'})
    d['db'].collection('registrations').document(_unique('REG')).set({
        'event_id': eid, 'team_name': 'Late Comers', 'lead_name': 'L', 'lead_email': 'l@test.edu',
        'status': 'Confirmed', 'registered_at': '2026-10-02 09:00:00'})
    d['db'].collection('registrations').document(d['regs'][1]).update({'status': 'Cancelled'})
    assert 'new registration' in d['owner'].get(f'/cultural/{eid}').get_data(as_text=True)
    d['coord'].post(f'/cultural/{eid}/sync')
    late = [p['id'] for p in sc.performers(d['db'], eid) if p['name'] == 'Late Comers'][0]
    ids = [a['id'] for a in _stage(d)['acts']]
    assert ids[-1] == late and d['regs'][1] not in ids


def test_a_special_award_becomes_special_mention_certificates_for_the_act(site, mail):  # noqa: F811
    import services_certificates as certs
    d = site
    event_id = d['event'](event_type='cultural_competition', details={'discipline': 'Dance'})
    d['reg'](event_id, 'Mira Lead', team_name='Nritya',
             members=[{'name': 'Sam Member', 'email': 'sam.member@test.edu', 'attendance': 'Present'}])
    d['reg'](event_id, 'Other Lead', team_name='Groove')
    d['owner'].post(f'/cultural/{event_id}/order', data={'method': 'registration'})
    act = next(a for a in d['db'].collection('events').document(event_id).get().to_dict()['stage']['acts']
               if a['name'] == 'Nritya')
    d['owner'].post(f'/cultural/{event_id}/awards', data={'title': 'Best choreography', 'act': act['id']})
    assert d['other'].post(f'/cultural/{event_id}/awards/certificates',
                           data={'title': 'Best choreography'}).status_code == 403
    d['owner'].post(f'/cultural/{event_id}/awards/certificates', data={'title': 'Best choreography'})
    assert '2 certificate(s) issued' in _flash(d['owner'])
    issued = {c['name']: c for c in certs.for_event(event_id) if c['cert_type'] == 'special_mention'}
    assert set(issued) == {'Mira Lead', 'Sam Member'}
    d['owner'].post(f'/cultural/{event_id}/awards/certificates', data={'title': 'Best choreography'})
    assert '2 already had one' in _flash(d['owner'])


def test_backstage_is_told_who_the_judges_cannot_mark_yet(show):
    """UPG-696: judges see only the acts that are checked in, so backstage is
    told while the act can still be sent to the desk, and where the scanner is."""
    from services_registration_state import today
    d, eid = show, show['event_id']
    event = d['db'].collection('events').document(eid)
    first, second = d['regs'][0], d['regs'][1]
    d['owner'].post(f'/cultural/{eid}/order', data={'method': 'registration'})

    def page(who='owner'):
        html = d[who].get(f'/cultural/{eid}').get_data(as_text=True)
        cards = html[html.index('id="now"'):html.index('id="order"')]
        rows = {rid: html[html.index(f'id="act-{rid}"'):].split('</tr>')[0] for rid in d['regs']}
        return html, cards, {rid for rid, row in rows.items() if 'Not checked in' in row}
    assert 'Not checked in' not in page()[0]                     # days before: nobody can be checked in yet
    event.update({'date': today().isoformat()})
    html, cards, told = page()
    assert told == set(d['regs']) and cards.count("Not checked in: the judges can't mark this act yet") == 1  # up next
    assert "The judges can't mark an act until it is checked in." in html and html.count(f'href="/spoc/scan/{eid}"') == 5
    assert f'href="/spoc/scan/{eid}"' in cards and f'href="/coordinator/scan/{eid}"' in page('coord')[1]
    assert d['coord'].get(f'/coordinator/scan/{eid}').status_code == 200

    d['db'].collection('registrations').document(first).update({'attendance': 'Present'})
    d['coord'].post(f'/cultural/{eid}/act/{first}/start')
    html, cards, told = page('coord')
    assert first not in told and cards.count('Not checked in') == 1                  # on stage: gone; up next: still told
    d['db'].collection('registrations').document(second).update({'attendance': 'Present'})
    assert 'Not checked in' not in page()[1] and page()[2] == set(d['regs'][2:])
    d['coord'].post(f'/cultural/{eid}/act/{d["regs"][2]}/no-show')                   # nobody to check in
    assert page()[2] == {d['regs'][3]}

    event.update({'tools': ['running_order']})                                       # no judges at this event
    assert 'Not checked in' not in page()[0]


def test_an_act_with_two_awards_has_a_certificate_for_each(site, mail):  # noqa: F811
    """UPG-698: the second award's certificates were refused as "already had one"."""
    import services_certificates as certs
    d = site
    event_id = d['event'](event_type='cultural_competition', details={'discipline': 'Dance'})
    d['reg'](event_id, 'Mira Lead', team_name='Nritya',
             members=[{'name': 'Sam Member', 'email': _unique('sam') + '@test.edu', 'attendance': 'Present'}])
    d['owner'].post(f'/cultural/{event_id}/order', data={'method': 'registration'})
    act = d['db'].collection('events').document(event_id).get().to_dict()['stage']['acts'][0]
    person = next(p for p in certs.registered_people(d['db'], event_id) if p['lead'])

    def issue(title):
        d['owner'].post(f'/cultural/{event_id}/awards/certificates', data={'title': title})
        return _flash(d['owner'])

    def mentions():
        return sorted((c['name'], c['data']['phrase'], c['number'], c['version'], c['pdf_sha256'])
                      for c in certs.for_event(event_id) if c['cert_type'] == 'special_mention')
    # one the lead was given before this fix, when a person had one special mention at most
    old = certs.award(d['db'], event_id, person['person_key'], 'special_mention', 'for Best choreography in')
    before = mentions()
    for title in ('Best choreography', 'Best costume'):
        d['owner'].post(f'/cultural/{event_id}/awards', data={'title': title, 'act': act['id']})
    assert '1 certificate(s) issued' in issue('Best choreography') and '2 certificate(s) issued' in issue('Best costume')
    after = mentions()
    assert [c[:2] for c in after] == [(name, f'for {title} in') for name in ('Mira Lead', 'Sam Member')
                                      for title in ('Best choreography', 'Best costume')]
    assert before[0] in after and len({c[2] for c in after}) == 4            # the one already issued hasn't changed

    assert '0 certificate(s) issued' in issue('Best costume') and '2 already had one' in issue('Best choreography')
    assert mentions() == after                                               # no copies
    _user(d['db'], old['email'], 'Student')
    page = _login(d['app'], old['email'], 'Student').get('/certificates/mine').get_data(as_text=True)
    assert 'for Best costume in' in page and 'for Best choreography in' in page
