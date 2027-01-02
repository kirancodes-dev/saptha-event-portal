"""
tests/test_privacy_records.py — UPG-854 on the real database layer: the data
download holds a person's tickets, waiting list entries, assessments, project,
sessions, votes, questions and devices, and nobody else's; after a deletion no
table holds their name, email, phone or USN, except the ones DATA_HANDLING.md
says are kept, and the event's numbers are what they were.
"""
import base64
import json
import os
import random

import pytest
from sqlalchemy import inspect, text

import services_interact
from services_privacy import anonymise_account, own_data
from tests.test_integration_flow import _create_event, _login, _unique, _user

# What docs/DATA_HANDLING.md lists as kept; and the note that ends open sign-ins
KEPT = {'audit_log', 'certificates', 'payment_orders'}


def _everywhere(words, skip=()):
    """(table, column, word) for every stored value that holds one of the words,
    also inside a QR's text."""
    from db_pg import get_engine
    engine, found = get_engine(), set()
    with engine.connect() as conn:
        for table in set(inspect(engine).get_table_names()) - set(skip):
            for row in conn.execute(text(f'SELECT * FROM "{table}"')).mappings():
                if table == 'native_document_store' and str(row.get('doc_id', '')).startswith('sub_'):
                    continue
                for column, value in row.items():
                    for word in words:
                        for hidden in (word, *(base64.urlsafe_b64encode((' ' * n + word).encode()).decode()[4:-4]
                                               for n in (0, 1, 2))):
                            if hidden.lower() in str(value).lower():
                                found.add((table, column, word))
    return found


@pytest.fixture
def life(real_app):
    """Lena leads a team with Manu at one event and waits for another; Bela was there too."""
    flask_app, db = real_app
    spoc = f"{_unique('prspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    owner = _login(flask_app, spoc, 'ClubSPOC')
    people = {k: f"{_unique(k)}@test.edu" for k in ('lena', 'manu', 'bela', 'carl', 'dina')}
    # the tests share a database, so everybody has a surname of their own
    names = {k: f'{k.title()} Quill' + ''.join(random.choices('abcdefghij', k=9)) for k in people}
    digits = str(random.randint(10**7, 10**8 - 1))
    for k, email in people.items():
        _user(db, email, 'Student', name=names[k])
    team, full = (_create_event(owner, db, _unique(t), '2031-03-03', team=True) for t in ('Live Day', 'Full Day'))
    for event in (team, full):
        db.collection('events').document(event).update({'status': 'registration_open'})

    def join(event, lead, member):
        # the confirmation, tickets and answers come from the real form
        sent = flask_app.test_client().post(f'/forms/submit/{event}', data={
            'privacy_consent': 'yes', 'full_name': names[lead], 'email': people[lead], 'phone': f'98{digits}' if lead == 'lena' else '9711111111',
            'usn': f'L{digits}' if lead == 'lena' else f'C{digits}', 'team_name': f'Team {lead}', 'member_1_name': names[member],
            'member_1_email': people[member], 'member_1_usn': f'M{digits}' if lead == 'lena' else f'D{digits}'})
        assert sent.status_code == 302, sent.get_data(as_text=True)[:200]
    join(team, 'lena', 'manu')
    limits = db.collection('events').document(full).get().to_dict()['limits']
    db.collection('events').document(full).update({'limits': {**limits, 'max_participants': 1}})
    join(full, 'carl', 'dina')
    join(full, 'lena', 'manu')   # full: the waiting list keeps the whole form

    for i, (email, said) in enumerate(((people['lena'], 'Lena asks why'), (people['bela'], 'Bela asks when'))):
        db.collection('exam_attempts').add({
            'event_id': team, 'user_email': email, 'registration_id': '', 'status': 'submitted', 'score': 3.0,
            'answers': {'q1': f'{said} in the test'}, 'violations': []})
        db.collection('notification_preferences').document(email).set({'email_enabled': bool(i)})
    with flask_app.app_context():
        from db_pg import get_session
        from models_pg import LivePoll, LivePollVote, LiveQuestion, LiveQuestionVote, PushSubscription, SessionStar
        poll = _unique('p')[:30]
        with get_session() as s:
            s.add(LivePoll(id=poll, event_id=team, question='Tea or coffee?', options_json='["Tea", "Coffee"]'))
            for email, pick, asks in ((people['lena'], 0, 'Why tea?'), (people['bela'], 1, 'Why coffee?')):
                question = _unique('q')[:30]
                s.add(LivePollVote(key=f'{poll}:{email}', poll_id=poll, choices_json=f'[{pick}]'))
                s.add(LiveQuestion(id=question, event_id=team, text=asks, asked_by=email))
                s.add(LiveQuestionVote(key=f'{question}:{email}', question_id=question))
                s.add(SessionStar(key=f'{email}:{team}:s1', email=email, event_id=team, session_id='s1'))
                s.add(PushSubscription(user_email=email, endpoint=f'https://push.example/{_unique("device")}',
                                       p256dh='k', auth_key='a'))
            s.commit()
    return {'app': flask_app, 'db': db, 'people': people, 'team': team, 'full': full, 'poll': poll,
            'names': names, 'digits': digits}


def _rows(d, collection, event):
    return [dict(x.to_dict(), id=x.id) for x in d['db'].collection(collection).where('event_id', '==', event).stream()]


def test_the_download_holds_these_records_and_nobody_elses(life):
    d, lena, bela = life, life['people']['lena'], life['people']['bela']
    client = _login(d['app'], lena, 'Student')
    sections = client.post('/compliance/export-data').get_json()['sections']
    [ticket] = sections['tickets']
    assert ticket['event_id'] == d['team'] and ticket['lead_name'] == d['names']['lena'] and ticket['ticket_code']
    [waiting] = sections['waiting_lists']
    assert waiting['event_id'] == d['full'] and waiting['phone'] == f"98{d['digits']}"
    [assessment] = sections['assessments']
    assert assessment['answers'] == {'q1': 'Lena asks why in the test'} and 'score' not in assessment
    assert {'event_id': d['team'], 'session_id': 's1', 'starred': True} in sections['agenda_sessions']
    live = sections['live_votes_and_questions']
    assert {'poll': 'Tea or coffee?', 'answer': ['Tea']} in live
    assert [x['question_asked'] for x in live if 'question_asked' in x] == ['Why tea?']
    assert [x['question_upvoted'] for x in live if 'question_upvoted' in x] == ['Why tea?']
    assert [x['service'] for x in sections['devices_that_get_notices']] == ['push.example']
    assert sections['notice_choices'] == {'email_enabled': False} or sections['notice_choices']['email_enabled'] is False

    dump = json.dumps(sections)
    for not_theirs in (bela, d['names']['bela'], d['names']['manu'], d['people']['manu'], 'Why coffee?', 'https://push.example'):
        assert not_theirs not in dump, not_theirs
    assert 'signed_token' not in json.dumps(sections['tickets'])   # opens the door, so it isn't in a file


def test_the_teams_project_is_in_the_download_without_its_marks(life):
    d, db = life, life['db']
    [reg] = _rows(d, 'registrations', d['team'])
    db.collection('project_submissions').document('sub_' + _unique('x')).set({
        'event_id': d['team'], 'registration_id': reg['id'], 'team_name': 'Team lena', 'project_title': 'Quiet Kettle',
        'github_url': 'https://github.example/kettle', 'total_score': 41.5})
    with d['app'].app_context():
        for who in ('lena', 'manu'):   # the lead and the member; not Bela
            [project] = own_data(db, d['people'][who])['sections']['projects']
            assert project['project_title'] == 'Quiet Kettle' and 'total_score' not in project
        assert own_data(db, d['people']['bela'])['sections']['projects'] == []


@pytest.mark.parametrize('who', ['lena', 'manu'])   # the team's lead, and a member
def test_after_a_deletion_nothing_holds_the_person(life, who):
    d, email = life, life['people'][who]
    words = [email, d['names'][who], *({'lena': (f"98{d['digits']}", f"L{d['digits']}"), 'manu': (f"M{d['digits']}",)}[who])]
    assert _everywhere(words, KEPT)
    numbers = {c: len(_rows(d, c, e)) for c, e in (('registrations', d['team']), ('tickets', d['team']),
                                                   ('waitlists', d['full']), ('exam_attempts', d['team']))}
    with d['app'].app_context():
        counted = services_interact.results(services_interact.get_poll(d['poll']))
        anonymise_account(d['db'], email)
        assert _everywhere(words, KEPT) == set()
        assert services_interact.results(services_interact.get_poll(d['poll'])) == counted   # the vote still counts
    assert numbers == {c: len(_rows(d, c, e)) for c, e in (('registrations', d['team']), ('tickets', d['team']),
                                                           ('waitlists', d['full']), ('exam_attempts', d['team']))}
    left = {'lena', 'manu', 'bela'} - {who}   # and nobody else lost anything
    for other in left:
        assert _everywhere([d['people'][other]], KEPT), other


def test_a_deleted_person_is_not_moved_up_from_the_waiting_list(life):
    d = life
    with d['app'].app_context():
        anonymise_account(d['db'], d['people']['lena'])
    assert [w['status'] for w in _rows(d, 'waitlists', d['full'])] == ['cancelled']


def test_a_transferred_tickets_history_forgets_a_deleted_holder(life):
    d, db, bela = life, life['db'], life['people']['bela']
    [reg] = _rows(d, 'registrations', d['team'])
    db.collection('registrations').document(reg['id']).update({'transfers': [
        {'from': bela, 'from_name': d['names']['bela'], 'to': d['people']['lena'], 'by': bela, 'at': '2031-01-01'}]})
    with d['app'].app_context():
        anonymise_account(db, bela)
        assert _everywhere([bela, d['names']['bela']], KEPT) == set()
    [reg] = _rows(d, 'registrations', d['team'])
    assert reg['transfers'][0]['to'] == d['people']['lena'] and reg['transfers'][0]['at'] == '2031-01-01'


def test_the_leads_download_says_nothing_about_the_members(life):
    d = life
    with d['app'].app_context():
        dump = json.dumps(own_data(d['db'], d['people']['lena'])['sections'], default=str)
    assert d['names']['lena'] in dump and f"98{d['digits']}" in dump
    for not_hers in (d['names']['manu'], d['people']['manu'], f"M{d['digits']}"):
        assert not_hers not in dump, not_hers


def test_the_data_page_names_what_is_still_not_reached():
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), 'docs', 'DATA_HANDLING.md'),
              encoding='utf-8') as handle:
        page = ' '.join(handle.read().split())
    left = page.split('**Not reached by the download or the deletion today**')[1].split(' ## ')[0]
    assert 'files the person uploaded' in left and 'judge' in left and 'UPG-286' in left
    for reached in ('push', 'waiting list', 'ticket', 'starred'):
        assert reached not in left and reached in page.lower(), reached
