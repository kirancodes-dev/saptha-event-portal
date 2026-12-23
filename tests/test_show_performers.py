"""
tests/test_show_performers.py — UPG-692 on the real database layer: people
register for a concert to watch it, so its acts are the performers the organiser
types, in the wizard or on the stage page. Its running order took every
registration as an act and put the audience's names on a public page.
A competition's acts stay its registrations.
"""
import datetime

import pytest

import services_cultural as sc
from tests.test_event_creation import _create, _day, _event_id, _form, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _login, _unique, _user

AUDIENCE = ('Meera Iyer', 'Farhan Ali')
ACTS = ('Raga Trio', 'Kathak by Leela', 'The Hostel Band')


@pytest.fixture
def evening(spoc):  # noqa: F811
    s = spoc
    coord = f"{_unique('evcoord')}@test.edu"
    fan = f"{_unique('evfan')}@test.edu"
    _user(s['db'], coord, 'EventCoordinator')
    _user(s['db'], fan, 'Student')

    def event(kind='cultural_show', performers='', **fields):
        extra = {'detail_cultural_show__performers': performers} if kind == 'cultural_show' else {}
        event_id = _event_id(_create(s['client'], _form(kind, _unique('Classical Evening'), date=_day(3),
                                                        end_date=_day(3), reg_deadline=_day(2), **extra)))
        s['db'].collection('events').document(event_id).update(dict({
            'status': 'registration_open', 'coordinators': [coord],
            'staff': [{'name': 'Cee', 'email': coord, 'role': 'EventCoordinator'}]}, **fields))
        regs = []
        for i, name in enumerate(AUDIENCE):
            rid = _unique('REG')
            s['db'].collection('registrations').document(rid).set({
                'event_id': event_id, 'lead_name': name, 'status': 'confirmed',
                'lead_email': fan if i == 0 else f"{_unique('aud')}@test.edu",
                'members': [{'name': name, 'role': 'Lead'}], 'registered_at': f'2026-10-01 10:00:{i:02d}'})
            regs.append(rid)
        return event_id, regs

    def stored(event_id):
        return dict(s['db'].collection('events').document(event_id).get().to_dict(), id=event_id)

    def public(event_id):
        """Every public page that can name an act, for someone who isn't signed in."""
        anyone = s['app'].test_client()
        return {path: anyone.get(path).get_data(as_text=True)
                for path in (f'/cultural/lineup/{event_id}', f'/event/{event_id}', '/')}
    return dict(s, event=event, stored=stored, public=public, coord=_login(s['app'], coord, 'EventCoordinator'),
                fan=_login(s['app'], fan, 'Student'))


def _named(pages, names):
    return [(path, n) for path, page in pages.items() for n in names if n in page]


def _audience_order(e, event_id, on_stage=True):
    """A running order as it was made before UPG-692: one act for each person who registered."""
    people = sc.performers(e['db'], event_id)
    assert [p['name'] for p in people] == list(AUDIENCE)
    stage = sc.build(people, 'registration', date=_day(3), start='18:00', minutes=10)
    stage = dict(sc.set_award(stage, "Audience's choice", people[1]['id']), awards_public=True)
    if on_stage:
        stage, _ = sc.start_act(stage, people[0]['id'])
    e['db'].collection('events').document(event_id).update({'stage': stage})
    return people


# ── Criterion 1: the audience is never the line-up ──────────────────────────

def test_a_show_with_no_performers_has_no_acts(evening):
    e = evening
    event_id, _ = e['event']()
    assert sc.acts_from(e['db'], e['stored'](event_id)) == []
    e['client'].post(f'/cultural/{event_id}/order', data={'method': 'registration', 'start': '18:00', 'minutes': '5'})
    e['client'].post(f'/cultural/{event_id}/sync')
    assert not (e['stored'](event_id).get('stage') or {}).get('acts')
    assert _named(e['public'](event_id), AUDIENCE) == []
    page = e['client'].get(f'/cultural/{event_id}').get_data(as_text=True)
    assert 'Who is performing?' in page and 'act(s) registered' not in page and _named({'': page}, AUDIENCE) == []
    assert 'data-page-help="show-stage"' in page and 'score sheet' not in page


def test_an_order_already_made_from_the_audience_names_nobody_in_public(evening):
    e = evening
    event_id, _ = e['event']()
    people = _audience_order(e, event_id)
    pages = e['public'](event_id)
    assert _named(pages, AUDIENCE) == [] and 'Running order not out yet' in pages[f'/cultural/lineup/{event_id}']
    assert "Audience&#39;s choice" not in pages[f'/cultural/lineup/{event_id}'] and 'id="lineup"' not in pages[f'/event/{event_id}']
    # Nothing on the stage page brings them back, and typing the performers clears them out for good
    e['client'].post(f'/cultural/{event_id}/act/{people[1]["id"]}/start')
    assert _named(e['public'](event_id), AUDIENCE) == []
    e['client'].post(f'/cultural/{event_id}/order', data={'performers': '\n'.join(ACTS)})
    assert [a['name'] for a in e['stored'](event_id)['stage']['acts']] == list(ACTS)
    assert _named(e['public'](event_id), AUDIENCE) == []


def test_the_audience_has_no_performance_to_fill_in(evening):
    e = evening
    event_id, regs = e['event']()
    contest, contest_regs = e['event']('cultural_competition')
    page = e['fan'].get('/participant/dashboard').get_data(as_text=True)
    assert f'/cultural/{contest}/entry/' in page and f'/cultural/{event_id}/entry/' not in page
    asked = e['fan'].get(f'/cultural/{event_id}/entry/{regs[0]}')
    assert asked.status_code == 302 and asked.location.endswith(f'/cultural/lineup/{event_id}')


def test_the_audience_is_not_promised_a_turn_on_stage():
    import services_event_steps as steps
    soon = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()

    def note(kind, **fields):
        event = dict({'id': 'e1', 'event_type': kind, 'tools': ['running_order'], 'status': 'registration_open',
                      'date': soon, 'end_date': soon}, **fields)
        return next(s for s in steps.student_line(event, {}) if s['key'] == 'day')['note']
    assert note('cultural_competition') == "Your turn is shown once the order is made."
    assert note('cultural_show') == "The running order will be shown on the event's page."
    old = {'acts': [{'id': 'REG1', 'name': 'Meera Iyer', 'status': 'waiting', 'slot': ''}]}
    assert note('cultural_show', stage=old) == "The running order will be shown on the event's page."


# ── Criterion 2: the performers are ordered and run on stage ────────────────

def test_performers_typed_in_the_wizard_are_put_in_order_and_run_on_stage(evening):
    e = evening
    event_id, _ = e['event'](performers='\r\n'.join(ACTS))
    page = e['client'].get(f'/cultural/{event_id}').get_data(as_text=True)
    assert 'Raga Trio\nKathak by Leela\nThe Hostel Band</textarea>' in page         # nothing to type again
    e['client'].post(f'/cultural/{event_id}/order', data={'performers': '\n'.join(ACTS), 'start': '18:00', 'minutes': '20'})
    acts = e['stored'](event_id)['stage']['acts']
    assert [(a['name'], a['slot']) for a in acts] == [(ACTS[0], '18:00'), (ACTS[1], '18:20'), (ACTS[2], '18:40')]

    # The coordinator runs it from backstage; the public line-up follows
    first, second, third = (a['id'] for a in acts)
    e['coord'].post(f'/cultural/{event_id}/act/{third}/move', data={'direction': 'up'})
    e['coord'].post(f'/cultural/{event_id}/act/{first}/start')
    e['coord'].post(f'/cultural/{event_id}/act/{third}/start')
    assert [(a['name'], a['status']) for a in e['stored'](event_id)['stage']['acts']] == [
        (ACTS[0], 'done'), (ACTS[2], 'on_stage'), (ACTS[1], 'waiting')]
    pages = e['public'](event_id)
    lineup = pages[f'/cultural/lineup/{event_id}']
    assert lineup.index('Raga Trio') < lineup.rindex('The Hostel Band') < lineup.rindex('Kathak by Leela')
    assert 'On stage now: <strong>The Hostel Band</strong>' in pages[f'/event/{event_id}'] and 'The Hostel Band' in pages['/']
    assert _named(pages, AUDIENCE) == []
    e['coord'].post(f'/cultural/{event_id}/act/{third}/finish')
    e['coord'].post(f'/cultural/{event_id}/act/{second}/no-show')
    e['coord'].post(f'/cultural/{event_id}/act/{second}/reset')
    assert [a['status'] for a in e['stored'](event_id)['stage']['acts']] == ['done', 'done', 'waiting']


def test_the_list_on_the_stage_page_is_the_order_and_keeps_what_has_happened(evening):
    e = evening
    event_id, _ = e['event']()
    order = f'/cultural/{event_id}/order'
    e['client'].post(order, data={'performers': 'Raga Trio\n\n  Kathak   by Leela \n', 'start': '18:00', 'minutes': '20'})
    first = e['stored'](event_id)['stage']['acts'][0]
    e['client'].post(f"/cultural/{event_id}/act/{first['id']}/start")
    e['client'].post(order, data={'performers': 'The Hostel Band\nRaga Trio\nRaga Trio', 'start': '18:30', 'minutes': '10'})
    ev = e['stored'](event_id)
    assert [(a['name'], a['status'], a['slot']) for a in ev['stage']['acts']] == [
        ('The Hostel Band', 'waiting', '18:30'), ('Raga Trio', 'on_stage', '18:40'), ('Raga Trio', 'waiting', '18:50')]
    assert len({a['id'] for a in ev['stage']['acts']}) == 3
    assert ev['details']['performers'] == 'The Hostel Band\nRaga Trio\nRaga Trio'         # the event's page says the same
    # An act typed in the edit form joins with one click; times are optional
    e['db'].collection('events').document(event_id).update({'details': {'performers': 'The Hostel Band\nRaga Trio\nSitar Duet'}})
    assert '1 act not in the order yet' in e['client'].get(f'/cultural/{event_id}').get_data(as_text=True)
    e['coord'].post(f'/cultural/{event_id}/sync')
    assert [a['name'] for a in e['stored'](event_id)['stage']['acts']] == ['The Hostel Band', 'Raga Trio', 'Sitar Duet']
    e['client'].post(order, data={'performers': 'The Hostel Band\nRaga Trio', 'start': '18:30', 'minutes': ''})
    assert [a['slot'] for a in e['stored'](event_id)['stage']['acts']] == ['', '']
    e['client'].post(order, data={'performers': '   '})
    assert len(e['stored'](event_id)['stage']['acts']) == 2


def test_only_the_organiser_changes_who_performs(evening):
    e = evening
    event_id, _ = e['event'](performers='Raga Trio')
    for who in ('coord', 'fan'):
        assert e[who].post(f'/cultural/{event_id}/order', data={'performers': 'Someone else'}).status_code == 403
    assert e['stored'](event_id)['details']['performers'] == 'Raga Trio'


def test_a_competition_still_takes_its_registrations(evening):
    e = evening
    event_id, regs = e['event']('cultural_competition')
    e['client'].post(f'/cultural/{event_id}/order', data={'method': 'registration', 'start': '18:00', 'minutes': '5'})
    ev = e['stored'](event_id)
    assert [a['name'] for a in ev['stage']['acts']] == list(AUDIENCE) and sc.stage_of(ev) == ev['stage']
    page = e['client'].get(f'/cultural/{event_id}').get_data(as_text=True)
    assert 'Order by' in page and 'Special awards' in page and 'Who is performing?' not in page
    assert 'Meera Iyer' in e['public'](event_id)[f'/cultural/lineup/{event_id}']
