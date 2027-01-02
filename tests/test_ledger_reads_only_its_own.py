"""UPG-228: the activity points page, the transcript and the data download find a
member's teams without reading every registration, and list what they did before.
UPG-858: the page of an online test does the same."""
import pytest

from tests.test_integration_flow import _login, _unique, _user


@pytest.fixture
def person(real_app):
    app, db = real_app
    me = f"{_unique('points')}@test.edu"
    _user(db, me, 'Student', 'Asha Rao')
    made = []

    def add(collection, **data):
        _, ref = db.collection(collection).add(data)
        made.append((collection, ref.id))
        return ref.id
    events = [add('events', title=_unique('Points'), status='completed', date='2026-11-10', activity_points=5, activity_hours=2)
              for _ in range(3)]

    def reg(event_id, lead, *members):
        return add('registrations', event_id=event_id, lead_email=lead, lead_name='Lead', status='Confirmed', attendance='Present',
                   team_name=_unique('Team'), members=[{'name': 'M', 'email': m, 'status': 'Present'} for m in members])
    mine = [reg(events[0], me), reg(events[1], f"{_unique('l')}@test.edu", f' {me.upper()} ', 'other@test.edu'),
            reg(events[2], me, me)]                                   # leads it and is written in it too
    others = [reg(events[0], f"{_unique('o')}@test.edu", f"{_unique('p')}@test.edu") for _ in range(6)]
    yield {'app': app, 'db': db, 'me': me, 'mine': mine, 'others': others, 'events': events,
           'client': _login(app, me, 'Student')}
    for collection, i in reversed(made):
        db.collection(collection).document(i).delete()


def _read(work):
    """(what work() gives, the registrations the database handed over)"""
    from sqlalchemy import event

    from models_pg import Registration
    seen = set()

    def note(record, _context):
        seen.add(str(record.id))
    event.listen(Registration, 'load', note)
    try:
        return work(), seen
    finally:
        event.remove(Registration, 'load', note)


def test_the_ledger_lists_led_and_joined_teams_and_reads_no_others(person):
    from services_ledger import ledger_for
    ledger, read = _read(lambda: ledger_for(person['db'], person['me']))
    assert sorted(e['reg_id'] for e in ledger['entries']) == sorted(person['mine'])
    assert ledger['total_points'] == 15 and ledger['total_hours'] == 6
    assert {e['event_title'] for e in ledger['entries']} == {
        person['db'].collection('events').document(i).get().to_dict()['title'] for i in person['events']}
    assert read == set(person['mine'])
    page, read = _read(lambda: person['client'].get('/participant/ledger'))
    assert page.status_code == 200 and not read & set(person['others'])


def test_the_data_download_lists_the_same_teams_and_reads_no_others(person):
    import services_privacy
    found, read = _read(lambda: services_privacy.registrations_of(person['db'], person['me']))
    assert sorted(i for i, _ in found) == sorted(person['mine']) and read == set(person['mine'])
    assert services_privacy.registrations_of(person['db'], 'nobody-here@test.edu') == []


def test_the_online_test_page_reads_only_the_persons_registrations(person):
    page, read = _read(lambda: person['client'].get(f"/exams/{person['events'][0]}"))
    assert page.status_code == 200 and not read & set(person['others'])
    turned_away, read = _read(lambda: person['client'].get(f"/exams/{person['events'][1]}"))    # a member, not the lead
    assert turned_away.status_code == 302 and not read & set(person['others'])
    for a in person['db'].collection('exam_attempts').where('user_email', '==', person['me']).stream():
        person['db'].collection('exam_attempts').document(a.id).delete()
