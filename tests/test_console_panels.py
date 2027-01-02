# ruff: noqa: F811
"""UPG-833: the organiser's console doesn't build every event's panel at once.

The events it opens with have their panel in the page; another one's is
fetched when its event is opened, and is the same panel."""
import re

import pytest

from tests.test_easy_spoc import _panel, browser, phone, site, until  # noqa: F401 (fixtures)


def _same(html):
    """What differs between two readings of one page: the form's secret."""
    return re.sub(r'(name="csrf_token" value=")[^"]*', r'\1', html)


@pytest.fixture
def events(site):
    """Four events of the SPOC, later than every other test's: the last ones in the list."""
    from datetime import date, timedelta
    return [site.event(title=f'Panel event {n}', date=(date.today() + timedelta(days=300 + n)).isoformat())
            for n in range(4)]


# What a panel's request gets instead of its answer (the service worker's requests can't be held from outside)
_FETCH = "const get = window.fetch; window.fetch = (what, how) => String(what).endsWith('/panel') ? %s : get(what, how);"


def _windows(html, event_id):
    return [f'id="{name}-{event_id}"' in html for name in ('assignCoordModal', 'judgeModal', 'roomModal')]


def test_the_page_grows_by_a_few_kb_for_each_event(site, events):
    before = len(site.page('/spoc/dashboard'))
    more = [site.event(title='One more event') for _ in range(4)]
    after = len(site.page('/spoc/dashboard'))
    assert (after - before) / len(more) < 5 * 1024


def test_a_fetched_panel_is_the_one_the_page_would_have_had(site, events):
    event_id = events[-1]
    site.register(event_id)
    console = site.page('/spoc/dashboard')
    assert f'data-panel-from="/spoc/event/{event_id}/panel"' in console and not any(_windows(console, event_id))
    whole, fetched = site.page(f'/spoc/dashboard?event={event_id}'), site.page(f'/spoc/event/{event_id}/panel')
    assert all(_windows(whole, event_id)) and all(_windows(fetched, event_id))
    assert _same(_panel(whole, event_id)) == _same(_panel(fetched, event_id))
    assert '<html' not in fetched


def test_only_who_sees_the_event_on_the_console_gets_its_panel(site, events):
    import types

    from tests.test_easy_spoc import _unique
    path = f'/spoc/event/{events[0]}/panel'
    assert site.app.test_client().get(path).status_code in (302, 401)
    someone = types.SimpleNamespace(client=site.app.test_client())
    with someone.client.session_transaction() as s:
        s.update(user_id=f"{_unique('other')}@test.edu", role='ClubSPOC', logged_in=True, name='Other')
    assert someone.client.get(path).status_code != 200
    with someone.client.session_transaction() as s:
        s.update(user_id=f"{_unique('student')}@test.edu", role='Student', logged_in=True, name='Student')
    assert someone.client.get(path).status_code != 200
    assert site.client.get('/spoc/event/no-such-event/panel').status_code == 404


def test_everything_in_a_fetched_panel_works_by_keyboard_on_a_phone(site, events, phone):
    page, event_id = phone.page, events[-1]
    page.goto(f'{phone.url}/spoc/dashboard')
    panel = page.locator(f'#detail-panel-{event_id}')
    assert panel.get_attribute('data-panel-from')
    page.locator(f'#card-{event_id} .home-row-main').focus()
    page.keyboard.press('Enter')
    panel.locator('[data-next-steps]').wait_for()
    assert panel.get_attribute('data-panel-from') is None and panel.count() == 1
    until(page, f"document.querySelector('#detail-panel-{event_id} [data-live-when-known]').hidden === false")  # its counts

    for tab in panel.locator('.tab-btn').all():
        tab.focus()
        page.keyboard.press('Enter')
        name = tab.get_attribute('data-tab')
        assert panel.locator('.tab-pane.active').get_attribute('data-tab-pane') == name
        for button in panel.locator('.tab-pane.active [data-h-click]:visible').all():
            key = button.get_attribute('data-h-click')
            assert page.evaluate('k => typeof window.SE_H[k] === "function"', key), key
    # Every window a panel opens: open it by keyboard, close it with its own button
    opened = []
    for name in ('assignCoordModal', 'judgeModal', 'roomModal'):
        for tab in panel.locator('.tab-btn').all():
            tab.click()
            opener = panel.locator(f'.tab-pane.active [data-h-click="{ {"assignCoordModal": "spoc/dashboard:20", "judgeModal": "spoc/dashboard:28", "roomModal": "spoc/dashboard:26"}[name] }"]:visible')
            if opener.count():
                opener.first.focus()
                page.keyboard.press('Enter')
                window = page.locator(f'#{name}-{event_id}')
                window.wait_for()
                opened.append(name)
                window.locator('.spoc-modal-close').first.click()
                assert not window.is_visible()
                break
    assert 'assignCoordModal' in opened and 'judgeModal' in opened
    # The three dots, and a question before a move
    panel.locator('.event-head-actions [data-bs-toggle="dropdown"]').focus()
    page.keyboard.press('Enter')
    panel.locator('.dropdown-menu.show').wait_for()
    assert phone.errors == []


def test_a_link_to_one_part_of_an_event_opens_that_part(events, phone):
    page = phone.page
    page.goto(f'{phone.url}/spoc/dashboard#event-{events[2]}/certs')
    page.locator(f'#detail-panel-{events[2]} .tab-pane.active[data-tab-pane="certs"]').wait_for()
    page.evaluate(f"location.hash = '#event-{events[3]}/settings'")
    page.locator(f'#detail-panel-{events[3]} .tab-pane.active[data-tab-pane="settings"]').wait_for()
    assert not page.locator(f'#detail-panel-{events[2]}').is_visible()
    assert phone.errors == []


def test_an_event_that_cant_be_fetched_says_so_and_can_be_tried_again(events, phone):
    page, event_id = phone.page, events[-1]
    page.goto('about:blank')      # else only the part after the # changes, and the page stays
    page.add_init_script(_FETCH % "Promise.reject(new TypeError('no connection'))")
    page.goto(f'{phone.url}/spoc/dashboard#event-{event_id}')
    said = page.locator(f'#detail-panel-{event_id} [role=alert]')
    said.wait_for()
    assert "couldn't be opened" in said.inner_text()
    said.get_by_role('link', name='Try again').click()
    page.locator(f'#detail-panel-{event_id} [data-next-steps]').wait_for()       # the page with the event in it


def test_going_back_to_the_list_while_an_event_loads_stays_there(events, phone):
    page, event_id = phone.page, events[-1]
    page.goto('about:blank')      # else only the part after the # changes, and the page stays
    page.add_init_script(_FETCH % 'new Promise(answer => { window.letItCome = () => answer(get(what, how)); })')
    page.goto(f'{phone.url}/spoc/dashboard#event-{event_id}')
    page.locator(f'#detail-panel-{event_id}').get_by_text('Opening the event…').wait_for()
    page.locator('#tour-global-btn').click()
    page.evaluate('letItCome()')
    page.wait_for_selector(f'#detail-panel-{event_id} [data-next-steps]', state='attached')
    assert page.locator('#global-panel').is_visible() and not page.locator(f'#detail-panel-{event_id}').is_visible()
