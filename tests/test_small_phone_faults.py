"""
tests/test_small_phone_faults.py — small things in the way on a phone:
UPG-721 a team's name in a points table keeps to its own column.
UPG-724 a message's "×" is big enough for a finger.
"""
import pytest

import services_live_match as live
from tests.headless import chromium, live_server
from tests.test_sports_tournament import cup  # noqa: F401


LONG = ['Karnataka Kabaddi Warriors', 'Computer Science Department', 'Thunderstrikers', 'Wolves']


@pytest.fixture
def phone(cup):  # noqa: F811
    """A league's public fixtures page, its teams with long names, in any sport."""
    d = cup
    event_id, _ = d['event'](LONG)
    p, browser = chromium()
    try:
        with live_server(d['app']) as server:
            def page(width, sport='Kabaddi', fmt='league'):
                d['db'].collection('events').document(event_id).update({'details': {'sport': sport}})
                d['owner'].post(f'/tournament/{event_id}/generate', data={'format': fmt, 'groups': '2', 'advance': '1', 'sport': sport.lower()})
                live._cache.clear()
                shown = browser.new_page(viewport={'width': width, 'height': 740})
                shown.goto(f'{server.url}/tournament/fixtures/{event_id}', wait_until='load')
                return shown
            yield page
    finally:
        browser.close()
        p.stop()


@pytest.mark.parametrize('sport,fmt', [('Kabaddi', 'league'), ('Volleyball', 'league'), ('Football', 'groups'), ('Cricket', 'league')])
@pytest.mark.parametrize('width', [360, 375, 390])
def test_a_long_team_name_stays_in_its_own_column(phone, width, sport, fmt):
    page = phone(width, sport, fmt)
    # Numbers as wide as a finished league's
    page.evaluate("""() => document.querySelectorAll('.points-table').forEach(t => {
        const wide = {W: '12', P: '14', F: '28', A: '19', GD: '+19', SD: '+148', SW: '21', SL: '17', 'SET RATIO': '1.250', 'PT RATIO': '1.083',
                      RUNS: '1043', AGST: '1027', NRR: '+1.214', PTS: '21'};
        const heads = [...t.tHead.rows[0].cells].map(c => c.innerText.trim().toUpperCase().replace(/\\s+/g, ' '));
        [...t.tBodies[0].rows].forEach(r => heads.forEach((h, i) => { if (wide[h]) (r.cells[i].querySelector('strong') || r.cells[i]).textContent = wide[h]; })); })""")
    names = page.evaluate("""() => [...document.querySelectorAll('.points-table tbody tr')].map(tr => {
        const range = document.createRange(); range.selectNodeContents(tr.cells[1]);
        const table = tr.closest('.table-responsive').getBoundingClientRect();
        return {says: tr.cells[1].innerText, ends: range.getBoundingClientRect().right, next: tr.cells[2].getBoundingClientRect().left,
                first: parseFloat(getComputedStyle(tr.cells[0]).paddingLeft), last: tr.cells[tr.cells.length - 1].getBoundingClientRect().right, box: table.right, tall: tr.getBoundingClientRect().height}; })""")
    assert len(names) == 4, names
    assert all(n['ends'] <= n['next'] + 0.5 for n in names), names
    assert all(n['last'] <= n['box'] + 1 for n in names), names      # and the points still show without a swipe (UPG-620)
    assert all(n['first'] >= 6 for n in names), names                 # the green "goes through" bar isn't over the place
    assert all(n['tall'] <= 100 for n in names), names               # words wrap, not letters


@pytest.mark.parametrize('width', [360, 1280])
def test_a_messages_close_button_is_big_enough_to_press(phone, width):
    page = phone(width)
    page.evaluate("showToast('Your entry is saved. The ticket is in your email and on your dashboard.', 'success', 0)")
    page.wait_for_selector('.se-toast.is-shown')
    close = page.locator('.se-toast__close')
    box, toast = close.bounding_box(), page.locator('.se-toast').bounding_box()
    assert box['width'] >= 40 and box['height'] >= 40, box
    assert toast['height'] <= 90, toast                              # the message itself is no taller for it
    close.click()
    page.wait_for_selector('.se-toast', state='detached')
