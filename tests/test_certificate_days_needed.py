"""
tests/test_certificate_days_needed.py — UPG-343: on an event of more than one
day the SPOC says on how many of its days somebody must be checked in for the
participation certificate: any one day, half the days, 80% (the default) or
every day. A hackathon's default stays any one day (UPG-338). The page says
how many days each choice is, and issuing gives the same answer.
"""
import datetime
import re

import pytest

import services_certificates as certs
from tests.test_certificate_issuing import _audit, _flash, site  # noqa: F401  (the UPG-124 fixture)
from tests.test_integration_flow import _login, _unique, _user

FIRST = datetime.date(2031, 5, 5)


def _days(n):
    return [(FIRST + datetime.timedelta(days=i)).isoformat() for i in range(n)]


def _event(d, days, **fields):
    """An event of `days` days, with one person for each number of days they came."""
    event_id = d['event'](date=_days(days)[0], end_date=_days(days)[-1], **fields)
    for came in range(1, days + 1):
        d['reg'](event_id, f'Came {came}', attendance_days=_days(days)[:came])
    d['reg'](event_id, 'Never Came', attendance='')
    return event_id


def _read(d, event_id):
    return d['db'].collection('events').document(event_id).get().to_dict()


def _owed(d, event_id):
    return sorted(r['name'] for r in certs.recipients(d['db'], event_id) if r['cert_type'] == 'participation')


def _choose(client, event_id, days, who='present'):
    return client.post(f'/certificates/events/{event_id}/participation',
                       data={'who': who, 'delivery': 'portal', 'days': days})


def _options(d, event_id):
    """{choice: what the page says}, and the one that is selected."""
    page = d['owner'].get(f'/certificates/events/{event_id}').get_data(as_text=True)
    if 'id="cert-days"' not in page:
        return {}, ''
    select = page.split('id="cert-days"', 1)[1].split('</select>', 1)[0]
    found = re.findall(r'<option value="(\w+)"\s*(selected)?>([^<]+)</option>', select)
    return {k: text.strip() for k, _, text in found}, next((k for k, on, _ in found if on), '')


# Criterion 1: each choice changes who is owed on a two-day tournament
def test_each_choice_changes_who_is_owed_on_a_two_day_tournament(site):  # noqa: F811
    d = site
    event_id = _event(d, 2, event_type='sports_tournament')
    assert _owed(d, event_id) == ['Came 2']                               # 80%, as before
    said, chosen = _options(d, event_id)
    assert chosen == 'most'
    assert said == {'any': 'Any one day', 'half': 'Half the days: 1 of 2',
                    'most': '80% of the days: 2 of 2 (default)', 'every': 'Every day: 2 of 2'}
    for choice, pct, owed in (('any', 0, ['Came 1', 'Came 2']), ('every', 100, ['Came 2']),
                              ('half', 50, ['Came 1', 'Came 2']), ('most', 80, ['Came 2'])):
        assert _choose(d['owner'], event_id, choice).status_code == 302
        assert _read(d, event_id)['cert_min_attendance_pct'] == pct
        assert _options(d, event_id)[1] == choice
        assert _owed(d, event_id) == owed, choice
    assert _audit(d['db'], 'CERT_PARTICIPATION', event_id)


# Criterion 1: only the SPOC may change it
def test_only_the_spoc_may_change_the_days(site):  # noqa: F811
    d = site
    emails = {role: f"{_unique(role.lower())}@test.edu" for role in ('EventCoordinator', 'Judge', 'Volunteer', 'Student')}
    event_id = _event(d, 2, event_type='sports_tournament', coordinators=[emails['EventCoordinator']],
                      staff=[{'email': e, 'role': r, 'name': r} for r, e in emails.items() if r != 'Student'])
    _choose(d['owner'], event_id, 'every')
    for role, email in emails.items():
        _user(d['db'], email, role)
        assert _choose(_login(d['app'], email, role), event_id, 'any').status_code == 403, role
    assert _choose(d['other'], event_id, 'any').status_code == 403        # another event's SPOC
    _choose(d['app'].test_client(), event_id, 'any')                      # nobody signed in
    assert _read(d, event_id)['cert_min_attendance_pct'] == 100


# The page says how many days each choice is, and issuing agrees with it
@pytest.mark.parametrize('days, needed', [
    (2, {'any': 1, 'half': 1, 'most': 2, 'every': 2}),
    (3, {'any': 1, 'half': 2, 'most': 3, 'every': 3}),
    (4, {'any': 1, 'half': 2, 'most': 4, 'every': 4}),
    (5, {'any': 1, 'half': 3, 'most': 4, 'every': 5}),
])
def test_the_page_and_the_issued_certificates_agree_on_the_number_of_days(site, days, needed):  # noqa: F811
    d = site
    for choice, count in needed.items():
        event_id = _event(d, days, event_type='cultural_competition')
        _choose(d['owner'], event_id, choice)
        assert (f'on any one of the {days} days' if choice == 'any' else f'on {count} of the {days} days'
                if count < days else f'on all {days} days') in _flash(d['owner'])
        said = _options(d, event_id)[0][choice].replace(' (default)', '')
        assert said == 'Any one day' if choice == 'any' else said.endswith(f': {count} of {days}')
        people = [f'Came {n}' for n in range(count, days + 1)]
        assert _owed(d, event_id) == people
        certs.issue_event(d['db'], event_id, d['people']['owner'], only=['participation'])
        assert sorted(c['name'] for c in certs.for_event(event_id)) == people


# A hackathon keeps "any one day" until the SPOC says otherwise (UPG-338)
def test_a_hackathons_default_is_any_one_day_and_the_spoc_may_change_it(site):  # noqa: F811
    d = site
    event_id = _event(d, 2, event_type='hackathon')
    said, chosen = _options(d, event_id)
    assert chosen == 'any' and said['any'] == 'Any one day (default)' and said['most'] == '80% of the days: 2 of 2'
    assert _owed(d, event_id) == ['Came 1', 'Came 2']
    _choose(d['owner'], event_id, 'every')
    assert _owed(d, event_id) == ['Came 2'] and _options(d, event_id)[1] == 'every'


# An event of one day has no such question; a wrong or missing answer changes nothing
def test_a_one_day_event_is_not_asked_and_a_wrong_answer_is_refused(site):  # noqa: F811
    d = site
    one = d['event']()
    d['reg'](one, 'Here Person')
    assert _options(d, one) == ({}, '')
    _choose(d['owner'], one, 'every')
    assert 'cert_min_attendance_pct' not in _read(d, one) and _owed(d, one) == ['Here Person']

    two = _event(d, 2, event_type='cultural_competition')
    _choose(d['owner'], two, 'any')
    _choose(d['owner'], two, 'sometimes', who='registered')
    event = _read(d, two)
    assert (event['cert_min_attendance_pct'], event['cert_who']) == (0, 'present')
    d['owner'].post(f'/certificates/events/{two}/participation', data={'who': 'present', 'delivery': 'portal'})
    assert _read(d, two)['cert_min_attendance_pct'] == 0


# The rule goes along when the event is copied or saved as a template
def test_a_copy_of_the_event_keeps_the_rule():
    import services_event_templates as templates
    assert templates.blueprint({'cert_who': 'present', 'cert_min_attendance_pct': 0})['cert_min_attendance_pct'] == 0
