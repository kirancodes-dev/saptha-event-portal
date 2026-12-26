"""
tests/test_fest_programme_results.py — UPG-686 on the real database layer: an
event stays in its fest's programme after it is over. It left the programme the
moment its results were published, so on day two nobody could find day one's
events or their results, and a fest that was over said its programme "will be
announced soon".
"""
import re

import pytest

from tests.test_event_creation import _create, _day, _event_id, _fest, _form, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _unique


@pytest.fixture
def utsav(spoc):  # noqa: F811
    s = spoc
    fest = _fest(s, start=0, end=2)
    s['db'].collection('events').document(fest).update({'status': 'published'})

    def add(kind, title, **fields):
        event_id = _event_id(_create(s['client'], _form(kind, _unique(title), parent_event_id=fest, date=_day(0),
                                                        end_date=_day(0), reg_deadline=_day(0))))
        s['db'].collection('events').document(event_id).update(dict({'status': 'registration_open'}, **fields))
        return event_id

    def programme():
        page = s['app'].test_client().get(f'/events/{fest}').get_data(as_text=True)
        part = page[page.index('id="programme"'):]
        return part[:part.index('</section>')]
    return dict(s, fest=fest, add=add, programme=programme)


def _button(programme, event_id):
    [row] = [r for r in programme.split('<li')[1:] if f'/{event_id}"' in r]
    [button] = re.findall(r'<a href="([^"]+)" class="btn[^"]*"[^>]*>([^<]+)</a>', row)
    return button[0], button[1].replace('&amp;', '&')


def test_an_event_with_results_stays_and_links_to_them(utsav):
    u = utsav
    dance = u['add']('cultural_competition', 'Duo Dance', status='completed', results_published=True)
    quiz = u['add']('quiz', 'Fest Quiz')
    programme = u['programme']()
    assert _button(programme, dance) == (f'/results/{dance}', 'Results')
    assert _button(programme, quiz) == (f'/event/{quiz}', 'Details & register')


def test_an_event_that_is_over_without_results_only_offers_its_details(utsav):
    u = utsav
    show = u['add']('cultural_show', 'Classical Evening', status='completed')
    assert _button(u['programme'](), show) == (f'/event/{show}', 'Details')


@pytest.mark.parametrize('status', ['completed', 'certified', 'evaluation'])
def test_the_button_always_opens_a_page(utsav, status):
    u = utsav
    dance = u['add']('cultural_competition', 'Duo Dance', status=status, results_published=True)
    href, _ = _button(u['programme'](), dance)
    assert u['app'].test_client().get(href, follow_redirects=True).status_code == 200


def test_a_fest_whose_events_are_all_over_still_lists_them(utsav):
    u = utsav
    dance = u['add']('cultural_competition', 'Duo Dance', status='completed', results_published=True)
    programme = u['programme']()
    assert dance in programme and 'will be announced soon' not in programme


def test_what_the_public_may_not_see_stays_out(utsav):
    u = utsav
    hidden = [u['add']('quiz', 'Draft Quiz', status='draft'), u['add']('quiz', 'Called Off', status='cancelled'),
              u['add']('quiz', 'Private Quiz', status='completed', visibility='Private')]
    programme = u['programme']()
    assert not [e for e in hidden if e in programme] and 'will be announced soon' in programme


def test_results_the_visitor_may_not_open_are_not_offered(utsav):
    """One department's event: the button opened a page that isn't there for everybody else."""
    u = utsav
    quiz = u['add']('quiz', 'CSE Quiz', status='completed', results_published=True, visibility='Department', department='CSE')
    href, words = _button(u['programme'](), quiz)
    assert words != 'Results' and u['app'].test_client().get(href, follow_redirects=True).status_code == 200
