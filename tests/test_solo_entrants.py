"""
UPG-662: on an event people enter alone, every page calls an entrant by name.
The form stores 'Individual' as the team of anybody who came alone, so a page
that prints the stored team shows the same word for everyone.

The walk opens every page that takes an event or a registration, once with that
word stored and once with no team at all: what the page says must be the same.
A page added later is covered without being listed here.

UPG-665: the judge's page holds what it shows, not whole registrations.
"""
import datetime
import re
import uuid

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')

PEOPLE = ('Asha Rao', 'Bilal Khan', 'Chitra Nair')
# The word is the kind of entry here, beside the person's own name
KIND_OF_ENTRY = {
    '/ticket/<reg_id>',
    '/coordinator/export_registrations/<event_id>', '/spoc/export_csv/<event_id>',
    '/coordinator/registrations/<event_id>/export_filtered',
}


@pytest.fixture
def solo(real_app):
    app, db = real_app
    n = _unique('s').split('-')[1]
    who = {r: f'{r}-{n}@test.edu' for r in ('owner', 'judge', 'judge2', 'coord', 'admin')}
    for r, role in (('owner', 'ClubSPOC'), ('judge', 'Judge'), ('judge2', 'Judge'), ('coord', 'EventCoordinator'),
                    ('admin', 'SuperAdmin')):
        _user(db, who[r], role)
    c = {'spoc': _login(app, who['owner'], 'ClubSPOC'), 'judge': _login(app, who['judge'], 'Judge'),
         'coord': _login(app, who['coord'], 'EventCoordinator'), 'admin': _login(app, who['admin'], 'SuperAdmin'),
         'anon': app.test_client()}

    def make(kind, over):
        event_id = _create_event(c['spoc'], db, _unique('Solo'), datetime.date.today().isoformat(), team=False)
        db.collection('events').document(event_id).update({
            'event_type': kind, 'active_round': 1, 'total_rounds': 1, 'judges': [who['judge'], who['judge2']],
            'staff': [{'name': 'Jo', 'email': who['judge'], 'role': 'Judge'},
                      {'name': 'Co', 'email': who['coord'], 'role': 'EventCoordinator'}],
            'coordinators': [who['coord']], 'status': 'completed' if over else 'in_progress', 'results_published': over})
        regs = []
        for i, name in enumerate(PEOPLE):
            lead = f'{name.split()[0].lower()}-{n}-{kind}@test.edu'
            _user(db, lead, 'Student', name=name)
            reg_id = str(uuid.uuid4())
            regs.append(reg_id)
            db.collection('registrations').document(reg_id).set(dict({
                'event_id': event_id, 'event_title': 'Solo', 'team_name': 'Individual', 'lead_name': name,
                'lead_email': lead, 'student_email': lead, 'lead_phone': '9812345670', 'status': 'confirmed',
                'members': [{'role': 'Lead', 'name': name, 'email': lead}], 'attendance': 'Present',
                'current_round': 1, 'assigned_judge_email': who['judge'], 'assigned_room': 'Hall A',
                # the first judge still has Chitra to mark
                'scores': {**({who['judge']: {'raw_total': 90 - i, 'total': 90 - i}} if i < 2 else {}),
                           who['judge2']: {'raw_total': 41, 'total': 41}},
                'registered_at': f'2026-12-01T10:0{i}:00'}, **({'final_rank': i + 1, 'final_score': 90 - i} if over else {})))
            db.collection('project_submissions').document(str(uuid.uuid4())).set({
                'event_id': event_id, 'registration_id': reg_id, 'team_name': 'Individual',
                'project_title': f'App {i}', 'answers': {}})
        c['student'] = _login(app, f'asha-{n}-{kind}@test.edu', 'Student')
        return event_id, regs
    return {'app': app, 'db': db, 'c': c, 'make': make, 'who': who}


def _readers(rule):
    for start, roles in (('/judge', ('judge',)), ('/admin', ('admin',)), ('/coordinator', ('coord', 'spoc')),
                         ('/spoc', ('spoc',))):
        if rule.startswith(start):
            return roles
    return 'spoc', 'student', 'anon'


def _pages(solo, event_id, reg_id):
    """{(address, reader): text} of every page that answers for this event or entry."""
    out = {}
    for r in solo['app'].url_map.iter_rules():
        if 'GET' not in r.methods or not r.arguments or not r.arguments <= {'event_id', 'reg_id'} or 'delete' in r.rule:
            continue
        url = re.sub(r'<[^>]*reg_id>', reg_id, re.sub(r'<[^>]*event_id>', event_id, r.rule))
        for reader in _readers(r.rule):
            resp = solo['c'][reader].get(url)
            kind = resp.headers.get('Content-Type', '')
            if resp.status_code == 200 and re.search('html|json|csv|text/plain', kind):
                out[(r.rule, reader)] = resp.get_data(as_text=True)
            resp.close()                    # a live stream never ends by itself
    return out


@pytest.mark.parametrize('kind,over', [('coding', False), ('hackathon', True)])
def test_no_page_calls_everyone_by_the_same_word(solo, kind, over):
    db = solo['db']
    event_id, regs = solo['make'](kind, over)
    stored = _pages(solo, event_id, regs[0])
    for reg_id in regs:
        db.collection('registrations').document(reg_id).update({'team_name': ''})
    for d in db.collection('project_submissions').where('event_id', '==', event_id).stream():
        d.reference.update({'team_name': ''})
    no_team = _pages(solo, event_id, regs[0])
    assert len(stored) > 60                 # the walk did open the pages
    wrong = sorted({rule for (rule, reader), text in stored.items()
                    if text.count('Individual') != no_team.get((rule, reader), '').count('Individual')} - KIND_OF_ENTRY)
    assert wrong == []


def test_the_judge_the_board_the_results_and_the_lists_show_each_persons_name(solo):
    event_id, regs = solo['make']('coding', True)
    c = solo['c']
    pages = {
        'judge': c['judge'].get(f'/judge/event/{event_id}'),
        'results': c['anon'].get(f'/results/{event_id}'),
        'round panel': c['spoc'].get(f'/spoc/round_panel/{event_id}'),
        'results page': c['spoc'].get(f'/spoc/results/{event_id}'),
        'contest board': c['anon'].get(f'/tech/{event_id}/scoreboard'),
        'live board': c['spoc'].get(f'/live/data/{event_id}'),
        'WhatsApp list': c['coord'].get(f'/coordinator/registrations/{event_id}'),
    }
    for where, resp in pages.items():
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200, where
        for name in PEOPLE:
            assert name in html, (where, name)
    judge = pages['judge'].get_data(as_text=True)
    assert re.findall(r'class="team-name">([^<]+)<', judge) == list(PEOPLE)
    assert '1. Chitra Nair' in pages['WhatsApp list'].get_data(as_text=True)


def test_a_card_doesnt_print_the_same_name_twice(solo):
    event_id, regs = solo['make']('coding', True)
    judge = f'/judge/event/{event_id}'
    shown = solo['c']['judge'].get(judge).get_data(as_text=True)
    assert 'class="team-name">Asha Rao<' in shown and 'class="lead-name"' not in shown
    solo['db'].collection('registrations').document(regs[0]).update({'team_name': 'Phoenix'})
    shown = solo['c']['judge'].get(judge).get_data(as_text=True)
    assert 'class="team-name">Phoenix<' in shown and 'class="lead-name">Asha Rao<' in shown
    page = solo['c']['spoc'].get(f'/ai/results_page/{event_id}')
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert re.findall(r'class="sc-lead">([^<]+)<', html) == ['Asha Rao']      # only the one with a team name


def test_a_teams_own_name_still_shows(solo):
    event_id, regs = solo['make']('coding', True)
    solo['db'].collection('registrations').document(regs[1]).update({'team_name': 'Phoenix'})
    html = solo['c']['anon'].get(f'/results/{event_id}').get_data(as_text=True)
    assert 'Phoenix' in html and 'Asha Rao' in html


# ── UPG-665 ─────────────────────────────────────────────────────────────────

def test_a_judges_page_holds_no_phone_and_no_other_judges_marks(solo):
    event_id, _regs = solo['make']('coding', False)
    html = solo['c']['judge'].get(f'/judge/event/{event_id}').get_data(as_text=True)
    assert 'Asha Rao' in html and '"raw_total": 90' in html          # their own mark, to change it
    for private in ('9812345670', solo['who']['judge2'], '"raw_total": 41'):
        assert private not in html, private


# ── UPG-666 ─────────────────────────────────────────────────────────────────

def test_the_judges_pages_speak_of_participants_on_a_solo_event_and_teams_on_a_team_event(solo):
    event_id, _regs = solo['make']('coding', False)
    events, judge = solo['db'].collection('events').document(event_id), solo['c']['judge']
    page = judge.get(f'/judge/event/{event_id}').get_data(as_text=True)
    assert 'Score participants' in page and '>Participants</h2>' in page and 'Find a participant by name' in page
    assert 'Score teams' not in page and '>Teams</h2>' not in page
    assert 'Score participants' in judge.get('/judge/dashboard').get_data(as_text=True)

    events.update({'is_team_event': True})
    page = judge.get(f'/judge/event/{event_id}').get_data(as_text=True)
    assert 'Score teams' in page and '>Teams</h2>' in page and 'participant by name' not in page
    assert 'Score teams' in judge.get('/judge/dashboard').get_data(as_text=True)


def test_a_judges_dashboard_puts_the_events_with_somebody_waiting_first(solo):
    quiet, _ = solo['make']('coding', False)
    busy, _ = solo['make']('coding', False)
    events = solo['db'].collection('events')
    events.document(quiet).update({'title': 'Nobody here yet', 'date': '2026-01-05'})
    events.document(busy).update({'title': 'One left to mark', 'date': '2026-01-09'})
    for d in solo['db'].collection('registrations').where('event_id', '==', quiet).stream():
        d.reference.update({'attendance': 'Pending'})
    page = solo['c']['judge'].get('/judge/dashboard').get_data(as_text=True)
    assert 0 < page.index('One left to mark') < page.index('Nobody here yet')
