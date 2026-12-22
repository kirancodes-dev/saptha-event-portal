"""
tests/test_tech_challenges.py — UPG-608: the challenge board (CTF flags and
coding-contest answers) with a live scoreboard.
"""
import csv
import datetime
import io
import uuid

import pytest

import services_tech
import services_tech_challenges as ch
from tests.test_integration_flow import _create_event, _login, _unique, _user

T0 = datetime.datetime(2030, 5, 5, 10, 0, tzinfo=datetime.timezone.utc)


class Clock:
    def __init__(self):
        self.at = T0

    def __call__(self):
        return self.at

    def move(self, **kw):
        self.at = self.at + datetime.timedelta(**kw)


@pytest.fixture
def cb(real_app, monkeypatch):
    import models
    import routes_tech_challenges
    flask_app, db = real_app
    monkeypatch.setattr(routes_tech_challenges, 'db', models.db)
    clock = Clock()
    monkeypatch.setattr(services_tech, 'now', clock)

    spoc, stranger = f"{_unique('cbspoc')}@test.edu", f"{_unique('cbnone')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    _user(db, stranger, 'Student')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    eid = _create_event(owner, db, _unique('CTF'), '2030-05-05', team=True)
    db.collection('events').document(eid).update({'event_type': 'ctf'})

    teams = {}
    for name in ('Alpha', 'Bravo', 'Charlie'):
        lead, member = f"{_unique(name.lower())}@test.edu", f"{_unique(name.lower() + 'm')}@test.edu"
        _user(db, lead, 'Student')
        _user(db, member, 'Student')
        rid = str(uuid.uuid4())   # registrations are keyed by UUID in the SQL adapter
        db.collection('registrations').document(rid).set({
            'event_id': eid, 'lead_email': lead, 'lead_name': f'{name} lead', 'team_name': name,
            'members': [{'name': f'{name} member', 'email': member}], 'status': 'confirmed'})
        teams[name] = {'rid': rid, 'lead_email': lead, 'lead': _login(flask_app, lead, 'Student'),
                       'member_email': member, 'member': lambda m=member: _login(flask_app, m, 'Student')}
    return {'app': flask_app, 'db': db, 'eid': eid, 'owner': owner, 'clock': clock, 'teams': teams,
            'stranger': _login(flask_app, stranger, 'Student')}


def _event(d):
    ev = d['db'].collection('events').document(d['eid']).get().to_dict()
    ev['id'] = d['eid']
    return ev


def _add(d, title='Warm up', flag='flag{Hello}', points=100, released=True, category='Web'):
    data = {'title': title, 'category': category, 'points': str(points), 'description': 'Find it',
            'flag': flag, 'hint': 'look closely'}
    if released:
        data['released'] = 'yes'
    resp = d['owner'].post(f"/tech/{d['eid']}/challenges/add", data=data)
    assert resp.status_code == 302
    return next(i for i in ch.items(_event(d)) if i['title'] == title)['id']


def _settings(d, **kw):
    ev = _event(d)
    b = ch.board(ev)
    b['settings'].update(kw)
    services_tech.save_part(d['db'], d['eid'], ev, 'challenges', b)


def _flashes(client):
    with client.session_transaction() as sess:
        found = [m for _c, m in sess.get('_flashes', [])]
        sess.pop('_flashes', None)
    return found[-1] if found else ''   # the last one (a login leaves its own welcome)


def _submit(d, client, cid, flag):
    resp = client.post(f"/tech/{d['eid']}/challenges/{cid}/submit", data={'flag': flag})
    assert resp.status_code == 302
    return _flashes(client)


def _rows(d, public=False):
    with d['app'].app_context():
        return ch.scoreboard(d['db'], d['eid'], _event(d), public=public)['rows']


def _row(d, name, public=False):
    return next(r for r in _rows(d, public) if r['team'] == name)


# ── Flags ───────────────────────────────────────────────────────────────────

def test_the_flag_is_kept_only_as_a_hash(cb):
    d = cb
    cid = _add(d, flag='flag{SuperSecret_123}')
    ev = _event(d)
    assert 'SuperSecret_123' not in repr(ev) and 'supersecret_123' not in repr(ev)
    item = ch.find(ev, cid)
    with d['app'].app_context():
        assert item['flag_hash'] == ch.hash_flag(d['eid'], 'flag{supersecret_123}', False)
        assert ch.check(ev, item, '  FLAG{SuperSecret_123} ')
        assert not ch.check(ev, item, 'flag{SuperSecret_12}')
    # the secret key is part of the hash: without the app it doesn't match
    assert ch.hash_flag(d['eid'], 'x') != ch.hash_flag('other-event', 'x')


def test_a_correct_flag_solves_and_scores(cb):
    d = cb
    cid = _add(d, points=150)
    alpha = d['teams']['Alpha']
    assert 'Correct' in _submit(d, alpha['lead'], cid, 'flag{Hello}')
    solve = d['db'].collection('tech_solves').document(f"{d['eid']}__{alpha['rid']}__{cid}").get()
    assert solve.exists and solve.to_dict()['points'] == 150 and solve.to_dict()['by'] == alpha['lead_email']
    row = _row(d, 'Alpha')
    assert row['score'] == 150 and row['solves'] == 1 and row['rank'] == 1


def test_case_insensitive_by_default_and_case_sensitive_when_set(cb):
    d = cb
    loose = _add(d, title='Loose', flag='flag{MiXeD}')
    assert 'Correct' in _submit(d, d['teams']['Alpha']['lead'], loose, 'FLAG{mixed}')
    resp = d['owner'].post(f"/tech/{d['eid']}/challenges/settings",
                           data={'case_sensitive': 'yes', 'scoreboard_public': 'yes', 'max_tries_per_minute': '10'})
    assert resp.status_code == 302 and ch.settings(_event(d))['case_sensitive'] is True
    strict = _add(d, title='Strict', flag='flag{MiXeD}')
    bravo = d['teams']['Bravo']['lead']
    assert 'Not correct' in _submit(d, bravo, strict, 'flag{mixed}')
    assert 'Correct' in _submit(d, bravo, strict, 'flag{MiXeD}')
    # the older flag keeps the rule it was saved with
    assert 'Correct' in _submit(d, bravo, loose, 'flag{MIXED}')


def test_a_wrong_flag_is_counted_scores_nothing_and_says_nothing_about_closeness(cb):
    d = cb
    cid = _add(d)
    alpha = d['teams']['Alpha']
    msg = _submit(d, alpha['lead'], cid, 'flag{Hell}')
    assert msg == 'Not correct. Try again.'
    tries = d['db'].collection('tech_tries').document(f"{d['eid']}__{alpha['rid']}").get().to_dict()
    assert tries['total'] == 1 and tries['wrong'] == 1 and len(tries['recent']) == 1
    assert not d['db'].collection('tech_solves').document(f"{d['eid']}__{alpha['rid']}__{cid}").get().exists
    assert _row(d, 'Alpha')['score'] == 0 and _row(d, 'Alpha')['rank'] is None


def test_a_second_correct_answer_is_already_solved_and_not_counted_twice(cb):
    d = cb
    cid = _add(d, points=100)
    alpha = d['teams']['Alpha']
    _submit(d, alpha['lead'], cid, 'flag{Hello}')
    assert 'already solved' in _submit(d, alpha['lead'], cid, 'flag{Hello}')
    assert 'already solved' in _submit(d, alpha['member'](), cid, 'flag{Hello}')
    assert _row(d, 'Alpha')['score'] == 100 and _row(d, 'Alpha')['solves'] == 1


def test_an_unreleased_challenge_is_refused_and_hidden(cb):
    d = cb
    cid = _add(d, title='Hidden one', released=False)
    alpha = d['teams']['Alpha']['lead']
    assert "isn't open" in _submit(d, alpha, cid, 'flag{Hello}')
    assert 'Hidden one' not in alpha.get(f"/tech/{d['eid']}/challenges").get_data(as_text=True)
    d['owner'].post(f"/tech/{d['eid']}/challenges/{cid}/release", data={'released': 'yes'})
    assert 'Hidden one' in alpha.get(f"/tech/{d['eid']}/challenges").get_data(as_text=True)
    assert 'Correct' in _submit(d, alpha, cid, 'flag{Hello}')
    d['owner'].post(f"/tech/{d['eid']}/challenges/{cid}/release", data={'released': 'no'})
    assert ch.find(_event(d), cid)['released'] is False


def test_answers_outside_the_window_are_refused(cb):
    d = cb
    cid = _add(d)
    _settings(d, opens_at=services_tech.iso(T0 + datetime.timedelta(hours=1)),
              closes_at=services_tech.iso(T0 + datetime.timedelta(hours=3)))
    alpha = d['teams']['Alpha']['lead']
    assert "hasn't opened" in _submit(d, alpha, cid, 'flag{Hello}')
    d['clock'].move(hours=3)
    assert 'closed' in _submit(d, alpha, cid, 'flag{Hello}')
    d['clock'].move(hours=-1)
    assert 'Correct' in _submit(d, alpha, cid, 'flag{Hello}')


def test_settings_take_event_local_times(cb):
    d = cb
    resp = d['owner'].post(f"/tech/{d['eid']}/challenges/settings", data={
        'opens_at': '2030-05-05T15:30', 'closes_at': '2030-05-05T18:30', 'max_tries_per_minute': '5',
        'scoreboard_public': 'yes'})
    assert resp.status_code == 302
    s = ch.settings(_event(d))
    assert s['opens_at'].startswith('2030-05-05T10:00') and s['max_tries_per_minute'] == 5   # IST is UTC+5:30
    d['owner'].post(f"/tech/{d['eid']}/challenges/settings", data={
        'opens_at': '2030-05-05T18:30', 'closes_at': '2030-05-05T15:30', 'max_tries_per_minute': '5'})
    assert 'close after it opens' in _flashes(d['owner'])
    assert ch.settings(_event(d))['opens_at'].startswith('2030-05-05T10:00')


def test_too_many_tries_in_a_minute_are_refused(cb):
    d = cb
    cid = _add(d)
    _settings(d, max_tries_per_minute=3)
    alpha = d['teams']['Alpha']
    for _ in range(3):
        assert 'Not correct' in _submit(d, alpha['lead'], cid, 'nope')
    assert 'Too many tries' in _submit(d, alpha['lead'], cid, 'flag{Hello}')
    assert 'Too many tries' in _submit(d, alpha['member'](), cid, 'flag{Hello}')   # the limit is per team
    assert 'Correct' in _submit(d, d['teams']['Bravo']['lead'], cid, 'flag{Hello}')  # other teams unaffected
    d['clock'].move(seconds=61)
    assert 'Correct' in _submit(d, alpha['lead'], cid, 'flag{Hello}')


def test_a_member_can_answer_for_the_team(cb):
    d = cb
    cid = _add(d, points=70)
    charlie = d['teams']['Charlie']
    member = charlie['member']()
    page = member.get(f"/tech/{d['eid']}/challenges")
    assert page.status_code == 200 and 'Flag or answer' in page.get_data(as_text=True)
    assert 'Correct' in _submit(d, member, cid, 'flag{Hello}')
    assert _row(d, 'Charlie')['score'] == 70
    solve = d['db'].collection('tech_solves').document(f"{d['eid']}__{charlie['rid']}__{cid}").get().to_dict()
    assert solve['by'] == charlie['member_email']


def test_someone_not_registered_cannot_answer(cb):
    d = cb
    cid = _add(d)
    assert d['stranger'].get(f"/tech/{d['eid']}/challenges").status_code == 302
    assert d['stranger'].post(f"/tech/{d['eid']}/challenges/{cid}/submit", data={'flag': 'flag{Hello}'}).status_code == 403


# ── The scoreboard ──────────────────────────────────────────────────────────

def test_scoreboard_order_ties_go_to_the_earlier_last_solve_and_first_blood(cb):
    d = cb
    a = _add(d, title='A', flag='aaa', points=100)
    b = _add(d, title='B', flag='bbb', points=50)
    t = d['teams']
    _submit(d, t['Bravo']['lead'], a, 'aaa')            # Bravo: first blood on A
    d['clock'].move(minutes=1)
    _submit(d, t['Alpha']['lead'], b, 'bbb')            # Alpha: first blood on B
    d['clock'].move(minutes=1)
    _submit(d, t['Alpha']['lead'], a, 'aaa')            # Alpha 150, last at +2
    d['clock'].move(minutes=1)
    _submit(d, t['Bravo']['lead'], b, 'bbb')            # Bravo 150, last at +3
    rows = _rows(d)
    assert [(r['team'], r['score'], r['rank']) for r in rows] == [('Alpha', 150, 1), ('Bravo', 150, 2),
                                                                   ('Charlie', 0, None)]
    with d['app'].app_context():
        board = ch.scoreboard(d['db'], d['eid'], _event(d))
    assert board['first_blood'] == {a: t['Bravo']['rid'], b: t['Alpha']['rid']}
    assert _row(d, 'Alpha')['first_bloods'] == 1 and _row(d, 'Bravo')['first_bloods'] == 1
    page = d['owner'].get(f"/tech/{d['eid']}/challenges/manage").get_data(as_text=True)
    assert 'First blood' in page


def test_freeze_hides_later_solves_on_the_public_board_but_staff_see_them(cb):
    d = cb
    a = _add(d, title='A', flag='aaa', points=100)
    b = _add(d, title='B', flag='bbb', points=40)
    t = d['teams']
    _submit(d, t['Alpha']['lead'], a, 'aaa')
    _settings(d, freeze_at=services_tech.iso(T0 + datetime.timedelta(minutes=30)))
    d['clock'].move(minutes=31)
    _submit(d, t['Bravo']['lead'], a, 'aaa')
    _submit(d, t['Alpha']['lead'], b, 'bbb')
    assert _row(d, 'Alpha', public=True)['score'] == 100 and _row(d, 'Bravo', public=True)['score'] == 0
    assert _row(d, 'Alpha')['score'] == 140 and _row(d, 'Bravo')['score'] == 100
    public = d['app'].test_client().get(f"/tech/{d['eid']}/scoreboard")
    html = public.get_data(as_text=True)
    assert public.status_code == 200 and 'frozen' in html and '140' not in html
    data = d['app'].test_client().get(f"/tech/{d['eid']}/scoreboard.json").get_json()
    board = t['Bravo']['lead'].get(f"/tech/{d['eid']}/challenges").get_data(as_text=True)
    assert 'Your place</span><b>—' in board.replace('\n', '').replace('  ', '')   # frozen: no place shown yet
    assert data['frozen'] is True and data['rows'][0] == {'rank': 1, 'team': 'Alpha', 'points': 100, 'solves': 1,
                                                          'first_bloods': 1}


def test_the_public_scoreboard_needs_no_login_and_shows_no_emails(cb):
    d = cb
    cid = _add(d)
    _submit(d, d['teams']['Alpha']['lead'], cid, 'flag{Hello}')
    # a team with neither a team name nor a lead name must not show its email
    d['db'].collection('registrations').document(str(uuid.uuid4())).set({
        'event_id': d['eid'], 'lead_email': 'hidden.person@test.edu', 'status': 'confirmed'})
    resp = d['app'].test_client().get(f"/tech/{d['eid']}/scoreboard")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200 and 'Alpha' in html and 'http-equiv="refresh"' in html
    assert '@test.edu' not in html
    for t in d['teams'].values():
        assert t['lead_email'] not in html and t['member_email'] not in html
    assert 'hidden.person' not in html
    data = d['app'].test_client().get(f"/tech/{d['eid']}/scoreboard.json").get_data(as_text=True)
    assert '@' not in data


def test_the_scoreboard_is_not_public_when_switched_off(cb):
    d = cb
    _add(d)
    d['owner'].post(f"/tech/{d['eid']}/challenges/settings", data={'max_tries_per_minute': '10'})
    assert ch.settings(_event(d))['scoreboard_public'] is False
    anon = d['app'].test_client()
    assert anon.get(f"/tech/{d['eid']}/scoreboard").status_code == 404
    assert anon.get(f"/tech/{d['eid']}/scoreboard.json").status_code == 404
    assert d['owner'].get(f"/tech/{d['eid']}/challenges/manage").status_code == 200   # staff still see it


# ── Into the event's results ────────────────────────────────────────────────

def test_the_scoreboard_becomes_the_rounds_scores_and_the_leaderboard_ranks_it(cb):
    import services_leaderboard
    d = cb
    a = _add(d, title='A', flag='aaa', points=100)
    b = _add(d, title='B', flag='bbb', points=30)
    t = d['teams']
    _submit(d, t['Bravo']['lead'], a, 'aaa')
    _submit(d, t['Alpha']['lead'], b, 'bbb')
    assert d['owner'].post(f"/tech/{d['eid']}/challenges/push").status_code == 302
    reg = d['db'].collection('registrations').document(t['Bravo']['rid']).get().to_dict()
    assert reg['scores']['tech-challenges']['total'] == 100.0
    rows = services_leaderboard.for_event(d['db'], d['eid'])
    assert [r['team'] for r in rows[:3]] == ['Bravo', 'Alpha', 'Charlie']
    assert rows[0]['score'] == 100 and rows[0]['rank'] == 1


def test_send_the_top_n_through_eliminates_the_rest(cb):
    d = cb
    a = _add(d, title='A', flag='aaa', points=100)
    b = _add(d, title='B', flag='bbb', points=30)
    t = d['teams']
    _submit(d, t['Bravo']['lead'], a, 'aaa')
    _submit(d, t['Alpha']['lead'], b, 'bbb')
    assert d['owner'].post(f"/tech/{d['eid']}/challenges/shortlist", data={'top_n': '1'}).status_code == 302
    regs = {n: d['db'].collection('registrations').document(t[n]['rid']).get().to_dict() for n in t}
    assert not regs['Bravo'].get('is_eliminated')
    assert regs['Alpha'].get('is_eliminated') and regs['Charlie'].get('is_eliminated')
    assert _event(d)['active_round'] == 2


def test_staff_routes_are_for_staff_only(cb):
    d = cb
    cid = _add(d)
    student = d['teams']['Alpha']['lead']
    e = d['eid']
    assert student.get(f'/tech/{e}/challenges/manage').status_code == 403
    assert student.get(f'/tech/{e}/challenges/scoreboard.csv').status_code == 403
    for path, data in ((f'/tech/{e}/challenges/settings', {}), (f'/tech/{e}/challenges/add', {'title': 'x'}),
                       (f'/tech/{e}/challenges/{cid}/update', {'title': 'x'}),
                       (f'/tech/{e}/challenges/{cid}/release', {'released': 'no'}),
                       (f'/tech/{e}/challenges/{cid}/delete', {}), (f'/tech/{e}/challenges/push', {}),
                       (f'/tech/{e}/challenges/shortlist', {'top_n': '1'})):
        assert student.post(path, data=data).status_code == 403, path
    assert ch.find(_event(d), cid)['released'] is True


def test_scoreboard_csv(cb):
    d = cb
    cid = _add(d, points=80)
    _submit(d, d['teams']['Charlie']['lead'], cid, 'flag{Hello}')
    resp = d['owner'].get(f"/tech/{d['eid']}/challenges/scoreboard.csv")
    assert resp.status_code == 200 and resp.mimetype == 'text/csv'
    rows = list(csv.reader(io.StringIO(resp.get_data(as_text=True))))
    assert rows[0][:5] == ['Rank', 'Team', 'Lead email', 'Points', 'Solves']
    assert rows[1][:5] == ['1', 'Charlie', d['teams']['Charlie']['lead_email'], '80', '1']
    assert len(rows) == 4


def test_challenge_text_is_escaped(cb):
    d = cb
    _add(d, title='<script>alert(1)</script>')
    for html in (d['owner'].get(f"/tech/{d['eid']}/challenges/manage").get_data(as_text=True),
                 d['teams']['Alpha']['lead'].get(f"/tech/{d['eid']}/challenges").get_data(as_text=True)):
        assert '<script>alert(1)</script>' not in html and '&lt;script&gt;alert(1)&lt;/script&gt;' in html


def test_editing_with_a_blank_flag_keeps_it_and_delete_removes_its_points(cb):
    d = cb
    cid = _add(d, flag='keepme', points=10)
    old = ch.find(_event(d), cid)['flag_hash']
    d['owner'].post(f"/tech/{d['eid']}/challenges/{cid}/update",
                    data={'title': 'Renamed', 'category': 'Crypto', 'points': '25', 'flag': ''})
    item = ch.find(_event(d), cid)
    assert item['flag_hash'] == old and item['title'] == 'Renamed' and item['points'] == 25
    assert 'Correct' in _submit(d, d['teams']['Alpha']['lead'], cid, 'keepme')
    assert _row(d, 'Alpha')['score'] == 25
    d['owner'].post(f"/tech/{d['eid']}/challenges/{cid}/update",
                    data={'title': 'Renamed', 'category': 'Crypto', 'points': '25', 'flag': 'newflag'})
    assert ch.find(_event(d), cid)['flag_hash'] != old
    d['owner'].post(f"/tech/{d['eid']}/challenges/{cid}/delete")
    assert ch.find(_event(d), cid) is None and _row(d, 'Alpha')['score'] == 0


def test_the_team_board_groups_by_category_and_shows_the_countdown(cb):
    d = cb
    _add(d, title='Web one', category='Web')
    _add(d, title='Sum it', category='Algorithms', flag='42')
    _settings(d, closes_at=services_tech.iso(T0 + datetime.timedelta(hours=2)))
    html = d['teams']['Bravo']['lead'].get(f"/tech/{d['eid']}/challenges").get_data(as_text=True)
    assert html.index('Web one') < html.index('Sum it')
    assert 'data-countdown="2030-05-05T12:00:00+00:00"' in html and 'tech__challenges.js' in html
    assert 'look closely' in html
