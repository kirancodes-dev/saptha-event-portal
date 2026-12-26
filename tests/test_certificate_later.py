"""
tests/test_certificate_later.py — UPG-822 on the real database layer:
certificates planned for a day and time (refused when it can't be, changed,
cancelled, begun once by the portal's timed job, and not sent when something is
missing), and reminders to people who haven't opened theirs, by the button or by
themselves.
"""
import datetime
import re
import threading

import pytest

import atomic_docs
import routes_cron
import services_certificate_changes as changes
import services_certificate_later as later
import services_certificate_runs as runs
import services_certificate_views as views
import services_certificates as certs
from tests.test_certificate_delivery import mail, site  # noqa: F401  (fixtures)
from tests.test_certificate_views import OPENS
from tests.test_integration_flow import _login, _unique, _user

UTC = datetime.timezone.utc
IST = later.IST


@pytest.fixture
def d(site, monkeypatch):  # noqa: F811
    """An event that is over, with Asha and Ravi present and nothing made yet. `clock(days=1)` moves the time."""
    monkeypatch.setenv('TASK_INLINE_TIMEOUT', '600')
    for collection in (later.PLANS, later.AUTOMATIC):
        for doc_id in atomic_docs.every(collection):
            atomic_docs.drop(collection, doc_id)
    d = dict(site)
    d['id'] = d['event']()
    d['asha'], d['ravi'] = d['person'](d['id'], 'Asha Rao'), d['person'](d['id'], 'Ravi Kumar')
    d['page'] = f"/certificates/events/{d['id']}"

    def clock(**on):
        at = datetime.datetime.now(UTC) + datetime.timedelta(**on)
        monkeypatch.setattr(later, '_utcnow', lambda: at)
        return at
    d['clock'] = clock
    d['mail'].clear()
    return d


def _typed(**on):
    return f'{datetime.datetime.now(IST) + datetime.timedelta(**on):%Y-%m-%dT%H:%M}'


def _said(client, address, **form):
    """What the page says after a button was pressed."""
    answer = client.post(address, data=form, headers={'Accept': 'application/json'})
    said = answer.get_json()
    return answer.status_code, said.get('said') or said.get('error')


def _plan(d, which='participation', **on):
    status, said = _said(d['owner'], d['page'] + '/later', at=_typed(**on), which=which)
    assert status == 200, said
    return said


def _to(d, *who):
    return sorted(m['to'] for m in d['mail'] if not who or m['to'] in who)


def _row(d):
    return atomic_docs.read(later.PLANS, d['id'])


def _text(client, page):
    html = client.get(page).get_data(as_text=True)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html))


# ── Criterion 1 ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize('typed, words', [
    ('', 'Choose the day and the time'), ('tomorrow', 'Choose the day and the time'),
    (_typed(minutes=-5), 'has passed already'), ('2020-01-01T09:00', 'has passed already'),
    (_typed(days=400), 'more than a year away')])
def test_a_time_that_cannot_be_is_refused_in_plain_words(d, typed, words):
    status, said = _said(d['owner'], d['page'] + '/later', at=typed, which='all')
    assert status == 400 and words in said
    assert _row(d) is None


def test_a_good_time_is_shown_with_its_day_and_who_chose_it(d):
    at = datetime.datetime.now(IST).replace(hour=9, minute=0) + datetime.timedelta(days=3)
    status, said = _said(d['owner'], d['page'] + '/later', at=f'{at:%Y-%m-%dT%H:%M}', which='participation')
    day = f"{at:%A}, {at.day} {at:%b %Y}, 9:00 AM IST"
    assert status == 200 and day in said.replace(', 09:', ', 9:')
    row = _row(d)
    assert datetime.datetime.fromisoformat(row['at']) == at.replace(second=0, microsecond=0)
    assert row['by'] == d['spoc'] and row['state'] == 'waiting'

    page = _text(d['owner'], d['page']).replace(', 09:', ', 9:')
    assert f'Planned: {day}' in page and f"chosen by {row['by_name'] or d['spoc']}" in page
    assert 'Nothing to do now: the certificates go out by themselves' in page
    assert 'Cancel the plan' in page and 'Send them later' not in page


def test_the_time_is_the_events_own(d):
    d['db'].collection('events').document(d['id']).update({'timezone': 'Asia/Dubai'})
    day = f'{datetime.datetime.now(UTC) + datetime.timedelta(days=5):%Y-%m-%d}'
    _said(d['owner'], d['page'] + '/later', at=f'{day}T09:00', which='all')
    assert _row(d)['at'] == f'{day}T05:00:00+00:00'


def test_nobody_else_can_plan_or_remind(d):
    other = f"{_unique('otherspoc')}@test.edu"
    _user(d['db'], other, 'ClubSPOC')
    stranger = _login(d['app'], other, 'ClubSPOC')
    for address in ('later', 'later/cancel', 'remind', 'remind/auto'):
        assert stranger.post(f"{d['page']}/{address}", data={'at': _typed(days=1), 'days': 3}).status_code in (302, 403)
    assert _row(d) is None and atomic_docs.read(later.AUTOMATIC, d['id']) is None


# ── Criterion 2 ─────────────────────────────────────────────────────────────

def test_nothing_goes_out_before_its_time_and_everything_once_at_its_time(d):
    _plan(d, days=2)
    d['clock'](days=1, hours=23)
    assert later.begin_due(d['db']) == {'started': 0, 'missed': 0, 'failed': 0}
    assert certs.for_event(d['id']) == [] and d['mail'] == []

    d['clock'](days=2, minutes=5)
    results, start = [], threading.Barrier(2)

    def job():
        with d['app'].app_context():
            start.wait()
            results.append(later.begin_due(d['db']))
    jobs = [threading.Thread(target=job) for _ in range(2)]
    [j.start() for j in jobs]
    [j.join(120) for j in jobs]
    assert sum(r['started'] for r in results) == 1 and not any(r['failed'] for r in results)
    assert len(certs.for_event(d['id'])) == 2
    assert _to(d) == sorted([d['asha'], d['ravi']])
    [run] = runs.for_event(d['db'], d['id'])
    assert run['reason'] == 'scheduled' and run['status'] == 'done' and _row(d) is None

    later.begin_due(d['db'])
    assert len(d['mail']) == 2


def test_the_portals_own_timed_job_begins_it(d, monkeypatch):
    monkeypatch.setenv('CRON_SECRET', 'a-test-secret')
    _plan(d, days=1)
    d['clock'](days=1, minutes=3)
    ask = {'headers': {routes_cron.HEADER: 'a-test-secret'}}
    first = d['visitor'].post('/internal/cron/outbox', **ask).get_json()
    assert first['result']['certificates'] == {'started': 1, 'missed': 0, 'failed': 0}
    assert len(certs.for_event(d['id'])) == 2
    monkeypatch.setattr(later, 'begin_due', lambda db: 1 / 0)          # a fault here doesn't stop the emails that wait
    again = d['visitor'].post('/internal/cron/outbox', **ask)
    assert again.status_code == 200 and again.get_json()['result']['certificates'] == 'failed'


def test_a_practice_portal_sends_nothing_by_itself(d, monkeypatch):
    _plan(d, days=1)
    d['clock'](days=1, minutes=3)
    monkeypatch.setattr(later, '_practice', lambda: True)
    later.begin_due(d['db'])
    later.remind_due(d['db'])
    assert _row(d)['state'] == 'waiting' and certs.for_event(d['id']) == []


def test_a_plan_whose_server_stopped_is_taken_again(d):
    _plan(d, days=1)
    at = d['clock'](days=1, minutes=3)
    row = _row(d)
    atomic_docs.swap(later.PLANS, d['id'], row['rev'], dict(row, rev=9, state='started', claimed_at=later._iso(at)))
    later.begin_due(d['db'])
    assert certs.for_event(d['id']) == []                      # somebody is just beginning it
    d['clock'](days=1, minutes=20)
    assert later.begin_due(d['db'])['started'] == 1
    assert len(certs.for_event(d['id'])) == 2 and _row(d) is None


def test_a_plan_whose_batch_was_begun_makes_no_second_one(d):
    _plan(d, days=1)
    before = later._iso(datetime.datetime.now(UTC) - datetime.timedelta(seconds=5))
    runs.start(d['db'], d['id'], d['spoc'], reason='scheduled')
    row = _row(d)
    atomic_docs.swap(later.PLANS, d['id'], row['rev'], dict(row, rev=9, state='started', claimed_at=before))
    d['clock'](days=1, minutes=20)
    later.begin_due(d['db'])
    assert len(runs.for_event(d['db'], d['id'])) == 1 and _row(d) is None


def test_a_plan_with_nothing_left_to_make_goes_away_quietly(d):
    _plan(d, days=1)
    runs.start(d['db'], d['id'], d['spoc'], kinds=['participation'])
    d['mail'].clear()
    d['clock'](days=1, minutes=3)
    later.begin_due(d['db'])
    assert _row(d) is None and d['mail'] == [] and len(runs.for_event(d['db'], d['id'])) == 1


# ── Criterion 3 ─────────────────────────────────────────────────────────────

def test_it_can_be_changed(d):
    d['db'].collection('events').document(d['id']).update({'results_published': True})
    _plan(d, days=1)
    _plan(d, days=4, which='all')
    assert _row(d)['which'] == 'all'
    d['clock'](days=2)
    later.begin_due(d['db'])
    assert d['mail'] == []
    d['clock'](days=4, minutes=2)
    assert later.begin_due(d['db'])['started'] == 1


def test_after_a_cancel_nothing_goes_out(d):
    _plan(d, days=1)
    assert _said(d['owner'], d['page'] + '/later/cancel') == (200, 'Cancelled. No certificates go out by themselves.')
    d['clock'](days=1, minutes=3)
    later.begin_due(d['db'])
    assert certs.for_event(d['id']) == [] and d['mail'] == []
    assert _said(d['owner'], d['page'] + '/later/cancel')[0] == 400
    assert 'Send them later' in _text(d['owner'], d['page'])


def test_a_cancel_at_the_very_moment_wins_or_loses_but_never_both(d):
    """The job read the plan, then it was cancelled: the job makes nothing."""
    _plan(d, days=1)
    read = _row(d)
    _said(d['owner'], d['page'] + '/later/cancel')
    assert later._begin(d['db'], d['id'], read) == 'taken' and certs.for_event(d['id']) == []
    _plan(d, days=1)
    row = _row(d)
    atomic_docs.swap(later.PLANS, d['id'], row['rev'], dict(row, rev=9, state='started', claimed_at=row['at']))
    for address in ('later', 'later/cancel'):
        status, said = _said(d['owner'], f"{d['page']}/{address}", at=_typed(days=2))
        assert status == 400 and 'being made now' in said


# ── Criterion 4 ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize('fields, which, words', [
    ({'cert_signatories': []}, 'participation', 'signatory'),
    ({'event_type': 'hackathon', 'competitive': True}, 'all', "results aren't published"),
    ({'status': 'published'}, 'participation', "isn't over"),
    ({'status': 'cancelled'}, 'participation', 'is cancelled')])
def test_what_is_missing_stops_it_and_the_organiser_is_told(d, fields, which, words):
    _plan(d, days=1, which=which)
    d['db'].collection('events').document(d['id']).update(fields)
    assert words in _text(d['owner'], d['page']).replace('&#39;', "'")               # the page says so before
    d['clock'](days=1, minutes=3)
    assert later.begin_due(d['db'])['missed'] == 1
    assert certs.for_event(d['id']) == []
    assert _to(d) == [d['spoc']]
    assert words in d['mail'][0]['html'].replace('&#x27;', "'") and 'Nothing was sent' in d['mail'][0]['html']
    notices = [n.to_dict() for n in d['db'].collection('notifications_v2').where('user_email', '==', d['spoc']).stream()]
    assert any(n['title'].startswith('Certificates not sent') and words in n['message'] for n in notices)

    later.begin_due(d['db'])
    assert len(d['mail']) == 1                                                       # told once
    page = _text(d['owner'], d['page']).replace('&#39;', "'")
    assert 'Not sent:' in page and words in page and 'Choose a new time' in page
    assert _said(d['owner'], d['page'] + '/later/cancel') == (200, 'The plan is taken away.')


def test_nobody_was_there(d):
    for doc in d['db'].collection('registrations').where('event_id', '==', d['id']).stream():
        doc.reference.update({'attendance': 'Absent'})
    _plan(d, days=1)
    d['clock'](days=1, minutes=3)
    assert later.begin_due(d['db'])['missed'] == 1 and 'Nobody gets a certificate yet' in _row(d)['problem']


def test_a_missed_plan_can_get_a_new_time(d):
    _plan(d, days=1)
    kept = d['db'].collection('events').document(d['id']).get().to_dict()['cert_signatories']
    d['db'].collection('events').document(d['id']).update({'cert_signatories': []})
    d['clock'](days=1, minutes=3)
    later.begin_due(d['db'])
    d['db'].collection('events').document(d['id']).update({'cert_signatories': kept})
    _plan(d, days=2)
    d['clock'](days=2, minutes=3)
    assert later.begin_due(d['db'])['started'] == 1 and len(certs.for_event(d['id'])) == 2


def test_the_page_says_when_the_timed_jobs_do_not_run(d):
    _plan(d, days=1)
    d['clock'](days=1, minutes=50)
    page = _text(d['owner'], d['page'])
    assert 'Not begun yet:' in page and 'timed jobs' in page


# ── Criterion 5 ─────────────────────────────────────────────────────────────

@pytest.fixture
def sent(d):
    """Both certificates are made and emailed; Asha has opened hers."""
    runs.start(d['db'], d['id'], d['spoc'], kinds=['participation'])
    d['cert'] = {c['email']: c for c in certs.for_event(d['id'])}
    _login(d['app'], d['asha'], 'Student').get('/certificates/mine')
    d['mail'].clear()
    return d


def test_a_reminder_goes_only_to_people_who_have_not_opened_theirs(sent):
    d = sent
    status, said = _said(d['owner'], d['page'] + '/remind')
    assert status == 400 and 'Nobody needs a reminder just now' in said              # the email is a minute old
    assert 'can be reminded from' in _text(d['owner'], d['page'])

    d['clock'](days=3, minutes=1)
    assert 'Remind the 1 who hasn’t opened theirs' in _text(d['owner'], d['page'])
    assert _said(d['owner'], d['page'] + '/remind') == (200, 'Sending a reminder to 1 person.')
    [message] = d['mail']
    assert message['to'] == d['ravi'] and message['subject'].startswith('Reminder: your certificate for')
    assert d['cert'][d['ravi']]['number'] in message['html']
    link = re.search(r'(/certificates/download/[^"]+)"', message['html']).group(1)
    assert d['visitor'].get(link, headers=OPENS).data.startswith(b'%PDF')

    d['clock'](days=30)                                                              # opened by that link
    assert _said(d['owner'], d['page'] + '/remind')[0] == 400 and len(d['mail']) == 1


def test_at_most_twice_with_days_between(sent):
    d = sent
    for on, mails in ((dict(days=3, minutes=1), 1), (dict(days=5), 1), (dict(days=6, minutes=5), 2), (dict(days=30), 2)):
        d['clock'](**on)
        d['owner'].post(d['page'] + '/remind')
        assert _to(d) == [d['ravi']] * mails, on
    assert 'This is the last reminder' in d['mail'][1]['html'] and 'last reminder' not in d['mail'][0]['html']
    assert 'got 2 reminders already' in _text(d['owner'], d['page'])


def test_two_presses_at_once_send_one_reminder(sent):
    d = sent
    d['clock'](days=4)
    who = later.to_remind(d['id'], later.GAP)
    [one] = who.values()
    start, said = threading.Barrier(4), []

    def press():
        with d['app'].app_context():
            start.wait()
            said.append(later.remind_one(one))
    presses = [threading.Thread(target=press) for _ in range(4)]
    [p.start() for p in presses]
    [p.join(60) for p in presses]
    assert sorted(said) == ['already'] * 3 + ['sent'] and _to(d) == [d['ravi']]


def test_never_for_one_taken_back_without_an_address_or_of_a_deleted_account(sent):
    d = sent
    d['clock'](days=4)
    [one] = later.to_remind(d['id'], later.GAP).values()
    changes.revoke(d['db'], d['cert'][d['ravi']]['number'], d['spoc'], 'Given by mistake')
    assert later.remind_one(one) == 'already'                                        # taken back a moment ago
    assert later.to_remind(d['id'], later.GAP) == {} and d['mail'] == []

    other = d['event']()
    gone = d['person'](other, 'Meena Gowda')
    d['person'](other, 'Nobody Mail', lead_email='')
    runs.start(d['db'], other, d['spoc'], kinds=['participation'])
    d['mail'].clear()
    assert [p['email'] for p in later.to_remind(other, later.GAP).values()] == [gone]
    views.forget(c['number'] for c in certs.for_event(other))
    assert later.to_remind(other, later.GAP) == {}


def test_one_email_about_all_of_a_persons_certificates(sent):
    d = sent
    certs.award(d['db'], d['id'], d['cert'][d['ravi']]['person_key'], 'merit', 'Best idea', d['spoc'], title='Best idea')
    d['mail'].clear()
    d['clock'](days=4)
    d['owner'].post(d['page'] + '/remind')
    [message] = d['mail']
    mine = [c['number'] for c in certs.for_event(d['id']) if c['email'] == d['ravi']]
    assert len(mine) == 2 and all(n in message['html'] for n in mine) and 'your 2 certificates' in message['html']


def test_a_reminder_that_could_not_be_sent_is_not_counted(sent, monkeypatch):
    import utils_email
    d = sent
    d['clock'](days=4)
    works = utils_email._send
    monkeypatch.setattr(utils_email, '_send', lambda *a, **k: False)
    d['owner'].post(d['page'] + '/remind')
    [run] = [r for r in runs.for_event(d['db'], d['id']) if r.get('remind')]
    assert runs.progress(run)['failed'] == 1 and '1 emails could not be sent' in _text(d['owner'], d['page'])
    [cert] = [c for c in views.with_counts(certs.for_event(d['id'])) if c['email'] == d['ravi']]
    assert cert['reminded'] == 0
    monkeypatch.setattr(utils_email, '_send', works)
    d['owner'].post(f"{d['page']}/runs/{run['id']}/retry")
    assert _to(d) == [d['ravi']]


# ── Criterion 6 ─────────────────────────────────────────────────────────────

def _at_noon(d, days):
    now = datetime.datetime.now(IST)
    noon = now.replace(hour=12, minute=0, second=0) + datetime.timedelta(days=days)
    return d['clock'](seconds=(noon - now).total_seconds())


def test_the_automatic_reminder_is_off_until_it_is_switched_on(sent):
    d = sent
    _at_noon(d, 20)
    assert later.remind_due(d['db'])['people'] == 0 and d['mail'] == []
    assert '<option value="0">Off' in d['owner'].get(d['page']).get_data(as_text=True)

    assert _said(d['owner'], d['page'] + '/remind/auto', days='5')[0] == 400
    status, said = _said(d['owner'], d['page'] + '/remind/auto', days='7')
    assert status == 200 and '7 days after the email' in said
    assert 'value="7" selected' in d['owner'].get(d['page']).get_data(as_text=True)
    _at_noon(d, 5)
    assert later.remind_due(d['db'])['people'] == 0
    _at_noon(d, 8)
    assert later.remind_due(d['db']) == {'events': 1, 'people': 1, 'failed': 0}
    assert later.remind_due(d['db'])['people'] == 0 and _to(d) == [d['ravi']]        # once a day at most
    [run] = [r for r in runs.for_event(d['db'], d['id']) if r.get('remind')]
    assert run['reason'] == 'automatic reminder'

    assert _said(d['owner'], d['page'] + '/remind/auto', days='0') == (200, 'Reminders by themselves are off.')
    _at_noon(d, 30)
    assert later.remind_due(d['db'])['people'] == 0 and len(d['mail']) == 1


def test_it_comes_in_the_daytime_and_leaves_old_certificates_alone(sent):
    d = sent
    _said(d['owner'], d['page'] + '/remind/auto', days='3')
    night = _at_noon(d, 10)
    d['clock'](seconds=(night - datetime.datetime.now(UTC)).total_seconds() - 10 * 3600)        # 2 am
    assert later.remind_due(d['db'])['people'] == 0
    _at_noon(d, 200)
    assert later.remind_due(d['db'])['people'] == 0
    _at_noon(d, 10)
    assert later.remind_due(d['db'])['people'] == 1


def test_an_address_that_takes_no_email_is_not_tried_for_ever(sent, monkeypatch):
    import utils_email
    d = sent
    monkeypatch.setattr(utils_email, '_send', lambda *a, **k: False)
    _said(d['owner'], d['page'] + '/remind/auto', days='3')
    tried = []
    for day in range(4, 12):
        _at_noon(d, day)
        tried.append(later.remind_due(d['db'])['people'])
    assert tried == [1] * later.GIVE_UP + [0] * (8 - later.GIVE_UP)


def test_it_is_one_of_the_hourly_follow_ups(d, monkeypatch):
    monkeypatch.setattr(later, 'remind_due', lambda db: 'looked')
    assert routes_cron._followups()['certificate_reminders'] == 'looked'
