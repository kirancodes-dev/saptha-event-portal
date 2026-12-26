"""
tests/test_certificate_views.py — UPG-821 on the real database layer: what
happens to a certificate after it was issued. Its owner's visits count as
opened, downloaded and shared, somebody else's look at the QR code as checked;
staff and programs aren't counted, two at one moment both are, a failing count
stops nobody, and nothing but counts and times is kept.
"""
import csv
import datetime
import io
import json
import re
import threading

import openpyxl
import pytest

import atomic_docs
import services_certificate_views as views
import services_certificates as certs
from tests.headless import chromium, live_server
from tests.test_certificate_delivery import _issue, _link, mail, site  # noqa: F401  (fixtures)
from tests.test_integration_flow import _login, _unique, _user

PHONE = 'Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Mobile Safari/537.36'
OPENS = {'User-Agent': PHONE, 'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document'}


def _counts(number):
    row = atomic_docs.read(views.COLLECTION, number) or {}
    return {k: row[k]['n'] for k in views.KINDS if k in row}


@pytest.fixture
def made(site):  # noqa: F811
    """An event with Asha's and Ravi's certificates issued and emailed."""
    d = dict(site)
    d['event_id'] = d['event']()
    d['asha'], d['ravi'] = d['person'](d['event_id'], 'Asha Rao'), d['person'](d['event_id'], 'Ravi Kumar')
    _issue(d, d['event_id'])
    d['cert'] = {c['email']: c for c in certs.for_event(d['event_id'])}
    d['number'] = d['cert'][d['asha']]['number']
    d['me'] = _login(d['app'], d['asha'], 'Student')
    return d


# ── Criterion 1 ─────────────────────────────────────────────────────────────

def test_the_owner_opens_and_downloads(made):
    d, n = made, made['number']
    before = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=2)
    assert _counts(n) == {}
    assert d['me'].get('/certificates/mine').status_code == 200
    assert _counts(n) == {'opened': 1}
    first = atomic_docs.read(views.COLLECTION, n)['opened']['first']
    assert before <= datetime.datetime.fromisoformat(first) <= before + datetime.timedelta(minutes=2)

    d['me'].get(f'/certificates/c/{n}/look-900.webp')                 # the small picture belongs to the page
    assert _counts(n) == {'opened': 1}
    assert d['me'].get(f'/certificates/c/{n}/look-1800.webp').status_code == 200
    assert _counts(n) == {'opened': 2} and atomic_docs.read(views.COLLECTION, n)['opened']['first'] == first

    assert d['me'].get(f'/certificates/c/{n}/pdf').status_code == 200
    assert d['me'].get(f'/certificates/c/{n}/png').status_code == 200
    assert _counts(n) == {'opened': 2, 'downloaded': 2}
    d['me'].get(f'/certificates/c/{n}/png', headers={'Sec-Fetch-Dest': 'image'})     # shown on a page
    assert _counts(n) == {'opened': 3, 'downloaded': 2}
    assert _counts(d['cert'][d['ravi']]['number']) == {}                             # only theirs


def test_the_link_in_the_email_counts_as_downloaded(made):
    d = made
    link = _link(next(m for m in d['mail'] if m['to'] == d['asha']))
    assert d['visitor'].get(link, headers=OPENS).status_code == 200
    assert _counts(d['number']) == {'downloaded': 1}
    [mine] = views.with_counts([d['cert'][d['asha']]])
    assert mine['seen'] and certs.in_state(mine, 'opened') and not certs.in_state(mine, 'not_opened')


# ── Criterion 2 ─────────────────────────────────────────────────────────────

def test_staff_and_programs_are_not_counted(made):
    d, n = made, made['number']
    admin = f"{_unique('viewadmin')}@test.edu"
    _user(d['db'], admin, 'SuperAdmin')
    link = _link(next(m for m in d['mail'] if m['to'] == d['asha']))
    for staff in (d['owner'], _login(d['app'], admin, 'SuperAdmin')):
        for path in (f'/certificates/c/{n}/pdf', f'/certificates/c/{n}/png', f'/certificates/c/{n}/look-1800.webp',
                     f'/verify/{n}', link):
            assert staff.get(path, headers=OPENS).status_code == 200, path

    programs = [{}, {'User-Agent': 'python-requests/2.32'}, {'User-Agent': PHONE.replace('Android', 'Linux')},
                dict(OPENS, **{'User-Agent': 'LinkedInBot/1.0 (compatible; Mozilla/5.0)'}),
                dict(OPENS, **{'User-Agent': 'WhatsApp/2.24.1 A'}), dict(OPENS, **{'Sec-Purpose': 'prefetch;prerender'}),
                dict(OPENS, **{'Sec-Fetch-Mode': 'no-cors'})]
    for headers in programs:
        for path in (link, f'/verify/{n}'):
            assert d['visitor'].get(path, headers=headers, base_url='https://localhost').status_code == 200
    d['visitor'].head(link, headers=OPENS)
    d['me'].head('/certificates/mine')
    d['me'].get('/certificates/mine', headers={'Sec-Purpose': 'prefetch'})
    assert _counts(n) == {}


def test_a_look_by_qr_code_is_a_check_and_not_an_opening(made):
    d, n = made, made['number']
    for path in (f'/verify/{n}', f'/verify/{n.lower()}', f'/verify/{n}/v1'):
        assert d['visitor'].get(path, headers=OPENS).status_code == 200
    d['me'].get(f'/verify/{n}', headers=OPENS)                                       # their own: neither
    assert _counts(n) == {'checked': 3}
    [mine] = views.with_counts([d['cert'][d['asha']]])
    assert not mine['seen'] and certs.in_state(mine, 'not_opened') and certs.in_state(mine, 'checked')
    assert d['visitor'].get('/verify/SE-0000-0000-0000-0', headers=OPENS).status_code == 404
    assert _counts('SE-0000-0000-0000-0') == {}


@pytest.mark.parametrize('agent, person', [
    (PHONE, True), ('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 LinkedInApp/9', True),
    (PHONE.replace('Pixel 8', 'CUBOT KINGKONG'), True), ('Mozilla/5.0 (compatible; Googlebot/2.1)', False),
    ('Mozilla/5.0 HeadlessChrome/140.0', False), ('curl/8.4', False), ('', False)])
def test_who_counts_as_a_person_where_the_browser_says_nothing_more(real_app, agent, person):
    with real_app[0].test_request_context('/verify/x', headers={'User-Agent': agent}) as ctx:
        assert views.by_a_person(ctx.request) is person


# ── Criterion 3 ─────────────────────────────────────────────────────────────

def test_only_the_owner_can_say_it_was_shared(made):
    d, url = made, f"/certificates/c/{made['number']}/shared"
    assert d['me'].post(url).status_code == 204
    assert d['owner'].post(url).status_code == 204                                   # staff: allowed, not counted
    ravi = _login(d['app'], d['ravi'], 'Student')
    assert ravi.post(url).status_code == 403 and d['visitor'].post(url).status_code in (302, 401)
    assert _counts(d['number']) == {'shared': 1}


def test_share_and_linkedin_buttons_count_in_the_browser(made):
    d, n = made, made['number']
    p, browser = chromium()
    try:
        with live_server(d['app']) as server:
            context = browser.new_context(service_workers='block')
            context.route(re.compile(r'^https://'), lambda r: r.abort())
            context.grant_permissions(['clipboard-read', 'clipboard-write'], origin=server.url)
            context.add_cookies([{'name': c.key, 'value': c.value, 'url': server.url}
                                 for c in d['me']._cookies.values()])
            page = context.new_page()
            page.goto(f'{server.url}/certificates/mine', wait_until='domcontentloaded')
            page.evaluate("Object.defineProperty(navigator, 'share', {value: undefined, configurable: true})")
            with page.expect_response(re.compile('/shared$')) as answer:
                page.get_by_role('link', name='Share').click()
            assert answer.value.status == 204
            page.evaluate("Object.defineProperty(navigator, 'share', {value: () => Promise.reject(new Error('closed'))})")
            page.get_by_role('link', name='Share').click()                           # closed again: not shared
            page.get_by_text('Put it on LinkedIn').click()
            for name in ('Add to my profile', 'Write a post'):
                with page.expect_response(re.compile('/shared$')) as answer:
                    page.get_by_role('link', name=name).click()
                assert answer.value.status == 204
            page.wait_for_timeout(300)
    finally:
        browser.close()
        p.stop()
    assert _counts(n)['shared'] == 3 and _counts(n)['opened'] >= 1


# ── Criterion 4 ─────────────────────────────────────────────────────────────

def test_visits_at_one_moment_are_all_counted(real_app):
    number, at_once = _unique('SE-RACE'), 8
    ready, failed = threading.Barrier(at_once), []

    def visit(kind):
        ready.wait()
        for _ in range(5):
            try:
                views._one_more(kind, number)
            except Exception as exc:                                                 # pragma: no cover
                failed.append(exc)
    threads = [threading.Thread(target=visit, args=(k,)) for k in ('opened', 'checked') * (at_once // 2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert failed == [] and _counts(number) == {'opened': 20, 'checked': 20}


def test_a_visit_that_lands_between_reading_and_writing_is_not_lost(real_app, monkeypatch):
    number, swap = _unique('SE-BETWEEN'), atomic_docs.swap
    views.count('opened', number)
    landed = []

    def late(*args):
        if not landed:                                                               # somebody else is quicker, once
            landed.append(1)
            views._one_more('opened', number)
        return swap(*args)
    monkeypatch.setattr(atomic_docs, 'swap', late)
    views.count('opened', number)
    assert _counts(number) == {'opened': 3}


# ── Criterion 5 ─────────────────────────────────────────────────────────────

def test_a_failing_count_stops_nobody(made, monkeypatch):
    d, n = made, made['number']

    def broken(*a, **k):
        raise RuntimeError('the counter is broken')
    for name in ('read', 'read_many', 'start', 'swap'):
        monkeypatch.setattr(atomic_docs, name, broken)
    monkeypatch.setattr(views, '_known', {})
    link = _link(next(m for m in d['mail'] if m['to'] == d['asha']))
    for path in ('/certificates/mine', f'/certificates/c/{n}/pdf', f'/certificates/c/{n}/png',
                 f'/certificates/c/{n}/look-1800.webp'):
        assert d['me'].get(path).status_code == 200, path
    assert d['me'].post(f'/certificates/c/{n}/shared').status_code == 204
    for path in (link, f'/verify/{n}'):
        assert d['visitor'].get(path, headers=OPENS).status_code == 200, path
    for path in ('', '/list', '/export.csv'):
        assert d['owner'].get(f"/certificates/events/{d['event_id']}{path}").status_code == 200, path
    assert 'What is planned for later couldn’t be read' in d['owner'].get(f"/certificates/events/{d['event_id']}").get_data(as_text=True)
    late = d['person'](d['event_id'], 'Late Leela')
    assert _issue(d, d['event_id'])['issued'] == 1
    assert late in {c['email'] for c in certs.for_event(d['event_id'])}


# ── Criterion 6 ─────────────────────────────────────────────────────────────

def _chips(page):
    return {label.strip(): int(n) for n, label in re.findall(r'<strong>(\d+)</strong> ([^<]+)</a></li>', page)}


def test_the_event_shows_totals_filters_and_columns(made):
    d, base = made, f"/certificates/events/{made['event_id']}"
    ravi_number = d['cert'][d['ravi']]['number']
    chips = _chips(d['owner'].get(base).get_data(as_text=True))
    assert (chips['Opened'], chips['Not opened yet'], chips['Downloaded'], chips['Shared']) == (0, 2, 0, 0)

    d['me'].get('/certificates/mine')
    d['me'].get(f"/certificates/c/{d['number']}/pdf")
    d['me'].post(f"/certificates/c/{d['number']}/shared")
    for _ in range(2):
        d['visitor'].get(f'/verify/{ravi_number}', headers=OPENS)
    page = d['owner'].get(base).get_data(as_text=True)
    chips = _chips(page)
    assert (chips['Opened'], chips['Not opened yet'], chips['Downloaded'], chips['Shared'],
            chips['Checked by others']) == (1, 1, 1, 1, 1)
    assert 'Counted since' not in page

    def names(state, kind='csv'):
        got = d['owner'].get(f'{base}/export.{kind}?state={state}')
        return [r['Name'] for r in csv.DictReader(io.StringIO(got.get_data(as_text=True).lstrip('\ufeff')))]
    assert (names('opened'), names('not_opened')) == (['Asha Rao'], ['Ravi Kumar'])
    assert (names('downloaded'), names('shared'), names('checked')) == (['Asha Rao'], ['Asha Rao'], ['Ravi Kumar'])
    listed = d['owner'].get(f'{base}/list?state=not_opened').get_data(as_text=True)
    assert 'Ravi Kumar' in listed and 'Asha Rao' not in listed and 'Checked by others 2 times' in listed
    listed = d['owner'].get(f'{base}/list?state=opened').get_data(as_text=True)
    assert 'Downloaded once, shared once' in listed and '>Not opened yet</option>' in listed

    book = openpyxl.load_workbook(io.BytesIO(d['owner'].get(f'{base}/export.xlsx').data))
    head, *rows = [list(r) for r in book['Certificates'].iter_rows(values_only=True)]
    rows = {r[2]: dict(zip(head, r, strict=True)) for r in rows}
    today = certs._day_here(datetime.datetime.now(datetime.timezone.utc))
    asha, ravi = rows['Asha Rao'], rows['Ravi Kumar']
    assert [asha[k] for k in ('Opened', 'Downloaded', 'Shared', 'Checked by others', 'First seen on')] == [1, 1, 1, 0, today]
    assert [ravi[k] for k in ('Opened', 'Downloaded', 'Shared', 'Checked by others')] == [0, 0, 0, 2]
    assert not ravi['First seen on']


def test_older_certificates_are_not_called_unopened(made):
    """Before the counting began somebody may have opened theirs unnoticed."""
    d, base = made, f"/certificates/events/{made['event_id']}"
    certs.update(d['cert'][d['ravi']]['id'], issued_at=datetime.datetime(2025, 1, 5, tzinfo=datetime.timezone.utc))
    page = d['owner'].get(base).get_data(as_text=True)
    assert _chips(page)['Not opened yet'] == 1 and 'Counted since' in page
    assert 'Not known' in d['owner'].get(f'{base}/list?q=Ravi').get_data(as_text=True)
    [ravi] = [r for r in certs.list_rows(d['event_id']) if r['email'] == d['ravi']]
    assert certs.export_rows([ravi])[0][9:] == ['', '', '', '', '', '']
    views.count('opened', ravi['number'])                                            # now it is known
    [ravi] = [r for r in certs.list_rows(d['event_id']) if r['email'] == d['ravi']]
    assert certs.in_state(ravi, 'opened')


# ── Criterion 7 ─────────────────────────────────────────────────────────────

def test_only_counts_and_times_are_kept(made):
    d, n = made, made['number']
    d['me'].get('/certificates/mine')
    d['visitor'].get(f'/verify/{n}', headers=dict(OPENS, Referer='https://example.com/secret'),
                     environ_base={'REMOTE_ADDR': '203.0.113.77'})
    row = atomic_docs.read(views.COLLECTION, n)
    assert set(row) == {'rev', 'opened', 'checked'}
    assert all(set(row[k]) == {'n', 'first', 'last'} for k in ('opened', 'checked'))
    said = json.dumps(row)
    assert not any(x in said for x in (d['asha'], '203.0.113.77', 'Android', 'example.com', 'Asha'))


def test_the_person_gets_the_counts_in_their_data_and_deletion_drops_them(made):
    import services_privacy
    d, n = made, made['number']
    d['me'].get('/certificates/mine')
    [mine] = services_privacy.own_data(d['db'], d['asha'])['sections']['certificates']
    assert mine['times_opened'] == 1 and mine['first_seen_at']
    assert 'The organiser can see whether you opened' in d['me'].get('/certificates/mine').get_data(as_text=True)
    services_privacy.anonymise_account(d['db'], d['asha'])
    assert _counts(n) == {} and certs.by_number(n)['status'] == 'valid'
