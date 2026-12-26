"""
tests/test_results_to_certificates.py — UPG-349: a sports tournament and a
cultural competition from the wizard to the winner's certificate, every step
through the pages people use (athletics has its own in test_athletics_chess.py).

1. The SPOC creates and opens the event; students register with the form.
2. The desk checks them in; one who doesn't come stays absent.
3. Sports: fixtures, every match's score, the places. Cultural: running order,
   the acts on stage, the judge's marks.
4. Results are published; the winner's certificate is issued with the right
   place, is on their own list, and its number verifies for anyone.
"""
import datetime
import re
from zoneinfo import ZoneInfo

import pytest

import services_certificates as certs
import services_signatories
from tests.test_certificate_delivery import _signature, mail  # noqa: F401
from tests.test_event_creation import _event_id, _form, spoc  # noqa: F401
from tests.test_every_event_type_journey import _filled, _status, world  # noqa: F401
from tests.test_integration_flow import _login, _unique, _user
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left', 'mail')


def _open(w, key):
    """Created in the wizard, approved, open for registration, with a signatory."""
    eid = _event_id(w['spoc'].post('/spoc/create_event', data=_form(key, _unique(key))))
    w['spoc'].post(f'/spoc/event/{eid}/publish')
    w['hod'].post(f'/approvals/{eid}/approve')
    w['spoc'].post(f'/spoc/event/{eid}/publish')
    assert _status(w['db'], eid) == 'registration_open'
    services_signatories.add(w['db'], eid, name='Dr. A. Kumar', title='Principal', image=_signature(), actor='test')
    return eid


def _enter(w, eid, name):
    """A student fills the form in: {'client', 'email', 'id', 'name'}."""
    email = f"{_unique('entrant')}@test.edu"
    _user(w['db'], email, 'Student', name=name)
    client = _login(w['app'], email, 'Student')
    data = _filled(client.get(f'/forms/register/{eid}').get_data(as_text=True), email)
    data['full_name'] = name
    if 'team_name' in data:
        data['team_name'] = f'{name} XI'
    client.post(f'/forms/submit/{eid}', data=data, content_type='multipart/form-data')
    [reg] = [d for d in w['db'].collection('registrations').where('event_id', '==', eid).stream()
             if d.to_dict().get('lead_email') == email]
    return {'client': client, 'email': email, 'id': reg.id, 'name': name}


def _the_day_comes(w, eid):
    """Check-in opens on the event's day, so the day is moved to today."""
    today = datetime.datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()
    w['db'].collection('events').document(eid).update({'date': today, 'end_date': today})


def _check_in(w, eid, entry):
    got = w['spoc'].post(f"/spoc/api/checkin/{eid}/{entry['id']}", json={'round': 1})
    assert got.status_code == 200, got.data
    assert _reg(w, entry)['attendance'] == 'Present'


def _reg(w, entry):
    return w['db'].collection('registrations').document(entry['id']).get().to_dict()


def _winner_has_their_certificate(w, eid, entry):
    [cert] = [c for c in certs.for_event(eid) if c['email'] == entry['email'] and c['position'] == 1]
    assert cert['number'] in entry['client'].get('/certificates/mine').get_data(as_text=True)
    seen = w['app'].test_client().get(f"/verify/{cert['number']}")
    assert seen.status_code == 200 and entry['name'] in seen.get_data(as_text=True)


def test_a_tournament_runs_from_the_wizard_to_the_champions_certificate(world):  # noqa: F811
    w = world
    eid = _open(w, 'sports_tournament')
    teams = [_enter(w, eid, name) for name in ('Asha', 'Bela', 'Chitra', 'Divya')]
    assert w['spoc'].post(f"/spoc/api/checkin/{eid}/{teams[0]['id']}", json={'round': 1}).status_code == 403
    _the_day_comes(w, eid)
    for team in teams:
        _check_in(w, eid, team)
    w['spoc'].post(f'/tournament/{eid}/generate', data={'format': 'knockout'})

    def matches():
        t = w['db'].collection('events').document(eid).get().to_dict()['tournament']
        return [m for r in t['rounds'] for m in r['matches']] if 'rounds' in t else t['matches']

    for _ in range(4):                               # Asha's team wins whatever it plays
        for m in matches():
            if m.get('home') and m.get('away') and m.get('status') == 'scheduled':
                home = 1 if m['away'] == teams[0]['id'] else 3
                w['spoc'].post(f"/tournament/{eid}/match/{m['id']}/result",
                               data={'home_score': str(home), 'away_score': '2', 'winner': ''})
    w['spoc'].post(f'/tournament/{eid}/publish')
    assert _status(w['db'], eid) == 'completed'
    assert _reg(w, teams[0])['final_rank'] == 1
    assert sorted(_reg(w, t).get('final_rank') or 9 for t in teams)[:2] == [1, 2]      # and one runner-up
    _winner_has_their_certificate(w, eid, teams[0])


def test_a_cultural_competition_runs_from_the_wizard_to_the_winners_certificate(world):  # noqa: F811
    w = world
    eid = _open(w, 'cultural_competition')
    judge = f"{_unique('stagejudge')}@test.edu"
    _user(w['db'], judge, 'Judge')
    w['spoc'].post(f'/spoc/add_judge/{eid}', data={'judge_name': 'Jaya', 'judge_email': judge, 'expertise': 'Dance'})
    acts = [_enter(w, eid, name) for name in ('Esha', 'Farah', 'Gita', 'Hema')]
    _the_day_comes(w, eid)
    for act in acts[:3]:
        _check_in(w, eid, act)                       # Hema doesn't come
    w['spoc'].post(f'/cultural/{eid}/order', data={'method': 'registration', 'start': '18:00', 'minutes': '5'})

    def own_page(act):                               # the performer's own page (UPG-348)
        page = act['client'].get(f"/cultural/{eid}/entry/{act['id']}").get_data(as_text=True)
        return ' '.join(re.sub(r'<[^>]+>', ' ', page).split())

    assert 'Be backstage two acts before yours' in own_page(acts[0]) and 'on at about' in own_page(acts[0])
    for act in acts[:3]:
        w['spoc'].post(f"/cultural/{eid}/act/{act['id']}/start")
        assert "You're on stage now" in own_page(act)
        w['spoc'].post(f"/cultural/{eid}/act/{act['id']}/finish")
        assert 'You have performed' in own_page(act)
    w['spoc'].post(f"/cultural/{eid}/act/{acts[3]['id']}/no-show")
    assert 'marked you as not there' in own_page(acts[3])
    stage = w['db'].collection('events').document(eid).get().to_dict()['stage']
    status = {a['id']: a['status'] for a in stage['acts']}
    assert [status[act['id']] for act in acts] == ['done', 'done', 'done', 'no_show']

    client = _login(w['app'], judge, 'Judge')
    for act, mark in zip(acts, (7, 9, 5)):           # Farah's is the best
        page = client.get(f'/judge/event/{eid}').get_data(as_text=True)
        fields = set(re.findall(r'name="(score_[^"]+)"', page)) or {'score_overall_score'}
        assert client.post(f"/judge/submit_score/{act['id']}",
                           data={f: str(mark) for f in fields}).status_code == 302
        assert _reg(w, act)['scores'][judge]['total'] > 0
    assert 'Your result' not in own_page(acts[1])    # nothing before the results are out
    w['spoc'].post(f'/spoc/publish_results/{eid}')
    assert _status(w['db'], eid) == 'completed'
    assert [_reg(w, a).get('final_rank') for a in acts] == [2, 1, 3, None]
    _winner_has_their_certificate(w, eid, acts[1])
    assert 'Your result: 1st place' in own_page(acts[1]) and 'See your certificate' in own_page(acts[1])
    assert 'Your result: 3rd place' in own_page(acts[2]) and 'Your result' not in own_page(acts[3])
