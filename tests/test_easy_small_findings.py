"""What UPG-852's walk found and left, mended one by one (UPG-860 to UPG-866).
The demo volunteer's shift (UPG-860) is in tests/test_demo.py, beside the demo."""
import re

import pytest

from tests.test_easy_round_two import _html, _part, browser, screen, site  # noqa: F401  (fixtures)
from tests.test_integration_flow import _login, _unique, _user


@pytest.fixture
def made(site):  # noqa: F811
    """`made(collection, **data)`: a document, taken away afterwards."""
    done = []

    def add(collection, **data):
        ref = site.db.collection(collection).document(_unique('made'))
        ref.set(data)
        done.append(ref)
        return ref.id
    yield add
    for ref in done:
        ref.delete()


# ── UPG-861: one count ───────────────────────────────────────────────────────

def test_the_profile_and_the_activity_page_count_the_same_events(site, made):  # noqa: F811
    me, client = site.student()
    for n, (lead, status, attendance) in enumerate((
            (me, 'Confirmed', 'Present'), (me, 'Confirmed', 'Pending'), (me, 'Cancelled', 'Pending'),
            ('lead@test.edu', 'Confirmed', 'Present'), ('lead@test.edu', 'Refunded', 'Pending'))):
        made('registrations', event_id=site.event(team=True), event_title='Counted', lead_email=lead, lead_name='Lead',
             status=status, attendance=attendance, team_name=f'Team number {n}',
             members=[{'name': 'Asha Rao', 'email': me, 'role': 'Member'}])
    profile = _html(client, '/profile/')
    said = [int(n) for n in re.findall(r'stat-pill-n">\s*(\d+)', profile)][:2]
    page = _html(client, '/participant/ledger')
    attended, registered = re.search(r'Events Attended</div>.*?(\d+) / (\d+)', page, re.S).groups()
    assert said == [3, 2] == [int(registered), int(attended)]
    assert all(f'Team number {n}' in profile for n in range(5))      # the list has the teams they joined too
    assert page.count('>Cancelled<') == 2
