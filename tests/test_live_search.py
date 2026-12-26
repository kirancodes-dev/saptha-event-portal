"""
tests/test_live_search.py — UPG-529: every list filters as you type.

- A paginated list's search box is marked for live search; typing asks the
  server again with the same URL and the new q, so "KIR" shows every
  matching team at once, whatever page it was on. The Search button stays
  for browsers without JavaScript and is hidden by CSS once the script runs.
- Every other table with more than five rows gets a filter box above it.
- The SPOC dashboard's event list filters as you type too.
"""
import re
from pathlib import Path

from tests import test_spoc_waitlist as _wl

host = _wl.host
ROOT = Path(__file__).resolve().parent.parent


def test_typing_kir_shows_only_the_matching_teams(host):
    h = host
    event_id = h['event']()
    h['register'](event_id, team_name='Kiran Riders')
    h['register'](event_id, team_name='Bob Builders')
    # What the script asks for after each key: the same page with q
    resp = h['owner'].get(f'/coordinator/registrations/{event_id}?q=KIR',
                          headers={'X-Requested-With': 'live-search'})
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    table = html[html.index('data-registrations-table'):]
    table = table[:table.index('</table>')]
    assert 'Kiran Riders' in table and 'Bob Builders' not in table
    # The box sits straight inside the part of the page the script swaps
    section = html[html.index('<section id="registrations"'):]
    assert re.match(r'<section id="registrations"[^>]*>\s*<h2[^<]*<span[^<]*</span></h2>\s*<form [^>]*data-live-search',
                    section.replace('\n', ' ')), 'the search form must be a child of #registrations'
    assert 'value="KIR"' in section


def test_every_paginated_list_uses_the_live_box():
    partial = (ROOT / 'templates/includes/list_search.html').read_text()
    assert 'data-live-search' in partial and 'list-search__go' in partial
    for name in ('coordinator/registrations.html', 'coordinator/dashboard.html',
                 'admin/users.html', 'admin/payments.html'):
        assert 'includes/list_search.html' in (ROOT / 'templates' / name).read_text(), name
    # Loaded on every page, and the button is hidden only once the script runs
    assert '/static/js/live-filter.js' in (ROOT / 'templates/layouts/document.html').read_text()
    css = (ROOT / 'static/css/global.css').read_text()
    assert 'form.list-search.is-live .list-search__go { display: none; }' in css


def test_the_script_searches_on_each_key_and_filters_other_tables():
    js = (ROOT / 'static/js/live-filter.js').read_text()
    assert "addEventListener('input', debounce(search" in js
    assert "'X-Requested-With': 'live-search'" in js
    assert 'history.replaceState' in js            # the URL keeps the search
    assert 'MIN_ROWS = 6' in js and 'data-no-filter' in js
    assert 'row.hidden = !hit' in js
    assert 'eval(' not in js and 'innerHTML = next.parentElement.innerHTML' in js


def test_spoc_event_list_filters_as_you_type():
    js = (ROOT / 'static/js/pages/spoc__dashboard.js').read_text()
    assert "box.addEventListener('input', applySearchAndFilter)" in js
