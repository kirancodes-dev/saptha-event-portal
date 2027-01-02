"""
tests/test_certificate_issue_centre.py — UPG-805 on the real database layer: an
event's certificates in four steps (design, people, check, send), people from a
list, the check before anything goes out, the print file and the ZIP, and a run
of 500 that goes on where it stopped. What the page's scripts do is in
tests/test_certificate_issue_browser.py.
"""
import csv
import io
import json
import re
import time
import zipfile

import pytest

import certificate_pdf
import services_certificate_lists as lists
import services_certificate_people as people
import services_certificate_runs as runs
import services_certificate_studio as studio
import services_certificates as certs
import utils_storage
from services_pdf_read import open_pdf
from tests.test_certificate_issuing import _audit, _flash, site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_designs import drawing
from tests.test_integration_flow import _login, _unique, _user
from utils_storage import get_private

JSON = {'Accept': 'application/json'}


def _page(client, event_id, more=''):
    resp = client.get(f'/certificates/events/{event_id}{more}')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def _steps(html):
    """{'Design': ('done', 'Ready to print'), …} from the bar, and the line that says what is next."""
    found = re.findall(r'ci-step ci-step--(\w+)" href="#(\w+)">.*?ci-step__text">(.*?)</span>', html, re.S)
    assert [key for _, key, _ in found] == ['design', 'people', 'check', 'send']
    line = re.search(r'class="ci-next__tag">Next</span>(.*?)</p>', html, re.S).group(1)
    to = re.search(r'<a class="btn btn-primary" href="#(\w+)">Go to', html).group(1)
    return {key: (state, text) for state, key, text in found}, to, line


def _post(d, event_id, address, data=None, status=200, who='owner', **more):
    """What a script gets: the answer in JSON."""
    resp = d[who].post(f'/certificates/events/{event_id}{address}', data=data, headers=JSON, **more)
    assert resp.status_code == status, (resp.status_code, resp.get_data(as_text=True)[:400])
    answer = resp.get_json()
    assert answer['ok'] is (status == 200)
    return answer


def _event(d, event_id):
    return dict(d['db'].collection('events').document(event_id).get().to_dict() or {}, id=event_id)


def _use_design(d, event_id, doc=None):
    """A studio design in use for every kind of certificate of the event."""
    me = {'user_id': d['people']['owner'], 'name': 'Owner'}
    kept = studio.create(d['db'], me, 'Used here', doc or drawing(signs=True), event_id=event_id)
    studio.use(d['db'], me, _event(d, event_id), kept['id'], ['all'])


def _issue(d, event_id, **data):
    assert d['owner'].post(f'/certificates/events/{event_id}/issue', data=dict({'which': 'all'}, **data)).status_code == 302


def _pages(pdf):
    """The text of each page of a PDF."""
    with open_pdf(pdf) as doc:
        return [' '.join(doc[i].get_textpage().get_text_range().split()) for i in range(len(doc))]


# ── Criterion 1: four steps, each with its state ────────────────────────────

def test_each_step_says_where_it_stands_from_the_first_visit_to_the_last_certificate(site):  # noqa: F811
    d = site
    event_id = d['event'](signed=False)
    steps, to, line = _steps(_page(d['owner'], event_id))                 # without a design that can be printed
    assert steps['design'] == ('you', 'A signature is missing') and to == 'design' and 'signatory' in line
    assert steps['send'][0] == 'wait'

    event_id = d['event']()                                                 # without people
    steps, to, line = _steps(_page(d['owner'], event_id))
    assert steps['design'][0] == 'done' and steps['people'] == ('you', 'Only the organiser so far')
    assert to == 'people' and 'add them from a list' in line

    d['reg'](event_id, 'Asha Rao')
    d['reg'](event_id, 'KIRAN B')
    steps, to, _ = _steps(_page(d['owner'], event_id))                    # one name to look at
    assert steps['people'] == ('done', '3 certificates for 3 people')      # the organiser's too
    assert steps['check'] == ('you', '1 certificate to look at') and to == 'check'
    _post(d, event_id, '/people/names', {'all': '1'})
    steps, to, line = _steps(_page(d['owner'], event_id))                 # ready
    assert steps['check'] == ('done', 'Nothing wrong found') and steps['send'] == ('you', '3 to make')
    assert to == 'send' and line == 'Make and email 3 certificates: everything is ready.'

    pairs = [f"{r['person_key']}|{r['cert_type']}" for r in certs.recipients(d['db'], event_id, _event(d, event_id))]
    run = runs._saved(d['db'], event_id, 'x', pairs, kinds=[], reason='bulk')
    html = _page(d['owner'], event_id)                                      # running
    steps, to, line = _steps(html)
    assert steps['send'] == ('busy', '0 of 3 made') and to == 'send' and 'being made' in line
    assert f'data-run="{run["id"]}" data-run-state="queued"' in html and '0 of 3 done, 0 failed' in html
    assert re.search(r'class="ci-main"[^>]*\bhidden>', html)               # one run at a time: no second start

    runs.work(d['db'], run['id'])
    html = _page(d['owner'], event_id)                                      # finished
    steps, to, line = _steps(html)
    assert steps['check'] == ('done', 'Everything is made') and steps['send'] == ('done', '3 made')
    assert line.startswith('Every certificate is made (3)') and 'Print file' in html
    assert f'/certificates/events/{event_id}/list' in html


def test_before_the_event_has_ended_the_page_says_when(site):  # noqa: F811
    d = site
    event_id = d['event'](status='active', date='2031-05-05', end_date='2031-05-05')
    d['reg'](event_id, 'Asha Rao')
    html = _page(d['owner'], event_id)
    steps, _, line = _steps(html)
    assert steps['send'] == ('wait', 'After the event has ended') and '5 May 2031' in line
    assert re.search(r'<button[^>]*disabled[^>]*aria-describedby="issue-problem"', html)


def test_everything_the_old_page_could_do_is_still_there(site, monkeypatch):  # noqa: F811
    d = site
    event_id = d['event'](staff=[])
    d['reg'](event_id, 'Asha Rao')
    d['reg'](event_id, 'Kiran B')
    d['event']()                                                            # another event to copy signatories from
    base = f'/certificates/events/{event_id}'
    html = _page(d['owner'], event_id)
    for form in ('signatories', 'signatories/order', 'signatories/copy', 'style', 'design', 'participation', 'auto',
                 'issue', 'issue_one', 'award'):
        assert f'action="{base}/{form}"' in html, form
    assert f'href="{base}/designer"' in html and '/signatories/' in html and '/delete"' in html

    real = certs.render
    monkeypatch.setattr(certs, 'render', lambda event, cert: (_ for _ in ()).throw(RuntimeError('printer jam'))
                        if cert['name'] == 'Kiran B' else real(event, cert))
    _issue(d, event_id)
    html = _page(d['owner'], event_id)
    run = runs.for_event(d['db'], event_id)[0]
    assert '2 of 3 done, 1 failed' in html and 'printer jam' in html
    for form in ('revoke', 'check_files', f"runs/{run['id']}/retry", 'print'):
        assert f'action="{base}/{form}"' in html, form
    assert _steps(html)[0]['send'] == ('you', '1 certificate not made')
    monkeypatch.setattr(certs, 'render', real)
    d['owner'].post(f"{base}/runs/{run['id']}/retry")
    assert {c['name'] for c in certs.for_event(event_id)} == {'Asha Rao', 'Kiran B', 'Test User'}

    number = next(c['number'] for c in certs.for_event(event_id) if c['name'] == 'Asha Rao')
    d['owner'].post(f'{base}/revoke', data={'number': number, 'reason': 'Was not there'})
    html = _page(d['owner'], event_id)
    assert f'action="{base}/restore"' in html and 'Was not there' in html
    listed = d['owner'].get(f'{base}/list').get_data(as_text=True)
    assert f'{base}/export.csv' in listed and f'{base}/export.xlsx' in listed


def test_what_failed_stands_above_the_main_button_with_its_reason(site, monkeypatch):  # noqa: F811
    d = site
    event_id = d['event']()
    for name in ('Asha Rao', 'Kiran B'):
        d['reg'](event_id, name)
    real = certs.render
    monkeypatch.setattr(certs, 'render', lambda event, cert: (_ for _ in ()).throw(RuntimeError('printer jam'))
                        if cert['name'] == 'Kiran B' else real(event, cert))
    _issue(d, event_id)

    def failed(html):
        steps, to, line = _steps(html)
        assert html.count('Retry the failed ones') == 1 and to == 'send' and 'could not be' in line
        assert html.index('id="step-send"') < html.index('id="failed"') < html.index('id="runs"')
        box = re.search(r'id="failed">(.*?)</form>', html, re.S).group(1)
        return steps['send'], line, ' '.join(re.sub(r'<[^>]+>', ' ', box).split())
    html = _page(d['owner'], event_id)
    send, line, box = failed(html)
    main = re.compile(r'<form[^>]*class="ci-main"[^>]*>')
    assert ' hidden' in main.search(html).group(0)                          # "Retry" does all that is left
    d['reg'](event_id, 'Meera S')
    html = _page(d['owner'], event_id)
    assert html.index('id="failed"') < html.index('class="ci-main"') and ' hidden' not in main.search(html).group(0)
    assert send == ('you', '1 certificate not made') and line.startswith('1 certificate could not be made.')
    assert '1 of 3 certificates could not be made' in box and 'Kiran B (participation): printer jam' in box
    assert 'The other 2 are made' in box
    monkeypatch.setattr(certs, 'render', real)
    d['owner'].post(f"/certificates/events/{event_id}/runs/{runs.for_event(d['db'], event_id)[0]['id']}/retry")
    assert 'id="failed"' not in _page(d['owner'], event_id)
    _issue(d, event_id)

    # The same for emails that didn't go out, although every certificate is made
    import utils_email
    monkeypatch.setattr(utils_email, '_send', lambda *a, **k: False)
    number = next(c['number'] for c in certs.for_event(event_id) if c['name'] == 'Asha Rao')
    _post(d, event_id, '/emails', {'number': number})
    send, line, box = failed(_page(d['owner'], event_id))
    assert send == ('you', '1 email not sent') and line.startswith('1 email could not be sent.')
    assert '1 of 1 emails could not be sent' in box and 'Asha Rao' in box and "wasn't sent" in box.replace('&#39;', "'")
    monkeypatch.setattr(utils_email, '_send', lambda *a, **k: True)
    d['owner'].post(f"/certificates/events/{event_id}/runs/{runs.for_event(d['db'], event_id)[0]['id']}/retry")
    html = _page(d['owner'], event_id)
    assert 'id="failed"' not in html and _steps(html)[0]['send'] == ('done', '4 made')


def test_the_main_button_does_not_make_a_list_nobody_looked_at(site):  # noqa: F811
    d = site
    event_id = d['event']()
    d['reg'](event_id, 'Asha Rao')
    seen = re.search(r'name="seen" value="(\w+)"', _page(d['owner'], event_id)).group(1)
    d['reg'](event_id, 'Somebody New')                                      # joins after the organiser looked
    resp = d['owner'].post(f'/certificates/events/{event_id}/issue', data={'which': 'all', 'seen': seen})
    assert resp.headers['Location'].endswith('#check') and 'The list changed since you checked it' in _flash(d['owner'])
    assert certs.for_event(event_id) == [] and runs.for_event(d['db'], event_id) == []
    seen = re.search(r'name="seen" value="(\w+)"', _page(d['owner'], event_id)).group(1)
    _issue(d, event_id, seen=seen)
    assert {c['name'] for c in certs.for_event(event_id)} == {'Asha Rao', 'Somebody New', 'Test User'}


# ── Criterion 2: people from a list ─────────────────────────────────────────

def _xlsx(rows, more=()):
    from openpyxl import Workbook
    book = Workbook()
    for row in rows:
        book.active.append(row)
    for name, sheet_rows in more:
        sheet = book.create_sheet(name)
        for row in sheet_rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


@pytest.mark.parametrize('data, text', [
    ('﻿Full Name;E-mail;Roll No\r\n"Rao; Asha";asha@test.edu;12345678901\r\nಮೀನಾ ಗೌಡ;;1SN22CS002\r\n'.encode('utf-8'), ''),
    ('sep=;\nFull Name;E-mail;Roll No\n"Rao; Asha";asha@test.edu;12345678901\nಮೀನಾ ಗೌಡ;;1SN22CS002\n'.encode('utf-16'), ''),
    (b'', 'Participant Name\tMail ID\tUSN\n\nRao; Asha\tasha@test.edu\t12345678901\n\n\nಮೀನಾ ಗೌಡ\t\t1SN22CS002\n'),
    (b'', 'USN,Email address,NAME OF THE STUDENT\n12345678901,ASHA@test.edu,"Rao; Asha"\n1SN22CS002,,"ಮೀನಾ ಗೌಡ"'),
    (_xlsx([['List of students'], [], ['Sl. No', 'Student Name', 'Email', 'USN'], [1, ' Rao;  Asha ', 'asha@test.edu', 12345678901],
            [None, None, None, None], [2, 'ಮೀನಾ ಗೌಡ', None, '1SN22CS002']]), ''),
])
def test_a_list_is_read_from_awkward_files(data, text):
    table = lists.read(data=data, filename='list', text=text)
    found = lists.people(table['rows'], table['match'], table['lines'])
    got = [(p['name'], p.get('email', '').lower(), p.get('usn', '')) for p in found]
    assert got == [('Rao; Asha', 'asha@test.edu', '12345678901'), ('ಮೀನಾ ಗೌಡ', '', '1SN22CS002')]


def test_plain_names_a_second_sheet_and_other_files():
    def names(**given):
        table = lists.read(**given)
        return [(p['name'], p.get('email', '')) for p in lists.people(table['rows'], table['match'], table['lines'])]
    assert names(text='1. Asha Rao\n2. Kiran B <kiran@test.edu>\n\n3) Meera S') == [
        ('Asha Rao', ''), ('Kiran B', 'kiran@test.edu'), ('Meera S', '')]
    assert names(text='Asha Rao, Kiran B, Meera S') == [('Asha Rao', ''), ('Kiran B', ''), ('Meera S', '')]
    assert names(text='First Name,Last Name\nAsha,Rao') == [('Asha Rao', '')]
    assert names(text='Naam,Mail\nAsha Rao,asha@test.edu') == [('Asha Rao', 'asha@test.edu')]
    book = _xlsx([['Notes only']], more=[('Winners', [['Name'], ['Asha Rao']])])
    assert lists.read(data=book)['sheets'] == ['Sheet', 'Winners']
    assert names(data=book, sheet='Winners') == [('Asha Rao', '')]
    for data, said in ((b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'0' * 600, 'older Excel file'), (b'%PDF-1.4 x', "can't be read"),
                       (b'PK\x03\x04 not a zip', ''), (b'x' * (lists.MAX_BYTES + 1), 'larger than 2 MB'),
                       (('Name\n' + 'A Person\n' * (lists.MAX_ROWS + 1)).encode(), '2,000')):
        with pytest.raises(lists.ListError) as refused:
            table = lists.read(data=data)
            lists.people(table['rows'], table['match'], table['lines'])
        assert said in str(refused.value)


def test_a_list_shows_its_problems_before_anything_is_saved_and_its_people_get_certificates(site):  # noqa: F811
    d = site
    event_id = d['event']()
    d['reg'](event_id, 'Asha Rao', lead_email='asha@test.edu')
    text = ('Name\tEmail\tUSN\tCertificate\tCollege\n'
            'Asha Rao\tasha@test.edu\t\t\t\n'                                # is in the event already
            'K. R. D’SOUZA\tkr@test.edu\t1SN22CS007\t\tExample College\n'     # capitals
            '\tnobody@test.edu\t\t\t\n'                                      # no name
            'Meera S\tmeera@test\t\t\t\n'                                    # an email address with a mistake
            'Ravi T\travi@test.edu\t\tJudgee\t\n'                            # a kind that doesn't exist
            'Kala N\tkala@test.edu\t\tVolunteer\t\n'
            'Kala N\tkala@test.edu\t\tvolunteers\t\n')                       # twice in the list
    read = _post(d, event_id, '/people/read', {'text': text})
    codes = [{p['code'] for p in r['problems']} for r in read['rows']]
    states = [r['state'] for r in read['rows']]
    assert states == ['skip', 'look', 'stop', 'stop', 'stop', 'ready', 'skip'] and read['counts']['stop'] == 3
    assert codes[0] == {'known'} and codes[1] == {'capitals'} and codes[2] == {'name'} and codes[3] == {'email'}
    assert codes[4] == {'kind'} and codes[6] == {'twice'}
    assert read['rows'][1]['problems'][0]['better'] == 'K. R. D’Souza'
    assert people.listed(event_id) == [] and len(certs.recipients(d['db'], event_id, _event(d, event_id))) == 2

    refused = _post(d, event_id, '/people', json={'people': read['rows'], 'kind': 'participation'}, status=409)
    assert refused['checked']['counts']['stop'] == 3 and people.listed(event_id) == []
    rows = read['rows']
    rows[1]['name'], rows[2]['out'], rows[3]['email'], rows[4]['cert_type'] = 'K. R. D’Souza', True, 'meera@test.edu', 'judge'
    saved = _post(d, event_id, '/people', json={'people': rows, 'kind': 'participation', 'source': 'guests.xlsx'})
    assert saved['saved'] == 4 and _audit(d['db'], 'CERT_PEOPLE_ADDED', event_id)

    _issue(d, event_id)
    made = {(c['name'], c['cert_type']): c for c in certs.for_event(event_id) if c['cert_type'] != 'organiser'}
    assert set(made) == {('Asha Rao', 'participation'), ('K. R. D’Souza', 'participation'), ('Meera S', 'participation'),
                         ('Ravi T', 'judge'), ('Kala N', 'volunteer')}
    cert = made['K. R. D’Souza', 'participation']
    assert 'K. R. D’Souza' in certificate_pdf.text_of(get_private(cert['pdf_key'])) and cert['email'] == 'kr@test.edu'
    assert cert['data']['usn'] == '1SN22CS007'
    checked = d['app'].test_client().get(f"/verify/{cert['number']}", follow_redirects=True).get_data(as_text=True)
    assert 'K. R. D’Souza' in checked and cert['number'] in checked        # like any other certificate


def test_a_column_of_prizes_names_the_certificate(site):  # noqa: F811
    d = site
    event_id = d['event']()
    read = _post(d, event_id, '/people/read', {'text': 'Name,Prize\nAsha Rao,1st\nKiran B,Second Prize\nMeera S,3\n'
                                                       'Ravi T,Consolation\nKala N,\nLata K,Best of all'})
    got = [(r['cert_type'], r['position'], r['state']) for r in read['rows']]
    assert got[:5] == [('winner', 1, 'ready'), ('runner_up', 2, 'ready'), ('position', 3, 'ready'), ('merit', None, 'ready'),
                       ('participation', None, 'ready')] and got[5][2] == 'stop'


def test_columns_can_be_matched_by_hand(site):  # noqa: F811
    d = site
    event_id = d['event']()
    table = _post(d, event_id, '/people/read', {'text': 'Foo,Bar\nAsha Rao,Design\nKiran B,Coding'})['table']
    assert 'the first line counts as a person' in table['notes'][0]
    again = _post(d, event_id, '/people/check', json={'table': dict(table, match=['name', 'team']), 'kind': 'volunteer'})
    assert [(r['name'], r['team'], r['cert_type']) for r in again['rows'][1:]] == [
        ('Asha Rao', 'Design', 'volunteer'), ('Kiran B', 'Coding', 'volunteer')]


def test_people_of_a_list_can_be_changed_and_removed_until_their_certificate_is_made(site):  # noqa: F811
    d = site
    event_id = d['event']()
    _post(d, event_id, '/people', {'name': 'Asha Rao', 'email': 'asha@test.edu', 'cert_type': 'judge'})    # typed in
    _post(d, event_id, '/people', json={'people': [{'name': 'Kiran B'}, {'name': 'Meera S'}], 'kind': 'participation'})
    asha, kiran, meera = people.listed(event_id)
    assert [p['name'] for p in (asha, kiran, meera)] == ['Asha Rao', 'Kiran B', 'Meera S'] and asha['cert_type'] == 'judge'
    _post(d, event_id, '/people/change', {'id': asha['id'], 'name': 'Asha K. Rao', 'cert_type': 'speaker'})
    _post(d, event_id, '/people/change', {'id': kiran['id'], 'email': 'not an address'}, status=400)
    _post(d, event_id, '/people/remove', {'batch': meera['batch']})        # the whole list goes
    assert [(p['name'], p['cert_type'], p['email']) for p in people.listed(event_id)] == [
        ('Asha K. Rao', 'speaker', 'asha@test.edu')]
    _issue(d, event_id)
    asha = people.listed(event_id)[0]
    assert 'has the certificate already' in _post(d, event_id, '/people/change', {'id': asha['id'], 'name': 'X Y'}, 400)['error']
    assert 'certificates are made' in _post(d, event_id, '/people/remove', {'id': asha['id']}, 400)['error']


def test_names_keep_their_initials_when_they_are_written_properly():
    for given, better in (('K. R. SHENOY', 'K. R. Shenoy'), ("ANIL D'SOUZA", "Anil D'Souza"), ('asha rao', 'Asha Rao'),
                          ('RAVI KUMAR B K', 'Ravi Kumar B K'), ('MARY-ANN JOSEPH', 'Mary-Ann Joseph')):
        assert people.name_problem(given)['better'] == better
    for right in ('K. R. Shenoy', 'ಮೀನಾ ಗೌಡ', 'Asha Rao', 'McDonald J'):
        assert people.name_problem(right) is None


def test_the_example_list_can_be_given_back(site):  # noqa: F811
    d = site
    event_id = d['event']()
    example = d['owner'].get('/certificates/people-example.xlsx').data
    read = _post(d, event_id, '/people/read', {'file': (io.BytesIO(example), 'Example.xlsx')},
                 content_type='multipart/form-data')
    assert read['counts'].get('stop', 0) == 0 and len(read['rows']) == 3
    assert [r['cert_type'] for r in read['rows']] == ['participation', 'winner', 'volunteer']


# ── Criterion 3: what the check shows is what is made ───────────────────────

def test_the_check_shows_every_certificate_and_the_run_makes_the_same_ones(site):  # noqa: F811
    d = site
    event_id = d['event'](staff=[{'name': 'Dr. Vani K', 'email': 'vani@test.edu', 'role': 'Judge'}])
    _use_design(d, event_id)
    for name in ('Asha Rao', 'Kiran B', 'MEERA S'):
        d['reg'](event_id, name)
    _post(d, event_id, '/people', json={'people': [{'name': 'Ravi T', 'topic': 'Robots at work', 'grade': 'A+'},
                                                   {'name': 'Asha Rao', 'usn': '1SN22CS050'}], 'kind': 'participation'})
    shown = d['owner'].get(f'/certificates/events/{event_id}/check.json').get_json()
    assert sorted((p['name'], p['kind']) for p in shown['people']) == [
        ('Asha Rao', 'participation'), ('Asha Rao', 'participation'), ('Dr. Vani K', 'judge'), ('Kiran B', 'participation'),
        ('MEERA S', 'participation'), ('Ravi T', 'participation'), ('Test User', 'organiser')]
    wrong = {(p['name'], code) for p in shown['people'] for code in p['problems']}
    assert {('MEERA S', 'capitals'), ('Asha Rao', 'same'), ('Ravi T', 'email')} <= wrong
    assert not any(name in ('Kiran B', 'Dr. Vani K', 'Test User') for name, _ in wrong)

    _issue(d, event_id, seen=shown['seen'])
    made = {f"{c['person_key']}|{c['cert_type']}": c for c in certs.for_event(event_id)}
    assert set(made) == {p['pair'] for p in shown['people']}
    for p in shown['people']:
        values = dict(shown['kinds'][p['kind']]['values'], **p['values'])
        printed = ' '.join(certificate_pdf.text_of(get_private(made[p['pair']]['pdf_key'])).split())
        for field in ('title', 'name', 'phrase', 'event', 'date', 'topic', 'grade'):
            assert ' '.join(str(values.get(field) or '').split()) in printed, (p['name'], field)
    ravi = next(p for p in shown['people'] if p['name'] == 'Ravi T')
    assert ravi['values']['topic'] == 'Robots at work' and ravi['values']['grade'] == 'A+'


def test_every_problem_can_be_put_right_or_found_right_in_the_check(site):  # noqa: F811
    d = site
    event_id = d['event']()
    _use_design(d, event_id)
    long_name = 'Venkata Satya Naga Lakshmi Narasimha Rajeswari Subrahmanyam Chandrasekharan Iyer'
    for name in ('Asha 🎓 Rao', 'KIRAN B', 'pranav patil', 'A. B. Shah', 'A B SHAH', long_name, 'Plain Name'):
        d['reg'](event_id, name)

    def look():
        said = d['owner'].get(f'/certificates/events/{event_id}/check.json').get_json()
        return {p['name']: set(p['problems']) for p in said['people'] if p['problems']}, said['people']
    problems, all_ = look()
    assert problems == {'Asha 🎓 Rao': {'letters'}, 'KIRAN B': {'capitals'}, 'pranav patil': {'capitals'},
                        'A. B. Shah': {'same'}, 'A B SHAH': {'same', 'capitals'}, long_name: {'small'}}
    pair = {p['name']: p['pair'] for p in all_}
    html = _page(d['owner'], event_id)
    assert re.findall(r'data-problem="(\w+)"', html) == ['letters', 'capitals', 'same', 'small']

    said = _post(d, event_id, '/people/names', {'key': pair['Asha 🎓 Rao'].rsplit('|', 1)[0], 'name': 'Asha Rao'})
    assert said['left'] == 5 and said['step'] == '5 certificates to look at'
    marks = dict(re.findall(r'name="mark" value="([^"]+)"><input type="hidden" name="said" value="([^"]*)"', html))
    small = next(m for m in marks if m.startswith('small|'))
    _post(d, event_id, '/people/right', {'mark': small, 'said': marks[small]})
    _post(d, event_id, '/people/names', {'all': '1'})
    _post(d, event_id, '/people/right', {'code': 'same'})
    problems, all_ = look()
    assert problems == {} and {'Asha Rao', 'Kiran B', 'Pranav Patil', 'A B Shah'} <= {p['name'] for p in all_}
    assert _steps(_page(d['owner'], event_id))[0]['check'] == ('done', 'Nothing wrong found')
    _issue(d, event_id)
    assert {'Asha Rao', 'Kiran B', 'Pranav Patil'} <= {c['name'] for c in certs.for_event(event_id)}


def test_a_built_in_page_is_checked_too_and_drawn_by_the_server(site):  # noqa: F811
    d = site
    event_id = d['event']()
    d['reg'](event_id, 'Asha 🎓 Rao')
    shown = d['owner'].get(f'/certificates/events/{event_id}/check.json').get_json()
    assert shown['kinds']['participation']['doc'] is None and shown['people'][0]['problems'] == ['letters']
    picture = d['owner'].get(f'/certificates/events/{event_id}/check.webp', query_string={'pair': shown['people'][0]['pair']})
    assert picture.status_code == 200 and picture.data[8:12] == b'WEBP'
    assert d['owner'].get(f'/certificates/events/{event_id}/check.webp?pair=nobody').status_code == 404


# ── Criterion 4: the print file and the ZIP ─────────────────────────────────

@pytest.fixture
def printed(site):  # noqa: F811
    d = site
    event_id = d['event'](staff=[{'name': 'Dr. Vani K', 'email': 'vani@test.edu', 'role': 'Judge'}])
    _use_design(d, event_id)
    for name, usn in (('Meera S', '1SN22CS003'), ('Asha Rao', '1SN22CS009'), ('kiran b', '1SN22CS001'), ('Asha Rao', '1SN22CS002')):
        d['reg'](event_id, name, lead_usn=usn)
    _post(d, event_id, '/people', json={'people': [{'name': 'ಮೀನಾ ಗೌಡ: "2/3"', 'usn': '=1+1'}], 'kind': 'volunteer'})
    _issue(d, event_id)
    gone = next(c for c in certs.for_event(event_id) if c['name'] == 'Meera S')
    d['owner'].post(f'/certificates/events/{event_id}/revoke', data={'number': gone['number'], 'reason': 'Was not there'})
    return dict(d, event_id=event_id, kinds=['participation', 'judge', 'volunteer'], gone=gone,
                valid=[c for c in certs.for_event(event_id) if c['status'] == 'valid' and c['cert_type'] != 'organiser'])


def _file(d, address, who='owner', **data):
    resp = d[who].post(f"/certificates/events/{d['event_id']}/{address}", data=dict({'kinds': d['kinds']}, **data))
    assert resp.status_code == 200, resp.headers.get('Location')
    return resp


def test_the_print_file_holds_every_current_certificate_once_in_the_chosen_order(printed):
    d = printed
    numbers = {c['number'] for c in d['valid']}
    found = _file(d, 'print')
    assert found.mimetype == 'application/pdf' and 'no-store' in found.headers['Cache-Control']
    pages = _pages(found.data)
    assert len(pages) == len(numbers) == 5 and d['gone']['number'] not in ' '.join(pages)
    on = [next(n for n in numbers if n in text) for text in pages]
    assert set(on) == numbers                                               # each once
    name = {c['number']: c['name'].casefold() for c in d['valid']}
    assert [name[n] for n in on] == sorted(name.values())
    assert _audit(d['db'], 'CERT_PRINT_FILE', d['event_id'])

    usn = {c['number']: c['data'].get('usn') or '' for c in d['valid']}
    d['kinds'] = ['participation']
    pages = _pages(_file(d, 'print', order='usn').data)
    assert [usn[next(n for n in numbers if n in text)] for text in pages] == ['1SN22CS001', '1SN22CS002', '1SN22CS009']
    two = _pages(_file(d, 'print', per_sheet='2').data)
    assert len(two) == 2 and sum(text.count('SE-') >= 1 for text in two) == 2 and two[0].count('Asha Rao') == 2
    with open_pdf(_file(d, 'print', per_sheet='2').data) as doc:
        assert [round(x) for x in doc[0].get_size()] == [595, 842]          # A4, upright, two landscape pages on it


def test_the_zip_holds_one_file_each_with_a_readable_name_and_a_list(printed):
    d = printed
    found = _file(d, 'zip')
    with zipfile.ZipFile(io.BytesIO(found.data)) as archive:
        names = archive.namelist()
        assert names[-1] == 'List of certificates.csv' and len(names) == 6 == len(set(names))
        for cert in d['valid']:
            [name] = [n for n in names if cert['number'] in n]
            assert archive.read(name) == get_private(cert['pdf_key'])        # the stored file itself
            assert not re.search(r'[\\/:*?"<>|]', name)
        assert any(n.startswith('Asha Rao - Certificate of Participation - SE-') for n in names)
        assert any(n.startswith('ಮೀನಾ ಗೌಡ 2 3 - ') for n in names)
        listed = list(csv.DictReader(io.StringIO(archive.read(names[-1]).decode('utf-8-sig'))))
    assert [r['File'] for r in listed] == names[:-1] and {r['Number'] for r in listed} == {c['number'] for c in d['valid']}
    assert not any(cell.startswith('=') for r in listed for cell in r.values())       # a formula is only text
    assert _audit(d['db'], 'CERT_ZIP', d['event_id'])


def test_only_the_chosen_ones_and_a_missing_file_is_named(printed, monkeypatch):
    d = printed
    asha = [c['number'] for c in d['valid'] if c['name'] == 'Asha Rao']
    assert len(_pages(_file(d, 'print', kinds=[], number=asha).data)) == 2
    resp = d['owner'].post(f"/certificates/events/{d['event_id']}/print")
    assert resp.status_code == 302 and 'Choose at least one kind of certificate' in _flash(d['owner'])

    broken, real = d['valid'][0], utils_storage.get_private
    monkeypatch.setattr(utils_storage, 'get_private', lambda key: b'nothing' if key == broken['pdf_key'] else real(key))
    said = _post(d, d['event_id'], '/print', {'kinds': d['kinds']}, 400)['error']
    assert broken['name'] in said and broken['number'] in said
    assert len(_pages(_file(d, 'print', leave_out='1').data)) == 4


# ── Who may do it ───────────────────────────────────────────────────────────

def test_only_those_who_may_issue_reach_any_of_it(printed):
    d, base = printed, f"/certificates/events/{printed['event_id']}"
    run = runs.for_event(d['db'], d['event_id'])[0]['id']
    before = json.dumps([certs.for_event(d['event_id']), people.listed(d['event_id'])], default=str)
    number = d['valid'][0]['number']
    posts = {'/people/read': {'text': 'A B'}, '/people/check': {}, '/people': {'name': 'A B'}, '/people/change': {'id': 'x'},
             '/people/remove': {'batch': 'x'}, '/people/names': {'all': '1'}, '/people/right': {'mark': 'x|y', 'said': 'z'},
             f'/runs/{run}/go-on': {}, '/emails': {'number': number}, '/take-back': {'number': number, 'reason': 'x'},
             '/correct': {'number': number, 'name': 'X'}, '/print': {'kinds': 'judge'}, '/zip': {'kinds': 'judge'},
             '/later': {'at': '2099-01-01T09:00', 'which': 'all'}, '/later/cancel': {}, '/remind': {}, '/remind/auto': {'days': '3'}}
    addresses = {r.rule.split('<event_id>')[1].replace('<run_id>', run) for r in d['app'].url_map.iter_rules()
                 if r.endpoint.startswith('certificate_issue.') and '<event_id>' in r.rule and 'POST' in r.methods}
    assert addresses == set(posts)                                          # a new address belongs in this test
    outside = d['app'].test_client()
    for address, data in posts.items():
        assert d['other'].post(base + address, data=data).status_code == 403, address
        assert outside.post(base + address, data=data).status_code in (302, 401), address
    for address in ('/check.json', '/check.webp?pair=x', '/progress.json'):
        assert d['other'].get(base + address).status_code == 403, address
        assert outside.get(base + address).status_code in (302, 401), address
    assert json.dumps([certs.for_event(d['event_id']), people.listed(d['event_id'])], default=str) == before


# ── Criterion 5: 500 in chunks, and on after a stop ─────────────────────────

def test_500_are_made_in_chunks_and_a_stopped_run_goes_on_where_it_stopped(site, monkeypatch):  # noqa: F811
    d = site
    event_id = d['event']()
    _use_design(d, event_id)
    rows = [{'name': f'Person Number {chr(65 + i // 26)}{chr(97 + i % 26)}', 'usn': f'1SN22CS{i:03d}'} for i in range(500)]
    assert _post(d, event_id, '/people', json={'people': rows, 'kind': 'participation'})['saved'] == 500
    slowest = []

    def timed(do):
        start = time.monotonic()
        out = do()
        slowest.append(time.monotonic() - start)
        return out
    assert len(timed(lambda: d['owner'].get(f'/certificates/events/{event_id}/check.json')).get_json()['people']) == 501
    assert timed(lambda: _steps(_page(d['owner'], event_id)))[0]['people'][1] == '501 certificates for 501 people'

    # The server is stopped while it draws the 231st: no farewell, the lease and a half-made one stay
    real, tried = certs.render, []

    def render(event, cert):
        tried.append(cert['name'])
        if len(tried) == 231:
            raise SystemExit('the server is restarted')
        if cert['name'] == rows[7]['name'] and len(tried) < 231:
            raise RuntimeError('printer jam')
        return real(event, cert)
    monkeypatch.setattr(certs, 'render', render)
    monkeypatch.setattr(runs, '_queue', lambda run_id: None)
    let_go = runs._let_go
    monkeypatch.setattr(runs, '_let_go', lambda *a: None)
    monkeypatch.setattr(runs, 'SAVE_EVERY', 0)
    _issue(d, event_id)
    run = runs.for_event(d['db'], event_id)[0]
    assert len(run['chunks']) == 6                                          # made in chunks of 100
    with pytest.raises(SystemExit):
        runs.work(d['db'], run['id'])
    monkeypatch.setattr(runs, '_let_go', let_go)
    first = {c['person_key']: c['number'] for c in certs.for_event(event_id) if c['pdf_key']}
    assert len(first) == 229 and not runs.stopped(runs.get(d['db'], run['id']))          # the lease still says "at work"

    monkeypatch.setattr(runs, 'LEASE', runs.datetime.timedelta(0))
    monkeypatch.setattr(runs, 'GRACE', runs.datetime.timedelta(0))
    html = _page(d['owner'], event_id)
    steps, to, line = _steps(html)
    assert steps['send'] == ('you', 'Stopped at 229 of 501') and to == 'send' and 'Go on where it stopped' in html
    assert d['owner'].get(f'/certificates/events/{event_id}/progress.json').get_json()['run']['stopped'] is True
    _post(d, event_id, f"/runs/{run['id']}/go-on")
    assert _audit(d['db'], 'CERT_RUN_RESUMED', event_id)
    tried_before = len(tried)
    done = runs.work(d['db'], run['id'])
    assert len(tried) - tried_before == 272                                 # not from the start again
    assert (done['done'], done['failed']) == (501, 0)
    made = certs.for_event(event_id)
    assert done['status'] == 'done' and len(made) == 501 == len({c['person_key'] for c in made})
    assert first.items() <= {c['person_key']: c['number'] for c in made}.items()        # those are untouched

    data = {'kinds': ['participation']}
    pdf = timed(lambda: d['owner'].post(f'/certificates/events/{event_id}/print', data=data)).data
    packed = timed(lambda: d['owner'].post(f'/certificates/events/{event_id}/zip', data=data)).data
    with open_pdf(pdf) as doc:
        assert len(doc) == 500
    assert len(zipfile.ZipFile(io.BytesIO(packed)).namelist()) == 501 and len(pdf) < 20 * 1024 * 1024
    timed(lambda: _page(d['owner'], event_id))
    assert max(slowest) < 20, slowest                                       # gunicorn stops a request after 60


def test_the_request_that_starts_a_run_does_not_wait_for_it(site, monkeypatch):  # noqa: F811
    d = site
    event_id = d['event']()
    for i in range(12):
        d['reg'](event_id, f'Person {chr(65 + i)}')
    real = certs.issue_one

    def slow(*args, **kwargs):
        time.sleep(0.4)
        return real(*args, **kwargs)
    monkeypatch.setattr(certs, 'issue_one', slow)
    monkeypatch.setenv('TASK_INLINE_TIMEOUT', '1')
    start = time.monotonic()
    _issue(d, event_id)
    assert time.monotonic() - start < 4 and len(certs.for_event(event_id)) < 13
    before = runs.for_event(d['db'], event_id)
    d['owner'].post(f'/certificates/events/{event_id}/issue', data={'which': 'all'})     # one at a time per event
    assert 'being made already' in _flash(d['owner']) and len(runs.for_event(d['db'], event_id)) == len(before)
    run = None
    for _ in range(60):
        run = d['owner'].get(f'/certificates/events/{event_id}/progress.json').get_json()['run']
        if run['status'] == 'done':
            break
        time.sleep(0.25)
    assert run['status'] == 'done' and run['done'] == 13 == len(certs.for_event(event_id))


# ── Afterwards: one, some or all of the made ones ───────────────────────────

def test_chosen_certificates_are_emailed_again_taken_back_and_corrected(site, monkeypatch):  # noqa: F811
    d = site
    sent = []
    import utils_email
    monkeypatch.setattr(utils_email, '_send', lambda *a, **k: sent.append(str(a) + str(k)) or True)
    event_id = d['event']()
    for name in ('Asha Rao', 'Kiran B', 'Meera S'):
        d['reg'](event_id, name)
    _issue(d, event_id)
    made = {c['name']: c for c in certs.for_event(event_id)}
    base = f'/certificates/events/{event_id}'
    sent.clear()
    resp = d['owner'].post(f'{base}/emails', data={'number': [made['Asha Rao']['number'], made['Kiran B']['number']],
                                                   'back': 'list', 'q': 'a', 'page': '1'})
    assert resp.headers['Location'].endswith('/list?q=a&page=1')           # back to the list as it was
    assert len(sent) == 2 and not any('Meera' in s for s in sent)
    assert _audit(d['db'], 'CERT_EMAILS_AGAIN', event_id)

    old = made['Asha Rao']
    _post(d, event_id, '/correct', {'number': old['number'], 'name': 'Asha K. Rao', 'email': 'new@test.edu'})
    new = certs.by_number(old['number'])
    assert (new['name'], new['email'], new['version'], new['number']) == ('Asha K. Rao', 'new@test.edu', 2, old['number'])
    assert 'Asha K. Rao' in certificate_pdf.text_of(get_private(new['pdf_key']))
    _post(d, event_id, '/correct', {'number': old['number'], 'name': new['name'], 'email': 'x@'}, 400)

    _post(d, event_id, '/take-back', {'number': old['number']}, 400)        # not without a reason
    _post(d, event_id, '/take-back', {'all': '1', 'q': 'meera', 'reason': 'Was not there'})
    left = {c['name']: c['status'] for c in certs.for_event(event_id) if c['cert_type'] != 'organiser'}
    assert left == {'Asha K. Rao': 'valid', 'Kiran B': 'valid', 'Meera S': 'revoked'}
    html = d['owner'].get(f'{base}/list?state=revoked').get_data(as_text=True)
    assert 'Meera S' in html and 'Kiran B' not in html


def test_a_corrected_address_moves_the_certificate_to_the_right_person(site):  # noqa: F811
    """UPG-208: sent to a mistyped address; the same number is then the right person's."""
    d = site
    event_id = d['event']()
    d['reg'](event_id, 'Asha Rao')
    _issue(d, event_id)
    cert = next(c for c in certs.for_event(event_id) if c['name'] == 'Asha Rao')
    wrong, right = cert['email'], f"{_unique('right')}@test.edu"
    mine = {}
    for email in (wrong, right):
        _user(d['db'], email, 'Student', 'Asha Rao')
        mine[email] = _login(d['app'], email, 'Student')
    has = lambda email: cert['number'] in mine[email].get('/certificates/mine').get_data(as_text=True)  # noqa: E731
    assert has(wrong) and not has(right)

    other = f"{_unique('otherspoc')}@test.edu"
    _user(d['db'], other, 'ClubSPOC', 'Somebody Else')
    there = f'/certificates/events/{event_id}/correct'
    form = {'number': cert['number'], 'name': cert['name'], 'email': right}
    assert _login(d['app'], other, 'ClubSPOC').post(there, data=form).status_code == 403
    assert mine[wrong].post(there, data=form).status_code in (302, 403) and has(wrong) and not has(right)

    _post(d, event_id, '/correct', form)
    assert has(right) and not has(wrong)
    assert certs.by_number(cert['number'])['status'] == 'valid'
    assert _audit(d['db'], 'CERT_EMAIL_CORRECTED', right)


def test_an_award_given_by_hand_carries_the_corrected_name(site):  # noqa: F811
    d = site
    event_id = d['event']()
    d['reg'](event_id, 'KIRAN B')
    _post(d, event_id, '/people/names', {'all': '1'})
    [person] = certs.registered_people(d['db'], event_id)
    assert person['name'] == 'Kiran B'
    assert certs.award(d['db'], event_id, person['person_key'], 'merit', 'for the best idea at', 'test')['name'] == 'Kiran B'


def test_a_winner_added_from_a_list_leaves_the_winners_of_the_results_alone(site, monkeypatch):  # noqa: F811
    import services_certificate_changes as changes
    d = site
    event_id = d['event'](results_published=True)
    d['reg'](event_id, 'Asha Rao')
    d['reg'](event_id, 'Kiran B')
    asha, kiran = (p['reg_id'] for p in certs.registered_people(d['db'], event_id))
    ranks = {asha: 1, kiran: 2}
    monkeypatch.setattr(certs, '_ranks', lambda *a: dict(ranks))
    _post(d, event_id, '/people', json={'people': [{'name': 'Meera S', 'position': '1'}, {'name': 'Asha Rao', 'position': '3'}]})
    _issue(d, event_id)
    made = {(c['name'], c['cert_type']) for c in certs.for_event(event_id)}
    assert {('Asha Rao', 'winner'), ('Asha Rao', 'position'), ('Kiran B', 'runner_up'), ('Meera S', 'winner')} <= made
    owed = lambda: changes.out_of_date(d['db'], event_id, _event(d, event_id))  # noqa: E731
    assert owed() == []

    ranks.clear()                                                           # the results are taken off the page
    assert owed() == []
    ranks.update({kiran: 1, asha: 2})                                       # and come back corrected
    assert {(c['name'], c['was'], c['now']) for c in owed()} == {
        ('Asha Rao', 'Winner', 'Runner-up'), ('Kiran B', 'Runner-up', 'Winner')}
